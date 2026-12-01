"""Zählerwechsel: der Nachfolger verlor die Einheit des alten Zählers.

Seit Phase 55 trägt ein Zähler seine Einheit selbst (``meters.einheit``),
etwa der Warmwasser-Wärmemengenzähler in kWh an einer Kostenart, die nach
dem Katalog in m³ zählt (§ 9 Abs. 2 Satz 1 HeizkostenV, Issue #32).
``POST /api/meters/<id>/wechsel`` übernimmt laut Docstring „Kostenart,
Immobilie, Wohnung und Tarif des alten“ -- die Einheit aber nicht: der
Nachfolger bekommt ``einheit = NULL`` und fällt auf die Katalogeinheit m³
zurück. Der Rechenkern prüft im Nenner der Heizkostenverteilung, ob alle
Zähler dieselbe Masse zeigen (``gemischte_masse``); nach dem Tausch eines
einzigen Zählers ist der Nenner gemischt und der Verbrauchsteil fällt auf
die Fläche zurück. Alle Werte sind erfunden.
"""

from __future__ import annotations

from datetime import date

import pytest

from nebenkostenfix.abrechnungsdaten import lade_zaehler
from nebenkostenfix.models import CostCategory, Meter, db
from nebenkostenfix.rechenkern import einheit_fuer, verbrauch_in, verkette
from tests import billing_factories as f


def test_der_nachfolger_behaelt_die_einheit_des_alten_zaehlers(auth_client, app_ctx):
    haus = f.house('Nachthaus Waermepumpe')
    wohnung = f.apt(haus, 'OG rechts', 48)
    warmwasser = CostCategory.query.filter_by(betrkv_nr=5).first()
    assert warmwasser is not None

    angelegt = auth_client.post('/api/meters', data={
        'category_id': str(warmwasser.id), 'property_id': str(haus.id),
        'apartment_id': str(wohnung.id), 'meter_number': 'WMZ-ALT-31',
        'einheit': 'kWh'})
    assert angelegt.status_code == 201, angelegt.get_data(as_text=True)
    alt_id = angelegt.get_json()['id']
    f.reading(db.session.get(Meter, alt_id), date(2024, 1, 1), 1200.0)

    wechsel = auth_client.post(f'/api/meters/{alt_id}/wechsel', data={
        'datum': '2024-07-01', 'endstand': '1850', 'anfangsstand': '0',
        'meter_number': 'WMZ-NEU-32'})
    assert wechsel.status_code == 201, wechsel.get_data(as_text=True)
    neu_id = wechsel.get_json()['id']

    liste = {m['id']: m for m in auth_client.get('/api/meters').get_json()}
    assert liste[alt_id]['einheit'] == 'kWh'
    assert liste[neu_id]['einheit'] == 'kWh', (
        f"Nachfolger zeigt {liste[neu_id]['einheit']!r} statt 'kWh' wie der "
        'ausgetauschte Zähler')


# --- Testhaus Nachtweg: Warmwasser in kWh, Kaltwasser ohne gewählte Einheit -------

def _kategorie(nr):
    kategorie = CostCategory.query.filter_by(betrkv_nr=nr).first()
    assert kategorie is not None, f'Kostenart Nr. {nr} fehlt im Katalog'
    return kategorie


def _haus():
    haus = f.house('Testhaus Nachtweg')
    return haus, f.apt(haus, 'W1', 45)


def _anlegen(client, kategorie, haus, wohnung, nummer, **mehr):
    daten = {'category_id': str(kategorie.id), 'property_id': str(haus.id),
             'apartment_id': str(wohnung.id), 'meter_number': nummer, **mehr}
    angelegt = client.post('/api/meters', data=daten)
    assert angelegt.status_code == 201, angelegt.get_data(as_text=True)
    zaehler_id = angelegt.get_json()['id']
    f.reading(db.session.get(Meter, zaehler_id), date(2024, 1, 1), 1000.0)
    return zaehler_id


def _wechseln(client, alt_id, nummer, **mehr):
    antwort = client.post(f'/api/meters/{alt_id}/wechsel', data={
        'datum': '2024-07-01', 'endstand': '1500', 'anfangsstand': '0',
        'meter_number': nummer, **mehr})
    assert antwort.status_code == 201, antwort.get_data(as_text=True)
    return antwort.get_json()['id']


def _einheit_in_liste(client, zaehler_id):
    return {m['id']: m for m in client.get('/api/meters').get_json()}[zaehler_id]['einheit']


