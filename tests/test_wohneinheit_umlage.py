"""Umlage nach Wohneinheiten: jede Wohnung trägt denselben Anteil.

Hauswart, Hausreinigung, Winterdienst oder Allgemeinstrom sind oft zu
gleichen Teilen je Wohnung vereinbart. Der Anteil ist der zeitanteilige
Rechnungsbetrag geteilt durch die Zahl der aktiven Wohnungen. Leere und
selbst genutzte Wohnungen zählen mit; ihren Anteil trägt der Vermieter,
taggenau und ausgewiesen (R-NUM-05).

Alle Daten sind erfunden, gerechnet in 2025 (365 Tage).
"""
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from nebenkostenfix.geld import runde
from nebenkostenfix.rechenkern import (BillingDataError, Heizungsanlage, Kategorie,
                                       Mieter, Rechnung, Vorgang, Wohnung,
                                       pruefe, rechne)

BEGINN = date(2025, 1, 1)
ENDE = date(2025, 12, 31)
HAUSWART = Kategorie(id=1, name='Hauswart', braucht_zaehler=False, betrkv_nr=14)
HEIZUNG = Kategorie(id=4, name='Heizung', braucht_zaehler=False, betrkv_nr=4)

A = Mieter(id=1, name='Mieter A', einzug=date(2020, 1, 1), auszug=None, wohnung_id=1)
B = Mieter(id=2, name='Mieter B', einzug=date(2020, 1, 1), auszug=None, wohnung_id=2)
# Der Lader reicht das Mietende als halboffene Grenze herein: letzter
# Miettag ist der 30.06.2025.
C = Mieter(id=3, name='Mieter C', einzug=date(2020, 1, 1), auszug=date(2025, 7, 1),
           wohnung_id=3)


def _rechnung(betrag='900.00', kategorie=HAUSWART, **felder):
    return Rechnung(id=1, kategorie=kategorie, betrag=Decimal(betrag),
                    beginn=BEGINN, ende=ENDE, nummer='R-1', **felder)


def _haus(rechnung=None, *, flaechen=(50.0, 80.0, 120.0), mieter=(A, B, C), art='einheit',
          kategorie=HAUSWART):
    wohnungen = tuple(Wohnung(id=i, name=f'Wohnung {name}', qm=qm)
                      for i, name, qm in zip((1, 2, 3), 'ABC', flaechen))
    return Vorgang(
        mieter=mieter[0], wohnung=wohnungen[0], immobilie_id=1,
        immobilie_name='Musterweg 1', beginn=BEGINN, ende=ENDE,
        wohnungen=wohnungen, mieter_der_immobilie=tuple(mieter),
        profile={kategorie.id: art},
        rechnungen=(rechnung or _rechnung(kategorie=kategorie),))


def _fuer(welt, mieter):
    """Dieselbe Welt aus Sicht eines anderen Mieters, auf seine Mietzeit gestutzt."""
    wohnung = next(w for w in welt.wohnungen if w.id == mieter.wohnung_id)
    ende = date.fromordinal(mieter.auszug.toordinal() - 1) if mieter.auszug else ENDE
    return replace(welt, mieter=mieter, wohnung=wohnung,
                   beginn=max(BEGINN, mieter.einzug), ende=min(ENDE, ende))


def _betrag(welt, mieter):
    return rechne(_fuer(welt, mieter))['total_amount']


def test_beispiel_mit_leerstand_geht_auf_den_cent_auf():
    """900,00 € auf drei Wohnungen, C ist bis 30.06. vermietet und dann leer.

    Je Wohnung 900 / 3 = 300,00 €. C zahlt 300 × 181/365 = 148,77 €, der
    Vermieter für den Leerstand 300 × 184/365 = 151,23 €.
    """
    welt = _haus()
    ergebnis = rechne(welt)
    vermieter = ergebnis['landlord_share']

    assert _betrag(welt, A) == Decimal('300.00')
    assert _betrag(welt, B) == Decimal('300.00')
    assert _betrag(welt, C) == Decimal('148.77')
    assert vermieter['total_amount'] == Decimal('151.23')
    assert vermieter['leerstand_amount'] == Decimal('151.23')
    assert vermieter['eigennutzung_amount'] == 0
    assert sum(_betrag(welt, m) for m in (A, B, C)) + vermieter['total_amount'] == 900


def test_zeile_nennt_schluessel_und_rechenweg():
    zeile = rechne(_fuer(_haus(), C))['line_items'][0]
    assert zeile['billing_type'] == 'einheit'
    assert zeile['description'] == 'Umlage nach Wohneinheiten (1 von 3 Wohnungen)'
    assert [(text, runde(betrag)) for text, betrag in zeile['rechenweg']] == [
        ('Rechnungsbetrag', Decimal('900.00')),
        ('anteilig 181 von 365 Tagen', Decimal('446.30')),
        ('nach Wohneinheiten 1 von 3', Decimal('148.77'))]
    assert zeile['sub_items'] == [{
        'type': 'allgemein',
        'description': 'Umlage nach Wohneinheiten (1 von 3 Wohnungen)',
        'cost': Decimal('148.77')}]


