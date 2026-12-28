"""Teilabrechnungen je Kostenart: jede Vorauszahlung zählt in genau einer Abrechnung.

Befund der Nachtprüfung: R-FRIST-01 erlaubt Teilabrechnungen je Kostenart
(``_ueberlappung`` weist eine zweite Abrechnung desselben Zeitraums nur ab,
wenn sie dieselbe Kostenart enthält). Der Lader gab aber jeder Abrechnung alle
Nebenkostenvorauszahlungen des Zeitraums mit, unabhängig von der Auswahl der
Kostenarten. Wer ein Jahr in zwei Teilen abrechnete, schrieb dem Mieter die
Vorauszahlungen zweimal gut.

Seitdem rechnet eine Abrechnung nur die Vorauszahlungen an, die keine früher
festgeschriebene Abrechnung desselben Mietverhältnisses schon angerechnet hat
(Schnappschuss der gültigen Version). Die eigene Abrechnung zählt beim
Nachrechnen nicht mit, sonst fände die Korrektur ihre eigenen Zahlungen
verbraucht.

Nicht blockierende Hinweise: Nennt der Schnappschuss einer früheren
Teilabrechnung eine Zahlung, die es so nicht mehr gibt (nach dem Festschreiben
geändert oder gelöscht), sagt die nächste Teilabrechnung das. Wird eine
frühere Teilabrechnung korrigiert, rechnet sie ihre Zahlungen weiter an und
nennt die Summe, die eine später festgeschriebene schon angerechnet hat.
Abgeglichen wird nur innerhalb desselben Mietverhältnisses; Altbestand ohne
Schnappschuss zählt nicht mit.

Eine Zahlung, die mehrere frühere Abrechnungen angerechnet haben (Altbestand
vor dieser Regel oder Korrektur einer früheren Teilabrechnung), zählt beim
Abgleich einmal: je Zahlung die Höchstzahl in einer einzelnen Abrechnung,
nicht die Summe. Ein eigener Hinweis nennt sie.

Fiktive Daten: Testhaus Teilweg, eine Wohnung mit 50 m², ein Mieter seit dem
Vorjahr, Grundsteuer 900,00 EUR, Müllbeseitigung 300,00 EUR und
Gartenpflege 120,00 EUR für 2025, zwölf Vorauszahlungen zu je 80,00 EUR.
Grundsteuer und Müll zusammen 1.200,00 EUR, gezahlt 960,00 EUR: zusammen
240,00 EUR Nachzahlung.
"""

from collections import Counter
from datetime import date
from decimal import Decimal

import pytest

from billing_factories import apt, category, house, invoice, payment, profile, tenant

ZEITRAUM = {'start_date': '2025-01-01', 'end_date': '2025-12-31'}


def _welt():
    grundsteuer = category('Grundsteuer')
    muell = category('Müllbeseitigung')
    garten = category('Gartenpflege')
    prop = house('Testhaus Teilweg')
    w1 = apt(prop, 'W1', 50.0)
    mieter = tenant(w1, 'Mieter Teilweg', move_in=date(2024, 1, 1))
    profile(mieter, grundsteuer, 'qm')
    profile(mieter, muell, 'qm')
    profile(mieter, garten, 'qm')
    invoice(prop, grundsteuer, 900.0, date(2025, 1, 1), date(2025, 12, 31),
            invoice_number='GS-1')
    invoice(prop, muell, 300.0, date(2025, 1, 1), date(2025, 12, 31),
            invoice_number='MU-1')
    invoice(prop, garten, 120.0, date(2025, 1, 1), date(2025, 12, 31),
            invoice_number='GP-1')
    for monat in range(1, 13):
        payment(mieter, 80.0, date(2025, monat, 3))
    return mieter.id, grundsteuer.id, muell.id, garten.id


def _festschreiben(client, mieter_id, kategorie_id):
    antwort = client.post('/api/billing/finalize', json={
        'tenant_id': mieter_id, **ZEITRAUM, 'category_ids': [kategorie_id]})
    assert antwort.status_code in (200, 201), antwort.get_json()


def _ergebnisse(mieter_id):
    from nebenkostenfix.models import TenantBillingReport
    berichte = (TenantBillingReport.query.filter_by(tenant_id=mieter_id)
                .order_by(TenantBillingReport.id).all())
    return berichte, [b.aktuelle_version.ergebnis for b in berichte]


def _summe(ergebnisse, feld):
    return sum((Decimal(str(e[feld])) for e in ergebnisse), Decimal('0'))


