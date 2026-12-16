"""CO2-Ausweis im Pool gesondert versorgter Wohnungen: nur die eigenen Kosten.

§ 5 Abs. 1 Satz 2 CO2KostAufG zaehlt fuer die Einstufung Emission und
Wohnflaeche aller vermieteten, gesondert versorgten Wohnungen zusammen. Die
Euro-Betraege im Ausweis gehoeren aber nur zu diesem Mietverhaeltnis.

Befund: Das Blatt nannte unter „CO2-Kosten der gesondert versorgten
Wohnungen“ die Summe aller Pool-Wohnungen, „davon X auf dieses
Mietverhaeltnis“ und der Vermieteranteil bezogen sich aber nur auf die
eigene Wohnung. Bei zwei Wohnungen konnte der Mieter so die CO2-Kosten der
Nachbarwohnung ausrechnen. Fuer die Einstufung braucht er nur Emission und
Wohnflaeche des Pools.

Geprueft wird: Kern-Ergebnis (das auch die Vorschau und die JSON-Antwort
tragen) und PDF-Text nennen nur die CO2-Kosten der eigenen Wohnung; die
Betraege (Vermieteranteil, Zeile, Saldo) bleiben, wie sie waren; die
einzelne Wohnung bleibt unveraendert. Dazu zwei Randfaelle: die eigene
Wohnung hat zwei Lieferungen im Zeitraum, und die Wohnung wechselt den
Mieter (Vormieter und Nachmieter mit je eigener Abrechnung). In beiden ist
``kosten`` die Summe der ``quellen`` und kein Betrag einer Nachbarwohnung
steht im Ausweis.

Alle Daten sind erfunden.
"""

from datetime import date
from decimal import Decimal

import pytest

from nebenkostenfix.rechenkern import Mieter, Wohnung, rechne
from nebenkostenfix.zeitraum import letzter_tag
from tests.test_co2_etagenheizung import BEGINN, ENDE, gasrechnung, vorgang
from tests.test_pdf_heizung_co2 import _erzeuge, _geklebt, unkomprimiert  # noqa: F401

# 40 m²/1000 kg + 60 m²/900 kg = 1900 kg auf 100 m² = 19,0 kg/m²a, Stufe 3:
# 80 % Mieter, 20 % Vermieter. Die CO2-Kosten der beiden Wohnungen sind
# verschieden (70 € und 50 €), damit sich die Summe (120 €) von jeder
# einzelnen unterscheidet.
EG = Wohnung(id=1, name='EG', qm=40.0)
OG = Wohnung(id=2, name='OG', qm=60.0)


def _mieter(id, wohnung_id):
    return Mieter(id=id, name=f'Mieter {id}', einzug=date(2020, 1, 1),
                  auszug=None, wohnung_id=wohnung_id)


def _pool(ich):
    mieter_liste = [_mieter(1, 1), _mieter(2, 2)]
    return rechne(vorgang(
        [EG, OG], mieter_liste,
        [gasrechnung(1, 1, kg='1000', euro='70.00'),
         gasrechnung(2, 2, kg='900', euro='50.00')],
        ich=mieter_liste[ich]))


def test_pool_kern_ergebnis_traegt_nur_die_eigenen_co2_kosten():
    ausweis = _pool(0)['co2']

    assert ausweis['kosten'] == Decimal('70.00')
    # Die Summe des Pools steht nirgends im Ausweis -- auch nicht in der
    # Vorschau oder der JSON-Antwort, die dasselbe Ergebnis tragen.
    assert Decimal('120.00') not in _werte(ausweis)
    assert Decimal('50.00') not in _werte(ausweis)
    # Emission und Flaeche des Pools bleiben Summen (Einstufung, S. 2).
    assert ausweis['emission_kg'] == 1900.0
    assert ausweis['flaeche_qm'] == 100.0
    assert ausweis['wohnungen_anzahl'] == 2
    assert ausweis['kg_pro_qm'] == 19.0


def test_pool_betraege_bleiben_unveraendert():
    """Nur der Ausweis aendert sich, nicht das Geld: 70 € * 20 % = 14 €."""
    ergebnis = _pool(0)
    ausweis = ergebnis['co2']

    assert ausweis['stufe'] == 3
    assert ausweis['vermieter_anteil_euro'] == Decimal('14.00')
    assert ausweis['mieter_anteil_euro'] == Decimal('56.00')
    zeile = next(z for z in ergebnis['line_items'] if z['invoice_id'] == 1)
    assert zeile['tenant_cost'] == Decimal('1186.00')
    assert ergebnis['landlord_share']['total_amount'] == Decimal('14.00')
    assert ergebnis['total_amount'] == Decimal('1186.00')
    assert ergebnis['balance'] == Decimal('1186.00')


