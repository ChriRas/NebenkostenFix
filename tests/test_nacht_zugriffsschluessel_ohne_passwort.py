"""Eine übernommene Sitzung behält über einen Zugriffsschlüssel dauerhaft
Zugang.

Passwort wechseln, Anmeldung ausschalten und zweites Konto anlegen verlangen
das eigene Passwort, damit niemand mit einer übernommenen Sitzung den Zugang
dauerhaft behält (Docstrings in ``auth.py``). POST /api/zugriffsschluessel
fragt nicht danach, und der Passwortwechsel beendet zwar Sitzungen und Geräte,
lässt aber den Schlüssel gelten.

Der erste Test legt den Weg der Korrektur nicht fest: Entweder lehnt das
Anlegen ohne Passwort ab, oder der Schlüssel endet mit dem Passwortwechsel.
Gewählt ist der zweite Weg, die übrigen Tests halten ihn fest: Jeder Weg zu
einem neuen Passwort (Oberfläche, Kommandozeile, Windows-App) löscht die
Schlüssel dieses Kontos, die des anderen Kontos nicht, und ohne neues Passwort
bleibt alles stehen.
Alle Daten sind fiktiv.
"""
import logging

import pytest

from nebenkostenfix.models import ApiSchluessel, Payment, User, db
from tests.conftest import TEST_PASSWORD, TEST_USER
from tests.test_zugriffsschluessel_oberflaeche import (
    DOM, SEITE, _funktionsrumpf, _node, braucht_node)

NEUES_PASSWORT = 'neues-fiktives-passwort-2'
PARTNERIN = 'partnerin'
PARTNERIN_PASSWORT = 'zweites-konto-1'


def _schluessel(client, name='Fiktives Programm', umfang='erfassen'):
    antwort = client.post('/api/zugriffsschluessel', json={'name': name, 'umfang': umfang})
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    return antwort.get_json()['schluessel']


def _mieter_lesen(client, schluessel):
    return client.get('/api/tenants', headers={'Authorization': f'Bearer {schluessel}'})


def _gilt(client, schluessel):
    return _mieter_lesen(client, schluessel).status_code == 200


def _ungueltig(client, schluessel):
    antwort = _mieter_lesen(client, schluessel)
    return (antwort.status_code == 401
            and antwort.get_json()['code'] == 'schluessel_ungueltig')


def _wechseln(client, alt=TEST_PASSWORD, neu=NEUES_PASSWORT):
    return client.put('/api/konto/passwort',
                      json={'altes_passwort': alt, 'neues_passwort': neu})


def _mieter(client):
    """Haus, Wohnung und Mieter über die API, liefert die Nummer des Mieters."""
    haus = client.post('/api/properties', json={'name': 'Testhaus Nachtweg'})
    assert haus.status_code == 201, haus.get_data(as_text=True)
    wohnung = client.post('/api/apartments', json={
        'property_id': haus.get_json()['id'], 'name': 'W1', 'sqm': 50})
    assert wohnung.status_code == 201, wohnung.get_data(as_text=True)
    mieter = client.post('/api/tenants', json={
        'apartment_id': wohnung.get_json()['id'], 'name': 'Mieter Eins',
        'move_in_date': '2025-01-01'})
    assert mieter.status_code == 201, mieter.get_data(as_text=True)
    return mieter.get_json()['id']


def _partnerin(app_ctx, auth_client):
    """Das zweite Konto, angemeldet."""
    assert auth_client.post('/api/konten', json={
        'username': PARTNERIN, 'password': PARTNERIN_PASSWORT,
        'eigenes_passwort': TEST_PASSWORD}).status_code == 201
    client = app_ctx.app.test_client()
    antwort = client.post('/login', json={'username': PARTNERIN,
                                          'password': PARTNERIN_PASSWORT})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    return client


def _besitzer():
    """Die Konten, denen noch ein Schlüssel gehört, je Schlüssel einmal."""
    db.session.expire_all()
    return [z.user.username for z in ApiSchluessel.query.order_by(ApiSchluessel.id)]


