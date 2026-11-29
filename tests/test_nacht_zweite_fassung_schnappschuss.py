"""Die nachgereichte zweite PDF-Fassung einer finalisierten Abrechnung (R-DOC-02).

Eine finalisierte Abrechnung trägt mit Version 1 einen Schnappschuss
ihres Ergebnisses. Wird zur einfachen Fassung später die detaillierte
nachgereicht (``POST /api/billing/finalize`` mit ``detailed``), rechnet die
Route gegen die heutigen Stammdaten. Hat der Vermieter dazwischen einen
Zählerstand berichtigt, trüge das zweite Blatt andere Beträge als Version 1
und als das erste Blatt -- ohne neue Version, ohne Hinweis. Das verbietet
R-DOC-02: "Sie darf nachträglich nicht stillschweigend anders berechnet
werden."

Die Route lehnt die zweite Fassung deshalb mit 409 ab, wenn sie anders
rechnet als die gültige Version, und verweist auf die Korrektur. Rechnet sie
gleich (``gleich_gerechnet``, Wortlaut zählt nicht), entsteht sie wie bisher.
Der Altbestand ohne Version hat nichts Festgehaltenes zum Vergleich und
bleibt, wie er war.

Fiktive Daten: Testhaus Nachtweg mit W1 und W2 (je 50 m²), je ein
Wasserzähler, eine Hausrechnung über 2400,00 EUR für 2025.
"""

import copy
import os
from datetime import date
from decimal import Decimal

import pytest

from billing_factories import (
    apt, category, house, invoice, meter, profile, reading, tenant,
)

ZEITRAUM = {'start_date': '2025-01-01', 'end_date': '2025-12-31'}


def _welt():
    """Liefert (Mieter-Kennung, Kennung der Endlesung von WA-1)."""
    from nebenkostenfix.models import db

    kategorie = category('Wasserversorgung')
    prop = house('Testhaus Nachtweg')
    w1 = apt(prop, 'W1', 50.0)
    w2 = apt(prop, 'W2', 50.0)
    mieter = tenant(w1, 'Mieter Eins', move_in=date(2024, 1, 1))
    profile(mieter, kategorie, 'direkt')
    wa1 = meter(prop, kategorie, 'WA-1', is_main=False, apartment=w1)
    wa2 = meter(prop, kategorie, 'WA-2', is_main=False, apartment=w2)
    reading(wa1, date(2025, 1, 1), 0.0)
    ende_wa1 = reading(wa1, date(2025, 12, 31), 100.0)
    reading(wa2, date(2025, 1, 1), 0.0)
    reading(wa2, date(2025, 12, 31), 100.0)
    invoice(prop, kategorie, 2400.0, date(2025, 1, 1), date(2025, 12, 31))
    db.session.commit()
    return mieter.id, ende_wa1.id


def _finalisiere(client, mieter_id, **zusatz):
    return client.post('/api/billing/finalize', json={
        'tenant_id': mieter_id, **ZEITRAUM, **zusatz})


def _bericht(bericht_id):
    from nebenkostenfix.models import db, TenantBillingReport

    return db.session.get(TenantBillingReport, bericht_id)


def _pdfs(app_ctx):
    """Alle Dateien im Belegordner, als Menge relativer Pfade."""
    wurzel = app_ctx.nas_handler.wurzel
    gefunden = set()
    for ordner, _, dateien in os.walk(wurzel):
        for name in dateien:
            gefunden.add(os.path.relpath(os.path.join(ordner, name), wurzel))
    return gefunden


def _berichtige_zaehlerstand(lese_id, wert=80.0):
    from nebenkostenfix.models import db, MeterReading

    db.session.get(MeterReading, lese_id).value = wert
    db.session.commit()


@pytest.fixture
def gesetzt(monkeypatch):
    """Schreibt mit, welche Fassung mit welcher Summe gesetzt wurde."""
    from nebenkostenfix.pdf_generator import PDFGenerator

    liste = []
    original = PDFGenerator.generate

    def mitschreiben(self, line_items, total_amount, *args, **kwargs):
        liste.append((self.detailliert, Decimal(str(total_amount))))
        return original(self, line_items, total_amount, *args, **kwargs)

    monkeypatch.setattr(PDFGenerator, 'generate', mitschreiben)
    return liste


def _einfach_finalisiert(auth_client):
    """Finalisiert die einfache Fassung; liefert (Bericht, Lesung)."""
    from nebenkostenfix.models import TenantBillingReport

    mieter_id, lese_id = _welt()
    erste = _finalisiere(auth_client, mieter_id)
    assert erste.status_code == 201, erste.get_data(as_text=True)
    report = TenantBillingReport.query.one()
    assert report.aktuelle_version.nummer == 1
    assert report.aktuelle_version.ergebnis['total_amount'] == '1200.00'
    assert report.document_path is not None
    assert report.document_path_detailed is None
    return mieter_id, lese_id, report.id


