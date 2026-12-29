"""R-NUM-05: der Verbrauch der leeren Wohnung steht auch ohne Hauptzähler da.

Wasser 1.000 €, Abrechnung nach Zählern: Wohnung 1 (vermietet) 60 m³,
Wohnung 2 (leer) 40 m³. Der Mieter zahlt 600 €, 400 € bleiben beim Vermieter.
„Anteile aller Mieter + Vermieteranteil = anteiliger Rechnungsbetrag“ galt mit
Hauptzähler (F-120); ohne ihn fehlten die 400 € im Ausweis, weil der Zweig
ohne Hauptzähler den Rest der leeren Wohnung nie ermittelt hat.

Die Mieterzeilen stehen hier mit festen Beträgen: Sie ändern sich nicht.
Alle Daten sind erfunden.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from nebenkostenfix.leerstand import EIGENNUTZUNG, LEERSTAND
from nebenkostenfix.rechenkern import (
    Kategorie,
    Mieter,
    Rechnung,
    Stand,
    Vorgang,
    Wohnung,
    Zaehler,
    rechne,
)
from test_heizrechnung_ohne_verbrauch import ERIKA, JAHRESRECHNUNG
from test_heizrechnung_ohne_verbrauch import _rechne as _rechne_heizung
from test_pdf_heizung_co2 import _erzeuge, _geklebt, unkomprimiert  # noqa: F401 -- Fixture

BEGINN = date(2025, 1, 1)
ENDE = date(2025, 12, 31)
GRENZE = date(2026, 1, 1)
MITTE = date(2025, 7, 1)
WASSER = Kategorie(id=2, name='Wasser', braucht_zaehler=True)
STROM = Kategorie(id=3, name='Strom', braucht_zaehler=True)

LINKS = Wohnung(id=1, name='EG links', qm=50.0)
RECHTS = Wohnung(id=2, name='EG rechts', qm=50.0)
EINS = Mieter(id=1, name='Erika Beispiel', einzug=date(2020, 1, 1),
              auszug=None, wohnung_id=1)
ZWEI = Mieter(id=2, name='Max Muster', einzug=MITTE, auszug=None, wohnung_id=2)


def _zaehler(id, wohnung_id, *staende, kategorie=WASSER, ersetzt=None):
    """``staende`` als (Tag, Wert) oder beim Dualtarif (Tag, HT, NT)."""
    return Zaehler(
        id=id, nummer=f'K-{id}', kategorie_id=kategorie.id,
        kategorie_name=kategorie.name, ist_hauptzaehler=wohnung_id is None,
        immobilie_id=1, wohnung_id=wohnung_id, ersetzt_id=ersetzt,
        staende=tuple(Stand(datum=s[0], wert=s[1], wert_nt=s[2] if len(s) > 2 else None)
                      for s in staende))


def _jahr(id, wohnung_id, menge):
    return _zaehler(id, wohnung_id, (BEGINN, 0.0), (GRENZE, menge))


HAUPT = _jahr(9, None, 100.0)
VERMIETET = _jahr(1, 1, 60.0)
LEER = _jahr(2, 2, 40.0)


def _vorgang(*zaehler, mieter=EINS, im_haus=(EINS,), rechts=RECHTS, **kw):
    grund = dict(
        mieter=mieter, wohnung=LINKS if mieter.wohnung_id == 1 else rechts,
        immobilie_id=1, immobilie_name='Musterhaus',
        beginn=max(BEGINN, mieter.einzug), ende=ENDE,
        wohnungen=(LINKS, rechts), mieter_der_immobilie=im_haus,
        profile={WASSER.id: 'direkt', STROM.id: 'direkt'},
        rechnungen=(Rechnung(id=1, kategorie=WASSER, betrag=Decimal('1000.00'),
                             beginn=BEGINN, ende=ENDE),),
        zaehler=zaehler)
    grund.update(kw)
    return Vorgang(**grund)


def _anteil(ergebnis):
    """Die eine Vermieterposition mit Betrag: nichts steht doppelt da.

    Mit Hauptzähler steht daneben der Allgemeinverbrauch, hier 0,00 €.
    """
    [position] = [p for p in ergebnis['landlord_share']['positions'] if p['amount']]
    assert ergebnis['landlord_share']['total_amount'] == position['amount']
    return position


# --- Ganzjährig leer ---------------------------------------------------------


@pytest.mark.parametrize('haupt', [(HAUPT,), ()],
                         ids=['mit-hauptzaehler', 'ohne-hauptzaehler'])
def test_leerstandsverbrauch_wird_ausgewiesen(haupt):
    ergebnis = rechne(_vorgang(VERMIETET, LEER, *haupt))

    assert ergebnis['total_amount'] == Decimal('600.00')
    position = _anteil(ergebnis)
    assert position['leerstand_amount'] == Decimal('400.00')
    assert position['eigennutzung_amount'] == Decimal('0.00')
    assert position['category'] == 'Wasser (Verbrauch der Wohnung)'
    assert 'EG rechts (40,0 von 100,0 m³)' in position['description']
    assert ergebnis['total_amount'] + position['amount'] == Decimal('1000.00')


def test_mieterzeile_ohne_hauptzaehler_bleibt():
    """Betrag und Text der Mieterzeile sind dieselben wie vor der Änderung."""
    [zeile] = rechne(_vorgang(VERMIETET, LEER))['line_items']
    assert zeile['tenant_cost'] == Decimal('600.00')
    assert zeile['description'] == (
        'Eigenverbrauch ohne Hauptzähler (60,0 m³ / 100,0 m³ Anteil)')


def test_eigennutzung_steht_getrennt_vom_leerstand():
    """Wohnung 2 nutzt der Vermieter selbst (30 m³), Wohnung 3 steht leer (10 m³)."""
    selbst = replace(RECHTS, eigennutzung=True)
    dritte = Wohnung(id=3, name='DG', qm=50.0)
    ergebnis = rechne(_vorgang(
        VERMIETET, _jahr(2, 2, 30.0), _jahr(3, 3, 10.0),
        wohnungen=(LINKS, selbst, dritte)))

    assert ergebnis['total_amount'] == Decimal('600.00')
    position = _anteil(ergebnis)
    assert position['eigennutzung_amount'] == Decimal('300.00')
    assert position['leerstand_amount'] == Decimal('100.00')
    assert {u['apartment']: u['reason'] for u in position['units']} == {
        'EG rechts': EIGENNUTZUNG, 'DG': LEERSTAND}


def test_alles_vermietet_ohne_vermieteranteil():
    zwei = replace(ZWEI, einzug=BEGINN)
    haus = dict(im_haus=(EINS, zwei))
    eins = rechne(_vorgang(VERMIETET, LEER, **haus))
    assert eins['total_amount'] == Decimal('600.00')
    assert eins['landlord_share']['positions'] == []
    assert rechne(_vorgang(VERMIETET, LEER, mieter=zwei, **haus))[
        'total_amount'] == Decimal('400.00')


# --- Nur einen Teil des Jahres leer ------------------------------------------


@pytest.mark.parametrize('zwischenstand, mieter_zwei, vermieter', [
    # Am Einzugstag abgelesen: 10 m³ leer, 30 m³ belegt.
    (((MITTE, 10.0),), '300.00', '100.00'),
    # Ohne Ablesung teilt der Verbrauch sich nach Tagen: 181 und 184 von 365.
    ((), '201.64', '198.36'),
], ids=['abgelesen', 'nicht-abgelesen'])
def test_einzug_im_jahr_geht_auf(zwischenstand, mieter_zwei, vermieter):
    rechts = _zaehler(2, 2, (BEGINN, 0.0), *zwischenstand, (GRENZE, 40.0))
    haus = dict(im_haus=(EINS, ZWEI))
    eins = rechne(_vorgang(VERMIETET, rechts, **haus))
    zwei = rechne(_vorgang(VERMIETET, rechts, mieter=ZWEI, **haus))

    assert eins['total_amount'] == Decimal('600.00')
    assert zwei['total_amount'] == Decimal(mieter_zwei)
    position = _anteil(eins)
    assert position['leerstand_amount'] == Decimal(vermieter)
    assert position['units'][0]['vacant_days'] == 181
    assert (eins['total_amount'] + zwei['total_amount']
            + position['amount']) == Decimal('1000.00')
    # F-128: Die Abrechnung ab dem Einzug zeigt keinen Leerstand davor.
    assert zwei['landlord_share']['positions'] == []


# --- Ohne Messung kein Betrag ------------------------------------------------


@pytest.mark.parametrize('rechts', [
    (),
    (_zaehler(2, 2),),
    (_zaehler(2, 2, (BEGINN, 5.0)),),
    (_jahr(2, 2, 0.0),),
], ids=['ohne-zaehler', 'ohne-stand', 'ein-stand', 'ohne-verbrauch'])
def test_ohne_gemessenen_verbrauch_kein_erfundener_betrag(rechts):
    """Was niemand gemessen hat, wird nicht geschätzt; der Mieter zahlt wie bisher."""
    ergebnis = rechne(_vorgang(VERMIETET, *rechts))
    assert ergebnis['total_amount'] == Decimal('1000.00')
    assert ergebnis['landlord_share']['positions'] == []


def test_ganz_ohne_verbrauch_bricht_nichts_ab():
    ergebnis = rechne(_vorgang(_jahr(1, 1, 0.0), _jahr(2, 2, 0.0)))
    assert ergebnis['total_amount'] == Decimal('0.00')
    assert ergebnis['landlord_share']['positions'] == []


# --- Mehrere Zähler, Zählerwechsel, Dualtarif --------------------------------


@pytest.mark.parametrize('rechts', [
    (_jahr(2, 2, 25.0), _jahr(3, 2, 15.0)),
    (_zaehler(2, 2, (BEGINN, 0.0), (MITTE, 25.0)),
     _zaehler(3, 2, (MITTE, 0.0), (GRENZE, 15.0), ersetzt=2)),
], ids=['zwei-zaehler', 'zaehlerwechsel'])
def test_alle_zaehler_der_leeren_wohnung_zaehlen_einmal(rechts):
    ergebnis = rechne(_vorgang(VERMIETET, *rechts))
    assert ergebnis['total_amount'] == Decimal('600.00')
    position = _anteil(ergebnis)
    assert position['vermieter_consumption'] == 40.0
    assert position['amount'] == Decimal('400.00')


def test_dualtarif_rechnet_den_leerstand_je_register():
    """1000 × 0,40 + 500 × 0,10 = 450 €; leer 500 × 0,40 + 500 × 0,10 = 250 €.

    Zum Mischpreis (700 € / 2500 kWh) stünden 280 € beim Vermieter.
    """
    ergebnis = rechne(_vorgang(
        _zaehler(1, 1, (BEGINN, 0.0, 0.0), (GRENZE, 1000.0, 500.0), kategorie=STROM),
        _zaehler(2, 2, (BEGINN, 0.0, 0.0), (GRENZE, 500.0, 500.0), kategorie=STROM),
        rechnungen=(Rechnung(id=1, kategorie=STROM, betrag=Decimal('700.00'),
                             beginn=BEGINN, ende=ENDE,
                             preis_ht=Decimal('0.40'), preis_nt=Decimal('0.10')),)))
    assert ergebnis['total_amount'] == Decimal('450.00')
    assert _anteil(ergebnis)['leerstand_amount'] == Decimal('250.00')


# --- Andere Wege bleiben, wie sie sind ---------------------------------------


def test_rechnung_der_leeren_wohnung_steht_nur_einmal_da():
    """Eine Rechnung, die der leeren Wohnung gehört, hat ihren eigenen Weg."""
    ergebnis = rechne(_vorgang(VERMIETET, LEER, rechnungen=(
        Rechnung(id=1, kategorie=WASSER, betrag=Decimal('200.00'),
                 beginn=BEGINN, ende=ENDE, wohnung_id=2),)))
    assert ergebnis['total_amount'] == Decimal('0.00')
    assert _anteil(ergebnis)['amount'] == Decimal('200.00')


def test_heizkosten_bekommen_keine_zweite_position():
    """10.000 €, 70 % nach Verbrauch: 2.800 € und 1.500 € beim Vermieter, wie bisher."""
    ergebnis = _rechne_heizung(JAHRESRECHNUNG, im_haus=(ERIKA,))
    assert ergebnis['total_amount'] == Decimal('5700.00')
    anteil = ergebnis['landlord_share']
    assert sorted(p['amount'] for p in anteil['positions'] if p['amount']) == [
        Decimal('1500.00'), Decimal('2800.00')]
    assert not any('Verbrauch der Wohnung' in p['category'] for p in anteil['positions'])


def test_pdf_zeigt_den_vermieteranteil(unkomprimiert):  # noqa: F811 -- Fixture
    text = _geklebt(_erzeuge(rechne(_vorgang(VERMIETET, LEER))))
    assert 'Vermieteranteil(nichtaufdieMieterumgelegt)' in text
    assert 'Wasser(VerbrauchderWohnung)' in text
    assert '400,00' in text
