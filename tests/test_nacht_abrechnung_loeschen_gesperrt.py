"""Die aufbewahrte Abrechnung eines gesperrten Mietverhältnisses ist löschbar.

Hat ein gelöschter Mieter festgesetzte Abrechnungen, bleibt er bis zum Ende der
Aufbewahrungsfrist gesperrt gespeichert, damit genau diese Belege erhalten
bleiben (R-DSGVO-02, D-89). ``DELETE /api/billing/reports/<id>`` fragt
``gesperrt_bis`` nicht ab und entfernt Zeile und PDF vor Fristende. Das Löschen
einer Zahlung desselben Mietverhältnisses wird dagegen mit 409 abgewiesen.

Fiktive Daten.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

from nebenkostenfix.models import (
    BillingReportVersion,
    CO2Erstattungsantrag,
    Haushaltsgroesse,
    KaltmieteSoll,
    Tenant,
    TenantBillingReport,
    VorauszahlungSoll,
    db,
)
from tests import billing_factories as f


def test_aufbewahrte_abrechnung_laesst_sich_nicht_loeschen(auth_client):
    from app import nas_handler

    haus = f.house('Testhaus Archiv')
    mieter = f.tenant(f.apt(haus, 'EG', 50.0), 'Mieter Archiv',
                      date(2023, 1, 1), date(2024, 12, 31))
    pfad = '2025/' + 'c' * 32 + '.pdf'
    datei = Path(nas_handler.nas_mount_path) / pfad
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_bytes(b'%PDF-1.4\n%%EOF\n')
    bericht = TenantBillingReport(
        tenant_id=mieter.id, start_date=date(2024, 1, 1), end_date=date(2024, 12, 31),
        created_at=date(2025, 5, 1), frist_ende=date(2025, 12, 31), document_path=pfad)
    db.session.add(bericht)
    db.session.commit()
    mieter_id, bericht_id = mieter.id, bericht.id

    # Der Mieter wird über die App gelöscht und dabei gesperrt.
    assert auth_client.delete(f'/api/tenants/{mieter_id}').status_code == 200
    assert db.session.get(Tenant, mieter_id).gesperrt_bis == date(2035, 12, 31)
    assert datei.exists()

    antwort = auth_client.delete(f'/api/billing/reports/{bericht_id}')

    db.session.expire_all()
    assert db.session.get(TenantBillingReport, bericht_id) is not None, (
        'Die bis 31.12.2035 aufzubewahrende Abrechnung ist gelöscht')
    assert datei.exists(), 'Das PDF der aufbewahrten Abrechnung ist gelöscht'
    assert antwort.status_code == 409


# --- Bau: Absage mit Sperrdatum; Dateien, Versionen und CO2-Verrechnung bleiben

SPERRE = date(2035, 12, 31)
PDF = b'%PDF-1.4 test'
FOLGE = 'Seine Abrechnungen lassen sich deshalb nicht löschen.'


def _pdf(name):
    """Legt eine Datei in den Belegordner der Fixture; (relativer Pfad, Datei)."""
    from app import nas_handler

    relativ = f'2025/{name}.pdf'
    datei = Path(nas_handler.nas_mount_path) / relativ
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_bytes(PDF)
    return relativ, datei


def _abrechnung(mieter, kurz, ursprung_id=None):
    """Festgesetzte Abrechnung 2024 mit einer Version und beiden PDF-Fassungen."""
    einfach, datei_einfach = _pdf(f'{kurz}-einfach')
    detailliert, datei_detailliert = _pdf(f'{kurz}-detailliert')
    bericht = TenantBillingReport(
        tenant_id=mieter.id, start_date=date(2024, 1, 1), end_date=date(2024, 12, 31),
        created_at=date(2025, 5, 1), frist_ende=date(2025, 12, 31),
        document_path=einfach, document_path_detailed=detailliert,
        art='nachberechnung' if ursprung_id else 'abrechnung', ursprung_id=ursprung_id)
    db.session.add(bericht)
    db.session.flush()
    db.session.add(BillingReportVersion(
        report_id=bericht.id, nummer=1, eingangsdaten={'fall': 'test'},
        ergebnis={'total_amount': '100.00'}, software_version='test',
        regel_version='test', erstellt_am=date(2025, 5, 1)))
    db.session.commit()
    return bericht.id, [datei_einfach, datei_detailliert]


def _haus():
    """Mieter Eins in W1 und Mieterin Zwei in W2, je eine Abrechnung für 2024."""
    haus = f.house('Testhaus Nachtweg')
    eins = f.tenant(f.apt(haus, 'W1', 50), 'Mieter Eins',
                    date(2024, 1, 1), date(2024, 12, 31))
    zwei = f.tenant(f.apt(haus, 'W2', 45), 'Mieterin Zwei', date(2024, 1, 1))
    bericht_eins, dateien_eins = _abrechnung(eins, 'eins')
    bericht_zwei, dateien_zwei = _abrechnung(zwei, 'zwei')
    return {'eins': eins.id, 'zwei': zwei.id,
            'bericht_eins': bericht_eins, 'dateien_eins': dateien_eins,
            'bericht_zwei': bericht_zwei, 'dateien_zwei': dateien_zwei}


def _sperren(client, mieter_id):
    """Löscht den Mieter über die App; die Abrechnung hält ihn gesperrt fest."""
    antwort = client.delete(f'/api/tenants/{mieter_id}')
    assert antwort.status_code == 200, antwort.get_json()
    db.session.expire_all()
    assert db.session.get(Tenant, mieter_id).gesperrt_bis == SPERRE


def _stand(bericht_id):
    """Zeile und Versionen der Abrechnung, frisch aus der DB; None ohne Zeile."""
    db.session.expire_all()
    b = db.session.get(TenantBillingReport, bericht_id)
    if b is None:
        return None
    return {
        'zeile': (b.tenant_id, b.start_date, b.end_date, b.created_at, b.frist_ende,
                  b.document_path, b.document_path_detailed, b.art, b.ursprung_id),
        'versionen': [(v.id, v.nummer, v.eingangsdaten, v.ergebnis)
                      for v in b.versionen],
    }


def _pruefe_absage(antwort):
    assert antwort.status_code == 409, antwort.get_data(as_text=True)
    text = antwort.get_json()['error']
    assert '31.12.2035' in text
    assert text.endswith(FOLGE)
    # R-DSGVO-02: der gesperrte Mieter erscheint nirgends mit Namen.
    assert 'Mieter Eins' not in text


def test_absage_nennt_sperrdatum_und_laesst_zeile_version_und_dateien(
        auth_client, app_ctx):
    d = _haus()
    _sperren(auth_client, d['eins'])
    vorher = _stand(d['bericht_eins'])
    assert len(vorher['versionen']) == 1

    antwort = auth_client.delete(f"/api/billing/reports/{d['bericht_eins']}")

    assert _stand(d['bericht_eins']) == vorher
    assert [datei.read_bytes() for datei in d['dateien_eins']] == [PDF, PDF]
    assert db.session.get(Tenant, d['eins']).gesperrt_bis == SPERRE
    _pruefe_absage(antwort)


def test_verrechneter_co2_antrag_bleibt_nach_der_absage_verrechnet(
        auth_client, app_ctx):
    d = _haus()
    antrag = CO2Erstattungsantrag(
        tenant_id=d['eins'], liefer_beginn=date(2024, 1, 1),
        liefer_ende=date(2024, 12, 31), emission_kg=Decimal('950'),
        co2_kosten=Decimal('60.00'), anzeige_datum=date(2025, 3, 1),
        verrechnet_in_id=d['bericht_eins'])
    db.session.add(antrag)
    db.session.commit()
    antrag_id = antrag.id
    _sperren(auth_client, d['eins'])

    antwort = auth_client.delete(f"/api/billing/reports/{d['bericht_eins']}")

    db.session.expire_all()
    assert (db.session.get(CO2Erstattungsantrag, antrag_id).verrechnet_in_id
            == d['bericht_eins'])
    _pruefe_absage(antwort)


def test_original_und_nachberechnung_nennen_beide_die_sperre(auth_client, app_ctx):
    """Der Rat „zuerst die Nachberechnung“ führte nur zur nächsten Absage."""
    d = _haus()
    nach_id, dateien_nach = _abrechnung(
        db.session.get(Tenant, d['eins']), 'eins-nach', ursprung_id=d['bericht_eins'])
    _sperren(auth_client, d['eins'])

    for bericht_id in (d['bericht_eins'], nach_id):
        antwort = auth_client.delete(f'/api/billing/reports/{bericht_id}')
        _pruefe_absage(antwort)
        assert 'Nachberechnung' not in antwort.get_json()['error']
        assert _stand(bericht_id) is not None
    assert all(datei.exists() for datei in d['dateien_eins'] + dateien_nach)


# --- Gegenproben -------------------------------------------------------------


def test_gegenprobe_abrechnung_der_aktiven_mieterin_laesst_sich_loeschen(
        auth_client, app_ctx):
    d = _haus()
    _sperren(auth_client, d['eins'])

    antwort = auth_client.delete(f"/api/billing/reports/{d['bericht_zwei']}")

    assert antwort.status_code == 200, antwort.get_json()
    assert antwort.get_json() == {'message': 'Abrechnung erfolgreich gelöscht'}
    assert _stand(d['bericht_zwei']) is None
    assert not any(datei.exists() for datei in d['dateien_zwei'])
    # Die Abrechnung des gesperrten Nachbarn bleibt davon unberührt.
    assert _stand(d['bericht_eins']) is not None
    assert all(datei.exists() for datei in d['dateien_eins'])


def test_gegenprobe_aktives_original_mit_nachberechnung_behaelt_den_rat(
        auth_client, app_ctx):
    d = _haus()
    _abrechnung(db.session.get(Tenant, d['zwei']), 'zwei-nach',
                ursprung_id=d['bericht_zwei'])

    antwort = auth_client.delete(f"/api/billing/reports/{d['bericht_zwei']}")

    assert antwort.status_code == 409
    assert antwort.get_json() == {
        'error': 'Zu dieser Abrechnung gibt es eine Nachberechnung. '
                 'Löschen Sie zuerst die Nachberechnung.'}
    assert _stand(d['bericht_zwei']) is not None
    assert all(datei.exists() for datei in d['dateien_zwei'])


def test_gegenprobe_unbekannte_kennung_und_ohne_anmeldung(auth_client, anon_client):
    d = _haus()
    _sperren(auth_client, d['eins'])
    unbekannt = d['bericht_zwei'] + 1

    assert auth_client.delete(f'/api/billing/reports/{unbekannt}').status_code == 404
    assert anon_client.delete(
        f"/api/billing/reports/{d['bericht_eins']}").status_code == 401
    assert TenantBillingReport.query.count() == 2


def test_gegenprobe_fristloeschung_entfernt_alles_nach_ablauf(auth_client, app_ctx):
    """Der einzige vorgesehene Löschweg geht nicht über die vier Routen."""
    from nebenkostenfix import mieter_daten

    d = _haus()
    f.haushalt(db.session.get(Tenant, d['eins']), date(2024, 1, 1), 3)
    db.session.add(VorauszahlungSoll(tenant_id=d['eins'], gueltig_ab=date(2024, 1, 1),
                                     betrag=Decimal('80.00')))
    db.session.add(KaltmieteSoll(tenant_id=d['eins'], gueltig_ab=date(2024, 1, 1),
                                 betrag=Decimal('500.00'), indexmiete=False))
    db.session.commit()
    _sperren(auth_client, d['eins'])

    assert mieter_daten.abgelaufene_loeschen(SPERRE) == 0
    assert _stand(d['bericht_eins']) is not None

    assert mieter_daten.abgelaufene_loeschen(date(2036, 1, 1)) == 1

    db.session.expire_all()
    assert db.session.get(Tenant, d['eins']) is None
    assert not any(datei.exists() for datei in d['dateien_eins'])
    for modell in (TenantBillingReport, Haushaltsgroesse, VorauszahlungSoll,
                   KaltmieteSoll):
        assert modell.query.filter_by(tenant_id=d['eins']).count() == 0, modell
    assert BillingReportVersion.query.filter_by(
        report_id=d['bericht_eins']).count() == 0
    assert _stand(d['bericht_zwei']) is not None
    assert all(datei.exists() for datei in d['dateien_zwei'])