@pytest.mark.parametrize('ich, eigene, fremde, mieter_teil, vermieter_teil', [
    (0, '70,00€', '50,00€', '56,00€', '14,00€'),
    (1, '50,00€', '70,00€', '40,00€', '10,00€'),
], ids=['EG', 'OG'])
def test_pool_pdf_nennt_nur_die_co2_kosten_der_eigenen_wohnung(
        unkomprimiert, ich, eigene, fremde, mieter_teil, vermieter_teil):
    text = _geklebt(_erzeuge(_pool(ich)))

    assert (f'CO2-KostendieserWohnung:{eigene}—davon{mieter_teil}'
            f'aufdiesesMietverhältnis;derVermieteranteilbeträgt'
            f'{vermieter_teil}.') in text
    # Weder die Summe des Pools noch die Kosten der Nachbarwohnung.
    assert '120,00€' not in text
    assert fremde not in text
    assert 'CO2-KostendergesondertversorgtenWohnungen' not in text
    # Emission und Wohnflaeche des Pools stehen weiter als Summen da.
    assert ('EmissiondergesondertversorgtenWohnungen(2Wohnungen,100,0m²):'
            '1900,0kgCO2imAbrechnungszeitraum—19,0kg/m²a.') in text


def test_eine_wohnung_allein_bleibt_unveraendert(unkomprimiert):
    """50 m², 950 kg, 60 € -> 19,0 kg/m²a, Vermieter 12,00 €."""
    w = Wohnung(id=1, name='EG', qm=50.0)
    ergebnis = rechne(vorgang([w], [_mieter(1, 1)], [gasrechnung(1, 1)]))
    ausweis = ergebnis['co2']

    assert ausweis['kosten'] == Decimal('60.00')
    assert ausweis['kg_pro_qm'] == 19.0
    assert ausweis['vermieter_anteil_euro'] == Decimal('12.00')
    text = _geklebt(_erzeuge(ergebnis))
    assert ('EmissiondergesondertversorgtenWohnung(1Wohnung,50,0m²):'
            '950,0kgCO2imAbrechnungszeitraum—19,0kg/m²a.') in text
    assert ('CO2-KostendergesondertversorgtenWohnung:60,00€—davon48,00€'
            'aufdiesesMietverhältnis;derVermieteranteilbeträgt12,00€.') in text


def _werte(wert):
    """Alle Blattwerte eines verschachtelten Ergebnisses."""
    if isinstance(wert, dict):
        return [x for v in wert.values() for x in _werte(v)]
    if isinstance(wert, (list, tuple)):
        return [x for v in wert for x in _werte(v)]
    return [wert]


def _quellensumme(ausweis):
    return sum((q['kosten'] for q in ausweis['quellen']), Decimal('0.00'))


# Zwei Lieferungen an das EG (erstes und zweites Halbjahr, je 500 kg, 30 €
# und 45 € CO2-Kosten), eine an das OG (900 kg, 50 €). Emission 1900 kg auf
# 100 m² = 19,0 kg/m²a, Stufe 3 (80 % Mieter, 20 % Vermieter). Die eigenen
# CO2-Kosten des EG sind 75 €, die Summe des Pools 125 €; keine der Zahlen
# faellt mit einer anderen zusammen.
HALBJAHR = date(2025, 7, 1)


def _lieferungen():
    return (
        gasrechnung(1, 1, kg='500', euro='30.00', betrag='600.00',
                    ende=date(2025, 6, 30)),
        gasrechnung(3, 1, kg='500', euro='45.00', betrag='600.00',
                    beginn=HALBJAHR),
        gasrechnung(2, 2, kg='900', euro='50.00'),
    )


def _zwei_lieferungen(ich):
    mieter_liste = [_mieter(1, 1), _mieter(2, 2)]
    return rechne(vorgang([EG, OG], mieter_liste, _lieferungen(),
                          ich=mieter_liste[ich]))