# --- Der Späherfall: andere Zahlen, keine zweite Fassung ----------------------


def test_zweite_fassung_mit_anderen_zahlen_wird_abgelehnt(
        auth_client, app_ctx, gesetzt):
    mieter_id, lese_id, bericht_id = _einfach_finalisiert(auth_client)
    erster_pfad = _bericht(bericht_id).document_path
    davor = _pdfs(app_ctx)
    gesetzt.clear()

    # Der Vermieter berichtigt danach einen Zählerstand.
    _berichtige_zaehlerstand(lese_id)

    zweite = _finalisiere(auth_client, mieter_id, detailed=True)
    assert zweite.status_code == 409, zweite.get_data(as_text=True)
    meldung = zweite.get_json()['error']
    assert 'Version 1' in meldung
    assert 'Korrektur' in meldung
    assert 'geändert' in meldung

    report = _bericht(bericht_id)
    assert report.document_path_detailed is None
    assert report.document_path == erster_pfad
    assert len(report.versionen) == 1
    assert report.aktuelle_version.ergebnis['total_amount'] == '1200.00'
    assert gesetzt == [], 'kein PDF gesetzt'
    assert _pdfs(app_ctx) == davor, 'keine neue Datei im Belegordner'


def test_nach_der_korrektur_ist_der_weg_offen(auth_client, app_ctx, gesetzt):
    """Die Korrektur setzt die vorhandene Fassung neu; danach rechnet die
    zweite Fassung gleich wie Version 2 und entsteht."""
    mieter_id, lese_id, bericht_id = _einfach_finalisiert(auth_client)
    erster_pfad = _bericht(bericht_id).document_path
    _berichtige_zaehlerstand(lese_id)

    abgelehnt = _finalisiere(auth_client, mieter_id, detailed=True)
    assert abgelehnt.status_code == 409

    korrektur = auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur')
    assert korrektur.status_code == 201, korrektur.get_data(as_text=True)
    assert korrektur.get_json()['versionsnummer'] == 2

    report = _bericht(bericht_id)
    assert len(report.versionen) == 2
    neue_summe = report.aktuelle_version.ergebnis['total_amount']
    assert neue_summe != '1200.00'
    assert report.document_path != erster_pfad
    assert report.document_path_detailed is None

    gesetzt.clear()
    zweite = _finalisiere(auth_client, mieter_id, detailed=True)
    assert zweite.status_code == 201, zweite.get_data(as_text=True)

    report = _bericht(bericht_id)
    assert report.document_path_detailed is not None
    assert len(report.versionen) == 2
    assert gesetzt == [(True, Decimal(neue_summe))]


# --- Gegenproben: gleich gerechnet, Altbestand, vorhandene Fassung ------------


def test_zweite_fassung_ohne_aenderung_entsteht(auth_client, app_ctx, gesetzt):
    mieter_id, _, bericht_id = _einfach_finalisiert(auth_client)
    gesetzt.clear()

    zweite = _finalisiere(auth_client, mieter_id, detailed=True)
    assert zweite.status_code == 201, zweite.get_data(as_text=True)

    report = _bericht(bericht_id)
    assert report.document_path_detailed is not None
    assert len(report.versionen) == 1
    assert gesetzt == [(True, Decimal('1200.00'))]


def test_nur_anderer_wortlaut_haelt_die_zweite_fassung_nicht_auf(
        auth_client, app_ctx):
    """Ein älterer Stand schrieb Beschreibungen und Hinweise anders; an den
    Zahlen ändert das nichts (gleich_gerechnet, NK-235)."""
    from nebenkostenfix.models import db

    mieter_id, _, bericht_id = _einfach_finalisiert(auth_client)
    version = _bericht(bericht_id).aktuelle_version
    ergebnis = copy.deepcopy(version.ergebnis)
    ergebnis['line_items'][0]['description'] = 'Verbrauch laut Zähler (alter Wortlaut)'
    ergebnis['line_items'][0]['rechenweg'] = ['Rechenweg im alten Wortlaut']
    ergebnis['warnings'] = ['Ein Hinweis im alten Wortlaut.']
    version.ergebnis = ergebnis
    db.session.commit()

    zweite = _finalisiere(auth_client, mieter_id, detailed=True)
    assert zweite.status_code == 201, zweite.get_data(as_text=True)

    report = _bericht(bericht_id)
    assert report.document_path_detailed is not None
    assert len(report.versionen) == 1