def test_vermieterposition_nennt_einheiten_statt_flaeche():
    position = rechne(_haus())['landlord_share']['positions'][0]
    assert position['total_units'] == 3
    assert 'total_sqm' not in position
    assert [(e['apartment'], e['vacant_days']) for e in position['units']] == [('Wohnung C', 184)]
    assert 'Leerstand (Wohnung C)' in position['description']


@pytest.mark.parametrize('flaechen', [(0, 0, 0), (None, None, None), (None, 80.0, 120.0)])
def test_fehlende_wohnflaechen_blockieren_nicht(flaechen):
    welt = _haus(flaechen=flaechen)
    ergebnis = rechne(welt)
    assert ergebnis['total_amount'] == Decimal('300.00')
    assert ergebnis['landlord_share']['total_amount'] == Decimal('151.23')
    assert not [c for c in pruefe(welt)['checks'] if c.get('blocking')]


def test_fehlende_flaeche_einer_anderen_wohnung_warnt_nur_wenn_sie_zaehlt():
    """Nach Einheiten ist der Anteil auch ohne Fläche richtig, nach Fläche nicht."""
    flaechen = (50.0, None, 120.0)
    nach_einheiten = rechne(_haus(flaechen=flaechen))
    assert nach_einheiten['total_amount'] == Decimal('300.00')
    assert nach_einheiten['warnings'] == []

    welt = _haus(flaechen=flaechen)
    reinigung = Kategorie(id=2, name='Reinigung', braucht_zaehler=False, betrkv_nr=9)
    gemischt = replace(welt, rechnungen=welt.rechnungen + (
        replace(_rechnung(kategorie=reinigung), id=2, nummer='R-2'),))
    assert any('fehlt die Wohnfläche' in w for w in rechne(gemischt)['warnings'])


def test_fehlende_flaeche_warnt_bei_wohnungen_mit_eigener_heizrechnung():
    """Die CO2-Stufe der Etagenheizungen braucht die Flächen weiterhin.

    Zwei Wohnungen mit je 950 kg CO2: bei 50 + 50 m² sind es 19 kg/m²
    (Stufe 3). Fehlt die Fläche der Nachbarwohnung, zählt sie als 0, es
    werden 38 kg/m² (Stufe 7). Dann muss die Warnung stehen bleiben, auch
    wenn die Hausrechnung nach Wohneinheiten umgelegt wird.
    """
    def ergebnis(flaeche_nachbar):
        haus = _haus(flaechen=(50.0, flaeche_nachbar), mieter=(A, B))
        heizrechnungen = tuple(
            Rechnung(id=10 + w.id, kategorie=HEIZUNG, betrag=Decimal('1200.00'),
                     beginn=BEGINN, ende=ENDE, wohnung_id=w.id, nummer=f'G-{w.id}',
                     co2_emission_kg=Decimal('950'), co2_kosten=Decimal('60.00'))
            for w in haus.wohnungen)
        return rechne(replace(haus, rechnungen=haus.rechnungen + heizrechnungen))

    def flaechenwarnungen(ergebnis):
        return [w for w in ergebnis['warnings'] if 'fehlt die Wohnfläche' in w]

    vollstaendig, lueckenhaft = ergebnis(50.0), ergebnis(None)

    assert vollstaendig['co2']['stufe'] == 3
    assert flaechenwarnungen(vollstaendig) == []
    assert lueckenhaft['co2']['stufe'] == 7
    assert len(flaechenwarnungen(lueckenhaft)) == 1


def test_gutschrift_wird_verteilt():
    welt = _haus(_rechnung('-900.00'))
    assert _betrag(welt, A) == Decimal('-300.00')
    assert _betrag(welt, C) == Decimal('-148.77')
    assert rechne(welt)['landlord_share']['total_amount'] == Decimal('-151.23')


@pytest.mark.parametrize('betrag, anteil', [('100.00', '33.33'), ('-100.00', '-33.33')])
def test_rundung_je_mieter_verteilt_den_restcent_nicht(betrag, anteil):
    """100,00 € auf drei vermietete Wohnungen: 3 × 33,33 € = 99,99 €.

    Gerundet wird je Mieter. Der fehlende Cent wird keinem Mieter zugeschlagen
    und erscheint auch nicht als Vermieteranteil.
    """
    alle = (A, B, replace(C, auszug=None))
    welt = _haus(_rechnung(betrag), mieter=alle)
    assert [_betrag(welt, m) for m in alle] == [Decimal(anteil)] * 3
    assert rechne(welt)['landlord_share']['total_amount'] == 0