@pytest.mark.parametrize('ich, eigene, kosten, fremde', [
    (0, ['G-1', 'G-3'], '75.00', ['50.00', '125.00']),
    (1, ['G-2'], '50.00', ['30.00', '45.00', '75.00', '125.00']),
], ids=['EG', 'OG'])
def test_pool_zwei_eigene_lieferungen_kosten_sind_summe_der_quellen(
        ich, eigene, kosten, fremde):
    ausweis = _zwei_lieferungen(ich)['co2']

    assert sorted(q['invoice_number'] for q in ausweis['quellen']) == eigene
    assert ausweis['kosten'] == Decimal(kosten)
    assert ausweis['kosten'] == _quellensumme(ausweis)
    werte = _werte(ausweis)
    for betrag in fremde:
        assert Decimal(betrag) not in werte
    # Fremde Rechnungen stehen auch nicht mit Nummer da.
    for nummer in {'G-1', 'G-2', 'G-3'} - set(eigene):
        assert nummer not in repr(ausweis)
    # Der Pool steht nur als Summe da.
    assert ausweis['emission_kg'] == 1900.0
    assert ausweis['flaeche_qm'] == 100.0
    assert ausweis['wohnungen_anzahl'] == 2
    assert ausweis['stufe'] == 3


def test_pool_zwei_eigene_lieferungen_geld_folgt_beiden_rechnungen():
    """30 € * 20 % + 45 € * 20 % = 6 € + 9 € = 15 € beim Vermieter."""
    ergebnis = _zwei_lieferungen(0)
    ausweis = ergebnis['co2']

    assert ausweis['vermieter_anteil_euro'] == Decimal('15.00')
    assert ausweis['mieter_anteil_euro'] == Decimal('60.00')
    assert (ausweis['vermieter_anteil_euro'] + ausweis['mieter_anteil_euro']
            == ausweis['kosten'])
    assert ergebnis['landlord_share']['total_amount'] == Decimal('15.00')


@pytest.mark.parametrize('ich, satz, eigene_zeilen, fremde', [
    (0, 'CO2-KostendieserWohnung:75,00€—davon60,00€aufdiesesMietverhältnis;'
        'derVermieteranteilbeträgt15,00€.',
     ['RechnungG-1—500,0kg,30,00€.', 'RechnungG-3—500,0kg,45,00€.'],
     ['50,00€', '125,00€', 'G-2']),
    (1, 'CO2-KostendieserWohnung:50,00€—davon40,00€aufdiesesMietverhältnis;'
        'derVermieteranteilbeträgt10,00€.',
     ['RechnungG-2—900,0kg,50,00€.'],
     ['30,00€', '45,00€', '75,00€', '125,00€', 'G-1', 'G-3']),
], ids=['EG', 'OG'])
def test_pool_zwei_eigene_lieferungen_pdf(unkomprimiert, ich, satz,
                                          eigene_zeilen, fremde):
    text = _geklebt(_erzeuge(_zwei_lieferungen(ich)))

    assert satz in text
    for zeile in eigene_zeilen:
        assert zeile in text
    for fremd in fremde:
        assert fremd not in text
    assert ('EmissiondergesondertversorgtenWohnungen(2Wohnungen,100,0m²):'
            '1900,0kgCO2imAbrechnungszeitraum—19,0kg/m²a.') in text


# Mieterwechsel im EG zum 1. Juli: der Vormieter zieht aus (Auszug ist die
# Grenze, sein letzter Tag der 30. Juni), der Nachmieter ein. Dieselben
# Lieferungen wie oben. Jeder bekommt seine eigene Abrechnung: das
# Mietfenster bis zum letzten Tag gestutzt, die Rechnungen des Fensters fuer
# die Zeilen, die des ganzen vereinbarten Zeitraums fuer die Einstufung.
# Beleg-Datenschutz beim Mieterwechsel: Die Einstufung bleibt auf dem ganzen
# Zeitraum, im Ausweis stehen mit Nummer und kg aber nur die Rechnungen, die
# das eigene Mietfenster beruehren (Vormieter G-1, Nachmieter G-3). Die
# uebrige Lieferung der Wohnung steht nur als Summe da, ohne Nummer und
# ohne Euro, wie die Nachbarwohnungen.
VORMIETER = Mieter(id=1, name='Mieter 1', einzug=date(2020, 1, 1),
                   auszug=HALBJAHR, wohnung_id=1)
NACHMIETER = Mieter(id=3, name='Mieter 3', einzug=HALBJAHR, auszug=None,
                    wohnung_id=1)


