"""NK-217 (F2): veraltete Abrechnungen kennzeichnen, Korrektur mit Vorschau.

Befund der App-Analyse vom 2026-10-06: NK-208 und NK-213 ändern Zahlen, eine
finalisierte Abrechnung zeigt aber nicht, dass sie nach einem älteren
Regelstand gerechnet ist, und die Korrektur fragt nur „Erstellen?“, ohne zu
sagen, was sich ändert. Jetzt melden Liste und Details ``veraltet``, und
``/korrektur/vorschau`` rechnet neu, ohne zu speichern. Alle Werte sind erfunden.

*Hätte den Fehler gefunden:* jeder Test hier -- vorher gab es weder das
Kennzeichen noch die Route (404).
"""

import re

from nebenkostenfix.abrechnung_version import REGEL_AENDERUNGEN, REGEL_VERSION
from nebenkostenfix.models import BillingReportVersion, MeterReading, TenantBillingReport, db
from nebenkostenfix.rechenkern import Schritt
from tests.test_versionierung import _bericht, _finalisiere, _welt


def _vorschau(client, bericht_id):
    antwort = client.get(f'/api/billing/reports/{bericht_id}/korrektur/vorschau')
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    return antwort.get_json()


def test_vorschau_zeigt_alt_und_neu_und_speichert_nichts(auth_client, app_ctx):
    mieter_id, _, lese_id = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    db.session.get(MeterReading, lese_id).value = 800.0
    db.session.commit()

    vorschau = _vorschau(auth_client, bericht_id)

    assert vorschau['unveraendert'] is False
    assert vorschau['positionen'] == [
        {'kostenart': 'Wasserversorgung', 'alt': '1200.00', 'neu': '1066.67'}]
    assert vorschau['summe'] == {'alt': '1200.00', 'neu': '1066.67'}
    assert vorschau['vorauszahlungen'] == {'alt': '300.00', 'neu': '300.00'}
    assert vorschau['saldo'] == {'alt': '900.00', 'neu': '766.67'}
    # Nichts angelegt, die gültige Version trägt die alten Zahlen
    assert BillingReportVersion.query.filter_by(report_id=bericht_id).count() == 1
    assert _bericht(bericht_id).aktuelle_version.ergebnis['total_amount'] == '1200.00'


def test_ohne_aenderung_ist_die_vorschau_unveraendert(auth_client, app_ctx):
    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id

    vorschau = _vorschau(auth_client, bericht_id)

    assert vorschau['unveraendert'] is True
    assert vorschau['veraltet'] is False
    assert vorschau['summe'] == {'alt': '1200.00', 'neu': '1200.00'}


def test_altbestand_ohne_prozentfelder_bleibt_unveraendert(auth_client, app_ctx):
    """Fehlende Prozentfelder im Altbestand rechtfertigen keine neue Version."""
    from copy import deepcopy

    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    version = _bericht(bericht_id).aktuelle_version
    ergebnis = deepcopy(version.ergebnis)
    for zeile in ergebnis['line_items']:
        zeile.pop('percentage', None)
    ergebnis['landlord_share'].pop('prozent_amount', None)
    version.ergebnis = ergebnis
    db.session.commit()

    assert _vorschau(auth_client, bericht_id)['unveraendert'] is True
    antwort = auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur')
    assert antwort.status_code == 400, antwort.get_data(as_text=True)
    assert BillingReportVersion.query.filter_by(report_id=bericht_id).count() == 1
    assert _bericht(bericht_id).aktuelle_version.ergebnis == ergebnis


def test_altbestand_ohne_version_hat_kein_alt(auth_client, app_ctx):
    from datetime import date
    from nebenkostenfix.frist import frist_ende
    mieter_id, _, _ = _welt(app_ctx)
    bericht = TenantBillingReport(tenant_id=mieter_id, start_date=date(2025, 1, 1),
                                  end_date=date(2025, 12, 31),
                                  frist_ende=frist_ende(date(2025, 12, 31)))
    db.session.add(bericht)
    db.session.commit()

    vorschau = _vorschau(auth_client, bericht.id)

    assert vorschau['unveraendert'] is False
    assert vorschau['veraltet'] is False
    assert vorschau['summe'] == {'alt': None, 'neu': '1200.00'}
    assert vorschau['positionen'] == [
        {'kostenart': 'Wasserversorgung', 'alt': None, 'neu': '1200.00'}]


