"""Zählerwechsel: ein Stand am ausgebauten Zähler nach dem Wechseltag.

Nach einem Zählerwechsel nahm die App am alten Zähler noch Stände an, die
nach dem Wechseltag liegen: Formular, Berichtigung und Tabellenimport wiesen
sie nicht ab, nur der Wechseldialog prüfte das. Weil der Wechseltag eines
Nachfolgers der Tag des letzten Stands an seinem Vorgänger ist, schob so ein
Stand den Wechseltag nach hinten, und danach wies das Formular echte Stände
am neuen Zähler ab („Stände davor gehören an den alten Zähler“).

Die Grenze am alten Zähler ist der früheste Stand seines Nachfolgers, also
der Anfangsstand aus dem Wechsel -- genau der Tag, an dem der Rechenkern den
neuen Zähler anhängt. Sie hängt nicht am Endstand des alten Zählers selbst;
so lässt sich der Endstand am Wechseltag weiter berichtigen, aber nicht über
den Anfangsstand des neuen hinaus verschieben. Am Wechseltag und davor
bleibt alles wie bisher. Alle Werte sind erfunden.
"""

from __future__ import annotations

import io
from datetime import date

import pytest

from nebenkostenfix.models import Meter, MeterReading
from tests import billing_factories as f

# --- Testhaus Wechselgasse: KW-A 100 (01.01.2024) → 400 am 30.06.2024, KW-B ab 0 --

WECHSELTAG = date(2024, 6, 30)


@pytest.fixture
def kette(auth_client, app_ctx):
    """Kaltwasser in W2: KW-A am 30.06.2024 gegen KW-B getauscht."""
    haus = f.house('Testhaus Wechselgasse')
    w2 = f.apt(haus, 'W2', 58)
    alt = f.meter(haus, f.category('Wasser'), 'KW-A-01', is_main=False, apartment=w2)
    anfang = f.reading(alt, date(2024, 1, 1), 100.0)
    wechsel = auth_client.post(f'/api/meters/{alt.id}/wechsel', data={
        'datum': '2024-06-30', 'endstand': '400', 'anfangsstand': '0',
        'meter_number': 'KW-B-01'})
    assert wechsel.status_code == 201, wechsel.get_data(as_text=True)
    neu_id = wechsel.get_json()['id']
    endstand = MeterReading.query.filter_by(meter_id=alt.id, reading_date=WECHSELTAG).one()
    return {'client': auth_client, 'haus': haus, 'wohnung': w2, 'alt_id': alt.id,
            'neu_id': neu_id, 'anfang_id': anfang.id, 'endstand_id': endstand.id}


def _stand(client, meter_id, tag, wert, **mehr):
    return client.post('/api/readings', data={
        'meter_id': str(meter_id), 'reading_date': tag, 'value': wert, **mehr})


def _staende(meter_id):
    return sorted(r.reading_date for r in MeterReading.query.filter_by(meter_id=meter_id))


# --- Formular: neuer Stand ----------------------------------------------------

def test_formular_weist_stand_am_alten_zaehler_nach_dem_wechseltag_ab(kette):
    antwort = _stand(kette['client'], kette['alt_id'], '2024-12-31', '700')

    assert antwort.status_code == 400, antwort.get_data(as_text=True)
    rumpf = antwort.get_json()
    assert rumpf['feld'] == 'reading_date'
    assert 'nachfrage' not in rumpf
    assert '30.06.2024' in rumpf['error'] and 'neuen Zähler' in rumpf['error']
    assert _staende(kette['alt_id']) == [date(2024, 1, 1), WECHSELTAG]


def test_auch_trotzdem_speichert_keinen_stand_nach_dem_wechseltag(kette):
    antwort = _stand(kette['client'], kette['alt_id'], '2024-12-31', '700', trotzdem='true')

    assert antwort.status_code == 400, antwort.get_data(as_text=True)
    assert antwort.get_json()['feld'] == 'reading_date'
    assert _staende(kette['alt_id']) == [date(2024, 1, 1), WECHSELTAG]


def test_der_neue_zaehler_nimmt_danach_echte_staende_an(kette):
    """Der Ablauf aus dem Befund: erst der falsche Stand am alten, dann der echte am neuen."""
    client = kette['client']
    _stand(client, kette['alt_id'], '2024-12-31', '700', trotzdem='true')

    antwort = _stand(client, kette['neu_id'], '2024-09-30', '120')
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    assert _staende(kette['neu_id']) == [WECHSELTAG, date(2024, 9, 30)]


