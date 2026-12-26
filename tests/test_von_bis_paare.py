"""Von-bis-Paare: Ein Ende vor dem Beginn wird an jeder Eingabe abgewiesen.

Ein umgedrehter Zeitraum hat null Tage. Wo er durchkommt, fehlt still etwas:
Die Abrechnung eines Mieters vom 31.12. bis zum 01.01. desselben Jahres wurde
mit 0,00 € festgesetzt. Rechnungen prüft ``test_nacht_rechnung_ende_vor_beginn``.

Alle Werte sind erfunden.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

import billing_factories as f
from nebenkostenfix.models import CostInvoice, Meter, Tenant, TenantBillingReport

WEGE = ('preflight', 'generate', 'finalize')


@pytest.fixture
def bestand(auth_client):
    """Mieter seit 2024 mit einer Rechnung und einem Wohnungszähler."""
    haus = f.house('Testhaus Zeitweg')
    wohnung = f.apt(haus, 'W1', 50)
    mieter = f.tenant(wohnung, 'Mieter Eins', date(2024, 1, 1))
    f.invoice(haus, f.category('Grundsteuer'), 1200, date(2025, 1, 1), date(2025, 12, 31))
    zaehler = f.meter(haus, f.category('Kaltwasser'), 'Z-1', is_main=False, apartment=wohnung)
    f.reading(zaehler, date(2024, 12, 31), 10)
    f.reading(zaehler, date(2025, 12, 31), 40)
    return {'mieter': mieter.id, 'wohnung': wohnung.id, 'zaehler': zaehler.id}


def _abgewiesen(antwort, feld):
    assert antwort.status_code == 400, (
        f'angenommen: {antwort.status_code} {antwort.get_data(as_text=True)[:300]}')
    assert antwort.get_json()['feld'] == feld, antwort.get_json()


# --- Abrechnungszeitraum --------------------------------------------------

@pytest.mark.parametrize('weg', WEGE)
def test_abrechnung_mit_ende_vor_beginn_wird_abgewiesen(auth_client, bestand, weg):
    antwort = auth_client.post(f'/api/billing/{weg}', json={
        'tenant_id': bestand['mieter'], 'start_date': '2025-12-31', 'end_date': '2025-01-01'})

    _abgewiesen(antwort, 'end_date')
    assert '31.12.2025' in antwort.get_json()['error']
    assert '01.01.2025' in antwort.get_json()['error']
    assert TenantBillingReport.query.count() == 0


@pytest.mark.parametrize('weg', WEGE)
def test_abrechnung_mit_beginn_in_der_zukunft_wird_abgewiesen(auth_client, bestand, weg):
    """Das Ende wird auf heute gekürzt und läge damit wieder vor dem Beginn."""
    beginn = date.today() + timedelta(days=1)
    antwort = auth_client.post(f'/api/billing/{weg}', json={
        'tenant_id': bestand['mieter'], 'start_date': beginn.isoformat(),
        'end_date': (beginn + timedelta(days=364)).isoformat()})

    _abgewiesen(antwort, 'start_date')
    assert f'{beginn:%d.%m.%Y}' in antwort.get_json()['error']
    assert TenantBillingReport.query.count() == 0


@pytest.mark.parametrize('weg', WEGE)
def test_abrechnung_ueber_einen_tag_geht_weiter(auth_client, bestand, weg):
    antwort = auth_client.post(f'/api/billing/{weg}', json={
        'tenant_id': bestand['mieter'], 'start_date': '2025-03-01', 'end_date': '2025-03-01'})

    assert antwort.status_code in (200, 201), antwort.get_data(as_text=True)


# --- Schon abgesicherte Paare ---------------------------------------------

def test_mieter_auszug_vor_einzug(auth_client, bestand):
    _abgewiesen(auth_client.post('/api/tenants', json={
        'apartment_id': bestand['wohnung'], 'name': 'Mieter Zwei',
        'move_in_date': '2025-06-01', 'move_out_date': '2025-05-01'}), 'move_out_date')
    _abgewiesen(auth_client.put(f'/api/tenants/{bestand["mieter"]}', json={
        'move_out_date': '2023-05-01'}), 'move_out_date')


@pytest.mark.parametrize('art, zeile, meldung', [
    ('mieter', {'immobilie': 'Testhaus Zeitweg', 'wohnung': 'W1', 'name': 'Mieter Zwei',
                'einzug': '01.06.2025', 'auszug': '01.05.2025'},
     'Auszug: liegt vor dem Einzug.'),
    ('rechnungen', {'immobilie': 'Testhaus Zeitweg', 'kostenart': 'Grundsteuer',
                    'betrag': '100,00', 'von': '31.12.2025', 'bis': '01.01.2025',
                    'rechnungsnummer': 'IMP-1'},
     'Zeitraum bis: liegt vor dem Beginn.')])
def test_tabellenimport(auth_client, bestand, art, zeile, meldung):
    vorher = Tenant.query.count(), CostInvoice.query.count()

    antwort = auth_client.post(f'/api/import/{art}/tabelle', json={
        'uebernehmen': True, 'zeilen': [zeile]})

    assert meldung in json.dumps(antwort.get_json(), ensure_ascii=False)
    assert (Tenant.query.count(), CostInvoice.query.count()) == vorher


def test_co2_lieferzeitraum(auth_client, bestand):
    _abgewiesen(auth_client.post(f'/api/tenants/{bestand["mieter"]}/co2_erstattungen', json={
        'liefer_beginn': '2025-12-31', 'liefer_ende': '2025-01-01', 'emission_kg': 1,
        'co2_kosten': 1, 'anzeige_datum': '2025-12-31'}), 'liefer_ende')


def test_zahlungsserie(auth_client, bestand):
    _abgewiesen(auth_client.post('/api/payments', json={
        'tenant_id': bestand['mieter'], 'amount': 100, 'type': 'Miete',
        'payment_date': '2025-06-01', 'is_recurring': True, 'end_date': '2025-05-01'}),
        'end_date')


@pytest.mark.parametrize('weg, werte', [
    ('vorauszahlung_soll', {'betrag': 100}), ('kaltmiete_soll', {'betrag': 100}),
    ('haushaltsgroessen', {'personenanzahl': 2})])
def test_stichtag_vor_dem_einzug(auth_client, bestand, weg, werte):
    _abgewiesen(auth_client.post(f'/api/tenants/{bestand["mieter"]}/{weg}', json={
        'gueltig_ab': '2023-01-01', **werte}), 'gueltig_ab')


def test_zaehlerwechsel_trennt_alte_und_neue_staende(auth_client, bestand):
    alt = bestand['zaehler']
    wechsel = {'endstand': 43, 'anfangsstand': 0, 'meter_number': 'Z-2'}
    _abgewiesen(auth_client.post(f'/api/meters/{alt}/wechsel', json={
        'datum': '2025-06-01', **wechsel}), 'datum')
    antwort = auth_client.post(f'/api/meters/{alt}/wechsel', json={
        'datum': '2026-01-31', **wechsel})
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    neu = Meter.query.filter_by(ersetzt_id=alt).one().id

    _abgewiesen(auth_client.post('/api/readings', json={
        'meter_id': neu, 'reading_date': '2025-06-01', 'value': 5}), 'reading_date')
    _abgewiesen(auth_client.post('/api/readings', json={
        'meter_id': alt, 'reading_date': '2026-03-01', 'value': 50}), 'reading_date')
