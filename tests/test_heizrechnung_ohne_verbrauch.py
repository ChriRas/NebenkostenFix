"""Eine Heizrechnung aus einem Monat ohne Verbrauch bricht die Abrechnung nicht ab.

Befund: Zu einer Anlage gehören zwei Rechnungen, Brennstoff für das ganze Jahr
und eine Wartung im Juli. Alle Wärmezähler sind abgelesen, nur steht im Juli
die Heizung still. Das ist eine gültige, vollständige Eingabe; ``rechne`` brach
trotzdem mit „Restcent von 4200.00 EUR … ist kein Rundungsrest“ ab, weil eine
einzige Rechnung ohne Verbrauch die ganze Zeile als „ganz nach Wohnfläche“
beschrieb, obwohl der Verbrauchsanteil der Jahresrechnung noch darin steckte.

Verteilt wird je Rechnung (D-48): die Jahresrechnung nach Verbrauch und Fläche,
die Julirechnung ganz nach Wohnfläche -- mit eigenem Unterposten und einem
Hinweis, der nur diese Rechnung nennt.

Alle Daten sind erfunden.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from nebenkostenfix import heizung
from nebenkostenfix.geld import summe
from nebenkostenfix.rechenkern import (
    Heizungsanlage,
    Kategorie,
    Mieter,
    Rechnung,
    Stand,
    Vorgang,
    Wohnung,
    Zaehler,
    rechne,
)
from test_pdf_heizung_co2 import _erzeuge, _geklebt, unkomprimiert  # noqa: F401 -- Fixture

HEIZUNG = Kategorie(id=9, name='Heizung', braucht_zaehler=True, betrkv_nr=4)
WARMWASSER = Kategorie(id=10, name='Warmwasser', braucht_zaehler=True, betrkv_nr=5)

LINKS = Wohnung(id=1, name='EG links', qm=50.0)
RECHTS = Wohnung(id=2, name='EG rechts', qm=50.0)
ERIKA = Mieter(id=1, name='Erika Beispiel', einzug=date(2020, 1, 1),
               auszug=None, wohnung_id=1)
MAX = Mieter(id=2, name='Max Muster', einzug=date(2020, 1, 1),
             auszug=None, wohnung_id=2)

ANLAGE = Heizungsanlage(id=1, name='Zentralheizung', verbrauchsanteil_prozent=70)


def _rechnung(id, betrag, art, beginn, ende, **kw):
    return Rechnung(id=id, kategorie=HEIZUNG, betrag=Decimal(betrag),
                    beginn=beginn, ende=ende, heizungsanlage_id=1,
                    heizkostenart=art, **kw)


JAHRESRECHNUNG = _rechnung(1, '10000.00', 'brennstoff',
                           date(2024, 1, 1), date(2024, 12, 31))
JULIRECHNUNG = _rechnung(2, '300.00', 'bedienung',
                         date(2024, 7, 1), date(2024, 7, 31))
#: Der Juni hat einen Verbrauch, der Juli keinen: eine zweite stille Rechnung
#: liegt deshalb ebenfalls im Juli, mit Nummer.
JULIMESSUNG = _rechnung(3, '100.00', 'messung',
                        date(2024, 7, 1), date(2024, 7, 15), nummer='R-MESS-3')


def _zaehler(id, wohnung_id, *staende, kategorie=HEIZUNG):
    return Zaehler(
        id=id, nummer=f'W-{id}', kategorie_id=kategorie.id,
        kategorie_name=kategorie.name, ist_hauptzaehler=False, immobilie_id=1,
        wohnung_id=wohnung_id, heizungsanlage_id=1,
        kategorie_betrkv_nr=kategorie.betrkv_nr,
        staende=tuple(Stand(datum=d, wert=w) for d, w in staende))


def _sommerpause(id, wohnung_id, halbjahr):
    """Vor und nach dem Juli derselbe Verbrauch, im Juli keiner."""
    return _zaehler(id, wohnung_id,
                    (date(2024, 1, 1), 0.0), (date(2024, 7, 1), halbjahr),
                    (date(2024, 8, 1), halbjahr), (date(2025, 1, 1), 2 * halbjahr))


ZAEHLER = (_sommerpause(1, 1, 600.0), _sommerpause(2, 2, 400.0))


def _rechne(*rechnungen, mieter=ERIKA, zaehler=ZAEHLER, anlage=ANLAGE,
            im_haus=(ERIKA, MAX)):
    return rechne(Vorgang(
        mieter=mieter, wohnung=LINKS if mieter.wohnung_id == 1 else RECHTS,
        immobilie_id=1, immobilie_name='Musterhaus',
        beginn=date(2024, 1, 1), ende=date(2024, 12, 31),
        wohnungen=(LINKS, RECHTS), mieter_der_immobilie=im_haus,
        profile={}, rechnungen=rechnungen, zaehler=zaehler,
        heizungsanlagen=(anlage,)))


def _zeilen(ergebnis):
    return [z for z in ergebnis['line_items'] if z['billing_type'] == 'heizkosten']


def _heizzeile(ergebnis):
    [zeile] = _zeilen(ergebnis)
    return zeile


def _posten(zeile):
    return [(p['type'], p['cost']) for p in zeile['sub_items']]


def _hinweise(ergebnis):
    """Die Hinweise zu Rechnungen ohne Verbrauch, ohne die der ganzen Anlage."""
    return [w for w in ergebnis['warnings'] if 'Verbrauch und Wohnfläche' in w]


def _fuer_die_ganze_anlage(ergebnis):
    return [w for w in ergebnis['warnings']
            if heizung.KUERZUNG_15 in w or 'nicht vollständig erfasst' in w]


# --- Beträge ----------------------------------------------------------------


def test_jahresrechnung_allein_geht_auf():
    """Gegenprobe: 70 % × 1200/2000 + 30 % × 50/100 von 10.000 €."""
    ergebnis = _rechne(JAHRESRECHNUNG)
    zeile = _heizzeile(ergebnis)
    assert zeile['tenant_cost'] == Decimal('5700.00')
    assert _posten(zeile) == [('heizung_verbrauch', Decimal('4200.00')),
                              ('heizung_flaeche', Decimal('1500.00'))]
    assert _hinweise(ergebnis) == []
    # Der Schlüssel steht nur, wo es etwas zu sagen gibt: Sonst gälte jede
    # gespeicherte Heizabrechnung in der Korrekturvorschau als geändert.
    assert 'rechnungen_ohne_verbrauch' not in zeile['heizung_details']


def test_monat_ohne_verbrauch_geht_nach_wohnflaeche():
    """5.700,00 der Jahresrechnung + 300,00 × 50/100 der Julirechnung."""
    zeile = _heizzeile(_rechne(JAHRESRECHNUNG, JULIRECHNUNG))

    assert zeile['tenant_cost'] == Decimal('5850.00')
    assert _posten(zeile) == [
        ('heizung_verbrauch', Decimal('4200.00')),
        ('heizung_flaeche', Decimal('1500.00')),
        ('heizung_ohne_verbrauch', Decimal('150.00')),
    ]
    verbrauch, grund, still = [p['description'] for p in zeile['sub_items']]
    assert verbrauch.startswith('Verbrauchskosten 70 %')
    assert grund.startswith('Grundkosten 30 %')
    assert still == ('Rechnung vom 01.07.2024 bis 31.07.2024 ohne erfassten '
                     'Verbrauch: 100 % nach Wohnfläche (50 von 100 m²)')
    assert 'kein erfasster Verbrauch' not in zeile['description']
    # Auch die Zeile selbst sagt, dass der Satz nicht für alle Rechnungen gilt.
    assert zeile['description'].endswith(
        '70 % nach erfasstem Verbrauch, 30 % nach Wohnfläche; '
        '1 Rechnung ohne erfassten Verbrauch ganz nach Wohnfläche')
    details = zeile['heizung_details']
    assert (details['erfasst'], details['fehlgrund']) == (True, None)


def test_beide_mieter_zahlen_zusammen_beide_rechnungen():
    kosten = [_heizzeile(_rechne(JAHRESRECHNUNG, JULIRECHNUNG, mieter=m))['tenant_cost']
              for m in (ERIKA, MAX)]
    assert kosten == [Decimal('5850.00'), Decimal('4450.00')]
    assert summe(kosten) == Decimal('10300.00')


def test_leere_nachbarwohnung_mieter_und_vermieter_ergeben_die_rechnungen():
    """Vermieter: 2.800 Verbrauch + 1.500 Grundkosten + 150 der Julirechnung."""
    ergebnis = _rechne(JAHRESRECHNUNG, JULIRECHNUNG, im_haus=(ERIKA,))
    zeile = _heizzeile(ergebnis)
    vermieter = ergebnis['landlord_share']['total_amount']
    assert (zeile['tenant_cost'], vermieter) == (Decimal('5850.00'), Decimal('4450.00'))
    assert zeile['tenant_cost'] + vermieter == Decimal('10300.00')


def test_co2_kosten_der_stillen_rechnung():
    """Stufe 22,5 kg/m²: 70 % Mieter, 30 % Vermieter -- auf beiden Rechnungen.

    Jahresrechnung: 8.000 × 0,57 = 4.560, dazu CO2 1.400 × 0,57 = 798.
    Julirechnung: (300 − 100) × 50/100 = 100, dazu CO2 70 × 50/100 = 35.
    """
    jahr = replace(JAHRESRECHNUNG, co2_kosten=Decimal('2000.00'),
                   co2_emission_kg=Decimal('2200.00'))
    juli = replace(JULIRECHNUNG, heizkostenart='brennstoff',
                   co2_kosten=Decimal('100.00'), co2_emission_kg=Decimal('50.00'))
    ergebnis = _rechne(jahr, juli)
    zeile = _heizzeile(ergebnis)
    assert zeile['tenant_cost'] == Decimal('5493.00')
    assert _posten(zeile) == [
        ('heizung_verbrauch', Decimal('3360.00')),
        ('heizung_flaeche', Decimal('1200.00')),
        ('heizung_ohne_verbrauch', Decimal('100.00')),
        ('heizung_co2', Decimal('833.00')),
    ]
    nachbar = _heizzeile(_rechne(jahr, juli, mieter=MAX))['tenant_cost']
    vermieter = ergebnis['landlord_share']['total_amount']
    assert vermieter == Decimal('630.00')
    assert zeile['tenant_cost'] + nachbar + vermieter == Decimal('10300.00')


def test_heizung_steht_still_warmwasser_laeuft_weiter():
    """„Ohne Verbrauch“ gilt je Zweck: Im Juli ruht nur die Heizung."""
    anlage = Heizungsanlage(
        id=1, name='Zentralheizung', verbrauchsanteil_prozent=70,
        versorgt=heizung.VERBUNDEN, warmwasser_weg=heizung.WW_ZAEHLER,
        warmwasser_kwh=Decimal('15000'), brennstoff_menge=Decimal('60000'))
    warm = tuple(
        _zaehler(id, wohnung, (date(2024, 1, 1), 0.0), (date(2025, 1, 1), menge),
                 kategorie=WARMWASSER)
        for id, wohnung, menge in ((3, 1, 30.0), (4, 2, 70.0)))
    ergebnis = _rechne(JAHRESRECHNUNG, JULIRECHNUNG, anlage=anlage,
                       zaehler=ZAEHLER + warm)
    heiz, wasser = _zeilen(ergebnis)

    # Heizung 7.500 × 0,57 + 225 × 0,5; Warmwasser (2.500 + 75) × 0,36.
    assert heiz['tenant_cost'] == Decimal('4387.50')
    assert _posten(heiz)[2] == ('heizung_ohne_verbrauch', Decimal('112.50'))
    assert wasser['tenant_cost'] == Decimal('927.00')
    assert [p['type'] for p in wasser['sub_items']] == [
        'heizung_verbrauch', 'heizung_flaeche']
    [hinweis] = _hinweise(ergebnis)
    assert 'Wärmezähler' in hinweis


# --- Hinweise ---------------------------------------------------------------


def test_hinweis_nennt_nur_die_rechnung_ohne_verbrauch():
    """Abgelesen ist der Juli, nur steht die Heizung still: Die Erfassung fehlt
    nicht, also auch kein Satz zum Kürzungsrecht des § 12 HeizkostenV."""
    ergebnis = _rechne(JAHRESRECHNUNG, JULIRECHNUNG)
    assert _fuer_die_ganze_anlage(ergebnis) == []
    assert _hinweise(ergebnis) == [
        'Für die Heizungsanlage „Zentralheizung“ zeigen die Wärmezähler keinen '
        'Verbrauch im Zeitraum der Rechnung vom 01.07.2024 bis 31.07.2024. '
        'Diese Kosten wurden deshalb ganz nach Wohnfläche verteilt, die '
        'übrigen Rechnungen der Anlage nach Verbrauch und Wohnfläche. Wurde in '
        'dieser Zeit doch etwas verbraucht, prüfen Sie die Ablesungen der '
        'Wärmezähler.']


@pytest.mark.parametrize('nachbar', [
    pytest.param(((date(2024, 1, 1), 0.0),), id='nur-ein-stand'),
    pytest.param(((date(2024, 1, 1), 0.0), (date(2024, 6, 1), 0.0)),
                 id='staende-enden-vor-dem-juli'),
])
def test_ohne_staende_im_zeitraum_bleibt_der_hinweis_auf_die_kuerzung(nachbar):
    """Der Zähler des Nachbarn deckt den Juli nicht ab: Dort fehlt die
    Erfassung, und der Hinweis nennt § 12 -- nur für diese Rechnung."""
    ergebnis = _rechne(JAHRESRECHNUNG, JULIRECHNUNG,
                       zaehler=(ZAEHLER[0], _zaehler(2, 2, *nachbar)))
    assert _fuer_die_ganze_anlage(ergebnis) == []
    [hinweis] = _hinweise(ergebnis)
    assert hinweis.startswith(
        'Für die Heizungsanlage „Zentralheizung“ ist der Wärmeverbrauch nicht '
        'vollständig abgelesen im Zeitraum der Rechnung vom 01.07.2024 bis '
        '31.07.2024. ')
    assert '§ 12 Abs. 1 HeizkostenV' in hinweis
    assert 'nur für diese Kosten' in hinweis


def test_mehrere_rechnungen_ohne_verbrauch_stehen_in_einem_hinweis():
    ergebnis = _rechne(JAHRESRECHNUNG, JULIRECHNUNG, JULIMESSUNG)
    zeile = _heizzeile(ergebnis)
    assert zeile['tenant_cost'] == Decimal('5900.00')
    assert _posten(zeile)[2] == ('heizung_ohne_verbrauch', Decimal('200.00'))
    liste = ('Rechnungen vom 01.07.2024 bis 31.07.2024 und vom 01.07.2024 bis '
             '15.07.2024 (Nummer R-MESS-3)')
    assert zeile['sub_items'][2]['description'].startswith(
        f'{liste} ohne erfassten Verbrauch: 100 %')
    assert zeile['description'].endswith(
        '; 2 Rechnungen ohne erfassten Verbrauch ganz nach Wohnfläche')
    [hinweis] = _hinweise(ergebnis)
    assert f'im Zeitraum der {liste}. ' in hinweis


def test_ersatzmassstab_nur_wo_verbrauch_verteilt_wird():
    """Einzug Mitte Juli ohne Zwischenablesung, Rechnungen je Zeitraum: Der
    Mieterwechsel liegt nur in der Julirechnung, und die geht nach Fläche.
    „Verbrauchskosten zeitanteilig verteilt“ wäre dann falsch."""
    herbst = _rechnung(4, '1000.00', 'brennstoff',
                       date(2024, 8, 1), date(2024, 12, 31))
    neu = replace(ERIKA, einzug=date(2024, 7, 16))
    ergebnis = _rechne(JULIRECHNUNG, herbst, mieter=neu, im_haus=(neu, MAX))
    zeile = _heizzeile(ergebnis)
    assert zeile['heizung_details']['rechnungen_ohne_verbrauch']
    assert zeile['heizung_details']['ersatzmassstab'] is None
    assert 'Ersatzmaßstab' not in zeile['description']
    assert not [w for w in ergebnis['warnings'] if 'Ersatzmaßstab' in w]


def test_alle_rechnungen_ohne_verbrauch_bleiben_wie_bisher():
    """Gegenprobe: Ohne eine einzige erfasste Rechnung gilt weiter die ganze
    Anlage als nicht erfasst -- eine Zeile, ein Unterposten, beide Warnungen."""
    ergebnis = _rechne(JULIRECHNUNG, JULIMESSUNG)
    zeile = _heizzeile(ergebnis)
    assert zeile['tenant_cost'] == Decimal('200.00')
    assert _posten(zeile) == [('heizung_flaeche', Decimal('200.00'))]
    assert zeile['sub_items'][0]['description'].startswith('Grundkosten 100 %')
    details = zeile['heizung_details']
    assert (details['erfasst'], details['fehlgrund']) == (False, heizung.OHNE_STAENDE)
    assert 'rechnungen_ohne_verbrauch' not in details
    assert len(_fuer_die_ganze_anlage(ergebnis)) == 2
    assert _hinweise(ergebnis) == []


# --- Das Blatt --------------------------------------------------------------


def test_pdf_nennt_beide_verteilungen(unkomprimiert):  # noqa: F811 -- Fixture
    text = _geklebt(_erzeuge(_rechne(JAHRESRECHNUNG, JULIRECHNUNG)))
    assert '5.850,00' in text
    assert ('Rechnungvom01.07.2024bis31.07.2024ohneerfasstenVerbrauch:'
            '100%nachWohnfläche') in text
    assert '70%nacherfasstemVerbrauch(1200,0von2000,0kWh),30%nachWohnfläche.' in text
    assert ('KeinerfassterVerbrauchimZeitraumderRechnungvom01.07.2024bis31.07.2024:'
            'DieseKostengehenganznachWohnfläche.') in text
    assert 'keinerfassterVerbrauch' not in text


def test_pdf_ohne_stille_rechnung_bleibt_wie_bisher(unkomprimiert):  # noqa: F811
    text = _geklebt(_erzeuge(_rechne(JAHRESRECHNUNG)))
    assert 'erfassterVerbrauchimZeitraum' not in text
