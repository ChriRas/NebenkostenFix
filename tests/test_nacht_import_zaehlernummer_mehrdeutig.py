"""Import von Zählerständen: Bei mehreren Zählern mit gleicher Nummer wird still der erste genommen.

``_zeile_zaehlerstaende`` sucht die Zähler des Hauses mit passender Nummer
und nimmt ohne Rückfrage ``zaehler[0]``. Die Anwendung verlangt nirgends
eindeutige Zählernummern je Haus. Auch der Zählerwechsel (NK-258,
``/api/meters/<id>/wechsel``) übernimmt die Nummer frei aus dem Formular.
Die Importdatei hat keine Spalte, mit der sich die Zähler unterscheiden
ließen.

Folgen:
  1. Zwei Wohnungszähler mit gleicher Nummer: Der Stand für die zweite
     Wohnung landet still am Zähler der ersten. Das ergibt falsche Verbräuche
     und falsche Kosten, ohne Fehlermeldung und ohne Hinweis.
  2. Zählerwechsel mit gleicher Nummer: Der Import wählt den ausgebauten
     Zähler und weist jeden Stand nach dem Wechsel ab. Für den eingebauten
     Zähler lassen sich keine Stände importieren.

Nur fiktive Daten.
"""
from datetime import date

import pytest

from tests.test_tabellenimport import _csv, _lauf, _lesen

KOPF = 'Immobilie;Zählernummer;Ablesedatum;Stand;Stand Niedertarif;Zwischenablesung'


def _wasser():
    from nebenkostenfix.models import CostCategory
    return CostCategory.query.filter(CostCategory.name.ilike('%wasser%')).first()


@pytest.fixture
def zwei_wohnungen_gleiche_nummer(auth_client):
    from nebenkostenfix.models import Apartment, Meter, MeterReading, Property, db
    haus = Property(name='Musterhaus Lindenstraße')
    db.session.add(haus)
    db.session.flush()
    eg = Apartment(property_id=haus.id, name='EG links', sqm=62.5)
    og = Apartment(property_id=haus.id, name='OG rechts', sqm=58.0)
    db.session.add_all([eg, og])
    db.session.flush()
    wasser = _wasser()
    zaehler_eg = Meter(property_id=haus.id, apartment_id=eg.id, category_id=wasser.id,
                       meter_number='WZ-1', is_main_meter=False)
    zaehler_og = Meter(property_id=haus.id, apartment_id=og.id, category_id=wasser.id,
                       meter_number='WZ-1', is_main_meter=False)
    db.session.add_all([zaehler_eg, zaehler_og])
    db.session.flush()
    db.session.add(MeterReading(meter_id=zaehler_og.id, reading_date=date(2024, 12, 31),
                                value=500.0))
    db.session.commit()
    return auth_client, zaehler_eg.id, zaehler_og.id


def test_gleiche_nummer_in_zwei_wohnungen_wird_nicht_still_zugeordnet(zwei_wohnungen_gleiche_nummer):
    from nebenkostenfix.models import MeterReading
    client, eg_id, og_id = zwei_wohnungen_gleiche_nummer
    # Der Vermieter meint den Zähler im OG (dort steht der Vorjahresstand 500).
    inhalt = _csv(KOPF, 'Musterhaus Lindenstraße;WZ-1;31.12.2025;540;;nein')
    antwort = _lauf(client, 'zaehlerstaende', _lesen(client, 'zaehlerstaende', inhalt),
                    'uebernehmen')
    bericht = antwort.get_json()
    neu_am_eg = MeterReading.query.filter_by(meter_id=eg_id,
                                             reading_date=date(2025, 12, 31)).count()
    # Heute: keine Meldung, der Stand hängt still am EG-Zähler.
    assert neu_am_eg == 0, (
        'Stand für die mehrdeutige Zählernummer wurde still dem ersten Zähler '
        f'zugeordnet; Bericht: {bericht}')
    assert bericht['fehler'], bericht


@pytest.fixture
def zaehlerwechsel_gleiche_nummer(auth_client):
    from nebenkostenfix.models import Apartment, Meter, MeterReading, Property, db
    haus = Property(name='Musterhaus Lindenstraße')
    db.session.add(haus)
    db.session.flush()
    eg = Apartment(property_id=haus.id, name='EG links', sqm=62.5)
    db.session.add(eg)
    db.session.flush()
    wasser = _wasser()
    alt = Meter(property_id=haus.id, apartment_id=eg.id, category_id=wasser.id,
                meter_number='WZ-7', is_main_meter=False)
    db.session.add(alt)
    db.session.flush()
    neu = Meter(property_id=haus.id, apartment_id=eg.id, category_id=wasser.id,
                meter_number='WZ-7', is_main_meter=False, ersetzt_id=alt.id)
    db.session.add(neu)
    db.session.flush()
    db.session.add_all([
        MeterReading(meter_id=alt.id, reading_date=date(2024, 12, 31), value=100.0),
        MeterReading(meter_id=alt.id, reading_date=date(2025, 6, 30), value=160.0),
        MeterReading(meter_id=neu.id, reading_date=date(2025, 6, 30), value=0.0),
    ])
    db.session.commit()
    return auth_client, alt.id, neu.id


