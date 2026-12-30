"""Die Abrechnungsfrist nach einem Auszug mitten im Abrechnungsjahr.

§ 556 Abs. 3 S. 2 BGB knüpft an das Ende des Abrechnungszeitraums an. Der
gehört zum Haus, ein Auszug verkürzt nur den Anteil des Mieters daran. Die App
rechnete ab dem Auszugstag und meldete die Frist bis zu elf Monate zu früh als
verpasst, während die Jahresansicht desselben Hauses das richtige Datum nannte.
"""

from __future__ import annotations

from datetime import date

import pytest

from nebenkostenfix import frist
from nebenkostenfix.frist import KENNUNG_VERPASST, KENNUNG_ZUSTELLUNG, frist_ende
from nebenkostenfix.jahresabrechnung import stand as jahresstand
from nebenkostenfix.models import TenantBillingReport, db
from nebenkostenfix.zeitraumvorschlag import fristbezug, vorschlag
from tests import billing_factories as f

AUSZUG = date(2025, 3, 31)
HERBST = date(2026, 10, 15)


def _haus(beginn=None, einzug=date(2020, 1, 1), auszug=AUSZUG, jahr=2025):
    prop = f.house('Fristhaus')
    prop.abrechnungsjahr_beginn = beginn
    mieter = f.tenant(f.apt(prop, 'EG', 50.0), 'Anna Auszug', move_in=einzug, move_out=auszug)
    kat = f.category('Müllabfuhr')
    f.profile(mieter, kat, 'qm')
    f.invoice(prop, kat, 100.0, start=date(jahr, 1, 1), end=date(jahr, 12, 31))
    db.session.commit()
    return prop, mieter


def _alter_bericht(jahr):
    """Mit dem alten Stand erstellt: gespeichert ist die Frist ab dem Auszug."""
    auszug = date(jahr, 3, 31)
    _, mieter = _haus(auszug=auszug)
    bericht = TenantBillingReport(
        tenant_id=mieter.id, start_date=date(jahr, 1, 1), end_date=auszug,
        frist_ende=frist_ende(auszug), created_at=date(jahr, 4, 1))
    db.session.add(bericht)
    db.session.commit()
    return bericht


@pytest.mark.parametrize('beginn, auszug, von, bis, erwartet', [
    (None, AUSZUG, date(2025, 1, 1), AUSZUG, date(2025, 12, 31)),
    ('07-01', AUSZUG, date(2024, 7, 1), AUSZUG, date(2025, 6, 30)),
    ('03-01', date(2023, 9, 30), date(2023, 3, 1), date(2023, 9, 30), date(2024, 2, 29)),
    # Auszug am Jahresende: nichts zu verlängern.
    (None, date(2025, 12, 31), date(2025, 1, 1), date(2025, 12, 31), date(2025, 12, 31)),
    # Endet der Zeitraum nicht mit dem Auszug, hat ihn der Vermieter so gewählt.
    (None, None, date(2025, 1, 1), AUSZUG, AUSZUG),
    (None, date(2025, 5, 31), date(2025, 1, 1), AUSZUG, AUSZUG),
    # Über den Jahreswechsel: für den älteren Teil liefe die Frist sonst zu lang.
    (None, AUSZUG, date(2024, 9, 1), AUSZUG, AUSZUG),
])
def test_fristbezug(app_ctx, beginn, auszug, von, bis, erwartet):
    _, mieter = _haus(beginn, auszug=auszug)
    assert fristbezug(mieter, von, bis) == erwartet


def test_vorschlag_und_jahresansicht_nennen_dasselbe_fristende(app_ctx):
    prop, mieter = _haus(einzug=date(2025, 1, 1))

    assert vorschlag(mieter.id, HERBST)['gruende'][-1] == (
        'Zustellen bis spätestens 31.12.2026 (§ 556 Abs. 3 BGB).')
    assert jahresstand(prop.id, 2025, HERBST)['frist_ende'] == '2026-12-31'


