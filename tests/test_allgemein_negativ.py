"""NK-115: eine rechnerisch negative Allgemeinmenge wird benannt.

Befund aus dem Live-Abgleich (Phase 6, NK-111, Klasse B — Fehler im neuen
Stand): Seit NK-097 misst der Zählerzweig Haupt- und Wohnungszähler im
Abrechnungszeitraum und schätzt zwischen den Ablesungen linear. Liegen die
Ablesetage auseinander, kann die Summe der Wohnungszähler im Fenster den
Hauptzähler übersteigen. Der Kern setzt die Allgemeinmenge dann auf 0 —
richtig, eine negative Menge lässt sich nicht verteilen. Er tat das aber
**still**: Die Zeile zeigte 0,00 € Allgemeinanteil ohne ein Wort.

Jetzt steht die Warnung ``W-ZAEHLER-ALLGEMEIN-NEGATIV`` in der Abrechnung.
Messen die Wohnungszähler auch über die ganze Rechnung mehr, ist ihre Summe
der Preisfuß. Bis dahin blieb es der Hauptzähler, und die Mieter zahlten
zusammen mehr als den Rechnungsbetrag.

NK-213 (B6): gemessen wird seither nur zwischen gemeinsamen Ablesungen aller
Zähler, nicht mehr geschätzt im Fenster. Die Warnung nennt den Abschnitt, der
negativ misst. Der alte Fall (Hauptzähler geschätzt, Annas Zähler abgelesen)
warnt nicht mehr, weil dort kein negativer Abschnitt mehr entsteht --
``test_geschaetzter_hauptzaehler_ist_keine_negative_menge`` hält das fest.

*Hätte diesen Fehler gefunden:* ``test_negative_allgemeinmenge_im_abschnitt_warnt``
— vor NK-115 gab es dort keine Warnung.

Die Daten sind synthetisch; jede Zahl ist von Hand nachgerechnet.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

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

KENNUNG = 'W-ZAEHLER-ALLGEMEIN-NEGATIV'

JAHR_BEGINN = date(2025, 1, 1)
JAHR_ENDE = date(2025, 12, 31)
JAHRSGRENZE = date(2026, 1, 1)

WASSER = Kategorie(id=2, name='Frischwasser', braucht_zaehler=True)
STROM = Kategorie(id=5, name='Strom', braucht_zaehler=True)


def _zaehler(id, kat, staende, haupt=False, wohnung_id=None):
    return Zaehler(
        id=id, nummer=f'Z-{id}', kategorie_id=kat.id, kategorie_name=kat.name,
        ist_hauptzaehler=haupt, immobilie_id=1, wohnung_id=wohnung_id,
        staende=tuple(staende))


def _vorgang(zaehler, kat=WASSER, beginn=JAHR_BEGINN, ende=JAHR_ENDE):
    """Zwei Wohnungen, je ein Mieter mit einer Person, Jahresrechnung 1000 EUR."""
    links = Wohnung(id=1, name='EG links', qm=50.0)
    rechts = Wohnung(id=2, name='EG rechts', qm=50.0)
    anna = Mieter(id=1, name='Anna', einzug=date(2020, 1, 1), auszug=None,
                  wohnung_id=1)
    bert = Mieter(id=2, name='Bert', einzug=date(2020, 1, 1), auszug=None,
                  wohnung_id=2)
    return Vorgang(
        mieter=anna,
        wohnung=links,
        immobilie_id=1,
        immobilie_name='Hauptstrasse 1',
        beginn=beginn,
        ende=ende,
        wohnungen=(links, rechts),
        mieter_der_immobilie=(anna, bert),
        profile={kat.id: 'direkt'},
        rechnungen=(Rechnung(id=1, kategorie=kat, betrag=Decimal('1000.00'),
                             beginn=JAHR_BEGINN, ende=JAHR_ENDE),),
        zaehler=tuple(zaehler),
    )


def _wasserzaehler():
    """Hauptzähler 0 -> 100 m³ übers Jahr, gleichmäßig geschätzt.

    Annas Zähler wurde zur Jahresmitte abgelesen: 45 m³ im ersten, 15 m³ im
    zweiten Halbjahr. Berts Zähler 0 -> 30 m³, nur an den Jahresenden.
    """
    return (
        _zaehler(10, WASSER, (Stand(JAHR_BEGINN, 0.0), Stand(JAHRSGRENZE, 100.0)),
                 haupt=True),
        _zaehler(11, WASSER, (Stand(JAHR_BEGINN, 0.0), Stand(date(2025, 7, 1), 45.0),
                              Stand(JAHRSGRENZE, 60.0)), wohnung_id=1),
        _zaehler(12, WASSER, (Stand(JAHR_BEGINN, 0.0), Stand(JAHRSGRENZE, 30.0)),
                 wohnung_id=2),
    )


def _warnungen(ergebnis):
    return [w for w in ergebnis['warnings'] if KENNUNG in w]


def _gemeinsam_abgelesen():
    """Alle drei Zähler am 01.07. abgelesen, das erste Halbjahr misst negativ.

    Hauptzähler 40 + 60 m³, Anna 45 + 15 m³, Bert 5 + 25 m³. Erstes Halbjahr
    40 − (45 + 5) = −10 m³, zweites 60 − (15 + 25) = 20 m³, das Jahr 10 m³.
    """
    return (
        _zaehler(10, WASSER, (Stand(JAHR_BEGINN, 0.0), Stand(date(2025, 7, 1), 40.0),
                              Stand(JAHRSGRENZE, 100.0)), haupt=True),
        _zaehler(11, WASSER, (Stand(JAHR_BEGINN, 0.0), Stand(date(2025, 7, 1), 45.0),
                              Stand(JAHRSGRENZE, 60.0)), wohnung_id=1),
        _zaehler(12, WASSER, (Stand(JAHR_BEGINN, 0.0), Stand(date(2025, 7, 1), 5.0),
                              Stand(JAHRSGRENZE, 30.0)), wohnung_id=2),
    )


def test_geschaetzter_hauptzaehler_ist_keine_negative_menge():
    """NK-213: ohne gemeinsame Ablesung wird nicht im Fenster geschätzt.

    Bis NK-213 schätzte der Kern den Hauptzähler im ersten Halbjahr
    (100 · 181/365 = 49,6 m³) gegen Annas abgelesene 45 m³ und Berts
    geschätzte 14,9 m³: rechnerisch −10,3 m³, angesetzt 0, Warnung. Anna trug
    keinen Allgemeinanteil, obwohl das Jahr 10 m³ allgemein misst.

    Jetzt ist die Rechnung ein Abschnitt, Anna trägt ihre 181 von 730
    Personentagen: 450 EUR Eigenverbrauch + 100 EUR · 181/730 = 474,79 EUR.
    """
    ergebnis = rechne(_vorgang(_wasserzaehler(), ende=date(2025, 6, 30)))
    posten = ergebnis['line_items'][0]

    assert _warnungen(ergebnis) == []
    assert posten['tenant_cost'] == Decimal('474.79')
    assert posten['meter_details']['allgemein_consumption'] == 10.0
    assert posten['meter_details']['allgemein_anteil'] == 2.5


def test_negative_allgemeinmenge_im_abschnitt_warnt():
    """Erstes Halbjahr, gemeinsam abgelesen: 40 − 50 = −10 m³ → angesetzt 0."""
    ergebnis = rechne(_vorgang(_gemeinsam_abgelesen(), ende=date(2025, 6, 30)))

    warnungen = _warnungen(ergebnis)
    assert len(warnungen) == 1
    assert '„Frischwasser“' in warnungen[0]
    assert 'Z-10' in warnungen[0]
    assert 'im Zeitraum 01.01.2025 – 30.06.2025' in warnungen[0]
    assert '-10,0 m³' in warnungen[0]


def test_warnung_empfiehlt_ablesung_am_wechseltag():
    """D-73: 0 mit Warnung bleibt, die Warnung nennt den ordentlichen Weg.

    Kein Ersatzwert — der Vermieter liest beim Mieterwechsel alle Zähler am
    Einzugs- bzw. Auszugstag ab, dann misst die Software die Grenze. Der
    Fachbegriff „Zwischenablesung“ fällt nicht, weil die Oberfläche diese
    Ablesungsart nicht setzen kann; die Anrede ist das Sie (Glossar).
    """
    warnung = _warnungen(rechne(_vorgang(_gemeinsam_abgelesen(), ende=date(2025, 6, 30))))[0]

    assert 'Lesen Sie alle Zähler am selben Tag ab' in warnung
    assert 'am Einzugs- bzw. Auszugstag' in warnung
    assert 'erstellen Sie die Abrechnung erneut' in warnung
    assert 'Zwischenablesung' not in warnung
    assert 'Lies ' not in warnung


def test_der_negative_abschnitt_traegt_nichts():
    """D-73 je Abschnitt: im ersten Halbjahr trägt Anna keinen Allgemeinanteil.

    45 m³ zu 10 EUR (1000 EUR durch 100 m³ des Rechnungszeitraums). Die 10 m³
    des Jahres liegen im zweiten Halbjahr, das nur das andere Fenster trägt.
    """
    posten = rechne(_vorgang(_gemeinsam_abgelesen(), ende=date(2025, 6, 30)))['line_items'][0]

    assert posten['tenant_cost'] == Decimal('450.00')
    assert posten['meter_details']['allgemein_quote'] == 0.0


def test_das_zweite_halbjahr_traegt_den_allgemeinverbrauch():
    """Gegenstück: Annas zweites Halbjahr trägt die Hälfte der 20 m³, die der
    Abschnitt misst, gewogen auf die 10 m³ der Rechnung: 100 EUR · 1/2.
    Eigenverbrauch 15 m³ zu 10 EUR. Beide Halbjahre zusammen tragen also die
    Hälfte des Allgemeinbetrags, wie Anna die Hälfte der Personentage hat."""
    posten = rechne(_vorgang(_gemeinsam_abgelesen(), beginn=date(2025, 7, 1)))['line_items'][0]

    assert posten['tenant_cost'] == Decimal('200.00')
    assert posten['meter_details']['allgemein_quote'] == 0.5


def test_positive_allgemeinmenge_schweigt():
    """Ganzes Jahr: 100 − (60 + 30) = 10 m³ Allgemein — keine Warnung."""
    ergebnis = rechne(_vorgang(_wasserzaehler()))

    assert _warnungen(ergebnis) == []
    assert ergebnis['line_items'][0]['meter_details']['allgemein_consumption'] == 10.0


def test_dualtarif_warnt_auch_fuer_ein_einzelnes_register():
    """Gesamt positiv, aber der Hochtarif negativ: auch das wird benannt.

    Hauptzähler HT 60, NT 40 kWh; Annas Zähler HT 70, NT 0; Berts HT 0,
    NT 10. Gesamt 100 − 80 = 20 kWh, aber HT 60 − 70 = −10 kWh: ohne
    Hinweis bliebe der Hochtarif-Anteil still beim Vermieter.
    """
    zaehler = (
        _zaehler(20, STROM, (Stand(JAHR_BEGINN, 0.0, 0.0),
                             Stand(JAHRSGRENZE, 60.0, 40.0)), haupt=True),
        _zaehler(21, STROM, (Stand(JAHR_BEGINN, 0.0, 0.0),
                             Stand(JAHRSGRENZE, 70.0, 0.0)), wohnung_id=1),
        _zaehler(22, STROM, (Stand(JAHR_BEGINN, 0.0, 0.0),
                             Stand(JAHRSGRENZE, 0.0, 10.0)), wohnung_id=2),
    )
    warnungen = _warnungen(rechne(_vorgang(zaehler, kat=STROM)))

    assert len(warnungen) == 1
    assert 'im Hochtarif' in warnungen[0]
    assert '-10,0 kWh' in warnungen[0]


def test_gleiche_ursache_fuer_wasser_und_entwaesserung_ist_eine_meldung():
    """F-132: Wasserversorgung und Entwässerung lesen denselben Hauptzähler.
    Die Abrechnung meldete dieselbe Ursache zweimal; jetzt ist es eine
    Meldung, die beide Kostenarten nennt. Andere Meldungen bleiben getrennt."""
    from nebenkostenfix.rechenkern import HINWEIS_ALLGEMEIN_NEGATIV, meldungen_buendeln
    werte = dict(zaehler='WA-1', beginn='01.01.2025', ende='31.12.2025',
                 register='', menge='-1,3', einheit='m³', folge='')
    wasser = HINWEIS_ALLGEMEIN_NEGATIV.format(kategorie='Wasserversorgung', **werte)
    abwasser = HINWEIS_ALLGEMEIN_NEGATIV.format(kategorie='Entwässerung', **werte)
    anders = HINWEIS_ALLGEMEIN_NEGATIV.format(kategorie='Strom', **{**werte, 'menge': '-4,0'})
    gebuendelt = meldungen_buendeln([wasser, abwasser, anders, wasser])
    assert len(gebuendelt) == 2
    assert 'Für „Wasserversorgung“ und „Entwässerung“ zeigen' in gebuendelt[0]
    assert gebuendelt[1] == anders


def test_warnung_nennt_auch_falschen_stand_und_zuordnung():
    """F-134: Ein Hauptzähler unter seinen Wohnungszählern kommt nicht nur von
    verschiedenen Ablesetagen. Die Meldung nennt auch den falsch erfassten
    Stand und die falsche Zuordnung, mit einer Handlung dazu."""
    warnung = _warnungen(rechne(_vorgang(_gemeinsam_abgelesen(), ende=date(2025, 6, 30))))[0]

    assert 'ist ein Stand falsch erfasst' in warnung
    assert 'Prüfen Sie die Stände und die Zuordnung der Zähler.' in warnung


STAND_FAELLT = 'W-ZAEHLER-STAND-FAELLT'


def _fallender_annazaehler():
    """Wie oben, nur fällt Annas Zähler im Juli von 45 auf 40 m³ (Tippfehler)."""
    haupt, _, bert = _wasserzaehler()
    anna = _zaehler(11, WASSER, (Stand(JAHR_BEGINN, 0.0), Stand(date(2025, 7, 1), 45.0),
                                 Stand(date(2025, 8, 1), 40.0), Stand(JAHRSGRENZE, 60.0)),
                    wohnung_id=1)
    return haupt, anna, bert


def test_fallender_stand_wird_gemeldet():
    """F-134: Ein Stand, der fällt, rechnete still einen negativen Verbrauch.
    Jetzt steht er als Meldung da, mit beiden Ständen und einer Handlung."""
    ergebnis = rechne(_vorgang(_fallender_annazaehler()))
    warnungen = [w for w in ergebnis['warnings'] if STAND_FAELLT in w]

    assert warnungen == [
        'W-ZAEHLER-STAND-FAELLT · Zähler Z-11 fällt vom 01.07.2025 (45) auf den '
        '01.08.2025 (40). Ein Zähler zählt nur vorwärts; gerechnet wird damit ein '
        'negativer Verbrauch. Prüfen Sie beide Stände auf Tippfehler und korrigieren '
        'Sie den falschen. Wurde der Zähler getauscht, legen Sie den neuen Zähler an '
        'und tragen Sie seine Stände dort ein.']


def test_fallender_stand_wird_nicht_korrigiert():
    """Keine Auto-Korrektur: über das Jahr bleibt Annas Verbrauch 60 m³."""
    posten = rechne(_vorgang(_fallender_annazaehler()))['line_items'][0]

    assert posten['meter_details']['tenant_consumption'] == 60.0


def test_fallender_stand_ausserhalb_des_zeitraums_schweigt():
    """Ein Rückgang vor allen Rechnungen und vor dem Zeitraum ist alt -- still."""
    haupt, _, bert = _wasserzaehler()
    anna = _zaehler(11, WASSER, (Stand(date(2023, 1, 1), 50.0), Stand(date(2023, 6, 1), 0.0),
                                 Stand(JAHR_BEGINN, 0.0), Stand(JAHRSGRENZE, 60.0)),
                    wohnung_id=1)
    ergebnis = rechne(_vorgang((haupt, anna, bert)))

    assert not [w for w in ergebnis['warnings'] if STAND_FAELLT in w]


def test_fallender_stand_steht_in_der_pruefung():
    from nebenkostenfix.rechenkern import pruefe
    meldungen = [c.get('message') or '' for c in pruefe(_vorgang(_fallender_annazaehler()))['checks']]

    assert any(STAND_FAELLT in m for m in meldungen)


# --- Wohnungszähler zusammen über dem Hauptzähler: nie mehr als die Rechnung ---

def _jahr(id, menge, nt=None, **wo):
    """Ein Zähler, abgelesen nur an den Jahresgrenzen; ``nt`` ist der Niedertarif."""
    kat = WASSER if nt is None else STROM
    return _zaehler(id, kat, (Stand(JAHR_BEGINN, 0.0, None if nt is None else 0.0),
                              Stand(JAHRSGRENZE, menge, nt)), **wo)


def _alle(vorgang):
    """Die Abrechnungen aller Mieter des Hauses."""
    wohnungen = {w.id: w for w in vorgang.wohnungen}
    return [rechne(replace(vorgang, mieter=m, wohnung=wohnungen[m.wohnung_id]))
            for m in vorgang.mieter_der_immobilie]


@pytest.mark.parametrize('haupt, bert, erwartet', [
    (100.0, 30.0, ['650.00', '350.00']),  # 10 m³ allgemein, je zur Hälfte
    (100.0, 40.0, ['600.00', '400.00']),  # geht genau auf
    (100.0, 60.0, ['500.00', '500.00']),  # 120 m³ gegen 100 m³
    (0.0, 60.0, ['500.00', '500.00']),    # Hauptzähler steht
])
def test_verteilt_wird_genau_der_rechnungsbetrag(haupt, bert, erwartet):
    """Anna 60 m³, Rechnung 1000 EUR. Bisher zahlten bei 60 + 60 m³ beide 600 EUR."""
    zeilen = _alle(_vorgang((_jahr(10, haupt, haupt=True), _jahr(11, 60.0, wohnung_id=1),
                             _jahr(12, bert, wohnung_id=2))))

    assert [z['total_amount'] for z in zeilen] == [Decimal(b) for b in erwartet]


def test_leere_wohnung_und_mieter_tragen_zusammen_die_rechnung():
    """Berts Wohnung steht leer: 500 EUR Anna, 500 EUR der Vermieter."""
    vorgang = _vorgang((_jahr(10, 100.0, haupt=True), _jahr(11, 60.0, wohnung_id=1),
                        _jahr(12, 60.0, wohnung_id=2)))
    ergebnis = rechne(replace(vorgang, mieter_der_immobilie=vorgang.mieter_der_immobilie[:1]))

    assert ergebnis['total_amount'] == Decimal('500.00')
    assert ergebnis['landlord_share']['total_amount'] == Decimal('500.00')


@pytest.mark.parametrize('haupt', [
    (60.0, 40.0),    # beide Register liegen darunter
    (100.0, 40.0),   # nur der Niedertarif, 20 kWh Hochtarif bleiben allgemein
])
def test_zweitarif_verteilt_genau_den_rechnungsbetrag(haupt):
    """Je Wohnung 40 kWh Hoch- und 30 kWh Niedertarif, 0,30 und 0,20 EUR."""
    vorgang = _vorgang((_jahr(10, haupt[0], haupt[1], haupt=True),
                        _jahr(11, 40.0, 30.0, wohnung_id=1),
                        _jahr(12, 40.0, 30.0, wohnung_id=2)), kat=STROM)
    rechnung = replace(vorgang.rechnungen[0], preis_ht=Decimal('0.30'), preis_nt=Decimal('0.20'))
    zeilen = _alle(replace(vorgang, rechnungen=(rechnung,)))

    assert [z['total_amount'] for z in zeilen] == [Decimal('500.00')] * 2
    assert 'in mindestens einem Tarif' in _warnungen(zeilen[0])[0]


def _zweitarif(haupt, anna, bert):
    """Rechnung 1000 EUR, 0,30 EUR Hoch- und 0,20 EUR Niedertarif; ``haupt`` ist ein Zähler oder None."""
    zaehler = (_jahr(11, *anna, wohnung_id=1), _jahr(12, *bert, wohnung_id=2))
    vorgang = _vorgang(((haupt,) if haupt else ()) + zaehler, kat=STROM)
    rechnung = replace(vorgang.rechnungen[0], preis_ht=Decimal('0.30'), preis_nt=Decimal('0.20'))
    return _alle(replace(vorgang, rechnungen=(rechnung,)))


@pytest.mark.parametrize('haupt, anna, bert, preise, erwartet', [
    # Nur der Niedertarif misst zu viel: 30/38 der Rechnung durch 100 kWh,
    # 8/38 durch 60 kWh. 20 kWh Hochtarif sind allgemein, je zur Hälfte.
    ((100.0, 40.0), (60.0, 10.0), (20.0, 50.0), ('7.8947', '3.5088'), ['587.72', '412.28']),
    # Nur der Hochtarif: 24/32 durch 100 kWh, 8/32 durch 40 kWh.
    ((80.0, 40.0), (70.0, 10.0), (30.0, 30.0), ('7.5000', '6.2500'), ['587.50', '412.50']),
    # Beide Tarife: 18/26 durch 80 kWh, 8/26 durch 60 kWh.
    ((60.0, 40.0), (60.0, 10.0), (20.0, 50.0), ('8.6538', '5.1282'), ['570.51', '429.49']),
])
def test_zu_viel_in_einem_tarif_aendert_den_anderen_nicht(haupt, anna, bert, preise, erwartet):
    """Der Hauptzähler teilt den Betrag auf die Tarife, geteilt wird je Tarif durch die größere Menge."""
    zeilen = _zweitarif(_jahr(10, *haupt, haupt=True), anna, bert)
    details = zeilen[0]['line_items'][0]['meter_details']

    assert (details['preis_ht'], details['preis_nt']) == tuple(Decimal(p) for p in preise)
    assert [z['total_amount'] for z in zeilen] == [Decimal(b) for b in erwartet]


@pytest.mark.parametrize('haupt', [
    pytest.param(lambda: _jahr(10, 0.0, 0.0, haupt=True), id='steht'),
    pytest.param(lambda: _zaehler(10, STROM, (), haupt=True), id='ohne Stände'),
])
def test_zweitarif_ohne_hauptzaehlermenge_rechnet_wie_ohne_hauptzaehler(haupt):
    """Anna 60 + 10 kWh, Bert 20 + 50 kWh: je Tarif, nicht zum Mischpreis von 500 EUR je Mieter."""
    betraege = [z['total_amount'] for z in _zweitarif(haupt(), (60.0, 10.0), (20.0, 50.0))]

    # 24 von 36 der Rechnung durch 80 kWh = 8,3333; 12 von 36 durch 60 kWh = 5,5556
    assert betraege == [Decimal('555.56'), Decimal('444.44')]
    assert betraege == [z['total_amount'] for z in _zweitarif(None, (60.0, 10.0), (20.0, 50.0))]


def test_teilabrechnungen_ergeben_zusammen_die_rechnung():
    """Zwei Halbjahre ergeben dasselbe wie das ganze Jahr."""
    zaehler = (_jahr(10, 100.0, haupt=True), _jahr(11, 60.0, wohnung_id=1),
               _jahr(12, 60.0, wohnung_id=2))
    halbjahre = ((JAHR_BEGINN, date(2025, 6, 30)), (date(2025, 7, 1), JAHR_ENDE))
    summe = sum(z['total_amount'] for a, e in halbjahre
                for z in _alle(_vorgang(zaehler, beginn=a, ende=e)))

    assert summe == Decimal('1000.00')


def test_nachweis_und_warnung_nennen_den_preisfuss():
    """1000 EUR durch 120 m³, nicht durch die 100 m³ des Hauptzählers."""
    ergebnis = rechne(_vorgang((_jahr(10, 100.0, haupt=True), _jahr(11, 60.0, wohnung_id=1),
                                _jahr(12, 60.0, wohnung_id=2))))
    details = ergebnis['line_items'][0]['meter_details']

    assert details['cost_per_unit'] == Decimal('8.3333')
    assert details['rechnung_main_consumption'] == 120.0
    assert 'Summe aller Wohnungen (120,0 m³)' in ergebnis['line_items'][0]['sub_items'][0]['description']
    warnung = _warnungen(ergebnis)[0]
    assert 'im Verhältnis der Wohnungszähler' in warnung
    assert 'zusammen höchstens der Rechnungsbetrag' in warnung
    assert 'kein Allgemeinanteil' not in warnung


def test_abschnitt_unter_null_bei_stimmigem_jahr_aendert_den_preis_nicht():
    """Nur das erste Halbjahr misst negativ, das Jahr hat 10 m³ allgemein."""
    ergebnis = rechne(_vorgang(_gemeinsam_abgelesen()))

    assert ergebnis['line_items'][0]['meter_details']['cost_per_unit'] == Decimal('10.0000')
    assert 'im Verhältnis der Wohnungszähler' not in _warnungen(ergebnis)[0]


def test_hauptzaehler_ohne_staende_verteilt_nach_den_wohnungszaehlern():
    """Bisher zahlte dann niemand etwas, die 1000 EUR blieben unerwähnt liegen."""
    zeilen = _alle(_vorgang((_zaehler(10, WASSER, (), haupt=True), _jahr(11, 60.0, wohnung_id=1),
                             _jahr(12, 40.0, wohnung_id=2))))

    assert [z['total_amount'] for z in zeilen] == [Decimal('600.00'), Decimal('400.00')]


@pytest.mark.parametrize('staende, erfasst', [
    ((), 'kein Stand'),
    ((Stand(JAHR_BEGINN, 100.0),), 'nur ein Stand'),
])
@pytest.mark.parametrize('profil, anna, bert, folge', [
    ('direkt', 60.0, 40.0, 'Verteilt wird nach den Wohnungszählern'),
    ('direkt', 0.0, 0.0, 'Die Rechnung wird nicht verteilt'),
    ('nur_allgemein', 60.0, 40.0, 'Ein Allgemeinanteil lässt sich'),
])
def test_warnung_nennt_fehlende_staende_des_hauptzaehlers(staende, erfasst, profil, anna, bert, folge):
    """Ohne zwei Stände hat der Hauptzähler keinen Verbrauch; am Ablesetag liegt es dann nicht."""
    vorgang = _vorgang((_zaehler(10, WASSER, staende, haupt=True),
                        _jahr(11, anna, wohnung_id=1), _jahr(12, bert, wohnung_id=2)))
    warnungen = _warnungen(rechne(replace(vorgang, profile={WASSER.id: profil})))

    assert len(warnungen) == 1
    assert 'fehlen Zählerstände' in warnungen[0]
    assert f'ist {erfasst} erfasst' in warnungen[0]
    assert folge in warnungen[0]
    assert 'an verschiedenen Tagen' not in warnungen[0]


def test_zweitarif_ohne_staende_am_hauptzaehler_nennt_den_preisfuss_im_nachweis():
    """Den Hauptzähler zeigt der Nachweis dann nicht; ohne den Zusatz fehlte die Grundlage."""
    zeile = _zweitarif(_zaehler(10, STROM, (), haupt=True), (60.0, 10.0), (20.0, 50.0))[0]

    assert 'verteilt je Tarif nach der Summe aller Wohnungen' in str(zeile['line_items'][0]['sub_items'])


@pytest.mark.parametrize('haupt', [(100.0, 0.0), (0.0, 100.0)])
def test_hauptzaehler_mit_nur_einem_tarif_bleibt_beim_mischpreis(haupt):
    """Er teilt den Betrag nicht auf Tarife auf: 1000 EUR durch 140 kWh, je Wohnung 70 kWh."""
    zeilen = _zweitarif(_jahr(10, *haupt, haupt=True), (60.0, 10.0), (20.0, 50.0))

    assert [z['total_amount'] for z in zeilen] == [Decimal('500.00')] * 2


@pytest.mark.parametrize('haupt', [(100.0, 40.0), (0.0, 0.0)])
def test_zweitarif_mit_leerer_wohnung_ergibt_die_rechnung(haupt):
    """Berts Wohnung steht leer, seinen Teil trägt der Vermieter."""
    vorgang = _vorgang((_jahr(10, *haupt, haupt=True), _jahr(11, 60.0, 10.0, wohnung_id=1),
                        _jahr(12, 20.0, 50.0, wohnung_id=2)), kat=STROM)
    rechnung = replace(vorgang.rechnungen[0], preis_ht=Decimal('0.30'), preis_nt=Decimal('0.20'))
    ergebnis = rechne(replace(vorgang, rechnungen=(rechnung,),
                              mieter_der_immobilie=vorgang.mieter_der_immobilie[:1]))

    assert ergebnis['total_amount'] + ergebnis['landlord_share']['total_amount'] == Decimal('1000.00')


def test_gleichstand_gilt_trotz_gleitkomma_nicht_als_mehr():
    """51,0 + 84,8 + 37,4 = 173,2 m³; als float liegt die Summe knapp darüber."""
    assert 51.0 + 84.8 + 37.4 > 173.2
    ergebnis = rechne(_vorgang((
        _jahr(10, 173.2, haupt=True), _jahr(11, 51.0, wohnung_id=1),
        _jahr(12, 84.8, wohnung_id=2), _jahr(13, 37.4, wohnung_id=2))))

    assert 'Summe aller Wohnungen' not in str(ergebnis['line_items'][0]['sub_items'])
    assert ergebnis['line_items'][0]['tenant_cost'] == Decimal('294.46')
