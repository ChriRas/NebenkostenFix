"""Nachberechnung zu einer Abrechnung unter Vorbehalt.

Fehlt bei der Festsetzung fuer eine Kostenart noch eine Rechnung, schreibt
die Abrechnung einen Vorbehalt und kuendigt eine Nachberechnung an. Danach
lehnte ``/api/billing/generate`` jede weitere Abrechnung im selben Zeitraum
als Ueberschneidung ab; der einzige Weg war, die versandte Abrechnung zu
loeschen.

Die Nachberechnung ist ein eigener Berichtstyp: Sie bezieht sich auf eine
festgeschriebene Abrechnung mit Vorbehalt, uebernimmt deren Zeitraum, rechnet
nur die Kostenarten aus dem Vorbehalt und weist die Differenz zum Original
aus. Das Original bleibt unveraendert, Daten wie Datei.

*Haette diesen Fehler gefunden:* ``test_nachberechnung_rechnet_nur_den_vorbehalt``
-- vor dem Bau antwortete die Erzeugung mit 400 „überschneidet sich“.

Die Daten sind synthetisch; jede Zahl ist von Hand nachgerechnet.
"""

from __future__ import annotations

import hashlib
import os
from datetime import date
from decimal import Decimal

import pytest

ZEITRAUM = {'start_date': '2025-01-01', 'end_date': '2025-12-31'}


@pytest.fixture
def mit_vorbehalt(app_ctx):
    """Eine Wohnung, ein Mieter, Grundsteuer fuers ganze Jahr, Wasser nur
    fuer das erste Halbjahr -- die Abrechnung 2025 traegt einen Vorbehalt
    fuer Wasser."""
    from nebenkostenfix.models import (Apartment, CostCategory, CostInvoice,
                                       Property, Tenant, db)

    haus = Property(name='Haus Nach')
    db.session.add(haus)
    db.session.flush()
    wohnung = Apartment(property_id=haus.id, name='EG', sqm=50.0)
    db.session.add(wohnung)
    db.session.flush()
    mieter = Tenant(apartment_id=wohnung.id, name='Nora Nach',
                    move_in_date=date(2024, 1, 1))
    db.session.add(mieter)
    db.session.flush()

    grund = CostCategory.query.filter_by(name='Grundsteuer').one()
    wasser = CostCategory.query.filter_by(name='Wasserversorgung').one()
    db.session.add(CostInvoice(
        category_id=grund.id, property_id=haus.id,
        start_date=date(2025, 1, 1), end_date=date(2025, 12, 31),
        amount=Decimal('1200.00')))
    db.session.add(CostInvoice(
        category_id=wasser.id, property_id=haus.id,
        start_date=date(2025, 1, 1), end_date=date(2025, 6, 30),
        amount=Decimal('150.00')))
    db.session.commit()
    return {'mieter_id': mieter.id, 'haus_id': haus.id,
            'wasser_id': wasser.id, 'grund_id': grund.id}


def _finalisiere(client, mieter_id, **zusatz):
    return client.post('/api/billing/finalize', json={
        'tenant_id': mieter_id, **ZEITRAUM, **zusatz})


def _abdruck(app_ctx, bericht_id):
    """Alles, was am Original haengt: Zeile, Kostenarten, Versionen, Datei."""
    from nebenkostenfix.models import TenantBillingReport, db

    db.session.expire_all()
    b = db.session.get(TenantBillingReport, bericht_id)
    datei = os.path.join(app_ctx.nas_handler.wurzel, b.document_path)
    with open(datei, 'rb') as f:
        pdf = hashlib.sha256(f.read()).hexdigest()
    return {
        'zeile': (b.tenant_id, b.start_date, b.end_date, b.created_at,
                  b.frist_ende, b.zugestellt_am, b.document_path,
                  b.document_path_detailed, b.regelstand_geprueft),
        'kostenarten': sorted((k.category_id, k.start_date, k.end_date, k.status)
                              for k in b.categories),
        'versionen': [(v.id, v.nummer, v.eingangsdaten, v.ergebnis)
                      for v in b.versionen],
        'pdf': pdf,
    }


def _original(app_ctx, auth_client, mieter_id):
    from nebenkostenfix.models import TenantBillingReport

    res = _finalisiere(auth_client, mieter_id)
    assert res.status_code == 201, res.get_data(as_text=True)
    bericht = TenantBillingReport.query.filter_by(tenant_id=mieter_id).one()
    assert 'Wasserversorgung' in bericht.aktuelle_version.ergebnis['vorbehalt']
    return bericht.id


def _rechnung_nachtragen(daten):
    from nebenkostenfix.models import CostInvoice, db

    db.session.add(CostInvoice(
        category_id=daten['wasser_id'], property_id=daten['haus_id'],
        start_date=date(2025, 7, 1), end_date=date(2025, 12, 31),
        amount=Decimal('170.00')))
    db.session.commit()