def test_ohne_passwort_kein_zugang_ueber_den_passwortwechsel_hinaus(
        auth_client, anon_client):
    # Jemand am offen gelassenen Rechner: Er hat die Sitzung, nicht das Passwort.
    angelegt = auth_client.post('/api/zugriffsschluessel',
                                json={'name': 'Fiktives Programm', 'umfang': 'erfassen'})
    schluessel = (angelegt.get_json() or {}).get('schluessel')

    # Der Inhaber wechselt danach sein Passwort.
    gewechselt = auth_client.put('/api/konto/passwort', json={
        'altes_passwort': TEST_PASSWORD, 'neues_passwort': NEUES_PASSWORT})
    assert gewechselt.status_code == 200, gewechselt.get_json()

    # Gegenprobe: Ohne Schlüssel kommt der fremde Client nicht an die Mieter.
    assert anon_client.get('/api/tenants').status_code == 401

    if schluessel is None:
        assert angelegt.status_code in (400, 401, 403), angelegt.get_json()
        return
    zugriff = anon_client.get('/api/tenants',
                              headers={'Authorization': f'Bearer {schluessel}'})
    assert zugriff.status_code == 401, (
        'Der ohne Passwort angelegte Zugriffsschlüssel liest nach dem '
        f'Passwortwechsel weiter die Mieterdaten (Status {zugriff.status_code}).')


# --- Passwortwechsel in der Oberfläche ----------------------------------------------

def test_der_wechsel_loescht_die_schluessel_beider_umfaenge(auth_client, anon_client):
    _mieter(auth_client)
    erfassen = _schluessel(auth_client)
    lesen = _schluessel(auth_client, 'Fiktiver Leser', 'lesen')
    for schluessel in (erfassen, lesen):
        assert [m['name'] for m in _mieter_lesen(anon_client, schluessel).get_json()] == [
            'Mieter Eins']

    antwort = _wechseln(auth_client)

    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert _ungueltig(anon_client, erfassen)
    assert _ungueltig(anon_client, lesen)
    assert antwort.get_json() == {'status': 'Passwort geändert', 'schluessel_geloescht': 2}
    assert _besitzer() == []


def test_mit_dem_alten_schluessel_entsteht_keine_zahlung_mehr(auth_client, anon_client):
    mieter = _mieter(auth_client)
    kopf = {'Authorization': f'Bearer {_schluessel(auth_client)}'}
    zahlung = {'tenant_id': mieter, 'amount': '80.00', 'payment_date': '2025-02-01',
               'type': 'Nebenkostenvorauszahlung'}
    # Gegenprobe: Vor dem Wechsel nimmt der Server genau diese Zahlung an.
    vorher = anon_client.post('/api/payments', json=zahlung, headers=kopf)
    assert vorher.status_code == 201, vorher.get_data(as_text=True)
    assert Payment.query.count() == 1

    assert _wechseln(auth_client).status_code == 200

    antwort = anon_client.post('/api/payments', json={**zahlung, 'payment_date': '2025-03-01'},
                               headers=kopf)
    assert antwort.status_code == 401, antwort.get_data(as_text=True)
    assert Payment.query.count() == 1


def test_die_schluessel_des_anderen_kontos_gelten_weiter(auth_client, anon_client, app_ctx):
    eigener = _schluessel(auth_client)
    fremder = _schluessel(_partnerin(app_ctx, auth_client), 'Fiktiver Leser', 'lesen')

    antwort = _wechseln(auth_client)

    assert antwort.get_json().get('schluessel_geloescht') == 1
    assert _ungueltig(anon_client, eigener)
    assert _gilt(anon_client, fremder)
    assert _besitzer() == [PARTNERIN]


def test_nur_der_gelungene_wechsel_loescht(auth_client, anon_client):
    schluessel = _schluessel(auth_client)

    assert _wechseln(auth_client, alt='falsches-passwort').status_code == 400
    assert _gilt(anon_client, schluessel)
    assert _wechseln(auth_client, neu='neunlang9').status_code == 400
    assert _gilt(anon_client, schluessel)

    assert _wechseln(auth_client).status_code == 200
    assert _ungueltig(anon_client, schluessel)


