"""Das Löschen eines Wechselstands verfälschte still den Verbrauch.

Der Zählerwechsel (NK-258) hängt an zwei Ständen vom selben Tag: Endstand des
alten, Anfangsstand des neuen Zählers. Formular, ``PUT /api/readings`` und der
Import lehnen ab, was diesen Anschluss verschiebt (``zaehlerkette``), weil sonst
Verbrauch verloren geht. ``DELETE /api/readings/<id>`` prüft nichts: der Stand
verschwindet, der Wechsel rutscht auf einen anderen Tag, und die Abrechnung
rechnet ohne Hinweis mit einer anderen Menge.

Erwartet wird: das Löschen wird abgelehnt, oder der Verbrauch bleibt richtig.
Alle Werte sind erfunden.
"""

from __future__ import annotations

from datetime import date

import pytest

from nebenkostenfix.abrechnungsdaten import lade_zaehler
from nebenkostenfix.models import CostCategory, Meter, MeterReading, db
from nebenkostenfix.rechenkern import verbrauch_in, verkette
from tests import billing_factories as f

TAUSCH = date(2024, 7, 1)


def _kette(client):
    """1000 -> 1500 am alten, 0 -> 200 -> 400 am neuen Zähler: 900 m³ im Jahr."""
    haus = f.house('Testhaus Wechselstand')
    wohnung = f.apt(haus, 'W1', 45)
    wasser = CostCategory.query.filter_by(betrkv_nr=2).first()
    angelegt = client.post('/api/meters', data={
        'category_id': str(wasser.id), 'property_id': str(haus.id),
        'apartment_id': str(wohnung.id), 'meter_number': 'KW-ALT-01'})
    assert angelegt.status_code == 201, angelegt.get_data(as_text=True)
    alt_id = angelegt.get_json()['id']
    alt = db.session.get(Meter, alt_id)
    f.reading(alt, date(2024, 1, 1), 1000.0)
    f.reading(alt, date(2024, 4, 1), 1200.0)
    wechsel = client.post(f'/api/meters/{alt_id}/wechsel', data={
        'datum': TAUSCH.isoformat(), 'endstand': '1500', 'anfangsstand': '0',
        'meter_number': 'KW-NEU-02'})
    assert wechsel.status_code == 201, wechsel.get_data(as_text=True)
    neu_id = wechsel.get_json()['id']
    neu = db.session.get(Meter, neu_id)
    f.reading(neu, date(2024, 10, 1), 200.0)
    f.reading(neu, date(2025, 1, 1), 400.0)
    return alt_id, neu_id


def _jahresverbrauch(alt_id, neu_id):
    db.session.expire_all()
    [kette] = verkette([lade_zaehler(alt_id), lade_zaehler(neu_id)])
    return verbrauch_in(kette, date(2024, 1, 1), date(2024, 12, 31))['consumption']


@pytest.mark.parametrize('welcher', ['anfangsstand', 'endstand'])
def test_loeschen_am_wechseltag_aendert_den_verbrauch_nicht(auth_client, app_ctx, welcher):
    alt_id, neu_id = _kette(auth_client)
    vorher = _jahresverbrauch(alt_id, neu_id)
    assert vorher == pytest.approx(900.0, abs=3)

    zaehler_id = neu_id if welcher == 'anfangsstand' else alt_id
    stand = MeterReading.query.filter_by(meter_id=zaehler_id, reading_date=TAUSCH).one()
    antwort = auth_client.delete(f'/api/readings/{stand.id}')

    nachher = _jahresverbrauch(alt_id, neu_id)
    assert nachher == pytest.approx(vorher, abs=1), (
        f'{welcher} gelöscht (Status {antwort.status_code}, ohne Hinweis): aus '
        f'{vorher:.1f} m³ Jahresverbrauch werden {nachher:.1f} m³')


# --- Testhaus Wechselgasse: KW-A-01 1000 → 1500 am 30.06.2024, KW-B-01 ab 0 -----
#
# Das Löschen wird abgesagt, solange der Stand den Wechsel trägt. Doppelte
# Stände und falsche Altstände auf der verkehrten Seite bleiben löschbar.