def test_unbekannte_abrechnung_ist_404(auth_client, app_ctx):
    assert auth_client.get('/api/billing/reports/999/korrektur/vorschau').status_code == 404


def _kennzeichen(client, bericht_id):
    [eintrag] = [r for r in client.get('/api/billing/reports').get_json()
                 if r['id'] == bericht_id]
    details = client.get(f'/api/billing/reports/{bericht_id}/details').get_json()
    return eintrag['veraltet'], details['veraltet']


def test_aelterer_regelstand_ist_veraltet(auth_client, app_ctx):
    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    assert _kennzeichen(auth_client, bericht_id) == (False, False)

    version = _bericht(bericht_id).aktuelle_version
    assert version.regel_version == REGEL_VERSION
    version.regel_version = '2026-08-28'
    db.session.commit()

    assert _kennzeichen(auth_client, bericht_id) == (True, True)
    assert _vorschau(auth_client, bericht_id)['veraltet'] is True


def test_die_korrektur_hebt_den_regelstand(auth_client, app_ctx):
    """Nach der Korrektur trägt die gültige Version den heutigen Regelstand."""
    mieter_id, _, lese_id = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    _bericht(bericht_id).aktuelle_version.regel_version = '2026-08-28'
    db.session.get(MeterReading, lese_id).value = 800.0
    db.session.commit()

    assert auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur').status_code == 201

    assert _kennzeichen(auth_client, bericht_id) == (False, False)


def test_gleiches_ergebnis_erledigt_den_hinweis(auth_client, app_ctx):
    """Rechnet der heutige Regelstand gleich, entfällt der Hinweis ohne neue Version.

    *Hätte den Fehler gefunden:* vorher blieb ``veraltet`` für immer stehen --
    die Korrektur lehnte eine unveränderte Abrechnung mit 400 ab.
    """
    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    _bericht(bericht_id).aktuelle_version.regel_version = '2026-08-28'
    db.session.commit()
    assert _vorschau(auth_client, bericht_id)['unveraendert'] is True

    antwort = auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur')

    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert antwort.get_json()['unveraendert'] is True
    assert _kennzeichen(auth_client, bericht_id) == (False, False)
    assert BillingReportVersion.query.filter_by(report_id=bericht_id).count() == 1
    # Ein zweiter Versuch ist wieder die bloße Kopie und wird abgelehnt.
    assert auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur').status_code == 400


# --- NK-229: Richtung, Frist und was sich geändert hat (R-DOC-03) -------------


def test_weniger_saldo_ist_zugunsten_des_mieters(auth_client, app_ctx):
    mieter_id, _, lese_id = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    db.session.get(MeterReading, lese_id).value = 800.0
    db.session.commit()

    vorschau = _vorschau(auth_client, bericht_id)

    assert vorschau['richtung'] == 'zugunsten'
    assert vorschau['frist_warnung'] is None


def _heute_ist(monkeypatch, jahr, monat, tag):
    """Das Tagesdatum der Route festhalten, sonst kippt der Test am Fristende."""
    from datetime import date

    import app as anwendung

    class Heute(date):
        @classmethod
        def today(cls):
            return cls(jahr, monat, tag)
    monkeypatch.setattr(anwendung, 'date', Heute)


def test_mehr_saldo_ist_zulasten_des_mieters(auth_client, app_ctx, monkeypatch):
    _heute_ist(monkeypatch, 2026, 12, 31)
    mieter_id, _, lese_id = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    db.session.get(MeterReading, lese_id).value = 1200.0
    db.session.commit()

    vorschau = _vorschau(auth_client, bericht_id)

    assert vorschau['richtung'] == 'zulasten'
    # Am Fristende 31.12.2026 selbst ist es noch rechtzeitig: keine Warnung.
    assert vorschau['frist_warnung'] is None