def test_zwei_teilabrechnungen_rechnen_jede_vorauszahlung_nur_einmal(auth_client):
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    _festschreiben(auth_client, mieter_id, muell_id)

    berichte, ergebnisse = _ergebnisse(mieter_id)
    assert len(berichte) == 2
    # Gezahlt wurden 960 EUR -- angerechnet werden dürfen sie nur einmal.
    assert _summe(ergebnisse, 'prepaid_amount') == Decimal('960.00')
    # Geschuldet 1.200 EUR, gezahlt 960 EUR: 240 EUR Nachzahlung.
    assert _summe(ergebnisse, 'balance') == Decimal('240.00')
    # Die zuerst festgeschriebene Abrechnung behält alle Zahlungen.
    erste, zweite = ergebnisse
    assert Decimal(str(erste['prepaid_amount'])) == Decimal('960.00')
    assert Decimal(str(zweite['prepaid_amount'])) == Decimal('0.00')
    assert zweite['prepayments'] == []


def test_entwurf_rechnet_nur_den_rest_an(auth_client):
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)

    entwurf = auth_client.post('/api/billing/generate', json={
        'tenant_id': mieter_id, **ZEITRAUM, 'category_ids': [muell_id]})
    assert entwurf.status_code == 200, entwurf.get_json()
    daten = entwurf.get_json()
    assert Decimal(str(daten['prepaid_amount'])) == Decimal('0.00')
    assert Decimal(str(daten['balance'])) == Decimal('300.00')
    # Der Vermieter sieht, warum hier keine Vorauszahlung steht.
    assert any('schon in einer anderen Abrechnung dieses Zeitraums angerechnet' in w
               and '960,00' in w for w in daten['warnings']), daten['warnings']


def test_ohne_andere_abrechnung_kein_hinweis(auth_client):
    mieter_id, grundsteuer_id, _, _ = _welt()
    entwurf = auth_client.post('/api/billing/generate', json={
        'tenant_id': mieter_id, **ZEITRAUM, 'category_ids': [grundsteuer_id]})
    daten = entwurf.get_json()
    assert Decimal(str(daten['prepaid_amount'])) == Decimal('960.00')
    assert not any('anderen Abrechnung dieses Zeitraums' in w for w in daten['warnings'])


def test_nachrechnen_zaehlt_die_eigene_abrechnung_nicht_mit(auth_client):
    """Korrektur-Vorschau beider Teile: keiner verliert oder gewinnt Zahlungen."""
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    _festschreiben(auth_client, mieter_id, muell_id)

    berichte, _ = _ergebnisse(mieter_id)
    for bericht in berichte:
        vorschau = auth_client.get(
            f'/api/billing/reports/{bericht.id}/korrektur/vorschau').get_json()
        assert vorschau['unveraendert'] is True, vorschau


def test_nur_der_rest_einer_teilweise_angerechneten_zahlungsreihe(auth_client):
    """Eine nachträglich erfasste Zahlung geht an die nächste Teilabrechnung."""
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    from nebenkostenfix.models import Tenant
    payment(Tenant.query.get(mieter_id), 80.0, date(2025, 12, 20))
    _festschreiben(auth_client, mieter_id, muell_id)

    _, ergebnisse = _ergebnisse(mieter_id)
    assert _summe(ergebnisse, 'prepaid_amount') == Decimal('1040.00')
    assert Decimal(str(ergebnisse[1]['prepaid_amount'])) == Decimal('80.00')
    assert [z['date'] for z in ergebnisse[1]['prepayments']] == ['2025-12-20']


def _entwurf(client, mieter_id, kategorie_id):
    antwort = client.post('/api/billing/generate', json={
        'tenant_id': mieter_id, **ZEITRAUM, 'category_ids': [kategorie_id]})
    assert antwort.status_code == 200, antwort.get_json()
    return antwort.get_json()


def _hinweise(daten, text):
    return [w for w in daten['warnings'] if text in w]