def test_nachberechnung_rechnet_nur_den_vorbehalt(app_ctx, auth_client,
                                                   mit_vorbehalt):
    """Original: Grundsteuer 1.200 + Wasser 150 (nur Jan.-Jun.).
    Nachgetragen: Wasser Jul.-Dez. 170. Die Nachberechnung rechnet Wasser
    fuers ganze Jahr (150 + 170 = 320) und weist 320 - 150 = 170 als
    Nachzahlung aus. Grundsteuer kommt nicht noch einmal vor."""
    from nebenkostenfix.models import TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    vorher = _abdruck(app_ctx, original_id)

    _rechnung_nachtragen(mit_vorbehalt)

    vorschau = auth_client.post('/api/billing/generate', json={
        'tenant_id': mieter_id, **ZEITRAUM, 'nachberechnung_zu': original_id})
    assert vorschau.status_code == 200, vorschau.get_data(as_text=True)
    daten = vorschau.get_json()
    # Eine Zeile je Rechnung, aber nur die Kostenart aus dem Vorbehalt.
    assert {z['category'] for z in daten['line_items']} == {'Wasserversorgung'}
    nach = daten['nachberechnung']
    assert nach['ursprung_id'] == original_id
    assert Decimal(str(nach['bisher'])) == Decimal('150.00')
    assert Decimal(str(nach['neu'])) == Decimal('320.00')
    assert Decimal(str(nach['differenz'])) == Decimal('170.00')
    # Keine Vorauszahlung wird ein zweites Mal angerechnet.
    assert Decimal(str(daten['balance'])) == Decimal('170.00')

    fest = _finalisiere(auth_client, mieter_id, nachberechnung_zu=original_id)
    assert fest.status_code == 201, fest.get_data(as_text=True)

    db.session.expire_all()
    berichte = TenantBillingReport.query.filter_by(tenant_id=mieter_id).order_by(
        TenantBillingReport.id).all()
    assert len(berichte) == 2
    neu = berichte[1]
    assert neu.art == 'nachberechnung'
    assert neu.ursprung_id == original_id
    assert (neu.start_date, neu.end_date) == (date(2025, 1, 1), date(2025, 12, 31))
    assert neu.aktuelle_version.ergebnis['nachberechnung']['differenz'] == '170.00'
    assert neu.document_path and neu.document_path != berichte[0].document_path
    assert berichte[0].art == 'abrechnung'

    # Das Original bleibt daten- und dateigleich.
    assert _abdruck(app_ctx, original_id) == vorher


def test_nachberechnung_ohne_vorbehalt_wird_abgewiesen(app_ctx, auth_client,
                                                        mit_vorbehalt):
    from nebenkostenfix.models import TenantBillingReport

    _rechnung_nachtragen(mit_vorbehalt)
    mieter_id = mit_vorbehalt['mieter_id']
    res = _finalisiere(auth_client, mieter_id)
    assert res.status_code == 201, res.get_data(as_text=True)
    original = TenantBillingReport.query.filter_by(tenant_id=mieter_id).one()
    assert original.aktuelle_version.ergebnis['vorbehalt'] is None

    for weg in ('/api/billing/generate', '/api/billing/finalize'):
        antwort = auth_client.post(weg, json={
            'tenant_id': mieter_id, **ZEITRAUM, 'nachberechnung_zu': original.id})
        assert antwort.status_code == 400, weg
        assert 'Vorbehalt' in antwort.get_json()['error']
    assert TenantBillingReport.query.filter_by(tenant_id=mieter_id).count() == 1


def test_nachberechnung_zu_nicht_festgeschriebener_abrechnung_wird_abgewiesen(
        app_ctx, auth_client, mit_vorbehalt):
    """Ein Bericht ohne festgeschriebene Version (Altbestand) hat keinen
    Vorbehalt, auf den sich eine Nachberechnung stuetzen koennte; ein fremder
    oder fehlender Bericht ebenso wenig."""
    from nebenkostenfix.models import TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    alt = TenantBillingReport(tenant_id=mieter_id, start_date=date(2025, 1, 1),
                              end_date=date(2025, 12, 31),
                              frist_ende=date(2026, 12, 31))
    db.session.add(alt)
    db.session.commit()

    for ziel in (alt.id, alt.id + 999):
        antwort = auth_client.post('/api/billing/generate', json={
            'tenant_id': mieter_id, **ZEITRAUM, 'nachberechnung_zu': ziel})
        assert antwort.status_code in (400, 404), ziel
    assert TenantBillingReport.query.filter_by(tenant_id=mieter_id).count() == 1