def test_zulasten_nach_fristende_warnt(auth_client, app_ctx, monkeypatch):
    _heute_ist(monkeypatch, 2027, 1, 1)
    mieter_id, _, lese_id = _welt(app_ctx)
    bericht = _finalisiere(auth_client, mieter_id)
    db.session.get(MeterReading, lese_id).value = 1200.0
    db.session.commit()

    warnung = _vorschau(auth_client, bericht.id)['frist_warnung']

    assert '31.12.2026' in warnung and '§ 556 Abs. 3' in warnung
    # Das Fristende ist der letzte gültige Tag, nicht der erste danach.
    assert 'endete mit Ablauf des 31.12.2026' in warnung
    assert 'endete am' not in warnung
    # Zugunsten des Mieters ist auch nach Fristende frei.
    db.session.get(MeterReading, lese_id).value = 800.0
    db.session.commit()
    assert _vorschau(auth_client, bericht.id)['frist_warnung'] is None


def test_gleicher_saldo_hat_keine_richtung(auth_client, app_ctx):
    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    vorschau = _vorschau(auth_client, bericht_id)
    assert (vorschau['richtung'], vorschau['frist_warnung']) == (None, None)


def test_jeder_regelstand_erklaert_seine_aenderung():
    """Wer REGEL_VERSION hebt, sagt dem Vermieter auch, was sich geändert hat."""
    from nebenkostenfix.abrechnung_version import REGEL_AENDERUNGEN
    assert REGEL_VERSION in REGEL_AENDERUNGEN
    assert all(len(text) > 40 for text in REGEL_AENDERUNGEN.values())


def test_regelstand_2026_12_03_nennt_alle_zahlenaenderungen_seit_dem_vorigen():
    """Zwischen 2026-10-06 und der Veröffentlichung mit 2026-12-03 änderten
    fünf Bauten Zahlen.

    Mehrere Zähler derselben Kostenart in einer Wohnung zählen zusammen,
    ebenso mehrere Heizungs- oder Warmwasserzähler nach HeizkostenV, und
    Teilabrechnungen rechnen jede Vorauszahlung nur einmal an. Dazu kommen
    die CO2-Aufteilung bei Heizrechnungen einer Wohnung und die Erstattung
    bei eigenem Energievertrag. Der Hinweis „Nach älterem Regelstand
    erstellt“ muss alle nennen.
    """
    text = REGEL_AENDERUNGEN['2026-12-03']
    assert 'Vorauszahlung' in text
    assert 'mehrere Zähler derselben Kostenart' in text
    assert 'Heizungs- oder Warmwasserzähler' in text
    # Die Oberfläche sagt „festgesetzt“, nicht „festgeschrieben“.
    assert 'zuerst festgesetzten' in text
    assert 'festgeschrieben' not in text
    assert 'Stufenmodell' in text
    assert 'eigenem Energievertrag' in text


def test_regelstand_2026_12_28_nennt_seine_aenderungen():
    text = REGEL_AENDERUNGEN['2026-12-28']
    assert '„Wird diesem Mieter nicht berechnet“' in text
    assert 'der Wohnung zugeordnet' in text
    assert 'Heizrechnung aus einem Zeitraum ohne Verbrauch' in text
    # Die CO2-Regeln rechnet schon jede veröffentlichte Fassung mit 2026-12-03.
    assert 'CO2' not in text


def test_abrechnung_nach_2026_12_03_zeigt_nur_die_neuen_aenderungen(auth_client, app_ctx):
    """Eine Abrechnung mit dem vorigen Regelstand trägt den Hinweis „Nach
    älterem Regelstand erstellt“ und nennt nur, was seitdem dazukam."""
    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    _bericht(bericht_id).aktuelle_version.regel_version = '2026-12-03'
    db.session.commit()

    assert _kennzeichen(auth_client, bericht_id) == (True, True)
    details = auth_client.get(f'/api/billing/reports/{bericht_id}/details').get_json()
    assert details['regelstand_aenderungen'][0] == REGEL_AENDERUNGEN['2026-12-28']
    assert REGEL_AENDERUNGEN['2026-12-03'] not in details['regelstand_aenderungen']