@pytest.mark.parametrize('betrag', ['900.00', '-900.00'])
def test_mieterwechsel_ohne_luecke_laesst_nichts_beim_vermieter(betrag):
    nachmieter = Mieter(id=4, name='Mieter D', einzug=date(2025, 7, 1), auszug=None,
                        wohnung_id=3)
    alle = (A, B, C, nachmieter)
    welt = _haus(_rechnung(betrag), mieter=alle)
    assert rechne(welt)['landlord_share']['total_amount'] == 0
    assert abs(_betrag(welt, nachmieter)) == Decimal('151.23')
    assert sum(_betrag(welt, m) for m in alle) == Decimal(betrag)


def test_mieterwechsel_mit_luecke_ist_taggenau():
    """Juli leer (31 Tage), ab August Nachmieter (153 Tage)."""
    nachmieter = Mieter(id=4, name='Mieter D', einzug=date(2025, 8, 1), auszug=None,
                        wohnung_id=3)
    alle = (A, B, C, nachmieter)
    welt = _haus(mieter=alle)
    leerstand = rechne(welt)['landlord_share']['total_amount']
    assert leerstand == Decimal('25.48')
    assert _betrag(welt, nachmieter) == Decimal('125.75')
    assert sum(_betrag(welt, m) for m in alle) + leerstand == 900


def test_eigennutzung_zaehlt_mit_und_ist_getrennt_ausgewiesen():
    welt = _haus(mieter=(A, B))
    welt = replace(welt, wohnungen=(*welt.wohnungen[:2],
                                    replace(welt.wohnungen[2], eigennutzung=True)))
    ergebnis = rechne(welt)
    assert ergebnis['total_amount'] == Decimal('300.00')
    assert ergebnis['landlord_share']['eigennutzung_amount'] == Decimal('300.00')
    assert ergebnis['landlord_share']['leerstand_amount'] == 0


def test_inaktive_wohnung_zaehlt_nicht_mit():
    welt = _haus(mieter=(A, B))
    welt = replace(welt, wohnungen=(*welt.wohnungen[:2],
                                    replace(welt.wohnungen[2], ist_aktiv=False)))
    ergebnis = rechne(welt)
    assert ergebnis['total_amount'] == Decimal('450.00')
    assert ergebnis['landlord_share']['positions'] == []


def test_ohne_aktive_wohnung_sagt_der_kern_was_fehlt():
    """Kein Teilen durch null: Vorprüfung und Abrechnung nennen den Grund."""
    welt = _haus(mieter=(A,))
    welt = replace(welt, wohnungen=tuple(replace(w, ist_aktiv=False) for w in welt.wohnungen))
    with pytest.raises(BillingDataError, match='keine aktive Wohnung'):
        rechne(welt)
    sperren = [c for c in pruefe(welt)['checks'] if c.get('blocking')]
    assert [c['meter_type'] for c in sperren] == ['Umlage nach Wohneinheiten']
    assert 'keine aktive Wohnung' in sperren[0]['message']


def test_ignoriert_beim_nachbarn_verkleinert_den_nenner_nicht():
    welt = _haus()
    welt = replace(welt, profile_der_immobilie={
        1: {HAUSWART.id: 'einheit'}, 2: {HAUSWART.id: 'ignoriert'}, 3: {HAUSWART.id: 'einheit'}})
    assert rechne(welt)['total_amount'] == Decimal('300.00')
    assert _betrag(replace(welt, profile={HAUSWART.id: 'ignoriert'}), B) == 0


@pytest.mark.parametrize('nachbar', ['qm', 'personen'])
def test_gemischte_profile_rechnen_wie_bisher_je_mieter_fuer_sich(nachbar):
    """Wie bei qm neben personen: jeder Mieter nach seinem eigenen Schlüssel."""
    welt = _haus(mieter=(A, B))
    welt = replace(welt, profile_der_immobilie={
        1: {HAUSWART.id: 'einheit'}, 2: {HAUSWART.id: nachbar}})
    assert _betrag(welt, A) == Decimal('300.00')
    allein = _betrag(_haus(mieter=(A, B), art=nachbar), B)
    assert _betrag(replace(welt, profile={HAUSWART.id: nachbar}), B) == allein


def test_neben_prozent_bleibt_die_absage():
    welt = _haus(mieter=(A, B))
    welt = replace(welt, prozentanteile_der_immobilie={2: {HAUSWART.id: Decimal('30')}},
                   profile_der_immobilie={1: {HAUSWART.id: 'einheit'},
                                          2: {HAUSWART.id: 'prozent'}})
    with pytest.raises(BillingDataError, match='gemischt'):
        rechne(welt)