def test_zweite_normale_abrechnung_bleibt_abgewiesen(app_ctx, auth_client,
                                                      mit_vorbehalt):
    """Der Vorbehalt oeffnet nur die Nachberechnung, nicht den Zeitraum."""
    mieter_id = mit_vorbehalt['mieter_id']
    _original(app_ctx, auth_client, mieter_id)
    _rechnung_nachtragen(mit_vorbehalt)

    for zusatz in ({}, {'category_ids': [mit_vorbehalt['wasser_id']]}):
        antwort = auth_client.post('/api/billing/generate', json={
            'tenant_id': mieter_id, **ZEITRAUM, **zusatz})
        assert antwort.status_code == 400
        assert 'überschneidet sich' in antwort.get_json()['error']


def test_keine_nachberechnung_zur_nachberechnung(app_ctx, auth_client,
                                                  mit_vorbehalt):
    """Die Nachberechnung selbst traegt keinen Vorbehalt, auf den sich eine
    weitere stuetzen koennte; eine zweite zum selben Original ist eine
    Ueberschneidung."""
    from nebenkostenfix.models import TenantBillingReport

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    _rechnung_nachtragen(mit_vorbehalt)
    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original_id).status_code == 201
    nach = TenantBillingReport.query.filter_by(
        tenant_id=mieter_id, art='nachberechnung').one()

    for ziel in (original_id, nach.id):
        antwort = auth_client.post('/api/billing/generate', json={
            'tenant_id': mieter_id, **ZEITRAUM, 'nachberechnung_zu': ziel})
        assert antwort.status_code == 400, ziel


def test_historie_zeigt_art_und_ob_nachberechnet_werden_kann(app_ctx, auth_client,
                                                            mit_vorbehalt):
    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)

    def zeilen():
        return {z['id']: z for z in auth_client.get('/api/billing/reports').get_json()}

    vorher = zeilen()[original_id]
    assert vorher['art'] == 'abrechnung'
    assert vorher['nachberechnung_moeglich'] is True

    _rechnung_nachtragen(mit_vorbehalt)
    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original_id).status_code == 201
    nachher = zeilen()
    assert nachher[original_id]['nachberechnung_moeglich'] is False
    nach = [z for z in nachher.values() if z['art'] == 'nachberechnung']
    assert len(nach) == 1
    assert nach[0]['ursprung_id'] == original_id
    assert nach[0]['nachberechnung_moeglich'] is False


def test_original_mit_nachberechnung_ist_vor_loeschen_und_korrektur_geschuetzt(
        app_ctx, auth_client, mit_vorbehalt):
    """Loeschen liesse die Nachberechnung ohne Bezug stehen; eine Korrektur
    des Originals rechnete die nachgereichten Kosten ein zweites Mal ab."""
    from nebenkostenfix.models import TenantBillingReport

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    vorher = _abdruck(app_ctx, original_id)
    _rechnung_nachtragen(mit_vorbehalt)
    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original_id).status_code == 201
    nach = TenantBillingReport.query.filter_by(
        tenant_id=mieter_id, art='nachberechnung').one()

    assert auth_client.delete(f'/api/billing/reports/{original_id}').status_code == 409
    for ziel in (original_id, nach.id):
        assert auth_client.get(
            f'/api/billing/reports/{ziel}/korrektur/vorschau').status_code == 409
        assert auth_client.post(
            f'/api/billing/reports/{ziel}/korrektur').status_code == 409
    assert _abdruck(app_ctx, original_id) == vorher

    # Erst die Nachberechnung, dann das Original: das geht.
    assert auth_client.delete(f'/api/billing/reports/{nach.id}').status_code == 200
    assert auth_client.delete(f'/api/billing/reports/{original_id}').status_code == 200


# --- Review der ersten Fassung ----------------------------------------------


def _vorschau(client, mieter_id, ursprung_id, **zusatz):
    return client.post('/api/billing/generate', json={
        'tenant_id': mieter_id, **ZEITRAUM, 'nachberechnung_zu': ursprung_id,
        **zusatz})


def _betrag(wert):
    return Decimal(str(wert))


def _pdf_text(pfad):
    """Der Text aller Seitenstroeme; die Seiten sind unkomprimiert."""
    with open(pfad, 'rb') as f:
        roh = f.read()
    stuecke = []
    for teil in roh.split(b'stream')[1:]:
        stuecke.append(teil.split(b'endstream')[0].decode('latin-1', 'replace'))
    return ' '.join(stuecke)


def _dateien(wurzel):
    return {os.path.join(ordner, name)
            for ordner, _, namen in os.walk(wurzel) for name in namen}


@pytest.fixture
def unkomprimiert(app_ctx, monkeypatch):
    """PDFs ohne Kompression, damit der Text lesbar ist.

    Der Belegordner gilt fuer den ganzen Testlauf, und unkomprimierte Blaetter
    sind gross: Was dieser Test ablegt, raeumt er danach weg -- sonst wuechse
    jedes spaetere Umzugspaket um sie.
    """
    import reportlab.rl_config
    wurzel = app_ctx.nas_handler.wurzel
    vorher = _dateien(wurzel)
    monkeypatch.setattr(reportlab.rl_config, 'pageCompression', 0)
    yield
    for pfad in _dateien(wurzel) - vorher:
        os.remove(pfad)