def test_altbestand_ohne_version_nimmt_die_zweite_fassung_wie_bisher(
        auth_client, app_ctx):
    """Ohne Version gibt es nichts Festgehaltenes zum Vergleich: die Route
    rechnet live wie bisher, auch wenn sich Zahlen geändert haben."""
    from nebenkostenfix.models import db

    mieter_id, lese_id, bericht_id = _einfach_finalisiert(auth_client)
    report = _bericht(bericht_id)
    for version in list(report.versionen):
        db.session.delete(version)
    db.session.commit()
    assert _bericht(bericht_id).aktuelle_version is None
    _berichtige_zaehlerstand(lese_id)

    zweite = _finalisiere(auth_client, mieter_id, detailed=True)
    assert zweite.status_code == 201, zweite.get_data(as_text=True)

    report = _bericht(bericht_id)
    assert report.document_path_detailed is not None
    assert len(report.versionen) == 0


def test_vorhandene_fassung_bleibt_bei_400(auth_client, app_ctx):
    mieter_id, lese_id, _ = _einfach_finalisiert(auth_client)
    _berichtige_zaehlerstand(lese_id)

    nochmal = _finalisiere(auth_client, mieter_id)
    assert nochmal.status_code == 400
    assert 'existiert bereits' in nochmal.get_json()['error']


# --- Teilauswahl: das Nachreichen rechnet mit der Auswahl des Berichts --------
#
# Der Knopf zum Nachreichen in der Historie schickt keine category_ids. Die
# Route nimmt dann die Kostenarten-Auswahl der gültigen Version, sonst rechnete
# sie alle Kostenarten des Zeitraums und lehnte jede Teilauswahl mit 409 ab --
# und die Korrektur, auf die die Meldung verweist, fände nichts zu ändern.


def _mit_grundsteuer_nur_wasser_finalisiert(auth_client):
    """Wasser und Grundsteuer im Haus, finalisiert ist nur das Wasser.

    Liefert (Mieter, Lesung, Bericht, Wasser-Kostenart).
    """
    from nebenkostenfix.models import db, Tenant, TenantBillingReport

    mieter_id, lese_id = _welt()
    mieter = db.session.get(Tenant, mieter_id)
    wasser = category('Wasserversorgung')
    grundsteuer = category('Grundsteuer')
    profile(mieter, grundsteuer, 'qm')
    invoice(mieter.apartment.property, grundsteuer, 600.0,
            date(2025, 1, 1), date(2025, 12, 31))
    db.session.commit()

    erste = _finalisiere(auth_client, mieter_id, category_ids=[wasser.id])
    assert erste.status_code == 201, erste.get_data(as_text=True)
    report = TenantBillingReport.query.one()
    version = report.aktuelle_version
    assert version.nummer == 1
    assert {z['category'] for z in version.ergebnis['line_items']} == {wasser.name}
    assert version.ergebnis['total_amount'] == '1200.00'
    assert report.document_path_detailed is None
    return mieter_id, lese_id, report.id, wasser


def test_nachreichen_ohne_auswahl_rechnet_mit_der_auswahl_des_berichts(
        auth_client, app_ctx, gesetzt):
    mieter_id, _, bericht_id, _ = _mit_grundsteuer_nur_wasser_finalisiert(
        auth_client)
    gesetzt.clear()

    zweite = _finalisiere(auth_client, mieter_id, detailed=True)
    assert zweite.status_code == 201, zweite.get_data(as_text=True)

    report = _bericht(bericht_id)
    assert report.document_path_detailed is not None
    assert len(report.versionen) == 1
    assert gesetzt == [
        (True, Decimal(report.aktuelle_version.ergebnis['total_amount']))]


def test_teilauswahl_mit_geaenderten_zahlen_geht_ueber_die_korrektur(
        auth_client, app_ctx, gesetzt):
    mieter_id, lese_id, bericht_id, _ = _mit_grundsteuer_nur_wasser_finalisiert(
        auth_client)
    _berichtige_zaehlerstand(lese_id)

    abgelehnt = _finalisiere(auth_client, mieter_id, detailed=True)
    assert abgelehnt.status_code == 409, abgelehnt.get_data(as_text=True)
    assert _bericht(bericht_id).document_path_detailed is None

    # Die Korrektur, auf die die 409 verweist, findet wirklich etwas zu tun.
    korrektur = auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur')
    assert korrektur.status_code == 201, korrektur.get_data(as_text=True)
    assert korrektur.get_json()['versionsnummer'] == 2

    report = _bericht(bericht_id)
    neue_summe = report.aktuelle_version.ergebnis['total_amount']
    assert neue_summe != '1200.00'
    gesetzt.clear()

    zweite = _finalisiere(auth_client, mieter_id, detailed=True)
    assert zweite.status_code == 201, zweite.get_data(as_text=True)

    report = _bericht(bericht_id)
    assert report.document_path_detailed is not None
    assert len(report.versionen) == 2
    assert gesetzt == [(True, Decimal(neue_summe))]