def _wechsel(ich, lieferungen=_lieferungen):
    mieter_liste = [VORMIETER, _mieter(2, 2), NACHMIETER]
    beginn = max(BEGINN, ich.einzug)
    ende = min(ENDE, letzter_tag(ich.auszug)) if ich.auszug else ENDE
    alle = lieferungen()
    im_fenster = tuple(r for r in alle if r.beginn <= ende and r.ende >= beginn)
    return rechne(vorgang(
        [EG, OG], mieter_liste, im_fenster, ich=ich, beginn=beginn, ende=ende,
        abrechnungszeitraum=(BEGINN, ENDE), rechnungen_des_zeitraums=alle))


@pytest.mark.parametrize('ich, eigene, fremde, kosten, vermieter, mieter_teil', [
    (VORMIETER, 'G-1', 'G-3', '30.00', '6.00', '24.00'),
    (NACHMIETER, 'G-3', 'G-1', '45.00', '9.00', '36.00'),
], ids=['Vormieter', 'Nachmieter'])
def test_pool_mieterwechsel_kosten_sind_summe_der_quellen(
        ich, eigene, fremde, kosten, vermieter, mieter_teil):
    ausweis = _wechsel(ich)['co2']

    assert ausweis is not None
    # Mit Nummer nur die Rechnung des eigenen Mietfensters, weder die des
    # anderen Mietverhaeltnisses noch die der Nachbarwohnung.
    assert [q['invoice_number'] for q in ausweis['quellen']] == [eigene]
    assert ausweis['kosten'] == Decimal(kosten)
    assert ausweis['kosten'] == _quellensumme(ausweis)
    assert fremde not in repr(ausweis)
    assert 'G-2' not in repr(ausweis)
    werte = _werte(ausweis)
    fremder_betrag = {'G-1': '30.00', 'G-3': '45.00'}[fremde]
    for betrag in (fremder_betrag, '75.00', '50.00', '125.00'):
        assert Decimal(betrag) not in werte
    # Die uebrige Lieferung der Wohnung nur als Summe: Anzahl und kg.
    assert ausweis['uebrige_rechnungen'] == {'anzahl': 1, 'emission_kg': 500.0}
    # Einstufung ueber den ganzen Zeitraum und den ganzen Pool.
    assert ausweis['emission_kg'] == 1900.0
    assert ausweis['flaeche_qm'] == 100.0
    assert ausweis['wohnungen_anzahl'] == 2
    assert ausweis['stufe'] == 3
    # Das Geld folgt dem eigenen Mietfenster.
    assert ausweis['vermieter_anteil_euro'] == Decimal(vermieter)
    assert ausweis['mieter_anteil_euro'] == Decimal(mieter_teil)
    assert (ausweis['vermieter_anteil_euro'] + ausweis['mieter_anteil_euro']
            <= ausweis['kosten'])


def test_pool_mieterwechsel_geht_kein_vermieteranteil_verloren():
    """Vormieter und Nachmieter zusammen tragen so viel wie ein Mieter allein."""
    vor = _wechsel(VORMIETER)['co2']
    nach = _wechsel(NACHMIETER)['co2']
    allein = _zwei_lieferungen(0)['co2']

    assert (vor['vermieter_anteil_euro'] + nach['vermieter_anteil_euro']
            == allein['vermieter_anteil_euro'])
    assert (vor['mieter_anteil_euro'] + nach['mieter_anteil_euro']
            == allein['mieter_anteil_euro'])


def test_pool_mieterwechsel_ende_als_auszugsgrenze():
    """Steht im Vorgang als ``ende`` die Auszugsgrenze (der Einzugstag des
    Nachmieters) statt des letzten Miettags, zaehlt das Mietfenster trotzdem
    nur bis zum Auszug: Die Rechnung ab dem Einzugstag gehoert dem
    Nachmieter und steht beim Vormieter nur in der Summe."""
    mieter_liste = [VORMIETER, _mieter(2, 2), NACHMIETER]
    alle = _lieferungen()
    im_fenster = tuple(r for r in alle if r.beginn <= HALBJAHR)
    ausweis = rechne(vorgang(
        [EG, OG], mieter_liste, im_fenster, ich=VORMIETER, beginn=BEGINN,
        ende=HALBJAHR, abrechnungszeitraum=(BEGINN, ENDE),
        rechnungen_des_zeitraums=alle))['co2']

    assert [q['invoice_number'] for q in ausweis['quellen']] == ['G-1']
    assert ausweis['kosten'] == Decimal('30.00')
    assert 'G-3' not in repr(ausweis)
    assert ausweis['uebrige_rechnungen'] == {'anzahl': 1, 'emission_kg': 500.0}
    assert ausweis['emission_kg'] == 1900.0
    assert ausweis['stufe'] == 3


