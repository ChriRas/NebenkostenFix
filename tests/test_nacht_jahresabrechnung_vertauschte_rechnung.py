"""„Jahr abrechnen“ mit einer gespeicherten Rechnung, deren Ende vor dem Beginn liegt.

Neue Rechnungen dieser Art weist die Anwendung ab, im Bestand können ältere
stehen. Ein solcher Zeitraum hat null Tage; der Stand des Jahres teilte durch
sie und brach ab. Jetzt zählt die Rechnung dort so wenig mit wie in der
Abrechnung, und der Prüfstand nennt sie an erster Stelle. Geändert wird nichts.

Dazu die Kachel für doppelte Rechnungen: Was zu tun ist, steht in der
Oberfläche unter „Was tun“.

Alle Werte sind erfunden. Die vertauschten Rechnungen kommen direkt in die
Datenbank, weil die API sie ablehnt.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date

import pytest

from nebenkostenfix import heizung
from nebenkostenfix.models import CostInvoice, Heizungsanlage, db
from tests import billing_factories as f
from tests.test_vorpruefung_vertauschte_rechnung import _js

BEGINN, ENDE = date(2025, 1, 1), date(2025, 12, 31)
MUELL = 'Straßenreinigung und Müllbeseitigung'
ART = 'ende_vor_beginn'


@pytest.fixture
def haus(auth_client):
    """Haus mit Wohnung, Mieter und einer richtigen Rechnung für 2025."""
    haus = f.house('Testhaus Nachtweg')
    haus.abrechnungsjahr_beginn = '01-01'
    wohnung = f.apt(haus, 'W1', 50)
    f.tenant(wohnung, 'Mieter Eins', BEGINN)
    f.invoice(haus, f.category('Grundsteuer'), 600, BEGINN, ENDE, invoice_number='GUT-1')
    return haus


def _stand(client, haus, jahr=2025):
    antwort = client.get(f'/api/jahresabrechnung?property_id={haus.id}&jahr={jahr}')
    assert antwort.status_code == 200, (
        f'Stand {jahr} bricht ab: {antwort.status_code} {antwort.get_data(as_text=True)}')
    return antwort.get_json()


def _kostenart(stand, name):
    return next(k for k in stand['kostenarten'] if k['name'] == name)


def _vertauscht(stand):
    return [b for b in stand['pruefstand'] if b['art'] == ART]


# --- Der Stand bricht nicht mehr ab ---------------------------------------

def test_stand_des_jahres_zaehlt_die_vertauschte_rechnung_nicht_mit(auth_client, haus):
    f.invoice(haus, f.category(MUELL), 1200, ENDE, BEGINN, invoice_number='ALT-7')

    stand = _stand(auth_client, haus)

    assert _kostenart(stand, 'Grundsteuer')['summe'] == 600
    muell = _kostenart(stand, MUELL)
    assert (muell['anzahl'], muell['summe'], muell['zustand']) == (0, 0, 'offen')


def test_folgejahr_hat_aus_ihr_keine_vorjahressumme(auth_client, haus):
    f.invoice(haus, f.category(MUELL), 1200, ENDE, BEGINN, invoice_number='ALT-7')

    stand = _stand(auth_client, haus, 2026)

    muell = _kostenart(stand, MUELL)
    assert (muell['summe_vorjahr'], muell['zustand']) == (None, 'offen')
    assert _kostenart(stand, 'Grundsteuer')['summe_vorjahr'] == 600


def test_neben_einer_gueltigen_derselben_kostenart_zaehlt_nur_die_gueltige(auth_client, haus):
    f.invoice(haus, f.category('Grundsteuer'), 1200, ENDE, BEGINN, invoice_number='ALT-7')

    grundsteuer = _kostenart(_stand(auth_client, haus), 'Grundsteuer')

    assert (grundsteuer['anzahl'], grundsteuer['summe']) == (1, 600)


# --- Der Befund im Prüfstand ----------------------------------------------

def test_pruefstand_nennt_die_rechnung_zuerst_und_fuehrt_zu_ihr(auth_client, haus):
    rechnung_id = f.invoice(haus, f.category(MUELL), 1200, ENDE, BEGINN,
                            invoice_number='ALT-7').id

    stand = _stand(auth_client, haus)

    assert len(_vertauscht(stand)) == 1, stand['pruefstand']
    befund = stand['pruefstand'][0]
    assert befund['art'] == ART, 'nur drei Meldungen sind offen zu sehen, sie gehört nach vorn'
    for angabe in (MUELL, 'ALT-7', '1.200,00 €', '31.12.2025', '01.01.2025',
                   'in keiner Abrechnung'):
        assert angabe in befund['text'], f'{angabe} fehlt: {befund["text"]}'
    assert befund['tun'] == 'Berichtigen Sie den Zeitraum in der Rechnung.'
    assert befund['ziel'] == {'aktion': 'rechnung', 'id': rechnung_id}
    # Kein zweiter Befund zu ihr; die gültige ohne Beleg wird weiter gemeldet.
    assert [b['art'] for b in stand['pruefstand'] if b['ziel']['id'] == rechnung_id
            and b['ziel']['aktion'] == 'rechnung'] == [ART]
    assert 'ohne_beleg' in [b['art'] for b in stand['pruefstand']]


@pytest.mark.parametrize('nummer', [None, '', '  '])
def test_ein_tag_genuegt_und_ohne_nummer_steht_kein_none(auth_client, haus, nummer):
    f.invoice(haus, f.category('Grundsteuer'), 80, date(2025, 3, 2), date(2025, 3, 1),
              invoice_number=nummer)

    befunde = _vertauscht(_stand(auth_client, haus))

    assert len(befunde) == 1
    text = befunde[0]['text']
    assert '02.03.2025' in text and '01.03.2025' in text and '80,00 €' in text
    assert 'None' not in text and 'Nr.' not in text


def test_jede_des_hauses_steht_dabei_sortiert_nach_beginn_und_kennung(auth_client, haus):
    """Welches Jahr gemeint war, weiß niemand: genannt wird jede des Hauses."""
    art = f.category('Grundsteuer')
    wechsel = f.invoice(haus, art, 70, date(2026, 1, 15), date(2025, 12, 20)).id
    alt = f.invoice(haus, art, 50, date(2023, 12, 31), date(2023, 1, 1)).id
    zweite = f.invoice(haus, art, 60, date(2023, 12, 31), date(2023, 1, 1),
                       apartment=haus.apartments[0]).id
    fremd = f.invoice(f.house('Anderes Testhaus'), art, 1200, ENDE, BEGINN).id

    stand = _stand(auth_client, haus)

    kennungen = [b['ziel']['id'] for b in _vertauscht(stand)]
    assert kennungen == [alt, zweite, wechsel]
    assert fremd not in kennungen
    assert [b['art'] for b in stand['pruefstand'][:3]] == [ART] * 3


def test_vertauschte_heizrechnung_loest_keine_schaetzquote_aus(auth_client, haus):
    """Gegenprobe im selben Test: mit richtigem Zeitraum meldet sich die Quote."""
    anlage = Heizungsanlage(property_id=haus.id, name='Kessel', versorgt=heizung.HEIZUNG,
                            verbrauchsanteil_prozent=heizung.ANTEIL_VORGABE)
    db.session.add(anlage)
    db.session.commit()
    # W1 hat nur einen Stand, W2 ist gemessen: die Hälfte der Fläche fehlt.
    for nummer, wohnung, staende in (
            ('H-1', haus.apartments[0], ((BEGINN, 0),)),
            ('H-2', f.apt(haus, 'W2', 50), ((BEGINN, 0), (date(2026, 1, 1), 300)))):
        zaehler = f.meter(haus, f.category('Heizung'), nummer, is_main=False, apartment=wohnung)
        zaehler.heizungsanlage_id = anlage.id
        for tag, wert in staende:
            f.reading(zaehler, tag, wert)
    rechnung = f.invoice(haus, f.category('Heizung'), 1000, ENDE, BEGINN, invoice_number='GAS-1')
    rechnung.heizungsanlage_id, rechnung.heizkostenart = anlage.id, 'brennstoff'
    db.session.commit()

    arten = [b['art'] for b in _stand(auth_client, haus)['pruefstand']]
    assert ART in arten and 'schaetzquote' not in arten

    rechnung.start_date, rechnung.end_date = BEGINN, ENDE
    db.session.commit()
    arten = [b['art'] for b in _stand(auth_client, haus)['pruefstand']]
    assert ART not in arten and 'schaetzquote' in arten


def test_die_rechnung_selbst_bleibt_unveraendert(auth_client, haus):
    rechnung_id = f.invoice(haus, f.category(MUELL), 1200, ENDE, BEGINN,
                            invoice_number='ALT-7').id

    _stand(auth_client, haus)

    db.session.expire_all()
    rechnung = db.session.get(CostInvoice, rechnung_id)
    assert (rechnung.start_date, rechnung.end_date, rechnung.amount,
            rechnung.invoice_number) == (ENDE, BEGINN, 1200, 'ALT-7')


# --- Gegenproben: ohne solche Rechnung bleibt alles wie bisher -------------

def test_ohne_vertauschte_rechnung_kein_befund(auth_client, haus):
    stand = _stand(auth_client, haus)

    assert _vertauscht(stand) == []
    assert _kostenart(stand, 'Grundsteuer')['summe'] == 600


def test_beginn_gleich_ende_zaehlt_mit_vollem_betrag(auth_client, haus):
    f.invoice(haus, f.category(MUELL), 90, date(2025, 3, 1), date(2025, 3, 1))

    stand = _stand(auth_client, haus)

    muell = _kostenart(stand, MUELL)
    assert (muell['anzahl'], muell['summe']) == (1, 90)
    assert _vertauscht(stand) == []


def test_rechnung_ueber_den_jahreswechsel_behaelt_tagesanteil_und_befund(auth_client, haus):
    rechnung_id = f.invoice(haus, f.category(MUELL), 365, date(2024, 7, 1), date(2025, 6, 30)).id

    stand = _stand(auth_client, haus)

    # 01.07.2024 bis 30.06.2025 sind 365 Tage, 181 davon in 2025.
    muell = _kostenart(stand, MUELL)
    assert (muell['summe'], muell['summe_vorjahr']) == (181, 184)
    ausserhalb = [b for b in stand['pruefstand'] if b['art'] == 'ausserhalb']
    assert [b['ziel']['id'] for b in ausserhalb] == [rechnung_id]
    assert _vertauscht(stand) == []


# --- Kachel für doppelte Rechnungen ---------------------------------------

@pytest.mark.skipif(shutil.which('node') is None, reason='node fehlt')
def test_loeschen_der_doppelten_rechnung_steht_unter_was_tun(auth_client, haus):
    f.invoice(haus, f.category('Grundsteuer'), 600, BEGINN, ENDE, invoice_number='GUT-1')
    antwort = auth_client.post('/api/billing/preflight', json={
        'tenant_id': haus.apartments[0].tenants[0].id,
        'start_date': BEGINN.isoformat(), 'end_date': ENDE.isoformat()})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    meldungen = [k['message'] for k in antwort.get_json()['checks']
                 if k['meter_type'] == 'Doppelte Rechnung']
    assert len(meldungen) == 1

    code = ''.join(_js(n) for n in (
        'escapeHtml', 'warnungenBuendeln', 'hinweiseKappen', 'warnungenHtml'))
    lauf = subprocess.run(
        ['node', '-e', code + f'console.log(warnungenHtml({json.dumps(meldungen)}));'],
        capture_output=True, text=True, timeout=30, check=False)
    assert lauf.returncode == 0, lauf.stderr

    kurz, _, tun = lauf.stdout.partition('<strong>Was tun:</strong>')
    assert tun.strip().startswith('Löschen Sie die überzählige'), lauf.stdout
    assert '<details>' not in lauf.stdout, 'nichts davon gehört unter „Mehr“'
    assert kurz.count('GUT-1') == 2 and 'mehrfach' in kurz
