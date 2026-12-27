"""Die Vorprüfung nennt gespeicherte Rechnungen, deren Ende vor dem Beginn liegt.

Neue Rechnungen dieser Art weist die Anwendung ab. Schon gespeicherte bleiben
im Bestand, zählen in keiner Abrechnung mit und fehlten dort ohne Hinweis.
Die Vorprüfung zeigt sie als Warnkachel: alle des Hauses, in dem der Mieter
wohnt, keine anderer Häuser. Geändert wird nichts.

Alle Werte sind erfunden.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

import billing_factories as f
from nebenkostenfix.models import CostInvoice, db

APP_JS = Path(__file__).resolve().parents[1] / 'static' / 'app.js'
BEGINN, ENDE = date(2025, 1, 1), date(2025, 12, 31)
GRUND = 'Ende vor Beginn'


@pytest.fixture
def haus(auth_client):
    """Haus mit Wohnung, Mieter und einer richtigen Rechnung für 2025."""
    haus = f.house('Testhaus Kachelweg')
    wohnung = f.apt(haus, 'W1', 50)
    mieter = f.tenant(wohnung, 'Mieter Eins', BEGINN)
    grundsteuer = f.category('Grundsteuer')
    f.invoice(haus, grundsteuer, 600, BEGINN, ENDE, invoice_number='GUT-1')
    return {'haus': haus, 'wohnung': wohnung, 'mieter_id': mieter.id,
            'grundsteuer': grundsteuer}


def _vorpruefung(client, haus):
    antwort = client.post('/api/billing/preflight', json={
        'tenant_id': haus['mieter_id'], 'start_date': BEGINN.isoformat(),
        'end_date': ENDE.isoformat()})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    return antwort.get_json()


def _kacheln(ergebnis):
    return [k for k in ergebnis['checks'] if k['meter_type'] == GRUND]


def _kachel(client, haus):
    kacheln = _kacheln(_vorpruefung(client, haus))
    assert len(kacheln) == 1, f'genau eine Kachel erwartet, bekommen: {kacheln}'
    return kacheln[0]


# --- Befund ---------------------------------------------------------------

def test_vertauschte_rechnung_steht_mit_allen_angaben_in_der_vorpruefung(auth_client, haus):
    muell = f.category('Straßenreinigung und Müllbeseitigung')
    rechnung_id = f.invoice(haus['haus'], muell, 1200, ENDE, BEGINN, invoice_number='ALT-7').id

    ergebnis = _vorpruefung(auth_client, haus)

    kacheln = _kacheln(ergebnis)
    assert len(kacheln) == 1, f'die vertauschte Rechnung fehlt still: {ergebnis["checks"]}'
    kachel = kacheln[0]
    assert (kachel['category'], kachel['status'], kachel['blocking']) == (
        'Rechnung', 'warning', False)
    assert kachel['meter_id'] is None, 'nur ohne Zähler steht sie unter den Hinweisen'
    for angabe in ('Straßenreinigung und Müllbeseitigung', 'ALT-7', '31.12.2025',
                   '01.01.2025', '1.200,00 €'):
        assert angabe in kachel['message'], f'{angabe} fehlt: {kachel["message"]}'
    assert 'in keiner Abrechnung' in kachel['message']
    assert 'Berichtigen Sie' in kachel['message']
    assert 'GUT-1' not in kachel['message']
    assert ergebnis['overall'] == 'warning'

    # Nur gemeldet, nichts berichtigt.
    db.session.expire_all()
    rechnung = db.session.get(CostInvoice, rechnung_id)
    assert (rechnung.start_date, rechnung.end_date) == (ENDE, BEGINN)


def test_vertauschte_rechnung_zaehlt_wirklich_nicht_mit(auth_client, haus):
    """Belegt den Satz der Kachel: Die Abrechnung ist mit ihr dieselbe wie ohne."""
    auftrag = {'tenant_id': haus['mieter_id'], 'start_date': BEGINN.isoformat(),
               'end_date': ENDE.isoformat()}
    ohne = auth_client.post('/api/billing/generate', json=auftrag).get_json()
    f.invoice(haus['haus'], f.category('Straßenreinigung und Müllbeseitigung'), 1200,
              ENDE, BEGINN)

    mit = auth_client.post('/api/billing/generate', json=auftrag).get_json()

    assert ohne['total_amount'] == 600
    assert (mit['total_amount'], len(mit['line_items'])) == (
        ohne['total_amount'], len(ohne['line_items']))


def test_ein_tag_genuegt_und_ohne_nummer_steht_kein_none(auth_client, haus):
    f.invoice(haus['haus'], haus['grundsteuer'], 80, date(2025, 3, 2), date(2025, 3, 1),
              invoice_number=None)

    text = _kachel(auth_client, haus)['message']

    assert '02.03.2025' in text and '01.03.2025' in text
    assert 'None' not in text and 'Nr.' not in text


def test_rechnung_aus_einem_anderen_jahr_und_einer_anderen_wohnung_steht_dabei(
        auth_client, haus):
    """Welches Jahr gemeint war, weiß niemand: genannt wird jede des Hauses."""
    andere = f.apt(haus['haus'], 'W2', 40)
    f.invoice(haus['haus'], haus['grundsteuer'], 50, date(2023, 12, 31), date(2023, 1, 1),
              invoice_number='JAHR-23')
    f.invoice(haus['haus'], haus['grundsteuer'], 70, ENDE, BEGINN, apartment=andere,
              invoice_number='WHG-2')

    text = _kachel(auth_client, haus)['message']

    assert 'JAHR-23' in text and 'WHG-2' in text


@pytest.mark.parametrize('anzahl, rest', [(5, None), (6, 'und 1 weitere'), (8, 'und 3 weitere')])
def test_lange_liste_wird_gekuerzt(auth_client, haus, anzahl, rest):
    for nummer in range(1, anzahl + 1):
        f.invoice(haus['haus'], haus['grundsteuer'], 10, date(2025, 6, nummer + 1),
                  date(2025, 6, nummer), invoice_number=f'ALT-{nummer}')

    text = _kachel(auth_client, haus)['message']

    assert re.findall(r'ALT-\d', text) == [f'ALT-{n}' for n in range(1, 6)]
    assert f'{anzahl} Rechnungen' in text
    if rest:
        assert rest in text
    else:
        assert 'weitere' not in text


# --- Gegenproben ----------------------------------------------------------

def test_ohne_befund_keine_kachel(auth_client, haus):
    assert _kacheln(_vorpruefung(auth_client, haus)) == []


def test_beginn_und_ende_am_selben_tag_ist_kein_befund(auth_client, haus):
    f.invoice(haus['haus'], haus['grundsteuer'], 90, date(2025, 3, 1), date(2025, 3, 1))

    assert _kacheln(_vorpruefung(auth_client, haus)) == []


def test_rechnung_eines_anderen_hauses_wird_nicht_genannt(auth_client, haus):
    f.invoice(f.house('Anderes Testhaus'), haus['grundsteuer'], 1200, ENDE, BEGINN,
              invoice_number='FREMD-1')

    assert _kacheln(_vorpruefung(auth_client, haus)) == []


# --- Oberfläche -----------------------------------------------------------

def _js(name: str) -> str:
    treffer = re.search(rf'^function {name}\([\s\S]*?\n\}}', APP_JS.read_text(encoding='utf-8'),
                        re.M)
    assert treffer, f'{name} nicht in static/app.js gefunden'
    return treffer.group(0) + '\n'


@pytest.mark.skipif(shutil.which('node') is None, reason='node fehlt')
def test_oberflaeche_zeigt_die_kachel_maskiert(auth_client, haus):
    f.invoice(haus['haus'], haus['grundsteuer'], 1200, ENDE, BEGINN,
              invoice_number='<b>ALT</b>')
    kachel = _kachel(auth_client, haus)

    # Derselbe Weg wie in der Vorschau: Kacheln ohne Zähler gehen als Text an warnungenHtml.
    assert "c.meter_id == null && c.message" in APP_JS.read_text(encoding='utf-8')
    code = ''.join(_js(n) for n in (
        'escapeHtml', 'warnungenBuendeln', 'hinweiseKappen', 'warnungenHtml'))
    lauf = subprocess.run(
        ['node', '-e', code + f'console.log(warnungenHtml({json.dumps([kachel["message"]])}));'],
        capture_output=True, text=True, timeout=30, check=False)
    assert lauf.returncode == 0, lauf.stderr

    sichtbar = lauf.stdout.split('<details>')[0]
    assert '&lt;b&gt;ALT&lt;/b&gt;' in sichtbar and '<b>' not in lauf.stdout
    assert '31.12.2025' in sichtbar and '1.200,00' in sichtbar
    assert '<strong>Was tun:</strong> Berichtigen Sie' in sichtbar
