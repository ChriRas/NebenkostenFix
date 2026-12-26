"""Doppelte Rechnung: Hinweis beim Speichern, in der Vorprüfung und beim Import.

Befund: Dieselbe Rechnung ließ sich ohne Hinweis zweimal erfassen, und die
Abrechnung legte ihren Betrag zweimal um. Die Überschneidungsprüfung des
Rechenkerns meldet nur 1 bis 7 gemeinsame Tage; ein volles Jahr blieb still.

„Gleich“ heißt: Haus, Kostenart, Wohnung, Zeitraum, Betrag und Heizposten
stimmen überein, die Rechnungsnummer ebenso oder sie fehlt bei einer. Es
wird gewarnt, nie verboten:

* Die Oberfläche schickt ``dublette_fragen`` mit und bekommt 409 mit
  ``nachfrage``; mit ``trotzdem`` wird gespeichert (wie beim Zählerstand).
* Andere Aufrufer der API speichern wie bisher und finden den Hinweis in der
  Antwort.

Alle Werte sind erfunden.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

import billing_factories as f
from nebenkostenfix.models import CostInvoice, Heizungsanlage, InvoiceDocument, db

APP_JS = Path(__file__).resolve().parents[1] / 'static' / 'app.js'
PDF = b'%PDF-1.4\n%synthetisch\n1 0 obj\n<<>>\nendobj\n%%EOF\n'
JAHR = (date(2025, 1, 1), date(2025, 12, 31))

braucht_node = pytest.mark.skipif(shutil.which('node') is None, reason='node fehlt')


@pytest.fixture
def stamm(auth_client):
    """Haus mit zwei Wohnungen, ein Mieter in W1, eine Jahresrechnung im Bestand."""
    haus = f.house('Testhaus Doppelgasse')
    w1, w2 = f.apt(haus, 'W1', 50), f.apt(haus, 'W2', 50)
    mieter = f.tenant(w1, 'Mieter Eins', JAHR[0])
    art = f.category('Grundsteuer')
    vorhanden = f.invoice(haus, art, Decimal('1200.00'), *JAHR, invoice_number='T-1')

    class Stamm:
        haus_id, w1_id, w2_id = haus.id, w1.id, w2.id
        mieter_id, art_id, vorhanden_id = mieter.id, art.id, vorhanden.id
        art_name = art.name

        @classmethod
        def felder(cls, **mehr):
            return {'category_id': cls.art_id, 'property_id': cls.haus_id,
                    'amount': '1200.00', 'invoice_number': 'T-1',
                    'start_date': '2025-01-01', 'end_date': '2025-12-31', **mehr}
    return Stamm


def _dateien(app_ctx):
    return sorted(p for p in Path(app_ctx.ablage.wurzel).rglob('*') if p.is_file())


def _nennt_die_vorhandene(text, stamm, nummer='T-1'):
    for teil in (stamm.art_name, nummer, '01.01.2025', '31.12.2025', '1.200,00'):
        assert teil in text, f'{teil!r} fehlt in {text!r}'


# --- Speichern: Rückfrage der Oberfläche ----------------------------------

def test_dublette_wird_nachgefragt_und_nicht_gespeichert(auth_client, stamm):
    antwort = auth_client.post('/api/invoices', json=stamm.felder(dublette_fragen='1'))

    assert antwort.status_code == 409, antwort.get_data(as_text=True)
    rumpf = antwort.get_json()
    assert rumpf['nachfrage'] is True
    _nennt_die_vorhandene(rumpf['error'], stamm)
    assert CostInvoice.query.count() == 1


def test_rueckfrage_mit_beleg_legt_nichts_doppelt_an(app_ctx, auth_client, stamm):
    vorher = _dateien(app_ctx)

    def senden(**mehr):
        return auth_client.post('/api/invoices', content_type='multipart/form-data', data={
            **{k: str(v) for k, v in stamm.felder(dublette_fragen='1', **mehr).items()},
            'file': (io.BytesIO(PDF), 'beleg.pdf')})

    assert senden().status_code == 409
    assert (CostInvoice.query.count(), InvoiceDocument.query.count()) == (1, 0)
    assert _dateien(app_ctx) == vorher

    bestaetigt = senden(trotzdem='1')
    assert bestaetigt.status_code == 201, bestaetigt.get_data(as_text=True)
    assert (CostInvoice.query.count(), InvoiceDocument.query.count()) == (2, 1)
    assert len(_dateien(app_ctx)) == len(vorher) + 1
    assert db.session.get(CostInvoice, bestaetigt.get_json()['id']).invoice_document_id


@pytest.mark.parametrize('nummer', ['', '  t-1 '])
def test_fehlende_oder_anders_geschriebene_nummer_gilt_als_gleich(auth_client, stamm, nummer):
    antwort = auth_client.post('/api/invoices', json=stamm.felder(
        invoice_number=nummer, dublette_fragen='1'))
    assert antwort.status_code == 409, antwort.get_data(as_text=True)


@pytest.mark.parametrize('mehr', [
    pytest.param({'invoice_number': 'T-2'}, id='andere Nummer'),
    pytest.param({'end_date': '2025-12-30'}, id='anderes Ende'),
    pytest.param({'start_date': '2025-01-02'}, id='anderer Beginn'),
    pytest.param({'amount': '1200.01'}, id='anderer Betrag'),
])
def test_verschiedene_rechnungen_ohne_hinweis(auth_client, stamm, mehr):
    antwort = auth_client.post('/api/invoices', json=stamm.felder(dublette_fragen='1', **mehr))
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    assert 'hinweis' not in antwort.get_json()


def test_andere_wohnung_anderes_haus_andere_kostenart_ohne_hinweis(auth_client, stamm):
    anderes_haus = f.house('Testhaus Nebenan').id
    andere_art = f.category('Gebäudeversicherung').id
    for mehr in ({'apartment_id': stamm.w1_id}, {'apartment_id': stamm.w2_id},
                 {'property_id': anderes_haus}, {'category_id': andere_art}):
        antwort = auth_client.post('/api/invoices', json=stamm.felder(dublette_fragen='1', **mehr))
        assert antwort.status_code == 201, (mehr, antwort.get_data(as_text=True))
    # Zweimal dieselbe Wohnung ist dagegen gleich.
    antwort = auth_client.post('/api/invoices', json=stamm.felder(
        dublette_fragen='1', apartment_id=stamm.w2_id))
    assert antwort.status_code == 409


def test_andere_anlage_oder_anderer_heizposten_ist_eine_andere_rechnung(app_ctx, stamm):
    from nebenkostenfix.doppelte_rechnung import gleiche_im_bestand
    anlagen = [Heizungsanlage(property_id=stamm.haus_id, name=n) for n in ('Kessel A', 'Kessel B')]
    db.session.add_all(anlagen)
    db.session.flush()

    def rechnung(anlage, posten):
        return CostInvoice(
            category_id=stamm.art_id, property_id=stamm.haus_id, start_date=JAHR[0],
            end_date=JAHR[1], amount=Decimal('300.00'), invoice_number='',
            heizungsanlage_id=anlage.id, heizkostenart=posten)
    db.session.add(rechnung(anlagen[0], 'brennstoff'))
    db.session.commit()

    assert len(gleiche_im_bestand(rechnung(anlagen[0], 'brennstoff'))) == 1
    assert gleiche_im_bestand(rechnung(anlagen[0], 'wartung')) == []
    assert gleiche_im_bestand(rechnung(anlagen[1], 'brennstoff')) == []


# --- Speichern: Bearbeiten ------------------------------------------------

def test_bearbeiten_derselben_rechnung_fragt_nicht(auth_client, stamm):
    antwort = auth_client.put(f'/api/invoices/{stamm.vorhanden_id}', json=stamm.felder(
        description='Notiz', dublette_fragen='1'))
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert 'hinweis' not in antwort.get_json()


def test_bearbeiten_zur_dublette_fragt_und_aendert_erst_nach_bestaetigung(
        app_ctx, auth_client, stamm):
    zweite = auth_client.post('/api/invoices', json=stamm.felder(amount='900.00')).get_json()['id']
    vorher = _dateien(app_ctx)
    pfad = f'/api/invoices/{zweite}'

    def senden(**mehr):
        return auth_client.put(pfad, content_type='multipart/form-data', data={
            **{k: str(v) for k, v in stamm.felder(dublette_fragen='1', **mehr).items()},
            'file': (io.BytesIO(PDF), 'beleg.pdf')})

    frage = senden()
    assert frage.status_code == 409 and frage.get_json()['nachfrage'] is True
    db.session.expire_all()
    assert db.session.get(CostInvoice, zweite).amount == Decimal('900.00')
    assert InvoiceDocument.query.count() == 0 and _dateien(app_ctx) == vorher

    assert senden(trotzdem='1').status_code == 200
    db.session.expire_all()
    assert db.session.get(CostInvoice, zweite).amount == Decimal('1200.00')
    assert InvoiceDocument.query.count() == 1

    # Bestätigt ist bestätigt: eine Notiz an der Dublette fragt nicht erneut.
    notiz = auth_client.put(pfad, json=stamm.felder(dublette_fragen='1', description='Notiz'))
    assert notiz.status_code == 200, notiz.get_data(as_text=True)


# --- Speichern: andere Aufrufer der API -----------------------------------

def test_api_ohne_rueckfragefeld_speichert_mit_hinweis(auth_client, stamm):
    antwort = auth_client.post('/api/invoices', json=stamm.felder())

    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    _nennt_die_vorhandene(antwort.get_json()['hinweis'], stamm)
    assert CostInvoice.query.count() == 2

    andere = auth_client.post('/api/invoices', json=stamm.felder(invoice_number='T-9'))
    geaendert = auth_client.put(f"/api/invoices/{andere.get_json()['id']}", json=stamm.felder())
    assert geaendert.status_code == 200
    _nennt_die_vorhandene(geaendert.get_json()['hinweis'], stamm)


# --- Vorprüfung -----------------------------------------------------------

def _kacheln(client, stamm, beginn='2025-01-01', ende='2025-12-31'):
    antwort = client.post('/api/billing/preflight', json={
        'tenant_id': stamm.mieter_id, 'start_date': beginn, 'end_date': ende})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    return antwort.get_json()


def _doppelt(rumpf):
    return [k for k in rumpf['checks'] if k['meter_type'] == 'Doppelte Rechnung']


def _bestand(stamm, *zeitraum, wohnung_id=None, haus_id=None, nummer='T-1', betrag='1200.00',
             art_id=None):
    db.session.add(CostInvoice(
        category_id=art_id or stamm.art_id, property_id=haus_id or stamm.haus_id, apartment_id=wohnung_id,
        start_date=zeitraum[0], end_date=zeitraum[1], amount=Decimal(betrag),
        invoice_number=nummer))
    db.session.commit()


def test_vorpruefung_warnt_vor_doppelter_rechnung_im_altbestand(auth_client, stamm):
    assert _doppelt(_kacheln(auth_client, stamm)) == []
    _bestand(stamm, *JAHR, nummer=None)

    rumpf = _kacheln(auth_client, stamm)
    kacheln = _doppelt(rumpf)
    assert len(kacheln) == 1
    assert kacheln[0]['status'] == 'warning' and kacheln[0]['blocking'] is False
    _nennt_die_vorhandene(kacheln[0]['message'], stamm)
    assert 'ohne Nummer' in kacheln[0]['message']
    assert rumpf['overall'] == 'warning'


def test_vorpruefung_nennt_drei_gleiche_in_einer_kachel(auth_client, stamm):
    _bestand(stamm, *JAHR)
    _bestand(stamm, *JAHR)
    kacheln = _doppelt(_kacheln(auth_client, stamm))
    assert len(kacheln) == 1 and kacheln[0]['message'].count('1.200,00') == 3


def test_vorpruefung_schweigt_zu_rechnungen_die_den_mieter_nicht_betreffen(auth_client, stamm):
    nachbar = f.house('Testhaus Nebenan').id
    for _ in range(2):
        _bestand(stamm, *JAHR, wohnung_id=stamm.w2_id)
        _bestand(stamm, *JAHR, haus_id=nachbar)
        _bestand(stamm, date(2024, 1, 1), date(2024, 12, 31))
    _bestand(stamm, *JAHR, nummer='T-2')
    assert _doppelt(_kacheln(auth_client, stamm)) == []

    for _ in range(2):
        _bestand(stamm, *JAHR, wohnung_id=stamm.w1_id)
    assert len(_doppelt(_kacheln(auth_client, stamm))) == 1


@pytest.mark.parametrize('zeitraum, kern, neu', [
    pytest.param((date(2025, 3, 1), date(2025, 3, 7)), 1, 0, id='sieben Tage'),
    pytest.param((date(2025, 3, 1), date(2025, 3, 8)), 0, 1, id='acht Tage'),
    pytest.param((date(2024, 2, 1), date(2025, 1, 3)), 1, 0, id='ragt drei Tage hinein'),
])
def test_kurze_dublette_steht_nur_einmal_in_der_vorpruefung(auth_client, stamm, zeitraum, kern, neu):
    """Bis sieben gemeinsame Tage meldet schon der Rechenkern die Überschneidung."""
    # Eigene Kostenart, sonst überschneidet sich auch die Jahresrechnung aus ``stamm``.
    art_id = f.category('Gebäudeversicherung').id
    for _ in range(2):
        _bestand(stamm, *zeitraum, betrag='70.00', art_id=art_id)
    rumpf = _kacheln(auth_client, stamm)
    ueberschneidung = [k for k in rumpf['checks']
                       if (k['category'], k['meter_type']) == ('Rechnungen', 'Überschneidung')]
    assert (len(ueberschneidung), len(_doppelt(rumpf))) == (kern, neu)


# --- Tabellenimport -------------------------------------------------------

KOPF = ('Immobilie;Kostenart;Betrag (€);Zeitraum von;Zeitraum bis;Rechnungsnummer;'
        'Nur für Wohnung')


def _import_hinweise(client, *zeilen):
    inhalt = ('\ufeff' + '\r\n'.join((KOPF, *zeilen)) + '\r\n').encode('utf-8')
    gelesen = client.post('/api/import/rechnungen/lesen', content_type='multipart/form-data',
                          data={'datei': (io.BytesIO(inhalt), 'daten.csv')}).get_json()
    bericht = client.post('/api/import/rechnungen/pruefen', json={
        'kennung': gelesen['kennung'], 'zuordnung': gelesen['zuordnung']}).get_json()
    assert bericht['fehler'] == [], bericht
    return {h['zeile']: h['meldung'] for h in bericht['hinweise']
            if 'gleiche Rechnung' in h['meldung']}


def _zeile(stamm, betrag='1.200,00', nummer='T-1', wohnung='', bis='31.12.2025'):
    return f'Testhaus Doppelgasse;{stamm.art_name};{betrag};01.01.2025;{bis};{nummer};{wohnung}'


def test_import_meldet_die_vorhandene_rechnung_je_zeile(auth_client, stamm):
    hinweise = _import_hinweise(
        auth_client, _zeile(stamm), _zeile(stamm, nummer=''), _zeile(stamm, nummer='t-1'),
        _zeile(stamm, nummer='T-7'), _zeile(stamm, betrag='5,00'),
        _zeile(stamm, bis='30.12.2025'))
    assert sorted(hinweise) == [2, 3, 4, 5]
    _nennt_die_vorhandene(hinweise[2], stamm)
    # Zeile 5 trägt eine eigene Nummer, gleicht aber der Zeile 3 ohne Nummer.
    assert 'ohne Nummer' in hinweise[5]


def test_import_meldet_zwei_gleiche_zeilen_derselben_datei(auth_client, stamm):
    hinweise = _import_hinweise(
        auth_client, _zeile(stamm, betrag='77,00', nummer='N-1'),
        _zeile(stamm, betrag='77,00', nummer='n-1'),
        _zeile(stamm, betrag='77,00', nummer='N-2'))
    assert sorted(hinweise) == [3]


def test_import_behaelt_den_bisherigen_hinweis_ohne_blick_auf_die_wohnung(auth_client, stamm):
    """Schon vorher gemeldet: gleiche Nummer, aber einer Wohnung zugeordnet."""
    assert sorted(_import_hinweise(auth_client, _zeile(stamm, wohnung='W1'))) == [2]
    assert _import_hinweise(auth_client, _zeile(stamm, wohnung='W1', nummer='')) == {}


# --- Oberfläche -----------------------------------------------------------

def _js(muster: str) -> str:
    treffer = re.search(muster, APP_JS.read_text(encoding='utf-8'), re.M)
    assert treffer, f'{muster} nicht in static/app.js gefunden'
    return treffer.group(0)


def _dialog(ja: bool, antworten: list) -> dict:
    """Führt ``saveInvoice`` mit nachgebautem Formular und gewähltem Beleg aus."""
    eingaben = {'invoice-category': '1', 'invoice-property': '2', 'invoice-provider': '3',
                'invoice-amount': '1200.00', 'invoice-start': '2025-01-01',
                'invoice-end': '2025-12-31'}
    code = (
        f'const eingaben = {json.dumps(eingaben)}, antworten = {json.dumps(antworten)};\n'
        'const felder = {}, fehler = [], anfragen = [], fragen = []; let zu = 0;\n'
        'const document = { getElementById: id => (felder[id] = felder[id] || {\n'
        '    value: eingaben[id] || "", files: id === "invoice-file" ? [{ name: "b.pdf" }] : [],\n'
        '    checked: false, focus() {}, closest: () => null }) };\n'
        'class FormData { constructor() { this.d = {}; } append(k, v) { this.d[k] = v; } }\n'
        'const showError = t => fehler.push(t), showSuccess = () => {};\n'
        'const serverFehler = async r => new Error((await r.json()).error);\n'
        'const meldungZu = e => e.message, fetchInvoices = () => {};\n'
        'const closeAddInvoiceModal = () => { zu += 1; };\n'
        'let kostenAnsicht = "";\n'
        f'const frage = async (...a) => {{ fragen.push(a); return {json.dumps(ja)}; }};\n'
        'const fetch = async (url, opt) => { anfragen.push({ url, methode: opt.method,\n'
        '    felder: JSON.parse(JSON.stringify(opt.body.d)) });\n'
        '    const [status, daten] = antworten.shift();\n'
        '    return { ok: status < 300, status, json: async () => daten }; };\n'
        + _js(r'^const datumText = .*$') + '\n'
        + _js(r'^async function sendeMitNachfrage\([\s\S]*?\n\}') + '\n'
        + _js(r'^async function saveInvoice\(\) \{[\s\S]*?\n\}') + '\n'
        '(async () => { await saveInvoice(); const k = felder["btn-save-invoice"];\n'
        '    console.log(JSON.stringify({ fehler, anfragen, fragen, zu,\n'
        '        betrag: felder["invoice-amount"].value, dateien: felder["invoice-file"].files.length,\n'
        '        gesperrt: k.disabled, knopf: k.textContent }));\n'
        '})();')
    lauf = subprocess.run(['node', '-e', code], capture_output=True, text=True,
                          timeout=30, check=False)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout.strip().splitlines()[-1])


FRAGE = [409, {'error': 'Eine gleiche Rechnung <b>gibt</b> es schon.', 'nachfrage': True}]


@braucht_node
def test_dialog_fragt_und_schickt_dieselben_eingaben_samt_beleg_noch_einmal():
    ergebnis = _dialog(True, [FRAGE, [201, {'id': 7}]])

    assert ergebnis['fragen'] == [[FRAGE[1]['error'], 'Trotzdem speichern', False,
                                   'Rechnung prüfen']]
    erste, zweite = ergebnis['anfragen']
    assert erste['felder']['dublette_fragen'] and 'trotzdem' not in erste['felder']
    assert zweite['felder'] == {**erste['felder'], 'trotzdem': '1'}
    assert zweite['felder']['file'] == {'name': 'b.pdf'}
    assert (ergebnis['fehler'], ergebnis['zu']) == ([], 1)


@braucht_node
def test_dialog_bleibt_bei_nein_offen_und_behaelt_eingaben_und_beleg():
    ergebnis = _dialog(False, [FRAGE])

    assert len(ergebnis['anfragen']) == 1 and len(ergebnis['fragen']) == 1
    assert (ergebnis['fehler'], ergebnis['zu']) == ([], 0)
    assert (ergebnis['betrag'], ergebnis['dateien']) == ('1200.00', 1)
    assert (ergebnis['gesperrt'], ergebnis['knopf']) == (False, 'Rechnung speichern')


@braucht_node
def test_dialog_ohne_dublette_fragt_nicht_und_meldet_andere_fehler_wie_bisher():
    glatt = _dialog(True, [[201, {'id': 7}]])
    assert (len(glatt['anfragen']), glatt['fragen'], glatt['zu']) == (1, [], 1)

    konflikt = _dialog(True, [[409, {'error': 'Gesperrt.'}]])
    assert (konflikt['fragen'], konflikt['fehler'], konflikt['zu']) == ([], ['Gesperrt.'], 0)


def test_rueckfrage_zeigt_servertext_nur_als_text():
    """Nummer und Kostenart sind Nutzertext; der barrierefreie Dialog zeigt sie maskiert."""
    dialog = _js(r'^function frage\([\s\S]*?\n\}')
    assert "getElementById('frage-text').textContent = text" in dialog
    assert 'innerHTML' not in dialog