@pytest.mark.parametrize('art', ['geaendert', 'geloescht'])
def test_nach_dem_festschreiben_geaenderte_zahlung_nennt_ein_hinweis(auth_client, art):
    """Der Schnappschuss nennt eine Zahlung, die es so nicht mehr gibt.

    Die frühere Teilabrechnung hat die Märzzahlung über 80,00 EUR
    angerechnet; danach wurde sie geändert oder gelöscht. Die nächste
    Teilabrechnung sagt das, ohne etwas zu sperren: Der Vermieter soll die
    frühere Abrechnung prüfen. Eine geänderte Zahlung kennt kein
    Schnappschuss, sie zählt hier.
    """
    from nebenkostenfix.models import Payment, db
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    maerz = Payment.query.filter_by(tenant_id=mieter_id,
                                    payment_date=date(2025, 3, 3)).one()
    if art == 'geaendert':
        maerz.amount = 95.0
    else:
        db.session.delete(maerz)
    db.session.commit()

    daten = _entwurf(auth_client, mieter_id, muell_id)
    erwartet = Decimal('95.00') if art == 'geaendert' else Decimal('0.00')
    assert Decimal(str(daten['prepaid_amount'])) == erwartet
    hinweise = _hinweise(daten, 'die es so nicht mehr gibt')
    assert len(hinweise) == 1, daten['warnings']
    assert '80,00' in hinweise[0]
    assert 'früher festgesetzte Abrechnung' in hinweise[0]


def test_ohne_geaenderte_zahlung_kein_hinweis_auf_fehlende_zahlungen(auth_client):
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    daten = _entwurf(auth_client, mieter_id, muell_id)
    assert _hinweise(daten, 'die es so nicht mehr gibt') == []


def test_korrektur_nennt_was_eine_spaetere_teilabrechnung_schon_angerechnet_hat(auth_client):
    """Korrektur der früheren Teilabrechnung: Zahlungen der späteren bleiben drin.

    Die Grundsteuer ist mit zwölf Zahlungen festgeschrieben, danach kommt
    eine Dezemberzahlung über 80,00 EUR dazu, die die Müll-Teilabrechnung
    anrechnet. Die Korrektur der Grundsteuer rechnet die Dezemberzahlung
    wieder mit an -- sie schließt sie nicht aus, nennt aber die Summe, die
    die spätere Abrechnung schon angerechnet hat.
    """
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    from nebenkostenfix.models import Tenant
    payment(Tenant.query.get(mieter_id), 80.0, date(2025, 12, 20))
    _festschreiben(auth_client, mieter_id, muell_id)

    berichte, _ = _ergebnisse(mieter_id)
    antwort = auth_client.post(f'/api/billing/reports/{berichte[0].id}/korrektur')
    assert antwort.status_code in (200, 201), antwort.get_json()

    _, ergebnisse = _ergebnisse(mieter_id)
    korrigiert = ergebnisse[0]
    assert Decimal(str(korrigiert['prepaid_amount'])) == Decimal('1040.00')
    hinweise = _hinweise(korrigiert, 'später festgesetzten Abrechnung')
    assert len(hinweise) == 1, korrigiert['warnings']
    assert '80,00' in hinweise[0]


def test_korrektur_ohne_spaetere_teilabrechnung_kein_hinweis(auth_client):
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    _festschreiben(auth_client, mieter_id, muell_id)
    berichte, _ = _ergebnisse(mieter_id)
    from nebenkostenfix.billing_engine import BillingEngine
    daten = BillingEngine(mieter_id, date(2025, 1, 1), date(2025, 12, 31),
                          [grundsteuer_id], vor_abrechnung_id=berichte[0].id
                          ).calculate_bill()
    assert Decimal(str(daten['prepaid_amount'])) == Decimal('960.00')
    assert _hinweise(daten, 'später festgesetzten Abrechnung') == []


def test_gleiche_zahlungen_eines_anderen_mieters_zaehlen_nicht(auth_client):
    """Der Abgleich gilt nur für das eigene Mietverhältnis.

    Zwei Mieter im selben Haus zahlen am selben Tag denselben Betrag. Die
    festgeschriebene Abrechnung des einen darf dem anderen keine Zahlung
    wegnehmen: Der Schnappschuss kennt nur Datum und Betrag, die Zuordnung
    kommt allein über das Mietverhältnis.
    """
    grundsteuer = category('Grundsteuer')
    prop = house('Testhaus Teilweg')
    w1 = apt(prop, 'W1', 50.0)
    w2 = apt(prop, 'W2', 50.0)
    erster = tenant(w1, 'Mieter Teilweg Eins', move_in=date(2024, 1, 1))
    zweiter = tenant(w2, 'Mieter Teilweg Zwei', move_in=date(2024, 1, 1))
    for t in (erster, zweiter):
        profile(t, grundsteuer, 'qm')
        for monat in range(1, 13):
            payment(t, 80.0, date(2025, monat, 3))
    invoice(prop, grundsteuer, 900.0, date(2025, 1, 1), date(2025, 12, 31),
            invoice_number='GS-1')
    erster_id, zweiter_id = erster.id, zweiter.id

    _festschreiben(auth_client, erster_id, grundsteuer.id)
    daten = _entwurf(auth_client, zweiter_id, grundsteuer.id)
    assert Decimal(str(daten['prepaid_amount'])) == Decimal('960.00')
    assert _hinweise(daten, 'anderen Abrechnung dieses Zeitraums') == []

    _festschreiben(auth_client, zweiter_id, grundsteuer.id)
    for mieter_id in (erster_id, zweiter_id):
        _, ergebnisse = _ergebnisse(mieter_id)
        assert Decimal(str(ergebnisse[0]['prepaid_amount'])) == Decimal('960.00')