WECHSELTAG = date(2024, 6, 30)


def _wechseln(client, zaehler_id, tag, endstand, nummer, **mehr):
    antwort = client.post(f'/api/meters/{zaehler_id}/wechsel', data={
        'datum': tag.isoformat(), 'endstand': endstand, 'anfangsstand': '0',
        'meter_number': nummer, **mehr})
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    return antwort.get_json()['id']


def _stand_id(zaehler_id, tag):
    return MeterReading.query.filter_by(meter_id=zaehler_id, reading_date=tag).one().id


def _tage(zaehler_id):
    db.session.expire_all()
    return sorted(r.reading_date for r in MeterReading.query.filter_by(meter_id=zaehler_id))


def _menge(*zaehler_ids):
    """Der Verbrauch vom ersten bis zum letzten Stand der ganzen Kette."""
    db.session.expire_all()
    [kette] = verkette([lade_zaehler(i) for i in zaehler_ids])
    return verbrauch_in(kette, date(2024, 1, 1), date(2024, 12, 31))['consumption']


def _abgesagt(client, stand_id, tag):
    """409 mit Wechseltag und beiden Auswegen, ohne Rückfrage; der Stand bleibt."""
    for koerper in ({}, {'data': {'trotzdem': 'true'}}, {'json': {'trotzdem': True}}):
        antwort = client.delete(f'/api/readings/{stand_id}', **koerper)
        assert antwort.status_code == 409, antwort.get_data(as_text=True)
        rumpf = antwort.get_json()
        assert 'nachfrage' not in rumpf
        assert f'Zählerwechsel vom {tag}' in rumpf['error']
        assert 'bearbeiten Sie den Stand' in rumpf['error']
        assert 'löschen Sie den neuen Zähler' in rumpf['error']
    db.session.expire_all()
    assert db.session.get(MeterReading, stand_id) is not None


def _geloescht(client, stand_id):
    antwort = client.delete(f'/api/readings/{stand_id}')
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    db.session.expire_all()
    assert db.session.get(MeterReading, stand_id) is None


@pytest.fixture
def haus(auth_client, app_ctx):
    return f.house('Testhaus Wechselgasse')


@pytest.fixture
def paar(auth_client, haus):
    """Kaltwasser in W2, 58 m²: 500 m³ am alten und 400 m³ am neuen Zähler."""
    alt = f.meter(haus, f.category('Wasser'), 'KW-A-01', is_main=False,
                  apartment=f.apt(haus, 'W2', 58))
    alt_id = alt.id
    f.reading(alt, date(2024, 1, 1), 1000.0)
    neu_id = _wechseln(auth_client, alt_id, WECHSELTAG, '1500', 'KW-B-01')
    neu = db.session.get(Meter, neu_id)
    f.reading(neu, date(2024, 9, 30), 200.0)
    f.reading(neu, date(2024, 12, 31), 400.0)
    assert _menge(alt_id, neu_id) == pytest.approx(900.0)
    return alt_id, neu_id


@pytest.mark.parametrize('welcher', ['anfangsstand', 'endstand'])
def test_wechselstand_wird_mit_wechseltag_und_auswegen_abgesagt(auth_client, paar, welcher):
    alt_id, neu_id = paar
    stand_id = _stand_id(neu_id if welcher == 'anfangsstand' else alt_id, WECHSELTAG)

    _abgesagt(auth_client, stand_id, '30.06.2024')
    assert _menge(alt_id, neu_id) == pytest.approx(900.0)


