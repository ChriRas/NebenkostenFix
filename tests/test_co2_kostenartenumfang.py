"""CO2-Ausweis der Gasetagenheizung und Auswahl der Kostenarten.

Befund: Die Einstufung der gesondert versorgten Wohnungen (§ 5 Abs. 1 S. 2
CO2KostAufG) las alle Rechnungen des Zeitraums und beachtete die Auswahl der
Kostenarten nicht. Eine Teilabrechnung ohne Heizkosten (etwa nur die
Grundsteuer) in einem Haus mit direkt zugeordneten Heizrechnungen bekam
deshalb E-CO2-AUSWEIS-FEHLT, sobald an einer Heizrechnung des Pools die
CO2-Angabe fehlte -- die Abrechnung liess sich nicht festschreiben, obwohl
sie gar keine Heizkosten enthielt. Mit vollstaendigen Angaben stand ein
CO2-Ausweis mit 0,00 € auf dem Blatt. Der Anlagenweg bekommt dagegen nur die
Heizrechnungen im Umfang.

Gerechnet wird jetzt nur, wenn die eigene direkte Heizrechnung der Wohnung
im Umfang liegt. Der Pool (Flaeche und Emission der Nachbarn) kommt weiter
aus allen Rechnungen des Zeitraums. Der Hinweis W-HKV-OHNE-ANLAGE entfaellt
ebenso, wenn keine Heizrechnung im Umfang liegt, die diese Wohnung betrifft
(die eigene, oder ohne eigene irgendeine direkte des Hauses).

*Haette diesen Fehler gefunden:*
``test_teilabrechnung_ohne_heizkosten_sperrt_nicht``.

Zweiter Befund, Ausweis bei zwei eigenen Heiz-Kostenarten: Traegt die eigene
Wohnung zwei direkte Heiz-Kostenarten und ist nur eine davon gewaehlt,
nannte der Ausweis CO2-Kosten und Quellen auch aus der nicht gewaehlten --
Betraege, die diese Abrechnung gar nicht umlegt. Die Einstufung (kg/m²,
Stufe) kommt weiter aus allen Rechnungen des Zeitraums; Kosten und Quellen
der eigenen Wohnung nur aus Rechnungen im Umfang (``im_umfang``).

*Haette diesen Fehler gefunden:*
``test_zwei_eigene_heizkostenarten_ausweis_nennt_nur_die_gewaehlte``.

Alle Daten sind erfunden.
"""

from datetime import date
from decimal import Decimal

from nebenkostenfix import co2
from nebenkostenfix.rechenkern import Kategorie, Rechnung, Wohnung, rechne
from tests.test_co2_etagenheizung import (
    BEGINN,
    ENDE,
    GAS,
    fehlt,
    gasrechnung,
    mieter,
    vorgang,
)
from tests.test_pdf_heizung_co2 import _erzeuge, _geklebt, unkomprimiert  # noqa: F401

GRUNDSTEUER = Kategorie(id=2, name='Grundsteuer', braucht_zaehler=False,
                        betrkv_nr=1)
NACHBAR_GAS = Kategorie(id=5, name='Gas OG', braucht_zaehler=False,
                        betrkv_nr=4)
# Eine zweite eigene Heiz-Kostenart derselben Wohnung (z. B. eine eigens
# gefuehrte Gasnachlieferung), ebenfalls direkt zugeordnet.
NACHLIEFERUNG = Kategorie(id=6, name='Gas Nachlieferung', braucht_zaehler=False,
                          betrkv_nr=4)

EG = Wohnung(id=1, name='EG', qm=40.0)
OG = Wohnung(id=2, name='OG', qm=60.0)


def _grundsteuer():
    return Rechnung(id=20, kategorie=GRUNDSTEUER, betrag=Decimal('500.00'),
                    beginn=BEGINN, ende=ENDE, nummer='GS-1')