def test_rechnung_einer_wohnung_bleibt_ganz_bei_ihr():
    welt = _haus(_rechnung(wohnung_id=1))
    ergebnis = rechne(welt)
    assert ergebnis['total_amount'] == Decimal('900.00')
    assert ergebnis['line_items'][0]['billing_type'] == 'direkt'
    assert _betrag(welt, B) == 0


def test_heizkosten_ohne_zuordnung_warnen_auch_nach_wohneinheiten():
    """Die Warnung bleibt und nennt die Verteilung, die wirklich gerechnet wird."""
    ergebnis = rechne(_haus(kategorie=HEIZUNG))
    warnung = next(w for w in ergebnis['warnings'] if 'W-HEIZKOSTEN-OHNE-ZUORDNUNG' in w)
    assert 'nach Wohneinheiten' in warnung
    assert 'nach Wohnfläche' not in warnung
    assert '§ 7 und § 8 HeizkostenV' in warnung


def test_anlagenrechnung_folgt_weiter_der_heizkostenverordnung():
    """Mit Heizungsanlage ändert das Kostenprofil an der Verteilung nichts (D-46)."""
    anlage = Heizungsanlage(id=7, name='Zentralheizung', versorgt='heizung')
    ergebnisse = []
    for art in ('einheit', 'qm'):
        welt = _haus(_rechnung(kategorie=HEIZUNG, heizungsanlage_id=7),
                     kategorie=HEIZUNG, art=art)
        ergebnisse.append(rechne(replace(welt, heizungsanlagen=(anlage,))))
    assert ergebnisse[0]['line_items'][0]['billing_type'] == 'heizkosten'
    assert ergebnisse[0] == ergebnisse[1]


def test_uebersichtsblatt_und_csv_tragen_die_beschriftung():
    from nebenkostenfix.csv_export import _umlageart
    from nebenkostenfix.pdf_uebersicht import anteil_text, schluessel_text
    zeile = rechne(_haus())['line_items'][0]
    assert schluessel_text(zeile) == 'Umlage nach Wohneinheiten'
    assert anteil_text(zeile) == '33,3 %'
    assert _umlageart('einheit') == 'Umlage nach Wohneinheiten'


def test_pdf_zeigt_schluessel_rechenweg_und_vermieteranteil(monkeypatch):
    import reportlab.rl_config
    from nebenkostenfix.pdf_generator import PDFGenerator
    from tests.test_pdf_uebersicht import _blaetter
    monkeypatch.setattr(reportlab.rl_config, 'pageCompression', 0)
    ergebnis = rechne(_haus())
    blaetter = _blaetter(PDFGenerator(
        'Haus', 'Wohnung', 'Mieter', '2025-01-01', '2025-12-31').generate(
        ergebnis['line_items'], ergebnis['total_amount'],
        landlord_share=ergebnis['landlord_share']))
    uebersicht = next(blatt for blatt in blaetter if 'Kostenposition' in blatt)
    assert 'UmlagenachWohneinheiten' in uebersicht
    text = ''.join(blaetter)
    assert 'nachWohneinheiten1von3' in text
    assert 'Leerstand151,23€' in text


# --- Mit Datenbank: Schnittstelle, Lader, Vorprüfung ------------------------


@pytest.fixture
def haus_ohne_flaechen(auth_client):
    from tests.billing_factories import apt, category, house, invoice, tenant
    haus = house()
    mieter = [tenant(apt(haus, name, 0), f'Mieter {name}', date(2020, 1, 1), auszug)
              for name, auszug in (('A', None), ('B', None), ('C', date(2025, 6, 30)))]
    kat = category('Hauswart')
    invoice(haus, kat, 900, BEGINN, ENDE)
    return mieter, kat


def test_schnittstelle_speichert_einheit_und_rechnet_ohne_flaechen(auth_client,
                                                                   haus_ohne_flaechen):
    from nebenkostenfix.billing_engine import BillingEngine
    mieter, kat = haus_ohne_flaechen
    for m in mieter:
        pfad = f'/api/tenants/{m.id}/profiles'
        assert auth_client.post(pfad, json={str(kat.id): 'einheit'}).status_code == 200
        assert auth_client.get(pfad).get_json() == {str(kat.id): 'einheit'}

    betraege = [BillingEngine(m.id, '2025-01-01', '2025-12-31').calculate_bill()
                for m in mieter]
    assert [e['total_amount'] for e in betraege] == [
        Decimal('300.00'), Decimal('300.00'), Decimal('148.77')]
    assert betraege[0]['landlord_share']['total_amount'] == Decimal('151.23')