def test_die_sitzung_bleibt_und_ein_neuer_schluessel_gilt(auth_client, anon_client):
    alter = _schluessel(auth_client)
    assert _wechseln(auth_client).status_code == 200

    assert auth_client.get('/api/tenants').status_code == 200
    neuer = _schluessel(auth_client)
    assert _gilt(anon_client, neuer)
    assert _ungueltig(anon_client, alter)


def test_ohne_schluessel_meldet_der_wechsel_null(auth_client):
    antwort = _wechseln(auth_client)
    assert antwort.status_code == 200
    assert antwort.get_json() == {'status': 'Passwort geändert', 'schluessel_geloescht': 0}


def test_scheitert_das_speichern_bleiben_passwort_und_schluessel(
        auth_client, anon_client, app_ctx, monkeypatch):
    """Beides steht in einem Commit: nie ein neues Passwort mit alten
    Schlüsseln und nie gelöschte Schlüssel beim alten Passwort."""
    schluessel = _schluessel(auth_client)
    beim_commit = []

    def commit_scheitert():
        konto = User.query.filter_by(username=TEST_USER).one()
        beim_commit.append((ApiSchluessel.query.count(), konto.check_password(NEUES_PASSWORT)))
        db.session.rollback()
        raise RuntimeError('Platte voll (fiktiv)')

    with monkeypatch.context() as m:
        m.setitem(app_ctx.app.config, 'PROPAGATE_EXCEPTIONS', False)
        m.setattr(db.session, 'commit', commit_scheitert)
        assert _wechseln(auth_client).status_code == 500

    # Der eine Commit enthielt beides: Schlüssel weg, Passwort neu.
    assert beim_commit == [(0, True)]
    assert User.query.filter_by(username=TEST_USER).one().check_password(TEST_PASSWORD)
    assert _gilt(anon_client, schluessel)


# --- Zurücksetzen: Kommandozeile und Windows-App --------------------------------------

def _zuruecksetzen_cli(app_ctx):
    ergebnis = app_ctx.app.test_cli_runner().invoke(
        args=['users', 'passwd', TEST_USER, '--password', NEUES_PASSWORT])
    assert ergebnis.exit_code == 0, ergebnis.output
    assert f"Passwort von '{TEST_USER}' geändert." in ergebnis.output
    return ergebnis.output


def _zuruecksetzen_huelle(app_ctx):
    antwort = app_ctx.app.test_client().post('/huelle/passwort', data={
        'username': TEST_USER, 'password': NEUES_PASSWORT, 'password2': NEUES_PASSWORT})
    text = antwort.get_data(as_text=True)
    assert 'Passwort gespeichert' in text
    return text


beide_wege = pytest.mark.parametrize(
    'zuruecksetzen', [_zuruecksetzen_cli, _zuruecksetzen_huelle], ids=['kommandozeile', 'huelle'])


@beide_wege
def test_zuruecksetzen_loescht_die_schluessel_des_kontos(
        auth_client, anon_client, app_ctx, monkeypatch, zuruecksetzen):
    erfassen = _schluessel(auth_client)
    lesen = _schluessel(auth_client, 'Fiktiver Leser', 'lesen')
    fremder = _schluessel(_partnerin(app_ctx, auth_client), 'Programm der Partnerin', 'lesen')
    monkeypatch.setitem(app_ctx.app.config, 'DESKTOP', True)

    text = zuruecksetzen(app_ctx)

    assert _ungueltig(anon_client, erfassen)
    assert _ungueltig(anon_client, lesen)
    assert _gilt(anon_client, fremder)
    assert _besitzer() == [PARTNERIN]
    assert '2 Zugriffsschlüssel wurden gelöscht.' in text