def test_die_absage_kommt_vor_dem_foto(kette, monkeypatch):
    import app as app_module
    gespeichert = []
    monkeypatch.setattr(app_module.nas_handler, 'save_reading_photo',
                        lambda **kw: gespeichert.append(kw) or 'foto.jpg')
    antwort = kette['client'].post('/api/readings', data={
        'meter_id': str(kette['alt_id']), 'reading_date': '2024-12-31', 'value': '700',
        'file': (io.BytesIO(b'\xff\xd8\xff\xe0fiktiv'), 'stand.jpg')},
        content_type='multipart/form-data')

    assert antwort.status_code == 400, antwort.get_data(as_text=True)
    assert gespeichert == []


def test_formular_am_wechseltag_selbst_kommt_die_bekannte_rueckfrage(kette):
    antwort = _stand(kette['client'], kette['alt_id'], '2024-06-30', '400')
    assert antwort.status_code == 409, antwort.get_data(as_text=True)
    assert antwort.get_json()['nachfrage'] is True
    assert 'schon einen Stand' in antwort.get_json()['error']


def test_formular_vor_dem_wechseltag_bleibt_moeglich(kette):
    antwort = _stand(kette['client'], kette['alt_id'], '2024-04-01', '250')
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    assert date(2024, 4, 1) in _staende(kette['alt_id'])


# --- Berichtigung ---------------------------------------------------------------

def test_berichtigung_schiebt_einen_stand_nicht_hinter_den_wechseltag(kette):
    client = kette['client']
    antwort = client.put(f'/api/readings/{kette["anfang_id"]}',
                         data={'reading_date': '2024-12-31'})

    assert antwort.status_code == 400, antwort.get_data(as_text=True)
    rumpf = antwort.get_json()
    assert rumpf['feld'] == 'reading_date'
    assert '30.06.2024' in rumpf['error']
    assert MeterReading.query.get(kette['anfang_id']).reading_date == date(2024, 1, 1)

    wieder = client.put(f'/api/readings/{kette["anfang_id"]}',
                        data={'reading_date': '2024-12-31', 'trotzdem': 'true'})
    assert wieder.status_code == 400
    assert MeterReading.query.get(kette['anfang_id']).reading_date == date(2024, 1, 1)


def test_berichtigung_schiebt_den_endstand_nicht_ueber_den_anfangsstand_hinaus(kette):
    antwort = kette['client'].put(f'/api/readings/{kette["endstand_id"]}',
                                  data={'reading_date': '2024-08-01', 'trotzdem': 'true'})

    assert antwort.status_code == 400, antwort.get_data(as_text=True)
    assert antwort.get_json()['feld'] == 'reading_date'
    assert MeterReading.query.get(kette['endstand_id']).reading_date == WECHSELTAG
    # Der Wechseltag des neuen Zählers bleibt, wo er war.
    assert _stand(kette['client'], kette['neu_id'], '2024-07-15', '20').status_code == 201


def test_berichtigung_des_endstands_am_wechseltag_bleibt_moeglich(kette):
    client = kette['client']
    nur_wert = client.put(f'/api/readings/{kette["endstand_id"]}', data={'value': '410'})
    assert nur_wert.status_code == 200, nur_wert.get_data(as_text=True)

    mit_tag = client.put(f'/api/readings/{kette["endstand_id"]}',
                         data={'reading_date': '2024-06-30', 'value': '420'})
    assert mit_tag.status_code == 200, mit_tag.get_data(as_text=True)
    stand = MeterReading.query.get(kette['endstand_id'])
    assert (stand.reading_date, stand.value) == (WECHSELTAG, 420.0)


def test_berichtigung_vor_dem_wechseltag_bleibt_moeglich(kette):
    antwort = kette['client'].put(f'/api/readings/{kette["anfang_id"]}',
                                  data={'reading_date': '2024-03-01'})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert MeterReading.query.get(kette['anfang_id']).reading_date == date(2024, 3, 1)


# --- Tabellenimport -------------------------------------------------------------

def _csv(*zeilen: str) -> bytes:
    return ('﻿' + '\r\n'.join(zeilen) + '\r\n').encode('utf-8')


def _import(client, inhalt, schritt):
    gelesen = client.post('/api/import/zaehlerstaende/lesen',
                          data={'datei': (io.BytesIO(inhalt), 'staende.csv')},
                          content_type='multipart/form-data')
    assert gelesen.status_code == 200, gelesen.get_data(as_text=True)
    kopf = gelesen.get_json()
    return client.post(f'/api/import/zaehlerstaende/{schritt}', json={
        'kennung': kopf['kennung'], 'zuordnung': kopf['zuordnung']})