def test_stand_nach_dem_wechsel_geht_an_den_neuen_zaehler(zaehlerwechsel_gleiche_nummer):
    from nebenkostenfix.models import MeterReading
    client, _alt_id, neu_id = zaehlerwechsel_gleiche_nummer
    inhalt = _csv(KOPF, 'Musterhaus Lindenstraße;WZ-7;31.12.2025;55;;nein')
    antwort = _lauf(client, 'zaehlerstaende', _lesen(client, 'zaehlerstaende', inhalt),
                    'uebernehmen')
    bericht = antwort.get_json()
    # Heute: Fehler "Der Zähler wurde am 30.06.2025 durch einen neuen Zähler
    # ersetzt", obwohl der neue Zähler genau diese Nummer trägt.
    assert bericht['fehler'] == [], bericht
    assert MeterReading.query.filter_by(meter_id=neu_id,
                                        reading_date=date(2025, 12, 31)).count() == 1


# --- Nach dem Testplan: Haus mit EG und OG, Kaltwasser --------------------------

def _uebernehmen(client, *zeilen):
    gelesen = _lesen(client, 'zaehlerstaende', _csv(KOPF, *zeilen))
    return _lauf(client, 'zaehlerstaende', gelesen, 'uebernehmen')


def _staende(meter_id):
    from nebenkostenfix.models import MeterReading
    return sorted((r.reading_date, r.value, r.value_nt)
                  for r in MeterReading.query.filter_by(meter_id=meter_id).all())


def _haus_mit_eg_und_og():
    from nebenkostenfix.models import Apartment, Property, db
    haus = Property(name='Musterhaus Lindenstraße')
    db.session.add(haus)
    db.session.flush()
    eg = Apartment(property_id=haus.id, name='EG', sqm=50.0)
    og = Apartment(property_id=haus.id, name='OG', sqm=60.0)
    db.session.add_all([eg, og])
    db.session.flush()
    return haus, eg, og


def _zaehler(haus, wohnung, nummer, **mehr):
    from nebenkostenfix.models import Meter, db
    zaehler = Meter(property_id=haus.id, apartment_id=wohnung.id if wohnung else None,
                    category_id=_wasser().id, meter_number=nummer,
                    is_main_meter=wohnung is None, **mehr)
    db.session.add(zaehler)
    db.session.flush()
    return zaehler


def _stand(zaehler, tag, wert, nt=None):
    from nebenkostenfix.models import MeterReading, db
    db.session.add(MeterReading(meter_id=zaehler.id, reading_date=tag, value=wert, value_nt=nt))


@pytest.fixture
def wz100_in_eg_und_og(auth_client):
    from nebenkostenfix.models import db
    haus, eg, og = _haus_mit_eg_und_og()
    zaehler_eg = _zaehler(haus, eg, 'WZ-100')
    zaehler_og = _zaehler(haus, og, 'WZ-100')
    _stand(zaehler_eg, date(2025, 1, 1), 10.0)
    _stand(zaehler_og, date(2025, 1, 1), 10.0)
    db.session.commit()
    return auth_client, zaehler_eg.id, zaehler_og.id


def test_mehrdeutige_nummer_meldet_zeilenfehler_mit_beiden_wohnungen(wz100_in_eg_und_og):
    client, eg_id, og_id = wz100_in_eg_und_og
    zeile = 'Musterhaus Lindenstraße;WZ-100;31.12.2025;70;;nein'
    probe = _lauf(client, 'zaehlerstaende',
                  _lesen(client, 'zaehlerstaende', _csv(KOPF, zeile))).get_json()
    assert [f['zeile'] for f in probe['fehler']] == [2], probe
    meldung = probe['fehler'][0]['meldung']
    assert meldung.startswith('Zählernummer'), meldung
    assert '(EG, OG)' in meldung and 'WZ-100' in meldung, meldung

    antwort = _uebernehmen(client, zeile)
    bericht = antwort.get_json()
    assert antwort.status_code == 400 and bericht['uebernommen'] is False, bericht
    assert _staende(eg_id) == [(date(2025, 1, 1), 10.0, None)]
    assert _staende(og_id) == [(date(2025, 1, 1), 10.0, None)]