def _pool(og_rechnung=None, **kw):
    """Zwei Wohnungen mit Gasetagenheizung, dazu die Grundsteuer des Hauses."""
    og = og_rechnung or gasrechnung(2, 2, kg='900', euro='50.00')
    return vorgang(
        [EG, OG], [mieter(1, 1), mieter(2, 2)],
        [gasrechnung(1, 1, kg='1000', euro='70.00'), og, _grundsteuer()],
        **kw)


def _hkv_ohne_anlage(ergebnis):
    return [w for w in ergebnis['warnings']
            if w.startswith('W-HKV-OHNE-ANLAGE')]


def test_teilabrechnung_ohne_heizkosten_sperrt_nicht():
    """Nur die Grundsteuer, die Nachbarwohnung ohne CO2-Angabe: keine Sperre."""
    ergebnis = rechne(_pool(
        og_rechnung=gasrechnung(2, 2, kg=None, euro=None),
        kategorien_filter=(GRUNDSTEUER.id,)))

    assert not fehlt(ergebnis)
    assert ergebnis['co2'] is None
    assert {z['category'] for z in ergebnis['line_items']} == {'Grundsteuer'}


def test_teilabrechnung_ohne_heizkosten_hat_keinen_ausweis():
    """Vollstaendige Angaben: trotzdem kein Ausweis mit 0,00 € auf dem Blatt."""
    ergebnis = rechne(_pool(kategorien_filter=(GRUNDSTEUER.id,)))

    assert ergebnis['co2'] is None
    assert not fehlt(ergebnis)
    assert ergebnis['landlord_share']['total_amount'] == Decimal('0.00')


def test_teilabrechnung_ohne_heizkosten_ohne_hinweis_hkv():
    ergebnis = rechne(_pool(kategorien_filter=(GRUNDSTEUER.id,)))

    assert not _hkv_ohne_anlage(ergebnis)


def test_auswahl_mit_der_eigenen_heizung_rechnet_wie_die_volle_abrechnung():
    """Liegt die eigene Gasrechnung im Umfang, bleibt alles wie ohne Auswahl:
    der Pool zaehlt die Nachbarwohnung mit, auch der Hinweis bleibt."""
    voll = rechne(_pool())
    teil = rechne(_pool(kategorien_filter=(GAS.id, GRUNDSTEUER.id)))

    assert teil['co2'] == voll['co2']
    assert teil['co2']['wohnungen_anzahl'] == 2
    assert teil['co2']['kg_pro_qm'] == 19.0
    assert _hkv_ohne_anlage(teil) == _hkv_ohne_anlage(voll)
    assert _hkv_ohne_anlage(teil)


def test_auswahl_mit_der_eigenen_heizung_sperrt_weiter():
    """Fehlt im Pool eine Angabe und liegt die eigene Heizung im Umfang,
    bleibt E-CO2-AUSWEIS-FEHLT (alles oder nichts)."""
    ergebnis = rechne(_pool(
        og_rechnung=gasrechnung(2, 2, kg=None, euro=None),
        kategorien_filter=(GAS.id,)))

    assert ergebnis['co2'] is None
    meldung = fehlt(ergebnis)
    assert meldung and 'G-2' in meldung[0]
    assert meldung[0].startswith(co2.AUSWEIS_FEHLT)


def _je_wohnung_eine_heizkostenart(**kw):
    """EG traegt GAS, OG die eigene Kostenart NACHBAR_GAS."""
    og = Rechnung(
        id=2, kategorie=NACHBAR_GAS, betrag=Decimal('1200.00'),
        beginn=BEGINN, ende=ENDE, wohnung_id=2, nummer='G-2',
        co2_emission_kg=Decimal('900'), co2_kosten=Decimal('50.00'))
    return rechne(_pool(og_rechnung=og, **kw))


def test_hinweis_hkv_nennt_bei_eigener_heizung_alle_wohnungen():
    """Nur die eigene Heizkostenart gewaehlt: der Hinweis lautet wie bei der
    vollen Abrechnung und nennt beide Wohnungen."""
    voll = _hkv_ohne_anlage(_je_wohnung_eine_heizkostenart())
    teil = _hkv_ohne_anlage(_je_wohnung_eine_heizkostenart(
        kategorien_filter=(GAS.id,)))

    assert voll and 'EG, OG' in voll[0]
    assert teil == voll


