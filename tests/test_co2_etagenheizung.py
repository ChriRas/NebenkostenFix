"""CO2-Ausweis fuer gesondert versorgte Wohnungen (Gasetagenheizung).

§ 5 Abs. 1 Satz 2 CO2KostAufG erfasst auch Wohnungen, die ihre Waerme selbst
erzeugen, deren Brennstoff aber der Vermieter einkauft. Die Heizrechnung
haengt dann direkt an der Wohnung (BetrKV Nr. 4, 5 oder 6, ohne Anlage).
Eingestuft wird nach § 5 Abs. 1 S. 2 ueber alle vermieteten, gesondert
versorgten Wohnungen zusammen; weicht der Lieferzeitraum vom
Abrechnungszeitraum ab, wird die Emission nach S. 5 umgerechnet.

Alle Daten sind erfunden.
"""

from datetime import date
from decimal import Decimal

from nebenkostenfix import co2
from nebenkostenfix.rechenkern import (
    Heizungsanlage,
    Kategorie,
    Mieter,
    Rechnung,
    Vorgang,
    Wohnung,
    rechne,
)
from tests.test_pdf_heizung_co2 import _erzeuge, _geklebt, unkomprimiert  # noqa: F401

BEGINN = date(2025, 1, 1)
ENDE = date(2025, 12, 31)

GAS = Kategorie(id=4, name='Gas Etagenheizung', braucht_zaehler=False,
                betrkv_nr=4)
WAERME = Kategorie(id=9, name='Heizung', braucht_zaehler=False, betrkv_nr=4)


def gasrechnung(id, wohnung_id, kg='950', euro='60.00', betrag='1200.00',
                beginn=BEGINN, ende=ENDE):
    return Rechnung(
        id=id, kategorie=GAS, betrag=Decimal(betrag), beginn=beginn,
        ende=ende, wohnung_id=wohnung_id, nummer=f'G-{id}',
        co2_emission_kg=None if kg is None else Decimal(kg),
        co2_kosten=None if euro is None else Decimal(euro))


def mieter(id, wohnung_id, einzug=date(2020, 1, 1), auszug=None):
    return Mieter(id=id, name=f'Mieter {id}', einzug=einzug, auszug=auszug,
                  wohnung_id=wohnung_id)


def vorgang(wohnungen, mieter_liste, rechnungen, ich=None, **kw):
    ich = ich or mieter_liste[0]
    meine = next(w for w in wohnungen if w.id == ich.wohnung_id)
    grund = dict(
        mieter=ich, wohnung=meine, immobilie_id=1,
        immobilie_name='Musterweg 1', beginn=BEGINN, ende=ENDE,
        wohnungen=tuple(wohnungen), mieter_der_immobilie=tuple(mieter_liste),
        profile={}, rechnungen=tuple(rechnungen))
    grund.update(kw)
    return Vorgang(**grund)


def fehlt(ergebnis):
    return [w for w in ergebnis['warnings'] if w.startswith(co2.AUSWEIS_FEHLT)]


def test_umrechnung_auf_den_abrechnungszeitraum():
    """§ 5 Abs. 1 S. 5: Emission des Lieferzeitraums auf den Abrechnungszeitraum."""
    assert co2.auf_abrechnungszeitraum(
        Decimal('359'), 359, 365) == Decimal('365')
    assert co2.auf_abrechnungszeitraum(Decimal('950'), 365, 365) == Decimal('950')


def test_abnahme_eine_wohnung_19_kg_vermieter_12_euro():
    w = Wohnung(id=1, name='EG', qm=50.0)
    ergebnis = rechne(vorgang([w], [mieter(1, 1)], [gasrechnung(1, 1)]))

    assert not fehlt(ergebnis)
    ausweis = ergebnis['co2']
    assert ausweis is not None
    assert ausweis['kg_pro_qm'] == 19.0
    assert ausweis['stufe'] == 3
    assert ausweis['vermieter_prozent'] == 20
    assert ausweis['vermieter_anteil_euro'] == Decimal('12.00')
    assert ausweis['mieter_anteil_euro'] == Decimal('48.00')
    zeile = next(z for z in ergebnis['line_items'] if z['invoice_id'] == 1)
    assert zeile['tenant_cost'] == Decimal('1188.00')
    assert ergebnis['landlord_share']['total_amount'] == Decimal('12.00')


