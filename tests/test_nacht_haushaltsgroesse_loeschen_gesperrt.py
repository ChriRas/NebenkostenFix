"""Haushaltsgröße und Soll-Beträge eines gesperrten Mietverhältnisses löschen.

Ein gelöschter Mieter mit Aufbewahrungspflicht bleibt bis ``gesperrt_bis``
gesperrt gespeichert (NK-153, D-89, R-DSGVO-02). Seine Haushaltsgrößen bleiben
dabei bewusst stehen: Sie tragen den Personenschlüssel der Mitmieter
(``mieter_daten.loeschen``). ``DELETE /api/haushaltsgroessen/<id>`` fragte die
Sperre nicht ab. Danach zählte der Haushalt nur noch als eine Person, und der
Anteil der Nachbarin an 1.200,00 € stieg von 300,00 € auf 600,00 €. Dieselbe
Lücke hatten ``DELETE /api/vorauszahlung_soll/<id>`` und
``DELETE /api/kaltmiete_soll/<id>``.

Erwartet: 409 mit Sperrdatum, der Eintrag bleibt. Alle Daten erfunden.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from nebenkostenfix.models import (
    Haushaltsgroesse,
    KaltmieteSoll,
    Tenant,
    VorauszahlungSoll,
    db,
)
from tests import billing_factories as f

SPERRE = date(2034, 12, 31)

#: Je Route: das Modell, der Satz nach dem Sperrdatum und die Erfolgsmeldung.
ROUTEN = {
    'haushaltsgroessen': (
        Haushaltsgroesse, 'Seine Haushaltsgrößen lassen sich deshalb nicht löschen.',
        'Haushaltsgröße gelöscht'),
    'vorauszahlung_soll': (
        VorauszahlungSoll, 'Sein Vorauszahlungs-Soll lässt sich deshalb nicht löschen.',
        'Soll gelöscht'),
    'kaltmiete_soll': (
        KaltmieteSoll, 'Seine Kaltmiete lässt sich deshalb nicht löschen.',
        'Soll gelöscht'),
}


def _eintraege(mieter, personen, vorauszahlung, kaltmiete):
    """Je Tabelle ein Eintrag ab 01.01.2024; die Kennungen je Route."""
    beginn = date(2024, 1, 1)
    haushalt = f.haushalt(mieter, beginn, personen)
    voraus = VorauszahlungSoll(tenant_id=mieter.id, gueltig_ab=beginn,
                               betrag=Decimal(vorauszahlung))
    kalt = KaltmieteSoll(tenant_id=mieter.id, gueltig_ab=beginn,
                         betrag=Decimal(kaltmiete), indexmiete=False)
    db.session.add_all([voraus, kalt])
    db.session.commit()
    return {'haushaltsgroessen': haushalt.id, 'vorauszahlung_soll': voraus.id,
            'kaltmiete_soll': kalt.id}


@pytest.fixture
def haus(auth_client):
    """Müll 1.200,00 € nach Personen: Mieter Eins (3, gesperrt), Mieterin Zwei (1)."""
    immobilie = f.house('Testhaus Nachtweg')
    eins = f.tenant(f.apt(immobilie, 'W1', 50), 'Mieter Eins',
                    date(2024, 1, 1), date(2024, 12, 31))
    zwei = f.tenant(f.apt(immobilie, 'W2', 45), 'Mieterin Zwei', date(2024, 1, 1))
    muell = f.category('Müllabfuhr')
    f.profile(eins, muell, 'personen')
    f.profile(zwei, muell, 'personen')
    f.invoice(immobilie, muell, 1200.00)
    f.payment(eins, 80.00, date(2024, 2, 1))
    daten = {'eins': eins.id, 'zwei': zwei.id,
             'ids_eins': _eintraege(eins, 3, '80.00', '500.00'),
             'ids_zwei': _eintraege(zwei, 1, '90.00', '450.00')}

    # Gelöscht über die App; die Zahlung aus 2024 hält ihn bis Ende 2034 fest.
    assert auth_client.delete(f'/api/tenants/{eins.id}').status_code == 200
    db.session.expire_all()
    assert db.session.get(Tenant, daten['eins']).gesperrt_bis == SPERRE
    return daten


def _stand(mieter_id):
    """Alle Einträge des Mieters in den drei Tabellen, frisch aus der DB."""
    db.session.expire_all()
    return {
        'haushaltsgroessen': [
            (h.id, h.gueltig_ab, h.personenanzahl)
            for h in Haushaltsgroesse.query.filter_by(tenant_id=mieter_id)],
        'vorauszahlung_soll': [
            (s.id, s.gueltig_ab, s.betrag)
            for s in VorauszahlungSoll.query.filter_by(tenant_id=mieter_id)],
        'kaltmiete_soll': [
            (s.id, s.gueltig_ab, s.betrag, s.indexmiete)
            for s in KaltmieteSoll.query.filter_by(tenant_id=mieter_id)],
    }


def _muellanteil(client, mieter_id):
    antwort = client.post('/api/billing/generate', json={
        'tenant_id': mieter_id, 'start_date': '2024-01-01', 'end_date': '2024-12-31'})
    assert antwort.status_code == 200, antwort.get_data(as_text=True)
    zeile, = antwort.get_json()['line_items']
    assert zeile['billing_type'] == 'personen'
    return Decimal(str(zeile['tenant_cost']))


def test_anteil_der_nachbarin_bleibt_nach_dem_loeschversuch(auth_client, haus):
    """1.200,00 € auf 3 + 1 Personen: 300,00 €, nicht 600,00 € bei 1 + 1."""
    assert _muellanteil(auth_client, haus['zwei']) == Decimal('300.00')

    antwort = auth_client.delete(
        f"/api/haushaltsgroessen/{haus['ids_eins']['haushaltsgroessen']}")

    db.session.expire_all()
    assert _muellanteil(auth_client, haus['zwei']) == Decimal('300.00')
    assert antwort.status_code == 409


@pytest.mark.parametrize('route', ROUTEN)
def test_absage_nennt_sperrdatum_und_der_eintrag_bleibt(auth_client, haus, route):
    vorher = _stand(haus['eins'])
    assert len(vorher[route]) == 1

    antwort = auth_client.delete(f"/api/{route}/{haus['ids_eins'][route]}")

    assert _stand(haus['eins']) == vorher
    assert antwort.status_code == 409, antwort.get_data(as_text=True)
    text = antwort.get_json()['error']
    assert '31.12.2034' in text
    assert text.endswith(ROUTEN[route][1])
    # R-DSGVO-02: der gesperrte Mieter erscheint nirgends mit Namen.
    assert 'Mieter Eins' not in text
    assert db.session.get(Tenant, haus['eins']).gesperrt_bis == SPERRE


# --- Gegenproben -------------------------------------------------------------


@pytest.mark.parametrize('route', ROUTEN)
def test_gegenprobe_aktive_mieterin_loescht_wie_bisher(auth_client, haus, route):
    vorher_eins = _stand(haus['eins'])

    antwort = auth_client.delete(f"/api/{route}/{haus['ids_zwei'][route]}")

    assert antwort.status_code == 200, antwort.get_json()
    assert antwort.get_json() == {'message': ROUTEN[route][2]}
    assert _stand(haus['zwei'])[route] == []
    assert _stand(haus['eins']) == vorher_eins


@pytest.mark.parametrize('route', ROUTEN)
def test_gegenprobe_unbekannte_kennung_und_ohne_anmeldung(
        auth_client, anon_client, haus, route):
    modell = ROUTEN[route][0]
    unbekannt = max(haus['ids_eins'][route], haus['ids_zwei'][route]) + 1

    assert auth_client.delete(f'/api/{route}/{unbekannt}').status_code == 404
    assert anon_client.delete(
        f"/api/{route}/{haus['ids_eins'][route]}").status_code == 401
    assert modell.query.count() == 2