@pytest.mark.parametrize('form', ['ohne_version', 'ohne_zahlungen_im_schnappschuss'])
def test_altbestand_ohne_schnappschuss_zaehlt_nicht_mit(auth_client, form):
    """Altbestand: festgeschrieben, aber ohne Version oder ohne Zahlungen darin.

    Abrechnungen von vor der Versionierung haben keinen Schnappschuss, der
    sagt, welche Zahlungen sie angerechnet haben. Sie zählen beim Abgleich
    nicht mit: Die nächste Teilabrechnung rechnet alle Vorauszahlungen an,
    wie vor dieser Regel, ohne abzustürzen und ohne Hinweis.
    """
    from nebenkostenfix.models import (
        BillingReportVersion, TenantBillingReport, db)
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    alt = TenantBillingReport(tenant_id=mieter_id, start_date=date(2025, 1, 1),
                              end_date=date(2025, 12, 31),
                              frist_ende=date(2026, 12, 31))
    db.session.add(alt)
    db.session.flush()
    if form == 'ohne_zahlungen_im_schnappschuss':
        db.session.add(BillingReportVersion(
            report_id=alt.id, nummer=1, eingangsdaten={}, ergebnis={},
            software_version='0.6.0', regel_version='2026-08-28'))
    db.session.commit()

    daten = _entwurf(auth_client, mieter_id, muell_id)
    assert Decimal(str(daten['prepaid_amount'])) == Decimal('960.00')
    assert _hinweise(daten, 'anderen Abrechnung dieses Zeitraums') == []
    assert _hinweise(daten, 'die es so nicht mehr gibt') == []


# --- Dieselbe Zahlung in mehreren früheren Abrechnungen ----------------------

ENTFALLEN = ('die es so nicht mehr gibt', 'geändert oder gelöscht')
MEHRFACH = 'in mehreren früheren Abrechnungen'


def _ohne_entfallen_hinweis(daten):
    return not any(t in w for w in daten['warnings'] for t in ENTFALLEN)


def test_korrigierte_erste_und_spaetere_teilabrechnung_meldet_nichts_als_entfallen(auth_client):
    """Korrektur nach einer späteren Teilabrechnung: keine Zahlung „entfallen“.

    Die Grundsteuer ist festgesetzt, danach kommt eine Dezemberzahlung über
    80,00 EUR dazu, die die Müll-Teilabrechnung anrechnet. Die Korrektur der
    Grundsteuer rechnet die Dezemberzahlung wieder mit an (die frühere hat
    Vorrang). Jetzt nennen zwei frühere Schnappschüsse dieselbe Zahlung.
    Zusammengezählt wären es zwei Dezemberzahlungen, in der Datenbank steht
    eine -- der Entwurf der Gartenpflege meldete sie fälschlich als
    „geändert oder gelöscht“. Je Abrechnung gezählt ist es eine.
    """
    mieter_id, grundsteuer_id, muell_id, garten_id = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    from nebenkostenfix.models import Tenant
    payment(Tenant.query.get(mieter_id), 80.0, date(2025, 12, 20))
    _festschreiben(auth_client, mieter_id, muell_id)
    berichte, _ = _ergebnisse(mieter_id)
    antwort = auth_client.post(f'/api/billing/reports/{berichte[0].id}/korrektur')
    assert antwort.status_code in (200, 201), antwort.get_json()

    daten = _entwurf(auth_client, mieter_id, garten_id)

    assert Decimal(str(daten['prepaid_amount'])) == Decimal('0.00')
    assert _ohne_entfallen_hinweis(daten), daten['warnings']
    # Die Dezemberzahlung steht in beiden früheren Abrechnungen.
    hinweise = _hinweise(daten, MEHRFACH)
    assert len(hinweise) == 1, daten['warnings']
    assert '80,00' in hinweise[0]