def test_hinweis_hkv_entfaellt_bei_nur_der_nachbarheizung():
    ergebnis = _je_wohnung_eine_heizkostenart(
        kategorien_filter=(NACHBAR_GAS.id,))

    assert not _hkv_ohne_anlage(ergebnis)


def _ohne_eigene_heizrechnung(**kw):
    """EG ohne eigene Heizrechnung, OG mit direkter Gasrechnung (wie in
    test_hinweise_heizkostenv), dazu die Grundsteuer des Hauses."""
    return rechne(vorgang(
        [EG, OG], [mieter(1, 1), mieter(2, 2)],
        [gasrechnung(2, 2), _grundsteuer()], **kw))


def test_ohne_eigene_heizrechnung_hinweis_wie_ohne_auswahl():
    """Der Dialog schickt immer eine Auswahl: Liegt eine direkte Heizrechnung
    des Hauses im Umfang, lautet der Hinweis wie bei der vollen Abrechnung."""
    voll = _hkv_ohne_anlage(_ohne_eigene_heizrechnung())
    teil = _hkv_ohne_anlage(_ohne_eigene_heizrechnung(
        kategorien_filter=(GAS.id, GRUNDSTEUER.id)))

    assert voll and '(OG)' in voll[0]
    assert teil == voll


def test_ohne_eigene_heizrechnung_kein_hinweis_ohne_heizkosten():
    ergebnis = _ohne_eigene_heizrechnung(kategorien_filter=(GRUNDSTEUER.id,))

    assert not _hkv_ohne_anlage(ergebnis)


def test_nur_die_heizung_der_nachbarwohnung_im_umfang():
    """Gewaehlt ist nur die Kostenart, die die Nachbarwohnung traegt: Die
    eigene Heizung liegt nicht im Umfang, also kein Ausweis und keine Sperre."""
    fremd = Rechnung(
        id=2, kategorie=NACHBAR_GAS, betrag=Decimal('1200.00'),
        beginn=BEGINN, ende=ENDE, wohnung_id=2, nummer='G-2')
    ergebnis = rechne(_pool(og_rechnung=fremd,
                            kategorien_filter=(NACHBAR_GAS.id,)))

    assert ergebnis['co2'] is None
    assert not fehlt(ergebnis)


def _nachlieferung(id=6, kg='200', euro='15.00', beginn=BEGINN, ende=ENDE):
    """Rechnung der zweiten eigenen Heiz-Kostenart der Wohnung EG."""
    return Rechnung(
        id=id, kategorie=NACHLIEFERUNG, betrag=Decimal('300.00'),
        beginn=beginn, ende=ende, wohnung_id=1, nummer=f'N-{id}',
        co2_emission_kg=Decimal(kg), co2_kosten=Decimal(euro))


def _zwei_eigene_heizkostenarten(**kw):
    """EG traegt GAS (G-1) und NACHLIEFERUNG (N-6), OG nur GAS (G-2)."""
    return rechne(vorgang(
        [EG, OG], [mieter(1, 1), mieter(2, 2)],
        [gasrechnung(1, 1, kg='1000', euro='70.00'), _nachlieferung(),
         gasrechnung(2, 2, kg='900', euro='50.00'), _grundsteuer()],
        **kw))


EINSTUFUNG = ('stufe', 'mieter_prozent', 'vermieter_prozent', 'emission_kg',
              'kg_pro_qm', 'wohnungen_anzahl', 'flaeche_qm')