@beide_wege
def test_zuruecksetzen_nennt_die_schluessel_nur_wenn_es_welche_gab(
        auth_client, app_ctx, monkeypatch, zuruecksetzen):
    monkeypatch.setitem(app_ctx.app.config, 'DESKTOP', True)
    _schluessel(auth_client)
    assert '1 Zugriffsschlüssel wurde gelöscht.' in zuruecksetzen(app_ctx)
    assert 'Zugriffsschlüssel' not in zuruecksetzen(app_ctx)


# --- Protokoll ------------------------------------------------------------------------

def test_das_protokoll_nennt_anzahl_und_konto_aber_keinen_schluessel(auth_client, caplog):
    schluessel = _schluessel(auth_client)
    pruefsumme = ApiSchluessel.query.one().hash
    caplog.clear()
    with caplog.at_level(logging.INFO, logger='app'):
        assert _wechseln(auth_client).status_code == 200
    zeilen = [z.getMessage() for z in caplog.records if 'Zugriffsschlüssel' in z.getMessage()]
    assert len(zeilen) == 1, zeilen
    assert '1 Zugriffsschlüssel' in zeilen[0] and TEST_USER in zeilen[0]
    assert schluessel not in caplog.text and pruefsumme not in caplog.text


# --- Oberfläche -----------------------------------------------------------------------

def test_der_hinweis_steht_im_abschnitt_passwort_aendern_vor_den_feldern():
    abschnitt = SEITE[SEITE.index('id="konto-passwort-bereich"'):]
    abschnitt = ' '.join(abschnitt[:abschnitt.index('id="zweites-konto-bereich"')].split())
    hinweis = 'Dabei werden Ihre Zugriffsschlüssel gelöscht.'
    assert hinweis in abschnitt
    assert abschnitt.index(hinweis) < abschnitt.index('id="konto-alt"')
    # Wer mit einem Screenreader direkt auf den Knopf springt, hört ihn auch.
    knopf = abschnitt[abschnitt.index('id="btn-konto-passwort"'):]
    assert 'id="konto-passwort-folge"' in abschnitt
    assert 'aria-describedby="konto-passwort-folge"' in knopf[:knopf.index('>')]


@braucht_node
@pytest.mark.parametrize('anzahl, meldung', [
    (0, 'Passwort geändert.'),
    (1, 'Passwort geändert. 1 Zugriffsschlüssel wurde gelöscht.'),
    (2, 'Passwort geändert. 2 Zugriffsschlüssel wurden gelöscht.'),
])
def test_die_meldung_nennt_die_zahl_und_die_liste_laedt_neu(anzahl, meldung):
    code = (DOM + _funktionsrumpf('passwortAendern')
            + _funktionsrumpf('zugriffsschluesselAusblenden')
            + f'const anzahl = {anzahl};' + '''
const geladen = [];
const ladeKonten = () => geladen.push('konten');
const ladeZugriffsschluessel = () => geladen.push('schluessel');
const fetch = async () => ({ ok: true, json: async () => ({
    status: 'Passwort geändert', schluessel_geloescht: anzahl }) });
document.getElementById('konto-alt').value = 'altes-passwort';
document.getElementById('konto-neu').value = 'neues-passwort';
document.getElementById('konto-neu2').value = 'neues-passwort';
document.getElementById('zugriffsschluessel-wert').value = 'nkf_alt';
passwortAendern().then(() => console.log(JSON.stringify({ meldungen, geladen,
    box: elemente['zugriffsschluessel-wert'].value,
    felder: ['konto-alt', 'konto-neu', 'konto-neu2'].map(k => elemente[k].value) })));
''')
    erg = _node(code)
    assert erg['meldungen'] == [['ok', meldung]]
    assert sorted(erg['geladen']) == ['konten', 'schluessel']
    assert erg['felder'] == ['', '', '']
    # Ein eben angelegter Schlüssel, der noch in der Box steht, gilt nicht mehr
    # und darf dort nicht weiter zum Kopieren stehen.
    assert erg['box'] == ('' if anzahl else 'nkf_alt')
