"""Die Weboberflaeche: jede Adresse der Anwendung an einer Stelle (NK-033).

Diese Datei ist mit Abstand die groesste im Projekt, und sie waechst weiter.
Wer etwas sucht, sucht eine Adresse -- "wo wird eine Rechnung geloescht?" --
und findet sie sonst nur mit ``grep``. Die Karte unten beantwortet das in einem
Blick, nach Bereichen geordnet statt nach Zeilennummer.

Sie veraltet nicht still: ``tests/test_routenkarte.py`` liest genau diesen
Docstring, stellt ihn ``app.url_map`` gegenueber und schlaegt bei jeder
Abweichung fehl. Eine neue Route ohne Zeile hier ist ein roter Test, kein
Schoenheitsfehler. Wer eine hinzufuegt, traegt sie ein; das ist der Preis
dafuer, dass man der Karte glauben darf.

Gelesen wird jede Zeile als ``METHODEN  PFAD  -> endpunkt``. ``HEAD`` und
``OPTIONS`` fehlen ueberall, die vergibt Flask von selbst.

Die Zugangssperre liegt nicht hier, sondern in ``auth.py``: ein
``before_request`` sperrt **jede** Route, und nur ``PUBLIC_ENDPOINTS``
(``health_check``, ``login``, ``einrichtung``) kommen ohne Sitzung durch.
Neue Routen sind damit von der ersten Zeile an geschuetzt -- man muss nichts
dazutun, sondern etwas weglassen, um ein Leck zu bauen.


Anmeldung, Ersteinrichtung und Konto -- alles in auth.py, nicht hier
--------------------------------------------------------------------
  GET,POST    /login                                       -> login
  GET,POST    /einrichtung                                 -> einrichtung
  GET,POST    /logout                                      -> logout
  GET         /api/auth/me                                 -> auth_me
  GET         /api/konten                                  -> konten_auflisten
  POST        /api/konten                                  -> konto_anlegen
  PUT         /api/konto/passwort                          -> konto_passwort_aendern
  POST        /api/anmeldung/aus                           -> anmeldung_ausschalten
  GET         /api/zugriffsschluessel                      -> zugriffsschluessel_auflisten
  POST        /api/zugriffsschluessel                      -> zugriffsschluessel_anlegen
  DELETE      /api/zugriffsschluessel/<int:id>             -> zugriffsschluessel_widerrufen
  GET         /api/geraete                                 -> geraete_auflisten
  DELETE      /api/geraete/<int:id>                        -> geraet_abmelden
  POST        /api/geraete/abholen                         -> geraet_abholen
  POST        /api/geraete/erneuern                        -> geraet_erneuern
  POST        /api/geraete/widerrufen                      -> geraet_widerrufen
  GET         /geraete/anmelden                            -> geraet_anmelden
  GET,POST    /huelle/passwort                             -> huelle_passwort

Oberflaeche und Betrieb
-----------------------
  GET         /                                            -> index
  GET         /static/<path:filename>                      -> static
  GET         /api/health                                  -> health_check
  GET         /api/dateien/<art>/<int:kennung>             -> datei_ausliefern
  GET         /api/belege/export                           -> belege_exportieren
  GET         /api/haftung                                 -> haftung_anzeigen
  POST        /api/haftung                                 -> haftung_bestaetigen
  POST        /api/hausgeld/pruefen                        -> hausgeld_pruefen
  GET         /api/ueber                                   -> ueber_anzeigen
  GET         /api/drittlizenzen                           -> drittlizenzen_anzeigen
  GET         /api/aktualisierung/einstellung              -> update_einstellung_anzeigen
  PUT         /api/aktualisierung/einstellung              -> update_einstellung_setzen
  GET         /api/aktualisierung/automatisch              -> aktualisierung_automatisch
  GET         /api/aktualisierung                          -> aktualisierung_suchen
  POST        /api/aktualisierung/installieren             -> aktualisierung_installieren
  GET         /api/vermieter                               -> get_vermieterdaten
  PUT         /api/vermieter                               -> setze_vermieterdaten
  GET         /api/vermieter/logo                          -> vermieter_logo_zeigen
  POST        /api/vermieter/logo                          -> vermieter_logo_hochladen
  DELETE      /api/vermieter/logo                          -> vermieter_logo_loeschen
  GET         /api/properties/<int:property_id>/heizungsanlagen -> get_heizungsanlagen
  POST        /api/properties/<int:property_id>/heizungsanlagen -> create_heizungsanlage
  PUT         /api/heizungsanlagen/<int:id>                -> update_heizungsanlage
  DELETE      /api/heizungsanlagen/<int:id>                -> delete_heizungsanlage
  GET,POST    /api/export                                  -> export_data
  POST        /api/debug/reset_db                          -> reset_db

  ``get_vermieterdaten`` und ``setze_vermieterdaten`` tragen den Ausweis des Vermieters:
  Name und IBAN für Deckblatt und GiroCode (NK-124). Ohne eigenen Eintrag lesen
  beide aus den Umgebungsvariablen des Bestands; die PUT schreibt in die
  Tabelle, was die Oberflaeche eingibt.

  ``reset_db`` leert die Datenbank und das Belegverzeichnis. Sie steht seit
  NK-040 nicht mehr hier, sondern in ``debug_routen.py``, und diese Datei wird
  nicht ins Auslieferungsabbild kopiert: dort gibt es die Adresse nicht. In der
  Entwicklung gibt es sie, darum steht sie in dieser Karte.

Sicherung und Wiederherstellung -- alles in backup.py, nicht hier
-----------------------------------------------------------------
  GET         /api/backup/status                           -> backup_status
  POST        /api/backup/erstellen                        -> backup_erstellen
  GET         /api/backup/liste                            -> backup_liste
  POST        /api/backup/einspielen                       -> backup_einspielen

  Die Routen liegen in backup.py neben dem CLI aus NK-025. ``status`` traegt
  die Erinnerung (letzte Sicherung, rote Stufe wenn es keine gibt, gelbe ab
  30 Tagen), ``erstellen`` schreibt das Archiv zum gewaehlten Ziel -- verboten
  ist nur der Belegordner selbst, weil das Einspielen ihn leert. Die
  Merkdatei ``backup_stand.json`` im Datenordner haelt das zuletzt gewaehlte
  Ziel; sie braucht keine Wanderung.

Import aus Excel/CSV (NK-161) -- alles in tabellenimport.py
------------------------------------------------------------
  GET         /api/import/arten                            -> import_arten
  GET         /api/import/vorlage/<art>.<endung>           -> import_vorlage
  POST        /api/import/<art>/lesen                      -> import_lesen
  POST        /api/import/<art>/pruefen                    -> import_pruefen
  POST        /api/import/<art>/uebernehmen                -> import_uebernehmen
  POST        /api/import/<art>/tabelle                    -> import_tabelle
  GET         /api/import/rechnungen/vorjahr               -> import_rechnungen_vorjahr

  Vorlage, Lesen, Zuordnen, Probelauf, Übernahme in einer Transaktion (nur
  ohne Fehler). ``tabelle`` ist die Tabellen-Erfassung der Rechnungen ohne
  Datei, über denselben Prüfweg.

Jahresabrechnungs-Assistent (NK-160) -- jahresabrechnung.py
------------------------------------------------------------
  GET         /api/jahresabrechnung                        -> jahresabrechnung_stand

  Nur der Stand eines Jahres (Kostenarten mit Vorjahr, Ablesungen zum
  Stichtag und bei Mieterwechseln, Mieter mit Zeitraum, Frist). Gerechnet
  und festgesetzt wird über /api/billing/generate und /api/billing/finalize.

Hilfe (NK-158) -- hilfe.py
--------------------------
  GET         /api/hilfe/kurzanleitung.pdf                 -> hilfe_kurzanleitung

  Die Kurzanleitung zum Ausdrucken (zehn Seiten, große Schrift). Der
  Hilfebereich selbst ist statisch (index.html, static/hilfe-begriffe.json).

PDF-Layout -- pdf_layout.py
---------------------------
  GET         /api/einstellungen/pdf-layout                -> pdf_layout_anzeigen
  PUT         /api/einstellungen/pdf-layout                -> pdf_layout_speichern
  DELETE      /api/einstellungen/pdf-layout                -> pdf_layout_zuruecksetzen
  POST        /api/einstellungen/pdf-layout/vorschau       -> pdf_layout_vorschau

  Welche Blöcke die Abrechnungs-PDF zeigt, in welcher Folge, wo der
  GiroCode steht. Speichern prüft streng (400 mit Meldung), Erzeugen lädt
  tolerant. Die Vorschau rechnet eine erfundene Beispielimmobilie im
  Speicher und speichert nichts.

Umzugspaket (NK-164) -- alles in umzug.py
------------------------------------------
  GET,POST    /api/umzug/export                            -> umzug_export
  POST        /api/umzug/hochladen                         -> umzug_hochladen_beginnen
  GET         /api/umzug/hochladen/<kennung>               -> umzug_hochladen_stand
  PUT         /api/umzug/hochladen/<kennung>               -> umzug_hochladen_stueck
  GET         /api/umzug/importordner                      -> umzug_importordner
  POST        /api/umzug/pruefen                           -> umzug_pruefen
  POST        /api/umzug/uebernehmen                       -> umzug_uebernehmen

  Ein .nkfix ist eine Sicherung (backup.py) und zugleich das Paket für den
  Weg auf einen anderen Rechner. Hochladen, Prüfen und Übernehmen sind vor
  der Einrichtung offen (frische Installation, im Server-Betrieb mit dem
  Einmal-Code), danach nur angemeldet.

Stammdaten -- Immobilie, Wohnung, Mieter, Anbieter, Kostenart
--------------------------------------------------------------
  GET         /api/properties                              -> get_properties
  POST        /api/properties                              -> create_property
  DELETE,PUT  /api/properties/<int:id>                     -> update_delete_property
  GET         /api/properties/<int:property_id>/apartments -> get_apartments
  GET         /api/apartments                              -> get_all_apartments
  POST        /api/apartments                              -> create_apartment
  DELETE,PUT  /api/apartments/<int:id>                     -> update_delete_apartment
  GET         /api/tenants                                 -> get_tenants
  POST        /api/tenants                                 -> create_tenant
  DELETE,PUT  /api/tenants/<int:id>                        -> update_delete_tenant
  GET         /api/tenants/<int:id>/contract               -> get_tenant_contract
  GET         /api/tenants/<int:tenant_id>/export          -> export_tenant
  GET         /api/tenants/<int:tenant_id>/profiles        -> get_tenant_profiles
  GET         /api/tenants/<int:tenant_id>/profiles/percentages -> get_tenant_percentage_totals
  POST        /api/tenants/<int:tenant_id>/profiles        -> save_tenant_profiles
  GET         /api/tenants/<int:tenant_id>/haushaltsgroessen -> get_haushaltsgroessen
  POST        /api/tenants/<int:tenant_id>/haushaltsgroessen -> save_haushaltsgroesse
  GET         /api/tenants/<int:tenant_id>/zeitraumvorschlag -> get_zeitraumvorschlag
  DELETE      /api/haushaltsgroessen/<int:id>              -> delete_haushaltsgroesse
  GET         /api/tenants/<int:tenant_id>/co2_erstattungen -> get_co2_erstattungen
  POST        /api/tenants/<int:tenant_id>/co2_erstattungen -> save_co2_erstattung
  DELETE      /api/co2_erstattungen/<int:id>               -> delete_co2_erstattung
  GET         /api/tenants/<int:tenant_id>/vorauszahlungen -> get_vorauszahlungen
  POST        /api/tenants/<int:tenant_id>/vorauszahlung_soll -> save_vorauszahlung_soll
  DELETE      /api/vorauszahlung_soll/<int:id>             -> delete_vorauszahlung_soll
  GET         /api/tenants/<int:tenant_id>/kaltmiete       -> get_kaltmiete
  GET         /api/tenants/<int:tenant_id>/miete           -> get_miete
  POST        /api/tenants/<int:tenant_id>/kaltmiete_soll  -> save_kaltmiete_soll
  DELETE      /api/kaltmiete_soll/<int:id>                 -> delete_kaltmiete_soll
  GET         /api/fristen                                 -> get_fristen
  GET         /api/fristen.ics                             -> get_fristen_ics
  GET         /api/providers                               -> get_providers
  POST        /api/providers                               -> create_provider
  DELETE      /api/providers/<int:id>                      -> delete_provider
  GET         /api/categories                              -> get_categories
  POST        /api/categories                              -> create_category
  PUT         /api/categories/<int:id>                     -> update_category
  DELETE      /api/categories/<int:id>                     -> delete_category
  GET         /api/categories/<int:id>/eintraege           -> get_category_eintraege
  POST        /api/categories/<int:id>/zuruecksetzen       -> reset_category_eintraege
  GET         /api/categories-vorschlaege                  -> get_nummernvorschlaege

  Vier Wege tragen ``DELETE`` und ``PUT`` auf derselben Adresse
  (``update_delete_*``). Das ist gewachsen, nicht entworfen: die Funktion
  verzweigt innen auf ``request.method``.

Zaehler und Staende
-------------------
  GET         /api/meters                                  -> get_meters
  POST        /api/meters                                  -> create_meter
  PUT         /api/meters/<int:id>                         -> update_meter
  POST        /api/meters/<int:id>/wechsel                 -> zaehlerwechsel
  GET         /api/eichfrist                               -> eichfrist_vorschlag
  DELETE      /api/meters/<int:id>                         -> delete_meter
  GET         /api/readings                                -> get_readings
  POST        /api/readings                                -> create_reading
  PUT         /api/readings/<int:id>                       -> update_reading
  DELETE      /api/readings/<int:id>                       -> delete_reading
  POST        /api/readings/check_plausibility             -> check_plausibility

  ``check_plausibility`` speichert nichts. Sie sagt vor dem Speichern, ob ein
  Stand zum Vorgaenger passt -- ein Zaehler, der rueckwaerts laeuft, ist meist
  ein Zahlendreher und kein Defekt.

  ``export_tenant`` (NK-078) stellt die Auskunft des Mietverhaeltnisses als
  ZIP: JSON-Auszug der Zeilen plus die Dateien (Mietvertrag, Abrechnungen,
  Lesenachweise). Die Loeschung ueber ``update_delete_tenant`` traegt
  denselben Umfang: sie nimmt die Dateien mit und berichtet, welche weg sind
  und welche im Belegordner schon fehlten. Lesungen bleiben bewusst (D-82).

Rechnungen und Belege
---------------------
  GET         /api/invoices                                -> get_invoices
  POST        /api/invoices                                -> create_invoice
  GET         /api/invoices/zeitleiste                     -> zeitleiste_route
  PUT         /api/invoices/<int:id>                       -> update_invoice
  DELETE      /api/invoices/<int:id>                       -> delete_invoice
  GET         /api/invoice_documents                       -> get_invoice_documents
  POST        /api/invoice_documents                       -> create_invoice_document
  PUT         /api/invoice_documents/<int:doc_id>          -> update_invoice_document
  DELETE      /api/invoice_documents/<int:doc_id>          -> delete_invoice_document

  Zwei verschiedene Dinge mit aehnlichem Namen: ``invoices`` sind die Betraege,
  mit denen gerechnet wird, ``invoice_documents`` die PDFs und Fotos dazu auf
  dem NAS.

Abrechnung -- der Weg von den Rechnungen zum Schreiben an den Mieter
---------------------------------------------------------------------
  GET         /api/billing/suggestions                     -> billing_suggestions
  POST        /api/billing/preflight                       -> billing_preflight
  POST        /api/billing/generate                        -> generate_bill
  POST        /api/billing/finalize                        -> finalize_bill
  GET         /api/billing/reports                         -> get_all_billing_reports
  GET         /api/billing/reports/<int:id>/details        -> get_billing_report_details
  GET         /api/billing/reports/<int:id>/belege         -> get_billing_report_belege
  GET         /api/billing/reports/<int:id>/positionen.csv -> get_billing_report_csv
  GET         /api/properties/<int:property_id>/anschreiben -> get_anschreiben_vorlage
  PUT         /api/properties/<int:property_id>/anschreiben -> setze_anschreiben_vorlage
  DELETE      /api/properties/<int:property_id>/anschreiben -> loesche_anschreiben_vorlage
  GET         /api/billing/reports/<int:id>/korrektur/vorschau -> korrektur_vorschau
  POST        /api/billing/reports/<int:id>/korrektur      -> korrigiere_billing_report
  GET         /api/billing/reports/<int:id>/download       -> download_billing_report
  POST        /api/billing/reports/<int:id>/zustellung     -> zustellung_melden
  DELETE      /api/billing/reports/<int:id>                -> delete_billing_report
  GET         /api/billing/interpolation-audit             -> get_interpolation_audit
  GET         /api/tenants/<int:id>/billing_reports        -> get_tenant_billing_reports

  Die Reihenfolge ist die des Bildschirms: ``suggestions`` schlaegt Zeitraeume
  vor, ``preflight`` warnt vor fehlenden Daten, ``generate`` rechnet (siehe
  ``billing_engine.py``), ``finalize`` schreibt das PDF fest und legt es ab.
  Erst ``finalize`` erzeugt einen Bericht, den es danach zu holen und zu
  loeschen gibt.

Zahlungen -- Vorauszahlungen des Mieters
----------------------------------------
  GET         /api/payments                                -> get_payments
  POST        /api/payments                                -> add_payment
  DELETE      /api/payments/bulk                           -> bulk_delete_payments
  DELETE      /api/payments/<int:id>                       -> delete_payment

  ``/bulk`` steht bewusst vor ``/<int:id>`` in dieser Liste, obwohl die
  Reihenfolge fuer Flask egal ist: ``bulk`` ist kein ``int`` und kann die
  Regel darunter nicht verdecken.

Auswertung
----------
  GET         /api/analytics/building/<int:property_id>    -> analytics_building
  GET         /api/analytics/apartment/<int:apartment_id>  -> analytics_apartment
  GET         /api/analytics/data-quality/<int:property_id> -> analytics_data_quality
  POST        /api/analytics/beispiel-immobilie            -> beispielimmobilie_route
  DELETE      /api/analytics/beispiel-immobilie            -> beispielimmobilie_entfernen

  ``data-quality`` bewertet nicht Kosten, sondern die Daten selbst: fehlende
  Staende, Luecken in den Mietverhaeltnissen, Rechnungen ohne Beleg. Die
  Beispielimmobilie (NK-141) legt ein kleines Haus an, in dem alle Zustaende
  und eine Warnung sichtbar sind -- fuer den ersten Blick.
"""

import os
import re
import io
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from nebenkostenfix import zeit
from nebenkostenfix import eichfrist
from flask import Flask, jsonify, make_response, request, send_file
import click
import json
import tempfile
from nebenkostenfix import uploads
from nebenkostenfix import verschluesselung
from flask.json.provider import DefaultJSONProvider
from dotenv import load_dotenv
from nebenkostenfix.geld import NULL, runde
from nebenkostenfix import betrkv
from nebenkostenfix import abrechnungsart
from nebenkostenfix.rechenkern import einheit_fuer, ueberschneidende_rechnungen
from nebenkostenfix import doppelte_rechnung
from nebenkostenfix import mietverhaeltnis_doppelt
from nebenkostenfix.betrkv import EINHEITEN_ZAEHLER
from nebenkostenfix import hausgeld
from nebenkostenfix import mieter_daten
from nebenkostenfix import beispielimmobilie
from nebenkostenfix import zeitleiste
# Phase 58: `anschrift` als Modulname waere in den Routen zu nah an
# den gleichnamigen Feldern; der Plural sagt, dass es der Kern ist.
from nebenkostenfix import anschrift as anschriften
from nebenkostenfix.zeitraum import ein_jahr_nach, grenze, letzter_tag, tage
from nebenkostenfix.frist import frist_status, einwendungsfrist, zustellwarnung
from nebenkostenfix.heizung import (
    ABLESUNG, ABLESUNGSARTEN, HEIZUNG, VERBUNDEN, WARMWASSER,
    WW_ZAEHLER, KOSTENARTEN as HEIZKOSTENARTEN,
    FERNABLESBAR_UNBEKANNT,
    HeizungsFehler, pruefe_anteil, pruefe_fernablesbar, pruefe_kostenart,
    pruefe_versorgungsart, pruefe_warmwasserweg,
)
from nebenkostenfix.models import db, User, Property, Apartment, Tenant, Haushaltsgroesse, CO2Erstattungsantrag, CostCategory, CostInvoice, Meter, MeterReading, TenantCostProfile, InvoiceDocument, Provider, TenantBillingReport, BillingReportCategory, BillingReportVersion, AnschreibenVorlage, Vermieterdaten, Heizungsanlage, Payment, VorauszahlungSoll, KaltmieteSoll
from nebenkostenfix.girocode_generator import iban_pruefen, iban_saeubern, vermieter_art, vermieter_ausweis
from nebenkostenfix.abrechnung_version import schnappschuss, json_sicher, SOFTWARE_VERSION, REGEL_VERSION, aenderungen_seit, gleich_gerechnet, mit_heutigen_namen
from nebenkostenfix.anschreiben import ARTEN, PLATZHALTER, text_fuer, vorgabe
from nebenkostenfix.standardschluessel import abweichende_standards, wirksames_profil
from nebenkostenfix.lohnausweis import ARTEN as ARTEN_35A
from nebenkostenfix.anschreiben import anrede as anschreiben_anrede, saetze as anschreiben_saetze
from nebenkostenfix import vorauszahlung as vz
from nebenkostenfix.zahlungsstand import zahlungsstand
from nebenkostenfix import fristenkalender
from nebenkostenfix.ablage import Ablage
from nebenkostenfix.auth import init_auth
from nebenkostenfix.backup import init_backup
from nebenkostenfix.umzug import init_umzug
from nebenkostenfix.tabellenimport import ZAHLUNGSARTEN, init_tabellenimport
from nebenkostenfix.hilfe import init_hilfe
from nebenkostenfix.pdf_layout import (
    aus_einstellungen as pdf_layout_aus_einstellungen,
    aus_schnappschuss as pdf_layout_aus_schnappschuss, init_pdf_layout)
from nebenkostenfix.jahresabrechnung import init_jahresabrechnung
from nebenkostenfix.kategorien import init_kategorien
from flask_migrate import Migrate
from contextlib import contextmanager
from nebenkostenfix.validation import Eingabe, EingabeFehler, init_validation, kostenprofile, zahlenschluessel
from nebenkostenfix.zaehlerkette import ausserhalb_der_kette, loeschen_verschiebt_den_wechsel
from nebenkostenfix.nutzung import VORGABE as NUTZUNG_VORGABE
from nebenkostenfix.fehler import init_fehlerbehandlung, protokoll
from datetime import datetime, timedelta, date

# Load environment variables from .env file
load_dotenv()

UPLOAD_VORGABE_MB = 32


def max_upload_bytes(rohwert=None):
    """Wie gross ein Anfragerumpf hoechstens sein darf, in Bytes (NK-029).

    Liest MAX_UPLOAD_MB. Ein unbrauchbarer Wert (leer, Text, 0, negativ)
    faellt auf die Vorgabe zurueck statt den Start abzubrechen: ein Tippfehler
    in der .env soll keine laufende Instanz lahmlegen, und ein zu grosszuegiges
    Limit ist harmloser als gar keine Anwendung.
    """
    if rohwert is None:
        rohwert = os.environ.get('MAX_UPLOAD_MB', '')
    try:
        megabyte = int(str(rohwert).strip())
    except (TypeError, ValueError):
        megabyte = UPLOAD_VORGABE_MB
    if megabyte < 1:
        megabyte = UPLOAD_VORGABE_MB
    return megabyte * 1024 * 1024


class GeldJSON(DefaultJSONProvider):
    """Decimal geht als Zahl ueber die JSON-Grenze, nicht als Text (NK-036).

    Flask gibt ein Decimal von sich aus als String aus ("12.34" statt 12.34).
    Das waere hier still gefaehrlich: static/app.js rechnet an 37 Stellen mit
    diesen Feldern, und in JavaScript ergibt "12.34" + "5.00" nicht 17.34,
    sondern "12.345.00". Kein Test wuerde das bemerken, es gibt keine
    JS-Tests -- der Vermieter saehe einfach falsche Zahlen im Dashboard.

    Die Umwandlung verliert nichts: jeder Betrag, der hier vorbeikommt, ist
    vorher auf Cent gerundet worden (R-NUM-01), und ein double traegt
    zwei Nachkommastellen bis weit jenseits jeder Hausverwaltung exakt.
    Gerechnet wird trotzdem nirgends in float -- nur angezeigt.
    """

    @staticmethod
    def default(o):
        if isinstance(o, Decimal):
            return float(o)
        return DefaultJSONProvider.default(o)


app = Flask(__name__)
app.json = GeldJSON(app)

# Datenordner und Datenbank (NK-132, D-90): ein Ordner DATA_DIR fuer
# Datenbank, Belege, Sicherungen und Schluessel. Ohne DATABASE_URL liegt die
# SQLite-Datei darin; die .env ist dafuer nicht mehr noetig.
from nebenkostenfix import datenordner
from nebenkostenfix import vermieter_logo
from nebenkostenfix import aktualisierung
from nebenkostenfix import einstellungen
from nebenkostenfix import haftung
from nebenkostenfix import marke
from nebenkostenfix import drittlizenzen
from nebenkostenfix import zugriffsschluessel
import platform
from nebenkostenfix.aktualisierung import AktualisierungsFehler
if not (os.environ.get('DATABASE_URL') or '').strip() or \
        (os.environ.get('DATA_DIR') or '').strip():
    datenordner.anlegen()
app.config['SQLALCHEMY_DATABASE_URI'] = datenordner.datenbank_url()
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Groessenlimit fuer Uploads (NK-029). Ohne den Wert nimmt Flask jeden Rumpf
# entgegen; acht Routen lesen Dateien, ein 800-MB-Video wuerde durchlaufen und
# im Belegordner landen. Werkzeug bricht die Anfrage schon an der
# Content-Length ab, der Rumpf wird also gar nicht erst gelesen.
app.config['MAX_CONTENT_LENGTH'] = max_upload_bytes()

# Initialize DB
db.init_app(app)


# SQLite im WAL-Modus (NK-076, E-3 → D-91): ein Prozess mit mehreren Threads
# (gunicorn --workers 1 --threads, unter Windows waitress) liest waehrend
# eines Schreibvorgangs weiter, statt "database is locked" zu melden. Der Modus
# steht danach in der Datei. SQLITE_JOURNAL=delete schaltet ihn ab -- noetig
# nur, wenn die Datei auf einer Netzfreigabe liegt, die mehrere Rechner
# zugleich oeffnen (WAL braucht gemeinsamen Speicher auf einem Rechner).
def _sqlite_einstellen(verbindung, _eintrag):
    import sqlite3

    if not isinstance(verbindung, sqlite3.Connection):
        return
    modus = (os.environ.get('SQLITE_JOURNAL') or 'wal').strip().lower()
    if modus not in ('wal', 'delete'):
        modus = 'wal'
    zeiger = verbindung.cursor()
    try:
        zeiger.execute('PRAGMA busy_timeout=10000')
        zeiger.execute(f'PRAGMA journal_mode={modus}')
        zeiger.execute('PRAGMA synchronous=NORMAL' if modus == 'wal'
                       else 'PRAGMA synchronous=FULL')
    finally:
        zeiger.close()


from sqlalchemy import event as _sa_event  # noqa: E402
from sqlalchemy.engine import Engine as _SaEngine  # noqa: E402

_sa_event.listen(_SaEngine, 'connect', _sqlite_einstellen)

# Schemawanderungen (NK-024). Bis hierher stand am Ende dieser Datei ein
# blindes db.create_all(). Das legt fehlende Tabellen an und aendert nie eine
# bestehende Spalte: die erste Aktualisierung beim Betreiber haette seine
# Instanz zerlegt, ohne dass jemand es merkt.
#
# Absoluter Pfad statt 'migrations': Flask-Migrate loest den Namen gegen das
# Arbeitsverzeichnis auf, nicht gegen die Anwendung. Im Container stimmt beides
# zufaellig ueberein, bei einem Start aus einem anderen Verzeichnis nicht mehr.
#
# render_as_batch ist fuer SQLite Pflicht. SQLite kann kein ALTER TABLE zum
# Aendern oder Loeschen einer Spalte. Alembic baut dafuer im Batch-Modus eine
# neue Tabelle, kopiert die Zeilen und benennt um. Ohne das Flag erzeugt die
# naechste Wanderung, die eine Spalte anfasst, Code, der beim Betreiber
# abbricht, und gemerkt wird das erst dort.
WANDERUNGSVERZEICHNIS = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'migrations'
)

migrate = Migrate(app, db, directory=WANDERUNGSVERZEICHNIS, render_as_batch=True)

# Anmeldung und Zugangssperre (NK-019). Setzt SECRET_KEY fail-closed, haengt
# das deny-by-default before_request ein und registriert /login, /logout und
# das flask-users-CLI. Muss vor schema_aktualisieren() laufen, damit die
# Fehlermeldung zu einem fehlenden SECRET_KEY vor der DB-Arbeit kommt.
init_auth(app)

# Sichern und Zurueckholen (NK-025, Oberflaeche NK-077). Registriert das
# flask-backup-CLI und die vier Sicherungsrouten; beim Start passiert
# dadurch nichts.
init_backup(app)
# NK-164: Umzugspaket (.nkfix) exportieren und übernehmen.
init_umzug(app)
# NK-161: Import aus Excel/CSV und Tabellen-Erfassung.
init_tabellenimport(app)
# NK-158: Kurzanleitung als PDF.
init_hilfe(app)
# Layout der Abrechnungs-PDF: Blöcke, Reihenfolge, GiroCode, Vorschau.
init_pdf_layout(app)
# NK-160: Stand eines Abrechnungsjahres für den Assistenten.
init_jahresabrechnung(app)

# Kostenarten aufraeumen (NK-095). Wie init_backup nur ein CLI, beim Start
# passiert nichts. Muss vor schema_aktualisieren() stehen, damit der Befehl
# ueberhaupt registriert ist, wenn die Wanderung gleich darunter an Dubletten
# abbricht -- registriert heisst hier allerdings noch nicht erreichbar, siehe
# F-16 im Kopf von kategorien.py. Dafuer gibt es scripts/kostenarten.py.
init_kategorien(app)

# Eingabepruefung (NK-028). Registriert den errorhandler fuer EingabeFehler,
# damit ein raise in irgendeiner Route zu einer 400 mit deutschem Text wird,
# statt zu einer 500 mit Stapelabzug.
init_validation(app)

# Fehlerbehandlung und Protokoll (NK-030). Muss nach init_validation laufen,
# damit klar ist, was hier als letztes Netz haengt und was vorher schon
# abgefangen wird: EingabeFehler ist naeher an seiner Ausnahme als das
# Exception-Netz und gewinnt deshalb, egal in welcher Reihenfolge registriert
# wurde. Ab hier gibt es keine Antwort mehr ohne Text und keine abgebrochene
# Transaktion ohne rollback.
init_fehlerbehandlung(app)


@app.errorhandler(413)
def _upload_zu_gross(fehler):
    """Deutscher 413 statt der Flask-Standardseite (NK-029).

    Werkzeug wirft den Fehler auch, wenn ein einzelnes Formularfeld ueber
    max_form_memory_size (500 KB) liegt, nicht nur bei Dateien. Der Text nennt
    deshalb den Upload, nicht die Datei.
    """
    grenze_mb = app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)
    return jsonify({
        'error': f'Der Upload ist zu groß. Erlaubt sind höchstens {grenze_mb} MB.',
        'feld': None,
    }), 413


# Die Ablage im Datenordner (NK-132). ``nas_handler`` ist der alte Name und
# bleibt eine Version lang als Alias (mieter_daten, debug_routen, Tests).
ablage = Ablage()
nas_handler = ablage

def seed_database():
    """Legt den Katalog aus § 2 BetrKV an (NK-044, R-KAT-01; NK-117: 18 Eintraege).

    Bis hierher waren es acht frei benannte. Es fehlten Aufzug, Muell,
    Hauswart, Beleuchtung, Schornstein, Gartenpflege und Waeschepflege --
    lauter Posten, die in jeder zweiten Abrechnung stehen und die der
    Vermieter bisher von Hand nachtragen musste. Der Katalog steht in
    betrkv.py und nirgends sonst.

    Abgeglichen wird ueber die **Nummer**, nicht ueber den Namen. Eine
    Datenbank aus der Zeit davor traegt ihre Nummern seit der Wanderung
    c9a5d3f81e47: „Gebaeudeversicherung" ist dort Nr. 13. Ein Abgleich nach
    Namen wuerde daneben „Sach- und Haftpflichtversicherung" ins Haus holen --
    dieselbe Nummer, zwei Eintraege, und genau die Dublette, die NK-095
    beseitigt hat. Der gewachsene Name des Betreibers bleibt deshalb stehen;
    die amtliche Bezeichnung steht ohnehin in betrkv.bezeichnung().

    Der Name wird zusaetzlich geprueft, weil er eindeutig sein muss (NK-095).
    Zwei Eintraege mit derselben Nummer sind moeglich -- der alte Seed hatte
    „Abwasser" und „Niederschlagswasser", beide Nr. 3 --, zwei mit demselben
    Namen nicht.

    Seit NK-117 (D-72) traegt auch der Katalog zwei Eintraege unter Nr. 3.
    Der Schluessel ist darum die Nummer **und** ob die Kostenart das
    Niederschlagswasser meint: „Abwasser" deckt die Entwaesserung ab,
    „Regenwasser" das Niederschlagswasser. Eine Datenbank, die nur das
    Abwasser kennt, bekommt das Niederschlagswasser dazu -- eine, die beide
    hat, keine Dublette.
    """
    def schluessel(nr, name):
        return nr, betrkv.ist_niederschlag(name)

    vorhandene = {
        schluessel(nr, name) for (nr, name) in
        db.session.query(CostCategory.betrkv_nr, CostCategory.name).all()}
    vorhandene_namen = {
        name for (name,) in db.session.query(CostCategory.name).all()}

    for eintrag in betrkv.KATALOG:
        eigener = schluessel(eintrag['nr'], eintrag['name'])
        if eigener in vorhandene or eintrag['name'] in vorhandene_namen:
            continue
        db.session.add(CostCategory(
            name=eintrag['name'],
            allocation_method=eintrag['verteilung'],
            requires_meter=eintrag['zaehler'],
            betrkv_nr=eintrag['nr'],
        ))
        vorhandene.add(eigener)
        vorhandene_namen.add(eintrag['name'])
    db.session.commit()

# Basisrevision aus NK-024. Sie beschreibt models.py so, wie es beim Einfuehren
# von Alembic aussah. Eine bestehende Datenbank wird auf genau diese Revision
# gestempelt, nicht auf head: sie ist auf dem Stand von damals, und alles, was
# spaeter dazukommt, muss sie noch durchlaufen.
BASISREVISION = '63738d5329b4'


def schema_aktualisieren():
    """Bringt die Datenbank auf den neuesten Stand, ohne Daten anzutasten.

    Drei Faelle, und alle drei landen hier:

    - Leere Datenbank. Keine Tabellen, kein Stempel. upgrade() faehrt die
      Basisrevision und alles danach, legt also alles an.
    - Bestehende Datenbank aus der Zeit vor Alembic. Tabellen da, aber keine
      alembic_version. Die wird auf die Basisrevision gestempelt und sonst
      nicht angefasst. Das ist Kriterium 2 der Karte: die Instanz eines
      Betreibers wird bei einer Aktualisierung nicht neu aufgebaut.
    - Bereits gestempelte Datenbank. Nur die ausstehenden Wanderungen.

    Der Aufrufer haelt die Startsperre, siehe _startsperre().
    """
    from alembic.migration import MigrationContext
    from flask_migrate import stamp, upgrade
    from sqlalchemy import inspect

    if not os.path.isdir(WANDERUNGSVERZEICHNIS):
        # Ohne das Verzeichnis wirft Alembic "Path doesn't exist: migrations",
        # und wer das liest, sucht an der falschen Stelle. Es fehlt nicht die
        # Konfiguration, es fehlt ein Stueck des Pakets.
        raise RuntimeError(
            "Das Verzeichnis migrations/ fehlt. Es gehört ins Abbild und ins "
            "Repository (NK-024). Ohne es kann die Datenbank weder angelegt "
            "noch aktualisiert werden."
        )

    tabellen = set(inspect(db.engine).get_table_names())
    with db.engine.connect() as verbindung:
        gestempelt = MigrationContext.configure(verbindung).get_current_revision()

    if tabellen and gestempelt is None:
        stamp(revision=BASISREVISION)
        gestempelt = BASISREVISION
    if tabellen and gestempelt != _kopfrevision():
        vor_der_wanderung_sichern(gestempelt)
    upgrade()


def _kopfrevision():
    """Die neueste Revision, die diese Fassung mitbringt."""
    from alembic.script import ScriptDirectory

    konfiguration = app.extensions['migrate'].migrate.get_config()
    return ScriptDirectory.from_config(konfiguration).get_current_head()


def vor_der_wanderung_sichern(stand):
    """Automatische Sicherung vor jeder Wanderung (NK-081).

    Ein Update bringt neue Revisionen mit; beim ersten Start danach baut
    upgrade() die Datenbank um. Geht dabei etwas schief oder stellt sich die
    neue Version als die falsche heraus, liegt der Stand davor als ganz
    normale Sicherung (Datenbank und Belege) in der Liste der Einstellungen
    und laesst sich mit der alten Version einspielen. Scheitert die
    Sicherung, startet die Anwendung nicht -- lieber kein Start als eine
    umgebaute Datenbank ohne Rueckweg.
    """
    from nebenkostenfix import backup

    try:
        datei = backup.datenbankpfad(app)
    except backup.SicherungsFehler:
        return None  # Postgres im Entwicklerstapel: dort sichert der Betreiber
    if not datei.exists():
        return None
    try:
        archiv = backup.sicherung_erstellen(
            app, datenordner.sicherungsordner(), praefix='sicherung-vor-update')
    except (backup.SicherungsFehler, OSError) as fehler:
        raise RuntimeError(
            'Vor der Umstellung der Datenbank auf die neue Version ließ sich '
            f'keine Sicherung anlegen ({fehler}). Die Anwendung startet nicht, '
            'damit nichts ohne Rückweg umgebaut wird. Schaffen Sie Platz im '
            'Datenordner oder prüfen Sie die Schreibrechte.') from fehler
    app.logger.info('Vor der Wanderung von %s gesichert: %s (NK-081).', stand, archiv.name)
    return archiv


@contextmanager
def _startsperre():
    """Laesst nur einen Prozess gleichzeitig die Datenbank aufsetzen.

    gunicorn startet mit mehreren Arbeitern, und jeder faehrt diese Datei von
    oben durch. Ohne Sperre wandern alle gleichzeitig, was auf SQLite im besten
    Fall "database is locked" ergibt und im schlechteren eine halb gewanderte
    Datei. Auch seed_database() gehoert hier hinein: es liest erst und schreibt
    dann, und vier Arbeiter gleichzeitig legen die Kostenkategorien doppelt an
    (im Versuch mit vier Arbeitern gemessen, neun statt acht).

    Der zweite Prozess wartet, findet danach den Stempel und die Kategorien vor
    und hat nichts mehr zu tun.
    """
    # NK-151 (F-81): plattformneutral -- fcntl unter Linux, msvcrt unter
    # Windows. Bis hierher brach unter Windows schon der Import ab.
    from nebenkostenfix.dateisperre import dateisperre

    pfad = os.path.join(os.path.dirname(_datenbankdatei()) or '.', '.migration.lock')
    with dateisperre(pfad):
        yield


def _datenbankdatei():
    """Pfad der SQLite-Datei, fuer die Sperrdatei daneben."""
    uri = app.config.get('SQLALCHEMY_DATABASE_URI') or ''
    if uri.startswith('sqlite:///'):
        return uri[len('sqlite:///'):]
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nk')


def belege_migrieren():
    """Altbestand auf neutrale Dateinamen (NK-131). Scheitert die Wanderung,
    startet die Anwendung trotzdem: die Datenbank zeigt dann weiter auf die
    alten, vollstaendigen Dateien (siehe ablage_migration)."""
    from nebenkostenfix import ablage_migration

    if not os.path.isdir(nas_handler.nas_mount_path):
        return None
    try:
        return ablage_migration.migrieren(db.session, nas_handler.nas_mount_path)
    except Exception:
        db.session.rollback()
        app.logger.exception(
            'Umstellung der Belegablage auf neutrale Namen abgebrochen; die '
            'Belege bleiben unter ihren alten Namen erreichbar.')
        return None


def datenbestand_herrichten(belege: bool = True):
    """Schema, Katalog und Belegablage auf den Stand dieser Fassung bringen.

    Laeuft beim Start und nach dem Einspielen einer Sicherung (NK-165, F-86):
    ein aelteres Archiv -- die Sicherung vor einem Update, ein Umzugspaket
    von einem Rechner mit aelterer Version -- liesse die laufende Anwendung
    sonst mit neuem Code auf einem alten Schema zurueck. Unter der
    Startsperre, damit kein zweiter Prozess gleichzeitig wandert.

    ``belege=False`` nach dem Einspielen: das Archiv wird so zurueckgeholt,
    wie es war; alte Belegnamen stellt erst der naechste Start um (sie
    bleiben bis dahin erreichbar, NK-131).
    """
    with _startsperre():
        schema_aktualisieren()
        seed_database()
        if belege:
            belege_migrieren()


app.extensions['nk_herrichten'] = datenbestand_herrichten


_veraltet = datenordner.veraltete_variablen()
if _veraltet:
    app.logger.warning(
        'Veraltete Einstellungen gesetzt: %s. Seit NK-132 gibt es einen '
        'Datenordner DATA_DIR (Datenbank, Belege, Sicherungen); die alten '
        'Namen wirken nur noch eine Version lang.', ', '.join(_veraltet))
if datenordner.verwaister_nas_pfad():
    app.logger.warning(
        'NAS_MOUNT_PATH=%s ist kein Ordner und wird ignoriert; die Belege '
        'liegen in %s. Die Zeile kann aus der .env entfernt werden.',
        datenordner.verwaister_nas_pfad(), datenordner.belegordner())


with app.app_context():
    with _startsperre():
        schema_aktualisieren()
        seed_database()
        belege_migrieren()
        # NK-153 (D-89): nach Fristablauf endgueltig loeschen.
        _faellig = mieter_daten.abgelaufene_loeschen()
        if _faellig:
            app.logger.info('%d gesperrte Mietverhältnisse nach Ablauf der '
                            'Aufbewahrungsfrist gelöscht (NK-153).', _faellig)


@app.cli.command('belege-umstellen')
@click.option('--pruefen', is_flag=True,
              help='Probelauf: nur rechnen und Prüfsummen lesen, nichts ändern.')
def belege_umstellen_befehl(pruefen):
    """Belegablage auf neutrale Namen umstellen (NK-131).

    Läuft beim Start ohnehin; der Befehl ist für die Probe gegen eine Kopie
    des Bestands (Tor 0.8-S) und nennt nur Zahlen.
    """
    from nebenkostenfix import ablage_migration

    bericht = ablage_migration.migrieren(db.session, nas_handler.nas_mount_path,
                                         pruefen=pruefen)
    click.echo(json.dumps(bericht, ensure_ascii=False))

def _index_mit_kennung(basis_verz) -> str:
    """index.html mit Inhaltskennung hinter app.js und style.css (NK-140).

    Die Kennung wurde von Hand gepflegt („?v=26“) und nie erhöht -- ein
    Browser mit altem Cache zeigte die neue Oberfläche nicht. Jetzt
    rechnet der Server den sha256 der beiden Dateien (12 Zeichen) und
    setzt ihn ein: Ändert sich eine Datei, ändert sich die Kennung, und
    der Browser lädt neu. Ohne Änderung bleibt die Adresse gleich und der
    Cache gilt weiter.

    ``basis_verz`` ist der Static-Ordner; der Parameter hält die Funktion
    testbar -- der Wächtertest rechnet dieselbe Kennung in einem
    Probenverzeichnis nach.
    """
    import hashlib

    html = (Path(basis_verz) / 'index.html').read_text(encoding='utf-8')
    for name in ('app.js', 'style.css', 'umzug.js', 'formular.js'):
        datei = Path(basis_verz) / name
        if not datei.is_file():
            continue
        inhalte = datei.read_bytes()
        kennung = hashlib.sha256(inhalte).hexdigest()[:12]
        html = re.sub(rf'({re.escape(name)}\?v=)\w+', rf'\g<1>{kennung}',
                      html)
    return html


@app.route('/')
def index():
    return _index_mit_kennung(app.static_folder)

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({'status': 'ok', 'message': 'NebenkostenFix läuft.'}), 200

# Die Entwicklerroute POST /api/debug/reset_db steht seit NK-040 in
# debug_routen.py, und .dockerignore haelt diese Datei aus dem Abbild heraus.
# R-DSGVO-01 verlangt, dass ein Reset-Endpunkt im Auslieferungsbuild nicht
# existiert -- nicht, dass er per Flag ausgeschaltet ist. Fehlt das Modul,
# faehrt die Anwendung ohne die Route weiter; im Entwicklungsstapel liegt das
# Arbeitsverzeichnis als Volume im Container, dort ist sie da.
try:
    from nebenkostenfix import debug_routen
except ImportError:
    # Kein ``pass``: dass die Entwicklerroute fehlt, ist der Normalfall im
    # Auslieferungsbuild und kein Fehler -- aber wer im Entwicklungsstapel
    # vergeblich auf sie zugreift, soll den Grund im Protokoll finden und
    # nicht bei der Route suchen, die es nie gab (NK-042).
    protokoll.debug(
        'debug_routen nicht vorhanden -- POST /api/debug/reset_db ist in '
        'diesem Build nicht angemeldet (NK-040, R-DSGVO-01).')
else:
    debug_routen.registriere(app, seed_database=seed_database, nas_handler=nas_handler)

# --- Property Routes ---
@app.route('/api/properties', methods=['GET'])
def get_properties():
    from nebenkostenfix.zeitraumvorschlag import jahresbeginn, jahresbeginn_text
    properties = Property.query.all()
    result = []
    for p in properties:
        monat, tag, quelle = jahresbeginn(p)
        result.append({
            'id': p.id,
            'name': p.name,
            'is_standalone': p.is_standalone,
            # D-114: wirksamer Beginn des Abrechnungsjahres und woher er kommt.
            'abrechnungsjahr_beginn': jahresbeginn_text(monat, tag),
            'abrechnungsjahr_quelle': quelle,
            # NK-159: das Beispiel zählt in keiner Kennzahl der Übersicht.
            'ist_beispiel': beispielimmobilie.ist_beispiel(p),
        })
    return jsonify(result), 200


# Haus-, Wohnungs- und Anbietername folgen ihrer Spalte (String(100)) wie der
# Mietername; SQLite setzt die Laenge nicht durch, die Pruefung muss es tun.
HAUSNAME_MAX = Property.__table__.c.name.type.length
WOHNUNGSNAME_MAX = Apartment.__table__.c.name.type.length
ANBIETERNAME_MAX = Provider.__table__.c.name.type.length


def _name_beim_bearbeiten(eingabe, bisher: str | None, maxlaenge: int) -> str:
    """Der Name aus einem PUT, gegen die Spaltenlaenge geprueft.

    Bis zur Angleichung an die Spalte liess die Pruefung 200 Zeichen zu,
    SQLite speicherte sie. Die Formulare schicken den Namen bei jeder
    Aenderung mit; ein unveraenderter Altname darf deshalb bleiben, sonst
    liesse sich so ein Datensatz nicht mehr bearbeiten. Nur ein neuer Name
    muss in die Spalte passen.
    """
    unveraendert = eingabe.text('name') == (bisher or '').strip()
    return eingabe.text('name', pflicht=True,
                        maxlaenge=None if unveraendert else maxlaenge)


@app.route('/api/properties', methods=['POST'])
def create_property():
    from nebenkostenfix.zeitraumvorschlag import jahresbeginn_aus_text
    eingabe = Eingabe.aus_request()
    name = eingabe.text('name', pflicht=True, maxlaenge=HAUSNAME_MAX)
    if name == beispielimmobilie.NAME:
        return jsonify({'error': beispielimmobilie.NAME_VERGEBEN}), 400
    new_prop = Property(
        name=name,
        is_standalone=eingabe.wahrheit('is_standalone'),
        abrechnungsjahr_beginn=jahresbeginn_aus_text(eingabe.text('abrechnungsjahr_beginn', maxlaenge=10)),
    )
    db.session.add(new_prop)
    db.session.commit()
    return jsonify({'message': 'Property created successfully', 'id': new_prop.id}), 201

# Was ohne Kaskade an Immobilie bzw. Wohnung haengt: Rechnungen und Belege
# sind Buchungsbelege, Zaehler samt Lesungen Messhistorie (D-82). Beides
# loescht man bewusst, nicht nebenbei mit dem Haus oder der Wohnung.
_AM_HAUS = ((CostInvoice, 'Rechnung', 'Rechnungen'),
            (InvoiceDocument, 'Beleg', 'Belege'),
            (Meter, 'Zähler', 'Zähler'),
            (Heizungsanlage, 'Heizungsanlage', 'Heizungsanlagen'))
_AN_DER_WOHNUNG = ((CostInvoice, 'Rechnung', 'Rechnungen'),
                   (Meter, 'Zähler', 'Zähler'))


def _loeschhindernis(einheit: str, arten, **bezug) -> str | None:
    """Der Satz, wenn noch etwas ohne Kaskade dazugehoert, sonst None.

    Zaehlt je Art, was ``bezug`` (``property_id=`` oder ``apartment_id=``)
    traegt: „… solange noch Folgendes zu ihr gehört: 2 Rechnungen und 1 Zähler.“
    """
    teile, belege = [], False
    for modell, eins, viele in arten:
        anzahl = modell.query.filter_by(**bezug).count()
        if anzahl:
            teile.append(f'{anzahl} {eins if anzahl == 1 else viele}')
            belege = belege or modell in (CostInvoice, InvoiceDocument)
    if not teile:
        return None
    was = teile[0] if len(teile) == 1 else ', '.join(teile[:-1]) + ' und ' + teile[-1]
    satz = f'{einheit} kann nicht gelöscht werden, solange noch Folgendes zu ihr gehört: {was}.'
    if belege:
        # Sonst loescht man Buchungsbelege, nur um das Haus loszuwerden.
        satz += (' Rechnungen und Belege unterliegen selbst der Aufbewahrungspflicht '
                 '(§ 147 AO, § 257 HGB). Löschen Sie sie erst, wenn deren Frist abgelaufen ist.')
    return satz


@app.route('/api/properties/<int:id>', methods=['PUT', 'DELETE'])
def update_delete_property(id):
    from nebenkostenfix.zeitraumvorschlag import jahresbeginn_aus_text
    prop = Property.query.get_or_404(id)
    if request.method == 'DELETE':
        # Dieselbe Frist wie beim Loeschen eines Mieters (NK-153). Sie zuerst:
        # sonst loescht der Vermieter eine Rechnung und scheitert danach doch.
        mieter = [t for wohnung in prop.apartments for t in wohnung.tenants]
        sperre = mieter_daten.sperrmeldung(f'Die Immobilie „{prop.name}“', mieter)
        if sperre:
            return jsonify({'error': sperre}), 409
        # Ohne diese Pruefung endete das in einem IntegrityError (500) oder
        # in verwaisten Zeilen, die eine neue Immobilie ueber die ID erbte.
        hindernis = _loeschhindernis(f'Die Immobilie „{prop.name}“', _AM_HAUS,
                                     property_id=prop.id)
        if hindernis:
            return jsonify({'error': hindernis}), 409
        mieter_daten.alle_endgueltig_loeschen(mieter)
        # Die Vorlage ist Text, kein Beleg: sie geht mit, statt liegen zu
        # bleiben und der naechsten Immobilie mit derselben ID zu gehoeren.
        AnschreibenVorlage.query.filter_by(property_id=prop.id).delete()
        db.session.delete(prop)
        db.session.commit()
        return jsonify({'message': 'Property deleted'}), 200
    
    eingabe = Eingabe.aus_request()
    if eingabe.vorhanden('name'):
        name = _name_beim_bearbeiten(eingabe, prop.name, HAUSNAME_MAX)
        if name == beispielimmobilie.NAME and not beispielimmobilie.ist_beispiel(prop):
            return jsonify({'error': beispielimmobilie.NAME_VERGEBEN}), 400
        prop.name = name
    if eingabe.vorhanden('is_standalone'):
        prop.is_standalone = eingabe.wahrheit('is_standalone')
    if eingabe.vorhanden('abrechnungsjahr_beginn'):
        prop.abrechnungsjahr_beginn = jahresbeginn_aus_text(
            eingabe.text('abrechnungsjahr_beginn', maxlaenge=10))
    db.session.commit()
    return jsonify({'message': 'Property updated'}), 200

# --- Heizungsanlagen (NK-125): die Anlage als eigene Sache (NK-048) ---

def _anlage_zeile(anlage: 'Heizungsanlage') -> dict:
    """Eine Anlage, wie die Oberflaeche sie liest."""
    return {
        'id': anlage.id,
        'property_id': anlage.property_id,
        'name': anlage.name,
        'versorgt': anlage.versorgt,
        'verbrauchsanteil_prozent': anlage.verbrauchsanteil_prozent,
        'sonderfall_70': anlage.sonderfall_70,
        'warmwasser_weg': anlage.warmwasser_weg,
        'warmwasser_kwh': (float(anlage.warmwasser_kwh)
                           if anlage.warmwasser_kwh is not None else None),
        'warmwasser_volumen_m3': (float(anlage.warmwasser_volumen_m3)
                                  if anlage.warmwasser_volumen_m3 is not None
                                  else None),
        'warmwasser_temperatur_c': (float(anlage.warmwasser_temperatur_c)
                                    if anlage.warmwasser_temperatur_c is not None
                                    else None),
        'brennstoff_menge': (float(anlage.brennstoff_menge)
                             if anlage.brennstoff_menge is not None else None),
        'heizwert_kwh': (float(anlage.heizwert_kwh)
                         if anlage.heizwert_kwh is not None else None),
    }


def _dezimalfeld(eingabe, feld):
    """Eine Menge als Decimal oder None — fuer die Numeric-Spalten.

    ``kommazahl`` liest den Text; damit die Datenbank die versprochene
    Genauigkeit haelt (kein Float-Rest in einer Mengenspalte), geht der
    Wert ueber den Text in ein Decimal.
    """
    wert = eingabe.kommazahl(feld, min_wert=0.000001)
    return None if wert is None else Decimal(str(wert))


@app.route('/api/properties/<int:property_id>/heizungsanlagen', methods=['GET'])
def get_heizungsanlagen(property_id):
    """Die Anlagen einer Immobilie (NK-125)."""
    Property.query.get_or_404(property_id)
    anlagen = Heizungsanlage.query.filter_by(
        property_id=property_id).order_by(Heizungsanlage.id).all()
    return jsonify([_anlage_zeile(a) for a in anlagen])


def _anlage_aus_eingabe(eingabe, anlage: 'Heizungsanlage', property_id=None):
    """Nimmt die Felder des Anlagen-Dialogs, geprueft in heizung.py.

    Die Pruefregeln des § 7 Abs. 1 (Rahmen 50 bis 70, Sonderfall zwingend
    70) und des § 9 (der Weg nur an der verbundenen Anlage, seine Mengen
    positiv, die Temperatur ueber der Kaltwassergrenze) stehen im Fachmodul
    und nicht hier — dieselbe Regel wie beim Rechenkern: das Gesetz an
    einem Ort. Nur die Uebersetzung in den Fehlerkanal der Oberflaeche
    (EingabeFehler mit Feldnamen) geschieht hier.
    """
    def gesetzlich(aufruf, feld):
        try:
            return aufruf()
        except HeizungsFehler as fehler:
            raise EingabeFehler(str(fehler), feld) from fehler

    anlage.name = eingabe.text('name', pflicht=True, maxlaenge=100)
    anlage.versorgt = gesetzlich(
        lambda: pruefe_versorgungsart(
            eingabe.text('versorgt', pflicht=True)), 'versorgt')
    sonderfall = eingabe.wahrheit('sonderfall_70')
    anteil = eingabe.ganzzahl('verbrauchsanteil_prozent', pflicht=True)
    anlage.verbrauchsanteil_prozent = gesetzlich(
        lambda: pruefe_anteil(anteil, sonderfall), 'verbrauchsanteil_prozent')
    anlage.sonderfall_70 = sonderfall

    # Die Trennung (§ 9) gibt es nur an der verbundenen Anlage. Wird die
    # Anlage auf reine Heizung oder reines Warmwasser umgestellt, wandern
    # die Trennangaben fort — sonst stuende da ein Weg, der nie zur
    # Anwendung kaeme (derselbe CHECK wie in der Tabelle).
    if anlage.versorgt == VERBUNDEN:
        weg = eingabe.text('warmwasser_weg')
        if weg:
            anlage.warmwasser_weg = gesetzlich(
                lambda: pruefe_warmwasserweg(weg), 'warmwasser_weg')
            if anlage.warmwasser_weg == 'zaehler':
                anlage.warmwasser_kwh = _dezimalfeld(eingabe, 'warmwasser_kwh')
                if anlage.warmwasser_kwh is None:
                    raise EingabeFehler(
                        'Der Weg "Zähler" braucht die gemessene Wärmemenge '
                        'des Warmwassers in kWh.', 'warmwasser_kwh')
                anlage.warmwasser_volumen_m3 = None
                anlage.warmwasser_temperatur_c = None
            else:  # formel
                anlage.warmwasser_volumen_m3 = _dezimalfeld(
                    eingabe, 'warmwasser_volumen_m3')
                anlage.warmwasser_temperatur_c = _dezimalfeld(
                    eingabe, 'warmwasser_temperatur_c')
                if (anlage.warmwasser_volumen_m3 is None
                        or anlage.warmwasser_temperatur_c is None):
                    raise EingabeFehler(
                        'Der Weg "Formel" braucht das Warmwasservolumen in m³ '
                        'und die Warmwassertemperatur in Grad Celsius.',
                        'warmwasser_volumen_m3')
                anlage.warmwasser_kwh = None
        else:
            raise EingabeFehler(
                'Die verbundene Anlage braucht den Weg, mit dem die '
                'Wärmemenge des Warmwassers getrennt wird (§ 9 Abs. 2 '
                'HeizkostenV).', 'warmwasser_weg')
        anlage.brennstoff_menge = _dezimalfeld(eingabe, 'brennstoff_menge')
        if anlage.brennstoff_menge is None:
            raise EingabeFehler(
                'Die Trennung rechnet gegen den Gesamtverbrauch der Anlage. '
                'Tragen Sie die Brennstoffmenge des Zeitraums ein (Kilowattstunden '
                'von der Gasrechnung, Liter vom Lieferschein).', 'brennstoff_menge')
        anlage.heizwert_kwh = _dezimalfeld(eingabe, 'heizwert_kwh')
    else:
        anlage.warmwasser_weg = None
        anlage.warmwasser_kwh = None
        anlage.warmwasser_volumen_m3 = None
        anlage.warmwasser_temperatur_c = None
        anlage.brennstoff_menge = None
        anlage.heizwert_kwh = None

    if property_id is not None:
        anlage.property_id = property_id


@app.route('/api/properties/<int:property_id>/heizungsanlagen', methods=['POST'])
def create_heizungsanlage(property_id):
    """Legt eine Anlage an (NK-125)."""
    Property.query.get_or_404(property_id)
    eingabe = Eingabe.aus_request()
    anlage = Heizungsanlage(property_id=property_id)
    _anlage_aus_eingabe(eingabe, anlage)
    db.session.add(anlage)
    db.session.commit()
    return jsonify(_anlage_zeile(anlage)), 201


@app.route('/api/heizungsanlagen/<int:id>', methods=['PUT'])
def update_heizungsanlage(id):
    """Aendert eine Anlage (NK-125)."""
    anlage = Heizungsanlage.query.get_or_404(id)
    eingabe = Eingabe.aus_request()
    _anlage_aus_eingabe(eingabe, anlage)
    db.session.commit()
    return jsonify(_anlage_zeile(anlage))


@app.route('/api/heizungsanlagen/<int:id>', methods=['DELETE'])
def delete_heizungsanlage(id):
    """Loescht eine Anlage, solange nichts an ihr haengt (NK-125)."""
    anlage = Heizungsanlage.query.get_or_404(id)
    if anlage.invoices or Meter.query.filter_by(heizungsanlage_id=id).count():
        raise EingabeFehler(
            'An dieser Anlage hängen Rechnungen oder Zähler. Lösen Sie '
            'die Zuordnungen zuerst.', 'heizungsanlage')
    db.session.delete(anlage)
    db.session.commit()
    return jsonify({'message': 'gelöscht'})

# --- Apartment Routes ---
@app.route('/api/properties/<int:property_id>/apartments', methods=['GET'])
def get_apartments(property_id):
    apartments = Apartment.query.filter_by(property_id=property_id).all()
    result = []
    for a in apartments:
        result.append({
            'id': a.id,
            'name': a.name,
            'sqm': a.sqm,
            'is_active': a.is_active,
            'nutzungsart': a.nutzungsart,
            'selbstversorger': a.selbstversorger,
            'eigennutzung': a.eigennutzung,
            'heizung_gmodg': a.heizung_gmodg
        })
    return jsonify(result), 200

@app.route('/api/apartments', methods=['GET'])
def get_all_apartments():
    apartments = Apartment.query.all()
    result = []
    for apt in apartments:
        result.append({
            'id': apt.id,
            'name': apt.name,
            'sqm': apt.sqm,
            'property_id': apt.property_id,
            'property_name': apt.property.name,
            'nutzungsart': apt.nutzungsart,
            'selbstversorger': apt.selbstversorger,
            'eigennutzung': apt.eigennutzung,
            'heizung_gmodg': apt.heizung_gmodg
        })
    return jsonify(result)

@app.route('/api/apartments', methods=['POST'])
def create_apartment():
    eingabe = Eingabe.aus_request()
    name = eingabe.text('name', pflicht=True, maxlaenge=WOHNUNGSNAME_MAX)
    # Die drei Stammdaten aus NK-045 sind freiwillig: wer nichts sagt, bekommt
    # eine Wohnung, die er selbst nicht bewohnt und nicht selbst beheizt. Das
    # ist der Normalfall eines Vermieters.
    new_apartment = Apartment(
        property_id=eingabe.ganzzahl('property_id', pflicht=True),
        name=name,
        sqm=eingabe.kommazahl('sqm', pflicht=True, min_wert=0),
        nutzungsart=eingabe.nutzungsart(standard=NUTZUNG_VORGABE, einheit=name),
        selbstversorger=eingabe.wahrheit('selbstversorger'),
        eigennutzung=eingabe.wahrheit('eigennutzung'),
        heizung_gmodg=eingabe.wahrheit('heizung_gmodg')
    )
    db.session.add(new_apartment)
    db.session.commit()
    return jsonify({'message': 'Apartment created successfully', 'id': new_apartment.id}), 201

@app.route('/api/apartments/<int:id>', methods=['PUT', 'DELETE'])
def update_delete_apartment(id):
    apt = Apartment.query.get_or_404(id)
    if request.method == 'DELETE':
        # Dieselbe Frist wie beim Loeschen eines Mieters (NK-153); das
        # Beispielhaus hat erfundene Mieter und keine Sperre (NK-159). Die
        # Frist zuerst, wie bei der Immobilie.
        if not beispielimmobilie.ist_beispiel(apt.property):
            sperre = mieter_daten.sperrmeldung(f'Die Wohnung „{apt.name}“', apt.tenants)
            if sperre:
                return jsonify({'error': sperre}), 409
        # Sonst wurde der Zaehler still zum Unterzaehler ohne Wohnung, und die
        # Rechnung erbte die naechste neue Wohnung ueber die ID.
        hindernis = _loeschhindernis(f'Die Wohnung „{apt.name}“', _AN_DER_WOHNUNG,
                                     apartment_id=apt.id)
        if hindernis:
            return jsonify({'error': hindernis}), 409
        mieter_daten.alle_endgueltig_loeschen(apt.tenants)
        db.session.delete(apt)
        db.session.commit()
        return jsonify({'message': 'Apartment deleted'}), 200
    
    eingabe = Eingabe.aus_request()
    if eingabe.vorhanden('name'):
        apt.name = _name_beim_bearbeiten(eingabe, apt.name, WOHNUNGSNAME_MAX)
    if eingabe.vorhanden('sqm'):
        apt.sqm = eingabe.kommazahl('sqm', pflicht=True, min_wert=0)
    if eingabe.vorhanden('nutzungsart'):
        apt.nutzungsart = eingabe.nutzungsart(pflicht=True, einheit=apt.name)
    if eingabe.vorhanden('selbstversorger'):
        apt.selbstversorger = eingabe.wahrheit('selbstversorger')
    if eingabe.vorhanden('eigennutzung'):
        apt.eigennutzung = eingabe.wahrheit('eigennutzung')
    if eingabe.vorhanden('heizung_gmodg'):
        apt.heizung_gmodg = eingabe.wahrheit('heizung_gmodg')
    db.session.commit()
    return jsonify({'message': 'Apartment updated'}), 200

# --- Tenant Routes ---
@app.route('/api/tenants', methods=['GET'])
def get_tenants():
    # NK-153: gesperrte Mietverhaeltnisse (geloescht, Aufbewahrung laeuft)
    # erscheinen nur auf ausdruecklichen Wunsch (?gesperrte=1), dann allein.
    if request.args.get('gesperrte') == '1':
        tenants = Tenant.query.filter(Tenant.gesperrt_bis.isnot(None)).all()
    else:
        tenants = Tenant.query.filter(Tenant.gesperrt_bis.is_(None)).all()
    from nebenkostenfix.zeitraumvorschlag import abgerechnet_bis
    result = []
    for t in tenants:
        # F-127: dasselbe "abgerechnet bis" wie im Zeitraumvorschlag.
        bis = abgerechnet_bis(t)
        result.append({
            'id': t.id,
            'apartment_id': t.apartment_id,
            'name': t.name,
            'move_in_date': t.move_in_date.isoformat(),
            'move_out_date': t.move_out_date.isoformat() if t.move_out_date else None,
            'last_billed_until': bis.isoformat() if bis else None,
            'contract_path': t.contract_path,
            'apartment_name': t.apartment.name if t.apartment else 'Unknown',
            'property_name': t.apartment.property.name if t.apartment and t.apartment.property else 'Unknown',
            'gesperrt_bis': t.gesperrt_bis.isoformat() if t.gesperrt_bis else None,
            'anrede': t.anrede,
            # Phase 58 (Issue #35): beide Anschriften roh, wie sie stehen.
            # Welche gilt, entscheidet der Kern zum Zeitpunkt der Zustellung
            # -- die Liste soll beide zeigen koennen.
            'anschrift': t.anschrift,
            'zustellanschrift': t.zustellanschrift,
            'ist_beispiel': beispielimmobilie.ist_beispiel(
                t.apartment.property if t.apartment else None),
        })
    return jsonify(result), 200

def _anrede_aus(eingabe):
    """Die eigene Anrede des Mieters (NK-264); leer heißt neutraler Gruß."""
    return eingabe.text('anrede', standard='', maxlaenge=200).strip() or None


#: Grosszuegig fuer eine mehrzeilige Anschrift, eng genug, dass niemand
#: einen Aufsatz in den Briefkopf schreibt.
ANSCHRIFT_MAXLAENGE = 500


def _anschrift_aus(eingabe, feld):
    """Eine Anschrift aus dem Textfeld (Phase 58); leer heißt keine.

    Der Kern räumt Ränder und Leerzeilen aus, bevor etwas gespeichert
    wird: eine Leerzeile im Briefkopf hat niemand getippt, und ein Feld,
    in dem nur ein Umbruch steht, ist keine Anschrift.
    """
    # FormData schickt Umbrueche als \r\n, das Textfeld zaehlt sie als ein
    # Zeichen. Gezaehlt wird darum erst nach dem Angleichen.
    roh = (eingabe.text(feld, standard='') or '').replace('\r\n', '\n')
    if len(roh) > ANSCHRIFT_MAXLAENGE:
        raise EingabeFehler(
            f'Die Anschrift ist zu lang: {len(roh)} Zeichen, erlaubt sind '
            f'{ANSCHRIFT_MAXLAENGE}.', feld)
    return anschriften.saeubern(roh) or None


def _zustellanschrift(mieter, stichtag=None):
    """Die Anschrift, an die eine Abrechnung für diesen Mieter geht.

    Phase 58/59: Die Regel steht im Kern (``anschrift.fuer_zustellung``) --
    nach dem Auszug die hinterlegte Zustelladresse, sonst die der Wohnung.
    Hier wird nur der Stichtag gesetzt: der Tag, an dem das Blatt entsteht.
    Die Frist des § 556 Abs. 3 BGB läuft über den Zugang, deshalb hängt sie
    am Tag der Zustellung und nicht am Abrechnungszeitraum.
    """
    heute = stichtag or date.today()
    return anschriften.fuer_zustellung(
        mieter.anschrift, mieter.zustellanschrift,
        ausgezogen=anschriften.ist_ausgezogen(mieter.move_out_date, heute))


def _vorhandene_wohnung(eingabe, zuruecknehmen=False):
    """Die Wohnung aus ``apartment_id``, oder eine Absage am Feld.

    SQLite setzt den Fremdschluessel ohne PRAGMA foreign_keys nicht durch.
    Ein Mieter an einer freien Nummer stuende in keiner Wohnung, seine
    Vorauszahlungen brachen mit 500 ab, und die naechste Wohnung, die diese
    Nummer bekommt, erbte ihn samt Abrechnung und Zahlungen. Dasselbe Muster
    wie bei den Zahlungen ('Diesen Mieter gibt es nicht.').
    """
    wohnung = db.session.get(Apartment, eingabe.ganzzahl('apartment_id', pflicht=True))
    if wohnung is None:
        if zuruecknehmen:
            db.session.rollback()
        raise EingabeFehler('Die angegebene Wohnung gibt es nicht.', 'apartment_id')
    return wohnung


def _mietzeit_pruefen(einzug, auszug, feld='move_out_date', zuruecknehmen=False):
    """Absage, wenn der Auszug vor dem Einzug liegt (Befund vom 17.11.).

    Auszug am Tag des Einzugs ist erlaubt. ``feld`` ist das Feld, das die
    Anfrage verschoben hat: Wer nur den Einzug hinter einen gespeicherten
    Auszug schiebt, soll am Einzug hören, was nicht geht. Der Tabellenimport
    prüft dasselbe (``tabellenimport._zeile_mieter``).
    """
    if einzug is None or auszug is None or auszug >= einzug:
        return
    if zuruecknehmen:
        db.session.rollback()
    einzug_text, auszug_text = einzug.strftime('%d.%m.%Y'), auszug.strftime('%d.%m.%Y')
    if feld == 'move_in_date':
        raise EingabeFehler(
            f'Das Einzugsdatum ({einzug_text}) liegt nach dem Auszug '
            f'({auszug_text}). Bitte das Auszugsdatum mit ändern oder leeren.',
            feld)
    raise EingabeFehler(
        f'Das Auszugsdatum ({auszug_text}) liegt vor dem Einzug '
        f'({einzug_text}). Auszug am Tag des Einzugs geht, früher nicht.',
        feld)


def _ueberschneidungshinweis(eingabe, mieter, vorher=None):
    """Hinweis auf gleichzeitige Mietverhältnisse der Wohnung: ``(Text, erst fragen?)``.

    Dasselbe Muster wie ``_dublettenhinweis``: Gefragt wird nur, wer
    ``ueberschneidung_fragen`` mitschickt, also die Oberfläche; sie bestätigt
    mit ``trotzdem``. Alle anderen speichern wie bisher und finden den Text als
    ``hinweis`` in der Antwort. ``vorher`` ist der Stand vor dem Ändern.
    """
    if eingabe.wahrheit('trotzdem'):
        return '', False
    text = mietverhaeltnis_doppelt.meldung(
        mieter, mietverhaeltnis_doppelt.neue_ueberschneidungen(mieter, vorher))
    return text, bool(text) and eingabe.wahrheit('ueberschneidung_fragen')


# Der Mietername folgt der Spalte tenants.name (String(100)); SQLite setzt
# die Laenge nicht durch, die Pruefung muss es tun.
MIETERNAME_MAX = Tenant.__table__.c.name.type.length


@app.route('/api/tenants', methods=['POST'])
def create_tenant():
    eingabe = Eingabe.aus_request()
    wohnung = _vorhandene_wohnung(eingabe)
    name = eingabe.text('name', pflicht=True, maxlaenge=MIETERNAME_MAX)
    einzug = eingabe.datum('move_in_date', pflicht=True)
    auszug = eingabe.datum('move_out_date')
    _mietzeit_pruefen(einzug, auszug)

    new_tenant = Tenant(
        apartment_id=wohnung.id,
        name=name,
        move_in_date=einzug,
        move_out_date=auszug,
        last_billed_until=eingabe.datum('last_billed_until'),
        anrede=_anrede_aus(eingabe),
        anschrift=_anschrift_aus(eingabe, 'anschrift'),
        zustellanschrift=_anschrift_aus(eingabe, 'zustellanschrift'),
    )
    # Vor dem Speichern und vor der Ablage des Vertrags: eine Rückfrage
    # hinterlässt nichts.
    hinweis, fragen = _ueberschneidungshinweis(eingabe, new_tenant)
    if fragen:
        return jsonify({'error': f'{hinweis} Trotzdem speichern?', 'nachfrage': True}), 409
    db.session.add(new_tenant)
    db.session.flush() # get id

    vertrag = eingabe.datei('contract_file')
    if vertrag:
        contract_path = nas_handler.save_tenant_contract(vertrag, wohnung.property.name, wohnung.name, new_tenant.name)
        new_tenant.contract_path = contract_path

    db.session.commit()
    antwort = {'message': 'Tenant created successfully', 'id': new_tenant.id}
    if hinweis:
        antwort['hinweis'] = hinweis
    return jsonify(antwort), 201

@app.route('/api/tenants/<int:tenant_id>/export', methods=['GET'])
def export_tenant(tenant_id):
    """Auskunft fuer ein Mietverhaeltnis (NK-078, DSGVO Art. 15).

    Ein ZIP: die JSON-Auskunft mit allen Zeilen zum Mieter und die Dateien
    dazu (Mietvertrag, Abrechnungen, Lesenachweise). Das liefert mieter_daten;
    diese Route haelt nur das HTTP dazu.
    """
    tenant = Tenant.query.get_or_404(tenant_id)
    zip_bytes, _inhalt = mieter_daten.export_erstellen(tenant)
    return send_file(
        io.BytesIO(zip_bytes),
        mimetype='application/zip',
        as_attachment=True,
        download_name=f"mieter-export-{tenant_id}.zip",
    )


def _gesperrt_text(mieter, folge):
    """Die Absage fuer ein gesperrtes Mietverhaeltnis, sonst ``None``.

    Gesperrt heisst: geloescht und nur noch zur Aufbewahrung gespeichert
    (``gesperrt_bis`` gesetzt, NK-153, D-89). ``folge`` sagt, was deshalb
    nicht mehr geht, als ganzer Satz. Der Wortlaut ist derselbe wie bei
    add_payment, ``_abrechnungsauftrag`` und ``_korrektur_gesperrt``; die
    bleiben, wie sie sind.
    """
    if mieter.gesperrt_bis is None:
        return None
    return ('Dieses Mietverhältnis ist gelöscht und nur noch zur Aufbewahrung '
            f'bis {mieter.gesperrt_bis:%d.%m.%Y} gesperrt gespeichert. {folge}')


@app.route('/api/tenants/<int:id>', methods=['PUT', 'DELETE'])
def update_delete_tenant(id):
    tenant = Tenant.query.get_or_404(id)
    if request.method == 'DELETE':
        # NK-078: die Dateien gehoeren zur Loeschung -- ein geloeschter
        # Mieter mit Mietvertrag im Belegordner ist nicht geloescht.
        bericht = mieter_daten.loeschen(tenant)
        antwort = {
            'message': 'Mieter gelöscht',
            'geloeschte_dateien': bericht['geloeschte_dateien'],
            'fehlende_dateien': bericht['fehlende_dateien'],
            'gesperrt_bis': bericht['gesperrt_bis'],
        }
        if bericht['gesperrt_bis']:
            # NK-153 (D-89): Abrechnungen und Zahlungen unterliegen der
            # Aufbewahrung; gesperrt statt geloescht.
            frist = date.fromisoformat(bericht['gesperrt_bis']).strftime('%d.%m.%Y')
            antwort['message'] = (
                'Mieter gelöscht. Festgesetzte Abrechnungen und Zahlungen '
                'unterliegen der Aufbewahrungspflicht (§ 147 AO, § 257 HGB) '
                f'und bleiben bis {frist} gesperrt gespeichert; danach werden '
                'sie automatisch gelöscht.')
        if bericht['fehlende_dateien']:
            antwort['hinweis'] = (
                "Diese Dateien waren im Belegordner nicht mehr vorhanden: "
                + ", ".join(bericht['fehlende_dateien']))
        return jsonify(antwort), 200

    # Ein gesperrtes Mietverhaeltnis ist geloescht und nur noch zur
    # Aufbewahrung gespeichert. Name, Wohnung, Mietzeit, Anschriften und erst
    # recht ein neuer Mietvertrag im Belegordner stuenden an einem Mieter,
    # den keine Liste mehr zeigt (R-DSGVO-02); der Vertrag ist auch kein
    # aufbewahrungspflichtiger Beleg. Gefragt wird vor dem Lesen der Eingabe,
    # also vor jeder Zuweisung und jeder Dateiablage. 409, weil es um den
    # Zustand des Datensatzes geht, nicht um ein Feld. Gleichlauf mit
    # add_payment, _abrechnungsauftrag und _korrektur_gesperrt.
    sperre = _gesperrt_text(tenant, 'Es lässt sich nicht mehr bearbeiten.')
    if sperre:
        return jsonify({'error': sperre}), 409

    eingabe = Eingabe.aus_request()
    vorher = SimpleNamespace(
        apartment_id=tenant.apartment_id, move_in_date=tenant.move_in_date,
        move_out_date=tenant.move_out_date)

    if eingabe.vorhanden('name'):
        tenant.name = _name_beim_bearbeiten(eingabe, tenant.name, MIETERNAME_MAX)
    if eingabe.vorhanden('apartment_id'):
        # Der Name oben kann schon gesetzt (und beim Laden der Wohnung
        # mitgeschrieben) sein; die Absage nimmt ihn mit zurueck.
        tenant.apartment_id = _vorhandene_wohnung(eingabe, zuruecknehmen=True).id
    # Ein Pflichtdatum, das dasteht, muss lesbar sein. Bis NK-028 schluckte
    # ein except ValueError: pass das kaputte Datum und antwortete 200, ohne
    # etwas geaendert zu haben.
    einzug, auszug = tenant.move_in_date, tenant.move_out_date
    if eingabe.vorhanden('move_in_date'):
        einzug = eingabe.datum('move_in_date', pflicht=True)
    # Auszug und Abrechnungsstand duerfen leer geschickt werden, das raeumt
    # sie aus. Etwas Unlesbares darin ist trotzdem eine Absage.
    if eingabe.vorhanden('move_out_date'):
        auszug = eingabe.datum('move_out_date')
    # Geprueft wird der Stand nach der Anfrage, nicht der alte: wer beide
    # Daten zusammen verschiebt, darf das. Die Absage nimmt Name und Wohnung
    # aus derselben Anfrage mit zurueck.
    _mietzeit_pruefen(
        einzug, auszug, zuruecknehmen=True,
        feld='move_out_date' if eingabe.vorhanden('move_out_date') else 'move_in_date')
    tenant.move_in_date, tenant.move_out_date = einzug, auszug
    if eingabe.vorhanden('last_billed_until'):
        tenant.last_billed_until = eingabe.datum('last_billed_until')
    if eingabe.vorhanden('anrede'):
        tenant.anrede = _anrede_aus(eingabe)
    # Phase 58: nur wenn geschickt. Eine aeltere Oberflaeche soll die
    # Anschrift nicht loeschen, weil sie das Feld noch nicht kennt; ein
    # leer geschicktes Feld soll sie aber wirklich ausraeumen.
    if eingabe.vorhanden('anschrift'):
        tenant.anschrift = _anschrift_aus(eingabe, 'anschrift')
    if eingabe.vorhanden('zustellanschrift'):
        tenant.zustellanschrift = _anschrift_aus(eingabe, 'zustellanschrift')

    if any(eingabe.vorhanden(feld) for feld in ('apartment_id', 'move_in_date', 'move_out_date')):
        from nebenkostenfix.prozentprofile import pruefe_summe

        # Auch eine spätere Änderung der Mietzeit oder des Hauses darf die
        # bereits gespeicherten Prozentsätze nicht über 100 % bringen.
        with db.session.no_autoflush:
            prozentprofile = {
                p.category_id: {'billing_type': 'prozent', 'percentage': p.percentage}
                for p in tenant.cost_profiles if p.billing_type == 'prozent'}
            if prozentprofile:
                try:
                    pruefe_summe(tenant, prozentprofile,
                                 {k.id: k.name for k in CostCategory.query.all()})
                except EingabeFehler:
                    db.session.rollback()
                    raise

    # Nach allen Prüfungen und vor der Ablage des Vertrags; bis zur
    # Bestätigung ist nichts geändert.
    hinweis, fragen = _ueberschneidungshinweis(eingabe, tenant, vorher)
    if fragen:
        db.session.rollback()
        return jsonify({'error': f'{hinweis} Trotzdem speichern?', 'nachfrage': True}), 409

    vertrag = eingabe.datei('contract_file')
    alter_vertrag = neuer_vertrag = None
    if vertrag:
        apt = Apartment.query.get(tenant.apartment_id)
        if apt is None:
            db.session.rollback()
            raise EingabeFehler(
                'Die angegebene Wohnung gibt es nicht.', 'apartment_id')
        alter_vertrag = tenant.contract_path
        neuer_vertrag = nas_handler.save_tenant_contract(vertrag, apt.property.name, apt.name, tenant.name)
        tenant.contract_path = neuer_vertrag

    _festschreiben_mit_neuer_datei(neuer_vertrag)
    # Erst nach dem Commit: scheitert er, zeigt die Zeile noch auf den alten
    # Vertrag, und der muss dann noch da sein.
    if alter_vertrag and alter_vertrag != neuer_vertrag:
        _ersetzte_datei_loeschen(alter_vertrag)
    antwort = {'message': 'Tenant updated'}
    if hinweis:
        antwort['hinweis'] = hinweis
    return jsonify(antwort), 200


def _festschreiben_mit_neuer_datei(neuer_pfad):
    """Commit; scheitert er, verschwindet die eben abgelegte Datei wieder.

    Die neue Datei liegt vor dem Commit schon im Belegordner. Scheitert er,
    zeigt keine Zeile auf sie, und sie laege verwaist herum -- bei einem
    Mietvertrag ein personenbezogenes Dokument, das keine Auskunft und keine
    Loeschung mehr findet (Befund aus einer Durchsicht). Der Fehler des Commits geht
    danach unveraendert weiter; laesst sich die Datei nicht entfernen, sagt
    das Protokoll welche.
    """
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        if neuer_pfad:
            try:
                nas_handler.delete_file(neuer_pfad)
            except Exception:
                protokoll.warning('Neue Datei blieb im Belegordner liegen: %s',
                                  neuer_pfad, exc_info=True)
        raise


def _ersetzte_datei_loeschen(relativer_pfad):
    """Raeumt eine ersetzte Datei aus dem Belegordner (Datenschutz).

    Ein ersetzter Mietvertrag oder Sammelbeleg blieb vorher liegen bzw.
    verschwand schon vor dem Commit. Aufzurufen erst nach dem Commit: kein
    Verweis zeigt mehr auf die Datei, keine Auskunft und keine Loeschung
    (NK-078) faende sie. Zeigt eine andere Zeile noch auf die Datei, bleibt
    sie. Die Aenderung selbst ist zu diesem Zeitpunkt schon festgeschrieben;
    ein Fehler beim Aufraeumen wird protokolliert und laesst die Anfrage
    gelingen.
    """
    from nebenkostenfix import backup
    try:
        if backup.pfad_verwiesen(relativer_pfad):
            return
        nas_handler.delete_file(relativer_pfad)
    except Exception:
        protokoll.warning('Ersetzte Datei blieb im Belegordner liegen: %s',
                          relativer_pfad, exc_info=True)

@app.route('/api/tenants/<int:id>/contract', methods=['GET'])
def get_tenant_contract(id):
    tenant = Tenant.query.get_or_404(id)
    if not tenant.contract_path:
        return jsonify({'error': 'Zu diesem Mieter ist kein Mietvertrag hinterlegt.'}), 404
        
    # NK-129: dieselbe sichere Auslieferung wie /api/dateien/mietvertrag/<id>.
    return datei_antwort(tenant.contract_path)

# --- Haushaltsgroessen (NK-045) ---
# Die Personenzahl eines Haushalts aendert sich waehrend des Mietverhaeltnisses:
# ein Kind kommt, ein Partner zieht aus. Wer nur die heutige Zahl speichert,
# rechnet den ganzen Zeitraum mit ihr ab und liegt fuer die Monate davor falsch
# (R-NUM-04). Darum eine Zeile je Stichtag statt eines Feldes am Mietverhaeltnis
# -- ein zweites Feld waere die zweite Wahrheit.
@app.route('/api/tenants/<int:tenant_id>/haushaltsgroessen', methods=['GET'])
def get_haushaltsgroessen(tenant_id):
    tenant = Tenant.query.get_or_404(tenant_id)
    return jsonify([
        {
            'id': h.id,
            'tenant_id': h.tenant_id,
            'gueltig_ab': h.gueltig_ab.isoformat(),
            'personenanzahl': h.personenanzahl
        }
        for h in sorted(tenant.haushaltsgroessen, key=lambda h: h.gueltig_ab)
    ]), 200


@app.route('/api/tenants/<int:tenant_id>/haushaltsgroessen', methods=['POST'])
def save_haushaltsgroesse(tenant_id):
    """Legt einen Stichtag an -- oder berichtigt den, der schon dasteht.

    Ein zweiter Eintrag zum selben Tag waere ein Widerspruch, den die
    Datenbank ohnehin abweist. Statt den Vermieter mit einem 409 stehen zu
    lassen, nimmt die Route die neue Zahl als Berichtigung: er wollte sagen,
    wie viele Koepfe ab diesem Tag im Haushalt leben.
    """
    tenant = Tenant.query.get_or_404(tenant_id)
    # Ein gesperrtes Mietverhaeltnis ist geloescht und nur noch zur
    # Aufbewahrung gespeichert. Neue oder berichtigte Haushaltsgroessen,
    # Soll-Betraege, Kaltmieten und Kostenprofile stuenden an einem Mieter,
    # den keine Liste mehr zeigt (R-DSGVO-02), und aenderten den
    # aufbewahrten Stand. Gefragt wird vor dem Lesen der Eingabe, also vor
    # jeder Zuweisung und jedem Loeschen; 409 wie bei PUT /api/tenants
    # und add_payment. Dasselbe gilt fuer save_vorauszahlung_soll,
    # save_kaltmiete_soll und save_tenant_profiles.
    sperre = _gesperrt_text(
        tenant, 'Haushaltsgrößen lassen sich dafür nicht mehr erfassen.')
    if sperre:
        return jsonify({'error': sperre}), 409
    eingabe = Eingabe.aus_request()

    gueltig_ab = eingabe.datum('gueltig_ab', pflicht=True)
    anzahl = eingabe.ganzzahl('personenanzahl', pflicht=True, min_wert=1)

    if gueltig_ab < tenant.move_in_date:
        raise EingabeFehler(
            f'Der Stichtag {gueltig_ab.isoformat()} liegt vor dem Einzug am '
            f'{tenant.move_in_date.isoformat()}. Vor dem Einzug wohnt niemand '
            f'in der Wohnung.', 'gueltig_ab')

    vorhanden = next(
        (h for h in tenant.haushaltsgroessen if h.gueltig_ab == gueltig_ab), None)
    if vorhanden:
        vorhanden.personenanzahl = anzahl
        db.session.commit()
        return jsonify({'message': 'Haushaltsgröße aktualisiert', 'id': vorhanden.id}), 200

    eintrag = Haushaltsgroesse(
        tenant_id=tenant.id, gueltig_ab=gueltig_ab, personenanzahl=anzahl)
    db.session.add(eintrag)
    db.session.commit()
    return jsonify({'message': 'Haushaltsgröße angelegt', 'id': eintrag.id}), 201


@app.route('/api/haushaltsgroessen/<int:id>', methods=['DELETE'])
def delete_haushaltsgroesse(id):
    eintrag = Haushaltsgroesse.query.get_or_404(id)
    # Die Haushaltsgroesse eines gesperrten Mietverhaeltnisses traegt den
    # Personenschluessel der Mitmieter; ohne sie zaehlte der Haushalt als
    # eine Person. Geloescht wird sie erst nach Fristablauf, siehe
    # delete_billing_report.
    sperre = _gesperrt_text(
        eintrag.tenant, 'Seine Haushaltsgrößen lassen sich deshalb nicht löschen.')
    if sperre:
        return jsonify({'error': sperre}), 409
    db.session.delete(eintrag)
    db.session.commit()
    return jsonify({'message': 'Haushaltsgröße gelöscht'}), 200


# --- CO2-Erstattungsantraege (§ 6 Abs. 2 CO2KostAufG) ---
# Ein Mieter mit eigenem Liefervertrag zeigt seine CO2-Kosten an; der
# Vermieter verrechnet seinen Anteil mit der naechsten Abrechnung. Der Antrag
# haengt am Mietverhaeltnis, nicht an der Wohnung: der Anspruch gehoert dem
# Mieter, der angezeigt hat.
def _co2_erstattung_json(antrag, qm):
    from nebenkostenfix.abrechnungsdaten import _co2_erstattung
    from nebenkostenfix.co2 import CO2Fehler
    from nebenkostenfix.rechenkern import _ein_jahr_spaeter, co2_erstattung_rechnen
    try:
        e = co2_erstattung_rechnen(_co2_erstattung(antrag), qm)
    except CO2Fehler:  # ohne Wohnflaeche keine Einstufung
        e = None
    bericht = antrag.verrechnet_in
    return {
        'id': antrag.id,
        'tenant_id': antrag.tenant_id,
        'liefer_beginn': antrag.liefer_beginn.isoformat(),
        'liefer_ende': antrag.liefer_ende.isoformat(),
        'emission_kg': str(antrag.emission_kg),
        'co2_kosten': str(antrag.co2_kosten),
        'rechnungsdatum': antrag.rechnungsdatum.isoformat() if antrag.rechnungsdatum else None,
        'anzeige_datum': antrag.anzeige_datum.isoformat(),
        'stufe': e['stufe'] if e else None,
        'vermieteranteil': str(e['betrag']) if e else None,
        'frist_abgelaufen': bool(e and e['frist_abgelaufen']),
        # Folgt keine Abrechnung mehr, zahlt der Vermieter spaetestens zwoelf
        # Monate nach der Anzeige (§ 6 Abs. 2). Nur ein Hinweis.
        'zahlen_bis': _ein_jahr_spaeter(antrag.anzeige_datum).isoformat(),
        'verrechnet_in': ({'id': bericht.id, 'start_date': bericht.start_date.isoformat(),
                           'end_date': bericht.end_date.isoformat()}
                          if bericht is not None else None),
    }


@app.route('/api/tenants/<int:tenant_id>/co2_erstattungen', methods=['GET'])
def get_co2_erstattungen(tenant_id):
    tenant = Tenant.query.get_or_404(tenant_id)
    qm = tenant.apartment.sqm
    return jsonify([_co2_erstattung_json(a, qm) for a in tenant.co2_erstattungen]), 200


@app.route('/api/tenants/<int:tenant_id>/co2_erstattungen', methods=['POST'])
def save_co2_erstattung(tenant_id):
    """Erfasst eine Anzeige des Mieters. Fristhinweis ja, Sperre nein."""
    tenant = Tenant.query.get_or_404(tenant_id)
    eingabe = Eingabe.aus_request()
    beginn = eingabe.datum('liefer_beginn', pflicht=True)
    ende = eingabe.datum('liefer_ende', pflicht=True)
    if ende < beginn:
        raise EingabeFehler(
            f'Der Lieferzeitraum endet am {ende.isoformat()} vor seinem Beginn '
            f'am {beginn.isoformat()}. Bitte prüfen Sie die beiden Daten.',
            'liefer_ende')
    emission = eingabe.kommazahl('emission_kg', pflicht=True, min_wert=0)
    kosten = eingabe.geldbetrag('co2_kosten', pflicht=True, min_wert=0)
    antrag = CO2Erstattungsantrag(
        tenant_id=tenant.id, liefer_beginn=beginn, liefer_ende=ende,
        emission_kg=Decimal(str(emission)), co2_kosten=kosten,
        rechnungsdatum=eingabe.datum('rechnungsdatum'),
        anzeige_datum=eingabe.datum('anzeige_datum', pflicht=True))
    db.session.add(antrag)
    db.session.commit()
    return jsonify({'message': 'CO2-Erstattungsantrag angelegt', 'id': antrag.id}), 201


@app.route('/api/co2_erstattungen/<int:id>', methods=['DELETE'])
def delete_co2_erstattung(id):
    antrag = CO2Erstattungsantrag.query.get_or_404(id)
    if antrag.verrechnet_in is not None:
        return jsonify({'error':
            'Dieser Erstattungsantrag ist in einer festgesetzten Abrechnung '
            'verrechnet. Löschen Sie zuerst die Abrechnung oder legen Sie '
            'eine Korrektur an.'}), 409
    db.session.delete(antrag)
    db.session.commit()
    return jsonify({'message': 'CO2-Erstattungsantrag gelöscht'}), 200

# --- Soll und Ist der Vorauszahlungen (NK-261, R-VZ-02) ---
# Eine Serienbuchung legt die Zahlungen im Voraus an und zaehlt sie damit
# sofort als Ist. Der vereinbarte Betrag steht deshalb in einer eigenen
# Tabelle: nur gegen ihn laesst sich sagen, ob ein Monat offen ist.
def _soll_setzen(tenant, gueltig_ab, betrag):
    """Legt einen Stichtag an oder berichtigt ihn; True, wenn er neu ist."""
    vorhanden = next(
        (s for s in tenant.vorauszahlung_soll if s.gueltig_ab == gueltig_ab), None)
    if vorhanden:
        vorhanden.betrag = betrag
        return vorhanden, False
    eintrag = VorauszahlungSoll(tenant_id=tenant.id, gueltig_ab=gueltig_ab, betrag=betrag)
    db.session.add(eintrag)
    return eintrag, True


@app.route('/api/tenants/<int:tenant_id>/vorauszahlungen', methods=['GET'])
def get_vorauszahlungen(tenant_id):
    tenant = Tenant.query.get_or_404(tenant_id)
    zahlungen = Payment.query.filter_by(
        tenant_id=tenant.id, type='Nebenkostenvorauszahlung').all()
    ergebnis = vz.soll_ist(
        [(s.gueltig_ab, s.betrag) for s in tenant.vorauszahlung_soll],
        [(p.payment_date, p.amount) for p in zahlungen],
        tenant.move_in_date, tenant.move_out_date,
        zeit.als_ortsdatum(zeit.jetzt_utc()))
    ergebnis['soll'] = [
        {'id': s.id, 'gueltig_ab': s.gueltig_ab.isoformat(), 'betrag': f'{s.betrag:.2f}'}
        for s in tenant.vorauszahlung_soll]
    ergebnis['erinnerung'] = vz.erinnerung(
        ergebnis, anschreiben_anrede(tenant.name, tenant.anrede),
        tenant.apartment.name, anschreiben_saetze(vermieter_art())['bekanntes_konto'],
        vermieter_ausweis()[0])
    return jsonify(ergebnis), 200


@app.route('/api/tenants/<int:tenant_id>/miete', methods=['GET'])
def get_miete(tenant_id):
    """Soll und Ist der Kaltmiete (Phase 53) -- getrennt von den Vorauszahlungen."""
    tenant = Tenant.query.get_or_404(tenant_id)
    heute = zeit.als_ortsdatum(zeit.jetzt_utc())
    zahlungen = Payment.query.filter_by(tenant_id=tenant.id, type='Miete').all()
    ergebnis = vz.soll_ist(
        [(s.gueltig_ab, s.betrag) for s in tenant.kaltmiete_soll],
        [(p.payment_date, p.amount) for p in zahlungen],
        tenant.move_in_date, tenant.move_out_date, heute)
    ergebnis['soll'] = [
        {'id': s.id, 'gueltig_ab': s.gueltig_ab.isoformat(), 'betrag': f'{s.betrag:.2f}',
         'geplant': s.gueltig_ab > heute}
        for s in tenant.kaltmiete_soll]
    ergebnis['erinnerung'] = vz.erinnerung(
        ergebnis, anschreiben_anrede(tenant.name, tenant.anrede),
        tenant.apartment.name, anschreiben_saetze(vermieter_art())['bekanntes_konto'],
        vermieter_ausweis()[0], art='Mietzahlungen')
    return jsonify(ergebnis), 200


@app.route('/api/tenants/<int:tenant_id>/vorauszahlung_soll', methods=['POST'])
def save_vorauszahlung_soll(tenant_id):
    """Wie bei der Haushaltsgroesse: derselbe Stichtag berichtigt."""
    tenant = Tenant.query.get_or_404(tenant_id)
    # Gesperrt heisst geloescht (R-DSGVO-02), siehe save_haushaltsgroesse.
    sperre = _gesperrt_text(
        tenant, 'Ein Vorauszahlungs-Soll lässt sich dafür nicht mehr erfassen.')
    if sperre:
        return jsonify({'error': sperre}), 409
    eingabe = Eingabe.aus_request()
    gueltig_ab = eingabe.datum('gueltig_ab', pflicht=True)
    betrag = eingabe.geldbetrag('betrag', pflicht=True, min_wert=0)
    if gueltig_ab < tenant.move_in_date:
        raise EingabeFehler(
            f'Der Stichtag {gueltig_ab.isoformat()} liegt vor dem Einzug am '
            f'{tenant.move_in_date.isoformat()}.', 'gueltig_ab')
    if tenant.move_out_date and gueltig_ab > tenant.move_out_date:
        raise EingabeFehler(
            f'Der Stichtag {gueltig_ab.isoformat()} liegt nach dem Auszug am '
            f'{tenant.move_out_date.isoformat()}.', 'gueltig_ab')
    eintrag, neu = _soll_setzen(tenant, gueltig_ab, betrag)
    db.session.commit()
    if neu:
        return jsonify({'message': 'Soll angelegt', 'id': eintrag.id}), 201
    return jsonify({'message': 'Soll aktualisiert', 'id': eintrag.id}), 200


@app.route('/api/vorauszahlung_soll/<int:id>', methods=['DELETE'])
def delete_vorauszahlung_soll(id):
    eintrag = VorauszahlungSoll.query.get_or_404(id)
    # Aufbewahrungspflicht (R-DSGVO-02), siehe delete_billing_report.
    sperre = _gesperrt_text(
        eintrag.tenant, 'Sein Vorauszahlungs-Soll lässt sich deshalb nicht löschen.')
    if sperre:
        return jsonify({'error': sperre}), 409
    db.session.delete(eintrag)
    db.session.commit()
    return jsonify({'message': 'Soll gelöscht'}), 200


# --- Phase 49: die vereinbarte Kaltmiete ab Stichtag ---
def _kaltmiete_setzen(tenant, gueltig_ab, betrag, indexmiete):
    """Wie beim Vorauszahlungs-Soll: derselbe Stichtag berichtigt."""
    vorhanden = next(
        (s for s in tenant.kaltmiete_soll if s.gueltig_ab == gueltig_ab), None)
    if vorhanden:
        vorhanden.betrag = betrag
        vorhanden.indexmiete = indexmiete
        return vorhanden, False
    eintrag = KaltmieteSoll(tenant_id=tenant.id, gueltig_ab=gueltig_ab,
                            betrag=betrag, indexmiete=indexmiete)
    db.session.add(eintrag)
    return eintrag, True


@app.route('/api/tenants/<int:tenant_id>/kaltmiete', methods=['GET'])
def get_kaltmiete(tenant_id):
    """Der Stichtagsverlauf der Kaltmiete; der Soll/Ist-Abgleich folgt in Phase 53."""
    tenant = Tenant.query.get_or_404(tenant_id)
    return jsonify({'soll': [
        {'id': s.id, 'gueltig_ab': s.gueltig_ab.isoformat(),
         'betrag': f'{s.betrag:.2f}', 'indexmiete': s.indexmiete}
        for s in tenant.kaltmiete_soll]}), 200


@app.route('/api/tenants/<int:tenant_id>/kaltmiete_soll', methods=['POST'])
def save_kaltmiete_soll(tenant_id):
    """Wie bei der Vorauszahlung: derselbe Stichtag berichtigt."""
    tenant = Tenant.query.get_or_404(tenant_id)
    # Gesperrt heisst geloescht (R-DSGVO-02), siehe save_haushaltsgroesse.
    sperre = _gesperrt_text(
        tenant, 'Eine Kaltmiete lässt sich dafür nicht mehr erfassen.')
    if sperre:
        return jsonify({'error': sperre}), 409
    eingabe = Eingabe.aus_request()
    gueltig_ab = eingabe.datum('gueltig_ab', pflicht=True)
    betrag = eingabe.geldbetrag('betrag', pflicht=True, min_wert=0)
    indexmiete = eingabe.wahrheit('indexmiete')
    if gueltig_ab < tenant.move_in_date:
        raise EingabeFehler(
            f'Der Stichtag {gueltig_ab.isoformat()} liegt vor dem Einzug am '
            f'{tenant.move_in_date.isoformat()}.', 'gueltig_ab')
    if tenant.move_out_date and gueltig_ab > tenant.move_out_date:
        raise EingabeFehler(
            f'Der Stichtag {gueltig_ab.isoformat()} liegt nach dem Auszug am '
            f'{tenant.move_out_date.isoformat()}.', 'gueltig_ab')
    eintrag, neu = _kaltmiete_setzen(tenant, gueltig_ab, betrag, indexmiete)
    db.session.commit()
    if neu:
        return jsonify({'message': 'Soll angelegt', 'id': eintrag.id}), 201
    return jsonify({'message': 'Soll aktualisiert', 'id': eintrag.id}), 200


@app.route('/api/kaltmiete_soll/<int:id>', methods=['DELETE'])
def delete_kaltmiete_soll(id):
    eintrag = KaltmieteSoll.query.get_or_404(id)
    # Aufbewahrungspflicht (R-DSGVO-02), siehe delete_billing_report.
    sperre = _gesperrt_text(
        eintrag.tenant, 'Seine Kaltmiete lässt sich deshalb nicht löschen.')
    if sperre:
        return jsonify({'error': sperre}), 409
    db.session.delete(eintrag)
    db.session.commit()
    return jsonify({'message': 'Soll gelöscht'}), 200


# --- Fristenkalender (NK-262, R-FRIST-05) ---
def _fristen(heute):
    """Alle Termine ab heute, ueber alle Immobilien; gesperrte Mieter fehlen."""
    from nebenkostenfix.mehrjahresblick import jahresanfang
    from nebenkostenfix.zeitraumvorschlag import jahresbeginn

    berichte = TenantBillingReport.query.all()
    takt, letzte = {}, {}
    for r in berichte:
        haus = r.tenant.apartment.property
        if haus.id not in takt:
            takt[haus.id] = jahresbeginn(haus)[:2]
        # Ende des zuletzt abgerechneten Abrechnungsjahres: ein Auszug
        # mitten im Jahr verschiebt den Stichtag nicht (R-FRIST-05).
        ende = jahresanfang(r.end_date + timedelta(days=1), *takt[haus.id]) - timedelta(days=1)
        if haus.id not in letzte or ende > letzte[haus.id][2]:
            letzte[haus.id] = (haus.id, haus.name, ende)
    # Gesperrte Mieter sind aus allen Listen ausgeblendet (R-DSGVO-02).
    berichte = [r for r in berichte if r.tenant.gesperrt_bis is None]
    abgeloest = {m.ersetzt_id for m in Meter.query.filter(Meter.ersetzt_id.isnot(None))}
    zaehler = [(m.id, f'{m.category.name} {m.meter_number} ({m.property.name})', m.geeicht_bis)
               for m in Meter.query.filter(Meter.geeicht_bis.isnot(None))
               if m.id not in abgeloest]
    # Phase 49: je Mieter nur der jüngste Stichtag -- er ist die letzte
    # Erhöhung, von der die Frist zählt. Der jüngste ist der mit dem späteren
    # gültig_ab, nicht der später angelegte: eine nachgetragene, rückdatierte
    # Erhöhung trägt die jüngere ID und würde die Frist sonst um Jahre
    # verschieben. Nach dem Sortieren überschreibt der jüngere Stichtag den
    # früheren; Einträge nach dem Auszug fallen als Anker weg.
    kaltmiete_je_mieter = {}
    for s in KaltmieteSoll.query.order_by(KaltmieteSoll.gueltig_ab).all():
        if s.tenant.gesperrt_bis is not None:
            continue
        if s.tenant.move_out_date and s.gueltig_ab > s.tenant.move_out_date:
            continue
        kaltmiete_je_mieter[s.tenant_id] = s
    return fristenkalender.termine(
        [(r.id, r.tenant.name, r.frist_ende, r.zugestellt_am) for r in berichte],
        list(letzte.values()),
        [(s.id, s.tenant.name, s.gueltig_ab, s.betrag) for s in VorauszahlungSoll.query.all()
         if s.tenant.gesperrt_bis is None
         and not (s.tenant.move_out_date and s.gueltig_ab > s.tenant.move_out_date)],
        zaehler, heute,
        [(s.id, s.tenant.name, s.gueltig_ab, s.indexmiete)
         for s in kaltmiete_je_mieter.values()])


@app.route('/api/fristen', methods=['GET'])
def get_fristen():
    return jsonify({'termine': _fristen(zeit.als_ortsdatum(zeit.jetzt_utc()))}), 200


@app.route('/api/fristen.ics', methods=['GET'])
def get_fristen_ics():
    jetzt = zeit.jetzt_utc()
    text = fristenkalender.ics(_fristen(zeit.als_ortsdatum(jetzt)), jetzt)
    return send_file(io.BytesIO(text.encode('utf-8')), mimetype='text/calendar; charset=utf-8',
                     as_attachment=True, download_name='fristen.ics')


# --- Providers ---
@app.route('/api/providers', methods=['GET'])
def get_providers():
    providers = Provider.query.all()
    return jsonify([{'id': p.id, 'name': p.name} for p in providers]), 200

@app.route('/api/providers', methods=['POST'])
def create_provider():
    eingabe = Eingabe.aus_request()
    new_provider = Provider(name=eingabe.text('name', pflicht=True, maxlaenge=ANBIETERNAME_MAX))
    db.session.add(new_provider)
    db.session.commit()
    return jsonify({'message': 'Provider created', 'id': new_provider.id}), 201

@app.route('/api/providers/<int:id>', methods=['DELETE'])
def delete_provider(id):
    provider = Provider.query.get_or_404(id)
    # Reassign to standard or null? Delete cascading is not set. Let's not delete if in use.
    if provider.invoices or provider.meter_readings:
        return jsonify({'error': 'Provider in use'}), 400
    db.session.delete(provider)
    db.session.commit()
    return jsonify({'message': 'deleted'})

# --- Categories ---
@app.route('/api/categories', methods=['GET'])
def get_categories():
    categories = CostCategory.query.all()
    result = []
    for c in categories:
        result.append({
            'id': c.id,
            'name': c.name,
            'allocation_method': c.allocation_method,
            'requires_meter': c.requires_meter,
            # Die Nummer und ihre amtliche Bezeichnung (NK-044). Der Vermieter
            # nennt seine Kostenart, wie er will; auf der Abrechnung muss aber
            # nachvollziehbar sein, welche Position aus § 2 BetrKV gemeint ist
            # (R-DOC-01). Beides geht mit ueber die Grenze.
            'betrkv_nr': c.betrkv_nr,
            'heizkostenv_hinweis': betrkv.ist_heizkosten(c.name, c.betrkv_nr),
            'betrkv_bezeichnung': betrkv.bezeichnung(c.betrkv_nr),
            # Phase 54: die Liste sagt dem Formular, was noch aenderbar ist,
            # und zeigt, wie viel an der Kostenart haengt.
            'rechnungen': CostInvoice.query.filter_by(category_id=c.id).count(),
            'zaehler_anzahl': Meter.query.filter_by(category_id=c.id).count(),
        })
    return jsonify(result), 200


# --- Eigene Kostenarten (Phase 54, Issue #30) --------------------------------

#: Die Entwässerung ist die Nummer mit der Namensfalle: der Rechenkern erkennt
#: das Niederschlagswasser am Namen (betrkv.ist_niederschlag), und der Seed
#: zählt Kostenarten über Nummer plus Niederschlagsbedeutung zusammen (D-72).
NR_ENTWAESSERUNG = 3


def _kostenart_ablehnen(meldung: str):
    """Eine 409-Antwort mit Grund; der Nutzer soll verstehen, warum nicht."""
    return jsonify({'error': meldung}), 409


def _nr3_schluessel_pruefen(name: str | None, nr: int | None,
                            eigene_id: int | None = None):
    """Warnfalle der Entwässerung: Nr. 3 nicht zweimal belegen (D-72).

    ``eigene_id`` nimmt eine bestehende Kostenart aus der Belegungsprüfung
    heraus -- das Umbenennen läuft über dieselbe Warnfalle wie das Anlegen
    und zählt sich nicht selbst als Belegung.
    """
    if nr != NR_ENTWAESSERUNG:
        return None
    if betrkv.ist_niederschlag(name):
        return _kostenart_ablehnen(
            'Das Niederschlagswasser erkennt die App am Namen. Unter Nr. 3 '
            'ist diese Bedeutung durch „Niederschlagswasser“ belegt -- bitte '
            'einen Namen ohne Regen oder Niederschlag wählen.')
    belegt = CostCategory.query.filter(
        CostCategory.betrkv_nr == NR_ENTWAESSERUNG,
        CostCategory.name != name,
        CostCategory.id != (eigene_id or 0)).all()
    for kat in belegt:
        if not betrkv.ist_niederschlag(kat.name):
            return _kostenart_ablehnen(
                f'Unter Nr. 3 (Entwässerung) gibt es bereits „{kat.name}“. '
                'Die App erkennt das Niederschlagswasser dort am Namen, '
                'daneben bleibt Platz für genau eine Kostenart. Benennen '
                f'Sie „{kat.name}“ in den Namen Ihrer Abrechnung um, statt '
                'eine zweite anzulegen.')
    return None


def _eindeutiger_name(name: str | None, eigene_id: int | None = None):
    doppelt = CostCategory.query.filter(
        CostCategory.name == name, CostCategory.id != (eigene_id or 0)).first()
    if doppelt:
        return _kostenart_ablehnen(
            f'Eine Kostenart mit dem Namen „{name}“ gibt es bereits. '
            'Namen müssen unterscheidbar bleiben.')
    return None


@app.route('/api/categories', methods=['POST'])
def create_category():
    """Eigene Kostenart anlegen: eigener Name unter Pflicht-Nummer (R-KAT-01).

    Der Katalog ist kein Namens-, sondern ein Nummernkatalog: mehrere
    Kostenarten teilen sich eine Nummer, so wie Abwasser und Regenwasser
    beide unter Nr. 3 stehen (D-72). Nummern, die zur Heizung gehören, sind
    gesperrt (betrkv.GESPERRT).
    """
    eingabe = Eingabe.aus_request()
    name = eingabe.text('name', pflicht=True, maxlaenge=100)
    nr = eingabe.ganzzahl('betrkv_nr', pflicht=True, min_wert=1)
    verteilung = _standardschluessel(eingabe, abrechnungsart.VORGABE)
    zaehler = eingabe.wahrheit('requires_meter')
    if not betrkv.ist_gueltig(nr):
        raise EingabeFehler(
            f'Die Nummer {nr} gibt es in § 2 BetrKV nicht. Wählen Sie eine '
            'Nummer von 1 bis 17.', 'betrkv_nr')
    if nr in betrkv.GESPERRT:
        raise EingabeFehler(
            'Die Nummern 4, 5 und 6 (Heizung und Warmwasser) sind gesperrt: '
            'Diese Kosten laufen über die Heizungsanlage und HeizkostenV.',
            'betrkv_nr')
    doppelt = _eindeutiger_name(name)
    if doppelt:
        return doppelt
    konflikt = _nr3_schluessel_pruefen(name, nr)
    if konflikt:
        return konflikt
    kat = CostCategory(name=name, betrkv_nr=nr,
                       allocation_method=verteilung, requires_meter=zaehler)
    db.session.add(kat)
    db.session.commit()
    return jsonify({'message': 'Kostenart angelegt', 'id': kat.id}), 201


def _standardschluessel(eingabe, bisher):
    """Der Standard-Umlageschlüssel aus der Eingabe, geprüft (#88)."""
    wert = abrechnungsart.normiere(eingabe.text('allocation_method', standard=bisher))
    if wert not in abrechnungsart.ALS_STANDARD:
        raise EingabeFehler(
            f'„{wert}“ geht nicht als Standard-Umlageschlüssel. Erlaubt sind: '
            f'{abrechnungsart.aufzaehlung(abrechnungsart.ALS_STANDARD)}.',
            'allocation_method')
    return wert


@app.route('/api/categories/<int:id>', methods=['PUT'])
def update_category(id):
    """Name und Standard-Umlageschlüssel gehen immer, der Rest nur unbenutzt.

    Der Standard wirkt wie ein geändertes Kostenprofil: auf alles, was noch
    nicht festgesetzt ist (#88). Nummer und Zählerkennung bestimmen, was die
    Kostenart ist, und bleiben deshalb gesperrt, sobald etwas daran hängt.
    Festgesetzte Versionen bleiben so eingefroren: Sie speichern ihre
    Eingangsdaten als Schnappschuss (models.py) und die Route ändert nichts
    an dem, woraus sie gerechnet wurden.
    """
    kat = CostCategory.query.get_or_404(id)
    eingabe = Eingabe.aus_request()
    hat_rechnung = CostInvoice.query.filter_by(category_id=kat.id).first() is not None
    hat_zaehler = Meter.query.filter_by(category_id=kat.id).first() is not None
    eingefroren = hat_rechnung or hat_zaehler

    if eingabe.vorhanden('name'):
        neuer_name = eingabe.text('name', pflicht=True, maxlaenge=100)
        if neuer_name != kat.name:
            doppelt = _eindeutiger_name(neuer_name, kat.id)
            if doppelt:
                return doppelt
            # Umbenennen darf die Warnfalle nicht umgehen: der Name entscheidet
            # unter Nr. 3, was als Niederschlagswasser gilt (D-72).
            konflikt = _nr3_schluessel_pruefen(neuer_name, kat.betrkv_nr,
                                               eigene_id=kat.id)
            if konflikt:
                return konflikt
            kat.name = neuer_name

    neuer_nr = eingabe.ganzzahl('betrkv_nr', standard=kat.betrkv_nr)
    neuer_standard = _standardschluessel(eingabe, kat.allocation_method)
    neuer_zaehler = eingabe.wahrheit('requires_meter',
                                     standard=kat.requires_meter)
    aenderung = (neuer_nr != kat.betrkv_nr
                 or neuer_zaehler != kat.requires_meter)
    if aenderung and eingefroren:
        grund = 'an dieser Kostenart hängt eine Rechnung' if hat_rechnung \
            else 'an dieser Kostenart hängt ein Zähler'
        return _kostenart_ablehnen(
            'Nummer und Zählerkennung bleiben unveränderlich, weil '
            f'{grund}. Name und Standard-Umlageschlüssel sind noch änderbar.')
    if aenderung:
        if not betrkv.ist_gueltig(neuer_nr):
            raise EingabeFehler(
                f'Die Nummer {neuer_nr} gibt es in § 2 BetrKV nicht. Wählen '
                'Sie eine Nummer von 1 bis 17.', 'betrkv_nr')
        if neuer_nr in betrkv.GESPERRT:
            raise EingabeFehler(
                'Die Nummern 4, 5 und 6 (Heizung und Warmwasser) sind '
                'gesperrt: Diese Kosten laufen über die Heizungsanlage und '
                'HeizkostenV.', 'betrkv_nr')
        konflikt = _nr3_schluessel_pruefen(kat.name, neuer_nr, eigene_id=kat.id)
        if konflikt:
            return konflikt
        kat.betrkv_nr = neuer_nr
        kat.requires_meter = neuer_zaehler
    kat.allocation_method = neuer_standard
    db.session.commit()
    return jsonify({'message': 'Kostenart aktualisiert', 'id': kat.id}), 200


def _eigene_eintraege(kategorie_id):
    """Kostenprofile dieser Kostenart, ohne gesperrte Mietverhältnisse."""
    return (TenantCostProfile.query.join(Tenant).join(Apartment).join(Property)
            .filter(TenantCostProfile.category_id == kategorie_id,
                    Tenant.gesperrt_bis.is_(None))
            .order_by(Property.name, Apartment.name, Tenant.name, Tenant.id))


@app.route('/api/categories/<int:id>/eintraege', methods=['GET'])
def get_category_eintraege(id):
    """Die Mieter mit eigenem Eintrag: für sie gilt der Standard nicht (#88)."""
    db.get_or_404(CostCategory, id)
    return jsonify([{
        'tenant_id': p.tenant_id,
        'mieter': p.tenant.name,
        'immobilie': p.tenant.apartment.property.name,
        'wohnung': p.tenant.apartment.name,
        'auszug': p.tenant.move_out_date.isoformat() if p.tenant.move_out_date else None,
        'billing_type': p.billing_type,
        'percentage': str(p.percentage) if p.percentage is not None else None,
    } for p in _eigene_eintraege(id)]), 200


@app.route('/api/categories/<int:id>/zuruecksetzen', methods=['POST'])
def reset_category_eintraege(id):
    """Nimmt eigene Einträge zurück, danach gilt wieder der Standard (#88).

    ``eintraege`` nennt je Mieter den Umlageschlüssel aus der Vorschau.
    Zurückgesetzt wird nur, was der Vermieter dort gesehen und ausgewählt hat;
    passt ein Eintrag nicht mehr dazu, bleiben alle stehen.
    """
    db.get_or_404(CostCategory, id)
    eingabe = request.get_json(silent=True)
    gesehen = zahlenschluessel(
        eingabe.get('eintraege', {}) if isinstance(eingabe, dict) else None, 'eintraege')
    if not gesehen:
        raise EingabeFehler('Bitte wählen Sie mindestens einen Mieter aus.', 'eintraege')
    eintraege = [p for p in _eigene_eintraege(id) if p.tenant_id in gesehen]
    if {p.tenant_id: p.billing_type for p in eintraege} != gesehen:
        return jsonify({'error': 'Die Kostenprofile haben sich inzwischen geändert. Es wurde '
                                 'nichts zurückgesetzt. Bitte öffnen Sie die Liste neu.'}), 409
    for eintrag in eintraege:
        db.session.delete(eintrag)
    db.session.commit()
    return jsonify({'message': 'Auf Standard zurückgesetzt', 'anzahl': len(gesehen)}), 200


@app.route('/api/categories/<int:id>', methods=['DELETE'])
def delete_category(id):
    """Nur Unbenutztes geht weg; Katalogeintraege kommen wieder (Phase 54)."""
    kat = CostCategory.query.get_or_404(id)
    if CostInvoice.query.filter_by(category_id=kat.id).first():
        return _kostenart_ablehnen(
            'An dieser Kostenart hängen Rechnungen. Löschen Sie erst die '
            'Rechnungen oder wenden Sie sich an den Support.')
    if Meter.query.filter_by(category_id=kat.id).first():
        return _kostenart_ablehnen(
            'An dieser Kostenart hängt ein Zähler. Zähler gehören zu einer '
            'Kostenart und können nicht mitgelöscht werden.')
    # Sonst erbte die naechste neue Kostenart die ID samt alter Abrechnung.
    if BillingReportCategory.query.filter_by(category_id=kat.id).first():
        return _kostenart_ablehnen(
            'Diese Kostenart steht in einer festgesetzten Abrechnung und bleibt '
            'deshalb erhalten. Sie können den Namen ändern.')
    if any(e['name'] == kat.name for e in betrkv.KATALOG):
        return _kostenart_ablehnen(
            '„%s“ gehört zum Katalog aus § 2 BetrKV und bleibt erhalten. '
            'Sie können den Namen ändern.' % kat.name)
    TenantCostProfile.query.filter_by(category_id=kat.id).delete()
    db.session.delete(kat)
    db.session.commit()
    return jsonify({'message': 'Kostenart gelöscht'}), 200


@app.route('/api/categories-vorschlaege', methods=['GET'])
def get_nummernvorschlaege():
    """Die Stichwortliste für den Nummernvorschlag (Phase 54).

    Sie liegt an einem Ort (betrkv) und kommt als JSON in die Oberfläche,
    damit das Formular beim Tippen nichts nachfragen muss. Die Nummernliste
    füllt das Nummernmenü mit den amtlichen Bezeichnungen.
    """
    return jsonify({
        'vorschlaege': list(betrkv._STICHWOERTER),
        'heizstichwoerter': list(betrkv._HEIZSTICHWOERTER),
        'nummern': [[nr, betrkv.bezeichnung(nr)] for nr in sorted(betrkv.BEZEICHNUNGEN)],
    }), 200


# --- Meters ---
@app.route('/api/meters', methods=['GET'])
def get_meters():
    meters = Meter.query.all()
    # NK-258: wer wen beim Wechsel abgeloest hat, in beide Richtungen.
    nachfolger = {m.ersetzt_id: m.id for m in meters if m.ersetzt_id}
    heute = zeit.als_ortsdatum(zeit.jetzt_utc())
    result = []
    for m in meters:
        result.append({
            'id': m.id,
            'category_id': m.category_id,
            'category_name': m.category.name,
            # NK-220 (V3): dieselbe Einheit, mit der die Abrechnung rechnet.
            'einheit': _einheit_am_zaehler(m),
            'property_id': m.property_id,
            'property_name': m.property.name,
            'apartment_id': m.apartment_id,
            'apartment_name': m.apartment.name if m.apartment else None,
            'is_main_meter': m.is_main_meter,
            'meter_number': m.meter_number,
            'has_dual_tariff': m.has_dual_tariff,
            'is_official': m.is_official,
            'heizungsanlage_id': m.heizungsanlage_id,
            'heizungsanlage_name': (m.heizungsanlage.name
                                    if m.heizungsanlage else None),
            'ort': m.ort,
            'geeicht_bis': m.geeicht_bis.isoformat() if m.geeicht_bis else None,
            'eichhinweis': eichfrist.hinweis(m.geeicht_bis, heute),
            'ersetzt_id': m.ersetzt_id,
            'ersetzt_durch': nachfolger.get(m.id),
            # Fernablesbar: ja/nein/unbekannt (R-HK-05).
            'fernablesbar': m.fernablesbar,
        })
    return jsonify(result), 200


def _fernablesbar(eingabe):
    """„ja“, „nein“ oder „unbekannt“ (R-HK-05); leer heisst „unbekannt“."""
    try:
        return pruefe_fernablesbar(eingabe.text('fernablesbar', maxlaenge=10))
    except HeizungsFehler as fehler:
        raise EingabeFehler(str(fehler), 'fernablesbar') from None


def _anlage_pruefen(heizungsanlage_id, property_id):
    if heizungsanlage_id is None:
        return
    anlage = Heizungsanlage.query.get_or_404(heizungsanlage_id)
    if anlage.property_id != property_id:
        raise EingabeFehler(
            'Der Zähler kann nur eine Anlage derselben Immobilie messen.',
            'heizungsanlage_id')


def _wohnung_pruefen(property_id, apartment_id):
    """Immobilie gibt es, und die Wohnung (falls eine) liegt in ihr.

    SQLite setzt den Fremdschluessel ohne PRAGMA nicht durch: vorher hing ein
    Zaehler an einer Wohnung aus einem anderen Haus oder an einer Nummer, die
    es nicht gibt. Ohne Wohnung ist es ein Hauszaehler, das bleibt erlaubt.
    """
    if db.session.get(Property, property_id) is None:
        raise EingabeFehler('Die angegebene Immobilie gibt es nicht.', 'property_id')
    if apartment_id is None:
        return
    wohnung = db.session.get(Apartment, apartment_id)
    if wohnung is None:
        raise EingabeFehler('Die angegebene Wohnung gibt es nicht.', 'apartment_id')
    if wohnung.property_id != property_id:
        raise EingabeFehler(
            'Der Zähler kann nur einer Wohnung derselben Immobilie gehören.',
            'apartment_id')


def _einheit_am_zaehler(zaehler):
    """Die Masseinheit, die dieser Zaehler anzeigt (Phase 55).

    Sie steht seit der Wanderung e8b4a7c25f91 am Zaehler. Der Rueckfall auf
    die Ableitung aus der Kostenart bleibt fuer Objekte ohne das Feld -- nach
    der Wanderung ist das derselbe Wert. Jeder Weg, der eine Einheit zu einem
    Zaehler nennt, geht hierdurch: sonst zeigt ein Warmwasser-Waermemengen-
    zaehler (Issue #32) an einer Stelle kWh und an der naechsten m3.
    """
    return zaehler.einheit or einheit_fuer(
        zaehler.category.name, zaehler.category.betrkv_nr)


def _zaehlereinheit(eingabe, kategorie_id):
    """Die Einheit des Zaehlers -- gewaehlt oder aus der Kostenart.

    Leer heisst "wie bisher": dann gilt die Einheit der BetrKV-Nummer, und
    fuer jeden Bestandszaehler steht genau die schon in der Spalte (Wanderung
    e8b4a7c25f91). Wer eine waehlt, uebergeht die Ableitung -- der Fall des
    Warmwasser-Waermemengenzaehlers (§ 9 Abs. 2 Satz 1 HeizkostenV).
    """
    gewaehlt = eingabe.text('einheit', maxlaenge=10)
    if gewaehlt:
        if gewaehlt not in EINHEITEN_ZAEHLER:
            raise EingabeFehler(
                f'Die Einheit "{gewaehlt}" gibt es nicht. Erlaubt sind: '
                f'{", ".join(EINHEITEN_ZAEHLER)}.', 'einheit')
        return gewaehlt
    kategorie = db.session.get(CostCategory, kategorie_id)
    if kategorie is None:
        return None
    return einheit_fuer(kategorie.name, kategorie.betrkv_nr)


@app.route('/api/meters', methods=['POST'])
def create_meter():
    eingabe = Eingabe.aus_request()
    new_meter = Meter(
        category_id=eingabe.ganzzahl('category_id', pflicht=True),
        property_id=eingabe.ganzzahl('property_id', pflicht=True),
        apartment_id=eingabe.ganzzahl('apartment_id'),
        is_main_meter=eingabe.wahrheit('is_main_meter'),
        meter_number=eingabe.text('meter_number', pflicht=True, maxlaenge=100),
        has_dual_tariff=eingabe.wahrheit('has_dual_tariff'),
        is_official=eingabe.wahrheit('is_official'),
        # Welche Anlage dieser Zaehler misst (NK-125, D-45): nicht aus der
        # Kostenart geraten, sondern vom Vermieter gewaehlt.
        heizungsanlage_id=eingabe.ganzzahl('heizungsanlage_id'),
        ort=eingabe.text('ort', maxlaenge=100),
        geeicht_bis=eingabe.datum('geeicht_bis'),
        einheit=_zaehlereinheit(
            eingabe, eingabe.ganzzahl('category_id', pflicht=True)),
        fernablesbar=_fernablesbar(eingabe),
    )
    _wohnung_pruefen(new_meter.property_id, new_meter.apartment_id)
    _anlage_pruefen(new_meter.heizungsanlage_id, new_meter.property_id)
    db.session.add(new_meter)
    db.session.commit()
    return jsonify({'id': new_meter.id}), 201


@app.route('/api/meters/<int:id>', methods=['PUT'])
def update_meter(id):
    """Stammdaten eines Zaehlers berichtigen (NK-258); nur was mitkommt.

    Immobilie, Wohnung und Hauptzaehler bleiben: sie bestimmen, wessen
    Verbrauch der Zaehler misst. Wer das aendern will, legt einen neuen an.
    Kommen Immobilie oder Wohnung trotzdem mit, und zwar anders als bisher,
    ist das ein 400 statt ein stilles 200 ohne Wirkung.
    """
    m = Meter.query.get_or_404(id)
    eingabe = Eingabe.aus_request()
    _zuordnung_bleibt(eingabe, m)
    # Vor allen Zuweisungen: eine Absage darf nichts vom selben PUT stehen lassen.
    _tarif_bleibt_bei_staenden(eingabe, m)
    if eingabe.vorhanden('meter_number'):
        m.meter_number = eingabe.text('meter_number', pflicht=True, maxlaenge=100)
    if eingabe.vorhanden('ort'):
        m.ort = eingabe.text('ort', maxlaenge=100)
    if eingabe.vorhanden('geeicht_bis'):
        m.geeicht_bis = eingabe.datum('geeicht_bis')
    if eingabe.vorhanden('has_dual_tariff'):
        m.has_dual_tariff = eingabe.wahrheit('has_dual_tariff')
    if eingabe.vorhanden('is_official'):
        m.is_official = eingabe.wahrheit('is_official')
    if eingabe.vorhanden('category_id'):
        kategorie = eingabe.ganzzahl('category_id', pflicht=True)
        in_kette = m.ersetzt_id or Meter.query.filter_by(ersetzt_id=m.id).first()
        if kategorie != m.category_id and in_kette:
            raise EingabeFehler(
                'Ein Zähler aus einem Zählerwechsel behält seine Kostenart.', 'category_id')
        CostCategory.query.get_or_404(kategorie)
        m.category_id = kategorie
    if eingabe.vorhanden('heizungsanlage_id'):
        m.heizungsanlage_id = eingabe.ganzzahl('heizungsanlage_id')
    if eingabe.vorhanden('einheit'):
        m.einheit = _zaehlereinheit(eingabe, m.category_id)
    if eingabe.vorhanden('fernablesbar'):
        m.fernablesbar = _fernablesbar(eingabe)
    # Immer, nicht nur mit einheit: sonst setzte ein PUT allein mit
    # heizungsanlage_id die Anlage eines fremden Hauses ungeprueft.
    _anlage_pruefen(m.heizungsanlage_id, m.property_id)
    db.session.commit()
    return jsonify({'id': m.id}), 200


def _tarif_bleibt_bei_staenden(eingabe, m):
    """Absage, wenn ein PUT den Tarif eines Zaehlers mit Staenden umschaltet.

    Gleichlauf mit den Eingabewegen fuer Staende (``_beide_zaehlwerke_pruefen``,
    ``_nt_stand_pruefen``, Tabellenimport, Wechsel), R-NUM-06: Aus einem
    Eintarifzaehler wuerde ein Zweitarifzaehler mit Staenden ohne NT (der Kern
    liest den NT als 0), aus einem Zweitarifzaehler ein Eintarifzaehler mit
    NT-Staenden (der Kern zaehlt ``value + value_nt``). Beides rechnet falsch,
    darum hart (400), keine Rueckfrage, auch nicht mit ``trotzdem``. Derselbe
    Wert noch einmal -- die Bearbeiten-Maske schickt ihn immer mit -- und ein
    Zaehler ohne Staende bleiben erlaubt.
    """
    if not eingabe.vorhanden('has_dual_tariff'):
        return
    if eingabe.wahrheit('has_dual_tariff') == bool(m.has_dual_tariff):
        return
    if MeterReading.query.filter_by(meter_id=m.id).first() is None:
        return
    raise EingabeFehler(
        'Der Zähler hat schon Zählerstände. Ob er einen oder zwei Tarife hat, lässt '
        'sich danach nicht mehr ändern. Ist der Zähler getauscht worden, legen Sie '
        'einen Zählerwechsel an; war die Angabe falsch, löschen Sie zuerst die Stände.',
        'has_dual_tariff')


def _zuordnung_bleibt(eingabe, m):
    """Absage, wenn ein PUT den Zaehler in Immobilie oder Wohnung verschoebe.

    Dieselben Werte noch einmal zu schicken ist erlaubt und wird nicht
    geprueft: sonst bekaeme ein Altzaehler, der durch den frueheren Fehler an
    einer hausfremden Wohnung haengt, bei jedem Speichern ein 400. Erst wenn
    sich etwas aendert, dieselbe Pruefung wie beim Anlegen -- eine fremde oder
    unbekannte Wohnung bekommt dieselbe Meldung --, dann die Regel aus NK-258,
    dass beides beim Bearbeiten bleibt.
    """
    if not (eingabe.vorhanden('property_id') or eingabe.vorhanden('apartment_id')):
        return
    property_id = (eingabe.ganzzahl('property_id', pflicht=True)
                   if eingabe.vorhanden('property_id') else m.property_id)
    apartment_id = (eingabe.ganzzahl('apartment_id')
                    if eingabe.vorhanden('apartment_id') else m.apartment_id)
    if (property_id, apartment_id) == (m.property_id, m.apartment_id):
        return
    _wohnung_pruefen(property_id, apartment_id)
    if property_id != m.property_id:
        raise EingabeFehler(
            'Ein Zähler bleibt bei seiner Immobilie. Für eine andere '
            'Immobilie legen Sie bitte einen neuen Zähler an.', 'property_id')
    if apartment_id != m.apartment_id:
        raise EingabeFehler(
            'Ein Zähler bleibt bei seiner Wohnung. Für eine andere '
            'Wohnung legen Sie bitte einen neuen Zähler an.', 'apartment_id')


# Was _ablesung_pruefen am Stand bemaengelt, heisst beim Wechsel Endstand.
_WECHSELFELD = {'value': 'endstand', 'value_nt': 'endstand_nt', 'reading_date': 'datum'}


@app.route('/api/meters/<int:id>/wechsel', methods=['POST'])
def zaehlerwechsel(id):
    """Zaehlerwechsel (NK-258): Endstand des alten, Anfangsstand des neuen.

    Der neue Zaehler uebernimmt Kostenart, Immobilie, Wohnung, Tarif und
    Einheit des alten und verweist auf ihn; der Rechenkern summiert beide
    Teile. Beide Staende stehen am selben Tag.

    Die Einheit kommt aus ``_einheit_am_zaehler(alt)``, nicht aus dem
    Formular: die Kette rechnet in der Einheit des Nachfolgers, und ein
    Warmwasser-Waermemengenzaehler in kWh (Phase 55) waere sonst nach dem
    Tausch m3 -- der Nenner der Heizkostenverteilung waere gemischt. Wer
    sie aendern will, tut das per PUT /api/meters/<id>.
    """
    alt = Meter.query.get_or_404(id)
    if Meter.query.filter_by(ersetzt_id=alt.id).first():
        raise EingabeFehler('Dieser Zähler wurde schon ausgetauscht.', 'meter_id')
    eingabe = Eingabe.aus_request()
    datum = eingabe.datum('datum', pflicht=True)
    zweitarif = bool(alt.has_dual_tariff)
    endstand = eingabe.kommazahl('endstand', pflicht=True)
    endstand_nt = eingabe.kommazahl('endstand_nt', pflicht=True) if zweitarif else None
    anfangsstand = eingabe.kommazahl('anfangsstand', pflicht=True, min_wert=0)
    anfangsstand_nt = (eingabe.kommazahl('anfangsstand_nt', pflicht=True, min_wert=0)
                       if zweitarif else None)
    nummer = eingabe.text('meter_number', pflicht=True, maxlaenge=100)
    if any(r.reading_date > datum for r in alt.readings):
        raise EingabeFehler(
            'Der alte Zähler hat Stände nach dem Wechseltag. '
            'Bitte erst diese Stände berichtigen.', 'datum')
    try:
        frage = _ablesung_pruefen(alt.id, datum, endstand, endstand_nt)
    except EingabeFehler as fehler:
        raise EingabeFehler(fehler.meldung, _WECHSELFELD.get(fehler.feld, fehler.feld)) from None
    if frage and not eingabe.wahrheit('trotzdem'):
        return jsonify({'error': frage, 'nachfrage': True}), 409

    neu = Meter(
        category_id=alt.category_id, property_id=alt.property_id,
        apartment_id=alt.apartment_id, is_main_meter=alt.is_main_meter,
        meter_number=nummer, has_dual_tariff=alt.has_dual_tariff,
        is_official=alt.is_official, heizungsanlage_id=alt.heizungsanlage_id,
        ort=eingabe.text('ort', maxlaenge=100) if eingabe.vorhanden('ort') else alt.ort,
        geeicht_bis=eingabe.datum('geeicht_bis'), ersetzt_id=alt.id,
        einheit=_einheit_am_zaehler(alt),
        # Ein neues Geraet: was der alte konnte, sagt nichts ueber den neuen.
        fernablesbar=(_fernablesbar(eingabe) if eingabe.vorhanden('fernablesbar')
                      else FERNABLESBAR_UNBEKANNT),
    )
    db.session.add(neu)
    db.session.flush()
    db.session.add(MeterReading(meter_id=alt.id, reading_date=datum,
                                value=endstand, value_nt=endstand_nt))
    db.session.add(MeterReading(meter_id=neu.id, reading_date=datum,
                                value=anfangsstand, value_nt=anfangsstand_nt))
    db.session.commit()
    return jsonify({'id': neu.id}), 201


@app.route('/api/eichfrist', methods=['GET'])
def eichfrist_vorschlag():
    """Vorschlag fuer „geeicht bis“ aus Eichjahr und Zaehlerart (R-EICH-01)."""
    eingabe = Eingabe.aus_query()
    jahr = eingabe.ganzzahl('eichjahr', pflicht=True, min_wert=1900)
    if jahr > 2200:
        raise EingabeFehler('Das Eichjahr liegt zu weit in der Zukunft.', 'eichjahr')
    art = eingabe.text('art', pflicht=True)
    if art not in eichfrist.EICHFRISTEN:
        raise EingabeFehler(
            f'Unbekannte Zählerart. Erlaubt sind: {", ".join(eichfrist.EICHFRISTEN)}.', 'art')
    return jsonify({'geeicht_bis': eichfrist.geeicht_bis(jahr, art).isoformat()}), 200


@app.route('/api/meters/<int:id>', methods=['DELETE'])
def delete_meter(id):
    m = Meter.query.get_or_404(id)
    # Ein Nachfolger aus einem Zaehlerwechsel steht danach wieder fuer sich.
    Meter.query.filter_by(ersetzt_id=m.id).update({'ersetzt_id': None})
    db.session.delete(m)
    db.session.commit()
    return jsonify({'message': 'deleted'})

# --- Meter Readings ---
@app.route('/api/readings', methods=['GET'])
def get_readings():
    readings = MeterReading.query.all()
    result = []
    for r in readings:
        data = {
            'id': r.id,
            'meter_id': r.meter_id,
            'meter_number': r.meter.meter_number,
            'category_name': r.meter.category.name,
            'einheit': _einheit_am_zaehler(r.meter),
            'property_name': r.meter.property.name,
            'apartment_name': r.meter.apartment.name if r.meter.apartment else None,
            'reading_date': r.reading_date.isoformat(),
            'value': r.value,
            'value_nt': r.value_nt,
            'is_official_invoice': r.is_official_invoice,
            'provider_id': r.provider_id,
            'provider_name': r.provider.name if r.provider else None,
            'document_path': r.document_path,
            'ablesungsart': r.ablesungsart,
            'plausibility_status': 'unknown',
            'plausibility_message': ''
        }
        
        if r.is_official_invoice:
            manual_readings = [mr for mr in readings if mr.meter_id == r.meter_id and not mr.is_official_invoice]
            if manual_readings:
                closest = min(manual_readings, key=lambda mr: abs((mr.reading_date - r.reading_date).days))
                days_diff = abs((closest.reading_date - r.reading_date).days)
                
                if days_diff <= 30:
                    diff_abs = abs(closest.value - r.value)
                    diff_percent = (diff_abs / closest.value * 100) if closest.value != 0 else (100 if r.value > 0 else 0)
                    
                    if diff_percent > 10:
                        data['plausibility_status'] = 'warning'
                        data['plausibility_message'] = f'Abweichung: {diff_percent:.1f}% (Manueller Stand vom {closest.reading_date.strftime("%d.%m.%Y")} war {closest.value})'
                    else:
                        data['plausibility_status'] = 'success'
                        data['plausibility_message'] = f'Plausibel ({diff_percent:.1f}% Abweichung zu manuellem Stand)'
        
        result.append(data)
    return jsonify(result), 200

def _stand_text(wert: float) -> str:
    return f'{wert:.3f}'.rstrip('0').rstrip('.').replace('.', ',')


def _ablesung_pruefen(meter_id: int, datum: date, wert: float, wert_nt, eigene_id=None):
    """NK-216 (F1): was nie stimmen kann, ist ein Fehler; was selten stimmt, eine Frage.

    Negative Staende und Ablesungen in der Zukunft gibt es nicht (400). Ein
    Stand unter dem vorigen oder ueber dem folgenden und ein zweiter Stand
    am selben Tag sind fast immer Tippfehler -- der Kern rechnet sie aber
    klaglos in jede Abrechnung. Dafuer liefert die Funktion den Text der
    Rueckfrage; die Route antwortet 409, ausser der Nutzer hat bestaetigt.
    """
    if wert < 0:
        raise EingabeFehler('Ein Zählerstand kann nicht negativ sein.', 'value')
    if wert_nt is not None and wert_nt < 0:
        raise EingabeFehler('Ein Zählerstand kann nicht negativ sein.', 'value_nt')
    # Der Tag, den der Vermieter in Berlin liest -- nicht der des Servers.
    if datum > zeit.als_ortsdatum(zeit.jetzt_utc()):
        raise EingabeFehler('Das Ablesedatum liegt in der Zukunft.', 'reading_date')

    andere = [r for r in MeterReading.query.filter_by(meter_id=meter_id).all() if r.id != eigene_id]
    if any(r.reading_date == datum for r in andere):
        return (f'Für diesen Zähler gibt es am {datum.strftime("%d.%m.%Y")} schon einen Stand. '
                'Trotzdem einen zweiten speichern?')
    vorher = max((r for r in andere if r.reading_date < datum), key=lambda r: r.reading_date, default=None)
    nachher = min((r for r in andere if r.reading_date > datum), key=lambda r: r.reading_date, default=None)
    # Beim Zweitarifzaehler laeuft das NT-Zaehlwerk genauso nur vorwaerts.
    for stand, feld, name in ((wert, 'value', 'Stand'), (wert_nt, 'value_nt', 'NT-Stand')):
        frueher = getattr(vorher, feld, None)
        spaeter = getattr(nachher, feld, None)
        if stand is not None and frueher is not None and stand < frueher:
            return (f'Der {name} {_stand_text(stand)} ist kleiner als der vorige vom '
                    f'{vorher.reading_date.strftime("%d.%m.%Y")} ({_stand_text(frueher)}). '
                    'Ein Zähler läuft nicht rückwärts. Trotzdem speichern?')
        if stand is not None and spaeter is not None and stand > spaeter:
            return (f'Der {name} {_stand_text(stand)} ist größer als der folgende vom '
                    f'{nachher.reading_date.strftime("%d.%m.%Y")} ({_stand_text(spaeter)}). '
                    'Trotzdem speichern?')
    return None


def _beide_zaehlwerke_pruefen(meter: Meter, wert_nt) -> None:
    """Am Zweitarifzaehler gehoert zu jedem Stand auch der NT-Stand (R-NUM-06).

    Der Kern liest einen fehlenden NT-Stand als 0; das NT-Register liefe
    rechnerisch rueckwaerts und der Verbrauch schrumpfte still. Darum ist
    das eine Absage (400) wie beim Zaehlerwechsel, keine Rueckfrage.
    """
    if meter.has_dual_tariff and wert_nt is None:
        raise EingabeFehler(
            'Der Zähler hat zwei Tarife. Bitte auch den NT-Stand eintragen.', 'value_nt')


def _nt_stand_pruefen(meter, wert_nt, bisher=None):
    """Ein NT-Stand gehoert nur an einen Zweitarifzaehler -- hart, ohne Rueckfrage.

    Der Kern zaehlt ``value + value_nt`` als Stand; am Eintarifzaehler landete
    der NT-Wert also im Verbrauch. Der Tabellenimport weist das schon ab. Ein
    leeres Feld und ein unveraendert mitgeschickter Altwert (``bisher``) gehen
    durch, damit sich alte Staende weiter bearbeiten und berichtigen lassen.
    """
    if wert_nt is None or meter.has_dual_tariff or wert_nt == bisher:
        return
    raise EingabeFehler('Der Zähler hat nur einen Tarif. Ein NT-Stand gehört nicht dazu.',
                        'value_nt')


@app.route('/api/readings', methods=['POST'])
def create_reading():
    eingabe = Eingabe.aus_request()
    meter_id = eingabe.ganzzahl('meter_id', pflicht=True)
    reading_date = eingabe.datum('reading_date', pflicht=True)
    value = eingabe.kommazahl('value', pflicht=True)
    value_nt = eingabe.kommazahl('value_nt')
    is_official_invoice = eingabe.wahrheit('is_official_invoice')
    provider_id = eingabe.ganzzahl('provider_id') if is_official_invoice else None
    # Die Ablesungsart (NK-051): fehlt sie, ist es die gewoehnliche Ablesung.
    # Nur "zwischenablesung" markiert den Stand zum Datum eines
    # Nutzerwechsels als den Messwert der Grenze (§ 9b HeizkostenV).
    ablesungsart = eingabe.text('ablesungsart') or ABLESUNG
    if ablesungsart not in ABLESUNGSARTEN:
        raise EingabeFehler(
            f'Die Ablesungsart „{ablesungsart}“ gibt es nicht. Erlaubt sind: '
            f'{", ".join(ABLESUNGSARTEN)}.', 'ablesungsart')

    meter = Meter.query.get_or_404(meter_id)
    # Auch mit trotzdem: ein NT-Stand am Eintarifzaehler ist kein Tippfehler,
    # den man bestaetigen koennte, und am Zweitarifzaehler gehoeren beide
    # Zaehlwerke dazu. Vor dem Foto, damit nichts in der Ablage liegt.
    _nt_stand_pruefen(meter, value_nt)
    _beide_zaehlwerke_pruefen(meter, value_nt)
    # Vor dem Wechseltag gehoert ein Stand an den alten Zaehler, nach dem
    # Ausbau an den neuen: hart, wie im Wechseldialog, und bevor ein Foto in
    # der Ablage liegt.
    absage = ausserhalb_der_kette(meter, reading_date)
    if absage:
        raise EingabeFehler(absage, 'reading_date')
    frage = _ablesung_pruefen(meter_id, reading_date, value, value_nt)
    if frage and not eingabe.wahrheit('trotzdem'):
        return jsonify({'error': frage, 'nachfrage': True}), 409

    document_path = None
    foto = eingabe.datei('file')
    if foto:
        apt_name = meter.apartment.name if meter.apartment else None
        document_path = nas_handler.save_reading_photo(
            file=foto,
            category_name=meter.category.name,
            property_name=meter.property.name,
            apartment_name=apt_name,
            reading_date=reading_date
        )
            
    new_reading = MeterReading(
        meter_id=meter_id,
        reading_date=reading_date,
        value=value,
        value_nt=value_nt,
        is_official_invoice=is_official_invoice,
        provider_id=provider_id,
        document_path=document_path,
        ablesungsart=ablesungsart,
    )
    db.session.add(new_reading)
    db.session.commit()
    return jsonify({'id': new_reading.id}), 201

@app.route('/api/readings/<int:id>', methods=['PUT'])
def update_reading(id):
    reading = MeterReading.query.get_or_404(id)
    
    eingabe = Eingabe.aus_request()
    stand_vorher = (reading.reading_date, reading.value, reading.value_nt)

    if eingabe.vorhanden('reading_date'):
        reading.reading_date = eingabe.datum('reading_date', pflicht=True)
    if eingabe.vorhanden('value'):
        reading.value = eingabe.kommazahl('value', pflicht=True)
    if eingabe.vorhanden('value_nt'):
        reading.value_nt = eingabe.kommazahl('value_nt')
    if eingabe.vorhanden('is_official_invoice'):
        reading.is_official_invoice = eingabe.wahrheit('is_official_invoice')
    if eingabe.vorhanden('provider_id'):
        # Der Anbieter haengt am Kennzeichen: ohne Abrechnung des Versorgers
        # gehoert kein Anbieter an den Stand.
        reading.provider_id = eingabe.ganzzahl('provider_id') if reading.is_official_invoice else None
    if eingabe.vorhanden('ablesungsart'):
        # Die Ablesungsart (NK-051) laesst sich nachtraeglich berichtigen:
        # wer bei einem Nutzerwechsel vergessen hat, die Zwischenablesung
        # als solche zu markieren, korrigiert hier, statt den Stand neu
        # anzulegen.
        art = eingabe.text('ablesungsart', pflicht=True)
        if art not in ABLESUNGSARTEN:
            raise EingabeFehler(
                f'Die Ablesungsart „{art}“ gibt es nicht. Erlaubt sind: '
                f'{", ".join(ABLESUNGSARTEN)}.', 'ablesungsart')
        reading.ablesungsart = art

    # Wer den NT-Stand mitschickt und leer laesst, wuerde ihn am
    # Zweitarifzaehler loeschen. Wer ihn nicht mitschickt, laesst ihn stehen.
    if eingabe.vorhanden('value_nt'):
        try:
            _beide_zaehlwerke_pruefen(reading.meter, reading.value_nt)
        except EingabeFehler:
            db.session.rollback()
            raise

    # Geprueft wird nur, was sich am Stand aendert: wer nur Foto, Ablesungsart oder
    # Anbieter nachtraegt, soll nicht die alte Rueckfrage noch einmal sehen.
    frage = None
    if (reading.reading_date, reading.value, reading.value_nt) != stand_vorher:
        try:
            _nt_stand_pruefen(reading.meter, reading.value_nt, bisher=stand_vorher[2])
            if reading.reading_date != stand_vorher[0]:
                absage = ausserhalb_der_kette(reading.meter, reading.reading_date)
                if absage:
                    raise EingabeFehler(absage, 'reading_date')
            frage = _ablesung_pruefen(reading.meter_id, reading.reading_date, reading.value,
                                      reading.value_nt, eigene_id=reading.id)
        except EingabeFehler:
            db.session.rollback()
            raise
    if frage and not eingabe.wahrheit('trotzdem'):
        db.session.rollback()
        return jsonify({'error': frage, 'nachfrage': True}), 409

    foto = eingabe.datei('file')
    if foto:
        meter = reading.meter
        apt_name = meter.apartment.name if meter.apartment else None
        new_path = nas_handler.save_reading_photo(
            file=foto,
            category_name=meter.category.name,
            property_name=meter.property.name,
            apartment_name=apt_name,
            reading_date=reading.reading_date
        )
        if new_path:
            reading.document_path = new_path
                
    db.session.commit()
    return jsonify({'id': reading.id}), 200

@app.route('/api/readings/<int:id>', methods=['DELETE'])
def delete_reading(id):
    reading = MeterReading.query.get_or_404(id)
    # Hart, ohne nachfrage und trotzdem: der Verbrauch aenderte sich still.
    absage = loeschen_verschiebt_den_wechsel(reading)
    if absage:
        return jsonify({'error': absage}), 409
    db.session.delete(reading)
    db.session.commit()
    return jsonify({'message': 'deleted'})

@app.route('/api/readings/check_plausibility', methods=['POST'])
def check_plausibility():
    # Die Oberflaeche fragt hier waehrend der Eingabe an und liest status und
    # message, nicht error. Der EingabeFehler wird darum hier abgefangen und
    # in genau diese Form uebersetzt, statt in die 400 aus init_validation zu
    # laufen.
    try:
        eingabe = Eingabe.aus_request()
        meter_id = eingabe.ganzzahl('meter_id', pflicht=True)
        reading_date = eingabe.datum('reading_date', pflicht=True)
        value = eingabe.kommazahl('value', standard=0.0)
    except EingabeFehler as fehler:
        return jsonify({'status': 'unknown', 'message': fehler.meldung}), 400
        
    meter = Meter.query.get(meter_id)
    if not meter:
        return jsonify({'status': 'unknown', 'message': 'Meter not found'}), 404
        
    if meter.is_main_meter:
        all_sub_meters = Meter.query.filter_by(property_id=meter.property_id, category_id=meter.category_id, is_main_meter=False).all()
        sub_meter_sum = 0.0
        all_found = True
        
        if len(all_sub_meters) > 0:
            for sub_m in all_sub_meters:
                sub_readings = MeterReading.query.filter_by(meter_id=sub_m.id).all()
                if not sub_readings:
                    all_found = False
                    break
                closest_sub = min(sub_readings, key=lambda r: abs((r.reading_date - reading_date).days))
                if abs((closest_sub.reading_date - reading_date).days) > 30:
                    all_found = False
                    break
                sub_meter_sum += closest_sub.value
                
            if all_found:
                diff = value - sub_meter_sum
                status = 'success' if diff >= 0 else 'warning'
                msg_prefix = 'Plausibel.' if diff >= 0 else 'Achtung: Negativer Allgemeinverbrauch!'
                return jsonify({
                    'status': status,
                    'message': f"{msg_prefix} Hauptzähler: {value:.1f} | Σ Unterzähler: {sub_meter_sum:.1f} | Differenz (Allgemein): {diff:.1f}",
                    'main_value': value,
                    'sub_sum': sub_meter_sum,
                    'diff': diff
                }), 200
                
    # Fallback to normal check
    # Find manual readings for this meter
    manual_readings = MeterReading.query.filter_by(
        meter_id=meter_id, 
        is_official_invoice=False
    ).all()
    
    if not manual_readings:
        return jsonify({'status': 'ok', 'message': 'Keine manuellen Vergleichswerte gefunden.'}), 200
        
    # Find closest reading
    closest_reading = min(manual_readings, key=lambda r: abs((r.reading_date - reading_date).days))
    days_diff = abs((closest_reading.reading_date - reading_date).days)
    
    if days_diff > 30:
        return jsonify({'status': 'ok', 'message': 'Keine zeitnahen Ablesungen gefunden.'}), 200
        
    # Calculate difference
    diff_abs = abs(closest_reading.value - value)
    if closest_reading.value == 0:
        diff_percent = 100 if value > 0 else 0
    else:
        diff_percent = (diff_abs / closest_reading.value) * 100
        
    if diff_percent > 10:
        return jsonify({
            'status': 'warning', 
            'message': f'Achtung! Der manuell abgelesene Wert am {closest_reading.reading_date.strftime("%d.%m.%Y")} war {closest_reading.value}. Die Abweichung beträgt {diff_percent:.1f}%.',
            'closest_value': closest_reading.value,
            'closest_date': closest_reading.reading_date.isoformat(),
            'diff_percent': diff_percent
        }), 200
        
    return jsonify({
        'status': 'success',
        'message': f'Plausibel. Manueller Wert vom {closest_reading.reading_date.strftime("%d.%m.%Y")}: {closest_reading.value} ({diff_percent:.1f}% Abweichung).',
        'closest_value': closest_reading.value,
        'closest_date': closest_reading.reading_date.isoformat(),
        'diff_percent': diff_percent
    }), 200


# Dateien nur per Kennung (NK-129, F-55, F-59). Bis hierher nahm /api/files
# einen Pfad aus der Anfrage und lieferte die Datei mit geratenem Typ aus.
# Jetzt nennt die Oberflaeche die Art und die Kennung des Datensatzes, der
# Pfad kommt aus der Datenbank und bleibt im Belegordner.
DATEIARTEN_AUSLIEFERUNG = ('ablesung', 'rechnung', 'dokument', 'abrechnung',
                           'abrechnung-detailliert', 'mietvertrag')


def _gespeicherter_pfad(art, kennung):
    """(Pfad aus der Datenbank, Anzeigename) fuer eine Datei, oder 404."""
    from flask import abort

    if art == 'ablesung':
        zeile = db.get_or_404(MeterReading, kennung)
        return zeile.document_path, None
    if art == 'rechnung':
        zeile = db.get_or_404(CostInvoice, kennung)
        if zeile.document is not None and zeile.document.document_path:
            return zeile.document.document_path, zeile.document.filename
        return zeile.document_path, None
    if art == 'dokument':
        zeile = db.get_or_404(InvoiceDocument, kennung)
        return zeile.document_path, zeile.filename
    if art in ('abrechnung', 'abrechnung-detailliert'):
        zeile = db.get_or_404(TenantBillingReport, kennung)
        if art == 'abrechnung':
            return zeile.document_path, None
        return zeile.document_path_detailed, None
    if art == 'mietvertrag':
        zeile = db.get_or_404(Tenant, kennung)
        return zeile.contract_path, None
    abort(404)


def datei_antwort(gespeichert, anzeigename=None):
    """Die sichere Antwort fuer einen Pfad aus der Datenbank (NK-129)."""
    pfad = uploads.pfad_aufloesen(nas_handler.nas_mount_path, gespeichert)
    if pfad is None:
        return jsonify({'error': 'Die Datei liegt nicht (mehr) im Belegordner.'}), 404
    return uploads.ausliefern(pfad, anzeigename)


@app.route('/api/belege/export', methods=['GET'])
def belege_exportieren():
    """Alle Belege (oder die einer Immobilie) als ZIP mit sprechenden Namen
    (NK-131, D-87). Die Ablage selbst kennt nur neutrale Namen."""
    from nebenkostenfix import belege_export

    property_id = request.args.get('property_id', type=int)
    if property_id is not None:
        db.get_or_404(Property, property_id)
    inhalt, _bericht = belege_export.zip_erstellen(nas_handler.nas_mount_path,
                                                  property_id)
    return send_file(io.BytesIO(inhalt), mimetype='application/zip',
                     as_attachment=True,
                     download_name=f'Belege_{date.today().isoformat()}.zip')


@app.route('/api/dateien/<art>/<int:kennung>', methods=['GET'])
def datei_ausliefern(art, kennung):
    """Eine abgelegte Datei, benannt nach Art und Kennung ihres Datensatzes."""
    if art not in DATEIARTEN_AUSLIEFERUNG:
        return jsonify({'error': 'Diese Dateiart gibt es nicht.'}), 404
    gespeichert, anzeigename = _gespeicherter_pfad(art, kennung)
    if not gespeichert:
        return jsonify({'error': 'Zu diesem Eintrag ist keine Datei hinterlegt.'}), 404
    return datei_antwort(gespeichert, anzeigename)

@app.route('/api/tenants/<int:tenant_id>/zeitraumvorschlag', methods=['GET'])
def get_zeitraumvorschlag(tenant_id):
    """Welcher Abrechnungszeitraum passt -- und warum (NK-186)."""
    from nebenkostenfix.rechenkern import BillingDataError as KernFehler
    from nebenkostenfix.zeitraumvorschlag import vorschlag
    db.get_or_404(Tenant, tenant_id)
    try:
        return jsonify(vorschlag(tenant_id, date.today())), 200
    except KernFehler as e:
        return jsonify({'beginn': None, 'ende': None, 'gruende': [str(e)]}), 200

# --- Tenant Cost Profiles ---
@app.route('/api/tenants/<int:tenant_id>/profiles/percentages', methods=['GET'])
def get_tenant_percentage_totals(tenant_id):
    from nebenkostenfix.prozent import summenabschnitte
    from nebenkostenfix.prozentprofile import andere_anteile
    from nebenkostenfix.zeitraum import grenze

    mieter = db.get_or_404(Tenant, tenant_id)
    andere = andere_anteile(mieter)
    return jsonify({
        k.id: [{'start': von.isoformat(), 'end': bis.isoformat() if bis else None,
                'percentage': str(summe)}
               for von, bis, summe in summenabschnitte(
                   andere.get(k.id, []), mieter.move_in_date,
                   grenze(mieter.move_out_date) if mieter.move_out_date else None)]
        for k in CostCategory.query.all()
    }), 200


@app.route('/api/tenants/<int:tenant_id>/profiles', methods=['GET'])
def get_tenant_profiles(tenant_id):
    db.get_or_404(Tenant, tenant_id)
    profiles = TenantCostProfile.query.filter_by(tenant_id=tenant_id).all()
    kostenarten = {k.id: k for k in CostCategory.query.all()}
    result = {}
    for p in profiles:
        result[p.category_id] = ({'billing_type': p.billing_type, 'percentage': str(p.percentage)}
                                 if p.billing_type == 'prozent' else p.billing_type)
        kat = kostenarten.get(p.category_id)
        if p.billing_type == 'prozent' and kat and betrkv.ist_heizkosten(kat.name, kat.betrkv_nr):
            result[p.category_id]['heizkostenv_bestaetigt'] = p.heizkostenv_bestaetigt
    return jsonify(result), 200

@app.route('/api/tenants/<int:tenant_id>/profiles', methods=['POST'])
def save_tenant_profiles(tenant_id):
    from nebenkostenfix.prozentprofile import pruefe_summe

    # Erst den Mieter: SQLite setzt den Fremdschluessel nicht durch und
    # vergibt eine freie Nummer neu. Profile fuer eine unbekannte Nummer
    # erbte sonst der naechste neue Mieter, etwa 'ignoriert' fuer eine
    # Kostenart, die dann still in seiner Abrechnung fehlte.
    mieter = db.get_or_404(Tenant, tenant_id)
    # Gesperrt heisst geloescht (R-DSGVO-02), siehe
    # save_haushaltsgroesse. Hier wiegt es doppelt: die Route loescht die
    # aufbewahrten Profile und legt neue an.
    sperre = _gesperrt_text(
        mieter, 'Kostenprofile lassen sich dafür nicht mehr ändern.')
    if sperre:
        return jsonify({'error': sperre}), 409
    # Geprueft wird vor dem Loeschen: die alten Profile sind weg, sobald die
    # Schleife laeuft, und eine Absage mittendrin liesse den Mieter ohne
    # Kostenprofile zurueck. Die Namen der Kostenarten gehen mit in die
    # Pruefung, damit die Meldung die Zeile benennt (F-25, NK-096).
    kostenarten = {k.id: k for k in CostCategory.query.all()}
    namen = {k.id: k.name for k in kostenarten.values()}
    profile = kostenprofile(request.get_json(silent=True), namen)
    # Dann jede Kostenart, aus demselben Grund wie beim Mieter: Ein Profil
    # fuer eine freie Nummer erbte die naechste neue Kostenart, etwa
    # 'ignoriert', und sie fiele still aus der Abrechnung dieses Mieters.
    # delete_category raeumt die Profile deshalb beim Loeschen ab; hier wird
    # der Weg beim Speichern zu. Auch das vor dem Loeschen, damit die alten
    # Profile bei einer Absage vollstaendig bleiben. validation.py kann das
    # nicht pruefen, sie fragt die Datenbank absichtlich nicht.
    for nummer in profile:
        if nummer not in namen:
            raise EingabeFehler(
                f'Die Kostenart Nr. {nummer} gibt es nicht (mehr). '
                'Bitte laden Sie die Seite neu.', feld=f'kostenart_{nummer}')
    heizkosten_ids = {k.id for k in kostenarten.values() if betrkv.ist_heizkosten(k.name, k.betrkv_nr)}
    for kat_id, wert in profile.items():
        if (kat_id in heizkosten_ids and isinstance(wert, dict)
                and wert.get('heizkostenv_bestaetigt') is not True):
            raise EingabeFehler(
                f'Kostenart „{namen[kat_id]}“: Bitte den Hinweis zu § 2 HeizkostenV '
                'lesen und die Prüfung der Zulässigkeit ausdrücklich bestätigen.',
                feld=f'kostenart_{kat_id}')
    pruefe_summe(mieter, profile, namen)
    TenantCostProfile.query.filter_by(tenant_id=tenant_id).delete()

    for cat_id, wert in list(profile.items()):
        billing_type = wert['billing_type'] if isinstance(wert, dict) else wert
        eintrag = TenantCostProfile(
            tenant_id=tenant_id,
            category_id=cat_id,
            billing_type=billing_type,
            percentage=wert['percentage'] if isinstance(wert, dict) else None,
            heizkostenv_bestaetigt=(cat_id in heizkosten_ids and isinstance(wert, dict)
                                   and wert.get('heizkostenv_bestaetigt') is True)
        )
        db.session.add(eintrag)

    db.session.commit()
    return jsonify({'message': 'Profiles saved'}), 200

# --- Invoice Documents ---
@app.route('/api/invoice_documents', methods=['GET'])
def get_invoice_documents():
    docs = InvoiceDocument.query.filter_by(is_collective=True).all()
    result = []
    for d in docs:
        result.append({
            'id': d.id,
            'property_id': d.property_id,
            'property_name': d.property.name if d.property else 'Unknown',
            'filename': d.filename,
            'document_path': d.document_path,
            'upload_date': d.upload_date.isoformat(),
            'description': d.description
        })
    return jsonify(result), 200

@app.route('/api/invoice_documents', methods=['POST'])
def create_invoice_document():
    eingabe = Eingabe.aus_request()
    property_id = eingabe.ganzzahl('property_id', pflicht=True)
    description = eingabe.text('description', standard='', maxlaenge=1000)
    file = eingabe.datei('file', pflicht=True)

    prop = Property.query.get_or_404(property_id)

    document_path, filename = nas_handler.save_general_document(file, prop.name)
    
    doc = InvoiceDocument(
        property_id=property_id,
        filename=filename,
        document_path=document_path,
        description=description
    )
    db.session.add(doc)
    db.session.commit()
    
    return jsonify({'id': doc.id, 'filename': filename}), 201

@app.route('/api/invoice_documents/<int:doc_id>', methods=['DELETE'])
def delete_invoice_document(doc_id):
    doc = InvoiceDocument.query.get_or_404(doc_id)
    
    # Check if invoices use it
    if CostInvoice.query.filter_by(invoice_document_id=doc.id).first():
        return jsonify({'error': 'Document is in use by an invoice'}), 400
        
    try:
        # Delete file from NAS
        nas_handler.delete_file(doc.document_path)
    except Exception:
        # Der Datenbankeintrag verschwindet trotzdem: eine Karteileiche ohne
        # Datei ist besser als ein Beleg, der sich nicht loeschen laesst, weil
        # die NAS gerade nicht da ist. Die Datei bleibt liegen, das Protokoll
        # sagt welche.
        protokoll.warning('Datei blieb im Belegordner liegen: %s',
                          doc.document_path, exc_info=True)
        
    db.session.delete(doc)
    db.session.commit()
    
    return '', 204

@app.route('/api/invoice_documents/<int:doc_id>', methods=['PUT'])
def update_invoice_document(doc_id):
    doc = InvoiceDocument.query.get_or_404(doc_id)
    eingabe = Eingabe.aus_request()
    property_id = eingabe.ganzzahl('property_id', pflicht=True)
    description = eingabe.text('description', standard='', maxlaenge=1000)

    prop = Property.query.get_or_404(property_id)

    doc.property_id = property_id
    doc.description = description

    file = eingabe.datei('file')
    alte_datei = neue_datei = None
    if file:
        alte_datei = doc.document_path
        neue_datei, filename = nas_handler.save_general_document(file, prop.name)
        doc.document_path = neue_datei
        doc.filename = filename

    _festschreiben_mit_neuer_datei(neue_datei)
    # Die alte Datei erst nach dem Commit: scheitert er, zeigt die Zeile noch
    # auf sie (wie beim Mietvertrag).
    if alte_datei and alte_datei != neue_datei:
        _ersetzte_datei_loeschen(alte_datei)
    return jsonify({'id': doc.id, 'filename': doc.filename}), 200

# --- Invoices ---
def _direkte_heizrechnung(eingabe) -> bool:
    """Wohnung gesetzt und Kostenart mit BetrKV Nr. 4, 5 oder 6 (Gasetagenheizung)."""
    if eingabe.ganzzahl('apartment_id') is None:
        return False
    kategorie_id = eingabe.ganzzahl('category_id')
    kategorie = db.session.get(CostCategory, kategorie_id) if kategorie_id else None
    return bool(kategorie and kategorie.betrkv_nr in betrkv.GESPERRT)


def _rechnungsfelder(eingabe):
    """Die Felder einer Kostenrechnung, einmal gelesen fuer Anlegen und Aendern.

    Bis NK-028 standen dieselben dreizehn Felder in zwei fast gleichen
    Bloecken. Fast gleich heisst: bei der naechsten Aenderung wird einer von
    beiden vergessen.

    Die Tarifpreise gehoeren zusammen (NK-055, dieselbe Regel wie der CHECK
    in der Datenbank): ein Preis ohne seinen Partner wuerde eine Aufteilung
    des Rechnungsbetrags auf HT und NT behaupten, die der Beleg nicht
    hergibt.
    """
    preis_ht = eingabe.einheitspreis('preis_ht')
    preis_nt = eingabe.einheitspreis('preis_nt')
    if (preis_ht is None) != (preis_nt is None):
        raise EingabeFehler(
            'Die Tarifpreise gehören zusammen: Geben Sie sowohl den Hoch- als '
            'auch den Niedertarif an, oder keinen von beiden.')

    # Anlage und Posten des § 7 Abs. 2 (D-44): beide stehen an der Rechnung,
    # keins von beiden allein.
    anlage_id = eingabe.ganzzahl('heizungsanlage_id')
    art_roh = eingabe.text('heizkostenart')
    if (anlage_id is None) != (not art_roh):
        raise EingabeFehler(
            'Heizkostenrechnung braucht beides: die Anlage, die sie betrifft, '
            'und den Posten des § 7 Abs. 2 HeizkostenV, den sie trägt '
            '(Brennstoff, Betriebsstrom, Wartung, …).', 'heizkostenart')
    if art_roh:
        try:
            heizkostenart = pruefe_kostenart(art_roh)
        except HeizungsFehler as fehler:
            raise EingabeFehler(str(fehler), 'heizkostenart') from fehler
    else:
        heizkostenart = None
    if anlage_id is not None:
        Heizungsanlage.query.get_or_404(anlage_id)

    # Die CO2-Angaben des Lieferanten (NK-053, D-54): uebernehmen, was der
    # Beleg ausweist. Sie gehoeren zur Heizkostenrechnung; ohne Anlage
    # waeren sie ein Ausweis ohne Ort.
    co2_roh = eingabe.geldbetrag('co2_kosten', min_wert=0)
    emission_roh = eingabe.kommazahl('co2_emission_kg', min_wert=0)
    if co2_roh is not None or emission_roh is not None:
        # Gasetagenheizung (§ 5 Abs. 1 S. 2 CO2KostAufG): ohne Anlage nur an
        # einer Heizrechnung (BetrKV Nr. 4, 5 oder 6), die einer Wohnung
        # zugeordnet ist. Der CHECK in der Datenbank prueft nur die Wohnung.
        if anlage_id is None and not _direkte_heizrechnung(eingabe):
            raise EingabeFehler(
                'Die CO2-Angaben gehören zu einer Heizkostenrechnung. '
                'Wählen Sie die Anlage, die der Beleg betrifft, oder ordnen '
                'Sie die Heizrechnung (Kostenart Heizung, Warmwasser oder '
                'verbundene Anlage) einer Wohnung zu.',
                'heizungsanlage_id')
        if (co2_roh is None) != (emission_roh is None):
            raise EingabeFehler(
                'Die CO2-Angaben gehören zusammen: tragen Sie die Kosten und '
                'die Emissionen ein oder keine von beiden.', 'co2_kosten')
    co2_kosten = co2_roh
    co2_emission_kg = (None if emission_roh is None
                       else Decimal(str(emission_roh)))

    # F-137: der Grundpreis ist ein Teil des Betrags (derselbe CHECK steht
    # in der Datenbank).
    amount = eingabe.geldbetrag('amount', pflicht=True)
    grundpreis = eingabe.geldbetrag('grundpreis', min_wert=0)
    if grundpreis is not None and grundpreis > amount:
        raise EingabeFehler(
            'Der Grundpreis ist ein Teil des Rechnungsbetrags und kann nicht '
            'größer sein als er.', 'grundpreis')

    # NK-268 (R-35A-01): der Lohnanteil nach § 35a EStG steht an der
    # Rechnung, mit seiner Art; beides oder keines (derselbe CHECK steht in
    # der Datenbank).
    art_35a = eingabe.text('art_35a') or None
    lohnanteil = eingabe.geldbetrag('lohnanteil', min_wert=0)
    if art_35a is not None and art_35a not in ARTEN_35A:
        raise EingabeFehler(
            'Unbekannte Art nach § 35a EStG. Wählen Sie haushaltsnahe '
            'Dienstleistungen oder Handwerkerleistungen.', 'art_35a')
    if (art_35a is None) != (lohnanteil is None):
        raise EingabeFehler(
            'Der Lohnanteil nach § 35a EStG braucht beides: die Art der '
            'Leistung und den Betrag, oder keines von beiden.',
            'lohnanteil' if art_35a else 'art_35a')
    if lohnanteil is not None and lohnanteil > amount:
        raise EingabeFehler(
            'Der Lohnanteil ist ein Teil des Rechnungsbetrags und kann nicht '
            'größer sein als er.', 'lohnanteil')

    # Die Menge laut Beleg in kWh: nur zur Pruefung der Zaehlereinheit
    # (m³ statt kWh), kein Betrag haengt daran (derselbe CHECK steht in
    # der Datenbank).
    menge_roh = eingabe.kommazahl('menge_kwh', min_wert=0)
    menge_kwh = None if menge_roh is None else Decimal(str(menge_roh))

    felder = {
        'category_id': eingabe.ganzzahl('category_id', pflicht=True),
        'property_id': eingabe.ganzzahl('property_id', pflicht=True),
        'amount': amount,
        'grundpreis': grundpreis,
        'art_35a': art_35a,
        'lohnanteil': lohnanteil,
        'menge_kwh': menge_kwh,
        'invoice_number': eingabe.text('invoice_number', standard='', maxlaenge=100),
        'provider_id': eingabe.ganzzahl('provider_id'),
        'start_date': eingabe.datum('start_date', pflicht=True),
        'end_date': eingabe.datum('end_date', pflicht=True),
        # Das Datum des Belegs (NK-058). Freiwillig, weil der Altbestand
        # keines traegt; die Belegliste weist es aus, wo es da ist.
        'rechnungsdatum': eingabe.datum('rechnungsdatum'),
        'document_pages': eingabe.text('document_pages', standard='', maxlaenge=100),
        'description': eingabe.text('description', standard='', maxlaenge=1000),
        'apartment_id': eingabe.ganzzahl('apartment_id'),
        'invoice_document_id': eingabe.ganzzahl('invoice_document_id'),
        'preis_ht': preis_ht,
        'preis_nt': preis_nt,
        # Die Heizkosten-Felder (NK-125): Anlage und Kostenart gehoeren
        # zusammen (D-44), und die CO2-Angaben des Belegs haben ohne Anlage
        # nichts zu suchen (die Aufteilung des § 5 CO2KostAufG rechnet die
        # Anwendung nur, wo eine Anlage Heizkosten verteilt).
        'heizungsanlage_id': eingabe.ganzzahl('heizungsanlage_id'),
        'heizkostenart': heizkostenart,
        'co2_kosten': co2_kosten,
        'co2_emission_kg': co2_emission_kg,
    }

    # Eine Rechnung, die vor ihrem Beginn endet, fehlte still in der
    # Abrechnung. Der Tabellenimport weist sie ebenso ab. Zuletzt geprueft,
    # damit die Meldungen zu den anderen Feldern ihre Reihenfolge behalten.
    beginn, ende = felder['start_date'], felder['end_date']
    if ende < beginn:
        raise EingabeFehler(
            f"Das Ende des Zeitraums ({ende.strftime('%d.%m.%Y')}) liegt vor "
            f"dem Beginn ({beginn.strftime('%d.%m.%Y')}). Bitte prüfen Sie "
            'die beiden Daten.', 'end_date')
    return felder


@app.route('/api/invoices', methods=['GET'])
def get_invoices():
    invoices = CostInvoice.query.all()
    result = []
    for i in invoices:
        result.append({
            'id': i.id,
            'category_id': i.category_id,
            'category_name': i.category.name,
            'property_id': i.property_id,
            'property_name': i.property.name,
            'start_date': i.start_date.isoformat(),
            'end_date': i.end_date.isoformat(),
            'amount': i.amount,
            'invoice_number': i.invoice_number,
            'rechnungsdatum': i.rechnungsdatum.isoformat() if i.rechnungsdatum else None,
            'provider_id': i.provider_id,
            'provider_name': i.provider.name if i.provider else None,
            'document_path': i.document.document_path if i.document else i.document_path, # fallback to legacy
            'invoice_document_id': i.invoice_document_id,
            'document_pages': i.document_pages,
            'filename': i.document.filename if i.document else None,
            'description': i.description,
            'apartment_id': i.apartment_id,
            'preis_ht': i.preis_ht,
            'preis_nt': i.preis_nt,
            'grundpreis': i.grundpreis,
            'art_35a': i.art_35a,
            'lohnanteil': i.lohnanteil,
            'menge_kwh': i.menge_kwh,
            # Die Heizkosten-Felder (NK-125, D-44): Anlage und Posten des
            # § 7 Abs. 2 stehen an der Rechnung; die CO2-Angaben kommen
            # vom Lieferantenbeleg (D-54, uebernehmen statt rechnen).
            'heizungsanlage_id': i.heizungsanlage_id,
            'heizungsanlage_name': (i.heizungsanlage.name
                                    if i.heizungsanlage else None),
            'heizkostenart': i.heizkostenart,
            'co2_kosten': i.co2_kosten,
            'co2_emission_kg': i.co2_emission_kg,
        })
    return jsonify(result), 200

def _dublettenhinweis(eingabe, felder, bisher=None):
    """Hinweis auf eine gleiche Rechnung im Bestand: ``(Text, erst fragen?)``.

    Gefragt wird nur, wer ``dublette_fragen`` mitschickt, also die Oberfläche;
    sie bestätigt mit ``trotzdem``. Skripte und Programme mit
    Zugriffsschlüssel kennen die Rückfrage nicht: für sie wird gespeichert wie
    bisher, und der Text steht als ``hinweis`` in der Antwort.

    ``bisher`` ist die Rechnung vor dem Ändern. Wem sie schon vorher glich,
    der zählt nicht: eine bestätigte Dublette fragt nicht bei jeder Notiz neu.
    """
    if eingabe.wahrheit('trotzdem'):
        return '', False
    neu = SimpleNamespace(**felder, id=bisher.id if bisher else None)
    bekannt = {r.id for r in doppelte_rechnung.gleiche_im_bestand(bisher)} if bisher else set()
    text = doppelte_rechnung.meldung(
        [r for r in doppelte_rechnung.gleiche_im_bestand(neu) if r.id not in bekannt])
    return text, bool(text) and eingabe.wahrheit('dublette_fragen')


@app.route('/api/invoices', methods=['POST'])
def create_invoice():
    eingabe = Eingabe.aus_request()
    felder = _rechnungsfelder(eingabe)
    invoice_document_id = felder['invoice_document_id']

    category = CostCategory.query.get_or_404(felder['category_id'])
    prop = Property.query.get_or_404(felder['property_id'])

    # Vor der Ablage der Datei: eine Rückfrage hinterlässt nichts.
    hinweis, fragen = _dublettenhinweis(eingabe, felder)
    if fragen:
        return jsonify({'error': f'{hinweis} Trotzdem speichern?', 'nachfrage': True}), 409

    document_path = None
    file = eingabe.datei('file')
    if file:
        rel_path, filename = nas_handler.save_general_document(file, prop.name)
        doc = InvoiceDocument(
            property_id=felder['property_id'],
            filename=filename,
            document_path=rel_path,
            description=f"{category.name} Rechnung",
            is_collective=False
        )
        db.session.add(doc)
        db.session.flush() # get id
        invoice_document_id = doc.id
        document_path = rel_path

    invoice = CostInvoice(
        category_id=felder['category_id'],
        property_id=felder['property_id'],
        start_date=felder['start_date'],
        end_date=felder['end_date'],
        rechnungsdatum=felder['rechnungsdatum'],
        amount=felder['amount'],
        invoice_number=felder['invoice_number'],
        provider_id=felder['provider_id'],
        invoice_document_id=invoice_document_id,
        document_path=document_path,
        document_pages=felder['document_pages'],
        description=felder['description'],
        apartment_id=felder['apartment_id'],
        preis_ht=felder['preis_ht'],
        preis_nt=felder['preis_nt'],
        grundpreis=felder['grundpreis'],
        art_35a=felder['art_35a'],
        lohnanteil=felder['lohnanteil'],
        menge_kwh=felder['menge_kwh'],
        heizungsanlage_id=felder['heizungsanlage_id'],
        heizkostenart=felder['heizkostenart'],
        co2_kosten=felder['co2_kosten'],
        co2_emission_kg=felder['co2_emission_kg'],
    )
    db.session.add(invoice)
    db.session.flush()
    antwort = {'id': invoice.id}
    if hinweis:
        antwort['hinweis'] = hinweis
    _datum_fuer_den_beleg(eingabe, invoice, antwort)
    db.session.commit()
    return jsonify(antwort), 201


def _datum_fuer_den_beleg(eingabe, invoice, antwort):
    """Auf Wunsch bekommen alle Rechnungen desselben Belegs dieses
    Rechnungsdatum (Sammelbeleg, ein Ausstellungsdatum für alle). Ein leeres
    Datum wird nie auf die anderen übertragen."""
    if not (eingabe.wahrheit('rechnungsdatum_fuer_beleg')
            and invoice.invoice_document_id and invoice.rechnungsdatum):
        return
    antwort['beleg_datum_gesetzt'] = CostInvoice.query.filter(
        CostInvoice.invoice_document_id == invoice.invoice_document_id,
        CostInvoice.id != invoice.id,
    ).update({'rechnungsdatum': invoice.rechnungsdatum}, synchronize_session=False)

@app.route('/api/invoices/<int:id>', methods=['PUT'])
def update_invoice(id):
    invoice = CostInvoice.query.get_or_404(id)

    eingabe = Eingabe.aus_request()
    felder = _rechnungsfelder(eingabe)
    invoice_document_id = felder['invoice_document_id']

    category = CostCategory.query.get_or_404(felder['category_id'])
    prop = Property.query.get_or_404(felder['property_id'])

    # Vor der ersten Änderung und vor der Ablage der Datei.
    hinweis, fragen = _dublettenhinweis(eingabe, felder, bisher=invoice)
    if fragen:
        return jsonify({'error': f'{hinweis} Trotzdem speichern?', 'nachfrage': True}), 409

    if invoice_document_id:
        invoice.invoice_document_id = invoice_document_id
        invoice.document_path = None
    else:
        file = eingabe.datei('file')
        # Beleg-Erhalt: Eine Datei ersetzt einen vorhandenen Beleg nur, wenn die
        # Oberfläche das ausdrücklich sagt. Sonst hing eine im Dialog
        # liegengebliebene Datei die Rechnung still auf eine fremde PDF um.
        if (file and (invoice.invoice_document_id or invoice.document_path)
                and not eingabe.wahrheit('beleg_ersetzen')):
            raise EingabeFehler(
                'Diese Rechnung hat schon einen Beleg, er wurde nicht ersetzt. '
                'Laden Sie die Seite neu und wählen Sie die neue Datei noch '
                'einmal, wenn Sie ihn ersetzen möchten.', 'file')
        if file:
            rel_path, filename = nas_handler.save_general_document(file, prop.name)
            doc = InvoiceDocument(
                property_id=felder['property_id'],
                filename=filename,
                document_path=rel_path,
                description=f"{category.name} Rechnung",
                is_collective=False
            )
            db.session.add(doc)
            db.session.flush()
            invoice.invoice_document_id = doc.id
            invoice.document_path = rel_path

    invoice.category_id = felder['category_id']
    invoice.property_id = felder['property_id']
    invoice.amount = felder['amount']
    invoice.invoice_number = felder['invoice_number']
    invoice.provider_id = felder['provider_id']
    invoice.start_date = felder['start_date']
    invoice.end_date = felder['end_date']
    invoice.rechnungsdatum = felder['rechnungsdatum']
    invoice.document_pages = felder['document_pages']
    invoice.description = felder['description']
    invoice.apartment_id = felder['apartment_id']
    invoice.preis_ht = felder['preis_ht']
    invoice.preis_nt = felder['preis_nt']
    invoice.grundpreis = felder['grundpreis']
    invoice.art_35a = felder['art_35a']
    invoice.lohnanteil = felder['lohnanteil']
    invoice.menge_kwh = felder['menge_kwh']
    invoice.heizungsanlage_id = felder['heizungsanlage_id']
    invoice.heizkostenart = felder['heizkostenart']
    invoice.co2_kosten = felder['co2_kosten']
    invoice.co2_emission_kg = felder['co2_emission_kg']

    antwort = {'id': invoice.id}
    if hinweis:
        antwort['hinweis'] = hinweis
    _datum_fuer_den_beleg(eingabe, invoice, antwort)
    db.session.commit()
    return jsonify(antwort), 200

@app.route('/api/invoices/<int:id>', methods=['DELETE'])
def delete_invoice(id):
    invoice = CostInvoice.query.get_or_404(id)
    db.session.delete(invoice)
    db.session.commit()
    return jsonify({'message': 'deleted'})

# --- Billing Logic ---
@app.route('/api/billing/suggestions', methods=['GET'])
def billing_suggestions():
    from nebenkostenfix.zeitraumvorschlag import abgerechnet_bis
    tenants = Tenant.query.filter(
        db.or_(Tenant.move_out_date == None, Tenant.move_out_date > datetime(2000, 1, 1).date()),
        Tenant.gesperrt_bis.is_(None)).all()
    suggestions = []
    all_categories = CostCategory.query.all()
    
    for t in tenants:
        tenant_categories = []
        has_invoices = False
        min_start = None
        max_end = None
        global_billed = abgerechnet_bis(t)  # gilt fuer alle Kostenarten des Mieters

        for cat in all_categories:
            cost_profile = TenantCostProfile.query.filter_by(tenant_id=t.id, category_id=cat.id).first()
            if cost_profile and cost_profile.billing_type == 'ignoriert':
                continue
                
            last_cat_report = BillingReportCategory.query.join(TenantBillingReport).filter(
                TenantBillingReport.tenant_id == t.id,
                BillingReportCategory.category_id == cat.id
            ).order_by(BillingReportCategory.end_date.desc()).first()
            
            billed_until = last_cat_report.end_date if last_cat_report else None
            
            if global_billed:
                if not billed_until or global_billed > billed_until:
                    billed_until = global_billed
            
            if billed_until:
                start_date = max(t.move_in_date, billed_until + timedelta(days=1))
                query_date = billed_until
            else:
                start_date = t.move_in_date
                query_date = t.move_in_date - timedelta(days=1)
            
            invoices = CostInvoice.query.filter(
                CostInvoice.property_id == t.apartment.property_id,
                CostInvoice.category_id == cat.id,
                CostInvoice.end_date > query_date
            ).all()
            
            if invoices:
                has_invoices = True
                cat_max_end = min(max([i.end_date for i in invoices]), datetime.today().date())
                jahresgrenze = ein_jahr_nach(start_date)
                if grenze(cat_max_end) > jahresgrenze:
                    cat_max_end = letzter_tag(jahresgrenze)
                
                if not min_start or start_date < min_start:
                    min_start = start_date
                if not max_end or cat_max_end > max_end:
                    max_end = cat_max_end
                    
                tenant_categories.append({
                    'category_id': cat.id,
                    'category_name': cat.name,
                    'suggested_start': start_date.isoformat(),
                    'suggested_end': cat_max_end.isoformat(),
                    'invoice_count': len(invoices)
                })
        
        if has_invoices:
            suggestions.append({
                'tenant_id': t.id,
                'tenant_name': t.name,
                'apartment_name': t.apartment.name,
                'suggested_start': min_start.isoformat() if min_start else None,
                'suggested_end': max_end.isoformat() if max_end else None,
                'categories': tenant_categories
            })
            
    return jsonify(suggestions), 200

from nebenkostenfix.billing_engine import BillingEngine, BillingDataError


def _abrechnungsauftrag(eingabe):
    """Mieter, Zeitraum und Kostenarten, wie sie alle drei Abrechnungsrouten lesen.

    Die drei lasen dieselben vier Felder in drei gleichen Bloecken und sagten
    bei einer Luecke "Missing parameters". Ein krummes Datum kam dort gar
    nicht erst an: strptime warf einen ValueError, also eine 500.

    Die Datumswerte gehen als Zeichenkette zurueck, weil BillingEngine sie so
    erwartet. Umgewandelt wurden sie trotzdem, sonst waere die Pruefung keine.

    Ein gesperrtes Mietverhaeltnis (``gesperrt_bis`` gesetzt) ist geloescht
    und nur noch zur Aufbewahrung gespeichert (NK-153, D-89). Dafuer gibt es
    keine Vorpruefung, keinen Entwurf und keine Festsetzung mehr, sondern
    eine 400 am Feld tenant_id. Eine neue Abrechnung stuende in keiner
    Liste, weil die Listen gesperrte Mieter ausblenden (R-DSGVO-02).
    ``gesperrt_bis`` wurde beim Loeschen aus den alten Belegen berechnet;
    ``abgelaufene_loeschen`` haette die neue Abrechnung also vor Ablauf
    ihrer eigenen Aufbewahrungsfrist mit geloescht (§ 147 AO). Gleichlauf
    mit add_payment.

    Eine Mieter-ID, zu der es keinen Mieter gibt, lief frueher bis in den
    Rechenkern und brach dort mit einem AttributeError ab (500 ohne
    deutsche Meldung). Sie bekommt jetzt wie in add_payment eine 400 am
    Feld tenant_id. Erst werden alle vier Felder gelesen, dann der Bestand
    gefragt: ein krummes Datum nennt sein eigenes Feld, auch wenn die
    Mieter-ID ebenfalls nicht passt.

    Ein Zeitraum mit Ende vor Beginn hat null Tage; daraus wurde eine
    festgesetzte Abrechnung ueber 0,00 Euro. Dasselbe geschah bei einem Beginn
    in der Zukunft, weil ``_gekuerztes_ende`` das Ende auf heute holt.
    """
    tenant_id = eingabe.ganzzahl('tenant_id', pflicht=True)
    start = eingabe.datum('start_date', pflicht=True)
    ende = eingabe.datum('end_date', pflicht=True)
    category_ids = eingabe.ganzzahlliste('category_ids')
    if ende < start:
        raise EingabeFehler(
            f'Das Ende des Zeitraums ({ende:%d.%m.%Y}) liegt vor dem Beginn '
            f'({start:%d.%m.%Y}). Bitte prüfen Sie die beiden Daten.', 'end_date')
    if start > datetime.today().date():
        raise EingabeFehler(
            f'Der Zeitraum beginnt erst am {start:%d.%m.%Y}. Abrechnen lässt sich '
            'nur bis heute.', 'start_date')
    mieter = db.session.get(Tenant, tenant_id)
    if mieter is None:
        raise EingabeFehler('Diesen Mieter gibt es nicht.', 'tenant_id')
    if mieter.gesperrt_bis is not None:
        raise EingabeFehler(
            'Dieses Mietverhältnis ist gelöscht und nur noch zur Aufbewahrung '
            f'bis {mieter.gesperrt_bis:%d.%m.%Y} gesperrt gespeichert. '
            'Eine Abrechnung lässt sich dafür nicht mehr erstellen.', 'tenant_id')
    return tenant_id, start.isoformat(), ende.isoformat(), category_ids


def _gekuerztes_ende(s_date, e_date):
    """Der Abrechnungszeitraum, wie ihn die Erzeugung wirklich rechnet.

    NK-054 holt das gemeinsame Ende-Kuerzen aus generate und finalize an
    eine Stelle und legt es der Vorpruefung in den Arm: die Kacheln zum
    Zeitraum und zur Frist muessen denselben Zeitraum sehen, den spaeter
    abgerechnet wird, sonst warnen sie ueber etwas anderes als gerechnet
    wird. Nicht nach vorne (heute).

    Ueber die Jahresgrenze wird nicht mehr gekuerzt (F-112): das Kuerzen
    geschah stillschweigend, der Vermieter gab den 30.09. ein und bekam den
    31.08. abgerechnet, ohne es zu sehen. Ein laengerer Zeitraum ist nach
    § 556 Abs. 3 BGB angreifbar, aber seine Entscheidung --
    ``_ueberlaenge_warnung`` sagt es ihm, die Erzeugung laeuft weiter.
    """
    if e_date > datetime.today().date():
        e_date = datetime.today().date()
    return e_date


def _ueberlaenge_warnung(vorgang):
    """Der Hinweis, wenn der Zeitraum laenger als ein Jahr ist -- oder None.

    Gemessen am gestutzten Vorgang (Einzug, Auszug), nicht am Auftrag: ein
    Auftrag ueber 19 Monate fuer einen Mieter, der erst seit 12 Monaten
    wohnt, rechnet ein Jahr und braucht keinen Hinweis.
    """
    if vorgang.ende_grenze <= ein_jahr_nach(vorgang.beginn):
        return None
    return (f'Der Abrechnungszeitraum umfasst {tage(vorgang.beginn, vorgang.ende_grenze)} '
            'Tage und ist damit länger als ein Jahr. Nach § 556 Abs. 3 BGB '
            'wird jährlich abgerechnet; ein längerer Zeitraum kann angefochten '
            'werden. Die Abrechnung wird trotzdem erstellt.')


def _zahlungen_nach_auszug_warnung(tenant, e_date):
    """H9: Vorauszahlungen nach dem Auszug -- oder None.

    Die Schlussabrechnung zaehlt nur Zahlungen bis zum Auszug; was danach
    gebucht ist, zaehlt in keiner Abrechnung und fiel niemandem auf.
    """
    from nebenkostenfix.rechenkern import euro_text

    auszug = tenant.move_out_date
    if not auszug or e_date < auszug:
        return None
    spaete = Payment.query.filter(
        Payment.tenant_id == tenant.id,
        Payment.type == 'Nebenkostenvorauszahlung',
        Payment.payment_date > auszug).all()
    if not spaete:
        return None
    summe = sum(Decimal(str(z.amount)) for z in spaete)
    return (f'Nach dem Auszug am {auszug.strftime("%d.%m.%Y")} sind {len(spaete)} '
            f'Vorauszahlungen über {euro_text(summe)} gebucht. Sie zählen in keiner '
            'Abrechnung. Prüfen Sie, ob sie zurückzuzahlen oder falsch gebucht sind.')


def _zahlungen_vor_einzug_warnung(tenant, s_date):
    """Das Gegenstueck zu H9: Vorauszahlungen vor dem Einzug -- oder None.

    Die Abrechnung beginnt fruehestens mit dem Einzug und zaehlt nur
    Zahlungen ab dann; eine Vorauszahlung, die vorher gebucht ist (etwa die
    erste, im Voraus ueberwiesene), zaehlt in keiner Abrechnung. Gemeldet
    wird sie nur in der Abrechnung, die den Einzug enthaelt (Beginn am oder
    vor dem Einzug), spaetere Zeitraeume melden sie nicht erneut. Der Hinweis
    rechnet nichts um; ob solche Zahlungen kuenftig zaehlen, ist eine Frage an
    den Rechenkern (``abrechnungsdaten``).
    """
    from nebenkostenfix.rechenkern import euro_text

    einzug = tenant.move_in_date
    if s_date > einzug:
        return None
    fruehe = Payment.query.filter(
        Payment.tenant_id == tenant.id,
        Payment.type == 'Nebenkostenvorauszahlung',
        Payment.payment_date < einzug).all()
    if not fruehe:
        return None
    summe = sum(Decimal(str(z.amount)) for z in fruehe)
    if len(fruehe) == 1:
        anzahl, zaehlen, sie_sind = '1 Vorauszahlung', 'zählt', 'ist'
    else:
        anzahl, zaehlen, sie_sind = f'{len(fruehe)} Vorauszahlungen', 'zählen', 'sind'
    return (f'Vor dem Einzug am {einzug.strftime("%d.%m.%Y")} {sie_sind} {anzahl} über '
            f'{euro_text(summe)} gebucht. Sie {zaehlen} in keiner Abrechnung. Prüfen '
            'Sie, ob das Zahlungsdatum stimmt oder ob sie dem Mieter gutzuschreiben '
            f'{sie_sind}.')


def _ueberlappung(tenant_id, s_date, e_date, category_ids):
    """Die erste Abrechnung, die sich mit dem Zeitraum deckt -- oder None.

    Bei Kostenarten zaehlt nur die Deckung derselben Kostenart (die zweite
    PDF-Art darf denselben Zeitraum bekommen); ohne Kostenarten deckt
    schon irgendeine Abrechnung des Mieters.
    """
    if category_ids:
        return BillingReportCategory.query.join(TenantBillingReport).filter(
            TenantBillingReport.tenant_id == tenant_id,
            BillingReportCategory.category_id.in_(category_ids),
            BillingReportCategory.start_date <= e_date,
            BillingReportCategory.end_date >= s_date
        ).first()
    return TenantBillingReport.query.filter(
        TenantBillingReport.tenant_id == tenant_id,
        TenantBillingReport.start_date <= e_date,
        TenantBillingReport.end_date >= s_date
    ).first()


def _vorbehalt_kategorien(version):
    """Die IDs der Kostenarten, die der Vorbehalt einer Version nennt.

    Seit der Rechenkern sie im Ergebnis ablegt (``vorbehalt_kostenarten``),
    gelten diese IDs. Ein aelteres Ergebnis nennt die Kostenarten nur im
    Satz (``abdeckungs_vorbehalt``: „Name (Luecke)“, getrennt durch „; “,
    nach „: “ eingeleitet). Dann wird mit den Namen abgeglichen, die der
    Schnappschuss derselben Version traegt -- nicht mit den heutigen, die
    sich seither geaendert haben koennen. Nur an dieser Stelle im Satz, damit
    „Strom“ nicht in „Allgemeinstrom“ gefunden wird.
    """
    if version is None:
        return []
    ergebnis = version.ergebnis or {}
    vorbehalt = ergebnis.get('vorbehalt')
    if not vorbehalt:
        return []
    ids = ergebnis.get('vorbehalt_kostenarten')
    if ids:
        return sorted(ids)
    namen = {}
    for rechnung in (version.eingangsdaten or {}).get('rechnungen') or ():
        kategorie = rechnung.get('kategorie') or {}
        if kategorie.get('name') and kategorie.get('id') is not None:
            namen.setdefault(kategorie['name'], kategorie['id'])
    return sorted({kid for name, kid in namen.items()
                   if f': {name} (' in vorbehalt or f'; {name} (' in vorbehalt})


def _nachberechnung_ursprung(tenant_id, ursprung_id):
    """Die Abrechnung, zu der nachberechnet wird, und ihre Vorbehalts-Kostenarten.

    Liefert ``(ursprung, kategorien, None)`` oder ``(None, None, antwort)``.
    Nachberechnet wird nur eine festgeschriebene Abrechnung (mit Version)
    desselben Mieters, die einen Vorbehalt traegt, und nur einmal.
    """
    ursprung = db.session.get(TenantBillingReport, ursprung_id)
    if ursprung is None or ursprung.tenant_id != tenant_id:
        return None, None, (jsonify({'error': 'Die Abrechnung, zu der '
                                     'nachberechnet werden soll, gibt es nicht.'}), 404)
    if ursprung.art != 'abrechnung':
        return None, None, (jsonify({'error': 'Zu einer Nachberechnung gibt es '
                                     'keine weitere; sie trägt keinen Vorbehalt.'}), 400)
    kategorien = _vorbehalt_kategorien(ursprung.aktuelle_version)
    if not kategorien:
        return None, None, (jsonify({'error': 'Diese Abrechnung trägt keinen '
                                     'Vorbehalt, zu dem nachberechnet werden könnte.'}), 400)
    if TenantBillingReport.query.filter_by(ursprung_id=ursprung.id).first():
        return None, None, (jsonify({'error': 'Zu dieser Abrechnung gibt es schon '
                                     'eine Nachberechnung; eine zweite überschneidet sich '
                                     'mit ihr.'}), 400)
    return ursprung, kategorien, None


def _rechne_nachberechnung(engine, ursprung, kategorien):
    """Rechnet die Nachberechnung: bisher, neu, Differenz, Saldo.

    Liefert ``(bill_data, None)`` oder ``(None, antwort)``.

    ``neu`` rechnet die Kostenarten aus dem Vorbehalt mit allen Rechnungen
    des Zeitraums, ``bisher`` dieselben Kostenarten auf demselben Weg, aber
    nur mit den Rechnungen, die der Schnappschuss des Originals kennt. So
    entstehen beide Zahlen gleich, auch ueber eine Heizungsanlage, deren
    Zeile „Heizkosten (Anlage)“ heisst und keinen Kostenartnamen traegt.

    Die Vorauszahlungen, die das Original angerechnet hat, zaehlen hier
    nicht noch einmal. Was danach fuer den Zeitraum eingegangen ist, steht
    in ``vorgang.zahlungen``; der Schnappschuss der Nachberechnung haelt es
    als angerechnet fest, also wird es hier abgezogen und ausgewiesen.

    Erstattungsantraege nach § 6 Abs. 2 CO2KostAufG verrechnet die naechste
    Abrechnung, nicht die Nachberechnung einer alten.

    Fehlt fuer eine Kostenart aus dem Vorbehalt noch immer eine Rechnung,
    gibt es 400: Die Nachberechnung truege wieder einen Vorbehalt, und eine
    zweite gibt es nicht.
    """
    from dataclasses import replace as ersetze
    from nebenkostenfix.rechenkern import (abdeckungsluecken, euro_text, rechne,
                                           rechnungen_im_umfang)

    version = ursprung.aktuelle_version
    vorgang = ersetze(engine.vorgang, co2_erstattungen=())
    engine.vorgang = vorgang

    offen = [e for e in abdeckungsluecken(vorgang, rechnungen_im_umfang(vorgang))
             if e['kategorie_id'] in kategorien]
    if offen:
        arten = '; '.join(
            f"{e['kategorie']} ("
            + ', '.join(f'{a:%d.%m.%Y}–{b:%d.%m.%Y}' for a, b in e['luecken'])
            + ')' for e in offen)
        return None, (jsonify({'error':
            f'Für die Nachberechnung fehlen noch Rechnungen: {arten}. Zu jeder '
            'Abrechnung gibt es nur eine Nachberechnung. Legen Sie sie an, '
            'sobald alle Rechnungen des Zeitraums erfasst sind.'}), 400)

    bill_data = engine.calculate_bill()

    alte_ids = {r.get('id') for r in (version.eingangsdaten or {}).get('rechnungen') or ()}

    def nur_alte(rechnungen):
        return tuple(r for r in rechnungen if r.id in alte_ids)

    alt_vorgang = ersetze(
        vorgang, rechnungen=nur_alte(vorgang.rechnungen),
        rechnungen_des_zeitraums=(None if vorgang.rechnungen_des_zeitraums is None
                                  else nur_alte(vorgang.rechnungen_des_zeitraums)),
        zahlungen=(), zahlungen_anderswo=(), zahlungen_entfallen=(),
        zahlungen_mehrfach=(), zahlungen_auch_spaeter=())
    bisher_daten = rechne(alt_vorgang)

    bisher = runde(Decimal(str(bisher_daten['total_amount'])))
    neu = runde(Decimal(str(bill_data['total_amount'])))
    differenz = neu - bisher
    nachtraeglich = runde(Decimal(str(bill_data['prepaid_amount'])))
    bill_data['balance'] = differenz - nachtraeglich

    # Hat sich seit dem Original etwas an den Stammdaten oder an den alten
    # Rechnungen geaendert, ergeben dieselben Rechnungen heute einen anderen
    # Betrag. Abgezogen wird der heutige -- sonst steckte die Aenderung als
    # Korrektur des Originals in der Nachberechnung --, aber der Vermieter
    # erfaehrt es.
    zeilen = {z['category'] for z in bisher_daten['line_items']}
    im_original = runde(sum(
        (Decimal(str(z.get('tenant_cost') or 0))
         for z in (version.ergebnis or {}).get('line_items', [])
         if z.get('category') in zeilen), NULL))
    erstellt = ursprung.created_at
    if im_original != bisher:
        bill_data['warnings'].append(
            f'Die Abrechnung vom {erstellt:%d.%m.%Y} weist für diese Kostenarten '
            f'{euro_text(im_original)} aus; ihre damaligen Rechnungen ergeben mit '
            f'den heutigen Daten {euro_text(bisher)}. Abgezogen wird '
            f'{euro_text(bisher)}, damit nur die nachgereichten Rechnungen zählen. '
            'Prüfen Sie, ob sich seither Flächen, Kostenprofile oder Rechnungen '
            'geändert haben.')
    if nachtraeglich:
        bill_data['warnings'].append(
            f'Nach der Abrechnung vom {erstellt:%d.%m.%Y} sind für diesen Zeitraum '
            f'noch {euro_text(nachtraeglich)} Vorauszahlungen eingegangen. Die '
            'Nachberechnung rechnet sie an und weist sie aus.')

    namen = {k.id: k.name for k in CostCategory.query.filter(
        CostCategory.id.in_(kategorien))}
    bill_data['nachberechnung'] = {
        'ursprung_id': ursprung.id,
        'ursprung_erstellt': erstellt.isoformat(),
        'kostenarten': [namen.get(kid, str(kid)) for kid in kategorien],
        'kostenarten_ids': list(kategorien),
        'bisher': bisher,
        'neu': neu,
        'differenz': differenz,
        'nachtraegliche_zahlungen': nachtraeglich,
        # Die Posten von „bisher“: Der Mehrjahresblick zaehlt die
        # Nachberechnung nur mit dem, was sie zum Original hinzufuegt.
        'bisher_posten': [{'category': z['category'], 'tenant_cost': z['tenant_cost']}
                          for z in bisher_daten['line_items']],
    }
    return bill_data, None


def _sperrende_befunde(bill_data):
    """Die Warnungen mit E-Kennung (``E-CO2-AUSWEIS-FEHLT`` …) einer Rechnung.

    Ein grosses ``E-`` markiert, was eine Abrechnung ungueltig macht (co2.py).
    """
    return [w for w in bill_data.get('warnings') or ()
            if isinstance(w, str) and w.startswith('E-')]


def _pruefkachel(kategorie, art, status, blocking, message):
    """Eine Kachel in der Form der Rechenkern-Vorpruefung.

    Die Felder, die es hier nicht gibt, bleiben NULL -- die Oberflaeche
    rendert jede Kachel aus derselben Form (NK-054).
    """
    return {
        'category': kategorie,
        'meter_type': art,
        'meter_number': None,
        'meter_id': None,
        'apartment': None,
        'invoice_period': None,
        'status': status,
        'blocking': blocking,
        'message': message,
        'r_start': None,
        'r_end': None,
        'start_offset_days': None,
        'end_offset_days': None,
        'reading_span_days': None,
        'target_days': None,
        'is_interpolated': False,
    }


# So viele vertauschte Rechnungen nennt die Kachel einzeln, der Rest steht als
# Zahl dahinter. Berichtigte fallen heraus, die naechste Vorpruefung zeigt
# also die uebrigen.
VERTAUSCHTE_RECHNUNGEN_MAX = 5


def _vertauschte_rechnungen_tiles(tenant_id):
    """Vorpruefungskachel zu Rechnungen, deren Ende vor dem Beginn liegt.

    Anlegen, Aendern und Tabellenimport weisen sie ab, im Bestand koennen
    aeltere stehen. Ein solcher Zeitraum hat null Tage, die Rechnung zaehlt
    deshalb in keiner Abrechnung mit. Genannt wird jede des Hauses, auch die
    einer anderen Wohnung oder eines anderen Jahres: welcher Zeitraum gemeint
    war, weiss nur der Vermieter. Deshalb wird auch nichts selbst berichtigt.
    """
    from nebenkostenfix.rechenkern import euro_text

    mieter = db.session.get(Tenant, tenant_id)
    rechnungen = (CostInvoice.query
                  .filter(CostInvoice.property_id == mieter.apartment.property_id,
                          CostInvoice.end_date < CostInvoice.start_date)
                  .order_by(CostInvoice.start_date, CostInvoice.id).all())
    if not rechnungen:
        return []

    # Semikolon statt Komma, weil in den Betraegen Kommas stehen. Das Datum
    # steht hinten: nach "€." erkennt warnungenBuendeln kein Satzende.
    liste = '; '.join(
        r.category.name
        + (f' Nr. {r.invoice_number}' if r.invoice_number else '')
        + f' über {euro_text(r.amount)} vom {r.start_date:%d.%m.%Y} bis {r.end_date:%d.%m.%Y}'
        for r in rechnungen[:VERTAUSCHTE_RECHNUNGEN_MAX])
    weitere = len(rechnungen) - VERTAUSCHTE_RECHNUNGEN_MAX
    if weitere > 0:
        liste += f' und {weitere} weitere'
    if len(rechnungen) == 1:
        anfang = 'Bei einer Rechnung dieses Hauses liegt das Ende vor dem Beginn, sie zählt'
    else:
        anfang = (f'Bei {len(rechnungen)} Rechnungen dieses Hauses liegt das Ende vor dem '
                  'Beginn, sie zählen')
    return [_pruefkachel(
        'Rechnung', 'Ende vor Beginn', 'warning', False,
        f'{anfang} in keiner Abrechnung mit: {liste}. '
        'Berichtigen Sie den Zeitraum in der Rechnung.')]


def _zeitraum_tiles(tenant_id, s_date, e_date, category_ids):
    """Vorpruefungskacheln zum Abrechnungszeitraum (R-FRIST-01, NK-054).

    Ueberschneidung und Luecke "muessen als Fehler erkennbar sein". Die
    Ueberschneidung ist es doppelt: Kachel hier, und die Erzeugung sagt
    mit 400 ab -- dieselbe Regel an zwei Stellen, weil der Vermieter die
    Abrechnung auch ohne vorherige Vorpruefung anstossen kann (NK-096).
    Die Luecke wird nur gewarnt: eine Teilabrechnung je Kostenart ist
    rechtmassig, und ueber unbebillte Tage darf spaeter ein eigener
    Zeitraum abgerechnet werden -- die Software sagt hier nicht ab.
    """
    tiles = []
    ueberlappende = _ueberlappung(tenant_id, s_date, e_date, category_ids)
    if ueberlappende:
        tiles.append(_pruefkachel(
            'Zeitraum', '§ 556 Abs. 3 BGB', 'no_data', True,
            'Der Zeitraum überschneidet sich mit der Abrechnung vom '
            f'{ueberlappende.start_date:%d.%m.%Y} bis '
            f'{ueberlappende.end_date:%d.%m.%Y}. Über dieselben Tage wird '
            'nicht doppelt abgerechnet.'))
        return tiles

    # Luecke: was deckt der Bestand fuer diesen Mieter schon ab? Massgeblich
    # ist das spaeteste Ende aus Abrechnungen und Kostenart-Berichten --
    # genau die Zahl, mit der die Vorschlaege weiterrechnen.
    letzte = db.session.query(
        db.func.max(TenantBillingReport.end_date)).filter_by(
        tenant_id=tenant_id).scalar()
    letzte_kostenart = db.session.query(
        db.func.max(BillingReportCategory.end_date)).join(
        TenantBillingReport).filter(
        TenantBillingReport.tenant_id == tenant_id).scalar()
    enden = [v for v in (letzte, letzte_kostenart) if v is not None]
    if enden:
        letztes_ende = max(enden)
        luecke = (s_date - letztes_ende).days - 1
        if luecke > 0:
            tiles.append(_pruefkachel(
                'Zeitraum', '§ 556 Abs. 3 BGB', 'warning', False,
                'Zwischen der letzten Abrechnung (bis '
                f'{letztes_ende:%d.%m.%Y}) und diesem Zeitraum liegen '
                f'{luecke} Tage ohne Abrechnung. Diese Tage bleiben sonst '
                'unberücksichtigt; prüfen Sie, ob sie in einen der '
                'Zeiträume gehören.'))
    return tiles


def _frist_tiles(e_date):
    """Vorpruefungskachel zur Abrechnungsfrist (R-FRIST-02, NK-054).

    Die Software blockiert nie, sie vermerkt: auch nach Ablauf der Frist
    darf die Abrechnung erzeugt werden. Die Kachel erscheint nur, wenn es
    etwas zu sagen gibt.
    """
    stand = frist_status(e_date)
    if stand['warnung'] is None:
        return []
    return [_pruefkachel(
        'Frist', '§ 556 Abs. 3 BGB', 'warning', False, stand['warnung'])]


def _doppelte_rechnungen_tiles(vorgang):
    """Vorpruefungskacheln fuer doppelt erfasste Rechnungen, je Gruppe eine.

    Nur was diesen Mieter treffen kann: Rechnungen seines Zeitraums, hausweit
    oder fuer seine Wohnung. Bis sieben gemeinsame Tage meldet schon der
    Rechenkern die Ueberschneidung; dann bleibt es bei dessen Kachel.

    Die Liste steht mitten im Satz: nach "€." erkennt warnungenBuendeln kein
    Satzende, und die Aufforderung stuende nicht unter "Was tun".
    """
    betroffen = {r.id: r for r in vorgang.rechnungen
                 if not r.wohnung_id or r.wohnung_id == vorgang.wohnung.id}
    zeilen = CostInvoice.query.filter(CostInvoice.id.in_(betroffen)).all()
    return [_pruefkachel(
        'Rechnungen', 'Doppelte Rechnung', 'warning', False,
        f"Diese Rechnungen sind gleich: {'; '.join(map(doppelte_rechnung.beschreibung, gruppe))} "
        '– sie werden einzeln abgerechnet, der Betrag zählt also mehrfach. '
        'Löschen Sie die überzählige, wenn es dieselbe Rechnung ist.')
        for gruppe in doppelte_rechnung.gruppen(zeilen)
        if not ueberschneidende_rechnungen(vorgang, [betroffen[r.id] for r in gruppe])]


def _mietverhaeltnis_tiles(vorgang):
    """Vorpruefungskachel fuer gleichzeitige Mietverhaeltnisse der Wohnung.

    Eine Kachel mit allen Paaren, die der Rechenkern nicht selbst meldet.
    Geloeschte Mieter zaehlen mit, weil der Kern sie mitrechnet, stehen aber
    ohne Namen da. Die Liste steht mitten im Satz, wie bei den Rechnungen.
    """
    paare = mietverhaeltnis_doppelt.im_abrechnungszeitraum(vorgang)
    if not paare:
        return []
    beteiligte = {m.id for m1, m2, _, _ in paare for m in (m1, m2)}
    namen = {t.id: mietverhaeltnis_doppelt.GESPERRT if t.gesperrt_bis else t.name
             for t in Tenant.query.filter(Tenant.id.in_(beteiligte))}
    liste = '; '.join(
        f'{namen[m1.id]} und {namen[m2.id]} '
        + (f'am {von:%d.%m.%Y}' if von == bis else f'vom {von:%d.%m.%Y} bis {bis:%d.%m.%Y}')
        for m1, m2, von, bis in paare)
    return [_pruefkachel(
        'Mieter', 'Mehrere Mietverhältnisse', 'warning', False,
        f'In {vorgang.wohnung.name} laufen mehrere Mietverhältnisse gleichzeitig: {liste} '
        '– für diese Tage können dieselben Kosten doppelt abgerechnet werden. '
        'Prüfen Sie, ob ein Auszugsdatum fehlt oder falsch ist. '
        'Getrennte Verträge in einer Wohnung, etwa in einer WG, sind möglich; '
        'dann muss die Verteilung der Kosten dazu passen.')]


@app.route('/api/billing/preflight', methods=['POST'])
def billing_preflight():
    eingabe = Eingabe.aus_request()
    tenant_id, start_date, end_date, category_ids = _abrechnungsauftrag(eingabe)

    s_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    e_date = _gekuerztes_ende(s_date, datetime.strptime(end_date, '%Y-%m-%d').date())

    # Dasselbe Ende wie die Erzeugung, sonst prueft die Vorpruefung einen
    # anderen Zeitraum, als spaeter gerechnet wird.
    engine = BillingEngine(tenant_id, start_date, e_date.isoformat())
    result = engine.preflight_check()
    ueberlaenge = _ueberlaenge_warnung(engine.vorgang)

    # Pruefklassen Zeitraum und Frist (R-FRIST-01/02, NK-054). Sie haengen
    # nicht am Rechenkern: der kennt keinen Datenbestand und kein Datum von
    # heute. Das Wissen "welche Abrechnungen gibt es schon" lebt hier.
    # Ebenso Rechnungen, die der Rechenkern wegen null Tagen uebergeht.
    result['checks'] = result['checks'] + _vertauschte_rechnungen_tiles(tenant_id)
    result['checks'] = (result['checks']
                        + _zeitraum_tiles(tenant_id, s_date, e_date, category_ids)
                        + _frist_tiles(e_date))
    if ueberlaenge:
        result['checks'].append(_pruefkachel(
            'Zeitraum', '§ 556 Abs. 3 BGB', 'warning', False, ueberlaenge))
    result['checks'] += _doppelte_rechnungen_tiles(engine.vorgang)
    result['checks'] += _mietverhaeltnis_tiles(engine.vorgang)
    statuses = [c['status'] for c in result['checks']]
    if 'warning' in statuses or 'no_data' in statuses:
        result['overall'] = 'warning'
    elif 'acceptable' in statuses:
        result['overall'] = 'acceptable'
    elif result['checks']:
        result['overall'] = 'excellent'
    return jsonify(result), 200

@app.route('/api/billing/generate', methods=['POST'])
def generate_bill():
    eingabe = Eingabe.aus_request()
    tenant_id, start_date, end_date, category_ids = _abrechnungsauftrag(eingabe)

    s_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    e_date = _gekuerztes_ende(s_date, datetime.strptime(end_date, '%Y-%m-%d').date())
        
    end_date = e_date.strftime('%Y-%m-%d')

    # Die Nachberechnung uebernimmt Zeitraum und Kostenarten aus dem
    # Vorbehalt ihrer Ursprungsabrechnung; die Ueberschneidung mit genau
    # dieser ist gewollt. Jede andere Anfrage prueft wie bisher.
    ursprung = None
    nach_zu = eingabe.ganzzahl('nachberechnung_zu')
    if nach_zu is not None:
        ursprung, kategorien, fehler = _nachberechnung_ursprung(tenant_id, nach_zu)
        if fehler:
            return fehler
        s_date, e_date = ursprung.start_date, ursprung.end_date
        start_date, end_date = s_date.isoformat(), e_date.isoformat()
        category_ids = list(kategorien)
    elif _ueberlappung(tenant_id, s_date, e_date, category_ids):
        return jsonify({'error': f'Abrechnung überschneidet sich mit existierendem Zeitraum.'}), 400

    engine = BillingEngine(tenant_id, start_date, end_date, category_ids)
    try:
        if ursprung is not None:
            bill_data, fehler = _rechne_nachberechnung(engine, ursprung, kategorien)
            if fehler:
                return fehler
        else:
            bill_data = engine.calculate_bill()
    except BillingDataError as e:
        # Fehlende Stammdaten sind ein Eingabefehler des Vermieters, kein
        # Serverfehler. 400 mit deutschem Klartext statt 500 (NK-027).
        return jsonify({'error': str(e)}), 400

    # Die Abrechnungsfrist gehoert ins Ergebnis (R-FRIST-02, NK-054): das
    # Fristende ist berechenbar, der Zustand beim Erzeugen wird als Flag
    # mitgegeben, und die Warnung landet bei den anderen Warnungen. Die
    # Erzeugung selbst wird nicht blockiert -- ob der Vermieter die
    # Verspaetung zu vertreten hat, beurteilt die Software nicht.
    # Eine Nachberechnung mit Nachforderung nach dem Fristende ihres
    # Zeitraums bekommt den eigenen Hinweis dazu (frist_status). Massgeblich
    # ist heute: An dem Tag, an dem sie festgeschrieben wird, entsteht sie
    # (created_at), ein eigenes Datum hat sie nicht.
    stand = frist_status(
        e_date, nachberechnung_mit_nachforderung=(
            ursprung is not None and bill_data['balance'] > 0))
    bill_data['frist_ende'] = stand['frist_ende'].isoformat()
    bill_data['frist_ueberschritten'] = stand['ueberschritten']
    if stand['warnung']:
        bill_data['warnings'].append(stand['warnung'])
    ueberlaenge = _ueberlaenge_warnung(engine.vorgang)
    if ueberlaenge:
        bill_data['warnings'].append(ueberlaenge)
    spaete = _zahlungen_nach_auszug_warnung(db.session.get(Tenant, tenant_id), e_date)
    if spaete:
        bill_data['warnings'].append(spaete)
    fruehe = _zahlungen_vor_einzug_warnung(db.session.get(Tenant, tenant_id), s_date)
    if fruehe:
        bill_data['warnings'].append(fruehe)
    # Review 0.17.0: ausgezogen und keine Zustelladresse -- die Abrechnung
    # ginge an die alte Wohnung, die Frist laeuft trotzdem (Phase 58).
    mieter = db.session.get(Tenant, tenant_id)
    zustellung = anschriften.zustellhinweis(
        mieter.anschrift, mieter.zustellanschrift,
        ausgezogen=anschriften.ist_ausgezogen(mieter.move_out_date, date.today()))
    if zustellung:
        bill_data['warnings'].append(zustellung)
    # Die Nachberechnung rechnet nur einen Teil der Kosten; ein Vorschlag zur
    # Vorauszahlung daraus waere zu niedrig.
    bill_data['vorauszahlung'] = None if ursprung is not None else (
        _vorauszahlung_vorschlag(db.session.get(Tenant, tenant_id), bill_data,
                                 category_ids))

    return jsonify(bill_data), 200

from nebenkostenfix.pdf_generator import PDFGenerator, vermieter_anschrift
import zipfile
from io import BytesIO

@app.route('/api/billing/finalize', methods=['POST'])
def finalize_bill():
    eingabe = Eingabe.aus_request()
    tenant_id, start_date, end_date, category_ids = _abrechnungsauftrag(eingabe)

    s_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    e_date = _gekuerztes_ende(s_date, datetime.strptime(end_date, '%Y-%m-%d').date())
        
    end_date = e_date.strftime('%Y-%m-%d')
    
    # Die Frist gehoert in das Erzeugungsprotokoll (R-FRIST-02, NK-054):
    # ueberschritten heisst nicht abgelehnt, aber der Vermieter liest nach,
    # was die Software gewusst hat.
    stand = frist_status(e_date)
    if stand['ueberschritten']:
        protokoll.warning(
            'Frist ueberschritten: Abrechnung fuer Mieter %s, Zeitraum bis '
            '%s, Fristende war %s, erzeugt am %s.',
            tenant_id, end_date, stand['frist_ende'].isoformat(),
            datetime.today().date().isoformat())
    
    is_detailed = eingabe.wahrheit('detailed')

    # Die Nachberechnung ist eine eigene Abrechnung neben ihrem Original: Sie
    # sucht keinen bestehenden Bericht fuer eine zweite Fassung, und das
    # Original wird nicht angefasst.
    ursprung = None
    nach_zu = eingabe.ganzzahl('nachberechnung_zu')
    if nach_zu is not None:
        ursprung, kategorien, fehler = _nachberechnung_ursprung(tenant_id, nach_zu)
        if fehler:
            return fehler
        s_date, e_date = ursprung.start_date, ursprung.end_date
        start_date, end_date = s_date.isoformat(), e_date.isoformat()
        category_ids = list(kategorien)
        stand = frist_status(e_date)

    # --- Dual-PDF overlap logic ---
    # Find existing report for the same tenant + period. Eine Nachberechnung
    # ist nie der Bericht, dem eine zweite Fassung der Abrechnung angehoert.
    existing_report = None
    if ursprung is None and category_ids:
        overlapping_cat = BillingReportCategory.query.join(TenantBillingReport).filter(
            TenantBillingReport.tenant_id == tenant_id,
            TenantBillingReport.art == 'abrechnung',
            BillingReportCategory.category_id.in_(category_ids),
            BillingReportCategory.start_date <= e_date,
            BillingReportCategory.end_date >= s_date
        ).first()
        if overlapping_cat:
            existing_report = overlapping_cat.report
    elif ursprung is None:
        existing_report = TenantBillingReport.query.filter(
            TenantBillingReport.tenant_id == tenant_id,
            TenantBillingReport.art == 'abrechnung',
            TenantBillingReport.start_date <= e_date,
            TenantBillingReport.end_date >= s_date
        ).first()
    
    # Check if the requested PDF type already exists on the existing report
    if existing_report:
        if is_detailed and existing_report.document_path_detailed:
            return jsonify({'error': 'Die detaillierte PDF für diesen Zeitraum existiert bereits.'}), 400
        elif not is_detailed and existing_report.document_path:
            return jsonify({'error': 'Die einfache PDF für diesen Zeitraum existiert bereits.'}), 400
        # Otherwise, the OTHER type exists → we can add the missing one

    # Die zweite Fassung rechnet mit derselben Kostenarten-Auswahl wie der
    # Bericht. Der Knopf zum Nachreichen in der Historie (generateMissingPdf)
    # schickt keine category_ids; ohne diese Übernahme rechnete die Route alle
    # Kostenarten des Zeitraums, lehnte jede Teilauswahl unten mit 409 ab und
    # die Korrektur, auf die die Meldung verweist, fände nichts zu ändern.
    # Maßgeblich ist die Auswahl im Schnappschuss der gültigen Version, wie
    # bei der Korrektur (_auswahl). Der Altbestand ohne Version und Anfragen
    # mit eigener Auswahl bleiben, wie sie waren.
    if existing_report is not None and not category_ids:
        gueltige = existing_report.aktuelle_version
        if gueltige is not None:
            category_ids = (gueltige.eingangsdaten or {}).get(
                'kategorien_filter') or None

    # Calculate -- die zweite Fassung rechnet die Abrechnung nach, deren
    # Vorauszahlungen sie selbst angerechnet hat (Teilabrechnungen).
    engine = BillingEngine(tenant_id, start_date, end_date, category_ids,
                           existing_report.id if existing_report is not None else None)
    try:
        if ursprung is not None:
            bill_data, fehler = _rechne_nachberechnung(engine, ursprung, kategorien)
            if fehler:
                return fehler
        else:
            bill_data = engine.calculate_bill()
    except BillingDataError as e:
        return jsonify({'error': str(e)}), 400

    # Eine Nachberechnung ist die endgueltige Fassung der Kostenarten aus dem
    # Vorbehalt. Traegt sie einen E-Befund (etwa E-CO2-AUSWEIS-FEHLT), waere
    # sie es nicht -- und eine zweite gibt es nicht. Also erst festschreiben,
    # wenn der Befund behoben ist.
    if ursprung is not None:
        sperrend = _sperrende_befunde(bill_data)
        if sperrend:
            return jsonify({'error': 'Die Nachberechnung kann so nicht festgeschrieben '
                            'werden: ' + ' '.join(sperrend)}), 400

    # Die zweite Fassung ist dieselbe Abrechnung, kein neuer Lauf (R-DOC-02):
    # sie darf nur entstehen, wenn sie dieselben Zahlen trägt wie die gültige
    # Version. Hat sich seither etwas geändert (etwa ein berichtigter
    # Zählerstand), stünden auf zwei Blättern derselben Version verschiedene
    # Summen. Dann geht es nur über die Korrektur, die eine neue Version
    # anlegt und die vorhandene Fassung neu setzt; danach rechnet die zweite
    # Fassung gleich. Geprüft wird vor jedem PDF und vor jeder Datei.
    # Wortlaut und Katalognamen zählen nicht (gleich_gerechnet). Der
    # Altbestand ohne Version hat nichts Festgehaltenes zum Vergleich und
    # läuft weiter wie bisher.
    if existing_report is not None:
        gueltige = existing_report.aktuelle_version
        if gueltige is not None and not gleich_gerechnet(
                gueltige.ergebnis, json_sicher(bill_data)):
            return jsonify({'error':
                'Die Zahlen dieser Abrechnung haben sich seit der '
                'Finalisierung geändert. Die zweite Fassung würde andere '
                f'Beträge tragen als Version {gueltige.nummer}. Bitte legen '
                'Sie zuerst eine Korrektur an; danach können Sie die zweite '
                'Fassung mit den neuen Zahlen erstellen.'}), 409

    # Generate PDF (NK-057: ein Generator, der Umfang steht auf dem Schalter)
    mieter = Tenant.query.get(tenant_id)
    pdf_gen = PDFGenerator(
        property_name=bill_data['property'],
        apartment_name=bill_data['apartment'],
        tenant_name=bill_data['tenant_name'],
        start_date=bill_data['start_date'],
        end_date=bill_data['end_date'],
        detailliert=is_detailed,
        tenant_anrede=mieter.anrede,
        tenant_anschrift=_zustellanschrift(mieter),
    )
    
    # Kein eigenes try mehr (NK-030): der zentrale Handler rollt zurueck,
    # schreibt den Stapelabzug unter einer Vorgangsnummer ins Protokoll und
    # antwortet deutsch. Vorher ging der Abzug per print heraus und der
    # Vermieter bekam "PDF Error: list index out of range" zu lesen.
    # NK-064: das Anschreiben des Objekts (oder der Vorgabetext) spricht
    # auf dem Deckblatt, mit den Zahlen aus diesem Ergebnis.
    # Die Vorlage spricht von der Abrechnung und ihren Vorauszahlungen; die
    # Nachberechnung hat ihren eigenen Brief (pdf_cover_page).
    anschreiben_text = None if ursprung is not None else _anschreiben_fuer(
        mieter, bill_data,
        vorauszahlung=_vorauszahlung_vorschlag(mieter, bill_data, category_ids))
    # Das Layout: für eine neue Abrechnung das aus den Einstellungen
    # (Standard ohne Wahl). Die zweite Fassung einer bestehenden nimmt das
    # aus dem Schnappschuss ihrer gültigen Version -- sonst sähen die beiden
    # Fassungen verschieden aus, sobald der Vermieter das Layout umstellt.
    if existing_report is not None:
        layout = pdf_layout_aus_schnappschuss(existing_report.aktuelle_version)
    else:
        layout = pdf_layout_aus_einstellungen()
    pdf_bytes = pdf_gen.generate(
        bill_data['line_items'],
        bill_data['total_amount'],
        bill_data.get('prepaid_amount', NULL),
        # NK-060: der Ausweis des § 7 CO2KostAufG und der Vermieteranteil
        # (R-NUM-05) gehoeren in den Heizkosten- und CO2-Abschnitt des Blatts.
        co2_ausweis=bill_data.get('co2'),
        landlord_share=bill_data.get('landlord_share'),
        anschreiben=anschreiben_text,
        vorbehalt=bill_data.get('vorbehalt'),
        ausweis_35a=bill_data.get('ausweis_35a'),
        layout=layout,
        nachberechnung=bill_data.get('nachberechnung'),
    )

    # Save to NAS with type-specific filename
    tenant = Tenant.query.get(tenant_id)
    prop = tenant.apartment.property
    start_fmt = datetime.fromisoformat(bill_data['start_date']).strftime('%Y%m%d')
    end_fmt = datetime.fromisoformat(bill_data['end_date']).strftime('%Y%m%d')
    suffix = "_Detailliert" if is_detailed else "_Einfach"
    if ursprung is not None:
        suffix = "_Nachberechnung" + suffix
    filename = f"Nebenkostenabrechnung_{tenant.name.replace(' ', '_')}_{start_fmt}-{end_fmt}{suffix}.pdf"
    
    class DummyFile:
        def __init__(self, name, content):
            self.filename = name
            self.content = content
        def save(self, path):
            with open(path, 'wb') as f:
                f.write(self.content)
            
    pdf_path, saved_name = nas_handler.save_billing_report(DummyFile(filename, pdf_bytes), prop.name, tenant.apartment.name, tenant.name)
    
    if existing_report:
        # Update existing report with the second PDF path
        if is_detailed:
            existing_report.document_path_detailed = pdf_path
        else:
            existing_report.document_path = pdf_path
        db.session.commit()
        return jsonify({'message': 'PDF erfolgreich hinzugefügt', 'pdf_path': pdf_path, 'filename': saved_name}), 201
    else:
        # Create new report
        report = TenantBillingReport(
            tenant_id=tenant_id,
            start_date=datetime.fromisoformat(start_date).date(),
            end_date=datetime.fromisoformat(end_date).date(),
            # Das Fristende wird mit der Abrechnung geboren (R-FRIST-02,
            # NK-054): AZ-Ende + 12 Monate, unabhaengig davon, wann und ob
            # zugestellt wird. Das Zustelldatum traegt der Vermieter nach.
            frist_ende=stand['frist_ende'],
            document_path=pdf_path if not is_detailed else None,
            document_path_detailed=pdf_path if is_detailed else None,
            art='nachberechnung' if ursprung is not None else 'abrechnung',
            ursprung_id=ursprung.id if ursprung is not None else None,
        )
        db.session.add(report)
        db.session.flush() # to get report.id
        
        # Save Categories
        final_category_ids = category_ids
        if not final_category_ids:
            # Ohne Auswahl: die Kostenarten der Rechnungen, die den Mieter
            # treffen. Nicht aus den Postennamen -- der Heizposten heißt
            # "Heizkosten (Anlage)" und fiel dort heraus (NK-233).
            vorgang = engine.vorgang
            final_category_ids = sorted({
                r.kategorie.id for r in vorgang.rechnungen
                if r.wohnung_id in (None, vorgang.wohnung.id)
                and vorgang.profile.get(r.kategorie.id) != 'ignoriert'})

        for cid in final_category_ids:
            rc = BillingReportCategory(
                report_id=report.id,
                category_id=cid,
                start_date=report.start_date,
                end_date=report.end_date
            )
            db.session.add(rc)

        # Die erste Version entsteht mit der Festsetzung (R-DOC-02, NK-061):
        # Eingangsdaten und Ergebnis werden festgehalten, damit die Abrechnung
        # nicht stillschweigend anders berechnet werden kann, wenn sich später
        # Stammdaten ändern. Die Detailroute liefert ab hier den Schnappschuss.
        # § 6 Abs. 2 CO2KostAufG: jeder Erstattungsantrag wird genau einmal
        # verrechnet -- in dieser Abrechnung, in keiner spaeteren mehr.
        # Nur eine Abrechnung verrechnet; die Nachberechnung traegt keine
        # Gutschrift (_rechne_nachberechnung), hier doppelt abgesichert.
        for zeile in bill_data['line_items'] if report.art == 'abrechnung' else ():
            if zeile.get('co2_erstattung'):
                antrag = db.session.get(CO2Erstattungsantrag, zeile['co2_erstattung']['id'])
                if antrag is not None and antrag.verrechnet_in_id is None:
                    antrag.verrechnet_in_id = report.id
        eingangsdaten, ergebnis = schnappschuss(engine.vorgang, bill_data)
        # Dazu das Layout, mit dem das Blatt gesetzt wurde.
        eingangsdaten['pdf_layout'] = layout
        db.session.add(BillingReportVersion(
            report_id=report.id,
            nummer=1,
            eingangsdaten=eingangsdaten,
            ergebnis=ergebnis,
            software_version=SOFTWARE_VERSION,
            regel_version=REGEL_VERSION,
        ))

        db.session.commit()
        
        return jsonify({'message': 'Abrechnung erfolgreich erstellt', 'pdf_path': pdf_path, 'filename': saved_name}), 201

def _vermieter_stand():
    """Der Ausweis des Vermieters samt Herkunft je Feld (NK-124).

    "datenbank" heißt: die Oberflaeche hat ihn gespeichert; "umgebung":
    die Variablen des Bestands (D-81); "fehlt": beides leer. GET und PUT
    antworten mit demselben Stand — nach dem Speichern sieht die
    Oberflaeche sofort, was jetzt gilt.
    """
    zeile = Vermieterdaten.einziger()
    name_tabelle = (zeile.name or '').strip() if zeile else ''
    iban_tabelle = (zeile.iban or '').strip() if zeile else ''
    name_umgebung = os.environ.get('VERMIETER_NAME', '').strip()
    iban_umgebung = iban_saeubern(os.environ.get('VERMIETER_IBAN', ''))
    name = name_tabelle or name_umgebung
    iban = iban_tabelle or iban_umgebung

    def quelle(tab, umg):
        return 'datenbank' if tab else ('umgebung' if umg else 'fehlt')

    return {
        'name': name,
        'iban': iban,
        'name_quelle': quelle(name_tabelle, name_umgebung),
        'iban_quelle': quelle(iban_tabelle, iban_umgebung),
        'girocode_bereit': bool(name and iban),
        'art': zeile.art if zeile else None,
        # Phase 58: ohne Herkunftsangabe -- anders als Name und IBAN hatte
        # die Anschrift nie einen Rueckfall aus der Umgebung.
        'anschrift': (zeile.anschrift or '') if zeile else '',
        'logo': vermieter_logo.pfad() is not None,
    }


@app.route('/api/haftung', methods=['GET'])
def haftung_anzeigen():
    """Der Haftungshinweis und ob diese Fassung bestaetigt ist (NK-174)."""
    stand = haftung.stand()
    # #45: Startwahl „lokal oder Server“ nur in der lokalen Windows-App
    # (NK_DESKTOP, also ohne Warten auf die Brücke) und nur ohne Objekte.
    # Eine alte Bestätigung zählt nicht: Sie liegt im Datenordner, den die
    # Deinstallation stehen lässt.
    stand['startwahl'] = bool(app.config.get('DESKTOP')) and Property.query.first() is None
    return jsonify(stand)


@app.route('/api/haftung', methods=['POST'])
def haftung_bestaetigen():
    """„Verstanden“ im Hinweis der App: bestaetigt nur die aktuelle Fassung."""
    daten = request.get_json(silent=True) or {}
    if daten.get('version') != haftung.VERSION:
        return jsonify({'error': 'Der Hinweis hat sich geändert. Bitte lesen Sie '
                                 'ihn noch einmal.'}), 409
    haftung.bestaetigen()
    return jsonify(haftung.stand())


def _hausgeld_position(posten: dict) -> dict:
    """Eine Zeile des Berichts, wie die Oberflaeche sie braucht."""
    return {
        'name': posten.name,
        'gesamtbetrag': str(posten.gesamtbetrag),
        'eigener_betrag': str(posten.eigener_betrag),
        'umlagefaehig': posten.rat.umlagefaehig,
        'betrkv_nr': posten.rat.betrkv_nr,
        'begruendung': posten.rat.begruendung,
        'erwartet': str(posten.probe.erwartet),
        'abweichung': str(posten.probe.abweichung),
        'stimmt': posten.probe.stimmt,
        'hinweis': posten.probe.hinweis,
    }


def _hausgeld_probe(probe):
    if probe is None:
        return None
    return {'erwartet': str(probe.erwartet), 'angesetzt': str(probe.angesetzt),
            'abweichung': str(probe.abweichung), 'stimmt': probe.stimmt,
            'hinweis': probe.hinweis}


@app.route('/api/hausgeld/pruefen', methods=['POST'])
def hausgeld_pruefen():
    """Rechnet eine Hausgeld-Einzelabrechnung nach (Phase 50, Issue #30).

    Rechnet nur und speichert nichts: der Vermieter sieht erst, was die App
    vorschlaegt, und uebernimmt dann von Hand, was er bestaetigt. Deshalb
    POST und nicht GET -- die Positionen gehoeren in den Rumpf, nicht in
    die Adresszeile -- aber ohne jede Aenderung am Bestand.
    """
    daten = request.get_json(silent=True) or {}
    positionen = daten.get('positionen')
    if not isinstance(positionen, list):
        return jsonify({'error': 'Es fehlen die Positionen der Abrechnung.',
                        'feld': 'positionen'}), 400
    try:
        bericht = hausgeld.uebernahme(
            [p for p in positionen if isinstance(p, dict)],
            eigener_anteil=daten.get('eigener_anteil'),
            gesamtanteile=daten.get('gesamtanteile'),
            abrechnungssumme=daten.get('abrechnungssumme'))
    except hausgeld.HausgeldFehler as fehler:
        return jsonify({'error': str(fehler)}), 400

    return jsonify({
        'positionen': [_hausgeld_position(p) for p in bericht.positionen],
        'summe_umlagefaehig': str(bericht.summe_umlagefaehig),
        'summe_eigentuemer': str(bericht.summe_eigentuemer),
        'summe_offen': str(bericht.summe_offen),
        'anzahl_umlagefaehig': len(bericht.umlagefaehig),
        'anzahl_eigentuemer': len(bericht.beim_eigentuemer),
        'anzahl_offen': len(bericht.offen),
        'summenprobe': _hausgeld_probe(bericht.summenprobe),
        # Der Hinweis zum Zeitraum steht hier und nicht in der Oberflaeche,
        # damit er mit der Rechtslage wandert (BGH VIII ZR 27/07).
        'zeitraum_hinweis': hausgeld.ZEITRAUM_HINWEIS,
        'heizkosten_hinweis': hausgeld.HEIZKOSTEN_HINWEIS,
    })


@app.route('/api/ueber', methods=['GET'])
def ueber_anzeigen():
    """„Über NebenkostenFix“ im Hilfe-Tab (NK-179): Stand, feste Adressen,
    Haftungshinweis. Nichts aus der Datenbank."""
    weg = aktualisierung.weg(bool(app.config.get('DESKTOP')))
    system = f'{platform.system()} {platform.release()}'
    return jsonify({
        'version': SOFTWARE_VERSION, 'weg': weg,
        'projektseite': marke.REPO_URL, 'neuigkeiten': marke.NEUIGKEITEN_URL,
        'fehler_melden': marke.fehler_melden_url(SOFTWARE_VERSION, weg, system),
        'unterstuetzen': marke.KOFI_URL, 'lizenz': marke.LIZENZ_URL,
        'haftung': list(haftung.TEXT)})


@app.route('/api/drittlizenzen', methods=['GET'])
def drittlizenzen_anzeigen():
    """Lizenzen der mitgelieferten Drittsoftware im Über-Dialog (NK-148)."""
    antwort = make_response(drittlizenzen.lesen())
    antwort.mimetype = 'text/plain'
    return antwort


def _update_einstellung():
    return {'automatisch': einstellungen.lesen()['updates_automatisch'],
            'paketmodus': aktualisierung.paketmodus(),
            'desktop': bool(app.config.get('DESKTOP'))}


@app.route('/api/aktualisierung/einstellung', methods=['GET'])
def update_einstellung_anzeigen():
    return jsonify(_update_einstellung())


@app.route('/api/aktualisierung/einstellung', methods=['PUT'])
def update_einstellung_setzen():
    """„Automatisch nach Updates suchen“ (NK-175), ab Werk an."""
    daten = request.get_json(silent=True) or {}
    if not isinstance(daten.get('automatisch'), bool):
        return jsonify({'error': 'Bitte an oder aus wählen.'}), 400
    einstellungen.schreiben(updates_automatisch=daten['automatisch'])
    return jsonify(_update_einstellung())


@app.route('/api/aktualisierung/automatisch', methods=['GET'])
def aktualisierung_automatisch():
    """Die Suche beim Start (NK-175): hoechstens alle 24 Stunden, still bei
    jedem Fehler. ``neu: false`` heisst: nichts zeigen."""
    ergebnis = aktualisierung.automatisch(
        SOFTWARE_VERSION, desktop=bool(app.config.get('DESKTOP')))
    return jsonify(ergebnis or {'neu': False})


@app.route('/api/aktualisierung', methods=['GET'])
def aktualisierung_suchen():
    """Nach Updates suchen auf Knopfdruck (NK-081, NK-175)."""
    try:
        ergebnis = aktualisierung.suchen(
            SOFTWARE_VERSION, desktop=bool(app.config.get('DESKTOP')))
    except AktualisierungsFehler as fehler:
        return jsonify({'error': str(fehler)}), 400
    except OSError:
        app.logger.warning('Update-Quelle nicht erreichbar', exc_info=True)
        return jsonify({'error': 'Die Update-Quelle ist nicht erreichbar. Prüfen Sie '
                                 'die Internetverbindung und versuchen Sie es später.'}), 502
    return jsonify(ergebnis)


@app.route('/api/aktualisierung/installieren', methods=['POST'])
def aktualisierung_installieren():
    """Windows-App: Installer laden, pruefen, Daten sichern, starten (NK-081,
    NK-175). Er schliesst die App selbst und installiert ueber die bestehende
    Installation."""
    if not app.config.get('DESKTOP'):
        return jsonify({'error': 'Installieren geht nur in der Windows-App. Im '
                                 'Docker-Betrieb aktualisieren Sie das Abbild.'}), 400
    from nebenkostenfix import backup

    try:
        datei = aktualisierung.installer_laden(SOFTWARE_VERSION)
        backup.sicherung_erstellen(
            app, datenordner.sicherungsordner(), praefix='sicherung-vor-update')
        aktualisierung.installer_starten(datei)
    except (AktualisierungsFehler, backup.SicherungsFehler) as fehler:
        return jsonify({'error': str(fehler)}), 400
    except OSError:
        app.logger.warning('Update nicht ladbar', exc_info=True)
        return jsonify({'error': 'Das Update ließ sich nicht laden. Ihre installierte '
                                 'Version bleibt unverändert.'}), 502
    app.logger.info('Update-Installer gestartet (NK-175).')
    return jsonify({'text': 'Ihre Daten sind gesichert, der Installer startet. Die '
                            'Anwendung schließt sich dafür kurz und kommt mit der '
                            'neuen Version wieder.'})


@app.route('/api/vermieter', methods=['GET'])
def get_vermieterdaten():
    """Der Ausweis des Vermieters fuer Deckblatt und GiroCode (NK-124).

    Die Antwort nennt je Feld, woher der Stand kommt — der Vermieter
    sieht so nicht nur die Werte, sondern auch, ob sein Eintrag
    wirklich drin ist.
    """
    return jsonify(_vermieter_stand())


@app.route('/api/vermieter', methods=['PUT'])
def setze_vermieterdaten():
    """Nimmt Name und IBAN aus der Oberflaeche (NK-124).

    Leeres Feld heißt: den gespeicherten Stand loeschen — die Umgebung
    tritt dann wieder ein, und wer alles leert, bekommt weiter keinen
    GiroCode, aber keine verlorene Zeile. Die IBAN wird auf Form und
    Pruefsumme geprueft, bevor sie steht: ein Vertipper faellt hier auf,
    nicht erst bei der Bank des Mieters.
    """
    eingabe = Eingabe.aus_request()
    name = eingabe.text('name', standard='', maxlaenge=200).strip()
    iban_roh = eingabe.text('iban', standard='', maxlaenge=50)

    zeile = Vermieterdaten.einziger()
    if zeile is None:
        zeile = Vermieterdaten()
        db.session.add(zeile)

    zeile.name = name or None
    zeile.iban = iban_pruefen(iban_roh) if iban_roh.strip() else None
    # NK-264: nur wenn geschickt -- ältere Oberflächen lassen die Art stehen.
    if eingabe.vorhanden('art'):
        art = eingabe.text('art', standard='', maxlaenge=10).strip()
        if art and art not in ARTEN:
            raise EingabeFehler('Die Art des Vermieters ist „privat“ oder „firma“.', 'art')
        zeile.art = art or None
    # Phase 58: wie die Art nur auf Zuruf, damit eine aeltere Oberflaeche
    # die Anschrift stehen laesst statt sie stillschweigend zu leeren.
    if eingabe.vorhanden('anschrift'):
        zeile.anschrift = _anschrift_aus(eingabe, 'anschrift')
    zeile.aktualisiert_am = date.today()
    db.session.commit()
    return jsonify(_vermieter_stand())


@app.route('/api/vermieter/logo', methods=['GET'])
def vermieter_logo_zeigen():
    """Das Logo des Vermieters für die Vorschau (NK-155)."""
    datei = vermieter_logo.pfad()
    if datei is None:
        return jsonify({'error': 'Es ist kein Logo hinterlegt.'}), 404
    # Aus dem Speicher statt send_file: unter Windows hielte die noch offene
    # Antwort die Datei fest, und "Logo löschen" scheiterte (WinError 32).
    inhalt = datei.read_bytes()
    antwort = make_response(inhalt)
    antwort.mimetype = uploads.ERLAUBT[uploads.erkenne(inhalt[:uploads.KOPF_BYTES])]
    antwort.headers['Content-Security-Policy'] = uploads.CSP_BILD
    antwort.headers['X-Content-Type-Options'] = 'nosniff'
    antwort.headers['Cache-Control'] = 'private, no-store'
    return antwort


@app.route('/api/vermieter/logo', methods=['POST'])
def vermieter_logo_hochladen():
    """Nimmt ein Logo (PNG/JPEG) für das Deckblatt der Abrechnung."""
    datei = request.files.get('logo')
    if datei is None or not datei.filename:
        return jsonify({'error': 'Bitte wählen Sie eine Bilddatei aus.'}), 400
    vermieter_logo.speichern(datei)
    app.logger.info('Vermieterlogo hinterlegt (NK-155).')
    return jsonify({'logo': True}), 201


@app.route('/api/vermieter/logo', methods=['DELETE'])
def vermieter_logo_loeschen():
    geloescht = vermieter_logo.loeschen()
    return jsonify({'logo': False, 'geloescht': geloescht})


OHNE_EXPORT = frozenset({'users', 'api_schluessel', 'geraete', 'geraete_ersetzt',
                         'geraete_codes'})


@app.route('/api/export', methods=['GET', 'POST'])
def export_data():
    """Alle Daten als JSON. Per POST mit ``passphrase`` verschluesselt
    (NK-130, D-86): eine Datei .nkexp, lesbar mit
    ``flask backup entschluesseln`` oder dem Modul verschluesselung."""
    def to_dict(zeile):
        return {name: (wert.isoformat() if hasattr(wert, 'isoformat') else wert)
                for name, wert in zeile.items()}

    # NK-269: jede Tabelle, damit eine neue nicht wieder fehlt (Zahlungen,
    # Soll und Versionen fehlten); die Konten bleiben draussen (Passwort-Hash),
    # die Zugriffsschluessel und angemeldeten Geraete auch (Hashes, die
    # Zugang geben).
    data = {
        tabelle.name: [to_dict(z) for z in db.session.execute(
            tabelle.select().order_by(*tabelle.primary_key.columns)).mappings()]
        for tabelle in db.metadata.sorted_tables
        if tabelle.name not in OHNE_EXPORT
    }
    if request.method == 'GET':
        return jsonify(data)
    passphrase = (request.get_json(silent=True) or {}).get('passphrase')
    try:
        verschluesselung.passphrase_pruefen(passphrase)
    except verschluesselung.VerschluesselungsFehler as fehler:
        raise EingabeFehler(str(fehler), 'passphrase') from fehler
    heute = date.today().isoformat()
    with tempfile.TemporaryDirectory(prefix='nk-export-') as arbeit:
        klar = os.path.join(arbeit, 'export.json')
        with open(klar, 'w', encoding='utf-8') as datei:
            json.dump(data, datei, ensure_ascii=False, indent=2, default=str)
        ziel = os.path.join(arbeit, 'export.nkexp')
        verschluesselung.verschluesseln(klar, ziel, passphrase, {
            'anwendung': 'nebenkostenabrechnung', 'art': 'export',
            'erstellt_am': datetime.now().astimezone().isoformat(timespec='seconds'),
        })
        with open(ziel, 'rb') as datei:
            inhalt = datei.read()
    return send_file(io.BytesIO(inhalt), mimetype='application/octet-stream',
                     as_attachment=True,
                     download_name=f'nebenkosten-export-{heute}.nkexp')

@app.route('/api/billing/reports', methods=['GET'])
def get_all_billing_reports():
    reports = (TenantBillingReport.query.join(Tenant)
               .filter(Tenant.gesperrt_bis.is_(None))
               .order_by(TenantBillingReport.created_at.desc()).all())
    nachberechnete = {r.ursprung_id for r in reports if r.ursprung_id}
    res = []
    for r in reports:
        res.append({
            'id': r.id,
            'tenant_id': r.tenant_id,
            'tenant_name': r.tenant.name,
            # NK-267: der Jahreswechsel sucht die Abrechnungen einer Immobilie.
            'property_id': r.tenant.apartment.property_id,
            'property_name': r.tenant.apartment.property.name,
            'apartment_name': r.tenant.apartment.name,
            'start_date': r.start_date.isoformat(),
            'end_date': r.end_date.isoformat(),
            'created_at': zeit.als_ortszeit(r.created_at),
            'document_path': r.document_path,
            'document_path_detailed': r.document_path_detailed,
            'veraltet': _regelstand_veraltet(r),
            'regelstand_aenderungen': _regelstand_aenderungen(r),
            'zugestellt_am': r.zugestellt_am.isoformat() if r.zugestellt_am else None,
            'art': r.art,
            'ursprung_id': r.ursprung_id,
            'nachberechnung_moeglich': _nachberechnung_moeglich(r, nachberechnete),
            **_zahlungsstand(r),
        })
    return jsonify(res)


def _nachberechnung_moeglich(report, nachberechnete):
    """Ob die Historie den Knopf „Nachberechnung anlegen“ zeigt: eine
    festgeschriebene Abrechnung mit Vorbehalt, zu der es noch keine gibt."""
    if report.art != 'abrechnung' or report.id in nachberechnete:
        return False
    return bool(_vorbehalt_kategorien(report.aktuelle_version))

@app.route('/api/tenants/<int:id>/billing_reports', methods=['GET'])
def get_tenant_billing_reports(id):
    reports = TenantBillingReport.query.filter_by(tenant_id=id).order_by(TenantBillingReport.created_at.desc()).all()
    res = []
    for r in reports:
        res.append({
            'id': r.id,
            'start_date': r.start_date.isoformat(),
            'end_date': r.end_date.isoformat(),
            'created_at': zeit.als_ortszeit(r.created_at),
            'document_path': r.document_path,
            'document_path_detailed': r.document_path_detailed,
            # Die Zahlungsauswahl unterscheidet Abrechnung und
            # Nachberechnung desselben Zeitraums.
            'art': r.art,
        })
    return jsonify(res)

@app.route('/api/billing/reports/<int:id>', methods=['DELETE'])
def delete_billing_report(id):
    report = TenantBillingReport.query.get_or_404(id)
    # Die Abrechnungen eines gesperrten Mietverhaeltnisses unterliegen der
    # Aufbewahrungspflicht (R-DSGVO-02). Einziger vorgesehener Loeschweg ist
    # ``mieter_daten.abgelaufene_loeschen`` nach Fristablauf, ueber die
    # Kaskade des Mieters. Gefragt wird vor der Nachberechnung: der Rat,
    # erst sie zu loeschen, fuehrte sonst nur zur naechsten Absage.
    sperre = _gesperrt_text(
        report.tenant, 'Seine Abrechnungen lassen sich deshalb nicht löschen.')
    if sperre:
        return jsonify({'error': sperre}), 409
    # Die Nachberechnung verweist auf ihr Original; ohne es stuende sie
    # ohne Bezug da. Erst sie loeschen, dann das Original.
    if TenantBillingReport.query.filter_by(ursprung_id=report.id).first():
        return jsonify({'error': 'Zu dieser Abrechnung gibt es eine '
                        'Nachberechnung. Löschen Sie zuerst die Nachberechnung.'}), 409
    if report.document_path:
        nas_handler.delete_file(report.document_path)
    if report.document_path_detailed:
        nas_handler.delete_file(report.document_path_detailed)
    # Die Erstattungsantraege dieser Abrechnung sind wieder offen (§ 6 Abs. 2
    # CO2KostAufG): die naechste Abrechnung verrechnet sie.
    CO2Erstattungsantrag.query.filter_by(verrechnet_in_id=report.id).update(
        {'verrechnet_in_id': None})
    db.session.delete(report)
    db.session.commit()
    return jsonify({'message': 'Abrechnung erfolgreich gelöscht'})

@app.route('/api/billing/reports/<int:id>/download', methods=['GET'])
def download_billing_report(id):
    report = TenantBillingReport.query.get_or_404(id)
    if not report.document_path:
        return jsonify({'error': 'Zu dieser Abrechnung gibt es kein PDF.'}), 404
        
    pfad = uploads.pfad_aufloesen(nas_handler.nas_mount_path, report.document_path)
    if pfad is None:
        return jsonify({'error': 'Die Datei liegt nicht (mehr) im Belegordner.'}), 404
    antwort = uploads.ausliefern(pfad)
    antwort.headers['Content-Disposition'] = \
        antwort.headers['Content-Disposition'].replace('inline', 'attachment', 1)
    return antwort

@app.route('/api/billing/reports/<int:id>/zustellung', methods=['POST'])
def zustellung_melden(id):
    """Der Vermieter traegt nach, wann die Abrechnung beim Mieter war.

    R-FRIST-02 (NK-054): massgeblich ist der Zugang beim Mieter, nicht das
    Erstellungsdatum -- und nur der Vermieter kennt ihn. Die Antwort
    nennt die Einwendungsfrist des Mieters, informativ (R-FRIST-03): sie
    wirkt auf keine Zahl. Seit F-37 warnt sie auch, wenn der Zugang erst
    nach dem Ende der Nachforderungsfrist lag.
    """
    eingabe = Eingabe.aus_request()
    datum = eingabe.datum('zugestellt_am', pflicht=True)
    report = TenantBillingReport.query.get_or_404(id)

    heute = datetime.today().date()
    if datum > heute:
        return jsonify({'error': 'Die Zustellung kann nicht in der Zukunft liegen.'}), 400
    # created_at kommt aus der Tabelle: Zeilen, die die Anwendung anlegt,
    # tragen eine Uhrzeit (datetime, UTC); Zeilen aus alten Sicherungen
    # koennen ein reines Datum sein. Massgeblich ist der Tag, den der
    # Vermieter in Berlin liest -- bei UTC kurz nach Mitternacht kann das
    # der Folgetag sein.
    erstellt = zeit.als_ortsdatum(report.created_at)
    if datum < erstellt:
        return jsonify({'error': 'Die Abrechnung wurde erst am '
                        f'{erstellt:%d.%m.%Y} erstellt; sie kann nicht '
                        'davor zugestellt worden sein.'}), 400
    if datum <= report.end_date:
        return jsonify({'error': 'Vor dem Ende des Abrechnungszeitraums '
                        f'({report.end_date:%d.%m.%Y}) kann keine Abrechnung '
                        'zugestellt werden.'}), 400

    report.zugestellt_am = datum
    db.session.commit()
    # F-37: der Zugang kann nach dem Ende der Nachforderungsfrist liegen,
    # obwohl die Erzeugung noch rechtzeitig war -- erst hier ist das
    # bekannt. Die Warnung ist informativ (R-FRIST-03) und wird nicht
    # gespeichert; sie gilt für die Antwort, nicht für den Datensatz.
    warnung = zustellwarnung(datum, report.end_date)
    return jsonify({
        'message': 'Zustellung gespeichert.',
        'zugestellt_am': datum.isoformat(),
        'frist_ende': report.frist_ende.isoformat(),
        'einwendungsfrist_ende': einwendungsfrist(datum).isoformat(),
        'warnung': warnung,
    }), 200


def _vorauszahlung_vorschlag(mieter, bill_data, category_ids, stichtag=None):
    """Der Vorschlag zur Anpassung der Vorauszahlung (R-VZ-01, NK-226).

    Teilauswahl heißt: im Zeitraum gibt es Rechnungen einer Kostenart, die
    die Abrechnung nicht umfasst und die der Mieter nicht ausgenommen hat.
    """
    beginn = datetime.fromisoformat(str(bill_data['start_date'])).date()
    ende = datetime.fromisoformat(str(bill_data['end_date'])).date()
    teilauswahl = False
    if category_ids:
        ausgenommen = {p.category_id for p in TenantCostProfile.query.filter_by(
            tenant_id=mieter.id, billing_type='ignoriert')}
        teilauswahl = CostInvoice.query.filter(
            CostInvoice.property_id == mieter.apartment.property_id,
            db.or_(CostInvoice.apartment_id.is_(None),
                   CostInvoice.apartment_id == mieter.apartment_id),
            CostInvoice.start_date <= ende, CostInvoice.end_date >= beginn,
            CostInvoice.category_id.notin_(set(category_ids) | ausgenommen),
        ).first() is not None
    zahlungen = [(z.payment_date, z.amount) for z in Payment.query.filter_by(
        tenant_id=mieter.id, type='Nebenkostenvorauszahlung')]
    # Die Gutschrift nach § 6 Abs. 2 CO2KostAufG ist einmalig; sie kehrt im
    # nächsten Jahr nicht wieder und drückt den Monatsbetrag nicht.
    gutschriften = sum((Decimal(str(z['tenant_cost']))
                        for z in bill_data.get('line_items') or ()
                        if z.get('co2_erstattung')),
                       Decimal('0'))
    kosten = Decimal(str(bill_data['total_amount'])) - gutschriften
    return vz.vorschlag(kosten, beginn, ende,
                        mieter.move_out_date, zahlungen, stichtag, teilauswahl)


def _anschreiben_fuer(mieter, bill_data, report=None, vorauszahlung=None):
    """Das Anschreiben des Vermieters, ausgefüllt für diese Abrechnung (NK-064).

    Die Vorlage des Objekts, sonst der Vorgabetext aus ``anschreiben.py``;
    die Platzhalter kommen aus dem Ergebnis der Rechnung. Der Vermieter
    bestimmt den Ton, die Software nur die Zahlen.
    """
    vorlage_zeile = AnschreibenVorlage.query.filter_by(
        property_id=mieter.apartment.property_id).first()
    vorlage = vorlage_zeile.text if vorlage_zeile else vorgabe(vermieter_art())

    anfang = datetime.fromisoformat(bill_data['start_date']).strftime('%d.%m.%Y')
    ende = datetime.fromisoformat(bill_data['end_date']).strftime('%d.%m.%Y')
    vorauszahlungen = bill_data.get('prepaid_amount', NULL) or NULL

    # Die Einwendungsfrist des Mieters (R-FRIST-03) rechnet ab dem Zugang --
    # bekannt erst mit dem Zustelldatum; ohne es bleibt der Platzhalter
    # sichtbar stehen, ein sichtbares Loch schreit, ein leeres schweigt.
    frist_text = None
    if report is not None and report.zugestellt_am is not None:
        frist_text = einwendungsfrist(report.zugestellt_am).strftime('%d.%m.%Y')

    return text_fuer(
        vorlage,
        mieter_name=bill_data['tenant_name'],
        wohnung_name=bill_data['apartment'],
        objekt_name=bill_data['property'],
        zeitraum=f'{anfang} bis {ende}',
        gesamtsumme=bill_data['total_amount'],
        vorauszahlungen=vorauszahlungen,
        saldo=bill_data['total_amount'] - vorauszahlungen,
        einwendungsfrist=frist_text,
        vermieter_name=vermieter_ausweis()[0],
        vorauszahlung=vorauszahlung,
        mieter_anrede=mieter.anrede,
        mieter_anschrift=_zustellanschrift(mieter),
        vermieter_anschrift=vermieter_anschrift(),
    )


def _bericht_ergebnis(report):
    """Das Ergebnis, auf dem die Abrechnung steht.

    Der Schnappschuss der gültigen Version, wenn es einen gibt (R-DOC-02,
    NK-061) -- sonst, beim Altbestand ohne Version (D-59), das Ergebnis
    einer frischen Rechnung gegen die heutigen Daten. Liefert das Paar
    (Ergebnis, Version); die Version ist beim Altbestand None.
    """
    version = report.aktuelle_version
    if version is not None:
        return version.ergebnis, version

    from nebenkostenfix.billing_engine import BillingEngine
    engine = BillingEngine(
        tenant_id=report.tenant_id,
        start_date=report.start_date,
        end_date=report.end_date,
        category_ids=[c.category_id for c in report.categories],
        vor_abrechnung_id=report.id,
    )
    return engine.calculate_bill(), None


@app.route('/api/billing/reports/<int:id>/details', methods=['GET'])
def get_billing_report_details(id):
    report = TenantBillingReport.query.get_or_404(id)

    # Die finalisierte Abrechnung ist unveränderlich (R-DOC-02, NK-061):
    # die Detailroute liefert den Schnappschuss der gueltigen Version, nicht
    # das Ergebnis einer neuen Rechnung gegen die inzwischen vielleicht
    # geänderten Stammdaten. Der Regeltest der Regel: einen Zählerstand
    # ändern und die Abrechnung bleibt, wie sie war.
    version = report.aktuelle_version
    if version is not None:
        return jsonify({
            'version': version.nummer,
            'software_version': version.software_version,
            'regel_version': version.regel_version,
            'veraltet': _regelstand_veraltet(report),
            'regelstand_aenderungen': _regelstand_aenderungen(report),
            'ergebnis': version.ergebnis,
            **_zahlungsstand(report),
            # NK-124: die Umschlagdaten und die Versionen, damit die
            # Oberflaeche Zustellung, Frist und Korrektur an diesem Ort
            # zeigen kann, statt nur die Zahlen.
            'start_date': report.start_date.isoformat(),
            'end_date': report.end_date.isoformat(),
            'zugestellt_am': (report.zugestellt_am.isoformat()
                              if report.zugestellt_am else None),
            'frist_ende': (report.frist_ende.isoformat()
                           if report.frist_ende else None),
            # Die Einwendungsfrist des Mieters (R-FRIST-03), informativ:
            # gerechnet wird im Regelwerk, nicht in der Oberflaeche.
            'einwendungsfrist_ende': (
                einwendungsfrist(report.zugestellt_am).isoformat()
                if report.zugestellt_am else None),
            # NK-226: gerechnet ab der Erstellung, nicht ab heute -- so
            # bleibt der Vorschlag derselbe, den das Anschreiben nannte.
            'tenant_id': report.tenant_id,
            # Eine Nachberechnung rechnet nur einen Teil der Kosten; ein
            # Vorschlag zur Vorauszahlung daraus waere zu niedrig.
            'vorauszahlung': None if report.art == 'nachberechnung' else (
                _vorauszahlung_vorschlag(
                    report.tenant, version.ergebnis, _auswahl(report),
                    version.erstellt_am)),
            'versionen': [
                {'nummer': v.nummer,
                 'erstellt_am': v.erstellt_am.isoformat() if v.erstellt_am else None,
                 'software_version': v.software_version,
                 'regel_version': v.regel_version}
                for v in report.versionen
            ],
        })

    # Altbestand ohne Schnappschuss (vor NK-061): es gibt nichts zu
    # liefern, was festgehalten waere -- hier wird weiter live gerechnet.
    # Die Luecke ist dokumentiert (D-59); neue Abrechnungen haben sie nicht.
    # BillingDataError bleibt hier: das ist eine Absage an den Vermieter
    # ("keine Flaeche hinterlegt"), kein Fehler der Anwendung, und deshalb 400
    # mit dem Text der Regel. Alles andere geht an den zentralen Handler.
    try:
        bill_data = _bericht_ergebnis(report)[0]
        return jsonify(bill_data)
    except BillingDataError as e:
        return jsonify({'error': str(e)}), 400


def _beleg_datei(pfad):
    """Löst den Pfad eines Belegs sicher auf und liefert ihn, wenn er liegt.

    Seit NK-129 mit realpath im Belegordner (uploads.pfad_aufloesen): ein
    Beleg außerhalb -- auch über ``..`` oder eine Verknüpfung -- wird wie
    ein fehlender behandelt, nicht ausgeliefert.
    """
    aufgeloest = uploads.pfad_aufloesen(nas_handler.nas_mount_path, pfad)
    return str(aufgeloest) if aufgeloest is not None else None


@app.route('/api/properties/<int:property_id>/anschreiben', methods=['GET'])
def get_anschreiben_vorlage(property_id):
    """Die Anschreiben-Vorlage des Objekts (NK-064).

    Ohne eigenen Eintrag antwortet die Route mit dem Vorgabetext aus
    ``anschreiben.py`` und der Marke ``ist_vorgabe`` -- der Vermieter
    sieht, dass er noch nichts Eigenes hinterlegt hat, und bekommt mit
    ``platzhalter`` die Marken, die die Renderfunktion füllt -- als
    {Name: Erklärung}, keine Liste.
    """
    objekt = db.session.get(Property, property_id)
    if objekt is None:
        return jsonify({'error': 'Objekt nicht gefunden.'}), 404
    vorlage_zeile = AnschreibenVorlage.query.filter_by(property_id=property_id).first()
    return jsonify({
        'text': vorlage_zeile.text if vorlage_zeile else vorgabe(vermieter_art()),
        'ist_vorgabe': vorlage_zeile is None,
        'platzhalter': PLATZHALTER,
    })


@app.route('/api/properties/<int:property_id>/anschreiben', methods=['PUT'])
def setze_anschreiben_vorlage(property_id):
    """Hinterlegt (oder ändert) die Anschreiben-Vorlage des Objekts (NK-064).

    Der Text kommt als JSON {"text": ...}; eine leere Vorlage wird
    abgelehnt -- wer nichts sagen will, lässt die Route in Ruhe und der
    Vorgabetext spricht.
    """
    objekt = db.session.get(Property, property_id)
    if objekt is None:
        return jsonify({'error': 'Objekt nicht gefunden.'}), 404
    daten = request.get_json(silent=True) or {}
    text = daten.get('text')
    if not isinstance(text, str) or not text.strip():
        return jsonify({'error': 'Die Vorlage braucht einen Text.'}), 400

    vorlage_zeile = AnschreibenVorlage.query.filter_by(property_id=property_id).first()
    if vorlage_zeile is None:
        vorlage_zeile = AnschreibenVorlage(property_id=property_id)
        db.session.add(vorlage_zeile)
    vorlage_zeile.text = text
    vorlage_zeile.aktualisiert_am = date.today()
    db.session.commit()
    return jsonify({'text': text, 'ist_vorgabe': False, 'platzhalter': PLATZHALTER})


@app.route('/api/properties/<int:property_id>/anschreiben', methods=['DELETE'])
def loesche_anschreiben_vorlage(property_id):
    """Wirft die eigene Vorlage weg -- zurück zum Vorgabetext (NK-064).

    Löschen heißt nicht nichts sagen: es heißt wieder das sagen, was
    die Software vorschlägt.
    """
    vorlage_zeile = AnschreibenVorlage.query.filter_by(property_id=property_id).first()
    if vorlage_zeile is not None:
        db.session.delete(vorlage_zeile)
        db.session.commit()
    return jsonify({'text': vorgabe(vermieter_art()), 'ist_vorgabe': True,
                    'platzhalter': PLATZHALTER})


@app.route('/api/billing/reports/<int:id>/belege', methods=['GET'])
def get_billing_report_belege(id):
    """Das Belegeinsicht-Paket der Abrechnung als ZIP (§ 556 Abs. 4 BGB).

    NK-266 (R-DSGVO-03): die Abrechnung, der Rechenweg, die Belege der
    Abrechnung und die Ablesefotos der Zähler seiner Wohnung -- nichts
    von anderen Mietern. Die Namen im Archiv sind neutral (NK-131): sie
    nennen Kostenart, Zähler und Datum, keine Person.

    Die Rechnungen der Abrechnung sind die, auf die die Zeilen des
    Ergebnisses verweisen -- gelesen aus dem gespeicherten Ergebnis,
    nicht aus dem, was heute in den Zeiträumen läge. Die Datei zur
    Rechnung wird frisch am Platz gesucht: die Rechnung ist die
    Identität, die Datei ihre aktuelle Fassung. Was fehlt -- gelöschte
    Rechnung, keine Datei, Datei weg -- steht als Liste in das Archiv,
    statt still zu fehlen: der Vermieter muss sehen können, dass etwas
    fehlt, bevor er das Paket dem Mieter gibt.
    """
    report = TenantBillingReport.query.get_or_404(id)
    ergebnis = _bericht_ergebnis(report)[0]

    rechnungs_ids = []
    for zeile in ergebnis.get('line_items', []):
        rid = zeile.get('invoice_id')
        if rid is not None and rid not in rechnungs_ids:
            rechnungs_ids.append(rid)

    eintraege = []  # (Name im Archiv, Pfad auf der Platte)
    fehlen = []
    for nummer, rid in enumerate(rechnungs_ids, start=1):
        rechnung = db.session.get(CostInvoice, rid)
        name = (rechnung.invoice_number if rechnung is not None
                and rechnung.invoice_number else f'Rechnung Nr. {rid}')
        if rechnung is None:
            fehlen.append(f'{name}: ist nicht mehr vorhanden.')
            continue
        pfad = None
        if rechnung.document is not None and rechnung.document.document_path:
            pfad = rechnung.document.document_path
        elif rechnung.document_path:
            pfad = rechnung.document_path
        if not pfad:
            fehlen.append(f'{name}: zu dieser Rechnung ist keine Datei hinterlegt.')
            continue
        datei = _beleg_datei(pfad)
        if datei is None:
            fehlen.append(f'{name}: die Datei liegt nicht (mehr) am angegebenen Ort.')
            continue
        eintraege.append((f'Belege/{nummer:02d}_{_dateiname_teil(rechnung.category.name)}'
                          f'{os.path.splitext(pfad)[1].lower()}', datei))

    if not eintraege and not fehlen:
        return jsonify({
            'error': 'Für diese Abrechnung gibt es keine Belege.'}), 404

    pdf = _beleg_datei(report.document_path) if report.document_path else None
    if pdf:
        eintraege.insert(0, ('Abrechnung.pdf', pdf))
    else:
        fehlen.insert(0, 'Abrechnung: das PDF liegt nicht vor.')
    eintraege.extend(_ablesefotos(report))

    from nebenkostenfix.csv_export import positionen_csv
    archiv = BytesIO()
    with zipfile.ZipFile(archiv, 'w', zipfile.ZIP_DEFLATED) as paket:
        paket.writestr('Rechenweg.csv', '\ufeff' + positionen_csv(ergebnis))
        vergeben = set()
        for name, datei in eintraege:
            ziel, n = name, 2
            while ziel in vergeben:
                stamm, end = os.path.splitext(name)
                ziel = f'{stamm} ({n}){end}'
                n += 1
            vergeben.add(ziel)
            paket.write(datei, arcname=ziel)
        if fehlen:
            paket.writestr(
                'FEHLENDE_BELEGE.txt',
                'Diese Belege der Abrechnung fehlen:\n'
                + '\n'.join(f'- {text}' for text in fehlen) + '\n')
    archiv.seek(0)

    mieter = report.tenant.name if report.tenant else 'Mieter'
    sicher = ''.join(
        zeichen if zeichen.isalnum() or zeichen in ' -_' else '_'
        for zeichen in mieter)
    download_name = (
        f'Belege_{sicher}_'
        f'{report.start_date.strftime("%Y%m%d")}-{report.end_date.strftime("%Y%m%d")}.zip')
    return send_file(archiv, mimetype='application/zip', as_attachment=True,
                     download_name=download_name)


def _dateiname_teil(text) -> str:
    """Ein Stück Dateiname ohne Pfad- und Sonderzeichen."""
    return ''.join(z if z.isalnum() or z in '-_' else '_' for z in str(text)).strip('_') or 'Datei'


def _ablesefotos(report) -> list:
    """NK-266: die Fotos der Stände, auf denen die Abrechnung ruht.

    Nur Zähler der Wohnung des Mieters, keine Hauptzähler und keine fremden
    (R-DSGVO-03). Je Zähler die Stände im Zeitraum und je der letzte davor
    und der erste danach -- zwischen ihnen wird gerechnet.
    """
    mieter = report.tenant
    if mieter is None or mieter.apartment_id is None:
        return []
    fotos = []
    for zaehler in Meter.query.filter_by(apartment_id=mieter.apartment_id, is_main_meter=False).order_by(Meter.id):
        staende = sorted(zaehler.readings, key=lambda r: r.reading_date)
        davor = [r for r in staende if r.reading_date < report.start_date][-1:]
        danach = [r for r in staende if r.reading_date > report.end_date][:1]
        drin = [r for r in staende if report.start_date <= r.reading_date <= report.end_date]
        for stand in davor + drin + danach:
            datei = _beleg_datei(stand.document_path) if stand.document_path else None
            if datei:
                fotos.append((f'Ablesefotos/Zaehler_{_dateiname_teil(zaehler.meter_number)}_'
                              f'{stand.reading_date.isoformat()}'
                              f'{os.path.splitext(stand.document_path)[1].lower()}', datei))
    return fotos


@app.route('/api/billing/reports/<int:id>/positionen.csv', methods=['GET'])
def get_billing_report_csv(id):
    """Die Positionen der Abrechnung als CSV fuer die Tabellenkalkulation
    (NK-145). Gelesen wird das gespeicherte Ergebnis -- dieselben Zahlen wie
    auf dem Blatt des Mieters, nicht eine neue Rechnung."""
    from nebenkostenfix.csv_export import dateiname, positionen_csv

    report = TenantBillingReport.query.get_or_404(id)
    try:
        ergebnis = _bericht_ergebnis(report)[0]
    except BillingDataError as e:
        return jsonify({'error': str(e)}), 400
    inhalt = '\ufeff' + positionen_csv(ergebnis)
    return send_file(BytesIO(inhalt.encode('utf-8')),
                     mimetype='text/csv; charset=utf-8', as_attachment=True,
                     download_name=dateiname(report))


def _zahlungsstand(report) -> dict:
    """Phase 47: Stand und Rest aus dem Ergebnis der gültigen Version.

    Altbestand ohne Version hat kein festgehaltenes Ergebnis, also keinen Stand.
    """
    version = report.aktuelle_version
    if version is None:
        return {'zahlungsstand': None, 'offen_betrag': None}
    stand, rest = zahlungsstand(version.ergebnis['balance'],
                                [p.amount for p in report.payments])
    return {'zahlungsstand': stand, 'offen_betrag': f'{rest:.2f}'}


def _regelstand_veraltet(report) -> bool:
    """NK-217 (F2): die gueltige Version stammt von einem aelteren Regelstand.

    Die Abrechnung bleibt, wie sie zugegangen ist (R-DOC-02); der Vermieter
    soll nur sehen, dass eine Korrektur heute anders rechnen kann. Altbestand
    ohne Version rechnet ohnehin live und ist darum nie veraltet. Rechnete
    sie nach dem heutigen Regelstand schon einmal gleich, ist der Hinweis
    erledigt (``regelstand_geprueft``).
    """
    version = report.aktuelle_version
    stand = max(version.regel_version or '', report.regelstand_geprueft or '') if version else ''
    return version is not None and stand < REGEL_VERSION


def _regelstand_aenderungen(report) -> list:
    """NK-229 (R-DOC-03): was sich seit dem Regelstand der Abrechnung geaendert hat."""
    if not _regelstand_veraltet(report):
        return []
    version = report.aktuelle_version
    return aenderungen_seit(max(version.regel_version or '', report.regelstand_geprueft or ''))


def _korrektur_richtung(saldo) -> str | None:
    """NK-229 (R-DOC-03): ein hoeherer Saldo geht zulasten des Mieters."""
    if saldo['alt'] is None or saldo['neu'] is None or Decimal(saldo['alt']) == Decimal(saldo['neu']):
        return None
    return 'zulasten' if Decimal(saldo['neu']) > Decimal(saldo['alt']) else 'zugunsten'


def _auswahl(report):
    """Die Kostenarten, die der Vermieter gewählt hat, oder None für alle.

    Aus dem Schnappschuss der gültigen Version: die gespeicherten
    Kostenarten älterer Abrechnungen ohne Auswahl sind unvollständig, der
    Heizposten mit Anlage fehlt dort (NK-233). Nur der Altbestand ohne
    Version hat nichts anderes.
    """
    version = report.aktuelle_version
    if version is not None:
        return (version.eingangsdaten or {}).get('kategorien_filter') or None
    return [c.category_id for c in report.categories] or None


def _neu_gerechnet(report):
    """Die Abrechnung gegen die heutigen Daten -- fuer Korrektur und Vorschau."""
    from nebenkostenfix.billing_engine import BillingEngine
    engine = BillingEngine(
        tenant_id=report.tenant_id,
        start_date=report.start_date,
        end_date=report.end_date,
        category_ids=_auswahl(report),
        vor_abrechnung_id=report.id,
    )
    return engine, engine.calculate_bill()


def _je_kostenart(ergebnis) -> dict:
    summen = {}
    for zeile in (ergebnis or {}).get('line_items', []):
        summen[zeile['category']] = summen.get(zeile['category'], Decimal('0')) + Decimal(str(zeile['tenant_cost']))
    return summen


def _korrektur_gesperrt(report):
    """Was eine Korrektur samt Vorschau sperrt: die 409-Antwort, sonst ``None``.

    Beide Routen fragen das vor jedem anderen Schritt, also bevor
    ``_neu_gerechnet`` rechnet. Die Vorschau soll keine Korrektur vorschlagen,
    die danach scheitert.

    Ein gesperrtes Mietverhaeltnis (``gesperrt_bis`` gesetzt) ist geloescht
    und nur noch zur Aufbewahrung gespeichert (NK-153, D-89). Eine
    neue Version stuende samt neuer PDFs mit dem Mieternamen im Belegordner,
    sichtbar in keiner Liste (R-DSGVO-02). ``gesperrt_bis`` wurde beim
    Loeschen aus den alten Belegen berechnet; ``abgelaufene_loeschen``
    haette die neue Version also vor Ablauf ihrer eigenen
    Aufbewahrungsfrist mit geloescht (§ 147 AO). Auch ``regelstand_geprueft``
    bleibt dann stehen. Gleichlauf mit ``_abrechnungsauftrag`` und
    add_payment; 409 wie die anderen Sperren hier.

    Die Korrektur rechnet die ganze Abrechnung neu -- neben einer
    Nachberechnung stuenden die nachgereichten Kosten dann doppelt da, und
    die Nachberechnung selbst rechnet nur einen Teil. Beides sperrt sie,
    mit einer Antwort statt stiller Doppelung."""
    mieter = report.tenant
    if mieter is not None and mieter.gesperrt_bis is not None:
        return jsonify({'error': 'Dieses Mietverhältnis ist gelöscht und nur '
                        'noch zur Aufbewahrung bis '
                        f'{mieter.gesperrt_bis:%d.%m.%Y} gesperrt gespeichert. '
                        'Eine Korrektur lässt sich dafür nicht mehr anlegen.'}), 409
    if report.art == 'nachberechnung':
        return jsonify({'error': 'Eine Nachberechnung lässt sich nicht '
                        'korrigieren. Löschen Sie sie und legen Sie sie neu an.'}), 409
    if TenantBillingReport.query.filter_by(ursprung_id=report.id).first():
        return jsonify({'error': 'Zu dieser Abrechnung gibt es eine '
                        'Nachberechnung; eine Korrektur würde die nachgereichten '
                        'Kosten doppelt abrechnen. Löschen Sie zuerst die '
                        'Nachberechnung.'}), 409
    return None


@app.route('/api/billing/reports/<int:id>/korrektur/vorschau', methods=['GET'])
def korrektur_vorschau(id):
    """NK-217 (F2): was eine Korrektur aendern wuerde, ohne sie anzulegen.

    Rechnet wie die Korrektur, speichert nichts und stellt je Kostenart und
    fuer Summe, Vorauszahlungen und Saldo den alten Wert (Schnappschuss der
    gueltigen Version) neben den neuen. Beim Altbestand ohne Version gibt es
    keinen festgehaltenen alten Wert; ``alt`` ist dann null.
    """
    report = TenantBillingReport.query.get_or_404(id)
    gesperrt = _korrektur_gesperrt(report)
    if gesperrt:
        return gesperrt
    try:
        neu = json_sicher(_neu_gerechnet(report)[1])
    except BillingDataError as e:
        return jsonify({'error': str(e)}), 400
    version = report.aktuelle_version
    alt = version.ergebnis if version is not None else None
    if alt is not None:
        alt = mit_heutigen_namen(alt, neu)

    def paar(feld):
        return {'alt': str(alt[feld]) if alt and alt.get(feld) is not None else None,
                'neu': str(neu[feld]) if neu.get(feld) is not None else None}

    alt_je, neu_je = _je_kostenart(alt), _je_kostenart(neu)
    kostenarten = list(dict.fromkeys([*alt_je, *neu_je]))
    saldo = paar('balance')
    richtung = _korrektur_richtung(saldo)
    # R-DOC-03: zugunsten des Mieters ist jederzeit frei; zulasten nach dem
    # Fristende nur, wenn der Vermieter die Verspaetung nicht zu vertreten hat.
    # Die Software warnt und entscheidet das nicht.
    frist_warnung = None
    if richtung == 'zulasten' and report.frist_ende and date.today() > report.frist_ende:
        frist_warnung = (
            f'Die Frist für Nachforderungen endete mit Ablauf des {report.frist_ende:%d.%m.%Y} '
            '(§ 556 Abs. 3 S. 3 BGB). Den Mehrbetrag zulasten des Mieters können Sie nur '
            'noch verlangen, wenn Sie die Verspätung nicht zu vertreten haben.')
    return jsonify({
        'richtung': richtung,
        'frist_warnung': frist_warnung,
        'unveraendert': alt is not None and gleich_gerechnet(alt, neu),
        'veraltet': _regelstand_veraltet(report),
        'positionen': [{'kostenart': k,
                        'alt': str(alt_je[k]) if alt is not None and k in alt_je else None,
                        'neu': str(neu_je[k]) if k in neu_je else None}
                       for k in kostenarten],
        'summe': paar('total_amount'),
        'vorauszahlungen': paar('prepaid_amount'),
        'saldo': saldo,
    })


@app.route('/api/billing/reports/<int:id>/korrektur', methods=['POST'])
def korrigiere_billing_report(id):
    """Die Korrektur legt eine neue Version an (R-DOC-02, NK-061).

    Sie aendert nichts an der ersetzten: die bleibt mit ihrem Schnappschuss
    als Geschichte stehen. Die neue Version rechnet gegen die aktuellen
    Daten, verweist mit ``ersetzt_version_id`` auf die ersetzte und laesst
    die PDFs der Abrechnung neu erzeugen -- das Blatt, das der Mieter
    bekommt, muss die korrigierten Zahlen tragen. Hat sich an den Daten
    nichts geaendert, gibt es keine Korrektur: eine neue Version waere
    nur eine Kopie. Stammt die Version von einem aelteren Regelstand, haelt
    die Abrechnung dann fest, dass sie nach dem heutigen gleich rechnet --
    sonst stuende der Hinweis darauf fuer immer da.
    """
    report = TenantBillingReport.query.get_or_404(id)
    gesperrt = _korrektur_gesperrt(report)
    if gesperrt:
        return gesperrt
    try:
        engine, bill_data = _neu_gerechnet(report)
    except BillingDataError as e:
        return jsonify({'error': str(e)}), 400

    ersetzt = report.aktuelle_version
    neue_ergebnis = json_sicher(bill_data)
    if ersetzt is not None and gleich_gerechnet(ersetzt.ergebnis, neue_ergebnis):
        if _regelstand_veraltet(report):
            report.regelstand_geprueft = REGEL_VERSION
            db.session.commit()
            return jsonify({'unveraendert': True, 'message':
                'Die Abrechnung rechnet nach dem heutigen Regelstand gleich. '
                'Eine Korrektur ist nicht nötig; der Hinweis entfällt.'}), 200
        return jsonify({'error':
            'Die Abrechnung ist unverändert; eine neue Version wäre '
            'nur eine Kopie der alten.'}), 400
    
    eingangsdaten, ergebnis = schnappschuss(engine.vorgang, bill_data)
    # Das Layout von heute setzt die neuen PDFs; der Schnappschuss hält fest,
    # welches es war.
    layout = pdf_layout_aus_einstellungen()
    eingangsdaten['pdf_layout'] = layout
    version = BillingReportVersion(
        report_id=report.id,
        nummer=(ersetzt.nummer if ersetzt else 0) + 1,
        eingangsdaten=eingangsdaten,
        ergebnis=ergebnis,
        software_version=SOFTWARE_VERSION,
        regel_version=REGEL_VERSION,
        ersetzt_version_id=ersetzt.id if ersetzt else None,
    )
    db.session.add(version)
    
    # Die PDFs der Abrechnung tragen die korrigierten Zahlen. Wiederaufgesetzt
    # wird jede Fassung, die es gibt; die alten Dateien bleiben im Belegordner
    # stehen, der neue Lauf bekommt einen eigenen Namen.
    tenant = Tenant.query.get(report.tenant_id)
    prop = tenant.apartment.property
    start_fmt = report.start_date.strftime('%Y%m%d')
    end_fmt = report.end_date.strftime('%Y%m%d')
    zusatz = f"_Korrektur{version.nummer}" if version.nummer > 1 else ""
    
    class DummyFile:
        def __init__(self, name, content):
            self.filename = name
            self.content = content
        def save(self, path):
            with open(path, 'wb') as f:
                f.write(self.content)
    
    # NK-064: die Korrektur wickelt dieselbe Vorlage wie der erste Lauf;
    # bei zugestellter Abrechnung kennt sie auch die Einwendungsfrist.
    anschreiben_text = _anschreiben_fuer(tenant, bill_data, report=report)
    for detailliert, attribut in ((False, 'document_path'),
                                  (True, 'document_path_detailed')):
        if getattr(report, attribut) is None:
            continue
        pdf_gen = PDFGenerator(
            property_name=bill_data['property'],
            apartment_name=bill_data['apartment'],
            tenant_name=bill_data['tenant_name'],
            start_date=bill_data['start_date'],
            end_date=bill_data['end_date'],
            detailliert=detailliert,
            tenant_anrede=tenant.anrede,
            tenant_anschrift=_zustellanschrift(tenant),
        )
        suffix = ("_Detailliert" if detailliert else "_Einfach") + zusatz
        dateiname = (f"Nebenkostenabrechnung_{tenant.name.replace(' ', '_')}"
                     f"_{start_fmt}-{end_fmt}{suffix}.pdf")
        pdf_bytes = pdf_gen.generate(
            bill_data['line_items'],
            bill_data['total_amount'],
            bill_data.get('prepaid_amount', NULL),
            co2_ausweis=bill_data.get('co2'),
            landlord_share=bill_data.get('landlord_share'),
            anschreiben=anschreiben_text,
            vorbehalt=bill_data.get('vorbehalt'),
            ausweis_35a=bill_data.get('ausweis_35a'),
            layout=layout,
        )
        pdf_path, _ = nas_handler.save_billing_report(
            DummyFile(dateiname, pdf_bytes), prop.name,
            tenant.apartment.name, tenant.name)
        setattr(report, attribut, pdf_path)
    
    db.session.commit()
    return jsonify({
        'message': 'Korrektur erfolgreich erstellt',
        'versionsnummer': version.nummer,
        'ersetzt_version_id': ersetzt.id if ersetzt else None,
        'software_version': SOFTWARE_VERSION,
        'regel_version': REGEL_VERSION,
    }), 201

@app.route('/api/billing/interpolation-audit', methods=['GET'])
def get_interpolation_audit():
    eingabe = Eingabe.aus_query()
    meter_id = eingabe.ganzzahl('meter_id', pflicht=True)
    start_date = eingabe.datum('start_date', pflicht=True)
    end_date = eingabe.datum('end_date', pflicht=True)

    from nebenkostenfix.billing_engine import BillingEngine
    result = BillingEngine.get_meter_consumption_detailed(meter_id, start_date, end_date)
    return jsonify(result)

@app.route('/api/payments', methods=['GET'])
def get_payments():
    payments = (db.session.query(Payment, Tenant)
                .join(Tenant, Payment.tenant_id == Tenant.id)
                .filter(Tenant.gesperrt_bis.is_(None)).all())
    result = []
    for p, t in payments:
        result.append({
            'id': p.id,
            'tenant_id': p.tenant_id,
            'tenant_name': t.name,
            'amount': p.amount,
            'payment_date': p.payment_date.isoformat() if p.payment_date else None,
            'type': p.type,
            # #64: die Abrechnung, zu der eine Nebenkostenzahlung gehoert.
            'billing_report_id': p.billing_report_id,
            'ist_beispiel': beispielimmobilie.ist_beispiel(
                t.apartment.property if t.apartment else None)
        })
    # Sort by date descending
    result.sort(key=lambda x: x['payment_date'], reverse=True)
    return jsonify(result)

# Eine Serienbuchung legt jeden Termin als eigene Zahlung an. Die Grenze
# schuetzt vor einer versehentlich riesigen Serie, etwa durch einen Vertipper
# im Jahr. Wer mehr braucht, teilt die Serie auf. Bisher brach die
# Schleife still nach 121 Buchungen ab und meldete trotzdem Erfolg; bei einer
# Vorauszahlung standen die Monate danach als Rueckstand im Soll und Ist.
SERIE_MAX_TERMINE = 120


@app.route('/api/payments', methods=['POST'])
def add_payment():
    from datetime import date
    import calendar
    
    def add_months(d, months):
        month = d.month - 1 + months
        year = d.year + month // 12
        month = month % 12 + 1
        day = min(d.day, calendar.monthrange(year, month)[1])
        return date(year, month, day)

    # Die Pruefung steht bewusst vor dem try. Bis NK-028 fing ein
    # except Exception auch die Umwandlungsfehler ab und schickte deren
    # englischen Wortlaut als error zurueck, etwa
    # "invalid literal for int() with base 10".
    eingabe = Eingabe.aus_request()
    tenant_id = eingabe.ganzzahl('tenant_id', pflicht=True)
    # SQLite setzt den Fremdschluessel ohne PRAGMA foreign_keys nicht durch.
    # Eine Zahlung fuer eine freie Nummer stuende in keiner Liste (die Liste
    # verbindet mit tenants) und haengte sich an den naechsten Mieter, der
    # diese Nummer bekommt -- als seine Vorauszahlung in der Abrechnung.
    tenant = db.session.get(Tenant, tenant_id)
    if tenant is None:
        raise EingabeFehler('Diesen Mieter gibt es nicht.', 'tenant_id')
    # Ein gesperrtes Mietverhaeltnis ist geloescht und nur noch zur
    # Aufbewahrung gespeichert (NK-153, D-89). Eine Zahlung dafuer stuende in
    # keiner Liste, keinem Fristenkalender und keinem Bericht, weil die alle
    # gesperrte Mieter ausblenden (R-DSGVO-02). Mit der Loeschung nach
    # Fristablauf ginge sie still mit verloren, bei einer Serie samt Soll.
    # Der Tabellenimport nimmt gesperrte Mieter ebenso nicht an.
    if tenant.gesperrt_bis is not None:
        raise EingabeFehler(
            'Dieses Mietverhältnis ist gelöscht und nur noch zur Aufbewahrung '
            f'bis {tenant.gesperrt_bis:%d.%m.%Y} gesperrt gespeichert. '
            'Zahlungen lassen sich dafür nicht mehr erfassen.', 'tenant_id')
    amount = eingabe.geldbetrag('amount', pflicht=True)
    # Die Art steuert die Rechnung: /api/tenants/<id>/miete zaehlt nur
    # 'Miete', der Zahlungsstand (Phase 47) nur 'Nebenkostenzahlung', die
    # Vorauszahlung nur 'Nebenkostenvorauszahlung'. Eine Art daneben waere
    # deshalb kein Schoenheitsfehler, sondern eine Zahlung, die in der Liste
    # steht und in keinem Soll/Ist zaehlt -- ein Rueckstand, den es nicht
    # gibt. Die Liste ist dieselbe, die der Tabellenimport annimmt, damit
    # beide Wege nicht auseinanderlaufen. Die Laenge folgt der Spalte
    # (models.py: String(50)); 100 liessen SQLite still ueberlaufen.
    type_ = eingabe.text('type', pflicht=True, maxlaenge=50)
    if type_ not in ZAHLUNGSARTEN:
        raise EingabeFehler(
            f'Die Zahlungsart "{type_}" gibt es nicht. Erlaubt sind: '
            f'{", ".join(ZAHLUNGSARTEN)}.', 'type')
    start_date = eingabe.datum('payment_date', pflicht=True)
    is_recurring = eingabe.wahrheit('is_recurring')
    billing_report_id = eingabe.ganzzahl('billing_report_id')
    end_date = eingabe.datum('end_date')
    if billing_report_id is not None and type_ == 'Nebenkostenzahlung':
        # Phase 47: die Zahlung zählt im Zahlungsstand dieser Abrechnung.
        bericht = db.session.get(TenantBillingReport, billing_report_id)
        if bericht is None or bericht.tenant_id != tenant_id:
            raise EingabeFehler('Die Abrechnung gehört nicht zu diesem Mieter.',
                                'billing_report_id')

    # Das umschliessende try ist weg (NK-030). Es machte aus jedem Fehler eine
    # 400 mit englischem Wortlaut -- auch aus einem Datenbankausfall, der
    # keine Absage an den Vermieter ist, sondern ein Fehler der Anwendung.
    # Was die Eingabe betrifft, hat die Pruefung oben schon abgelehnt.
    if is_recurring:
        # Eine Serie, die vor ihrem Beginn endet, bucht nichts -- bei einer
        # Vorauszahlung legte sie unten trotzdem ein Soll an, also einen
        # Rueckstand samt Zahlungserinnerung ohne eine einzige Zahlung. Ohne
        # Enddatum laeuft die Serie bis Ende naechsten Jahres; auch dahinter
        # darf sie deshalb nicht beginnen.
        ohne_ende = end_date is None
        if ohne_ende:
            end_date = date(date.today().year + 1, 12, 31)
            if end_date < start_date:
                raise EingabeFehler(
                    f'Ohne Enddatum endet die Serie am {end_date:%d.%m.%Y}, der '
                    'erste Zahlungstag liegt danach. Bitte geben Sie ein '
                    'Enddatum an.', 'end_date')
        elif end_date < start_date:
            raise EingabeFehler(
                'Das Enddatum der Serie liegt vor dem ersten Zahlungstag.',
                'end_date')
        # Die Serie hinterlegt ihren Betrag als Soll, und ein Soll ist nie
        # negativ (ck_vorauszahlung_soll_betrag, min_wert=0 in der Soll-Route).
        # Ohne diese Pruefung endete die Buchung in einer 500.
        if type_ == 'Nebenkostenvorauszahlung' and amount < 0:
            raise EingabeFehler(
                'Eine Vorauszahlung kann nicht negativ sein.', 'amount')
        # Die Grenze wird vor der ersten Buchung geprueft, mit derselben
        # Terminrechnung wie in der Schleife: gezaehlt wird bis zum ersten
        # Termin nach dem Ende, hoechstens bis einer ueber der Grenze.
        # Abgelehnt wird ganz, damit weder Zahlungen noch ein Soll entstehen.
        termine = 0
        while (termine <= SERIE_MAX_TERMINE
               and add_months(start_date, termine) <= end_date):
            termine += 1
        if termine > SERIE_MAX_TERMINE:
            letzter = add_months(start_date, SERIE_MAX_TERMINE - 1)
            grenze = f'Eine Serie umfasst höchstens {SERIE_MAX_TERMINE} Zahlungen.'
            if ohne_ende:
                raise EingabeFehler(
                    'Ohne Enddatum läuft die Serie bis zum '
                    f'{end_date:%d.%m.%Y}. {grenze} Mit diesem Beginn endet '
                    f'sie spätestens am {letzter:%d.%m.%Y}. Bitte geben Sie '
                    'ein Enddatum an und teilen Sie die Serie auf.', 'end_date')
            raise EingabeFehler(
                f'{grenze} Mit diesem Beginn endet sie spätestens am '
                f'{letzter:%d.%m.%Y}. Bitte teilen Sie die Serie auf.',
                'end_date')

        # Jeder Termin zaehlt vom Starttag aus und wird nur in einem kuerzeren
        # Monat auf dessen Ende gekappt. Vom Vortermin aus gerechnet blieb der
        # gekappte Tag stehen: 31.01., 28.02., 28.03. statt 31.03.
        current_date = start_date
        created_count = 0
        while current_date <= end_date:
            payment = Payment(
                tenant_id=tenant_id,
                amount=amount,
                payment_date=current_date,
                type=type_,
                billing_report_id=billing_report_id if type_ == 'Nebenkostenzahlung' else None
            )
            db.session.add(payment)
            created_count += 1
            current_date = add_months(start_date, created_count)
        # NK-261: die Serie ist der vereinbarte Betrag; er bleibt als Soll
        # stehen. Vor dem Einzug und nach dem Auszug gibt es kein Soll (wie in
        # der Route dazu); der Auszugstag selbst ist noch ein Stichtag. Die
        # Zahlungen bucht die Serie trotzdem, gekuerzt wird sie hier nicht.
        # Ein Zugriffsschluessel erfasst nur: Gibt es schon ein Soll, legt er
        # weder einen Stichtag an noch berichtigt er einen. Auch ein neuer
        # Stichtag aenderte die Vereinbarung ab seinem Tag (Review zu #48).
        # Den Mieter hat die Pruefung oben geladen; ohne ihn gibt es 400.
        antwort = {'message': f'{created_count} Zahlungen erfolgreich erfasst'}
        if (type_ == 'Nebenkostenvorauszahlung'
                and start_date >= tenant.move_in_date
                and (tenant.move_out_date is None
                     or start_date <= tenant.move_out_date)):
            if zugriffsschluessel.aktueller() is None or not tenant.vorauszahlung_soll:
                # Das Soll gilt ab dem ersten Monat der Serie
                # (R-VZ-02 Nr. 1), nicht erst ab dem Zahltag. soll_ist
                # rechnet tagesgenau; ab dem 03.03. waere der Maerz nur
                # anteilig geschuldet und die volle Zahlung eine
                # Ueberzahlung. Vor dem Einzug gibt es kein Soll.
                stichtag = max(start_date.replace(day=1), tenant.move_in_date)
                # Ein Eintrag zwischen Stichtag und Zahltag gewaenne in
                # soll_ist als der spaetere, und sein alter Betrag gaelte
                # weiter. Die Serie ersetzt ihn deshalb. Was davor liegt oder
                # erst nach dem Zahltag beginnt (geplante Erhoehung), bleibt.
                # Den Eintrag am Stichtag selbst berichtigt _soll_setzen.
                bisher = [s for s in tenant.vorauszahlung_soll
                          if stichtag <= s.gueltig_ab <= start_date]
                ersetzt = [(s.betrag, s.gueltig_ab) for s in bisher if s.betrag != amount]
                for eintrag in bisher:
                    if eintrag.gueltig_ab != stichtag:
                        db.session.delete(eintrag)
                soll, _ = _soll_setzen(tenant, stichtag, amount)
                if ersetzt:
                    from nebenkostenfix.rechenkern import euro_text
                    antwort['message'] += '. Das bisherige Soll von ' + ' und '.join(
                        f'{euro_text(betrag)} ab {ab:%d.%m.%Y}'
                        for betrag, ab in ersetzt) + ' wurde ersetzt.'
            else:
                # Verglichen wird mit dem Soll am Startdatum, davor mit dem ersten.
                soll = next((s for s in reversed(tenant.vorauszahlung_soll)
                             if s.gueltig_ab <= start_date), tenant.vorauszahlung_soll[0])
            if soll.betrag != amount:
                from nebenkostenfix.rechenkern import euro_text
                antwort['soll_unveraendert'] = True
                antwort['message'] += (
                    f'. Das vereinbarte Soll von {euro_text(soll.betrag)} bleibt; '
                    'ändern lässt es sich nur in der Oberfläche.')
        db.session.commit()
        return jsonify(antwort), 201
    else:
        payment = Payment(
            tenant_id=tenant_id,
            amount=amount,
            payment_date=start_date,
            type=type_,
            billing_report_id=billing_report_id if type_ == 'Nebenkostenzahlung' else None
        )
        db.session.add(payment)
        db.session.commit()
        return jsonify({'message': 'Zahlung erfolgreich erfasst', 'id': payment.id}), 201

# Zahlungen eines gesperrten Mietverhaeltnisses (``gesperrt_bis`` gesetzt,
# NK-153, D-89) sind der Grund fuer die Sperre: sie unterliegen der
# Aufbewahrungspflicht (§ 147 AO, § 257 HGB, R-DSGVO-02), und die Antwort
# beim Loeschen des Mieters sagt das ausdruecklich. Bisher loeschten beide
# Routen sie trotzdem mit 200. Einziger vorgesehener Loeschweg ist die
# Fristloeschung ``mieter_daten.abgelaufene_loeschen`` nach Ablauf; sie
# loescht ueber die Kaskade des Mieters, nicht ueber diese Routen. 409 wie
# bei PUT /api/tenants, Gleichlauf mit add_payment.
_ZAHLUNG_GESPERRT = 'Seine Zahlungen lassen sich deshalb nicht löschen.'


@app.route('/api/payments/<int:id>', methods=['DELETE'])
def delete_payment(id):
    payment = Payment.query.get_or_404(id)
    mieter = payment.tenant
    sperre = _gesperrt_text(mieter, _ZAHLUNG_GESPERRT) if mieter else None
    if sperre:
        return jsonify({'error': sperre}), 409
    db.session.delete(payment)
    db.session.commit()
    return jsonify({'message': 'Zahlung gelöscht'}), 200


@app.route('/api/payments/bulk', methods=['DELETE'])
def bulk_delete_payments():
    eingabe = Eingabe.aus_request()
    ids = eingabe.ganzzahlliste('ids', pflicht=True)
    # Ganz oder gar nicht: Gehoert auch nur eine Zahlung zu einem gesperrten
    # Mietverhaeltnis, bleibt jede ausgewaehlte stehen, auch die aktiver
    # Mieter. Eine halbe Loeschung waere schwer nachzuvollziehen.
    gesperrte = (db.session.query(Payment.id, Tenant)
                 .join(Tenant, Payment.tenant_id == Tenant.id)
                 .filter(Payment.id.in_(ids), Tenant.gesperrt_bis.isnot(None))
                 .order_by(Payment.id).all())
    if gesperrte:
        sperre = _gesperrt_text(gesperrte[0][1], _ZAHLUNG_GESPERRT)
        if len({mieter.id for _, mieter in gesperrte}) > 1:
            sperre += (f' Betroffen sind {len(gesperrte)} der ausgewählten '
                       'Zahlungen, auch von weiteren gesperrten '
                       'Mietverhältnissen.')
        return jsonify({'error': sperre + ' Es wurde keine Zahlung gelöscht.'}), 409
    Payment.query.filter(Payment.id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return jsonify({'message': f'{len(ids)} Zahlungen gelöscht'}), 200

# --- Analytics Endpoints ---

def _map_category(cat_name):
    # Die Rubrik kommt aus dem Katalog (betrkv): die BetrKV-Nummer der
    # Kostenart entscheidet, nicht der Name (F-32, NK-121). Fuer einen
    # gewachsenen Namen ordnet ``zuordnung`` zu -- dieselbe Vermutung, die
    # der Abgleich beim Einspielen benutzt. Die Stichwortlisten sind weg:
    # sie wussten nichts voneinander und widersprachen sich ("Warmwasser"
    # hier Energie, dort Wasser).
    return betrkv.rubrik(betrkv.zuordnung(cat_name))


def _get_unit(cat_name):
    # Dieselbe Quelle (NK-121): die Einheit kommt aus der BetrKV-Nummer,
    # damit die Analytics dieselbe Einheit nennt wie der Rechenkern --
    # "Heizung" ist ein Wärmezähler und misst Kilowattstunden.
    return betrkv.einheit(betrkv.zuordnung(cat_name))


def _map_to_bucket(cat_name):
    # Auch hier der Katalog (NK-121): Strom ist allein die Nr. 11, die
    # Nummern 4, 5 und 6 sind "Waerme" -- auch das Warmwasser, das ein
    # Energieposten ist. Die Stichwortliste hatte es in die Wasser-Spalte
    # geräumt, waehrend _map_category dasselbe Wort nach Energie schob.
    # Sie stand in analytics_building und war deshalb untestbar; jetzt
    # liegt sie neben die anderen beiden. Der Bereich hiess bis 0.16.0
    # "Gas" (Issue #35): den Energietraeger kennt die Anwendung nicht.
    return betrkv.bereich(betrkv.zuordnung(cat_name))



@app.route('/api/analytics/building/<int:property_id>', methods=['GET'])
def analytics_building(property_id):
    import datetime
    from nebenkostenfix.billing_engine import BillingEngine
    from nebenkostenfix.zeitraumvorschlag import naechster_zeitraum
    
    def _zufluss_datum(inv):
        """Tag, an dem die Rechnung im Cashflow zählt (NK-120).

        Das Ausstellungsdatum des Belegs (``rechnungsdatum``, D-57) — es
        steht auf dem Beleg und hängt nicht davon ab, wann jemand ihn
        hochgeladen hat. Fehlt es (Altbestand, NULL), gilt der bisherige
        Rückfall: der Upload des verknüpften Belegs, sonst der Beginn des
        Rechnungszeitraums.
        """
        if inv.rechnungsdatum:
            return inv.rechnungsdatum
        if inv.document and inv.document.upload_date:
            return inv.document.upload_date
        return inv.start_date
    
    invoices = CostInvoice.query.filter_by(property_id=property_id).all()
    
    current_year = datetime.date.today().year
    
    # Determine reference_year: the latest year that actually has cost data
    years_with_costs = set(inv.start_date.year for inv in invoices if inv.amount > 0)
    if years_with_costs:
        reference_year = max(years_with_costs)
    else:
        reference_year = current_year - 1
        
    # --- KPIs ---
    payments = db.session.query(Payment).join(Tenant).join(Apartment).filter(Apartment.property_id == property_id).all()
    today = datetime.date.today()
    # NK-241: Kontobewegung bis heute, wie in_actual/out_actual der Jahreszeile.
    cashflow_in_current = sum(p.amount for p in payments if p.payment_date.year == current_year
                              and p.payment_date <= today and p.type != 'Kaution')
    cashflow_out_current = sum(inv.amount for inv in invoices
                               if _zufluss_datum(inv).year == current_year and _zufluss_datum(inv) <= today)
    cashflow_ytd = cashflow_in_current - cashflow_out_current
    
    # Betriebskosten: exact date range from invoices
    ref_invoices = [inv for inv in invoices if inv.start_date.year == reference_year]
    total_costs_last_year = sum(inv.amount for inv in ref_invoices)
    costs_period = ''
    if ref_invoices:
        min_start = min(inv.start_date for inv in ref_invoices)
        max_end = max(inv.end_date for inv in ref_invoices if inv.end_date)
        costs_period = f"{min_start.strftime('%d.%m.%Y')} - {max_end.strftime('%d.%m.%Y')}"
    
    # Costs history for modal
    costs_history = []
    for y in sorted(years_with_costs):
        y_invs = [inv for inv in invoices if inv.start_date.year == y]
        y_total = sum(inv.amount for inv in y_invs)
        y_start = min(inv.start_date for inv in y_invs)
        y_end = max(inv.end_date for inv in y_invs if inv.end_date)
        costs_history.append({
            'year': y,
            'value': runde(y_total),
            'period': f"{y_start.strftime('%d.%m.%Y')} - {y_end.strftime('%d.%m.%Y')}"
        })
    
    main_meters = Meter.query.filter_by(property_id=property_id, is_main_meter=True).all()
    general_power_last = 0
    general_power_prev = 0
    power_period = ''
    
    
    general_power_is_interpolated = False
    
    for mm in main_meters:
        if mm.category and mm.category.betrkv_nr == betrkv.NR_ALLGEMEINSTROM:
            all_readings = MeterReading.query.filter_by(meter_id=mm.id).order_by(MeterReading.reading_date).all()
            sub_meters = Meter.query.filter_by(property_id=property_id, category_id=mm.category_id, is_main_meter=False).all()
            
            def is_main_reading_date(target_date):
                if not sub_meters: return True
                for sm in sub_meters:
                    sm_rs = MeterReading.query.filter_by(meter_id=sm.id).all()
                    if not sm_rs: continue
                    min_d = min(abs((sr.reading_date - target_date).days) for sr in sm_rs)
                    if min_d > 21: # 21 days tolerance
                        return False
                return True
                
            readings = [r for r in all_readings if is_main_reading_date(r.reading_date)]
            if len(readings) < 2:
                readings = all_readings
                general_power_is_interpolated = len(all_readings) >= 2
            else:
                general_power_is_interpolated = False
                
            if len(readings) >= 2:
                # Use last 2 readings for current period
                r_end = readings[-1]
                r_start = readings[-2]
                
                val_start = r_start.value + (getattr(r_start, 'value_nt', 0) or 0)
                val_end = r_end.value + (getattr(r_end, 'value_nt', 0) or 0)
                main_raw = val_end - val_start
                
                power_period = f"{r_start.reading_date.strftime('%d.%m.%Y')} - {r_end.reading_date.strftime('%d.%m.%Y')}"
                
                sub_total = 0
                for sm in sub_meters:
                    sm_rs = MeterReading.query.filter_by(meter_id=sm.id).all()
                    if not sm_rs: continue
                    sr_start = min(sm_rs, key=lambda sr: abs((sr.reading_date - r_start.reading_date).days))
                    sr_end = min(sm_rs, key=lambda sr: abs((sr.reading_date - r_end.reading_date).days))
                    s_val_start = sr_start.value + (getattr(sr_start, 'value_nt', 0) or 0)
                    s_val_end = sr_end.value + (getattr(sr_end, 'value_nt', 0) or 0)
                    sub_total += (s_val_end - s_val_start)
                
                general_power_last = max(0, main_raw - sub_total)
                
                # Previous period for trend (use readings[-3] to readings[-2] if available)
                if len(readings) >= 3:
                    r_prev_start = readings[-3]
                    val_prev_start = r_prev_start.value + (getattr(r_prev_start, 'value_nt', 0) or 0)
                    main_prev_raw = val_start - val_prev_start
                    
                    sub_prev_total = 0
                    for sm in sub_meters:
                        sm_rs = MeterReading.query.filter_by(meter_id=sm.id).all()
                        if not sm_rs: continue
                        sr_prev_start = min(sm_rs, key=lambda sr: abs((sr.reading_date - r_prev_start.reading_date).days))
                        sr_start = min(sm_rs, key=lambda sr: abs((sr.reading_date - r_start.reading_date).days))
                        s_val_prev_start = sr_prev_start.value + (getattr(sr_prev_start, 'value_nt', 0) or 0)
                        s_val_start = sr_start.value + (getattr(sr_start, 'value_nt', 0) or 0)
                        sub_prev_total += (s_val_start - s_val_prev_start)
                        
                    general_power_prev = max(0, main_prev_raw - sub_prev_total)
                    
                    # Normalize to same period length for fair comparison
                    current_days = (r_end.reading_date - r_start.reading_date).days
                    prev_days = (r_start.reading_date - r_prev_start.reading_date).days
                    if prev_days > 0 and current_days > 0:
                        general_power_prev = general_power_prev * (current_days / prev_days)
            
    general_power_trend = 0
    if general_power_prev > 0:
        general_power_trend = ((general_power_last - general_power_prev) / general_power_prev) * 100
    
    # Power history for modal — show actual readings pairs
    power_history = []
    for mm in main_meters:
        if mm.category and mm.category.betrkv_nr == betrkv.NR_ALLGEMEINSTROM:
            all_readings = MeterReading.query.filter_by(meter_id=mm.id).order_by(MeterReading.reading_date).all()
            sub_meters = Meter.query.filter_by(property_id=property_id, category_id=mm.category_id, is_main_meter=False).all()
            
            def is_main_reading_date(target_date):
                if not sub_meters: return True
                for sm in sub_meters:
                    sm_rs = MeterReading.query.filter_by(meter_id=sm.id).all()
                    if not sm_rs: continue
                    min_d = min(abs((sr.reading_date - target_date).days) for sr in sm_rs)
                    if min_d > 21: return False
                return True
                
            readings = [r for r in all_readings if is_main_reading_date(r.reading_date)]
            if len(readings) < 2: readings = all_readings
            
            for i in range(1, len(readings)):
                r_s = readings[i-1]
                r_e = readings[i]
                val_s = r_s.value + (getattr(r_s, 'value_nt', 0) or 0)
                val_e = r_e.value + (getattr(r_e, 'value_nt', 0) or 0)
                main_diff = val_e - val_s
                
                sub_diff = 0
                for sm in sub_meters:
                    sm_rs = MeterReading.query.filter_by(meter_id=sm.id).all()
                    if not sm_rs: continue
                    sr_s = min(sm_rs, key=lambda sr: abs((sr.reading_date - r_s.reading_date).days))
                    sr_e = min(sm_rs, key=lambda sr: abs((sr.reading_date - r_e.reading_date).days))
                    s_val_s = sr_s.value + (getattr(sr_s, 'value_nt', 0) or 0)
                    s_val_e = sr_e.value + (getattr(sr_e, 'value_nt', 0) or 0)
                    sub_diff += (s_val_e - s_val_s)
                    
                allgemein = max(0, main_diff - sub_diff)
                if allgemein > 0:
                    period_str = f"{r_s.reading_date.strftime('%d.%m.%Y')} - {r_e.reading_date.strftime('%d.%m.%Y')}"
                    power_history.append({
                        'year': f"{r_s.reading_date.year}/{r_e.reading_date.year}" if r_s.reading_date.year != r_e.reading_date.year else str(r_e.reading_date.year),
                        'value': round(allgemein, 2),
                        'unit': 'kWh',
                        'period': period_str
                    })
        
    active_tenants = Tenant.query.join(Apartment).filter(
        Apartment.property_id == property_id,
        db.or_(Tenant.move_out_date == None, Tenant.move_out_date >= today)
    ).all()
    
    # NK-211 (B4): wer ausgezogen ist, braucht eine Endabrechnung bis zum
    # Auszug. Zwei Jahre nach dem Auszug ist auch die Frist des Zeitraums
    # vorbei, in dem er liegt (§ 556 Abs. 3 BGB: zwölf Monate nach dessen
    # Ende) -- aelterer Bestand zaehlt nicht mehr als Aufgabe.
    ausgezogene = Tenant.query.join(Apartment).filter(
        Apartment.property_id == property_id,
        Tenant.move_out_date < today,
        Tenant.move_out_date >= today - datetime.timedelta(days=730),
    ).order_by(Tenant.id).all()
    # NK-240: offen ist ein Zeitraum, der vorbei ist -- dieselbe Regel wie
    # der Zeitraumvorschlag, nicht „abgerechnet in den letzten 365 Tagen“.
    open_tasks = 0
    for t in active_tenants + ausgezogene:
        if t.gesperrt_bis is not None:
            continue  # NK-269: geloescht bis auf den Anker, nicht abzurechnen (R-DSGVO-02)
        zeitraum = naechster_zeitraum(t)
        if zeitraum and zeitraum['ziel'] <= today:
            open_tasks += 1

    kpis = {
        'reference_year': reference_year,
        'cashflow_ytd': round(cashflow_ytd, 2),
        'total_costs_last_year': round(total_costs_last_year, 2),
        'costs_period': costs_period,
        'costs_history': costs_history,
        'general_power': round(general_power_last, 2),
        'general_power_trend': round(general_power_trend, 1),
        'power_period': power_period,
        'power_history': power_history,
        'general_power_is_interpolated': general_power_is_interpolated,
        'open_tasks': open_tasks
    }
    
    # --- Timeseries Data (grouped into 4 clean buckets) ---
    bucket_units = {'Strom': 'kWh', 'Wärme': 'kWh', 'Wasser': 'm³', 'Sonstige Kosten': '€'}

    def _zaehler_einheit(m):
        # Die Einheit des Zaehlers selbst: im Bereich "Waerme" stehen
        # Gas- (m³) und Waermezaehler (kWh) nebeneinander (Review 0.17.0).
        return m.einheit or einheit_fuer(m.category.name, m.category.betrkv_nr)
    
    # --- Timeseries: costs per year with actual date ranges ---
    cost_timeseries = {}
    for inv in invoices:
        y = inv.start_date.year
        bucket = _map_to_bucket(inv.category.name)
        key = (y, bucket)
        if key not in cost_timeseries:
            cost_timeseries[key] = {'cost': 0, 'start': inv.start_date, 'end': inv.end_date}
        cost_timeseries[key]['cost'] += inv.amount
        if inv.start_date < cost_timeseries[key]['start']:
            cost_timeseries[key]['start'] = inv.start_date
        if inv.end_date and inv.end_date > cost_timeseries[key]['end']:
            cost_timeseries[key]['end'] = inv.end_date
        
    timeseries_data = []
    for (y, bucket), data in cost_timeseries.items():
        period_str = f"{data['start'].strftime('%d.%m.%Y')} - {data['end'].strftime('%d.%m.%Y')}" if data['end'] else str(y)
        timeseries_data.append({
            'year': y,
            'label': f"{y}",
            'period': period_str,
            'category': bucket,
            'cost': round(data['cost'], 2),
            'consumption': 0,
            'unit': bucket_units.get(bucket, '€')
        })
    
    # --- Timeseries: consumption from RAW meter reading pairs ---
    for mm in main_meters:
        bucket = _map_to_bucket(mm.category.name)
        readings = MeterReading.query.filter_by(meter_id=mm.id).order_by(MeterReading.reading_date).all()
        sub_meters_list = Meter.query.filter_by(property_id=property_id, category_id=mm.category_id, is_main_meter=False).all()
        
        for i in range(1, len(readings)):
            r_s = readings[i-1]
            r_e = readings[i]
            val_s = r_s.value + (getattr(r_s, 'value_nt', 0) or 0)
            val_e = r_e.value + (getattr(r_e, 'value_nt', 0) or 0)
            main_diff = val_e - val_s
            # Use total main meter consumption (= entire building)
            net_consumption = max(0, main_diff)
            
            if net_consumption > 0:
                year_label = r_e.reading_date.year
                period_str = f"{r_s.reading_date.strftime('%d.%m.%Y')} - {r_e.reading_date.strftime('%d.%m.%Y')}"
                
                # Try to merge with existing cost entry for the same year/bucket
                found = False
                for entry in timeseries_data:
                    if entry['year'] == year_label and entry['category'] == bucket:
                        entry['consumption'] += round(net_consumption, 2)
                        entry['unit'] = _zaehler_einheit(mm)
                        if period_str not in entry['period']:
                            entry['period'] += ' | ' + period_str
                        found = True
                        break
                
                if not found:
                    timeseries_data.append({
                        'year': year_label,
                        'label': str(year_label),
                        'period': period_str,
                        'category': bucket,
                        'cost': 0,
                        'consumption': round(net_consumption, 2),
                        'unit': _zaehler_einheit(mm)
                    })
    
    # --- Timeseries: consumption from sub-meters for categories WITHOUT a main meter ---
    # (e.g. Gas with only apartment-level meters from the provider)
    main_meter_cat_ids = set(mm.category_id for mm in main_meters)
    all_sub_meters = Meter.query.filter_by(property_id=property_id, is_main_meter=False).all()
    orphan_cats = set()
    for sm in all_sub_meters:
        if sm.category_id not in main_meter_cat_ids:
            orphan_cats.add(sm.category_id)
    
    for cat_id in orphan_cats:
        cat_meters = [m for m in all_sub_meters if m.category_id == cat_id]
        cat = CostCategory.query.get(cat_id)
        if not cat:
            continue
        bucket = _map_to_bucket(cat.name)
        
        for sm in cat_meters:
            readings = MeterReading.query.filter_by(meter_id=sm.id).order_by(MeterReading.reading_date).all()
            for i in range(1, len(readings)):
                r_s = readings[i-1]
                r_e = readings[i]
                val_s = r_s.value + (getattr(r_s, 'value_nt', 0) or 0)
                val_e = r_e.value + (getattr(r_e, 'value_nt', 0) or 0)
                consumption = max(0, val_e - val_s)
                
                if consumption > 0:
                    year_label = r_e.reading_date.year
                    period_str = f"{r_s.reading_date.strftime('%d.%m.%Y')} - {r_e.reading_date.strftime('%d.%m.%Y')}"
                    
                    found = False
                    for entry in timeseries_data:
                        if entry['year'] == year_label and entry['category'] == bucket:
                            entry['consumption'] += round(consumption, 2)
                            entry['unit'] = _zaehler_einheit(sm)
                            if period_str not in entry['period']:
                                entry['period'] += ' | ' + period_str
                            found = True
                            break
                    
                    if not found:
                        timeseries_data.append({
                            'year': year_label,
                            'label': str(year_label),
                            'period': period_str,
                            'category': bucket,
                            'cost': 0,
                            'consumption': round(consumption, 2),
                            'unit': _zaehler_einheit(sm)
                        })
        
    timeseries_data.sort(key=lambda x: (x['year'], x['category']))
    
    # --- Apartment Comparison: RAW reading differences ---
    apartment_comparison = []
    apartments = Apartment.query.filter_by(property_id=property_id).all()
    
    for apt in apartments:
        sub_meters = Meter.query.filter_by(apartment_id=apt.id, is_main_meter=False).all()
        for sm in sub_meters:
            bucket = _map_to_bucket(sm.category.name)
            sm_readings = MeterReading.query.filter_by(meter_id=sm.id).order_by(MeterReading.reading_date).all()
            
            if len(sm_readings) >= 2:
                r_last = sm_readings[-1]
                r_prev = sm_readings[-2]
                val_last = r_last.value + (getattr(r_last, 'value_nt', 0) or 0)
                val_prev = r_prev.value + (getattr(r_prev, 'value_nt', 0) or 0)
                cons = val_last - val_prev
                
                if cons > 0:
                    period_str = f"{r_prev.reading_date.strftime('%d.%m.%y')} - {r_last.reading_date.strftime('%d.%m.%y')}"
                    apartment_comparison.append({
                        'apartment': apt.name,
                        'category': bucket,
                        'consumption': round(cons, 2),
                        'unit': _zaehler_einheit(sm),
                        'period': period_str,
                        'year': r_last.reading_date.year
                    })

    # --- Cashflow with actual vs. forecast ---
    cashflow_dict = {}
    for inv in invoices:
        zufluss_date = _zufluss_datum(inv)
        y = str(zufluss_date.year)
        is_past = zufluss_date <= today
        if y not in cashflow_dict:
            cashflow_dict[y] = {'in_actual': 0, 'in_forecast': 0, 'out_actual': 0, 'out_forecast': 0}
        if is_past:
            cashflow_dict[y]['out_actual'] += inv.amount
        else:
            cashflow_dict[y]['out_forecast'] += inv.amount
        
    for p in payments:
        if p.type == 'Kaution': continue
        y = str(p.payment_date.year)
        is_past = p.payment_date <= today
        if y not in cashflow_dict:
            cashflow_dict[y] = {'in_actual': 0, 'in_forecast': 0, 'out_actual': 0, 'out_forecast': 0}
        if is_past:
            cashflow_dict[y]['in_actual'] += p.amount
        else:
            cashflow_dict[y]['in_forecast'] += p.amount
        
    cashflow = [{'year': y, **data} for y, data in cashflow_dict.items()]
    cashflow.sort(key=lambda x: x['year'])

    return jsonify({
        'kpis': kpis,
        'timeseries_data': timeseries_data,
        'apartment_comparison': apartment_comparison,
        'cashflow': cashflow
    })

@app.route('/api/analytics/apartment/<int:apartment_id>', methods=['GET'])
def analytics_apartment(apartment_id):
    
    sub_meters = Meter.query.filter_by(apartment_id=apartment_id, is_main_meter=False).all()
    years = set(str(r.reading_date.year) for m in sub_meters for r in m.readings)
    
    own_consumption = []
    for m in sub_meters:
        cat_name = m.category.name
        readings = sorted(m.readings, key=lambda r: r.reading_date)
        for i in range(1, len(readings)):
            prev = readings[i - 1]
            curr = readings[i]
            
            prev_total = prev.value + (prev.value_nt or 0)
            curr_total = curr.value + (curr.value_nt or 0)
            diff = max(0, curr_total - prev_total)
            
            if diff > 0:
                period_str = f"{prev.reading_date.strftime('%d.%m.%Y')} - {curr.reading_date.strftime('%d.%m.%Y')}"
                own_consumption.append({
                    'period': period_str,
                    'category': cat_name,
                    'value': round(diff, 2),
                    'unit': _einheit_am_zaehler(m)
                })
    tenants = Tenant.query.filter_by(apartment_id=apartment_id).all()
    tenant_ids = [t.id for t in tenants]
    
    latest_report = TenantBillingReport.query.filter(TenantBillingReport.tenant_id.in_(tenant_ids)).order_by(TenantBillingReport.end_date.desc()).first()
    
    cost_distribution = {'Energie': 0, 'Wasser & Abwasser': 0, 'Betriebskosten': 0}
    if latest_report:
        from nebenkostenfix.billing_engine import BillingEngine
        engine = BillingEngine(latest_report.tenant_id, latest_report.start_date, latest_report.end_date)
        try:
            bill_data = engine.calculate_bill()
        except BillingDataError:
            # Die Auswertung ist Beiwerk. Fehlen die Flaechendaten, bleibt die
            # Kostenverteilung leer statt die ganze Seite zu killen (NK-027).
            bill_data = None
        for item in (bill_data['line_items'] if bill_data else []):
            group = _map_category(item['category'])
            cost_distribution[group] += item['tenant_cost']
            
    wohnung = db.session.get(Apartment, apartment_id)
    return jsonify({
        'own_consumption': own_consumption,
        'cost_distribution': cost_distribution,
        'mehrjahresblick': _mehrjahresblick(wohnung) if wohnung else [],
    })


def _mehrjahresblick(wohnung):
    """NK-263: Euro je m² je Kostenart und Vorauszahlungen über die Jahre.

    Aus dem Ergebnis, auf dem jede Abrechnung steht (``_bericht_ergebnis``),
    mit der Fläche ihres Schnappschusses -- eine spätere Änderung der
    Wohnfläche schreibt die alten Jahre nicht um.
    """
    from nebenkostenfix import mehrjahresblick
    from nebenkostenfix.zeitraumvorschlag import jahresbeginn

    berichte = (TenantBillingReport.query.join(Tenant)
                .filter(Tenant.apartment_id == wohnung.id).all())
    # Eine Nachberechnung ist kein weiteres Jahr und keine zweite Abrechnung
    # derselben Tage: Sie fuegt ihrem Original nur hinzu, was sie neu
    # berechnet, abzueglich dessen, was das Original dafuer schon hatte --
    # und die Zahlungen, die erst sie angerechnet hat.
    berichte.sort(key=lambda r: r.art != 'abrechnung')
    abrechnungen = {}
    for report in berichte:
        try:
            ergebnis, version = _bericht_ergebnis(report)
        except BillingDataError:
            continue  # Altbestand, der sich heute nicht mehr rechnen lässt
        kosten = [(z['category'], z['tenant_cost']) for z in ergebnis.get('line_items', [])]
        nach = ergebnis.get('nachberechnung')
        if report.art == 'nachberechnung':
            original = abrechnungen.get(report.ursprung_id)
            if original is None or not nach:
                continue
            original[3].extend(kosten)
            original[3].extend((p['category'], -Decimal(str(p['tenant_cost'])))
                               for p in nach.get('bisher_posten') or ())
            original[4] = (Decimal(str(original[4] or 0))
                           + Decimal(str(ergebnis.get('prepaid_amount') or 0)))
            continue
        qm = ((version.eingangsdaten or {}).get('wohnung', {}).get('qm')
              if version is not None else wohnung.sqm)
        abrechnungen[report.id] = [report.start_date, report.end_date, qm, kosten,
                                   ergebnis.get('prepaid_amount')]
    monat, tag, _ = jahresbeginn(wohnung.property)
    return mehrjahresblick.verlauf([tuple(a) for a in abrechnungen.values()], monat, tag)

@app.route('/api/analytics/data-quality/<int:property_id>', methods=['GET'])
def analytics_data_quality(property_id):
    """Data quality dashboard: meter freshness + missing sub-meter warnings."""
    from datetime import date as date_type

    today = date_type.today()

    # --- 1. Meter freshness ---
    meters = Meter.query.filter_by(property_id=property_id).all()
    meter_data = []
    for m in meters:
        last_reading = (MeterReading.query
                        .filter_by(meter_id=m.id)
                        .order_by(MeterReading.reading_date.desc())
                        .first())

        reading_count = MeterReading.query.filter_by(meter_id=m.id).count()

        if last_reading:
            days_since = (today - last_reading.reading_date).days
            last_date = last_reading.reading_date.isoformat()
            if days_since < 90:
                status = 'green'
            elif days_since < 180:
                status = 'yellow'
            else:
                status = 'red'
        else:
            days_since = None
            last_date = None
            status = 'none'

        apt_name = None
        if m.apartment_id:
            apt = Apartment.query.get(m.apartment_id)
            if apt:
                apt_name = apt.name

        meter_data.append({
            'meter_id': m.id,
            'meter_number': m.meter_number,
            'category_name': m.category.name,
            'is_main_meter': m.is_main_meter,
            'apartment_name': apt_name,
            'last_reading_date': last_date,
            'days_since_reading': days_since,
            'status': status,
            'reading_count': reading_count,
        })

    # --- 2. Missing sub-meter warnings ---
    warnings = []
    standards = abweichende_standards()
    apartments = Apartment.query.filter_by(property_id=property_id, is_active=True).all()

    for apt in apartments:
        active_tenants = Tenant.query.filter(
            Tenant.apartment_id == apt.id,
            Tenant.move_out_date.is_(None)
        ).all()

        for tenant in active_tenants:
            for category_id, billing_type in wirksames_profil(tenant, standards).items():
                if billing_type not in ('direkt', 'nur_allgemein'):
                    continue

                cat = CostCategory.query.get(category_id)
                if not cat:
                    continue
                # NK-105 (D-63): requires_meter heisst nur "Pflicht", nicht
                # "erlaubt". Geprueft wird jede Kostenart, an der ein Zaehler
                # haengt; ohne Zaehler und ohne Pflicht bleibt es beim
                # bisherigen stillen Ueberspringen.
                zaehler_dazu = Meter.query.filter_by(
                    category_id=cat.id, property_id=property_id
                ).count() > 0
                if not cat.requires_meter and not zaehler_dazu:
                    continue

                sub_meter = Meter.query.filter_by(
                    category_id=cat.id,
                    apartment_id=apt.id,
                    is_main_meter=False,
                    property_id=property_id
                ).first()

                if billing_type == 'direkt' and not sub_meter:
                    warnings.append({
                        'type': 'missing_submeter',
                        'severity': 'error',
                        'apartment_name': apt.name,
                        'tenant_name': tenant.name,
                        'category_name': cat.name,
                        'message': (
                            f"Wohnung {apt.name} rechnet {cat.name} nach Verbrauch ab, "
                            f"es ist jedoch kein Unterzähler zugewiesen!"
                        ),
                    })

                # Main meter is only needed for nur_allgemein billing
                # (shared consumption must be distributed).
                # For direkt billing, each apartment has its own meter/invoice
                # from the provider, so no main meter is required.
                if billing_type == 'nur_allgemein':
                    main_meter = Meter.query.filter_by(
                        category_id=cat.id,
                        is_main_meter=True,
                        property_id=property_id
                    ).first()

                    if not main_meter:
                        warnings.append({
                            'type': 'missing_main_meter',
                            'severity': 'error',
                            'apartment_name': apt.name,
                            'tenant_name': tenant.name,
                            'category_name': cat.name,
                            'message': (
                                f"Für Kategorie {cat.name} ist kein Hauptzähler vorhanden, "
                                f"aber {apt.name} rechnet nach Allgemeinverbrauch ab!"
                            ),
                        })

    return jsonify({
        'meters': meter_data,
        'warnings': warnings,
    })


@app.route('/api/analytics/beispiel-immobilie', methods=['POST'])
def beispielimmobilie_route():
    """Legt die Beispielimmobilie an (NK-141); zweiter Aufruf wird gemeldet.

    NK-159: danach setzt dieselbe Route Annas Abrechnung des Vorjahres fest
    -- über ``finalize_bill``, den Weg jeder anderen Abrechnung, damit das
    Beispiel zeigt, was die Anwendung wirklich erzeugt.
    """
    try:
        bericht = beispielimmobilie.anlegen()
    except beispielimmobilie.BeispielExistiert as exc:
        return jsonify({
            'error': 'Die Beispielimmobilie existiert bereits.',
            'property_id': exc.property_id,
        }), 409
    auftrag = bericht.pop('abrechnung_auftrag')
    bericht['abrechnung'] = False
    with app.test_request_context('/api/billing/finalize', method='POST',
                                  json={**auftrag, 'detailed': True}):
        antwort = finalize_bill()
    status = antwort[1] if isinstance(antwort, tuple) else antwort.status_code
    if status == 201:
        bericht['abrechnung'] = True
    else:
        protokoll.warning('Beispielabrechnung nicht festgesetzt: %s', status)
    return jsonify(bericht), 201


@app.route('/api/analytics/beispiel-immobilie', methods=['DELETE'])
def beispielimmobilie_entfernen():
    """„Beispiel löschen“ (NK-159): alles, was zum Beispielhaus gehört."""
    return jsonify(beispielimmobilie.entfernen()), 200


@app.route('/api/invoices/zeitleiste', methods=['GET'])
def zeitleiste_route():
    """Die Rechnungen nach Ausstellungsdatum (NK-144, D-57): Jahre und
    Monate absteigend, Altbestand ohne Rechnungsdatum in einer eigenen
    Gruppe am Ende.

    Die Filter der Rechnungsliste gelten hier mit (``property_id``,
    ``jahr``, ``kategorie``, ``suche``) -- sonst zeigte die Zeitleiste
    Rechnungen einer Immobilie, die oben gar nicht gewaehlt ist."""
    return jsonify(zeitleiste.erstellen(
        property_id=request.args.get('property_id', type=int),
        jahr=request.args.get('jahr') or None,
        kategorie=request.args.get('kategorie') or None,
        suche=(request.args.get('suche') or '').strip() or None,
    )), 200


if __name__ == '__main__':
    # Nur der Entwicklungsweg `python app.py`; ausgeliefert wird ueber
    # gunicorn (Docker) bzw. waitress (Windows). Standard ist die eigene
    # Maschine, das Netz nur auf ausdruecklichen Wunsch (NK-146).
    port = int(os.environ.get('FLASK_PORT', 6060))
    app.run(host=os.environ.get('FLASK_HOST', '127.0.0.1'), port=port)
