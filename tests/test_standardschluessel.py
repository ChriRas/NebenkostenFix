"""Standard-Umlageschlüssel je Kostenart (#88).

Es gilt der Reihe nach: der Eintrag im Kostenprofil des Mieters, der Standard
der Kostenart, sonst die Wohnfläche. Alle Daten sind erfunden.

Das Haus hat zwei Wohnungen mit 50 und 150 m². 1.200 € ergeben nach
Wohnfläche 300 € und 900 €, nach Wohneinheiten je 600 €.
"""
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nebenkostenfix.abrechnungsart import ALS_STANDARD, ARTEN
from nebenkostenfix.billing_engine import BillingEngine
from nebenkostenfix.models import CostCategory, Tenant, TenantCostProfile, db
from nebenkostenfix.rechenkern import BillingDataError
from nebenkostenfix.zeitraumvorschlag import im_profil_umgelegt
from tests import billing_factories as f
from tests.test_zugriffsschluessel_oberflaeche import _funktionsrumpf, _node, braucht_node

WURZEL = Path(__file__).resolve().parent.parent
BEGINN, ENDE = date(2025, 1, 1), date(2025, 12, 31)


@pytest.fixture
def haus(auth_client):
    h = f.house()
    a = f.tenant(f.apt(h, 'A', 50), 'Mieter A', date(2020, 1, 1))
    b = f.tenant(f.apt(h, 'B', 150), 'Mieter B', date(2020, 1, 1))
    kat = f.category('Hauswart')
    f.invoice(h, kat, 1200, BEGINN, ENDE)
    return a, b, kat


def _betraege(*mieter):
    db.session.expire_all()
    return [BillingEngine(m.id, str(BEGINN), str(ENDE)).calculate_bill()['total_amount']
            for m in mieter]


def _standard(client, kat, art):
    return client.put(f'/api/categories/{kat.id}', json={'allocation_method': art})


# --- Rangfolge ---------------------------------------------------------------

def test_ohne_eintrag_und_ohne_standard_gilt_die_wohnflaeche(haus):
    a, b, _ = haus
    assert _betraege(a, b) == [Decimal('300.00'), Decimal('900.00')]


def test_standard_gilt_fuer_mieter_ohne_eigenen_eintrag(auth_client, haus):
    a, b, kat = haus
    assert _standard(auth_client, kat, 'einheit').status_code == 200
    assert _betraege(a, b) == [Decimal('600.00'), Decimal('600.00')]


def test_eintrag_beim_mieter_geht_dem_standard_vor(auth_client, haus):
    a, b, kat = haus
    _standard(auth_client, kat, 'einheit')
    f.profile(a, kat, 'qm')
    assert _betraege(a, b) == [Decimal('300.00'), Decimal('600.00')]

    # Ohne den Eintrag gilt wieder der Standard.
    assert auth_client.post(f'/api/tenants/{a.id}/profiles', json={}).status_code == 200
    assert _betraege(a, b) == [Decimal('600.00'), Decimal('600.00')]


def test_standard_gilt_auch_fuer_neu_angelegte_mieter(auth_client, haus):
    a, b, kat = haus
    _standard(auth_client, kat, 'einheit')
    neu = f.tenant(f.apt(a.apartment.property, 'C', 200), 'Mieter C', date(2020, 1, 1))
    assert _betraege(a, b, neu) == [Decimal('400.00')] * 3


def test_prozent_beim_nachbarn_und_standard_bleiben_unvereinbar(auth_client, haus):
    a, b, kat = haus
    _standard(auth_client, kat, 'einheit')
    db.session.add(TenantCostProfile(tenant_id=a.id, category_id=kat.id,
                                     billing_type='prozent', percentage=40))
    db.session.commit()
    with pytest.raises(BillingDataError, match='sind im selben Zeitraum gemischt'):
        _betraege(a)


# --- Standard festlegen ------------------------------------------------------

@pytest.mark.parametrize('art', ['prozent', 'ignoriert', 'verbrauch'])
def test_als_standard_abgelehnt(auth_client, haus, art):
    """Ein Prozentsatz und „nicht berechnet“ gehören zu einem Mieter."""
    kat = haus[2]
    antwort = _standard(auth_client, kat, art)
    assert antwort.status_code == 400
    assert antwort.get_json()['feld'] == 'allocation_method'
    neu = auth_client.post('/api/categories', json={
        'name': 'Quartierservice', 'betrkv_nr': 14, 'allocation_method': art})
    assert neu.status_code == 400
    assert db.session.get(CostCategory, kat.id).allocation_method == 'qm'


