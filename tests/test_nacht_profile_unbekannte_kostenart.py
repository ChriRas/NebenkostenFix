"""Kostenprofile: ein Profil für eine Kostenart, die es nicht gibt.

``POST /api/tenants/<id>/profiles`` prüfte, ob es den Mieter gibt -- aber
nicht, ob es die Kostenart gibt. ``validation.kostenprofile`` nimmt jede
ganze Zahl als Schlüssel an. SQLite setzt den Fremdschlüssel
``tenant_cost_profiles.category_id`` ohne PRAGMA foreign_keys nicht durch und
vergibt die nächste Nummer an die nächste neue Kostenart. Die erbt dann das
Profil, etwa „ignoriert“, und fehlt still in der Abrechnung dieses Mieters.

Dasselbe Muster schließt ``delete_category`` ausdrücklich aus (es löscht die
Profile mit, damit keine neue Kostenart sie erbt). Hier blieb der Weg offen.

Alle Werte sind erfunden.
"""

from __future__ import annotations

from datetime import date

from nebenkostenfix.models import CostCategory, TenantCostProfile, db
from tests import billing_factories as f


def test_neue_kostenart_erbt_kein_profil_einer_freien_nummer(auth_client, app_ctx):
    haus = f.house('Testhaus Profilgasse')
    wohnung = f.apt(haus, 'W1', 48)
    mieter = f.tenant(wohnung, 'Mieterin Probe', date(2024, 1, 1))
    freie_nummer = max(k.id for k in CostCategory.query.all()) + 1

    # Ein Client schickt ein Profil für eine Kostenart, die es nicht gibt.
    auth_client.post(f'/api/tenants/{mieter.id}/profiles',
                     json={str(freie_nummer): 'ignoriert'})

    # Später legt der Vermieter eine eigene Kostenart an (Nr. 17, sonstige).
    antwort = auth_client.post('/api/categories',
                               json={'name': 'Dachrinnenreinigung Probe', 'betrkv_nr': 17})
    assert antwort.status_code == 201, antwort.get_json()
    neue_id = antwort.get_json()['id']

    db.session.expire_all()
    geerbt = TenantCostProfile.query.filter_by(
        tenant_id=mieter.id, category_id=neue_id).all()
    assert geerbt == [], (
        f'Die neue Kostenart {neue_id} hat beim Mieter schon das Profil '
        f'„{geerbt[0].billing_type}“, das für eine damals unbekannte Nummer '
        'gespeichert wurde -- sie fiele still aus seiner Abrechnung.')


# --------------------------------------------------------------------------
# Die Absage selbst: 400 am Feld, nichts gelöscht, nichts angelegt
# --------------------------------------------------------------------------


def _haus_mit_mieter():
    """Testhaus mit W1 (45 m²), Mieter Eins ab 01.01.2024, Profil Grundsteuer = qm."""
    haus = f.house('Testhaus Nachtweg')
    w1 = f.apt(haus, 'W1', 45)
    mieter = f.tenant(w1, 'Mieter Eins', date(2024, 1, 1))
    grundsteuer = f.category('Grundsteuer')
    hauswart = f.category('Hauswart')
    db.session.add(TenantCostProfile(tenant_id=mieter.id,
                                     category_id=grundsteuer.id,
                                     billing_type='qm'))
    db.session.commit()
    return {'mieter': mieter, 'grundsteuer': grundsteuer, 'hauswart': hauswart}


def _freie_nummer():
    db.session.expire_all()
    return max(k.id for k in CostCategory.query.all()) + 1


def _alle_profilzeilen():
    """Jede Zeile der Tabelle mit ihrer eigenen Nummer: so fällt auch ein
    Löschen und Neuanlegen mit gleichem Inhalt auf."""
    db.session.expire_all()
    return sorted((p.id, p.tenant_id, p.category_id, p.billing_type)
                  for p in TenantCostProfile.query.all())


def _profil(auth_client, mieter_id):
    gelesen = auth_client.get(f'/api/tenants/{mieter_id}/profiles')
    assert gelesen.status_code == 200, gelesen.get_json()
    return gelesen.get_json()


def test_unbekannte_kostenart_ist_400_am_feld_und_aendert_nichts(auth_client, app_ctx):
    d = _haus_mit_mieter()
    mieter = d['mieter']
    gs = str(d['grundsteuer'].id)
    frei = _freie_nummer()
    vorher = _alle_profilzeilen()

    antwort = auth_client.post(f'/api/tenants/{mieter.id}/profiles',
                               json={gs: 'qm', str(frei): 'ignoriert'})

    assert antwort.status_code == 400, antwort.get_json()
    rumpf = antwort.get_json()
    assert rumpf['feld'] == f'kostenart_{frei}'
    assert f'Nr. {frei}' in rumpf['error']
    assert 'gibt es nicht' in rumpf['error']
    assert 'Seite neu' in rumpf['error']
    assert _alle_profilzeilen() == vorher
    assert TenantCostProfile.query.filter_by(category_id=frei).count() == 0
    assert _profil(auth_client, mieter.id) == {gs: 'qm'}