def test_pdf_der_nachberechnung_spricht_nicht_von_vorauszahlungen(
        app_ctx, auth_client, mit_vorbehalt, unkomprimiert):
    """Deckblatt, Betreff, Uebersicht und Anschreiben fuehrten den bisher
    abgerechneten Betrag als „Ihre Vorauszahlungen“. Die Nachberechnung
    nennt ihn, was er ist."""
    from nebenkostenfix.models import TenantBillingReport

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    _rechnung_nachtragen(mit_vorbehalt)
    fest = _finalisiere(auth_client, mieter_id, nachberechnung_zu=original_id)
    assert fest.status_code == 201, fest.get_data(as_text=True)
    nach =TenantBillingReport.query.filter_by(
        tenant_id=mieter_id, art='nachberechnung').one()
    text = _pdf_text(os.path.join(app_ctx.nas_handler.wurzel, nach.document_path))
    assert 'Vorauszahlungen' not in text
    assert 'Nachberechnung' in text
    assert 'Kosten neu berechnet' in text
    assert 'bisher abgerechnet' in text


@pytest.fixture
def mit_anlage(app_ctx):
    """Heizung ueber eine Anlage: die Zeile heisst „Heizkosten (Anlage)“,
    nicht wie die Kostenart. Brennstoff fuer Jan.-Jun. liegt vor."""
    from nebenkostenfix.models import (Apartment, CostCategory, CostInvoice,
                                       Heizungsanlage, Property, Tenant, db)

    haus = Property(name='Haus Anlage')
    db.session.add(haus)
    db.session.flush()
    wohnung = Apartment(property_id=haus.id, name='OG', sqm=60.0)
    db.session.add(wohnung)
    db.session.flush()
    mieter = Tenant(apartment_id=wohnung.id, name='Hanna Heiz',
                    move_in_date=date(2024, 1, 1))
    anlage = Heizungsanlage(property_id=haus.id, name='Kessel Test')
    db.session.add_all([mieter, anlage])
    db.session.flush()
    heizung = CostCategory.query.filter_by(name='Heizung').one()
    db.session.add(CostInvoice(
        category_id=heizung.id, property_id=haus.id,
        start_date=date(2025, 1, 1), end_date=date(2025, 6, 30),
        amount=Decimal('600.00'), heizungsanlage_id=anlage.id,
        heizkostenart='brennstoff', co2_kosten=Decimal('30.00'),
        co2_emission_kg=Decimal('1000.00')))
    db.session.commit()
    return {'mieter_id': mieter.id, 'haus_id': haus.id, 'anlage_id': anlage.id,
            'heizung_id': heizung.id}


def test_nachberechnung_mit_heizungsanlage_rechnet_bisher_wie_neu(
        app_ctx, auth_client, mit_anlage):
    """Bisher und neu entstehen auf demselben Weg. Mit dem Namensabgleich
    fand „bisher“ die Zeile „Heizkosten (Kessel Test)“ nicht, war 0, und die
    Nachberechnung verlangte die ganze Heizung ein zweites Mal."""
    from nebenkostenfix.models import CostInvoice, TenantBillingReport, db

    mieter_id = mit_anlage['mieter_id']
    assert _finalisiere(auth_client, mieter_id).status_code == 201
    original = TenantBillingReport.query.filter_by(tenant_id=mieter_id).one()
    alt = original.aktuelle_version.ergebnis
    assert alt['vorbehalt'] and 'Heizung' in alt['vorbehalt']
    bisher_original = sum(_betrag(z['tenant_cost']) for z in alt['line_items'])
    assert bisher_original > 0

    db.session.add(CostInvoice(
        category_id=mit_anlage['heizung_id'], property_id=mit_anlage['haus_id'],
        start_date=date(2025, 7, 1), end_date=date(2025, 12, 31),
        amount=Decimal('700.00'), heizungsanlage_id=mit_anlage['anlage_id'],
        heizkostenart='brennstoff', co2_kosten=Decimal('35.00'),
        co2_emission_kg=Decimal('1100.00')))
    db.session.commit()

    vorschau = _vorschau(auth_client, mieter_id, original.id)
    assert vorschau.status_code == 200, vorschau.get_data(as_text=True)
    nach = vorschau.get_json()['nachberechnung']
    assert _betrag(nach['bisher']) == bisher_original
    neu = _betrag(nach['neu'])
    assert neu > bisher_original
    assert _betrag(nach['differenz']) == neu - bisher_original
    # Die Differenz ist nur der Anteil an der nachgereichten Rechnung, nicht
    # noch einmal die ganze Heizung.
    assert _betrag(nach['differenz']) < neu


