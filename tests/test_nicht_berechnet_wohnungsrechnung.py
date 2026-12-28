"""„Wird diesem Mieter nicht berechnet“ gilt auch für Rechnungen der Wohnung.

Befund: Steht eine Kostenart im Kostenprofil des Mieters auf „Wird diesem
Mieter nicht berechnet“ (``ignoriert``), verzichtet der Vermieter auf sie
(D-46). Bei einer Rechnung für das ganze Haus galt das; war die Rechnung
der Wohnung des Mieters zugeordnet, stand sie trotzdem mit 100 % auf der
Abrechnung.

Seitdem steht die Zeile in beiden Fällen gleich da: sichtbar, 0,00 EUR,
dieselbe Beschreibung, keine Unterposten, keine Zählerdetails. Wie bei der
Hausrechnung entsteht für den Verzicht keine Vermieterposition. Der
Leerstandsanteil des Vermieters und alle anderen Profile rechnen wie zuvor.

Alle Daten sind erfunden.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from nebenkostenfix.rechenkern import (
    Kategorie, Mieter, Rechnung, Stand, Vorgang, Wohnung, Zaehler, rechne)
from tests import billing_factories as f

BEGINN = date(2024, 1, 1)
ENDE = date(2024, 12, 31)
GARTEN = Kategorie(id=3, name='Gartenpflege', braucht_zaehler=False)
LINKS = Wohnung(id=1, name='EG links', qm=50.0)
RECHTS = Wohnung(id=2, name='EG rechts', qm=50.0)
ERIKA = Mieter(id=1, name='Erika Beispiel', einzug=date(2020, 1, 1), auszug=None, wohnung_id=1)
MAX = Mieter(id=2, name='Max Muster', einzug=date(2020, 1, 1), auszug=None, wohnung_id=2)
NICHT_BERECHNET = 'Ignoriert (Zahlt absolut nichts für diese Kategorie)'


def _rechnung(wohnung_id=None, betrag='1000.00', **felder):
    return Rechnung(**{'id': 1, 'kategorie': GARTEN, 'betrag': Decimal(betrag),
                       'beginn': BEGINN, 'ende': ENDE, 'wohnung_id': wohnung_id, **felder})


def _vorgang(art, rechnung, **felder):
    return Vorgang(**{
        'mieter': ERIKA, 'wohnung': LINKS, 'immobilie_id': 1, 'immobilie_name': 'Musterhaus',
        'beginn': BEGINN, 'ende': ENDE, 'wohnungen': (LINKS, RECHTS),
        'mieter_der_immobilie': (ERIKA, MAX),
        'profile': {} if art is None else {rechnung.kategorie.id: art},
        'rechnungen': (rechnung,), **felder})


@pytest.mark.parametrize('art, wohnung_id, erwartet', [
    ('qm', None, '500.00'),
    ('ignoriert', None, '0.00'),
    ('qm', 1, '1000.00'),
    ('ignoriert', 1, '0.00'),
])
def test_haus_und_wohnungsrechnung(art, wohnung_id, erwartet):
    ergebnis = rechne(_vorgang(art, _rechnung(wohnung_id)))
    assert ergebnis['total_amount'] == Decimal(erwartet)


def test_zeile_gleicht_der_einer_hausrechnung():
    haus = rechne(_vorgang('ignoriert', _rechnung()))
    wohnung = rechne(_vorgang('ignoriert', _rechnung(1)))
    [zeile] = wohnung['line_items']
    assert zeile['billing_type'] == 'ignoriert'
    assert zeile['description'] == NICHT_BERECHNET
    assert zeile['tenant_cost'] == Decimal('0.00')
    assert zeile['sub_items'] == []
    assert zeile['meter_details'] is None
    assert zeile['invoice_total_amount'] == Decimal('1000.00')
    assert zeile == haus['line_items'][0]
    # Der Verzicht erzeugt bei beiden keine Vermieterposition.
    assert wohnung['landlord_share'] == haus['landlord_share']
    assert wohnung['landlord_share']['positions'] == []


@pytest.mark.parametrize(
    'art', ['qm', 'personen', 'prozent', 'direkt', 'nur_allgemein', None])
def test_andere_profile_tragen_die_wohnungsrechnung_ganz(art):
    ergebnis = rechne(_vorgang(art, _rechnung(1)))
    [zeile] = ergebnis['line_items']
    assert zeile['tenant_cost'] == Decimal('1000.00')
    assert zeile['billing_type'] == 'direkt'
    assert zeile['description'].startswith('Direkt zugewiesen')


def test_gutschrift_bleibt_beim_vermieter():
    ergebnis = rechne(_vorgang('ignoriert', _rechnung(1, betrag='-200.00')))
    [zeile] = ergebnis['line_items']
    assert zeile['tenant_cost'] == Decimal('0.00')
    assert ergebnis['total_amount'] == Decimal('0.00')
    assert rechne(_vorgang('qm', _rechnung(1, betrag='-200.00')))[
        'total_amount'] == Decimal('-200.00')


def test_kein_lohnanteil_nach_35a():
    lohn = {'art_35a': 'haushaltsnah', 'lohnanteil': Decimal('400.00')}
    assert rechne(_vorgang('qm', _rechnung(1, **lohn)))['ausweis_35a'] is not None
    assert rechne(_vorgang('ignoriert', _rechnung(1, **lohn)))['ausweis_35a'] is None


def test_nachbar_sieht_die_rechnung_der_anderen_wohnung_nicht():
    ergebnis = rechne(_vorgang('ignoriert', _rechnung(1), mieter=MAX, wohnung=RECHTS))
    assert ergebnis['line_items'] == []
    assert ergebnis['total_amount'] == Decimal('0.00')


# -- Zähler, Teilzeitraum, Leerstand ----------------------------------------

GAS = Kategorie(id=5, name='Gas', braucht_zaehler=True)
EINZUG = date(2025, 4, 1)
JAHR = date(2025, 1, 1), date(2025, 12, 31)


def _gas(art, *, nachbar=False, vormieter=False, vom_einzug=True):
    """1200,00 EUR Gas für „EG links“: 300 bis zum 1. April, danach 900."""
    ich = replace(ERIKA, einzug=EINZUG)
    alle = (ich, MAX)
    if vormieter:
        alle += (Mieter(id=3, name='Paula Probe', einzug=date(2020, 1, 1),
                        auszug=EINZUG, wohnung_id=1),)
    zaehler = Zaehler(id=10, nummer='Z-10', kategorie_id=5, kategorie_name='Gas',
                      ist_hauptzaehler=False, immobilie_id=1, wohnung_id=1,
                      staende=(Stand(JAHR[0], 0.0), Stand(EINZUG, 300.0),
                               Stand(date(2026, 1, 1), 1200.0)))
    rechnung = _rechnung(1, betrag='1200.00', kategorie=GAS, beginn=JAHR[0], ende=JAHR[1])
    return _vorgang(
        art, rechnung, mieter=MAX if nachbar else ich, wohnung=RECHTS if nachbar else LINKS,
        beginn=EINZUG if vom_einzug and not nachbar else JAHR[0], ende=JAHR[1],
        mieter_der_immobilie=alle, zaehler=(zaehler,))


def test_teilzeitraum_mit_zaehler():
    direkt = rechne(_gas('direkt'))['line_items'][0]
    assert direkt['tenant_cost'] == Decimal('900.00')
    assert direkt['meter_details'] is not None

    [zeile] = rechne(_gas('ignoriert'))['line_items']
    assert zeile['tenant_cost'] == Decimal('0.00')
    assert zeile['description'] == NICHT_BERECHNET
    assert zeile['sub_items'] == []
    assert zeile['meter_details'] is None


def test_vormieter_nicht_berechnet_nachmieter_zahlt():
    vorgang = _gas('ignoriert', vormieter=True)
    paula = vorgang.mieter_der_immobilie[-1]
    vormieter = replace(vorgang, mieter=paula, beginn=JAHR[0], ende=date(2025, 3, 31))
    assert rechne(vormieter)['total_amount'] == Decimal('0.00')
    # Mit einem anderen Profil trägt der Vormieter seine 300.
    assert rechne(replace(vormieter, profile={GAS.id: 'qm'}))[
        'total_amount'] == Decimal('300.00')
    assert rechne(_gas('qm', vormieter=True))['total_amount'] == Decimal('900.00')


@pytest.mark.parametrize('nachbar', [False, True])
def test_leerstandsanteil_bleibt(nachbar):
    """Januar bis März leer: 300,00 EUR beim Vermieter, gleich welches Profil."""
    direkt = rechne(_gas('direkt', nachbar=nachbar, vom_einzug=False))['landlord_share']
    verzicht = rechne(_gas('ignoriert', nachbar=nachbar, vom_einzug=False))['landlord_share']
    assert verzicht['total_amount'] == Decimal('300.00')
    assert verzicht == direkt


# -- Gasetagenheizung: Zeile und CO2-Einstufung ------------------------------

def _heizung(id, name):
    return Kategorie(id=id, name=name, braucht_zaehler=False, betrkv_nr=4)


ETAGE, WARTUNG = _heizung(4, 'Gas Etagenheizung'), _heizung(9, 'Heizungswartung')


def _heizrechnung(id, wohnung_id, kategorie=ETAGE, kg='950'):
    return _rechnung(wohnung_id, betrag='1200.00', id=id, kategorie=kategorie,
                     beginn=JAHR[0], ende=JAHR[1], nummer=f'G-{id}',
                     co2_emission_kg=Decimal(kg), co2_kosten=Decimal('60.00'))


def _co2(rechnungen, profile, **felder):
    return rechne(_vorgang(None, rechnungen[0], beginn=JAHR[0], ende=JAHR[1],
                           profile=profile, rechnungen=rechnungen, **felder))


def _co2_positionen(ergebnis):
    return [p for p in ergebnis['landlord_share']['positions'] if 'CO2' in p['category']]


def test_gasetagenheizung_ohne_co2_abzug():
    ergebnis = _co2((_heizrechnung(1, 1), _heizrechnung(2, 2)), {ETAGE.id: 'ignoriert'})
    [zeile] = ergebnis['line_items']
    assert zeile['tenant_cost'] == Decimal('0.00')
    assert zeile['description'] == NICHT_BERECHNET
    assert ergebnis['co2'] is None
    assert _co2_positionen(ergebnis) == []
    assert not any('E-CO2-AUSWEIS-FEHLT' in w for w in ergebnis['warnings'])


def test_gasetagenheizung_nachbar_wird_wie_bisher_eingestuft():
    """Je Wohnung 950 kg auf 50 m²: 19,0 kg/m², Stufe 3, 20 % beim Vermieter."""
    ergebnis = _co2((_heizrechnung(1, 1), _heizrechnung(2, 2)), {},
                    mieter=MAX, wohnung=RECHTS)
    assert ergebnis['co2']['kg_pro_qm'] == 19.0
    assert ergebnis['co2']['wohnungen_anzahl'] == 2
    assert ergebnis['total_amount'] == Decimal('1188.00')


def test_gasetagenheizung_zeile_und_einstufung_passen_zusammen():
    """Nur eine von zwei Heizrechnungen der Wohnung ist nicht berechnet.

    Die Einstufung lässt sie aus; auch ihre Zeile trägt keinen CO2-Abzug.
    """
    ergebnis = _co2(
        (_heizrechnung(1, 1, kg='500'), _heizrechnung(2, 1, WARTUNG)),
        {ETAGE.id: 'ignoriert', WARTUNG.id: 'direkt'})
    zeilen = {z['invoice_id']: z for z in ergebnis['line_items']}
    assert zeilen[1]['tenant_cost'] == Decimal('0.00')
    assert zeilen[1]['description'] == NICHT_BERECHNET
    assert zeilen[2]['tenant_cost'] == Decimal('1188.00')
    assert [q['invoice_number'] for q in ergebnis['co2']['quellen']] == ['G-2']
    assert ergebnis['co2']['kg_pro_qm'] == 19.0
    assert [p['invoice_id'] for p in _co2_positionen(ergebnis)] == [2]
    assert ergebnis['landlord_share']['total_amount'] == Decimal('12.00')


# -- Der Weg über die Schnittstelle ------------------------------------------

ZEITRAUM = {'start_date': '2024-01-01', 'end_date': '2024-12-31'}


def _haus(art):
    garten = f.category('Gartenpflege')
    haus = f.house('Musterhaus')
    links = f.apt(haus, 'EG links', 50.0)
    f.tenant(f.apt(haus, 'EG rechts', 50.0), 'Max Muster')
    erika = f.tenant(links, 'Erika Beispiel')
    profil = f.profile(erika, garten, art)
    f.invoice(haus, garten, 1000.0, apartment=links)
    return erika.id, profil


def _festsetzen(client, mieter_id):
    antwort = client.post('/api/billing/finalize', json={'tenant_id': mieter_id, **ZEITRAUM})
    assert antwort.status_code in (200, 201), antwort.get_json()
    [bericht] = [b for b in client.get('/api/billing/reports').get_json()
                 if b['tenant_id'] == mieter_id]
    return bericht['id']


def _betrag(wert):
    return Decimal(str(wert)).quantize(Decimal('0.01'))


def test_abrechnung_ueber_die_schnittstelle(auth_client, app_ctx):
    """Vorschau, Festsetzen (mit PDF) und CSV: eine Zeile, 0,00 EUR."""
    mieter_id, _ = _haus('ignoriert')
    antwort = auth_client.post('/api/billing/generate', json={'tenant_id': mieter_id, **ZEITRAUM})
    assert antwort.status_code == 200, antwort.get_json()
    vorschau = antwort.get_json()
    [zeile] = vorschau['line_items']
    assert (zeile['billing_type'], zeile['description']) == ('ignoriert', NICHT_BERECHNET)
    assert _betrag(zeile['tenant_cost']) == _betrag(vorschau['total_amount']) == Decimal('0.00')

    bericht_id = _festsetzen(auth_client, mieter_id)
    csv = auth_client.get(f'/api/billing/reports/{bericht_id}/positionen.csv').get_data(as_text=True)
    [posten] = [z for z in csv.splitlines() if ';Position;' in z]
    assert 'Wird diesem Mieter nicht berechnet' in posten
    assert ';0,00;' in posten


def test_festgesetzte_abrechnung_bleibt(auth_client, app_ctx):
    """Der Schnappschuss behält 1.000,00 EUR, erst die Korrektur rechnet neu."""
    from nebenkostenfix.models import TenantBillingReport, db
    mieter_id, profil = _haus('qm')
    bericht_id = _festsetzen(auth_client, mieter_id)
    profil.billing_type = 'ignoriert'
    db.session.commit()

    version = db.session.get(TenantBillingReport, bericht_id).aktuelle_version
    assert _betrag(version.ergebnis['total_amount']) == Decimal('1000.00')
    vorschau = auth_client.get(f'/api/billing/reports/{bericht_id}/korrektur/vorschau').get_json()
    assert _betrag(vorschau['summe']['alt']) == Decimal('1000.00')
    assert _betrag(vorschau['summe']['neu']) == Decimal('0.00')