@pytest.mark.parametrize('art', ['prozent', 'ignoriert', 'verbrauch'])
def test_die_datenbank_lehnt_denselben_standard_ab(haus, art):
    with pytest.raises(IntegrityError):
        db.session.execute(text('UPDATE cost_categories SET allocation_method = :a'), {'a': art})
    db.session.rollback()


def test_mit_rechnung_ist_der_standard_aenderbar_die_nummer_nicht(auth_client, haus):
    kat = haus[2]
    antwort = auth_client.put(f'/api/categories/{kat.id}', json={
        'allocation_method': 'einheit', 'betrkv_nr': 17})
    assert antwort.status_code == 409
    db.session.expire_all()
    assert kat.allocation_method == 'qm'  # Absage heißt: nichts gespeichert

    assert _standard(auth_client, kat, 'einheit').status_code == 200


def test_standard_geht_auch_fuer_heizkosten(auth_client):
    """Nr. 4 bis 6 sind für eigene Kostenarten gesperrt, der Standard nicht."""
    heizung = f.category('Heizung')
    assert _standard(auth_client, heizung, 'personen').status_code == 200
    assert auth_client.put(f'/api/categories/{heizung.id}',
                           json={'requires_meter': True}).status_code == 400


def test_neue_datenbank_beginnt_ueberall_mit_wohnflaeche(auth_client):
    """Sonst rechnete eine neue Installation anders als eine bestehende."""
    assert {k['allocation_method'] for k in auth_client.get('/api/categories').get_json()} == {'qm'}


def test_festgesetzte_abrechnung_bleibt_gleich(auth_client, haus):
    a, _, kat = haus
    antwort = auth_client.post('/api/billing/finalize', json={
        'tenant_id': a.id, 'start_date': str(BEGINN), 'end_date': str(ENDE)})
    assert antwort.status_code in (200, 201), antwort.get_json()

    def gespeichert():
        db.session.expire_all()
        bericht, = db.session.get(Tenant, a.id).billing_reports
        return [(v.eingangsdaten, v.ergebnis) for v in bericht.versionen]
    vorher = gespeichert()
    assert len(vorher) == 1
    _standard(auth_client, kat, 'einheit')
    assert gespeichert() == vorher


# --- Bisherige Schnittstelle ---------------------------------------------------

def test_profile_lesen_und_speichern_wie_bisher(auth_client, haus):
    """Ein Programm, das alle Kostenarten schickt und liest, merkt nichts."""
    a, _, kat = haus
    _standard(auth_client, kat, 'einheit')
    pfad = f'/api/tenants/{a.id}/profiles'
    assert auth_client.get(pfad).get_json() == {}
    assert auth_client.post(pfad, json={str(kat.id): 'qm'}).status_code == 200
    assert auth_client.get(pfad).get_json() == {str(kat.id): 'qm'}


# --- Auf Standard zurücksetzen -------------------------------------------------

def test_eigene_eintraege_nennt_mieter_haus_und_schluessel(auth_client, haus):
    a, b, kat = haus
    f.profile(a, kat, 'qm')
    f.profile(b, kat, 'ignoriert')
    f.profile(b, f.category('Gartenpflege'), 'personen')
    antwort = auth_client.get(f'/api/categories/{kat.id}/eintraege')
    assert antwort.status_code == 200
    assert antwort.get_json() == [
        {'tenant_id': a.id, 'mieter': 'Mieter A', 'immobilie': a.apartment.property.name,
         'wohnung': 'A', 'auszug': None, 'billing_type': 'qm', 'percentage': None},
        {'tenant_id': b.id, 'mieter': 'Mieter B', 'immobilie': b.apartment.property.name,
         'wohnung': 'B', 'auszug': None, 'billing_type': 'ignoriert', 'percentage': None},
    ]


def test_zuruecksetzen_trifft_nur_die_genannten_mieter(auth_client, haus):
    a, b, kat = haus
    garten = f.category('Gartenpflege')
    f.profile(a, kat, 'qm')
    f.profile(a, garten, 'personen')
    f.profile(b, kat, 'qm')
    _standard(auth_client, kat, 'einheit')

    antwort = auth_client.post(f'/api/categories/{kat.id}/zuruecksetzen',
                               json={'eintraege': {a.id: 'qm'}})
    assert (antwort.status_code, antwort.get_json()['anzahl']) == (200, 1)
    assert {(p.tenant_id, p.category_id) for p in TenantCostProfile.query} == {
        (a.id, garten.id), (b.id, kat.id)}
    assert _betraege(a, b) == [Decimal('600.00'), Decimal('900.00')]