KOPF = 'Immobilie;Zählernummer;Ablesedatum;Stand;Stand Niedertarif;Zwischenablesung'


def test_import_meldet_die_zeile_nach_dem_wechseltag(kette):
    vorher = MeterReading.query.count()
    antwort = _import(kette['client'], _csv(
        KOPF, 'Testhaus Wechselgasse;KW-A-01;31.12.2024;700;;nein'), 'uebernehmen')

    bericht = antwort.get_json()
    assert antwort.status_code == 400, bericht
    assert [z['zeile'] for z in bericht['fehler']] == [2]
    assert bericht['fehler'][0]['meldung'].startswith('Ablesedatum:')
    assert '30.06.2024' in bericht['fehler'][0]['meldung']
    assert MeterReading.query.count() == vorher
    assert _staende(kette['alt_id']) == [date(2024, 1, 1), WECHSELTAG]


def test_import_meldet_den_alten_auch_neben_dem_neuen_in_derselben_datei(kette):
    antwort = _import(kette['client'], _csv(
        KOPF,
        'Testhaus Wechselgasse;KW-B-01;30.09.2024;120;;nein',
        'Testhaus Wechselgasse;KW-A-01;31.12.2024;700;;nein'), 'pruefen')

    bericht = antwort.get_json()
    assert [z['zeile'] for z in bericht['fehler']] == [3], bericht
    assert '30.06.2024' in bericht['fehler'][0]['meldung']


def test_import_nimmt_staende_bis_zum_wechseltag_weiter_an(kette):
    antwort = _import(kette['client'], _csv(
        KOPF, 'Testhaus Wechselgasse;KW-A-01;01.04.2024;250;;nein'), 'uebernehmen')
    assert antwort.status_code == 200, antwort.get_json()
    assert date(2024, 4, 1) in _staende(kette['alt_id'])


# --- Die Hilfsfunktion ----------------------------------------------------------

def test_nach_dem_wechseltag_ohne_nachfolger_oder_ohne_anfangsstand(kette):
    from nebenkostenfix.zaehlerkette import ersetzt_am, nach_dem_wechseltag
    alt = Meter.query.get(kette['alt_id'])
    neu = Meter.query.get(kette['neu_id'])
    assert ersetzt_am(alt) == WECHSELTAG
    assert ersetzt_am(neu) is None
    assert nach_dem_wechseltag(alt, WECHSELTAG) is None
    assert nach_dem_wechseltag(alt, date(2024, 6, 29)) is None
    assert 'am 30.06.2024' in nach_dem_wechseltag(alt, date(2024, 7, 1))
    assert nach_dem_wechseltag(neu, date(2030, 1, 1)) is None

    # Ein Nachfolger ohne einen einzigen Stand liefert keine Grenze.
    solo = f.meter(kette['haus'], f.category('Wasser'), 'KW-C-01', is_main=False)
    leer = f.meter(kette['haus'], f.category('Wasser'), 'KW-D-01', is_main=False)
    leer.ersetzt_id = solo.id
    assert ersetzt_am(solo) is None
    assert nach_dem_wechseltag(solo, date(2030, 1, 1)) is None


# --- Kette über drei Zähler -----------------------------------------------------

def test_mittlerer_zaehler_einer_kette_hat_beide_grenzen(kette):
    """A → B → C: B nimmt nichts vor seinem Einbau und nichts nach seinem Ausbau."""
    client = kette['client']
    zweiter = client.post(f'/api/meters/{kette["neu_id"]}/wechsel', data={
        'datum': '2024-10-31', 'endstand': '150', 'anfangsstand': '0',
        'meter_number': 'KW-C-02'})
    assert zweiter.status_code == 201, zweiter.get_data(as_text=True)

    davor = _stand(client, kette['neu_id'], '2024-05-01', '0')
    danach = _stand(client, kette['neu_id'], '2024-11-30', '170')
    dazwischen = _stand(client, kette['neu_id'], '2024-08-31', '80')

    assert davor.status_code == 400 and '30.06.2024' in davor.get_json()['error']
    assert danach.status_code == 400 and '31.10.2024' in danach.get_json()['error']
    assert dazwischen.status_code == 201, dazwischen.get_data(as_text=True)
