"""#64: ``GET /api/payments`` nennt die Abrechnung, zu der eine
Nebenkostenzahlung gehört.

Eine Nachzahlung oder Erstattung lässt sich beim Anlegen einer Abrechnung
zuordnen (``billing_report_id``). Die Liste gab das Feld bisher nicht heraus;
ein Programm wie ein MCP-Server konnte deshalb nicht sagen, ob eine Abrechnung
schon beglichen ist. Alle Werte sind erfunden.
"""

from __future__ import annotations

from datetime import date as D

from nebenkostenfix.frist import frist_ende
from nebenkostenfix.models import Payment, TenantBillingReport, db
from tests import billing_factories as f


def _bestand():
    haus = f.house('Haus H')
    mieter = f.tenant(f.apt(haus, 'EG', 50), 'Mieter A', D(2024, 1, 1))
    bericht = TenantBillingReport(tenant_id=mieter.id, start_date=D(2024, 1, 1),
                                  end_date=D(2024, 12, 31), frist_ende=frist_ende(D(2024, 12, 31)))
    db.session.add(bericht)
    db.session.flush()
    db.session.add_all([
        Payment(tenant_id=mieter.id, billing_report_id=bericht.id, amount=120,
                payment_date=D(2025, 3, 1), type='Nebenkostenzahlung'),
        Payment(tenant_id=mieter.id, amount=80, payment_date=D(2025, 2, 1),
                type='Nebenkostenvorauszahlung'),
    ])
    db.session.commit()
    return bericht.id


def test_die_liste_nennt_die_abrechnung_der_zahlung(auth_client, app_ctx):
    bericht_id = _bestand()
    zahlungen = {z['type']: z for z in auth_client.get('/api/payments').get_json()}
    assert zahlungen['Nebenkostenzahlung']['billing_report_id'] == bericht_id
    assert zahlungen['Nebenkostenvorauszahlung']['billing_report_id'] is None


def test_eine_zugeordnete_zahlung_aus_dem_formular_kommt_mit_id_zurueck(auth_client, app_ctx):
    bericht_id = _bestand()
    mieter_id = db.session.get(TenantBillingReport, bericht_id).tenant_id
    antwort = auth_client.post('/api/payments', data={
        'tenant_id': mieter_id, 'amount': '35,50', 'payment_date': '2025-04-02',
        'type': 'Nebenkostenzahlung', 'billing_report_id': bericht_id})
    assert antwort.status_code in (200, 201), antwort.get_json()
    neu = [z for z in auth_client.get('/api/payments').get_json() if z['payment_date'] == '2025-04-02']
    assert [z['billing_report_id'] for z in neu] == [bericht_id]