def test_nachberechnung_mit_e_befund_laesst_sich_nicht_festschreiben(
        app_ctx, auth_client, mit_anlage):
    """Fehlen der nachgereichten Heizrechnung die CO2-Angaben, steht
    E-CO2-AUSWEIS-FEHLT in der Vorschau. Festgeschrieben waere die
    Nachberechnung nicht endgueltig, und eine zweite gibt es nicht: 400."""
    from nebenkostenfix.models import CostInvoice, TenantBillingReport, db

    mieter_id = mit_anlage['mieter_id']
    assert _finalisiere(auth_client, mieter_id).status_code == 201
    original = TenantBillingReport.query.filter_by(tenant_id=mieter_id).one()
    db.session.add(CostInvoice(
        category_id=mit_anlage['heizung_id'], property_id=mit_anlage['haus_id'],
        start_date=date(2025, 7, 1), end_date=date(2025, 12, 31),
        amount=Decimal('700.00'), heizungsanlage_id=mit_anlage['anlage_id'],
        heizkostenart='brennstoff'))
    db.session.commit()

    vorschau = _vorschau(auth_client, mieter_id, original.id)
    assert vorschau.status_code == 200, vorschau.get_data(as_text=True)
    assert any(isinstance(w, str) and w.startswith('E-CO2-AUSWEIS-FEHLT')
               for w in vorschau.get_json()['warnings'])
    fest = _finalisiere(auth_client, mieter_id, nachberechnung_zu=original.id)
    assert fest.status_code == 400
    assert 'E-CO2-AUSWEIS-FEHLT' in fest.get_json()['error']
    assert TenantBillingReport.query.filter_by(
        tenant_id=mieter_id, art='nachberechnung').count() == 0


@pytest.fixture
def mit_etagenheizung(mit_vorbehalt):
    """Das Haus aus ``mit_vorbehalt`` mit Gasetagenheizung: Heizrechnungen
    direkt an EG und an einer zweiten Wohnung OG, beide mit CO2-Angaben."""
    from nebenkostenfix.models import (Apartment, CostCategory, CostInvoice,
                                       Tenant, db)

    haus_id = mit_vorbehalt['haus_id']
    eg = db.session.get(Tenant, mit_vorbehalt['mieter_id']).apartment_id
    og = Apartment(property_id=haus_id, name='OG', sqm=60.0)
    db.session.add(og)
    db.session.flush()
    db.session.add(Tenant(apartment_id=og.id, name='Otto Ober',
                          move_in_date=date(2024, 1, 1)))
    heizung = CostCategory.query.filter_by(name='Heizung').one()
    for wohnung_id, kg, euro in ((eg, '1000', '70.00'), (og.id, '900', '50.00')):
        db.session.add(CostInvoice(
            category_id=heizung.id, property_id=haus_id, apartment_id=wohnung_id,
            start_date=date(2025, 1, 1), end_date=date(2025, 12, 31),
            amount=Decimal('1200.00'), co2_emission_kg=Decimal(kg),
            co2_kosten=Decimal(euro)))
    db.session.commit()
    return {**mit_vorbehalt, 'og_id': og.id, 'heizung_id': heizung.id}