def test_abrechnung_nach_2026_12_28_nennt_den_vermieteranteil_ohne_hauptzaehler(
        auth_client, app_ctx):
    """2026-12-28 gilt schon als älterer Stand, obwohl nur ein Tag dazwischenliegt."""
    text = REGEL_AENDERUNGEN['2026-12-29']
    assert 'keinen Hauptzähler' in text
    assert 'Vermieteranteil' in text
    assert 'Beträge der Mieter ändern sich dadurch nicht' in text

    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    _bericht(bericht_id).aktuelle_version.regel_version = '2026-12-28'
    db.session.commit()

    assert _kennzeichen(auth_client, bericht_id) == (True, True)
    details = auth_client.get(f'/api/billing/reports/{bericht_id}/details').get_json()
    assert details['regelstand_aenderungen'][0] == text
    assert REGEL_AENDERUNGEN['2026-12-28'] not in details['regelstand_aenderungen']


def test_veraltete_abrechnung_nennt_die_aenderungen_seitdem(auth_client, app_ctx):
    from nebenkostenfix.abrechnung_version import REGEL_AENDERUNGEN
    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id

    def aenderungen():
        [eintrag] = [r for r in auth_client.get('/api/billing/reports').get_json()
                     if r['id'] == bericht_id]
        details = auth_client.get(f'/api/billing/reports/{bericht_id}/details').get_json()
        return eintrag['regelstand_aenderungen'], details['regelstand_aenderungen']

    assert aenderungen() == ([], [])
    _bericht(bericht_id).aktuelle_version.regel_version = '2026-08-28'
    db.session.commit()
    # Alle Regelstände nach dem alten, älteste zuerst -- der heutige zuletzt.
    erwartet = [text for _, text in sorted(REGEL_AENDERUNGEN.items())]
    assert erwartet[-1] == REGEL_AENDERUNGEN[REGEL_VERSION]
    assert aenderungen() == (erwartet, erwartet)


def test_regelstand_text_ohne_interne_nummern():
    """Der Text steht im aufgeklappten Hinweis; interne Nummern gehören nicht in die Oberfläche."""
    for stand, text in REGEL_AENDERUNGEN.items():
        assert not re.search(r'\bNK-\d', text), (stand, text)


# --- NK-235: geänderte Texte allein sind keine Änderung -----------------------


def _alte_texte(wert):
    """Das Ergebnis, wie es eine ältere Fassung beschrieben hätte."""
    if isinstance(wert, dict):
        return {k: (f'{v} (alter Text)' if k == 'description' else
                    [s._replace(text=f'{s.text} qm') for s in v]
                    if k == 'rechenweg' else _alte_texte(v))
                for k, v in wert.items()}
    if isinstance(wert, list):
        return [_alte_texte(v) for v in wert]
    return wert