def test_hauszaehler_heisst_in_der_meldung_hauszaehler(auth_client):
    from nebenkostenfix.models import db
    haus, eg, _og = _haus_mit_eg_und_og()
    _zaehler(haus, None, 'WZ-100')
    _zaehler(haus, eg, 'wz-100')
    db.session.commit()
    bericht = _uebernehmen(auth_client, 'Musterhaus Lindenstraße;WZ-100;31.12.2025;70;;nein'
                           ).get_json()
    meldung = bericht['fehler'][0]['meldung']
    assert meldung.startswith('Zählernummer') and '(Hauszähler, EG)' in meldung, meldung


def _wechsel(nachfolger_zuerst=False, nachfolger_zweitarif=False, nummer='WZ-200'):
    """Zähler in EG, am 30.06.2025 gegen einen mit gleicher Nummer getauscht."""
    from nebenkostenfix.models import db
    haus, eg, _og = _haus_mit_eg_und_og()
    if nachfolger_zuerst:
        neu = _zaehler(haus, eg, nummer, has_dual_tariff=nachfolger_zweitarif)
        alt = _zaehler(haus, eg, nummer)
        neu.ersetzt_id = alt.id
    else:
        alt = _zaehler(haus, eg, nummer)
        neu = _zaehler(haus, eg, nummer, ersetzt_id=alt.id,
                       has_dual_tariff=nachfolger_zweitarif)
    _stand(alt, date(2025, 1, 1), 100.0)
    _stand(alt, date(2025, 6, 30), 150.0)
    _stand(neu, date(2025, 6, 30), 0.0, 0.0 if nachfolger_zweitarif else None)
    db.session.commit()
    assert (neu.id < alt.id) is nachfolger_zuerst
    return alt.id, neu.id


@pytest.mark.parametrize('nachfolger_zuerst', [False, True])
def test_wechsel_mit_gleicher_nummer_ordnet_nach_dem_datum_zu(auth_client, nachfolger_zuerst):
    alt_id, neu_id = _wechsel(nachfolger_zuerst)
    antwort = _uebernehmen(auth_client,
                           'Musterhaus Lindenstraße;WZ-200;31.12.2025;80;;nein',
                           'Musterhaus Lindenstraße;WZ-200;15.03.2025;120;;ja')
    bericht = antwort.get_json()
    assert antwort.status_code == 200 and bericht['fehler'] == [], bericht
    assert _staende(neu_id) == [(date(2025, 6, 30), 0.0, None),
                                (date(2025, 12, 31), 80.0, None)]
    assert _staende(alt_id) == [(date(2025, 1, 1), 100.0, None),
                                (date(2025, 3, 15), 120.0, None),
                                (date(2025, 6, 30), 150.0, None)]


@pytest.mark.parametrize('nachfolger_zuerst', [False, True])
def test_stand_am_wechseltag_ist_mehrdeutig(auth_client, nachfolger_zuerst):
    alt_id, neu_id = _wechsel(nachfolger_zuerst)
    antwort = _uebernehmen(auth_client, 'Musterhaus Lindenstraße;WZ-200;30.06.2025;150;;nein')
    bericht = antwort.get_json()
    assert antwort.status_code == 400, bericht
    assert [f['zeile'] for f in bericht['fehler']] == [2]
    meldung = bericht['fehler'][0]['meldung']
    assert meldung.startswith('Zählernummer') and '(EG)' in meldung, meldung
    assert len(_staende(alt_id)) == 2 and len(_staende(neu_id)) == 1


def test_doppelter_tag_gilt_fuer_den_gewaehlten_zaehler(auth_client):
    _alt_id, neu_id = _wechsel()
    zeile = 'Musterhaus Lindenstraße;WZ-200;31.12.2025;80;;nein'
    assert _uebernehmen(auth_client, zeile).status_code == 200
    antwort = _uebernehmen(auth_client, zeile)
    assert antwort.status_code == 400
    assert antwort.get_json()['fehler'] == [
        {'zeile': 2, 'meldung': 'Ablesedatum: für 31.12.2025 gibt es schon einen Stand.'}]
    assert _staende(neu_id)[-1] == (date(2025, 12, 31), 80.0, None)


def test_nt_pruefung_gilt_fuer_den_gewaehlten_zaehler(auth_client):
    """Alter Eintarifzähler SZ-300, Zweitarif-Nachfolger mit gleicher Nummer."""
    alt_id, neu_id = _wechsel(nachfolger_zweitarif=True, nummer='SZ-300')
    antwort = _uebernehmen(auth_client, 'Musterhaus Lindenstraße;SZ-300;31.12.2025;900;400;nein')
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert _staende(neu_id)[-1] == (date(2025, 12, 31), 900.0, 400.0)

    fehler = _uebernehmen(auth_client,
                          'Musterhaus Lindenstraße;SZ-300;15.03.2025;120;60;ja',
                          'Musterhaus Lindenstraße;SZ-300;01.10.2025;500;;nein').get_json()
    assert {f['zeile']: f['meldung'] for f in fehler['fehler']} == {
        2: 'Stand Niedertarif: der Zähler hat nur einen Tarif.',
        3: 'Stand Niedertarif: der Zähler hat zwei Tarife, der NT-Stand fehlt.',
    }
    assert len(_staende(alt_id)) == 2


