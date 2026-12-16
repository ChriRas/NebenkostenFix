"""Abrechnungen: Korrektur einer Abrechnung für einen gesperrten Mieter.

Ein gelöschtes Mietverhältnis mit Aufbewahrungspflicht ist bis
``gesperrt_bis`` nur noch Anker für alte Abrechnungen und Zahlungen
(NK-153, D-89, R-DSGVO-02). preflight, generate und finalize weisen es
bereits ab, ebenso Zahlungen.

POST /api/billing/reports/<id>/korrektur prüfte die Sperre nicht: Für einen
vor der Sperre festgesetzten Bericht entstand eine neue Version samt neuen
PDF-Dateien mit dem Namen des gelöschten Mieters, und document_path /
document_path_detailed zeigten auf sie. ``gesperrt_bis`` wurde beim Löschen
aus den alten Belegen berechnet; ``abgelaufene_loeschen`` entfernte die neue
Version also vor Ablauf ihrer eigenen Aufbewahrungsfrist. Die Vorschau
schlug die Korrektur vorher noch vor.

Erwartet: 409 mit deutschem Text, der das Sperrdatum nennt, für Korrektur
und Vorschau; keine Version, keine PDF-Datei, kein geänderter Dokumentpfad,
kein regelstand_geprueft, gesperrt_bis unverändert. Alle Daten erfunden.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from nebenkostenfix.abrechnung_version import REGEL_VERSION
from nebenkostenfix.frist import frist_ende
from nebenkostenfix.models import (
    BillingReportVersion,
    CostInvoice,
    Tenant,
    TenantBillingReport,
    db,
)
from tests import billing_factories as f

SPERRE = date(2034, 12, 31)
ZEITRAUM = {'start_date': '2024-01-01', 'end_date': '2024-12-31'}


# --- Testhaus Nachtweg: Mieter Eins gesperrt, Mieterin Zwei aktiv ------------


def _festsetzen(client, tenant_id):
    """Einfache und detaillierte Fassung, beide vor der Sperre."""
    for detailliert in (False, True):
        antwort = client.post('/api/billing/finalize', json={
            'tenant_id': tenant_id, **ZEITRAUM, 'detailed': detailliert})
        assert antwort.status_code == 201, antwort.get_data(as_text=True)
    return TenantBillingReport.query.filter_by(tenant_id=tenant_id).one().id


def _welt(client, *, berichtigen=True):
    """Zwei gleich große Wohnungen, Grundsteuer 1.200,00 € für 2024 nach m².

    Beide Mieter bekommen ihren Bericht (Version 1), danach wird die
    Hausrechnung auf 1.500,00 € berichtigt, damit eine Korrektur rechnerisch
    etwas ändern würde, und Mieter Eins wird gesperrt.
    """
    haus = f.house('Testhaus Nachtweg')
    w1 = f.apt(haus, 'W1', 50)
    w2 = f.apt(haus, 'W2', 50)
    grundsteuer = f.category('Grundsteuer')
    eins = f.tenant(w1, 'Mieter Eins', date(2024, 1, 1), date(2024, 12, 31))
    zwei = f.tenant(w2, 'Mieterin Zwei', date(2024, 1, 1))
    f.profile(eins, grundsteuer, 'qm')
    f.profile(zwei, grundsteuer, 'qm')
    rechnung = f.invoice(haus, grundsteuer, 1200.00, invoice_number='GS-2024')
    f.payment(eins, 50.00, date(2024, 6, 1))
    f.payment(zwei, 50.00, date(2024, 6, 1))
    bericht_eins = _festsetzen(client, eins.id)
    bericht_zwei = _festsetzen(client, zwei.id)

    if berichtigen:
        db.session.get(CostInvoice, rechnung.id).amount = 1500.00
    db.session.get(Tenant, eins.id).gesperrt_bis = SPERRE
    db.session.commit()
    return eins.id, bericht_eins, bericht_zwei


def _pdfs(app_ctx) -> set[Path]:
    """Alle PDF-Dateien im Belegordner (der Ordner gilt für den ganzen Lauf)."""
    return set(Path(app_ctx.nas_handler.nas_mount_path).rglob('*.pdf'))


def _abdruck(bericht_id):
    """Was die Korrektur an einem Bericht ändern könnte."""
    db.session.expire_all()
    bericht = db.session.get(TenantBillingReport, bericht_id)
    return {
        'versionen': BillingReportVersion.query.filter_by(report_id=bericht_id).count(),
        'document_path': bericht.document_path,
        'document_path_detailed': bericht.document_path_detailed,
        'regelstand_geprueft': bericht.regelstand_geprueft,
        'gesperrt_bis': bericht.tenant.gesperrt_bis,
    }


def _pruefe_absage(antwort):
    assert antwort.status_code == 409, antwort.get_data(as_text=True)
    text = antwort.get_json()['error']
    assert 'gelöscht' in text
    assert '31.12.2034' in text
    assert 'Eine Korrektur lässt sich dafür nicht mehr anlegen' in text


def _korrektur(client, bericht_id):
    return client.post(f'/api/billing/reports/{bericht_id}/korrektur')


def _vorschau(client, bericht_id):
    return client.get(f'/api/billing/reports/{bericht_id}/korrektur/vorschau')


# --- Issuefall ----------------------------------------------------------------


def test_korrektur_fuer_gesperrten_mieter_wird_abgewiesen(auth_client, app_ctx):
    eins, bericht_eins, _ = _welt(auth_client)
    vorher = _abdruck(bericht_eins)
    assert vorher['versionen'] == 1
    assert vorher['document_path'] and vorher['document_path_detailed']
    pdfs_vorher = _pdfs(app_ctx)

    antwort = _korrektur(auth_client, bericht_eins)

    _pruefe_absage(antwort)
    assert _abdruck(bericht_eins) == vorher
    assert _pdfs(app_ctx) == pdfs_vorher
    assert db.session.get(Tenant, eins).gesperrt_bis == SPERRE


def test_vorschau_fuer_gesperrten_mieter_wird_abgewiesen(auth_client, app_ctx):
    _, bericht_eins, _ = _welt(auth_client)
    vorher = _abdruck(bericht_eins)

    antwort = _vorschau(auth_client, bericht_eins)

    _pruefe_absage(antwort)
    assert 'saldo' not in antwort.get_json()
    assert _abdruck(bericht_eins) == vorher


def test_veralteter_regelstand_eines_gesperrten_berichts_bleibt_stehen(
        auth_client, app_ctx):
    """Rechnet gleich, aber älterer Regelstand: kein regelstand_geprueft.

    Ohne Sperre hielte die Korrektur hier fest, dass die Abrechnung nach
    dem heutigen Regelstand gleich rechnet (200). Am gesperrten Bericht
    schreibt sie nichts.
    """
    _, bericht_eins, _ = _welt(auth_client, berichtigen=False)
    version = db.session.get(TenantBillingReport, bericht_eins).aktuelle_version
    version.regel_version = '2026-08-28'
    db.session.commit()
    vorher = _abdruck(bericht_eins)
    assert vorher['regelstand_geprueft'] is None
    pdfs_vorher = _pdfs(app_ctx)

    _pruefe_absage(_vorschau(auth_client, bericht_eins))
    _pruefe_absage(_korrektur(auth_client, bericht_eins))

    assert _abdruck(bericht_eins) == vorher
    assert _pdfs(app_ctx) == pdfs_vorher


# --- Gegenproben --------------------------------------------------------------


def test_gegenprobe_nicht_gesperrte_mieterin_wird_korrigiert(auth_client, app_ctx):
    _, _, bericht_zwei = _welt(auth_client)
    vorher = _abdruck(bericht_zwei)
    pdfs_vorher = _pdfs(app_ctx)

    vorschau = _vorschau(auth_client, bericht_zwei)
    assert vorschau.status_code == 200, vorschau.get_data(as_text=True)
    assert vorschau.get_json()['summe'] == {'alt': '600.00', 'neu': '750.00'}

    korrektur = _korrektur(auth_client, bericht_zwei)
    assert korrektur.status_code == 201, korrektur.get_data(as_text=True)
    assert korrektur.get_json()['versionsnummer'] == 2

    nachher = _abdruck(bericht_zwei)
    assert nachher['versionen'] == 2
    assert nachher['document_path'] != vorher['document_path']
    assert nachher['document_path_detailed'] != vorher['document_path_detailed']
    assert len(_pdfs(app_ctx) - pdfs_vorher) == 2


def test_gegenprobe_unveraendert_bleibt_400(auth_client, app_ctx):
    _, _, bericht_zwei = _welt(auth_client, berichtigen=False)
    vorher = _abdruck(bericht_zwei)

    antwort = _korrektur(auth_client, bericht_zwei)

    assert antwort.status_code == 400, antwort.get_data(as_text=True)
    assert 'unverändert' in antwort.get_json()['error']
    assert _abdruck(bericht_zwei) == vorher


@pytest.mark.parametrize('ziel', ['original', 'nachberechnung'])
def test_gegenprobe_nachberechnung_bleibt_409(auth_client, app_ctx, ziel):
    """Die vorhandene Sperre neben einer Nachberechnung bleibt, wie sie war."""
    _, _, bericht_zwei = _welt(auth_client)
    original = db.session.get(TenantBillingReport, bericht_zwei)
    nach = TenantBillingReport(
        tenant_id=original.tenant_id, start_date=original.start_date,
        end_date=original.end_date, frist_ende=frist_ende(original.end_date),
        art='nachberechnung', ursprung_id=original.id)
    db.session.add(nach)
    db.session.commit()
    bericht_id = bericht_zwei if ziel == 'original' else nach.id
    vorher = _abdruck(bericht_id)

    for antwort in (_vorschau(auth_client, bericht_id),
                    _korrektur(auth_client, bericht_id)):
        assert antwort.status_code == 409, antwort.get_data(as_text=True)
        text = antwort.get_json()['error']
        assert 'Nachberechnung' in text
        assert 'gelöscht' not in text
    assert _abdruck(bericht_id) == vorher


def test_gegenprobe_ohne_sperre_wird_mieter_eins_korrigiert(auth_client, app_ctx):
    """Erst die Sperre weist ab: derselbe Bericht ohne gesperrt_bis geht."""
    eins, bericht_eins, _ = _welt(auth_client)
    db.session.get(Tenant, eins).gesperrt_bis = None
    db.session.commit()

    assert _vorschau(auth_client, bericht_eins).status_code == 200
    antwort = _korrektur(auth_client, bericht_eins)

    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    assert _abdruck(bericht_eins)['versionen'] == 2


def test_regelstand_ohne_sperre_wird_weiter_festgehalten(auth_client, app_ctx):
    """Gegenprobe zu Test 3: an der aktiven Mieterin bleibt der 200-Weg."""
    _, _, bericht_zwei = _welt(auth_client, berichtigen=False)
    version = db.session.get(TenantBillingReport, bericht_zwei).aktuelle_version
    version.regel_version = '2026-08-28'
    db.session.commit()

    antwort = _korrektur(auth_client, bericht_zwei)

    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert antwort.get_json()['unveraendert'] is True
    assert _abdruck(bericht_zwei)['regelstand_geprueft'] == REGEL_VERSION