def test_nachberechnung_ohne_heizkosten_sperrt_nicht_am_co2_ausweis(
        app_ctx, auth_client, mit_etagenheizung):
    """Gasetagenheizung: Nach dem Original kommt fuer die Nachbarwohnung eine
    Wartungsrechnung ohne CO2-Angaben dazu. Die Nachberechnung rechnet nur
    Wasser; die Einstufung der Gasetagenheizung gehoert nicht hinein. Vorher
    stand E-CO2-AUSWEIS-FEHLT da, und sie liess sich nicht festschreiben."""
    from nebenkostenfix.models import CostInvoice, db

    daten = mit_etagenheizung
    mieter_id = daten['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    _rechnung_nachtragen(daten)
    db.session.add(CostInvoice(
        category_id=daten['heizung_id'], property_id=daten['haus_id'],
        apartment_id=daten['og_id'], start_date=date(2025, 1, 1),
        end_date=date(2025, 12, 31), amount=Decimal('90.00')))
    db.session.commit()

    vorschau = _vorschau(auth_client, mieter_id, original_id)
    assert vorschau.status_code == 200, vorschau.get_data(as_text=True)
    ergebnis = vorschau.get_json()
    assert not [w for w in ergebnis['warnings']
                if isinstance(w, str) and w.startswith('E-CO2-AUSWEIS-FEHLT')]
    assert ergebnis.get('co2') is None
    assert {z['category'] for z in ergebnis['line_items']} == {'Wasserversorgung'}
    fest = _finalisiere(auth_client, mieter_id, nachberechnung_zu=original_id)
    assert fest.status_code == 201, fest.get_data(as_text=True)


def test_vorbehalt_nennt_die_kostenarten_als_id(app_ctx, auth_client, mit_vorbehalt):
    """Der Rechenkern legt die Kostenarten mit Luecke als ID ab; eine
    Umbenennung nach der Festsetzung trennt Nachberechnung und Original
    nicht."""
    from nebenkostenfix.models import CostCategory, TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    original = db.session.get(TenantBillingReport, original_id)
    assert original.aktuelle_version.ergebnis['vorbehalt_kostenarten'] == [
        mit_vorbehalt['wasser_id']]

    db.session.get(CostCategory, mit_vorbehalt['wasser_id']).name = 'Trinkwasser Probe'
    db.session.commit()
    _rechnung_nachtragen(mit_vorbehalt)
    vorschau = _vorschau(auth_client, mieter_id, original_id)
    assert vorschau.status_code == 200, vorschau.get_data(as_text=True)
    assert _betrag(vorschau.get_json()['nachberechnung']['differenz']) == Decimal('170.00')


def test_vorbehalt_ohne_ids_faellt_auf_die_namen_im_schnappschuss_zurueck(
        app_ctx, auth_client, mit_vorbehalt):
    """Ein Ergebnis ohne die IDs (festgesetzt vor dieser Fassung) nennt die
    Kostenarten nur im Satz. Abgeglichen wird mit den Namen, die der
    Schnappschuss des Originals traegt, nicht mit den heutigen."""
    from nebenkostenfix.models import CostCategory, TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    version = db.session.get(TenantBillingReport, original_id).aktuelle_version
    ergebnis = dict(version.ergebnis)
    ergebnis.pop('vorbehalt_kostenarten', None)
    version.ergebnis = ergebnis
    db.session.get(CostCategory, mit_vorbehalt['wasser_id']).name = 'Trinkwasser Probe'
    db.session.commit()

    _rechnung_nachtragen(mit_vorbehalt)
    vorschau = _vorschau(auth_client, mieter_id, original_id)
    assert vorschau.status_code == 200, vorschau.get_data(as_text=True)
    assert _betrag(vorschau.get_json()['nachberechnung']['differenz']) == Decimal('170.00')


def test_nachtraeglich_gebuchte_vorauszahlung_wird_angerechnet(
        app_ctx, auth_client, mit_vorbehalt, unkomprimiert):
    """Die Vorauszahlungen bis zum Original rechnet das Original an. Eine
    danach gebuchte Vorauszahlung des Zeitraums haelt der Schnappschuss der
    Nachberechnung fest -- sie gilt danach als angerechnet. Also muss die
    Nachberechnung sie auch abziehen und ausweisen.

    Original: Vorauszahlungen Jan.-Nov. je 100. Nachgebucht: Dez. 100.
    Nachberechnung: 320 - 150 = 170, abzueglich 100 = 70 Nachzahlung."""
    from nebenkostenfix.models import Payment, TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    for monat in range(1, 12):
        db.session.add(Payment(tenant_id=mieter_id, amount=Decimal('100.00'),
                               payment_date=date(2025, monat, 1),
                               type='Nebenkostenvorauszahlung'))
    db.session.commit()
    original_id = _original(app_ctx, auth_client, mieter_id)
    assert _betrag(db.session.get(TenantBillingReport, original_id)
                   .aktuelle_version.ergebnis['prepaid_amount']) == Decimal('1100.00')

    db.session.add(Payment(tenant_id=mieter_id, amount=Decimal('100.00'),
                           payment_date=date(2025, 12, 1),
                           type='Nebenkostenvorauszahlung'))
    db.session.commit()
    _rechnung_nachtragen(mit_vorbehalt)

    daten = _vorschau(auth_client, mieter_id, original_id).get_json()
    nach = daten['nachberechnung']
    assert _betrag(nach['differenz']) == Decimal('170.00')
    assert _betrag(nach['nachtraegliche_zahlungen']) == Decimal('100.00')
    assert _betrag(daten['balance']) == Decimal('70.00')
    assert [p['date'] for p in daten['prepayments']] == ['2025-12-01']

    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original_id).status_code == 201
    neu = TenantBillingReport.query.filter_by(
        tenant_id=mieter_id, art='nachberechnung').one()
    assert _betrag(neu.aktuelle_version.ergebnis['balance']) == Decimal('70.00')
    text = _pdf_text(os.path.join(app_ctx.nas_handler.wurzel, neu.document_path))
    assert 'nachtr' in text and '70,00' in text
    # Deckblatt, Uebersicht und Vorschau nennen die Zeile gleich:
    # „nachtraeglich eingegangene Zahlungen“, nicht einmal so, einmal so.
    assert 'eingegangene Zahlungen' in text
    assert 'liche Zahlungen' not in text