def test_negativer_stand_und_zukunft_kommen_vor_der_auswahl(wz100_in_eg_und_og):
    client = wz100_in_eg_und_og[0]
    bericht = _uebernehmen(client,
                           'Musterhaus Lindenstraße;WZ-100;31.12.2025;-5;;nein',
                           'Musterhaus Lindenstraße;WZ-100;31.12.2099;70;;nein').get_json()
    meldungen = {f['zeile']: f['meldung'] for f in bericht['fehler']}
    assert meldungen[2].startswith('Stand:') and 'negativ' in meldungen[2], meldungen
    assert meldungen[3].startswith('Ablesedatum:') and 'Zukunft' in meldungen[3], meldungen


# --- Gegenproben: was bisher galt, gilt weiter -----------------------------------

def test_eindeutige_nummer_wie_bisher(auth_client):
    from nebenkostenfix.models import db
    haus, eg, og = _haus_mit_eg_und_og()
    zaehler_eg = _zaehler(haus, eg, 'WZ-101')
    _zaehler(haus, og, 'WZ-102')
    db.session.commit()
    antwort = _uebernehmen(auth_client, 'Musterhaus Lindenstraße;wz-101;31.12.2025;70;;nein')
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    assert _staende(zaehler_eg.id) == [(date(2025, 12, 31), 70.0, None)]


def test_unbekannte_nummer_wie_bisher(wz100_in_eg_und_og):
    client = wz100_in_eg_und_og[0]
    bericht = _uebernehmen(client, 'Musterhaus Lindenstraße;WZ-999;31.12.2025;70;;nein').get_json()
    assert bericht['fehler'] == [{
        'zeile': 2,
        'meldung': 'Zählernummer: „WZ-999“ gibt es in „Musterhaus Lindenstraße“ nicht.'}]


def test_einzelner_zaehler_nach_dem_ausbau_wie_bisher(auth_client):
    from nebenkostenfix.models import db
    haus, eg, _og = _haus_mit_eg_und_og()
    alt = _zaehler(haus, eg, 'WZ-300')
    neu = _zaehler(haus, eg, 'WZ-301', ersetzt_id=alt.id)
    _stand(alt, date(2025, 1, 1), 100.0)
    _stand(alt, date(2025, 6, 30), 150.0)
    _stand(neu, date(2025, 6, 30), 0.0)
    db.session.commit()
    bericht = _uebernehmen(auth_client, 'Musterhaus Lindenstraße;WZ-300;31.12.2025;80;;nein'
                           ).get_json()
    assert bericht['fehler'] == [{
        'zeile': 2,
        'meldung': 'Ablesedatum: Der Zähler wurde am 30.06.2025 durch einen neuen Zähler '
                   'ersetzt. Stände danach gehören an den neuen Zähler.'}]
    assert len(_staende(alt.id)) == 2 and len(_staende(neu.id)) == 1


def test_mehrere_treffer_ohne_passenden_nimmt_die_absage_des_ersten(auth_client):
    """Beide Zähler mit WZ-400 sind ausgebaut: es bleibt die Kettenabsage des ersten."""
    from nebenkostenfix.models import db
    haus, eg, og = _haus_mit_eg_und_og()
    for wohnung, neue_nummer in ((eg, 'WZ-401'), (og, 'WZ-402')):
        alt = _zaehler(haus, wohnung, 'WZ-400')
        neu = _zaehler(haus, wohnung, neue_nummer, ersetzt_id=alt.id)
        _stand(alt, date(2025, 1, 1), 100.0)
        _stand(alt, date(2025, 3, 31) if wohnung is eg else date(2025, 6, 30), 150.0)
        _stand(neu, date(2025, 3, 31) if wohnung is eg else date(2025, 6, 30), 0.0)
    db.session.commit()
    bericht = _uebernehmen(auth_client, 'Musterhaus Lindenstraße;WZ-400;31.12.2025;80;;nein'
                           ).get_json()
    assert bericht['fehler'] == [{
        'zeile': 2,
        'meldung': 'Ablesedatum: Der Zähler wurde am 31.03.2025 durch einen neuen Zähler '
                   'ersetzt. Stände danach gehören an den neuen Zähler.'}]