def test_ohne_angaben_sperrt_der_ausweis():
    w = Wohnung(id=1, name='EG', qm=50.0)
    ergebnis = rechne(vorgang(
        [w], [mieter(1, 1)], [gasrechnung(1, 1, kg=None, euro=None)]))

    assert ergebnis['co2'] is None
    meldung = fehlt(ergebnis)
    assert meldung and 'G-1' in meldung[0]
    # Auch Wartungsrechnungen (Nr. 4) brauchen Angaben, 0 ist erlaubt.
    assert '0 kg' in meldung[0]


def test_pool_nach_satz_2_ohne_selbst_genutzte_wohnung():
    """40 m²/1000 kg + 60 m²/900 kg = 1900/100 = 19,0; allein laege 40 m² bei 25,0."""
    a = Wohnung(id=1, name='EG', qm=40.0)
    b = Wohnung(id=2, name='OG', qm=60.0)
    selbst = Wohnung(id=3, name='DG', qm=80.0, eigennutzung=True)
    ergebnis = rechne(vorgang(
        [a, b, selbst], [mieter(1, 1), mieter(2, 2)],
        [gasrechnung(1, 1, kg='1000'), gasrechnung(2, 2, kg='900'),
         gasrechnung(3, 3, kg='100', euro=None)]))

    assert not fehlt(ergebnis)
    assert ergebnis['co2']['kg_pro_qm'] == 19.0
    assert ergebnis['co2']['stufe'] == 3


def _zwei_pool_wohnungen():
    a = Wohnung(id=1, name='EG', qm=40.0)
    b = Wohnung(id=2, name='OG', qm=60.0)
    return rechne(vorgang(
        [a, b], [mieter(1, 1), mieter(2, 2)],
        [gasrechnung(1, 1, kg='1000'), gasrechnung(2, 2, kg='900')]))


def test_pool_nennt_nur_rechnungen_der_eigenen_wohnung():
    """Datenschutz: Die Gasrechnung der fremden Wohnung steht nicht im Ausweis.

    Fuer den Pool stehen nur Summen da: Emission, Wohnflaeche, Zahl der
    Wohnungen.
    """
    ausweis = _zwei_pool_wohnungen()['co2']

    nummern = [q['invoice_number'] for q in ausweis['quellen']]
    assert nummern == ['G-1']
    assert 'G-2' not in repr(ausweis)
    assert ausweis['emission_kg'] == 1900.0
    assert ausweis['flaeche_qm'] == 100.0
    assert ausweis['wohnungen_anzahl'] == 2


def test_pool_pdf_zeigt_keine_fremde_rechnung(unkomprimiert):
    text = _geklebt(_erzeuge(_zwei_pool_wohnungen()))

    assert 'RechnungG-1' in text
    assert 'G-2' not in text
    # Im Pool ist es nicht die Emission „des Gebaeudes“ (§ 5 Abs. 1 S. 2).
    assert ('EmissiondergesondertversorgtenWohnungen(2Wohnungen,100,0m²):'
            '1900,0kgCO2imAbrechnungszeitraum—19,0kg/m²a.') in text
    # Die CO2-Kosten sind die der eigenen Wohnung, nicht die Summe des Pools.
    assert 'CO2-KostendieserWohnung:60,00€' in text
    assert '120,00€' not in text
    assert 'desGebäudes' not in text