@pytest.mark.parametrize('rumpf', [{}, {'eintraege': {}}, {'eintraege': 'alle'},
                                   {'eintraege': {'x': 'qm'}}, [1]])
def test_zuruecksetzen_ohne_auswahl_aendert_nichts(auth_client, haus, rumpf):
    a, _, kat = haus
    f.profile(a, kat, 'qm')
    assert auth_client.post(f'/api/categories/{kat.id}/zuruecksetzen',
                            json=rumpf).status_code == 400
    assert TenantCostProfile.query.count() == 1


def test_zuruecksetzen_nur_wie_in_der_vorschau_gesehen(auth_client, haus):
    """Ein zweites Gerät hat den Eintrag geändert: dann bleibt alles stehen."""
    a, b, kat = haus
    f.profile(a, kat, 'qm')
    f.profile(b, kat, 'ignoriert')
    antwort = auth_client.post(f'/api/categories/{kat.id}/zuruecksetzen',
                               json={'eintraege': {a.id: 'qm', b.id: 'qm'}})
    assert antwort.status_code == 409
    assert TenantCostProfile.query.count() == 2


def test_gesperrte_mietverhaeltnisse_bleiben_unberuehrt(auth_client, haus):
    a, _, kat = haus
    f.profile(a, kat, 'qm')
    a.gesperrt_bis = date(2099, 12, 31)
    db.session.commit()
    assert auth_client.get(f'/api/categories/{kat.id}/eintraege').get_json() == []
    antwort = auth_client.post(f'/api/categories/{kat.id}/zuruecksetzen',
                               json={'eintraege': {a.id: 'qm'}})
    assert antwort.status_code == 409
    assert TenantCostProfile.query.count() == 1


# --- Stellen neben der Abrechnung ------------------------------------------------

def test_fehlender_wohnungszaehler_faellt_auch_beim_standard_auf(auth_client, haus):
    a, _, _ = haus
    wasser = f.category('Wasserversorgung')
    f.meter(a.apartment.property, wasser, 'HZ-1', is_main=True)
    pfad = f'/api/analytics/data-quality/{a.apartment.property_id}'

    def warnungen():
        return [w for w in auth_client.get(pfad).get_json()['warnings']
                if 'Wasserversorgung' in str(w)]
    assert warnungen() == []
    _standard(auth_client, wasser, 'direkt')
    assert len(warnungen()) == 2


def test_standard_mahnt_keine_rechnung_in_anderen_haeusern_an(auth_client, haus):
    """Ein Standard gilt überall, die Kostenart fällt nicht überall an."""
    _standard(auth_client, f.category('Gartenpflege'), 'einheit')
    assert im_profil_umgelegt(haus[0].apartment.property_id, BEGINN, ENDE) == []


# --- Oberfläche -------------------------------------------------------------------

def test_auswahl_des_standards_bietet_genau_die_erlaubten_arten():
    seite = (WURZEL / 'static' / 'index.html').read_text(encoding='utf-8')
    anfang = seite.index('<select id="kategorie-standard"')
    auswahl = re.findall(r'<option value="([^"]*)">([^<]*)<',
                         seite[anfang:seite.index('</select>', anfang)])
    assert auswahl == [(a, ARTEN[a]) for a in ALS_STANDARD]


@braucht_node
def test_auf_standard_zuruecksetzen_und_speichern():
    """Prozentsatz und „nicht berechnet“ bleiben, Standard wird nicht gespeichert."""
    code = '''
const felder = {}; const gesendet = [];
const document = { getElementById: id => felder[id] = felder[id] ||
    { value: '', dataset: {}, classList: { remove() {} }, reportValidity: () => true } };
const fetch = async (pfad, opt) => { gesendet.push(JSON.parse(opt.body)); return { ok: true }; };
const updateProfilePercentageTotal = () => {}, toggleProfilePercentage = () => {};
const categories = [1, 2, 3, 4].map(id => ({ id }));
''' + ''.join(_funktionsrumpf(n) + '\n' for n in (
        'nurFuerDiesenMieter', 'profilAufStandard', 'closeCostProfileModal',
        'saveCostProfile')) + '''
['qm', 'prozent', 'ignoriert', ''].forEach((art, i) => {
    document.getElementById(`profile-cat-${i + 1}`).value = art; });
document.getElementById('profile-percentage-2').value = '40';
profilAufStandard();
const geaendert = document.getElementById('cost-profile-modal').dataset.geaendert;
saveCostProfile().then(() => console.log(JSON.stringify({ gesendet, geaendert })));
'''
    assert _node(code) == {'geaendert': '1', 'gesendet': [
        {'2': {'billing_type': 'prozent', 'percentage': '40'}, '3': 'ignoriert'}]}