@pytest.mark.parametrize('ich, satz, zeile, fremde', [
    (VORMIETER,
     'CO2-KostendieserWohnung:30,00€—davon24,00€aufdiesesMietverhältnis;'
     'derVermieteranteilbeträgt6,00€.',
     'RechnungG-1—500,0kg,30,00€.', ['G-3', '45,00€']),
    (NACHMIETER,
     'CO2-KostendieserWohnung:45,00€—davon36,00€aufdiesesMietverhältnis;'
     'derVermieteranteilbeträgt9,00€.',
     'RechnungG-3—500,0kg,45,00€.', ['G-1', '30,00€']),
], ids=['Vormieter', 'Nachmieter'])
def test_pool_mieterwechsel_pdf_ohne_betraege_der_nachbarwohnung(
        unkomprimiert, ich, satz, zeile, fremde):
    ergebnis = _wechsel(ich)
    text = _geklebt(_erzeuge(ergebnis))

    assert satz in text
    assert zeile in text
    assert ('WeitereRechnungendieserWohnungaußerhalbdiesesMietverhältnisses:'
            '1Rechnung,500,0kg.') in text
    for fremd in fremde + ['75,00€', '50,00€', '125,00€', 'G-2']:
        assert fremd not in text
    assert ('EmissiondergesondertversorgtenWohnungen(2Wohnungen,100,0m²):'
            '1900,0kgCO2imAbrechnungszeitraum—19,0kg/m²a.') in text


# Eine Lieferung, die bis zum Wechseltag reicht (2. Juni bis 1. Juli), beruehrt
# den letzten Monat des Vormieters und den ersten Tag des Nachmieters: Sie
# steht bei beiden mit Nummer und kg. G-1 endet vorher (nur Vormieter), G-3
# beginnt danach (nur Nachmieter). 400 + 100 + 500 kg im EG, 900 kg im OG:
# weiter 1900 kg auf 100 m², 19,0 kg/m²a, Stufe 3.
def _lieferungen_am_wechseltag():
    return (
        gasrechnung(1, 1, kg='400', euro='24.00', betrag='480.00',
                    ende=date(2025, 6, 1)),
        gasrechnung(4, 1, kg='100', euro='6.00', betrag='120.00',
                    beginn=date(2025, 6, 2), ende=HALBJAHR),
        gasrechnung(3, 1, kg='500', euro='45.00', betrag='600.00',
                    beginn=date(2025, 7, 2)),
        gasrechnung(2, 2, kg='900', euro='50.00'),
    )


@pytest.mark.parametrize('ich, eigene, fremde, kosten, uebrige_kg, zeilen', [
    (VORMIETER, ['G-1', 'G-4'], 'G-3', '30.00', 500.0,
     ['RechnungG-1—400,0kg,24,00€.', 'RechnungG-4—100,0kg,6,00€.']),
    (NACHMIETER, ['G-3', 'G-4'], 'G-1', '51.00', 400.0,
     ['RechnungG-4—100,0kg,6,00€.', 'RechnungG-3—500,0kg,45,00€.']),
], ids=['Vormieter', 'Nachmieter'])
def test_pool_mieterwechsel_rechnung_am_wechseltag_bei_beiden(
        unkomprimiert, ich, eigene, fremde, kosten, uebrige_kg, zeilen):
    ergebnis = _wechsel(ich, _lieferungen_am_wechseltag)
    ausweis = ergebnis['co2']

    assert sorted(q['invoice_number'] for q in ausweis['quellen']) == eigene
    assert ausweis['kosten'] == Decimal(kosten)
    assert ausweis['kosten'] == _quellensumme(ausweis)
    assert fremde not in repr(ausweis)
    assert 'G-2' not in repr(ausweis)
    assert ausweis['uebrige_rechnungen'] == {
        'anzahl': 1, 'emission_kg': uebrige_kg}
    # Die Einstufung bleibt auf dem ganzen Zeitraum und dem ganzen Pool.
    assert ausweis['emission_kg'] == 1900.0
    assert ausweis['flaeche_qm'] == 100.0
    assert ausweis['kg_pro_qm'] == 19.0
    assert ausweis['stufe'] == 3

    text = _geklebt(_erzeuge(ergebnis))
    for zeile in zeilen:
        assert zeile in text
    kg_text = f'{uebrige_kg:.1f}'.replace('.', ',')
    assert ('WeitereRechnungendieserWohnungaußerhalbdiesesMietverhältnisses:'
            f'1Rechnung,{kg_text}kg.') in text
    assert fremde not in text
    assert 'G-2' not in text