def test_nachberechnung_mit_weiter_fehlender_rechnung_wird_abgewiesen(
        app_ctx, auth_client, mit_vorbehalt):
    """Fehlt fuer eine Kostenart aus dem Vorbehalt noch immer eine Rechnung,
    truege die Nachberechnung wieder einen Vorbehalt -- zu dem es keine
    weitere geben kann. Also erst, wenn alles da ist."""
    from nebenkostenfix.models import CostInvoice, TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    db.session.add(CostInvoice(
        category_id=mit_vorbehalt['wasser_id'], property_id=mit_vorbehalt['haus_id'],
        start_date=date(2025, 7, 1), end_date=date(2025, 10, 31),
        amount=Decimal('110.00')))
    db.session.commit()

    for weg in ('/api/billing/generate', '/api/billing/finalize'):
        antwort = auth_client.post(weg, json={
            'tenant_id': mieter_id, **ZEITRAUM, 'nachberechnung_zu': original_id})
        assert antwort.status_code == 400, weg
        fehler = antwort.get_json()['error']
        assert 'Wasserversorgung' in fehler and '01.11.2025' in fehler, fehler
    assert TenantBillingReport.query.filter_by(tenant_id=mieter_id).count() == 1


def test_nachberechnung_im_teilzeitraum_uebernimmt_den_zeitraum_des_originals(
        app_ctx, auth_client, mit_vorbehalt):
    """Original ueber Jan.-Jun., Wasser liegt nur fuer Jan.-Mrz. vor. Die
    Nachberechnung rechnet Jan.-Jun., gleich welchen Zeitraum die Anfrage
    nennt. Grundsteuer zaehlt nicht mit."""
    from nebenkostenfix.models import CostInvoice, TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    # Die Wasserrechnung der Probe deckt Jan.-Jun.; hier soll Apr.-Jun. fehlen.
    wasser = CostInvoice.query.filter_by(category_id=mit_vorbehalt['wasser_id']).one()
    wasser.end_date = date(2025, 3, 31)
    wasser.amount = Decimal('75.00')
    db.session.commit()
    halbjahr = {'start_date': '2025-01-01', 'end_date': '2025-06-30'}
    assert auth_client.post('/api/billing/finalize', json={
        'tenant_id': mieter_id, **halbjahr}).status_code == 201
    original = TenantBillingReport.query.filter_by(tenant_id=mieter_id).one()
    assert 'Wasserversorgung' in original.aktuelle_version.ergebnis['vorbehalt']

    db.session.add(CostInvoice(
        category_id=mit_vorbehalt['wasser_id'], property_id=mit_vorbehalt['haus_id'],
        start_date=date(2025, 4, 1), end_date=date(2025, 6, 30),
        amount=Decimal('80.00')))
    db.session.commit()

    daten = _vorschau(auth_client, mieter_id, original.id).get_json()
    assert (daten['start_date'], daten['end_date']) == ('2025-01-01', '2025-06-30')
    nach = daten['nachberechnung']
    assert (_betrag(nach['bisher']), _betrag(nach['neu']), _betrag(nach['differenz'])) == (
        Decimal('75.00'), Decimal('155.00'), Decimal('80.00'))
    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original.id).status_code == 201
    neu = TenantBillingReport.query.filter_by(
        tenant_id=mieter_id, art='nachberechnung').one()
    assert (neu.start_date, neu.end_date) == (date(2025, 1, 1), date(2025, 6, 30))


def test_nachberechnung_zum_bericht_eines_anderen_mieters_ist_404(
        app_ctx, auth_client, mit_vorbehalt):
    from nebenkostenfix.models import Apartment, Tenant, TenantBillingReport, db

    original_id = _original(app_ctx, auth_client, mit_vorbehalt['mieter_id'])
    _rechnung_nachtragen(mit_vorbehalt)
    nachbar_wohnung = Apartment(property_id=mit_vorbehalt['haus_id'], name='OG',
                                sqm=50.0)
    db.session.add(nachbar_wohnung)
    db.session.flush()
    nachbar = Tenant(apartment_id=nachbar_wohnung.id, name='Otto Ober',
                     move_in_date=date(2024, 1, 1))
    db.session.add(nachbar)
    db.session.commit()

    for weg in ('/api/billing/generate', '/api/billing/finalize'):
        antwort = auth_client.post(weg, json={
            'tenant_id': nachbar.id, **ZEITRAUM, 'nachberechnung_zu': original_id})
        assert antwort.status_code == 404, weg
    assert TenantBillingReport.query.count() == 1


def test_nachberechnung_fuer_gesperrten_mieter_ist_400(app_ctx, auth_client,
                                                       mit_vorbehalt):
    from nebenkostenfix.models import Tenant, TenantBillingReport, db

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    _rechnung_nachtragen(mit_vorbehalt)
    db.session.get(Tenant, mieter_id).gesperrt_bis = date(2036, 12, 31)
    db.session.commit()

    for weg in ('/api/billing/generate', '/api/billing/finalize'):
        antwort = auth_client.post(weg, json={
            'tenant_id': mieter_id, **ZEITRAUM, 'nachberechnung_zu': original_id})
        assert antwort.status_code == 400, weg
    assert TenantBillingReport.query.filter_by(tenant_id=mieter_id).count() == 1