def test_nur_andere_texte_sind_unveraendert(auth_client, app_ctx):
    """*Hätte den Fehler gefunden:* nach dem Update von 0.12 auf 0.13 galt jede
    alte Abrechnung als verändert, weil Beschreibung und Rechenweg „m²“ und
    deutsche Zahlen bekamen; der Hinweis auf den älteren Regelstand ließ sich
    nur mit einer Korrektur ohne neue Zahlen entfernen."""
    mieter_id, _, _ = _welt(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    version = _bericht(bericht_id).aktuelle_version
    version.ergebnis = _alte_texte(version.ergebnis)
    version.regel_version = '2026-08-28'
    db.session.commit()
    assert version.ergebnis['line_items'][0]['description'].endswith('(alter Text)')

    assert _vorschau(auth_client, bericht_id)['unveraendert'] is True
    antwort = auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur')
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert antwort.get_json()['unveraendert'] is True
    assert BillingReportVersion.query.filter_by(report_id=bericht_id).count() == 1


def _allgemeinstrom_unter_altem_namen(app_ctx):
    """Nr. 11 heißt noch wie vor der Migration b4e7c1d92a58, nach Fläche."""
    from datetime import date
    from billing_factories import apt, category, house, invoice, profile, tenant

    kategorie = category('Allgemeinstrom')
    kategorie.name = 'Beleuchtung (Allgemeinstrom)'
    prop = house()
    mieter_a = tenant(apt(prop, 'EG links', 50.0), 'Anna Mieterin', move_in=date(2024, 1, 1))
    mieter_b = tenant(apt(prop, 'EG rechts', 50.0), 'Berta Mieterin', move_in=date(2024, 1, 1))
    profile(mieter_a, kategorie, 'qm')
    profile(mieter_b, kategorie, 'qm')
    invoice(prop, kategorie, 600.0, date(2025, 1, 1), date(2025, 12, 31))
    db.session.commit()
    return mieter_a.id, kategorie.id


def test_umbenennung_durch_die_migration_ist_keine_aenderung(auth_client, app_ctx):
    """Review 0.15.0: nach der Umbenennung von Nr. 11 meldete die Vorschau
    jede finalisierte Abrechnung als geändert (alter und neuer Name als zwei
    Positionen), und die Korrektur legte eine Kopie mit gleichen Zahlen an."""
    from nebenkostenfix.models import CostCategory
    mieter_id, kategorie_id = _allgemeinstrom_unter_altem_namen(app_ctx)
    bericht_id = _finalisiere(auth_client, mieter_id).id
    db.session.get(CostCategory, kategorie_id).name = 'Allgemeinstrom'
    db.session.commit()

    vorschau = _vorschau(auth_client, bericht_id)

    assert vorschau['unveraendert'] is True
    assert vorschau['positionen'] == [
        {'kostenart': 'Allgemeinstrom', 'alt': '300.00', 'neu': '300.00'}]
    korrektur = auth_client.post(f'/api/billing/reports/{bericht_id}/korrektur')
    assert korrektur.status_code == 400
    assert BillingReportVersion.query.filter_by(report_id=bericht_id).count() == 1


def test_frueherer_name_als_eigene_kostenart_bleibt_eine_aenderung(auth_client, app_ctx):
    """Trägt das neue Ergebnis den früheren Namen noch (eigene Kostenart, die
    Migration hat übersprungen), ist er keine Umbenennung: der Abgleich greift
    nicht, ein echter Unterschied bleibt sichtbar."""
    from nebenkostenfix.abrechnung_version import gleich_gerechnet
    alt = {'line_items': [{'category': 'Beleuchtung (Allgemeinstrom)', 'tenant_cost': '300.00'}]}
    neu = {'line_items': [{'category': 'Beleuchtung (Allgemeinstrom)', 'tenant_cost': '300.00'},
                          {'category': 'Allgemeinstrom', 'tenant_cost': '300.00'}]}
    umbenannt = {'line_items': [{'category': 'Allgemeinstrom', 'tenant_cost': '300.00'}]}

    assert gleich_gerechnet(alt, umbenannt) is True
    assert gleich_gerechnet(alt, neu) is False
    assert gleich_gerechnet(
        {'line_items': [{'category': 'Allgemeinstrom', 'tenant_cost': '1.00'}]},
        {'line_items': [{'category': 'Beleuchtung (Allgemeinstrom)', 'tenant_cost': '1.00'}]}) is False


def test_ein_anders_geschriebener_hinweis_ist_keine_aenderung():
    """0.16 schrieb „1200,00 €“ in den Heizkosten-Hinweis, 0.17 „1.200,00 €“.
    Die Zahlen sind dieselben; eine gespeicherte Abrechnung gilt deshalb
    nicht als geändert. Ein anderer Betrag in den Zeilen bleibt es."""
    from nebenkostenfix.abrechnung_version import gleich_gerechnet
    zeilen = [{'category': 'Heizung', 'tenant_cost': '1200.00'}]
    alt = {'line_items': zeilen, 'warnings': ['Heizung über 1200,00 € ohne Zuordnung']}
    neu = {'line_items': zeilen, 'warnings': ['Heizung über 1.200,00 € ohne Zuordnung',
                                               'Zustellanschrift fehlt']}

    assert gleich_gerechnet(alt, neu) is True
    assert gleich_gerechnet(
        alt, {**neu, 'line_items': [{'category': 'Heizung', 'tenant_cost': '1200.01'}]}) is False
