"""Zwei Mietverhältnisse gleichzeitig in einer Wohnung: Rückfrage und Kachel.

Befund: Überschnitten sich zwei Mietverhältnisse derselben Wohnung, etwa durch
ein vergessenes Auszugsdatum, bekamen beide den vollen Anteil der Wohnung.
Weder beim Speichern noch in der Vorprüfung stand ein Hinweis; der Rechenkern
meldet nur 1 bis 7 gemeinsame Tage, und nur mit Auszugsdatum beim Vormieter.

Es wird gewarnt, nie verboten (getrennte Verträge in einer WG sind echt), nach
demselben Muster wie bei der doppelten Rechnung:

* Die Oberfläche schickt ``ueberschneidung_fragen`` mit und bekommt 409 mit
  ``nachfrage``; mit ``trotzdem`` wird gespeichert.
* Andere Aufrufer der API speichern wie bisher und finden den Hinweis in der
  Antwort.

Das Auszugsdatum ist der letzte Miettag (F-118). Alle Werte sind erfunden.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

import billing_factories as f
from nebenkostenfix.models import Tenant, db

APP_JS = Path(__file__).resolve().parents[1] / 'static' / 'app.js'
PDF = b'%PDF-1.4\n%synthetisch\n1 0 obj\n<<>>\nendobj\n%%EOF\n'
GESPERRT = 'ein gelöschter Mieter'

braucht_node = pytest.mark.skipif(shutil.which('node') is None, reason='node fehlt')


@pytest.fixture
def stamm(auth_client):
    """Haus mit W1 und W2; in W1 wohnt Anna seit 2020 ohne Auszugsdatum."""
    haus = f.house('Testhaus Wechselweg')
    w1, w2 = f.apt(haus, 'W1', 50), f.apt(haus, 'W2', 50)
    anna = f.tenant(w1, 'Anna Muster', date(2020, 1, 1))

    class Stamm:
        w1_id, w2_id, anna_id = w1.id, w2.id, anna.id
        wohnung1, wohnung2 = w1, w2
    return Stamm


def _anna(stamm, **felder):
    mieterin = db.session.get(Tenant, stamm.anna_id)
    for name, wert in felder.items():
        setattr(mieterin, name, wert)
    db.session.commit()


def _anlegen(client, wohnung_id, einzug='2025-10-01', auszug='', name='Ben Beispiel',
             fragen=True, **mehr):
    return client.post('/api/tenants', json={
        'name': name, 'apartment_id': wohnung_id, 'move_in_date': einzug,
        'move_out_date': auszug, **({'ueberschneidung_fragen': '1'} if fragen else {}), **mehr})


def _aendern(client, mieter_id, **felder):
    return client.put(f'/api/tenants/{mieter_id}',
                      json={'ueberschneidung_fragen': '1', **felder})


def _dateien(app_ctx):
    return sorted(p for p in Path(app_ctx.ablage.wurzel).rglob('*') if p.is_file())


# --- Speichern: Anlegen ---------------------------------------------------

def test_anlegen_neben_offenem_mietverhaeltnis_fragt_nach(auth_client, stamm):
    antwort = _anlegen(auth_client, stamm.w1_id)

    assert antwort.status_code == 409, antwort.get_data(as_text=True)
    rumpf = antwort.get_json()
    assert rumpf['nachfrage'] is True
    assert ('In dieser Wohnung wohnt ohne Auszugsdatum noch Anna Muster. '
            'Bitte Auszugsdatum prüfen.') in rumpf['error']
    assert rumpf['error'].endswith('Trotzdem speichern?')
    assert Tenant.query.count() == 1


def test_anlegen_nennt_das_auszugsdatum_des_vormieters(auth_client, stamm):
    _anna(stamm, move_out_date=date(2025, 10, 31))
    antwort = _anlegen(auth_client, stamm.w1_id)
    assert antwort.status_code == 409
    assert ('In dieser Wohnung wohnt bis 31.10.2025 noch Anna Muster. '
            'Bitte Auszugsdatum prüfen.') in antwort.get_json()['error']


def test_anlegen_vor_einem_spaeteren_mieter_sagt_ab_wann(auth_client, stamm):
    """Wer den Vormieter nachträgt und den Auszug vergisst, trifft auf den Nachfolger."""
    antwort = _anlegen(auth_client, stamm.w1_id, einzug='2015-01-01')
    assert antwort.status_code == 409
    assert 'wohnt ab 01.01.2020 Anna Muster.' in antwort.get_json()['error']


def test_rueckfrage_mit_vertrag_hinterlaesst_nichts_und_bestaetigung_speichert(
        app_ctx, auth_client, stamm):
    vorher = _dateien(app_ctx)

    def senden(**mehr):
        return auth_client.post('/api/tenants', content_type='multipart/form-data', data={
            'name': 'Ben Beispiel', 'apartment_id': str(stamm.w1_id),
            'move_in_date': '2025-10-01', 'move_out_date': '', 'ueberschneidung_fragen': '1',
            'contract_file': (io.BytesIO(PDF), 'vertrag.pdf'), **mehr})

    assert senden().status_code == 409
    assert Tenant.query.count() == 1 and _dateien(app_ctx) == vorher

    bestaetigt = senden(trotzdem='1')
    assert bestaetigt.status_code == 201, bestaetigt.get_data(as_text=True)
    assert Tenant.query.count() == 2 and len(_dateien(app_ctx)) == len(vorher) + 1


@pytest.mark.parametrize('einzug, status', [
    pytest.param('2025-09-30', 409, id='Einzug am Auszugstag ist ein gemeinsamer Tag'),
    pytest.param('2025-10-01', 201, id='nahtloser Wechsel'),
    pytest.param('2025-12-01', 201, id='Leerstand dazwischen'),
])
def test_anlegen_nach_dem_auszug(auth_client, stamm, einzug, status):
    _anna(stamm, move_out_date=date(2025, 9, 30))
    antwort = _anlegen(auth_client, stamm.w1_id, einzug=einzug)
    assert antwort.status_code == status, antwort.get_data(as_text=True)
    assert 'hinweis' not in antwort.get_json()


def test_anlegen_in_anderer_wohnung_fragt_nicht(auth_client, stamm):
    assert _anlegen(auth_client, stamm.w2_id).status_code == 201


def test_rueckfrage_nennt_alle_gleichzeitigen_mieter(auth_client, stamm):
    f.tenant(stamm.wohnung1, 'Carl Probe', date(2024, 1, 1), date(2025, 12, 31))
    f.tenant(stamm.wohnung1, 'Dora Test', date(2026, 2, 1))
    text = _anlegen(auth_client, stamm.w1_id).get_json()['error']
    assert ('wohnt ohne Auszugsdatum noch Anna Muster, bis 31.12.2025 noch Carl Probe '
            'und ab 01.02.2026 Dora Test.') in text


def test_rueckfrage_nennt_geloeschten_mieter_nicht_beim_namen(auth_client, stamm):
    _anna(stamm, gesperrt_bis=date(2036, 12, 31))
    antwort = _anlegen(auth_client, stamm.w1_id)
    assert antwort.status_code == 409
    assert GESPERRT in antwort.get_json()['error']
    assert 'Anna' not in antwort.get_data(as_text=True)


def test_auszug_am_letzten_darstellbaren_tag_bricht_nicht_ab(auth_client, stamm):
    _anna(stamm, move_out_date=date.max)
    assert _anlegen(auth_client, stamm.w1_id).status_code == 409


# --- Speichern: Ändern ----------------------------------------------------

def test_aendern_zur_ueberschneidung_fragt_und_aendert_erst_nach_bestaetigung(
        app_ctx, auth_client, stamm):
    _anna(stamm, move_out_date=date(2025, 9, 30))
    ben = _anlegen(auth_client, stamm.w1_id).get_json()['id']
    vorher = _dateien(app_ctx)

    def senden(**mehr):
        return auth_client.put(
            f'/api/tenants/{stamm.anna_id}', content_type='multipart/form-data', data={
                'name': 'Anna Neuname', 'move_out_date': '', 'ueberschneidung_fragen': '1',
                'contract_file': (io.BytesIO(PDF), 'vertrag.pdf'), **mehr})

    frage = senden()
    assert frage.status_code == 409 and frage.get_json()['nachfrage'] is True
    assert 'wohnt ab 01.10.2025 Ben Beispiel.' in frage.get_json()['error']
    db.session.expire_all()
    anna = db.session.get(Tenant, stamm.anna_id)
    assert (anna.name, anna.move_out_date) == ('Anna Muster', date(2025, 9, 30))
    assert _dateien(app_ctx) == vorher

    assert senden(trotzdem='1').status_code == 200
    db.session.expire_all()
    anna = db.session.get(Tenant, stamm.anna_id)
    assert (anna.name, anna.move_out_date) == ('Anna Neuname', None)
    assert db.session.get(Tenant, ben) is not None


def test_umzug_in_eine_bewohnte_wohnung_fragt(auth_client, stamm):
    ben = _anlegen(auth_client, stamm.w2_id).get_json()['id']
    antwort = _aendern(auth_client, ben, apartment_id=stamm.w1_id)
    assert antwort.status_code == 409
    db.session.expire_all()
    assert db.session.get(Tenant, ben).apartment_id == stamm.w2_id


@pytest.mark.parametrize('felder, status', [
    pytest.param({'name': 'Ben Neuname'}, 200, id='nur Name'),
    pytest.param({'name': 'Ben Neuname', 'move_in_date': '2025-10-01',
                  'move_out_date': '2025-12-31'}, 200, id='ganzes Formular, Mietzeit gleich'),
    pytest.param({'move_out_date': '2025-11-30'}, 200, id='kürzer'),
    pytest.param({'move_in_date': '2025-11-01'}, 200, id='späterer Einzug'),
    pytest.param({'move_in_date': '2025-09-30'}, 409, id='früherer Einzug'),
    pytest.param({'move_out_date': '2026-01-01'}, 409, id='späterer Auszug'),
    pytest.param({'move_out_date': ''}, 409, id='Auszug geleert'),
    pytest.param({'move_in_date': '2026-01-01', 'move_out_date': '2026-01-31'}, 409,
                 id='kürzer, aber andere Tage'),
])
def test_bestaetigte_ueberschneidung_fragt_nur_bei_neuen_gemeinsamen_tagen(
        auth_client, stamm, felder, status):
    ben = _anlegen(auth_client, stamm.w1_id, auszug='2025-12-31', trotzdem='1').get_json()['id']
    antwort = _aendern(auth_client, ben, **felder)
    assert antwort.status_code == status, antwort.get_data(as_text=True)


def test_beide_auszuege_offen_fragt_nur_beim_verlaengern(auth_client, stamm):
    ben = _anlegen(auth_client, stamm.w1_id, trotzdem='1').get_json()['id']
    assert _aendern(auth_client, ben, name='Ben Neuname').status_code == 200
    assert _aendern(auth_client, stamm.anna_id, move_out_date='2025-12-31').status_code == 200
    assert _aendern(auth_client, stamm.anna_id, move_out_date='').status_code == 409
    assert _aendern(auth_client, ben, move_in_date='2025-09-01').status_code == 409


def test_api_ohne_rueckfragefeld_speichert_mit_hinweis(auth_client, stamm):
    neu = _anlegen(auth_client, stamm.w1_id, auszug='2025-12-31', fragen=False)
    assert neu.status_code == 201, neu.get_data(as_text=True)
    assert 'Anna Muster' in neu.get_json()['hinweis']

    pfad = f"/api/tenants/{neu.get_json()['id']}"
    gleich = auth_client.put(pfad, json={'name': 'Ben Neuname'})
    assert gleich.status_code == 200 and 'hinweis' not in gleich.get_json()
    laenger = auth_client.put(pfad, json={'move_out_date': ''})
    assert laenger.status_code == 200 and 'Anna Muster' in laenger.get_json()['hinweis']


# --- Vorprüfung -----------------------------------------------------------

def _kacheln(client, mieter_id):
    """``(Rechenkern, neue Kachel)`` für das Jahr 2025, dazu die ganze Antwort."""
    antwort = client.post('/api/billing/preflight', json={
        'tenant_id': mieter_id, 'start_date': '2025-01-01', 'end_date': '2025-12-31'})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    rumpf = antwort.get_json()
    mieter = [k for k in rumpf['checks'] if k['category'] == 'Mieter']
    kern = [k for k in mieter if k['meter_type'] == 'Überschneidung']
    neu = [k for k in mieter if k['meter_type'] == 'Mehrere Mietverhältnisse']
    assert len(kern) + len(neu) == len(mieter)
    return kern, neu, rumpf


def test_vorpruefung_nennt_namen_und_gemeinsamen_zeitraum(auth_client, stamm):
    ben = f.tenant(stamm.wohnung1, 'Ben <b>Beispiel</b>', date(2025, 7, 1))
    for mieter_id in (stamm.anna_id, ben.id):
        kern, neu, rumpf = _kacheln(auth_client, mieter_id)
        assert (len(kern), len(neu)) == (0, 1)
        assert neu[0]['status'] == 'warning' and neu[0]['blocking'] is False
        # Roh: maskiert wird in der Oberfläche (warnungsListe).
        assert ('Anna Muster und Ben <b>Beispiel</b> vom 01.07.2025 bis 31.12.2025'
                in neu[0]['message'])
        assert rumpf['overall'] == 'warning'


@pytest.mark.parametrize('auszug, einzug, nachauszug, erwartet', [
    pytest.param(date(2025, 6, 30), date(2025, 7, 1), None, (0, 0), id='nahtlos'),
    pytest.param(date(2025, 6, 30), date(2025, 9, 1), None, (0, 0), id='Leerstand'),
    pytest.param(date(2025, 6, 30), date(2025, 6, 30), None, (1, 0), id='ein Tag'),
    pytest.param(date(2025, 6, 30), date(2025, 6, 24), None, (1, 0), id='sieben Tage'),
    pytest.param(date(2025, 6, 30), date(2025, 6, 23), None, (0, 1), id='acht Tage'),
    pytest.param(None, date(2025, 12, 31), None, (0, 1), id='offen, ein Tag im Zeitraum'),
    pytest.param(None, date(2025, 12, 25), None, (0, 1), id='offen, sieben Tage'),
    pytest.param(None, date(2025, 3, 1), date(2025, 3, 3), (0, 1), id='offen, kurzer Nachmieter'),
    pytest.param(date(2026, 6, 30), date(2025, 12, 30), None, (1, 0),
                 id='lang, davon zwei Tage im Zeitraum'),
    pytest.param(None, date(2026, 1, 1), None, (0, 0), id='erst nach dem Zeitraum'),
    pytest.param(None, date(2020, 1, 1), None, (0, 1), id='gleicher Einzug, beide offen'),
    pytest.param(None, date(2020, 1, 1), date(2025, 1, 5), (0, 1),
                 id='gleicher Einzug, erster offen'),
    pytest.param(date(2025, 1, 5), date(2020, 1, 1), None, (1, 0),
                 id='gleicher Einzug, zweiter offen'),
])
def test_jede_ueberschneidung_steht_genau_einmal_in_der_vorpruefung(
        auth_client, stamm, auszug, einzug, nachauszug, erwartet):
    _anna(stamm, move_out_date=auszug)
    f.tenant(stamm.wohnung1, 'Ben Beispiel', einzug, nachauszug)
    kern, neu, _ = _kacheln(auth_client, stamm.anna_id)
    assert (len(kern), len(neu)) == erwartet


def test_vorpruefung_nennt_einen_einzelnen_gemeinsamen_tag_als_tag(auth_client, stamm):
    f.tenant(stamm.wohnung1, 'Ben Beispiel', date(2025, 12, 31))
    text = _kacheln(auth_client, stamm.anna_id)[1][0]['message']
    assert 'Anna Muster und Ben Beispiel am 31.12.2025 – ' in text


def test_vorpruefung_schweigt_zur_nachbarwohnung(auth_client, stamm):
    f.tenant(stamm.wohnung2, 'Ben Beispiel', date(2020, 1, 1))
    f.tenant(stamm.wohnung2, 'Carl Probe', date(2020, 1, 1))
    assert _kacheln(auth_client, stamm.anna_id)[:2] == ([], [])


def test_vorpruefung_nennt_drei_mieter_paarweise_in_einer_kachel(auth_client, stamm):
    """Anna/Ben meldet der Rechenkern (drei Tage), die beiden anderen Paare nicht."""
    _anna(stamm, move_out_date=date(2025, 6, 30))
    f.tenant(stamm.wohnung1, 'Carl Probe', date(2025, 3, 1))
    f.tenant(stamm.wohnung1, 'Ben Beispiel', date(2025, 6, 28))
    kern, neu, _ = _kacheln(auth_client, stamm.anna_id)
    assert (len(kern), len(neu)) == (1, 1)
    text = neu[0]['message']
    assert 'Anna Muster und Carl Probe vom 01.03.2025 bis 30.06.2025' in text
    assert 'Carl Probe und Ben Beispiel vom 28.06.2025 bis 30.06.2025' in text
    assert 'Anna Muster und Ben Beispiel' not in text


def test_vorpruefung_nennt_geloeschten_mieter_nicht_beim_namen(auth_client, stamm):
    ben = f.tenant(stamm.wohnung1, 'Ben Beispiel', date(2025, 7, 1))
    _anna(stamm, gesperrt_bis=date(2036, 12, 31))
    _, neu, rumpf = _kacheln(auth_client, ben.id)
    assert len(neu) == 1 and f'{GESPERRT} und Ben Beispiel' in neu[0]['message']
    assert 'Anna' not in json.dumps(rumpf, ensure_ascii=False)


# --- Oberfläche -----------------------------------------------------------

def _js(muster: str) -> str:
    treffer = re.search(muster, APP_JS.read_text(encoding='utf-8'), re.M)
    assert treffer, f'{muster} nicht in static/app.js gefunden'
    return treffer.group(0)


def _node(code: str):
    lauf = subprocess.run(['node', '-e', code], capture_output=True, text=True,
                          timeout=30, check=False)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout.strip().splitlines()[-1])


def _dialog(ja: bool, antworten: list) -> dict:
    """Führt ``saveTenant`` mit nachgebautem Formular und gewähltem Vertrag aus."""
    eingaben = {'tenant-name': 'Ben Beispiel', 'tenant-apartment': '3',
                'tenant-move-in': '2025-10-01'}
    return _node(
        f'const eingaben = {json.dumps(eingaben)}, antworten = {json.dumps(antworten)};\n'
        'const fehler = [], anfragen = [], fragen = []; let zu = 0, editingTenantId = null;\n'
        'const document = { getElementById: id => ({ value: eingaben[id] || "",\n'
        '    files: id === "tenant-contract-file" ? [{ name: "v.pdf" }] : [] }) };\n'
        'class FormData { constructor() { this.d = {}; } append(k, v) { this.d[k] = v; } }\n'
        'const showError = t => fehler.push(t), fetchTenants = () => {};\n'
        'const serverFehler = async r => new Error((await r.json()).error);\n'
        'const meldungZu = e => e.message, closeAddTenantModal = () => { zu += 1; };\n'
        f'const frage = async (...a) => {{ fragen.push(a); return {json.dumps(ja)}; }};\n'
        'const fetch = async (url, opt) => { anfragen.push(JSON.parse(JSON.stringify(opt.body.d)));\n'
        '    const [status, daten] = antworten.shift();\n'
        '    return { ok: status < 300, status, json: async () => daten }; };\n'
        + _js(r'^async function sendeMitNachfrage\([\s\S]*?\n\}') + '\n'
        + _js(r'^async function saveTenant\(\) \{[\s\S]*?\n\}') + '\n'
        'saveTenant().then(() => console.log(JSON.stringify({ fehler, anfragen, fragen, zu })));')


FRAGE = [409, {'error': 'In dieser Wohnung wohnt noch <b>Anna</b>.', 'nachfrage': True}]


@braucht_node
def test_dialog_fragt_und_schickt_dieselben_eingaben_samt_vertrag_noch_einmal():
    ergebnis = _dialog(True, [FRAGE, [201, {'id': 7}]])
    assert ergebnis['fragen'] == [[FRAGE[1]['error'], 'Trotzdem speichern', False,
                                   'Mietzeit prüfen']]
    erste, zweite = ergebnis['anfragen']
    assert erste['ueberschneidung_fragen'] and 'trotzdem' not in erste
    assert zweite == {**erste, 'trotzdem': '1'} and zweite['contract_file'] == {'name': 'v.pdf'}
    assert (ergebnis['fehler'], ergebnis['zu']) == ([], 1)


@braucht_node
def test_dialog_bleibt_bei_nein_offen_und_meldet_andere_konflikte_wie_bisher():
    nein = _dialog(False, [FRAGE])
    assert (len(nein['anfragen']), nein['fehler'], nein['zu']) == (1, [], 0)

    gesperrt = _dialog(True, [[409, {'error': 'Gesperrt.'}]])
    assert (gesperrt['fragen'], gesperrt['fehler'], gesperrt['zu']) == ([], ['Gesperrt.'], 0)


@braucht_node
def test_kachel_steht_maskiert_und_mit_titel_im_namen_ganz_in_der_vorschau(auth_client, stamm):
    """„Dr.“ ist kein Satzende, und die Aufforderung steht unter „Was tun“."""
    f.tenant(stamm.wohnung1, 'Dr. Ben <b>Beispiel</b>', date(2025, 7, 1))
    _, neu, _ = _kacheln(auth_client, stamm.anna_id)
    html = _node(
        _js(r'^function escapeHtml\([\s\S]*?\n\}') + '\n'
        + _js(r'^function warnungenBuendeln\([\s\S]*?\n\}') + '\n'
        + _js(r'^function hinweiseKappen\([\s\S]*?\n\}') + '\n'
        + _js(r'^function \w+\(warnungen\) \{\n    return hinweiseKappen[\s\S]*?\n\}')
        .replace('function ', 'const zeige = function ', 1) + ';\n'
        f'console.log(JSON.stringify(zeige({json.dumps([neu[0]["message"]])})));')
    sichtbar = html.split('<strong>Was tun:</strong>')
    assert len(sichtbar) == 2 and 'Dr. Ben &lt;b&gt;Beispiel&lt;/b&gt; vom 01.07.2025' in sichtbar[0]
    assert '<b>' not in html and sichtbar[1].strip().startswith('Prüfen Sie')