def test_co2_erstattung_faellt_nicht_in_die_nachberechnung(app_ctx, auth_client,
                                                            mit_vorbehalt):
    """Die Gutschrift nach § 6 Abs. 2 CO2KostAufG gehoert in die naechste
    Abrechnung, nicht in die Nachberechnung einer alten: diese rechnet nur
    die nachgereichten Kostenarten."""
    from nebenkostenfix.models import CO2Erstattungsantrag, db

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    antrag = CO2Erstattungsantrag(
        tenant_id=mieter_id, liefer_beginn=date(2025, 1, 1),
        liefer_ende=date(2025, 12, 31), emission_kg=Decimal('950'),
        co2_kosten=Decimal('60.00'), rechnungsdatum=date(2026, 1, 10),
        anzeige_datum=date(2026, 1, 15))
    db.session.add(antrag)
    db.session.commit()
    _rechnung_nachtragen(mit_vorbehalt)

    daten = _vorschau(auth_client, mieter_id, original_id).get_json()
    assert not [z for z in daten['line_items'] if z.get('co2_erstattung')]
    assert _betrag(daten['nachberechnung']['neu']) == Decimal('320.00')
    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original_id).status_code == 201
    db.session.expire_all()
    assert db.session.get(CO2Erstattungsantrag, antrag.id).verrechnet_in_id is None


def test_art_nachberechnung_braucht_ein_original(app_ctx, mit_vorbehalt):
    """Der CHECK bindet die Art an den Verweis: eine Nachberechnung ohne
    Original und eine Abrechnung mit Original gibt es nicht."""
    from sqlalchemy.exc import IntegrityError

    from nebenkostenfix.models import TenantBillingReport, db

    for art, ursprung in (('nachberechnung', None), ('abrechnung', True)):
        basis = TenantBillingReport(tenant_id=mit_vorbehalt['mieter_id'],
                                    start_date=date(2024, 1, 1),
                                    end_date=date(2024, 12, 31),
                                    frist_ende=date(2025, 12, 31))
        db.session.add(basis)
        db.session.commit()
        db.session.add(TenantBillingReport(
            tenant_id=mit_vorbehalt['mieter_id'], start_date=date(2025, 1, 1),
            end_date=date(2025, 12, 31), frist_ende=date(2026, 12, 31), art=art,
            ursprung_id=basis.id if ursprung else None))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_mehrjahresblick_zaehlt_die_nachberechnung_nur_als_differenz(
        app_ctx, auth_client, mit_vorbehalt):
    """Original: Wasser 150, Grundsteuer 1.200. Nachberechnung: Wasser 320.
    Im Jahr 2025 stehen Wasser 320 und Grundsteuer 1.200 auf 50 m² und
    365 Tagen -- nicht 470 Wasser auf doppelten Tagen."""
    from nebenkostenfix.models import Tenant, db

    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    _rechnung_nachtragen(mit_vorbehalt)
    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original_id).status_code == 201

    wohnung_id = db.session.get(Tenant, mieter_id).apartment_id
    jahre = auth_client.get(f'/api/analytics/apartment/{wohnung_id}').get_json()[
        'mehrjahresblick']
    jahr, = [j for j in jahre if j['von'] == '2025-01-01']
    assert jahr['belegte_tage'] == 365
    assert jahr['je_qm']['Wasserversorgung'] == '6.40'
    assert jahr['je_qm']['Grundsteuer'] == '24.00'


def test_mieterberichte_und_details_kennen_die_nachberechnung(
        app_ctx, auth_client, mit_vorbehalt):
    """Die Zahlungsauswahl unterscheidet Abrechnung und Nachberechnung; die
    Detailansicht schlaegt aus einer Nachberechnung keine Vorauszahlung vor
    -- sie rechnet nur einen Teil der Kosten."""
    mieter_id = mit_vorbehalt['mieter_id']
    original_id = _original(app_ctx, auth_client, mieter_id)
    _rechnung_nachtragen(mit_vorbehalt)
    assert _finalisiere(auth_client, mieter_id,
                        nachberechnung_zu=original_id).status_code == 201

    berichte = auth_client.get(f'/api/tenants/{mieter_id}/billing_reports').get_json()
    arten = {b['id']: b['art'] for b in berichte}
    assert arten[original_id] == 'abrechnung'
    nach_id, = [i for i, a in arten.items() if a == 'nachberechnung']

    details = auth_client.get(f'/api/billing/reports/{nach_id}/details').get_json()
    assert details['vorauszahlung'] is None
    assert details['ergebnis']['nachberechnung']['ursprung_id'] == original_id