def test_neue_kostenart_auf_der_freien_nummer_hat_bei_niemandem_ein_profil(
        auth_client, app_ctx):
    d = _haus_mit_mieter()
    mieter = d['mieter']
    frei = _freie_nummer()
    auth_client.post(f'/api/tenants/{mieter.id}/profiles',
                     json={str(frei): 'ignoriert'})

    antwort = auth_client.post('/api/categories', json={
        'name': 'Dachrinnenreinigung', 'betrkv_nr': 17,
        'allocation_method': 'qm'})
    assert antwort.status_code == 201, antwort.get_json()
    neue_id = antwort.get_json()['id']
    assert neue_id == frei  # SQLite vergibt die freie Nummer

    assert str(neue_id) not in _profil(auth_client, mieter.id)
    db.session.expire_all()
    assert TenantCostProfile.query.filter_by(category_id=neue_id).count() == 0


def test_nummer_einer_geloeschten_kostenart_wird_abgewiesen(auth_client, app_ctx):
    d = _haus_mit_mieter()
    mieter = d['mieter']
    gs = str(d['grundsteuer'].id)

    angelegt = auth_client.post('/api/categories', json={
        'name': 'Taubenabwehr Probe', 'betrkv_nr': 17})
    assert angelegt.status_code == 201, angelegt.get_json()
    weg_id = angelegt.get_json()['id']
    geloescht = auth_client.delete(f'/api/categories/{weg_id}')
    assert geloescht.status_code == 200, geloescht.get_json()
    vorher = _alle_profilzeilen()

    # Ein Browser-Tab mit altem Stand schickt die Nummer noch mit.
    antwort = auth_client.post(f'/api/tenants/{mieter.id}/profiles',
                               json={gs: 'direkt', str(weg_id): 'ignoriert'})

    assert antwort.status_code == 400, antwort.get_json()
    assert antwort.get_json()['feld'] == f'kostenart_{weg_id}'
    assert _alle_profilzeilen() == vorher
    assert _profil(auth_client, mieter.id) == {gs: 'qm'}


def test_unbekannter_mieter_bleibt_404_auch_mit_unbekannter_kostenart(
        auth_client, app_ctx):
    d = _haus_mit_mieter()
    vorher = _alle_profilzeilen()

    antwort = auth_client.post(f'/api/tenants/{d["mieter"].id + 1}/profiles',
                               json={str(_freie_nummer()): 'ignoriert'})

    assert antwort.status_code == 404
    assert _alle_profilzeilen() == vorher


# --------------------------------------------------------------------------
# Gegenproben: mit vorhandenen Kostenarten bleibt alles, wie es war
# --------------------------------------------------------------------------


def test_vorhandene_kostenarten_werden_gespeichert(auth_client, app_ctx):
    d = _haus_mit_mieter()
    mieter = d['mieter']
    gs, hw = str(d['grundsteuer'].id), str(d['hauswart'].id)

    antwort = auth_client.post(f'/api/tenants/{mieter.id}/profiles',
                               json={gs: 'direkt', hw: 'ignoriert'})

    assert antwort.status_code == 200, antwort.get_json()
    assert _profil(auth_client, mieter.id) == {gs: 'direkt', hw: 'ignoriert'}


def test_leeres_objekt_leert_die_profile(auth_client, app_ctx):
    d = _haus_mit_mieter()
    mieter = d['mieter']

    antwort = auth_client.post(f'/api/tenants/{mieter.id}/profiles', json={})

    assert antwort.status_code == 200, antwort.get_json()
    assert _profil(auth_client, mieter.id) == {}


def test_ungueltige_art_bleibt_400_mit_bekannter_meldung(auth_client, app_ctx):
    d = _haus_mit_mieter()
    mieter = d['mieter']
    hauswart = d['hauswart']
    vorher = _alle_profilzeilen()

    antwort = auth_client.post(f'/api/tenants/{mieter.id}/profiles',
                               json={str(hauswart.id): 'erfunden'})

    assert antwort.status_code == 400
    rumpf = antwort.get_json()
    assert rumpf['feld'] == f'kostenart_{hauswart.id}'
    assert (f'Die Kostenart „{hauswart.name}“ hat die unbekannte '
            'Abrechnungsart „erfunden“.') in rumpf['error']
    assert _alle_profilzeilen() == vorher
    assert _profil(auth_client, mieter.id) == {str(d['grundsteuer'].id): 'qm'}