@pytest.mark.parametrize('welcher', ['anfangsstand', 'endstand'])
def test_zweitarifzaehler_genauso(auth_client, haus, welcher):
    """HT 1000 → 1500 → +400, NT 2000 → 2300 → +150: zusammen 1350."""
    alt = f.meter(haus, f.category('Strom'), 'ST-A-01', is_main=False,
                  apartment=f.apt(haus, 'W2', 58))
    alt.has_dual_tariff = True
    alt_id = alt.id
    f.reading(alt, date(2024, 1, 1), 1000.0, 2000.0)
    neu_id = _wechseln(auth_client, alt_id, WECHSELTAG, '1500', 'ST-B-01',
                       endstand_nt='2300', anfangsstand_nt='0')
    neu = db.session.get(Meter, neu_id)
    f.reading(neu, date(2024, 9, 30), 200.0, 80.0)
    f.reading(neu, date(2024, 12, 31), 400.0, 150.0)
    assert _menge(alt_id, neu_id) == pytest.approx(1350.0)

    stand_id = _stand_id(neu_id if welcher == 'anfangsstand' else alt_id, WECHSELTAG)
    _abgesagt(auth_client, stand_id, '30.06.2024')
    assert _menge(alt_id, neu_id) == pytest.approx(1350.0)


def test_mittlerer_zaehler_einer_kette_ist_an_beiden_enden_geschuetzt(auth_client, haus):
    """A → B → C: 500 + 250 + 100 m³, zweiter Wechsel am 31.10.2024."""
    a = f.meter(haus, f.category('Wasser'), 'KW-A-01', is_main=False,
                apartment=f.apt(haus, 'W2', 58))
    a_id = a.id
    f.reading(a, date(2024, 1, 1), 1000.0)
    b_id = _wechseln(auth_client, a_id, WECHSELTAG, '1500', 'KW-B-01')
    f.reading(db.session.get(Meter, b_id), date(2024, 8, 31), 120.0)
    zweiter_tag = date(2024, 10, 31)
    c_id = _wechseln(auth_client, b_id, zweiter_tag, '250', 'KW-C-01')
    f.reading(db.session.get(Meter, c_id), date(2024, 12, 31), 100.0)
    assert _menge(a_id, b_id, c_id) == pytest.approx(850.0)

    _abgesagt(auth_client, _stand_id(a_id, WECHSELTAG), '30.06.2024')
    _abgesagt(auth_client, _stand_id(b_id, WECHSELTAG), '30.06.2024')
    _abgesagt(auth_client, _stand_id(b_id, zweiter_tag), '31.10.2024')
    _abgesagt(auth_client, _stand_id(c_id, zweiter_tag), '31.10.2024')

    _geloescht(auth_client, _stand_id(b_id, date(2024, 8, 31)))
    assert _menge(a_id, b_id, c_id) == pytest.approx(850.0)


def test_altbestand_mit_luecke_schuetzt_beide_staende(auth_client, haus):
    """Endstand am 20.06., Anfangsstand am 30.06.: der Anschluss hängt an beiden."""
    wohnung = f.apt(haus, 'W2', 58)
    alt = f.meter(haus, f.category('Wasser'), 'KW-A-01', is_main=False, apartment=wohnung)
    f.reading(alt, date(2024, 1, 1), 1000.0)
    ende = f.reading(alt, date(2024, 6, 20), 1500.0)
    neu = f.meter(haus, f.category('Wasser'), 'KW-B-01', is_main=False, apartment=wohnung)
    neu.ersetzt_id = alt.id
    anfang = f.reading(neu, WECHSELTAG, 0.0)
    f.reading(neu, date(2024, 12, 31), 400.0)
    ids, stand_ids = (alt.id, neu.id), (ende.id, anfang.id)
    vorher = _menge(*ids)

    for stand_id in stand_ids:
        _abgesagt(auth_client, stand_id, '30.06.2024')
    assert _menge(*ids) == pytest.approx(vorher)


@pytest.mark.parametrize('seite, wert', [('alt', 1500.0), ('neu', 0.0)])
def test_doppelter_stand_am_wechseltag_ist_loeschbar_der_letzte_nicht(
        auth_client, paar, seite, wert):
    zaehler_id = paar[0] if seite == 'alt' else paar[1]
    erster = _stand_id(zaehler_id, WECHSELTAG)
    zweiter = f.reading(db.session.get(Meter, zaehler_id), WECHSELTAG, wert).id

    _geloescht(auth_client, erster)
    _abgesagt(auth_client, zweiter, '30.06.2024')
    assert _menge(*paar) == pytest.approx(900.0)