def test_der_nachfolger_steht_mit_kwh_in_der_datenbank(auth_client, app_ctx):
    """Späherfall: WW-ALT-01 in kWh, Wechsel am 01.07.2024 auf WW-NEU-01."""
    haus, wohnung = _haus()
    alt_id = _anlegen(auth_client, _kategorie(5), haus, wohnung, 'WW-ALT-01', einheit='kWh')
    neu_id = _wechseln(auth_client, alt_id, 'WW-NEU-01')

    db.session.expire_all()
    neu = db.session.get(Meter, neu_id)
    assert neu.ersetzt_id == alt_id
    assert neu.einheit == 'kWh'
    assert _einheit_in_liste(auth_client, neu_id) == 'kWh'


def test_die_kette_zaehlt_weiter_900_kwh(auth_client, app_ctx):
    """(1500 − 1000) + (400 − 0) = 900, und die Kette zeigt kWh wie beide Geräte."""
    haus, wohnung = _haus()
    alt_id = _anlegen(auth_client, _kategorie(5), haus, wohnung, 'WW-ALT-01', einheit='kWh')
    neu_id = _wechseln(auth_client, alt_id, 'WW-NEU-01')
    f.reading(db.session.get(Meter, neu_id), date(2024, 12, 31), 400.0)

    [kette] = verkette([lade_zaehler(alt_id), lade_zaehler(neu_id)])
    verbrauch = verbrauch_in(kette, date(2024, 1, 1), date(2024, 12, 31))
    assert verbrauch['consumption'] == pytest.approx(900.0)
    assert verbrauch['unit'] == 'kWh', (
        f"Die Kette rechnet in {verbrauch['unit']!r}, der alte Zähler in kWh")


def test_ohne_gespeicherte_einheit_gilt_die_der_kostenart(auth_client, app_ctx):
    """Ein Altzähler mit leerem Feld gibt die abgeleitete Einheit weiter, nicht NULL."""
    haus, wohnung = _haus()
    warmwasser = _kategorie(5)
    alt_id = _anlegen(auth_client, warmwasser, haus, wohnung, 'WW-ALT-01')
    alt = db.session.get(Meter, alt_id)
    alt.einheit = None
    db.session.commit()

    neu_id = _wechseln(auth_client, alt_id, 'WW-NEU-01')

    db.session.expire_all()
    erwartet = einheit_fuer(warmwasser.name, warmwasser.betrkv_nr)
    assert erwartet == 'm³'
    assert db.session.get(Meter, neu_id).einheit == erwartet
    assert _einheit_in_liste(auth_client, neu_id) == erwartet


def test_ein_kaltwasserzaehler_bleibt_m3(auth_client, app_ctx):
    """Gegenprobe: ohne gewählte Einheit misst KW-ALT-01 m³ und der Nachfolger auch."""
    haus, wohnung = _haus()
    alt_id = _anlegen(auth_client, _kategorie(2), haus, wohnung, 'KW-ALT-01')
    neu_id = _wechseln(auth_client, alt_id, 'KW-NEU-01')

    db.session.expire_all()
    assert db.session.get(Meter, alt_id).einheit == 'm³'
    assert db.session.get(Meter, neu_id).einheit == 'm³'
    assert _einheit_in_liste(auth_client, neu_id) == 'm³'


def test_die_uebrigen_felder_und_die_sperre_bleiben(auth_client, app_ctx):
    """Kostenart, Wohnung, Tarif und Ort wie bisher; ein zweiter Wechsel ist ein 400."""
    haus, wohnung = _haus()
    warmwasser = _kategorie(5)
    alt_id = _anlegen(auth_client, warmwasser, haus, wohnung, 'WW-ALT-01',
                      einheit='kWh', ort='Bad', is_official='true')
    neu_id = _wechseln(auth_client, alt_id, 'WW-NEU-01')

    db.session.expire_all()
    alt, neu = db.session.get(Meter, alt_id), db.session.get(Meter, neu_id)
    felder = ('category_id', 'property_id', 'apartment_id', 'is_main_meter',
              'has_dual_tariff', 'is_official', 'heizungsanlage_id', 'ort', 'einheit')
    assert {k: getattr(neu, k) for k in felder} == {k: getattr(alt, k) for k in felder}
    assert neu.meter_number == 'WW-NEU-01'
    assert neu.ort == 'Bad' and neu.einheit == 'kWh'

    noch_einmal = auth_client.post(f'/api/meters/{alt_id}/wechsel', data={
        'datum': '2024-08-01', 'endstand': '1600', 'anfangsstand': '0',
        'meter_number': 'WW-NEU-02'})
    assert noch_einmal.status_code == 400
    assert 'schon ausgetauscht' in noch_einmal.get_data(as_text=True)
    assert Meter.query.filter_by(ersetzt_id=alt_id).count() == 1