def test_altbestand_mit_doppelt_angerechneten_zahlungen_meldet_den_mehrfach_hinweis(
        auth_client, monkeypatch):
    """Altbestand vor dieser Regel: zwei Teilabrechnungen mit allen Zahlungen.

    Vor dem Fix rechnete jede Teilabrechnung alle Vorauszahlungen an. Das
    bildet der Test nach, indem der Lader beim Festsetzen beider Teile keinen
    früheren Schnappschuss sieht. Der Entwurf der dritten Teilabrechnung
    rechnet nichts mehr an und meldet keine Zahlung als „geändert oder
    gelöscht“ -- es gibt sie alle noch --, sondern sagt, dass sie in mehreren
    früheren Abrechnungen angerechnet sind.
    """
    from nebenkostenfix import abrechnungsdaten
    mieter_id, grundsteuer_id, muell_id, garten_id = _welt()
    with monkeypatch.context() as m:
        m.setattr(abrechnungsdaten, '_schnappschuss_zahlungen',
                  lambda *_args: Counter())
        _festschreiben(auth_client, mieter_id, grundsteuer_id)
        _festschreiben(auth_client, mieter_id, muell_id)
    _, ergebnisse = _ergebnisse(mieter_id)
    assert [Decimal(str(e['prepaid_amount'])) for e in ergebnisse] == [
        Decimal('960.00'), Decimal('960.00')]

    daten = _entwurf(auth_client, mieter_id, garten_id)

    assert Decimal(str(daten['prepaid_amount'])) == Decimal('0.00')
    assert _ohne_entfallen_hinweis(daten), daten['warnings']
    hinweise = _hinweise(daten, MEHRFACH)
    assert len(hinweise) == 1, daten['warnings']
    assert '960,00' in hinweise[0]


def test_eine_zahlung_in_nur_einer_frueheren_abrechnung_ist_kein_mehrfach_hinweis(auth_client):
    mieter_id, grundsteuer_id, muell_id, garten_id = _welt()
    _festschreiben(auth_client, mieter_id, grundsteuer_id)
    from nebenkostenfix.models import Tenant
    payment(Tenant.query.get(mieter_id), 80.0, date(2025, 12, 20))
    _festschreiben(auth_client, mieter_id, muell_id)

    daten = _entwurf(auth_client, mieter_id, garten_id)

    assert Decimal(str(daten['prepaid_amount'])) == Decimal('0.00')
    assert _hinweise(daten, MEHRFACH) == []
    assert _ohne_entfallen_hinweis(daten), daten['warnings']


def test_altbestand_doppelt_angerechnet_ist_veraltet_und_die_vorschau_nennt_den_neuen_saldo(
        auth_client, monkeypatch):
    """Was die Änderung für den Altbestand zusagt.

    Eine Teilabrechnung, die vor dieser Regel festgesetzt wurde und die
    Vorauszahlungen schon einmal angerechnet hatte, trägt den alten
    Regelstand: Sie zeigt „Nach älterem Regelstand erstellt“ mit dem Text
    zu dieser Regel, und die Korrekturvorschau nennt den neuen Saldo ohne
    die doppelt angerechneten Zahlungen. Die zuerst festgesetzte bleibt, wie
    sie ist.
    """
    from nebenkostenfix import abrechnungsdaten
    from nebenkostenfix.abrechnung_version import REGEL_AENDERUNGEN
    from nebenkostenfix.models import db
    mieter_id, grundsteuer_id, muell_id, _ = _welt()
    with monkeypatch.context() as m:
        m.setattr(abrechnungsdaten, '_schnappschuss_zahlungen',
                  lambda *_args: Counter())
        _festschreiben(auth_client, mieter_id, grundsteuer_id)
        _festschreiben(auth_client, mieter_id, muell_id)
    berichte, _ = _ergebnisse(mieter_id)
    for bericht in berichte:
        bericht.aktuelle_version.regel_version = '2026-10-06'
    db.session.commit()
    erste_id, zweite_id = (b.id for b in berichte)

    details = auth_client.get(f'/api/billing/reports/{zweite_id}/details').get_json()
    assert details['veraltet'] is True
    assert REGEL_AENDERUNGEN['2026-12-03'] in details['regelstand_aenderungen']
    assert 'Vorauszahlung nur noch in einer davon' in REGEL_AENDERUNGEN['2026-12-03']

    vorschau = auth_client.get(
        f'/api/billing/reports/{zweite_id}/korrektur/vorschau').get_json()
    assert vorschau['unveraendert'] is False
    assert vorschau['vorauszahlungen'] == {'alt': '960.00', 'neu': '0.00'}
    assert vorschau['saldo'] == {'alt': '-660.00', 'neu': '300.00'}

    erste = auth_client.get(
        f'/api/billing/reports/{erste_id}/korrektur/vorschau').get_json()
    assert erste['unveraendert'] is True