def test_falscher_altstand_am_neuen_zaehler_vor_dem_wechsel_ist_loeschbar(auth_client, paar):
    falsch = f.reading(db.session.get(Meter, paar[1]), date(2024, 5, 1), 1300.0).id
    assert _menge(*paar) != pytest.approx(900.0)

    _geloescht(auth_client, falsch)
    assert _menge(*paar) == pytest.approx(900.0)


def test_falscher_altstand_am_alten_zaehler_nach_dem_wechsel_ist_loeschbar(auth_client, paar):
    alt_id, neu_id = paar
    falsch = f.reading(db.session.get(Meter, alt_id), date(2024, 12, 31), 1900.0).id

    # Der falsche Stand hebt den Schutz der beiden Wechselstände nicht auf.
    _abgesagt(auth_client, _stand_id(alt_id, WECHSELTAG), '30.06.2024')
    _abgesagt(auth_client, _stand_id(neu_id, WECHSELTAG), '30.06.2024')
    _geloescht(auth_client, falsch)
    assert _menge(alt_id, neu_id) == pytest.approx(900.0)


# --- Die Auswege aus der Absage ---------------------------------------------------

def test_nach_dem_loeschen_des_neuen_zaehlers_ist_der_endstand_loeschbar(auth_client, paar):
    alt_id, neu_id = paar
    endstand = _stand_id(alt_id, WECHSELTAG)
    _abgesagt(auth_client, endstand, '30.06.2024')

    assert auth_client.delete(f'/api/meters/{neu_id}').status_code == 200
    _geloescht(auth_client, endstand)
    assert _tage(alt_id) == [date(2024, 1, 1)]


def test_falscher_endstand_laesst_sich_weiter_bearbeiten(auth_client, paar):
    antwort = auth_client.put(f'/api/readings/{_stand_id(paar[0], WECHSELTAG)}',
                              data={'value': '1510'})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert _menge(*paar) == pytest.approx(910.0)


# --- Gegenproben: alles andere bleibt löschbar ------------------------------------

def test_staende_abseits_des_wechsels_bleiben_loeschbar(auth_client, paar):
    alt_id, neu_id = paar
    _geloescht(auth_client, _stand_id(alt_id, date(2024, 1, 1)))
    _geloescht(auth_client, _stand_id(neu_id, date(2024, 12, 31)))
    assert _tage(alt_id) == [WECHSELTAG]
    assert _tage(neu_id) == [WECHSELTAG, date(2024, 9, 30)]


def test_zaehler_ohne_wechsel_und_unbekannte_kennung_wie_bisher(auth_client, haus):
    solo = f.meter(haus, f.category('Wasser'), 'KW-S-01', is_main=False)
    solo_id = solo.id
    for tag, wert in ((date(2024, 1, 1), 10.0), (WECHSELTAG, 20.0), (date(2024, 12, 31), 30.0)):
        f.reading(solo, tag, wert)
    for tag in (WECHSELTAG, date(2024, 1, 1), date(2024, 12, 31)):
        _geloescht(auth_client, _stand_id(solo_id, tag))
    assert _tage(solo_id) == []
    assert auth_client.delete('/api/readings/999999').status_code == 404


def test_ohne_anschluss_keine_absage(auth_client, haus):
    """Hat einer der beiden Zähler keinen Stand, hängt nichts aneinander."""
    for nummer, stand_am_alten in (('KW-L-1', True), ('KW-L-2', False)):
        alt = f.meter(haus, f.category('Wasser'), f'{nummer}-ALT', is_main=False)
        neu = f.meter(haus, f.category('Wasser'), f'{nummer}-NEU', is_main=False)
        neu.ersetzt_id = alt.id
        stand = f.reading(alt if stand_am_alten else neu, WECHSELTAG, 50.0)
        _geloescht(auth_client, stand.id)