def test_profil_des_mieters_nimmt_keine_fremde_wohnung_aus_dem_pool():
    """Verzichtet der Vermieter bei diesem Mieter auf eine Kostenart, die nur
    die Nachbarwohnung traegt, bleibt deren Ausstoss trotzdem im Pool."""
    nachbar_gas = Kategorie(id=5, name='Gas OG', braucht_zaehler=False,
                            betrkv_nr=4)
    a = Wohnung(id=1, name='EG', qm=40.0)
    b = Wohnung(id=2, name='OG', qm=60.0)
    fremd = Rechnung(
        id=2, kategorie=nachbar_gas, betrag=Decimal('1200.00'),
        beginn=BEGINN, ende=ENDE, wohnung_id=2, nummer='G-2',
        co2_emission_kg=Decimal('900'), co2_kosten=Decimal('60.00'))
    ergebnis = rechne(vorgang(
        [a, b], [mieter(1, 1), mieter(2, 2)],
        [gasrechnung(1, 1, kg='1000'), fremd],
        profile={5: 'ignoriert'}))

    assert ergebnis['co2']['wohnungen_anzahl'] == 2
    assert ergebnis['co2']['kg_pro_qm'] == 19.0


def test_texte_fuehren_zentralheizung_zur_anlage():
    """Direkt zugeordnete Heizrechnung = Etagenheizung; Zentralheizung mit
    Messdienst gehoert an eine Heizungsanlage."""
    from nebenkostenfix.rechenkern import HINWEIS_HEIZKOSTEN_OHNE_ZUORDNUNG

    direkt = co2.HINWEIS_AUSWEIS_FEHLT_DIREKT
    assert direkt.startswith(co2.AUSWEIS_FEHLT)
    assert 'Zentralheizung' in direkt and 'Heizungsanlage' in direkt
    assert 'Etagenheizung' in direkt

    ohne = HINWEIS_HEIZKOSTEN_OHNE_ZUORDNUNG
    assert 'Etagenheizung' in ohne
    assert 'Zentralheizung' in ohne
    assert 'Rechnet Ihr Messdienst je Wohnung ab, ordnen Sie' not in ohne


def test_selbstversorger_mit_direkter_rechnung_gibt_hinweis():
    a = Wohnung(id=1, name='EG', qm=50.0)
    b = Wohnung(id=2, name='OG', qm=50.0, selbstversorger=True)
    ergebnis = rechne(vorgang(
        [a, b], [mieter(1, 1), mieter(2, 2)],
        [gasrechnung(1, 1), gasrechnung(2, 2, kg='5000')]))

    assert ergebnis['co2']['kg_pro_qm'] == 19.0
    assert any(w.startswith('W-CO2-EIGENER-VERTRAG') for w in ergebnis['warnings'])


def test_satz_5_lieferzeitraum_359_tage():
    """1080 kg in 359 Tagen: ohne Umrechnung 21,6 (Stufe 3), mit 22,0 (Stufe 4)."""
    w = Wohnung(id=1, name='EG', qm=50.0)
    rechnung = gasrechnung(1, 1, kg='1080', beginn=date(2025, 1, 7))
    ergebnis = rechne(vorgang([w], [mieter(1, 1)], [rechnung]))

    assert ergebnis['co2']['kg_pro_qm'] == 22.0
    assert ergebnis['co2']['stufe'] == 4


def test_wartung_mit_null_angaben_ist_vollstaendig():
    w = Wohnung(id=1, name='EG', qm=50.0)
    wartung = gasrechnung(2, 1, kg='0', euro='0', betrag='90.00')
    ergebnis = rechne(vorgang([w], [mieter(1, 1)], [gasrechnung(1, 1), wartung]))

    assert not fehlt(ergebnis)
    assert ergebnis['co2']['kg_pro_qm'] == 19.0


def test_einzug_im_juni_gleiche_stufe():
    """Die Stufe gilt fuer das Gebaeude und den ganzen Abrechnungszeitraum."""
    w = Wohnung(id=1, name='EG', qm=50.0)
    vor = mieter(1, 1, einzug=date(2024, 1, 1), auszug=date(2025, 6, 1))
    neu = mieter(2, 1, einzug=date(2025, 6, 1))
    erste = gasrechnung(1, 1, kg='475', euro='30.00', betrag='600.00',
                        ende=date(2025, 5, 31))
    zweite = gasrechnung(2, 1, kg='475', euro='30.00', betrag='600.00',
                         beginn=date(2025, 6, 1))
    ergebnis = rechne(vorgang(
        [w], [vor, neu], [zweite], ich=neu, beginn=date(2025, 6, 1),
        abrechnungszeitraum=(BEGINN, ENDE),
        rechnungen_des_zeitraums=(erste, zweite)))

    assert ergebnis['co2']['kg_pro_qm'] == 19.0
    assert ergebnis['co2']['stufe'] == 3
    assert ergebnis['co2']['vermieter_anteil_euro'] == Decimal('6.00')
    # Beleg-Datenschutz beim Mieterwechsel einer einzelnen Gasetagenheizung:
    # Mit Nummer, kg und Euro steht nur die Rechnung des eigenen
    # Mietfensters, die des Vormieters nur als Summe (Anzahl und kg).
    assert [q['invoice_number'] for q in ergebnis['co2']['quellen']] == ['G-2']
    assert ergebnis['co2']['kosten'] == Decimal('30.00')
    assert ergebnis['co2']['uebrige_rechnungen'] == {
        'anzahl': 1, 'emission_kg': 475.0}
    assert 'G-1' not in repr(ergebnis['co2'])