def _auftrag(mieter):
    return {'tenant_id': mieter.id, 'start_date': '2025-01-01', 'end_date': AUSZUG.isoformat()}


def test_im_herbst_nach_dem_auszug_ist_die_frist_nicht_verpasst(auth_client, app_ctx, monkeypatch):
    monkeypatch.setattr(frist, '_heute', lambda: HERBST)
    _, mieter = _haus()

    vorpruefung = auth_client.post('/api/billing/preflight', json=_auftrag(mieter)).get_json()
    assert 'Frist' not in [k.get('category') for k in vorpruefung['checks']]
    assert KENNUNG_VERPASST not in str(vorpruefung)

    antwort = auth_client.post('/api/billing/finalize', json=_auftrag(mieter))
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    assert KENNUNG_VERPASST not in antwort.get_data(as_text=True)
    assert TenantBillingReport.query.one().frist_ende == date(2026, 12, 31)


def test_nach_dem_jahresende_plus_zwoelf_monaten_bleibt_die_warnung(
        auth_client, app_ctx, monkeypatch):
    monkeypatch.setattr(frist, '_heute', lambda: date(2027, 1, 1))
    _, mieter = _haus()
    assert KENNUNG_VERPASST in str(
        auth_client.post('/api/billing/preflight', json=_auftrag(mieter)).get_json())


@pytest.mark.parametrize('zugang, gewarnt', [('2025-10-15', False), ('2026-01-01', True)])
def test_zustellung_einer_frueher_erstellten_abrechnung(auth_client, app_ctx, zugang, gewarnt):
    """Das gespeicherte, zu frühe Fristende einer alten Abrechnung zählt nicht."""
    bericht = _alter_bericht(2024)

    koerper = auth_client.post(f'/api/billing/reports/{bericht.id}/zustellung',
                               json={'zugestellt_am': zugang}).get_json()

    assert koerper['frist_ende'] == '2025-12-31'
    assert (KENNUNG_ZUSTELLUNG in str(koerper['warnung'])) is gewarnt


def test_einzelansicht_und_kalender_zeigen_bei_alten_abrechnungen_das_richtige_ende(
        auth_client, app_ctx):
    jahr = date.today().year
    auszug = date(jahr, 3, 31)
    _, mieter = _haus(auszug=auszug, jahr=jahr)
    antwort = auth_client.post('/api/billing/finalize', json={
        'tenant_id': mieter.id, 'start_date': f'{jahr}-01-01', 'end_date': auszug.isoformat()})
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    bericht = TenantBillingReport.query.one()
    bericht.frist_ende = frist_ende(auszug)  # so gespeichert bis 0.27.0
    db.session.commit()

    for pfad in (f'/api/billing/reports/{bericht.id}/details', '/api/fristen'):
        text = auth_client.get(pfad).get_data(as_text=True)
        assert f'{jahr + 1}-12-31' in text, pfad
        assert f'{jahr + 1}-03-31' not in text, pfad


@pytest.mark.parametrize('auszug, beginn, erwartet', [
    (None, None, '2025-03-31'),
    (date(2024, 6, 30), None, '2025-03-31'),
    (date(2024, 3, 31), '07-01', '2025-06-30'),
])
def test_berichtigte_stammdaten_lassen_kein_zu_spaetes_ende_stehen(
        auth_client, app_ctx, auszug, beginn, erwartet):
    """Ein zu spätes Datum kostete den Vermieter die Nachforderung."""
    bericht = _alter_bericht(2024)
    bericht.frist_ende = date(2025, 12, 31)
    bericht.tenant.move_out_date = auszug
    bericht.tenant.apartment.property.abrechnungsjahr_beginn = beginn
    db.session.commit()

    koerper = auth_client.post(f'/api/billing/reports/{bericht.id}/zustellung',
                               json={'zugestellt_am': '2025-08-01'}).get_json()

    assert koerper['frist_ende'] == erwartet
    assert KENNUNG_ZUSTELLUNG in koerper['warnung']