def test_zwei_eigene_heizkostenarten_ausweis_nennt_nur_die_gewaehlte():
    """Nur GAS gewaehlt: Kosten und Quellen nur aus G-1, die Einstufung wie
    bei der vollen Abrechnung (alle Rechnungen des Zeitraums)."""
    voll = _zwei_eigene_heizkostenarten()['co2']
    teil = _zwei_eigene_heizkostenarten(
        kategorien_filter=(GAS.id, GRUNDSTEUER.id))['co2']

    assert [q['invoice_number'] for q in voll['quellen']] == ['G-1', 'N-6']
    assert [q['invoice_number'] for q in teil['quellen']] == ['G-1']
    assert 'N-6' not in repr(teil)
    assert teil['kosten'] == Decimal('70.00')
    # Der Ausweis passt zur Abrechnung: die Kosten teilen sich genau in die
    # Anteile, die diese Abrechnung umlegt.
    assert teil['kosten'] == (teil['mieter_anteil_euro']
                              + teil['vermieter_anteil_euro'])
    assert {k: teil[k] for k in EINSTUFUNG} == {k: voll[k] for k in EINSTUFUNG}
    assert teil['emission_kg'] == 2100.0


def test_zwei_eigene_heizkostenarten_nur_die_zweite_gewaehlt():
    teil = _zwei_eigene_heizkostenarten(
        kategorien_filter=(NACHLIEFERUNG.id,))['co2']
    voll = _zwei_eigene_heizkostenarten()['co2']

    assert [q['invoice_number'] for q in teil['quellen']] == ['N-6']
    assert 'G-1' not in repr(teil)
    assert teil['kosten'] == Decimal('15.00')
    assert teil['kosten'] == (teil['mieter_anteil_euro']
                              + teil['vermieter_anteil_euro'])
    assert {k: teil[k] for k in EINSTUFUNG} == {k: voll[k] for k in EINSTUFUNG}


def test_zwei_eigene_heizkostenarten_pdf_nennt_die_andere_nicht(unkomprimiert):
    text = _geklebt(_erzeuge(_zwei_eigene_heizkostenarten(
        kategorien_filter=(GAS.id, GRUNDSTEUER.id))))

    assert 'RechnungG-1' in text
    assert 'N-6' not in text
    assert 'CO2-KostendieserWohnung:70,00€' in text


def test_zwei_eigene_heizkostenarten_beim_mieterwechsel():
    """Die Rechnungen aus der Zeit des anderen Mietverhaeltnisses bleiben,
    wie sie ohne Auswahl sind (Summe aus Anzahl und kg); aus dem eigenen
    Mietfenster nennt der Ausweis nur die gewaehlte Kostenart."""
    w = Wohnung(id=1, name='EG', qm=50.0)
    vor = mieter(1, 1, einzug=date(2024, 1, 1), auszug=date(2025, 6, 1))
    neu = mieter(2, 1, einzug=date(2025, 6, 1))
    juni = date(2025, 6, 1)
    mai_ende = date(2025, 5, 31)
    erste = gasrechnung(1, 1, kg='475', euro='30.00', betrag='600.00',
                        ende=mai_ende)
    zweite = gasrechnung(3, 1, kg='475', euro='30.00', betrag='600.00',
                         beginn=juni)
    alt = _nachlieferung(id=7, kg='100', euro='8.00', ende=mai_ende)
    neu_nach = _nachlieferung(id=6, kg='100', euro='8.00', beginn=juni)

    def ausweis(**kw):
        return rechne(vorgang(
            [w], [vor, neu], [zweite, neu_nach], ich=neu, beginn=juni,
            abrechnungszeitraum=(BEGINN, ENDE),
            rechnungen_des_zeitraums=(erste, zweite, alt, neu_nach),
            **kw))['co2']

    voll = ausweis()
    teil = ausweis(kategorien_filter=(GAS.id,))

    assert [q['invoice_number'] for q in voll['quellen']] == ['G-3', 'N-6']
    assert [q['invoice_number'] for q in teil['quellen']] == ['G-3']
    assert teil['kosten'] == Decimal('30.00')
    assert teil['uebrige_rechnungen'] == voll['uebrige_rechnungen'] == {
        'anzahl': 2, 'emission_kg': 575.0}
    assert {k: teil[k] for k in EINSTUFUNG} == {k: voll[k] for k in EINSTUFUNG}