def test_auszug_im_juni_nennt_nur_eigene_rechnung():
    """Der Vormieter derselben Wohnung sieht die Rechnung des Nachmieters
    nur als Summe; die Einstufung bleibt auf dem ganzen Zeitraum."""
    w = Wohnung(id=1, name='EG', qm=50.0)
    vor = mieter(1, 1, einzug=date(2024, 1, 1), auszug=date(2025, 6, 1))
    neu = mieter(2, 1, einzug=date(2025, 6, 1))
    erste = gasrechnung(1, 1, kg='475', euro='30.00', betrag='600.00',
                        ende=date(2025, 5, 31))
    zweite = gasrechnung(2, 1, kg='475', euro='30.00', betrag='600.00',
                         beginn=date(2025, 6, 1))
    ergebnis = rechne(vorgang(
        [w], [vor, neu], [erste], ich=vor, ende=date(2025, 5, 31),
        abrechnungszeitraum=(BEGINN, ENDE),
        rechnungen_des_zeitraums=(erste, zweite)))

    assert ergebnis['co2']['kg_pro_qm'] == 19.0
    assert ergebnis['co2']['stufe'] == 3
    assert [q['invoice_number'] for q in ergebnis['co2']['quellen']] == ['G-1']
    assert ergebnis['co2']['kosten'] == Decimal('30.00')
    assert ergebnis['co2']['uebrige_rechnungen'] == {
        'anzahl': 1, 'emission_kg': 475.0}
    assert 'G-2' not in repr(ergebnis['co2'])


def test_gemischtes_haus_laesst_den_anlagenweg_unveraendert():
    a = Wohnung(id=1, name='EG', qm=50.0)
    b = Wohnung(id=2, name='OG', qm=50.0)
    anlage = Heizungsanlage(id=1, name='Zentralheizung')
    heiz = Rechnung(
        id=10, kategorie=WAERME, betrag=Decimal('10000.00'), beginn=BEGINN,
        ende=ENDE, heizungsanlage_id=1, heizkostenart='brennstoff',
        co2_kosten=Decimal('2000.00'), co2_emission_kg=Decimal('2200.00'))
    ohne = rechne(vorgang([a, b], [mieter(1, 1), mieter(2, 2)], [heiz],
                          heizungsanlagen=(anlage,)))
    mit = rechne(vorgang([a, b], [mieter(1, 1), mieter(2, 2)],
                         [heiz, gasrechnung(2, 2, kg=None, euro=None)],
                         heizungsanlagen=(anlage,)))

    assert ohne['co2'] is not None
    assert mit['co2'] == ohne['co2']
    assert not fehlt(mit)


def test_ohne_heizrechnung_kein_ausweis_und_keine_warnung():
    w = Wohnung(id=1, name='EG', qm=50.0)
    strom = Rechnung(id=1, kategorie=Kategorie(id=2, name='Allgemeinstrom',
                                               braucht_zaehler=False,
                                               betrkv_nr=11),
                     betrag=Decimal('100.00'), beginn=BEGINN, ende=ENDE,
                     wohnung_id=1)
    ergebnis = rechne(vorgang([w], [mieter(1, 1)], [strom]))
    assert ergebnis['co2'] is None
    assert not fehlt(ergebnis)
