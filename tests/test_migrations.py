"""Schemawanderungen (NK-024).

Die Karte hat vier Zusagen, und jede steht hier als Test:

1. ``migrations/`` mit Alembic, Basisrevision entspricht ``models.py``.
2. Eine bestehende Datenbank wird gestempelt, nicht angetastet.
3. Der Autostart wandert beim Hochfahren.
4. ``db.create_all()`` ist aus ``app.py`` raus.

Die ersten drei laufen in Unterprozessen. Der Grund: ``schema_aktualisieren()``
haengt am Import von ``app``, und ``DATABASE_URL`` wird beim Import gelesen.
Im laufenden pytest-Prozess ist ``app`` laengst importiert und zeigt auf die
Testdatenbank aus ``conftest.py``. Ein frischer Prozess je Fall ist der
einzige Weg, den echten Startvorgang gegen eine eigene Datei zu sehen.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]

BASISREVISION = "63738d5329b4"
# Der Kopf der Kette, also der Stand, auf dem eine Datenbank nach dem Start
# steht. Er wandert mit jeder neuen Revision; die Basis nie (NK-095).
# NK-058: ``d4e6f8a90b12`` fuehrt ``rechnungsdatum`` an der Rechnung ein
# (R-DOC-01 Punkt 8: Datum in der Belegliste).
# NK-061: ``b8f2c61a4e07`` legt die Versionstabelle finalisierter
# Abrechnungen an (R-DOC-02: Schnappschuss, Software- und Regelstand).
# NK-064: ``e9d3c72b5f81`` legt die Vorlagentabelle des Anschreibens an
# (je Objekt, ohne Backfill -- der Vorgabetext lebt als Konstante).
# NK-153: ``c7d8e9f0a1b2`` fuegt ``tenants.gesperrt_bis`` hinzu (D-89).
# NK-188: ``a4d7e1c9b3f5`` fuegt ``properties.abrechnungsjahr_beginn`` hinzu (D-114).
# F-137: ``e3c5a7f9b1d2`` fuegt ``cost_invoices.grundpreis`` hinzu.
# NK-217: ``670627ef0699`` fuegt ``tenant_billing_reports.regelstand_geprueft`` hinzu.
# NK-264: ``b4d8e2a61f37`` fuegt ``tenants.anrede`` und ``vermieterdaten.art`` hinzu.
# NK-258: ``c7e1f94a2b05`` fuegt ``meters.ersetzt_id``, ``geeicht_bis`` und ``ort`` hinzu.
# NK-261: ``d9a3f2c6e1b4`` legt die Tabelle ``vorauszahlung_soll`` an (R-VZ-02).
# NK-268: ``a8c4e2f61d93`` fuegt ``cost_invoices.art_35a`` und ``lohnanteil`` hinzu (R-35A-01).
# ``b4e7c1d92a58`` benennt Kostenart Nr. 11 in „Allgemeinstrom“ um (nur Daten).
# Phase 49: ``f7c2e9a4b6d1`` legt die Tabelle ``kaltmiete_soll`` an (Kaltmiete + Mieterhöhung).
# Re-Review: ``d5c9f3b7e2a8`` setzt die Katalog-Werte der Verteilung auf die
# echten Kodes (PER_SQM -> qm, METER_READING -> direkt/qm, nur Daten).
# Phase 55: ``e8b4a7c25f91`` fuegt ``meters.einheit`` hinzu und schreibt die
# bisher abgeleitete Einheit je Zaehler fest (Nullwechsel fuer den Bestand).
# Phase 58: ``f2a6c8b4d013`` fuegt ``tenants.anschrift``,
# ``tenants.zustellanschrift`` und ``vermieterdaten.anschrift`` hinzu (Issue #35).
# ``db48fb4e8716`` legt die Tabelle ``api_schluessel`` an (Zugriffsschluessel).
# #52: ``fc8938938dce`` legt ``geraete``, ``geraete_ersetzt`` und
# ``geraete_codes`` an (angemeldet bleiben in der Desktop-App).
# Danach Prozentumlage und ausdrückliche Bestätigung zu § 2 HeizkostenV
# (``a6d8f1c3b902``, ``c2e7b9a41d06``).
# ``c5e2a8f4d6b1`` fuegt ``cost_invoices.menge_kwh`` hinzu (Menge laut Beleg,
# nur zur Pruefung der Zaehlereinheit); folgt auf ``c2e7b9a41d06``.
# ``d4b7e2a9c013`` laesst CO2-Angaben auch an direkt einer Wohnung
# zugeordneten Heizrechnungen zu (Gasetagenheizung); folgt auf ``c5e2a8f4d6b1``.
# ``e6f1a3b8c924`` fuegt ``meters.fernablesbar`` hinzu (ja/nein/unbekannt,
# R-HK-05); folgt auf ``d4b7e2a9c013``.
# ``f2c8a1d7b350`` fuegt ``co2_erstattungsantraege`` und
# ``apartments.heizung_gmodg`` hinzu (§ 6 Abs. 2, § 5a CO2KostAufG).
# ``a3e9d7c1f480`` fuegt ``tenant_billing_reports.art`` und ``ursprung_id``
# hinzu (Nachberechnung zu einer Abrechnung unter Vorbehalt); folgt auf
# ``f2c8a1d7b350``.
# ``c8f3b6a2e915`` erlaubt im Kostenprofil die Umlage nach Wohneinheiten
# (``einheit``); folgt auf ``a3e9d7c1f480``.
#
# ``e4a7c1d9b352`` macht ``cost_categories.allocation_method`` zum
# Standard-Umlageschlüssel und setzt den Bestand auf ``qm``; folgt auf
# ``c8f3b6a2e915``.
KOPFREVISION = "e4a7c1d9b352"


def _umgebung(dbdatei: Path, tmp_path: Path) -> dict:
    """Umgebung eines Unterprozesses: eigene Datenbank, eigene Verzeichnisse."""
    umgebung = dict(os.environ)
    umgebung.update(
        {
            "DATABASE_URL": f"sqlite:///{dbdatei}",
            # NK-081: die Sicherung vor der Wanderung landet im Datenordner
            # -- je Test ein eigener, nicht der gemeinsame aus conftest.
            "DATA_DIR": str(tmp_path),
            "NAS_MOUNT_PATH": str(tmp_path / "nas"),
            "LOCAL_PDF_PATH": str(tmp_path / "pdf"),
            "LOCAL_TEMP_PATH": str(tmp_path / "temp"),
            "SECRET_KEY": "nkfix-pytest-secret-key-nur-fuer-tests",
        }
    )
    umgebung.pop("ENABLE_DEBUG_RESET", None)
    return umgebung


def _lauf(code: str, dbdatei: Path, tmp_path: Path) -> dict:
    """Fuehrt ``code`` in einem eigenen Python gegen ``dbdatei`` aus."""
    ergebnis = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(WURZEL),
        env=_umgebung(dbdatei, tmp_path),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert ergebnis.returncode == 0, (
        f"Unterprozess brach ab:\n{ergebnis.stdout}\n{ergebnis.stderr}"
    )
    return json.loads(ergebnis.stdout.strip().splitlines()[-1])


# Startet die Anwendung wie gunicorn es tut und meldet, was danach dasteht.
CODE_START = """
import json
from sqlalchemy import inspect, text
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    tabellen = sorted(inspect(db.engine).get_table_names())
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    haeuser = [z[0] for z in db.session.execute(text("SELECT name FROM properties")).all()]
    kategorien = db.session.execute(text("SELECT COUNT(*) FROM cost_categories")).scalar()
    doppelte = db.session.execute(text(
        "SELECT COUNT(*) FROM (SELECT name FROM cost_categories"
        " GROUP BY name HAVING COUNT(*) > 1)"
    )).scalar()

print(json.dumps({"tabellen": tabellen, "stand": stand, "haeuser": haeuser,
                  "kategorien": kategorien, "doppelte_kategorien": doppelte}))
"""

# Baut eine Datenbank aus der Zeit vor Alembic: alle Tabellen, echte Zeile
# drin, keine alembic_version.
#
# Das Schema kommt aus der Basisrevision, nicht aus models.py (geaendert in
# NK-044). models.py ist inzwischen weitergezogen: es aus models.py
# aufzubauen gaebe einer angeblich alten Instanz Spalten, die es damals noch
# gar nicht gab -- und die Wanderung, die eine davon anlegt, liefe in
# "duplicate column name". Der Umweg ueber upgrade() und downgrade() bleibt
# richtig, auch wenn morgen die sechste Revision dazukommt.
CODE_ALTBESTAND = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="63738d5329b4")
    db.session.execute(text(
        "INSERT INTO properties (name, is_standalone) VALUES ('Musterhaus', 0)"))
    # Und den Stempel wieder weg: eine Instanz aus der Zeit vor Alembic hat
    # keine alembic_version, genau darum geht es im Test.
    db.session.execute(text("DROP TABLE alembic_version"))
    db.session.commit()

print(json.dumps({"angelegt": True}))
"""

# Vergleicht das gewanderte Schema mit models.py.
CODE_ABGLEICH = """
import json
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    with db.engine.connect() as verbindung:
        unterschiede = compare_metadata(
            MigrationContext.configure(verbindung), db.metadata
        )

print(json.dumps({"unterschiede": [repr(u) for u in unterschiede]}))
"""


def test_leere_datenbank_wird_von_der_wanderung_aufgebaut(tmp_path):
    """Erster Start beim Betreiber: nichts da, danach alles da."""
    datei = tmp_path / "neu.db"
    assert not datei.exists()

    stand = _lauf(CODE_START, datei, tmp_path)

    assert "alembic_version" in stand["tabellen"]
    assert stand["stand"] == KOPFREVISION
    # Stichproben aus allen Ecken des Schemas, nicht nur die erste Tabelle.
    for tabelle in ("users", "properties", "apartments", "tenants",
                    "cost_invoices", "meter_readings", "payments"):
        assert tabelle in stand["tabellen"], tabelle
    # seed_database() laeuft danach weiter wie bisher.
    assert stand["kategorien"] > 0


def test_bestehende_datenbank_wird_nur_gestempelt(tmp_path):
    """Kriterium 2 der Karte, der Fall, auf den es ankommt.

    Eine Instanz, die seit Monaten laeuft, hat alle Tabellen und keine
    alembic_version. Wuerde der Autostart hier die Basisrevision ausfuehren,
    liefe er in "table already exists" und die Instanz kaeme nicht mehr hoch.
    Wuerde er die Datenbank neu aufbauen, waere die Abrechnung des Betreibers
    weg. Richtig ist: stempeln und die Finger von den Daten lassen.
    """
    datei = tmp_path / "altbestand.db"
    _lauf(CODE_ALTBESTAND, datei, tmp_path)
    groesse_vorher = datei.stat().st_size

    stand = _lauf(CODE_START, datei, tmp_path)

    assert stand["stand"] == KOPFREVISION
    assert stand["haeuser"] == ["Musterhaus"]
    assert groesse_vorher > 0


def test_vor_der_wanderung_wird_gesichert(tmp_path):
    """NK-081: ein Update bringt neue Revisionen, der Start baut um -- vorher
    liegt der alte Stand als Sicherung in der Liste. Eine neue Datenbank
    und ein zweiter Start ohne neue Revision sichern nichts."""
    datei = tmp_path / "vor-update.db"
    _lauf(CODE_ALTBESTAND, datei, tmp_path)
    sicherungen = tmp_path / "backups"
    assert not list(sicherungen.glob("sicherung-vor-update-*"))

    _lauf(CODE_START, datei, tmp_path)
    archive = sorted(sicherungen.glob("sicherung-vor-update-*.nkfix"))
    assert len(archive) == 1

    from nebenkostenfix import backup
    manifest = backup.manifest_lesen(archive[0])
    assert manifest["alembic_revision"] == "63738d5329b4"

    _lauf(CODE_START, datei, tmp_path)
    assert len(list(sicherungen.glob("sicherung-vor-update-*"))) == 1


CODE_EINSPIELEN_ALT = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import Tenant, db

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="63738d5329b4")
    db.session.execute(text(
        "INSERT INTO properties (name, is_standalone) VALUES ('Musterhaus', 0)"))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text(
        "INSERT INTO properties (name, is_standalone) VALUES ('Nach dem Update', 0)"))
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    Tenant.query.all()   # braucht Spalten, die es in der Basisrevision nicht gibt
    haeuser = [z[0] for z in db.session.execute(text("SELECT name FROM properties")).all()]
print(json.dumps({"stand": stand, "haeuser": haeuser, "bericht": bericht}))
"""


def test_einspielen_einer_alten_sicherung_wandert_das_schema(tmp_path):
    """NK-165 (F-86): ein Archiv auf der Basisrevision -- etwa die Sicherung
    vor einem Update -- laesst die laufende Anwendung nicht auf dem alten
    Schema zurueck."""
    ergebnis = _lauf(CODE_EINSPIELEN_ALT, tmp_path / "alt.db", tmp_path)
    assert ergebnis["bericht"]["alembic_revision"] == "63738d5329b4"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["haeuser"] == ["Musterhaus"]


def test_zweiter_start_wandert_nicht_noch_einmal(tmp_path):
    """Jeder Neustart laeuft durch dieselbe Funktion, auch der hundertste."""
    datei = tmp_path / "wiederholt.db"
    erster = _lauf(CODE_START, datei, tmp_path)
    zweiter = _lauf(CODE_START, datei, tmp_path)

    assert erster["stand"] == zweiter["stand"] == KOPFREVISION
    assert erster["tabellen"] == zweiter["tabellen"]
    # seed_database() legt die Kategorien nicht ein zweites Mal an.
    assert erster["kategorien"] == zweiter["kategorien"]


def test_zwei_starts_gleichzeitig_bauen_die_datenbank_nur_einmal(tmp_path):
    """gunicorn startet mit mehreren Arbeitern, alle importieren app.py.

    Ohne Sperre wandern sie gleichzeitig (auf SQLite "database is locked" oder
    schlimmer) und saeen gleichzeitig: seed_database() liest erst und schreibt
    dann, cost_categories.name hat keine Eindeutigkeit. Mit vier Arbeitern
    standen dort neun Kategorien statt acht. Hier zwei Prozesse ohne Vorsprung.

    Seit NK-044 sind es siebzehn: die Nummern aus § 2 BetrKV.
    """
    datei = tmp_path / "gleichzeitig.db"
    umgebung = _umgebung(datei, tmp_path)

    # Ausgaben in Dateien, nicht in Pipes: nacheinander gelesen, stand der
    # zweite Prozess mit der Sperre am vollen Puffer (Windows: 4 KB, das Log
    # der Wanderung ist laenger), der erste wartete auf die Sperre.
    dateien = [(tmp_path / f"start{n}.out", tmp_path / f"start{n}.err") for n in range(2)]
    prozesse = []
    try:
        for aus, fehler in dateien:
            with open(aus, "wb") as a, open(fehler, "wb") as f:
                prozesse.append(subprocess.Popen(
                    [sys.executable, "-c", CODE_START],
                    cwd=str(WURZEL),
                    env=umgebung,
                    stdout=a,
                    stderr=f,
                ))
        for prozess in prozesse:
            prozess.wait(timeout=180)
    finally:
        for prozess in prozesse:
            if prozess.poll() is None:
                prozess.kill()
    ausgaben = [(aus.read_text(errors="replace"), fehler.read_text(errors="replace"))
                for aus, fehler in dateien]

    for prozess, (aus, fehler) in zip(prozesse, ausgaben):
        assert prozess.returncode == 0, f"{aus}\n{fehler}"

    letzter = json.loads(ausgaben[-1][0].strip().splitlines()[-1])
    assert letzter["stand"] == KOPFREVISION
    # 17 Nummern, die Nr. 3 zweimal (NK-117, D-72).
    assert letzter["kategorien"] == 18
    assert letzter["doppelte_kategorien"] == 0


def test_basisrevision_deckt_models_py_ab(tmp_path):
    """Abstandswaechter: gewandertes Schema gegen models.py.

    conftest.py baut die Testdatenbank aus Geschwindigkeitsgruenden weiter mit
    db.create_all(). Das ist nur dann kein Risiko, wenn beide Wege dieselben
    Tabellen ergeben. Genau das wird hier gemessen, und der Test faellt auch
    dann um, wenn jemand spaeter models.py aendert und die Wanderung vergisst.
    """
    datei = tmp_path / "abgleich.db"
    ergebnis = _lauf(CODE_ABGLEICH, datei, tmp_path)

    # alembic_version steht in keiner models.py und taucht als "zuviel" auf.
    unterschiede = [u for u in ergebnis["unterschiede"] if "alembic_version" not in u]
    assert unterschiede == [], "Schema und models.py laufen auseinander"


def test_app_py_legt_keine_tabellen_mehr_blind_an():
    """Kriterium 4: kein create_all() mehr in app.py.

    Gesucht wird der Aufruf im Syntaxbaum, nicht die Zeichenkette: der
    Kommentar, der erklaert warum das Ding raus ist, darf stehenbleiben.
    """
    baum = ast.parse((WURZEL / "app.py").read_text(encoding="utf-8"))
    aufrufe = [
        knoten
        for knoten in ast.walk(baum)
        if isinstance(knoten, ast.Call)
        and isinstance(knoten.func, ast.Attribute)
        and knoten.func.attr == "create_all"
    ]
    assert aufrufe == [], f"create_all() in app.py, Zeile {[k.lineno for k in aufrufe]}"


# Der Import wandert bereits auf den Kopf und seedt die Katalog-Kategorien
# (jetzt mit den echten Kodes). Zurück auf die Phase-49-Revision, dort den
# Altbestand einer 0.15.0-Instanz nachlegen und weiterwandern -- genau der
# Upgrade-Weg, den eine bestehende Installation beim nächsten Start nimmt.
CODE_VERTEILUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade as zurueck, upgrade as wandere
import app as anwendung
from nebenkostenfix.models import db
from nebenkostenfix.abrechnungsart import GUELTIG

with anwendung.app.app_context():
    zurueck(revision="f7c2e9a4b6d1")
    for name, wert, zaehler, nr in [
        ('Katalogart', 'PER_SQM', 0, 1),
        ('Wasseralternative', 'METER_READING', 1, 2),
        ('Entwaesserungsalternative', 'METER_READING', 0, 3),
        ('Eigenart', 'qm', 0, 17),
        ('Fremdart', 'PER_ACTIVE_HEAD', 0, 16),
    ]:
        db.session.execute(text(
            "INSERT INTO cost_categories (name, allocation_method, requires_meter, betrkv_nr) "
            "VALUES (:n, :w, :z, :b)"), {"n": name, "w": wert, "z": zaehler, "b": nr})
    db.session.commit()
    # Nur bis zu dieser Wanderung: ``e4a7c1d9b352`` setzt später alles auf qm.
    wandere(revision="d5c9f3b7e2a8")
    zeilen = dict(db.session.execute(
        text("SELECT name, allocation_method FROM cost_categories")).all())
    katalog = {n: zeilen.pop(n)
               for n in ('Katalogart', 'Wasseralternative',
                         'Entwaesserungsalternative', 'Eigenart', 'Fremdart')}
    print(json.dumps({
        "katalog": katalog,
        "seed_zeilen": len(zeilen),
        # Im ganzen Bestand bleibt kein Katalog-Fremdwert übrig.
        "fremde": {n: w for n, w in zeilen.items() if w not in GUELTIG},
    }))
"""


def test_die_verteilungswanderung_setzt_die_katalogwerte_auf_die_kodes(tmp_path):
    """Re-Review: der Seed schrieb seit je ``PER_SQM``/``METER_READING`` --
    Werte, die keine der fuenf Abrechnungsarten kennt. Ein Upgrade von
    0.15.0 auf die neue Version setzt sie auf die echten Kodes, ohne einen
    fremden Bestandswert anzutasten."""
    stand = _lauf(CODE_VERTEILUNG, tmp_path / "verteilung.db", tmp_path)

    assert stand["katalog"] == {
        # PER_SQM -> qm
        'Katalogart': 'qm',
        # METER_READING mit eigenem Zaehler -> direkt
        'Wasseralternative': 'direkt',
        # METER_READING ohne Zaehler -> qm (wie bisher gerechnet)
        'Entwaesserungsalternative': 'qm',
        # eigene Werte bleiben, wie sie sind
        'Eigenart': 'qm',
        'Fremdart': 'PER_ACTIVE_HEAD',
    }
    assert stand["seed_zeilen"] == 18
    assert stand["fremde"] == {}


def test_die_basisrevision_wird_nicht_veraendert():
    """Die Datei der Basisrevision hat keine Vorgaengerin und behaelt ihre Nummer.

    Wer die Nummer aendert, macht jede gestempelte Datenbank beim Betreiber
    unlesbar fuer Alembic. app.BASISREVISION und die Datei muessen deshalb
    zusammenpassen.
    """
    treffer = sorted((WURZEL / "migrations" / "versions").glob("*.py"))
    basis = [d for d in treffer if d.name.startswith(BASISREVISION)]
    assert len(basis) == 1, f"Basisrevision {BASISREVISION} nicht gefunden"

    quelle = basis[0].read_text(encoding="utf-8")
    assert f"revision = '{BASISREVISION}'" in quelle
    assert "down_revision = None" in quelle

    import app as anwendung

    assert anwendung.BASISREVISION == BASISREVISION


def test_die_kette_hat_genau_einen_kopf():
    """Kein Ast in der Wanderungskette, und KOPFREVISION zeigt darauf.

    Zwei Revisionen mit derselben ``down_revision`` sind ein Ast. Alembic
    weigert sich dann zu wandern ("Multiple head revisions are present"), und
    zwar erst beim Hochfahren beim Betreiber. Hier faellt es beim Testlauf auf.
    """
    verzeichnis = WURZEL / "migrations" / "versions"
    revisionen = {}
    for datei in sorted(verzeichnis.glob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        baum = ast.parse(quelle)
        werte = {}
        for knoten in baum.body:
            if isinstance(knoten, ast.Assign) and len(knoten.targets) == 1:
                ziel = knoten.targets[0]
                if isinstance(ziel, ast.Name) and ziel.id in ("revision", "down_revision"):
                    werte[ziel.id] = ast.literal_eval(knoten.value)
        if "revision" in werte:
            revisionen[werte["revision"]] = werte.get("down_revision")

    vorgaenger = {v for v in revisionen.values() if v is not None}
    koepfe = sorted(set(revisionen) - vorgaenger)
    assert koepfe == [KOPFREVISION], f"Koepfe: {koepfe}"

    wurzeln = sorted(r for r, d in revisionen.items() if d is None)
    assert wurzeln == [BASISREVISION], f"Wurzeln: {wurzeln}"


def test_die_neue_revision_setzt_das_unique(tmp_path):
    """Nach dem Start traegt cost_categories.name eine eindeutige Bedingung.

    Gemessen wird an der Datenbank, nicht an models.py: eine Zusage im Modell,
    die im Schema fehlt, ist genau der Fall, den NK-095 schliessen soll.
    """
    datei = tmp_path / "unique.db"
    _lauf(CODE_START, datei, tmp_path)

    import sqlite3

    verbindung = sqlite3.connect(datei)
    try:
        indizes = verbindung.execute(
            "PRAGMA index_list('cost_categories')").fetchall()
        eindeutige_spalten = set()
        for zeile in indizes:
            name, eindeutig = zeile[1], zeile[2]
            if eindeutig:
                eindeutige_spalten.update(
                    s[2] for s in verbindung.execute(
                        f"PRAGMA index_info('{name}')").fetchall()
                )
        assert "name" in eindeutige_spalten, f"Indizes: {indizes}"

        # Und die Bedingung greift auch wirklich.
        import pytest as _pytest
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "INSERT INTO cost_categories"
                " (name, allocation_method, requires_meter, betrkv_nr)"
                " SELECT name, allocation_method, requires_meter, betrkv_nr"
                " FROM cost_categories LIMIT 1"
            )
    finally:
        verbindung.close()


# Faehrt eine Datenbank auf den Stand vor NK-036 zurueck, legt dort
# Fliesskomma-Altbestand ab und wandert wieder hoch. Das ist der Weg, den die
# Datenbank des Betreibers beim naechsten Start geht.
CODE_GELD_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

# Betraege, wie sie nach Jahren Fliesskommarechnung in der Datei stehen. Die
# ersten drei sind keine erfundenen Krummheiten: so sieht 89,29 bzw. 1234,57
# als float wirklich aus, und 0.1 + 0.2 ist das Lehrbuchbeispiel.
BETRAEGE = [89.28999999999999, 0.1 + 0.2, 1234.5699999999999, 2.675, 150.0]


def _spaltentyp(tabelle):
    for zeile in db.session.execute(text("PRAGMA table_info('%s')" % tabelle)).all():
        if zeile[1] == "amount":
            return zeile[2]
    return None


with anwendung.app.app_context():
    downgrade(revision="9c1f4a2b7d33")
    typ_vorher = _spaltentyp("cost_invoices")

    db.session.execute(text(
        "INSERT INTO properties (name, is_standalone) VALUES ('Altbau', 0)"))
    haus = db.session.execute(text("SELECT id FROM properties")).scalar()
    db.session.execute(text(
        "INSERT INTO apartments (property_id, name, sqm, is_active)"
        " VALUES (:h, 'EG', 60.0, 1)"), {"h": haus})
    wohnung = db.session.execute(text("SELECT id FROM apartments")).scalar()
    db.session.execute(text(
        "INSERT INTO tenants (apartment_id, name, move_in_date)"
        " VALUES (:w, 'Frau Mueller', '2024-01-01')"), {"w": wohnung})
    mieter = db.session.execute(text("SELECT id FROM tenants")).scalar()
    kategorie = db.session.execute(text("SELECT id FROM cost_categories")).scalar()

    for nummer, betrag in enumerate(BETRAEGE, start=1):
        db.session.execute(text(
            "INSERT INTO cost_invoices"
            " (category_id, property_id, start_date, end_date, amount, invoice_number)"
            " VALUES (:k, :h, '2024-01-01', '2024-12-31', :b, :n)"),
            {"k": kategorie, "h": haus, "b": betrag, "n": "R-%d" % nummer})
        db.session.execute(text(
            "INSERT INTO payments (tenant_id, amount, payment_date, type)"
            " VALUES (:m, :b, '2024-03-01', 'Nebenkostenvorauszahlung')"),
            {"m": mieter, "b": betrag})
    db.session.commit()

    roh_vorher = [
        repr(z[0]) for z in db.session.execute(
            text("SELECT amount FROM cost_invoices ORDER BY id")).all()
    ]

    upgrade()

    typ_nachher = _spaltentyp("cost_invoices")
    rechnungen = [
        repr(z[0]) for z in db.session.execute(
            text("SELECT amount FROM cost_invoices ORDER BY id")).all()
    ]
    zahlungen = [
        repr(z[0]) for z in db.session.execute(
            text("SELECT amount FROM payments ORDER BY id")).all()
    ]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"typ_vorher": typ_vorher, "typ_nachher": typ_nachher,
                  "roh_vorher": roh_vorher, "rechnungen": rechnungen,
                  "zahlungen": zahlungen, "stand": stand}))
"""


def test_die_geldwanderung_rueckt_den_altbestand_auf_cent(tmp_path):
    """NK-036, der Teil der Wanderung, der nicht nur Schema ist.

    Den Spaltentyp zu tauschen ist die halbe Arbeit. Stuende danach weiter
    ``89.28999999999999`` in einer Spalte namens ``Numeric(12, 2)``, waere die
    Typzusage eine Behauptung. Deshalb geht hier eine Datenbank den echten Weg:
    herunter auf den Stand vor NK-036, Fliesskomma-Altbestand hinein, wieder
    hoch -- und danach muss jeder Betrag cent-genau sein.
    """
    from decimal import Decimal

    datei = tmp_path / "geldwanderung.db"
    _lauf(CODE_START, datei, tmp_path)

    stand = _lauf(CODE_GELD_WANDERUNG, datei, tmp_path)

    # Gegenprobe zuerst: der Altbestand war wirklich krumm. Ohne diese Zeile
    # koennte der Test auch dann gruen sein, wenn SQLite die Werte schon beim
    # Einfuegen zurechtgebogen haette und die Wanderung nichts tut.
    assert "89.28999999999999" in stand["roh_vorher"]
    assert "0.30000000000000004" in stand["roh_vorher"]

    assert stand["stand"] == KOPFREVISION
    assert "FLOAT" in stand["typ_vorher"].upper()
    assert "NUMERIC" in stand["typ_nachher"].upper()

    erwartet = ["89.29", "0.30", "1234.57", "2.68", "150.00"]
    for feld in ("rechnungen", "zahlungen"):
        gerundet = [str(Decimal(roh).quantize(Decimal("0.01"))) for roh in stand[feld]]
        assert gerundet == erwartet, f"{feld}: {stand[feld]}"
        # Und zwar gerundet vorgefunden, nicht erst hier gerundet: der Wert in
        # der Datei hat selbst schon hoechstens zwei Nachkommastellen.
        for roh in stand[feld]:
            assert Decimal(roh) == Decimal(roh).quantize(Decimal("0.01")), roh


def test_die_geldwanderung_rundet_kaufmaennisch(tmp_path):
    """2,675 wird 2,68 und nicht 2,67.

    Der Unterschied ist kein Haarspalten: ``round(2.675, 2)`` ergibt in Python
    2.67, weil der float knapp darunter liegt und ROUND_HALF_EVEN gilt. Die
    Wanderung geht ueber ``geld.runde``, also denselben kaufmaennischen Weg wie
    der Rechenkern. Waere sie ueber ``ROUND()`` von SQLite gegangen, stuende
    hier ein anderer Cent als in jeder spaeter erzeugten Abrechnung.
    """
    from decimal import Decimal

    datei = tmp_path / "kaufmaennisch.db"
    _lauf(CODE_START, datei, tmp_path)
    stand = _lauf(CODE_GELD_WANDERUNG, datei, tmp_path)

    assert Decimal(stand["rechnungen"][3]) == Decimal("2.68")
    assert round(2.675, 2) == 2.67  # was ohne geld.runde dort stuende


def test_die_geldwanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() bringt den Spaltentyp zurueck, ohne die Daten zu verlieren.

    Zurueckgedreht wird beim Betreiber nur im Notfall, aber wenn, dann muss es
    gehen: eine Wanderung, deren Rueckweg beim ersten Versuch abbricht, laesst
    die Datenbank auf halbem Stand stehen. Die Rundung kommt dabei nicht
    zurueck -- aus 89,29 wird nicht wieder 89.28999999999999 -- und das ist so
    gewollt und im Kopf der Revision festgehalten.
    """
    datei = tmp_path / "zurueck.db"
    _lauf(CODE_START, datei, tmp_path)
    _lauf(CODE_GELD_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="9c1f4a2b7d33")
    typ = [z[2] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all() if z[1] == "amount"][0]
    betraege = [repr(z[0]) for z in db.session.execute(
        text("SELECT amount FROM cost_invoices ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"typ": typ, "betraege": betraege, "stand": stand}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "9c1f4a2b7d33"
    assert "FLOAT" in stand["typ"].upper()
    assert len(stand["betraege"]) == 5
    assert float(stand["betraege"][0]) == 89.29


# NK-096: CHECK auf tenant_cost_profiles.billing_type (F-25)

# Faehrt auf den Stand vor NK-096 zurueck, legt dort Kostenprofile mit
# Abrechnungsarten ab, die es nicht gibt, und wandert wieder hoch. Genau diesen
# Weg geht die Datenbank des Betreibers beim naechsten Start.
CODE_ART_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

# Was nach Jahren ohne Eingabepruefung in der Spalte stehen kann. Die ersten
# beiden sind offensichtlich gemeint und nur falsch geschrieben, die uebrigen
# drei sind nicht zu retten. Alle fuenf liessen die Kostenart bisher lautlos
# aus dem Blatt fallen.
ARTEN = ['Qm', 'direkt ', 'verbrauch', '', 'PER_SQM']

with anwendung.app.app_context():
    downgrade(revision="a7c3e91d4b28")

    db.session.execute(text(
        "INSERT INTO properties (name, is_standalone) VALUES ('Altbau', 0)"))
    haus = db.session.execute(text("SELECT id FROM properties")).scalar()
    db.session.execute(text(
        "INSERT INTO apartments (property_id, name, sqm, is_active)"
        " VALUES (:h, 'EG', 60.0, 1)"), {"h": haus})
    wohnung = db.session.execute(text("SELECT id FROM apartments")).scalar()
    db.session.execute(text(
        "INSERT INTO tenants (apartment_id, name, move_in_date)"
        " VALUES (:w, 'Frau Mueller', '2024-01-01')"), {"w": wohnung})
    mieter = db.session.execute(text("SELECT id FROM tenants")).scalar()
    kategorien = [z[0] for z in db.session.execute(
        text("SELECT id FROM cost_categories ORDER BY id")).all()]

    # Eine gueltige Zeile kommt mit: sie darf die Wanderung nicht bemerken.
    db.session.execute(text(
        "INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type)"
        " VALUES (:m, :k, 'personen')"), {"m": mieter, "k": kategorien[0]})
    for nummer, art in enumerate(ARTEN, start=1):
        db.session.execute(text(
            "INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type)"
            " VALUES (:m, :k, :a)"),
            {"m": mieter, "k": kategorien[nummer], "a": art})
    db.session.commit()

    vorher = [z[0] for z in db.session.execute(text(
        "SELECT billing_type FROM tenant_cost_profiles ORDER BY id")).all()]

    upgrade()

    nachher = [z[0] for z in db.session.execute(text(
        "SELECT billing_type FROM tenant_cost_profiles ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'tenant_cost_profiles'")).scalar()

print(json.dumps({"vorher": vorher, "nachher": nachher, "stand": stand,
                  "schema": schema}))
"""


def test_die_artwanderung_zieht_den_altbestand_gerade(tmp_path):
    """NK-096, der Teil der Wanderung, der nicht nur Schema ist.

    Den CHECK zu setzen ist die halbe Arbeit -- und ohne den ersten Teil ginge
    sie gar nicht: ``batch_alter_table`` kopiert die Daten in die neue Tabelle,
    und eine Zeile mit ``'verbrauch'`` liesse schon das Kopieren scheitern.
    Der Betreiber saehe einen ``IntegrityError`` beim Hochfahren und seine
    Instanz kaeme nicht mehr hoch.
    """
    datei = tmp_path / "artwanderung.db"
    _lauf(CODE_START, datei, tmp_path)

    stand = _lauf(CODE_ART_WANDERUNG, datei, tmp_path)

    # Gegenprobe zuerst: der Altbestand war wirklich kaputt. Ohne diese Zeile
    # waere der Test auch dann gruen, wenn gar nichts eingefuegt worden waere.
    assert stand["vorher"] == ["personen", "Qm", "direkt ", "verbrauch", "", "PER_SQM"]

    assert stand["stand"] == KOPFREVISION
    # Die gueltige Zeile bleibt, wie sie war. Was sich normieren laesst, wird
    # normiert. Der Rest bekommt 'ignoriert' (D-30) -- und behaelt damit
    # genau das Ergebnis, das er vorher hatte: der Mieter zahlt dafuer nichts.
    assert stand["nachher"] == [
        "personen", "qm", "direkt", "ignoriert", "ignoriert", "ignoriert"]


def test_die_artwanderung_setzt_den_check(tmp_path):
    """Nach dem Start weist die Datenbank selbst eine erfundene Art zurueck.

    Gemessen an der Datenbank, nicht an ``models.py``: eine Zusage im Modell,
    die im Schema fehlt, gilt nicht fuer die eingespielte Sicherung und nicht
    fuer die Zeile per ``sqlite3``.
    """
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "artcheck.db"
    stand = _lauf(CODE_ART_WANDERUNG, datei, tmp_path)

    from nebenkostenfix.abrechnungsart import GUELTIG

    for art in GUELTIG:
        assert f"'{art}'" in stand["schema"], f"{art} fehlt im CHECK"

    verbindung = sqlite3.connect(datei)
    try:
        zeile = verbindung.execute(
            "SELECT tenant_id, category_id FROM tenant_cost_profiles LIMIT 1"
        ).fetchone()
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "INSERT INTO tenant_cost_profiles"
                " (tenant_id, category_id, billing_type) VALUES (?, ?, 'verbrauch')",
                zeile,
            )
        # Und eine gueltige Art geht weiterhin durch.
        verbindung.execute(
            "INSERT INTO tenant_cost_profiles"
            " (tenant_id, category_id, billing_type) VALUES (?, ?, 'nur_allgemein')",
            zeile,
        )
    finally:
        verbindung.close()


def test_die_artwanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die Bedingung zurueck, ohne die Daten zu verlieren.

    Zurueckgedreht wird beim Betreiber nur im Notfall, aber dann muss es gehen.
    Die geradegezogenen Werte kommen dabei nicht zurueck -- aus 'ignoriert'
    wird nicht wieder 'verbrauch' -- und das ist so gewollt und im Kopf der
    Revision festgehalten.
    """
    datei = tmp_path / "artzurueck.db"
    _lauf(CODE_ART_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="a7c3e91d4b28")
    arten = [z[0] for z in db.session.execute(text(
        "SELECT billing_type FROM tenant_cost_profiles ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'tenant_cost_profiles'")).scalar()

print(json.dumps({"arten": arten, "stand": stand, "schema": schema}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "a7c3e91d4b28"
    assert "ck_tenant_cost_profiles_billing_type" not in stand["schema"]
    assert stand["arten"] == [
        "personen", "qm", "direkt", "ignoriert", "ignoriert", "ignoriert"]


# NK-044: BetrKV-Nummer auf cost_categories (R-KAT-01)

# Faehrt auf den Stand vor NK-044 zurueck, legt dort Kostenarten mit
# gewachsenen Namen ab und wandert wieder hoch. Genau diesen Weg geht die
# Datenbank des Betreibers beim naechsten Start.
CODE_BETRKV_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

# Die acht des alten Seeds, dazu vier, wie sie ein Vermieter selbst benennt,
# und eine, die sich beim besten Willen nicht zuordnen laesst.
NAMEN = ['Strom', 'Wasser', 'Abwasser', 'Niederschlagswasser', 'Gas',
         'Grundsteuer', 'Gebäudeversicherung', 'Sonstiges',
         'Aufzugswartung', 'Hausmeisterservice', 'Müllabfuhr',
         'Kaminkehrer', 'Dachterrasse']

with anwendung.app.app_context():
    downgrade(revision="b4e7f2a91c65")

    db.session.execute(text("DELETE FROM cost_categories"))
    for name in NAMEN:
        db.session.execute(text(
            "INSERT INTO cost_categories (name, allocation_method, requires_meter)"
            " VALUES (:n, 'PER_SQM', 0)"), {"n": name})
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_categories')")).all()]

    upgrade()

    nachher = [(z[0], z[1]) for z in db.session.execute(text(
        "SELECT name, betrkv_nr FROM cost_categories ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'cost_categories'")).scalar()
    indizes = [z[1] for z in db.session.execute(text(
        "PRAGMA index_list('cost_categories')")).all()]
    eindeutig = []
    for index in indizes:
        if db.session.execute(text(
                "SELECT \\"unique\\" FROM pragma_index_list('cost_categories')"
                " WHERE name = :i"), {"i": index}).scalar():
            eindeutig += [z[2] for z in db.session.execute(text(
                "PRAGMA index_info('%s')" % index)).all()]

print(json.dumps({"spalten_vorher": spalten_vorher, "nachher": nachher,
                  "stand": stand, "schema": schema, "eindeutig": eindeutig}))
"""


def test_die_betrkvwanderung_ordnet_den_altbestand_zu(tmp_path):
    """NK-044, der Teil der Wanderung, der nicht nur Schema ist.

    Die Spalte anzulegen ist die halbe Arbeit -- und ohne den Altbestand zu
    fuellen ginge die andere Haelfte gar nicht: ``batch_alter_table`` kopiert
    die Daten in die neue Tabelle, und eine leere Pflichtspalte liesse schon
    das Kopieren scheitern. Der Betreiber saehe einen ``IntegrityError`` beim
    Hochfahren, und seine Instanz kaeme nicht mehr hoch.
    """
    datei = tmp_path / "betrkvwanderung.db"
    _lauf(CODE_START, datei, tmp_path)

    stand = _lauf(CODE_BETRKV_WANDERUNG, datei, tmp_path)

    # Gegenprobe zuerst: vorher gab es die Spalte wirklich nicht. Ohne diese
    # Zeile waere der Test auch dann gruen, wenn gar nichts gewandert waere.
    assert "betrkv_nr" not in stand["spalten_vorher"]

    assert stand["stand"] == KOPFREVISION
    assert stand["nachher"] == [
        ["Strom", 11],
        ["Wasser", 2],
        ["Abwasser", 3],
        ["Niederschlagswasser", 3],   # Nr. 3, nicht Nr. 2: Regenwasser ist
                                      # Entwaesserung, keine Versorgung
        ["Gas", 4],
        ["Grundsteuer", 1],
        ["Gebäudeversicherung", 13],
        ["Sonstiges", 17],
        ["Aufzugswartung", 7],
        ["Hausmeisterservice", 14],
        ["Müllabfuhr", 8],
        ["Kaminkehrer", 12],
        # Nicht zuzuordnen -> der offene Posten, nicht irgendeine Nummer.
        ["Dachterrasse", 17],
    ]


def test_die_betrkvwanderung_setzt_pflicht_und_check(tmp_path):
    """Nach dem Start weist die Datenbank selbst eine Kostenart ohne Nummer ab.

    Gemessen an der Datenbank, nicht an ``models.py``: eine Zusage im Modell
    gilt nicht fuer die eingespielte Sicherung und nicht fuer die Zeile per
    ``sqlite3``. R-KAT-01: "Eine Kategorie ohne BetrKV-Nummer kann nicht
    gespeichert werden."
    """
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "betrkvcheck.db"
    stand = _lauf(CODE_BETRKV_WANDERUNG, datei, tmp_path)

    assert "ck_cost_categories_betrkv_nr" in stand["schema"]

    verbindung = sqlite3.connect(datei)
    try:
        # Ohne Nummer: geht nicht.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "INSERT INTO cost_categories (name, allocation_method, requires_meter)"
                " VALUES ('Ohne Nummer', 'qm', 0)")
        # Mit einer Nummer, die es im Gesetz nicht gibt: geht auch nicht.
        for erfunden in (0, 18, -1):
            with _pytest.raises(sqlite3.IntegrityError):
                verbindung.execute(
                    "INSERT INTO cost_categories"
                    " (name, allocation_method, requires_meter, betrkv_nr)"
                    " VALUES (?, 'qm', 0, ?)", (f"Erfunden {erfunden}", erfunden))
        # Mit einer gueltigen Nummer: geht durch.
        verbindung.execute(
            "INSERT INTO cost_categories"
            " (name, allocation_method, requires_meter, betrkv_nr)"
            " VALUES ('Zweiter Aufzug', 'qm', 0, 7)")
    finally:
        verbindung.close()


def test_die_betrkvwanderung_laesst_das_unique_auf_dem_namen_stehen(tmp_path):
    """Der Tabellenneubau darf die Bedingung aus NK-095 nicht verschlucken.

    ``batch_alter_table`` baut die Tabelle neu. Alembic nimmt die bekannten
    Bedingungen mit -- aber das ist eine Zusage, die man pruefen muss und
    nicht glauben darf: faellt das UNIQUE hier lautlos weg, stehen beim
    Vermieter wieder zwei gleichnamige Kostenarten in der Auswahlliste, und
    niemand merkt es, bis er die falsche waehlt.
    """
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "betrkvunique.db"
    stand = _lauf(CODE_BETRKV_WANDERUNG, datei, tmp_path)

    assert "name" in stand["eindeutig"], f"eindeutig: {stand['eindeutig']}"

    verbindung = sqlite3.connect(datei)
    try:
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "INSERT INTO cost_categories"
                " (name, allocation_method, requires_meter, betrkv_nr)"
                " VALUES ('Strom', 'PER_SQM', 0, 11)")
    finally:
        verbindung.close()


def test_die_betrkvwanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die Spalte samt Bedingung zurueck.

    Zurueckgedreht wird beim Betreiber nur im Notfall, aber dann muss es
    gehen. Die Nummern gehen dabei verloren -- das ist unbedenklich, weil ein
    erneutes ``upgrade()`` dieselben Werte aus denselben Namen errechnet.
    """
    datei = tmp_path / "betrkvzurueck.db"
    _lauf(CODE_BETRKV_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="b4e7f2a91c65")
    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_categories')")).all()]
    namen = [z[0] for z in db.session.execute(text(
        "SELECT name FROM cost_categories ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"spalten": spalten, "namen": namen, "stand": stand}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "b4e7f2a91c65"
    assert "betrkv_nr" not in stand["spalten"]
    # Die Kostenarten selbst bleiben stehen. Es sind mehr als die dreizehn
    # gewachsenen: der Start vor dem Zurueckdrehen hat gesaet und die sechs
    # Nummern nachgelegt, die im Altbestand fehlten.
    assert set(stand["namen"]) >= {
        "Strom", "Wasser", "Abwasser", "Niederschlagswasser", "Gas",
        "Grundsteuer", "Gebäudeversicherung", "Sonstiges", "Aufzugswartung",
        "Hausmeisterservice", "Müllabfuhr", "Kaminkehrer", "Dachterrasse"}
    assert stand["namen"][0] == "Strom"


def test_der_seed_legt_alle_siebzehn_nummern_an(tmp_path):
    """R-KAT-01: "Der Seed erzeugt 17 Kategorien mit den Nummern 1-17."

    Seit NK-117 (D-72) sind es 18 Eintraege: die Nr. 3 traegt Entwaesserung
    und Niederschlagswasser.

    Gemessen an einer frisch aufgebauten Datenbank, nicht am Katalog in
    ``betrkv.py``: dass der Katalog siebzehn Eintraege hat, prueft
    ``tests/test_betrkv.py``. Hier geht es darum, dass sie auch wirklich
    ankommen.
    """
    datei = tmp_path / "seed.db"
    _lauf(CODE_START, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    zeilen = [(z[0], z[1], z[2], z[3]) for z in db.session.execute(text(
        "SELECT betrkv_nr, name, allocation_method, requires_meter"
        " FROM cost_categories ORDER BY betrkv_nr, id")).all()]

print(json.dumps({"zeilen": zeilen}))
"""
    stand = _lauf(code, datei, tmp_path)

    from nebenkostenfix.betrkv import KATALOG

    assert [z[0] for z in stand["zeilen"]] == [e["nr"] for e in KATALOG]
    assert sorted({z[0] for z in stand["zeilen"]}) == list(range(1, 18))
    assert [z[1] for z in stand["zeilen"]] == [e["name"] for e in KATALOG]
    assert [z[2] for z in stand["zeilen"]] == [e["verteilung"] for e in KATALOG]
    assert [bool(z[3]) for z in stand["zeilen"]] == [e["zaehler"] for e in KATALOG]


def test_der_seed_macht_aus_altbestand_keine_dubletten(tmp_path):
    """Ein Vermieter mit acht gewachsenen Kostenarten bekommt keine neun.

    Der Seed gleicht ueber die Nummer ab, nicht ueber den Namen. Sonst kaeme
    zu "Gebaeudeversicherung" (Nr. 13) noch "Sach- und Haftpflicht-
    versicherung" (Nr. 13) -- zwei Eintraege fuer dieselbe Position, und der
    Vermieter kann nicht erkennen, welcher die Rechnungen traegt (NK-095).
    """
    datei = tmp_path / "seedalt.db"
    _lauf(CODE_START, datei, tmp_path)
    _lauf(CODE_BETRKV_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    anwendung.seed_database()
    zeilen = [(z[0], z[1]) for z in db.session.execute(text(
        "SELECT name, betrkv_nr FROM cost_categories ORDER BY id")).all()]

print(json.dumps({"zeilen": zeilen}))
"""
    stand = _lauf(code, datei, tmp_path)

    namen = [z[0] for z in stand["zeilen"]]
    nummern = [z[1] for z in stand["zeilen"]]

    # Die gewachsenen Namen bleiben unangetastet, und zwar alle dreizehn.
    assert namen[:13] == [
        "Strom", "Wasser", "Abwasser", "Niederschlagswasser", "Gas",
        "Grundsteuer", "Gebäudeversicherung", "Sonstiges", "Aufzugswartung",
        "Hausmeisterservice", "Müllabfuhr", "Kaminkehrer", "Dachterrasse"]

    # Keine Nummer, die schon besetzt war, kommt ein zweites Mal dazu.
    assert "Sach- und Haftpflichtversicherung" not in namen
    assert nummern.count(13) == 1
    assert nummern.count(7) == 1

    # Was fehlte, ist jetzt da -- jede der siebzehn Nummern mindestens einmal.
    assert set(nummern) == set(range(1, 18))

    # Die Nr. 3 hat ihre zwei Eintraege schon aus dem Altbestand (Abwasser,
    # Niederschlagswasser) -- der Katalog legt keinen dritten dazu (NK-117).
    assert nummern.count(3) == 2
    assert "Entwässerung" not in namen

    # Und kein Name doppelt.
    assert len(namen) == len(set(namen))


def test_der_seed_ergaenzt_das_niederschlagswasser_neben_dem_abwasser(tmp_path):
    """Wer nur das Abwasser kennt, bekommt das Niederschlagswasser (NK-117).

    Die Entwaesserung kommt nicht dazu -- das Abwasser deckt sie ab --, das
    Niederschlagswasser schon: es wird nach Flaeche verteilt und gehoert
    nicht auf den Frischwasserzaehler (D-72).
    """
    datei = tmp_path / "seedabwasser.db"
    _lauf(CODE_START, datei, tmp_path)
    _lauf(CODE_BETRKV_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    db.session.execute(text(
        "DELETE FROM cost_categories WHERE name = 'Niederschlagswasser'"))
    db.session.commit()
    anwendung.seed_database()
    anwendung.seed_database()
    zeilen = [(z[0], z[1], z[2]) for z in db.session.execute(text(
        "SELECT name, betrkv_nr, allocation_method FROM cost_categories"
        " WHERE betrkv_nr = 3 ORDER BY id")).all()]

print(json.dumps({"zeilen": zeilen}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["zeilen"] == [
        ["Abwasser", 3, stand["zeilen"][0][2]],
        ["Niederschlagswasser", 3, "qm"],
    ]


# --- NK-045: die Stammdaten der Nutzung (d2f8b16c05a9) ----------------------

CODE_NUTZUNGS_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="c9a5d3f81e47")

    db.session.execute(text("DELETE FROM tenants"))
    db.session.execute(text("DELETE FROM apartments"))
    db.session.execute(text("DELETE FROM properties"))
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    # Zwei Einheiten, eine davon leer stehend -- so, wie sie ein Vermieter vor
    # NK-045 angelegt hat: ohne jede Angabe darueber, wofuer sie da sind.
    for kennung, name, qm, aktiv in ((1, 'EG', 62.5, 1), (2, 'OG', 48.0, 0)):
        db.session.execute(text(
            "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
            " VALUES (:i, 1, :n, :q, :a)"),
            {"i": kennung, "n": name, "q": qm, "a": aktiv})
    for kennung, wohnung, name, einzug in (
            (1, 1, 'Anna Mieterin', '2022-04-15'),
            (2, 2, 'Bernd Mieter', '2019-01-01')):
        db.session.execute(text(
            "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
            " VALUES (:i, :w, :n, :e)"),
            {"i": kennung, "w": wohnung, "n": name, "e": einzug})
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('apartments')")).all()]
    tabellen_vorher = [z[0] for z in db.session.execute(text(
        "SELECT name FROM sqlite_master WHERE type = 'table'")).all()]

    upgrade()

    wohnungen = [(z[0], z[1], z[2], z[3]) for z in db.session.execute(text(
        "SELECT name, nutzungsart, selbstversorger, eigennutzung"
        " FROM apartments ORDER BY id")).all()]
    haushalte = [(z[0], z[1], z[2]) for z in db.session.execute(text(
        "SELECT tenant_id, gueltig_ab, personenanzahl"
        " FROM haushaltsgroessen ORDER BY tenant_id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'apartments'")).scalar()
    schema_haushalte = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'haushaltsgroessen'")).scalar()

print(json.dumps({"spalten_vorher": spalten_vorher,
                  "tabellen_vorher": tabellen_vorher,
                  "wohnungen": wohnungen, "haushalte": haushalte,
                  "stand": stand, "schema": schema,
                  "schema_haushalte": schema_haushalte}))
"""


def test_die_nutzungswanderung_laesst_den_altbestand_wo_er_war(tmp_path):
    """NK-045: ein Update darf keine einzige Abrechnung verschieben.

    Vor dieser Karte gab es die Frage nach der Nutzungsart nicht, und jedes
    Objekt wurde als Wohnhaus gerechnet. Setzte die Wanderung irgendetwas
    anderes -- oder liesse sie die Spalte leer --, bekaeme der Betreiber nach
    dem Einspielen eine andere Zahl auf demselben Zeitraum, ohne dass er
    etwas geaendert haette.
    """
    datei = tmp_path / "nutzungswanderung.db"
    _lauf(CODE_START, datei, tmp_path)

    stand = _lauf(CODE_NUTZUNGS_WANDERUNG, datei, tmp_path)

    # Gegenprobe: vorher gab es weder die Spalten noch die Tabelle.
    assert "nutzungsart" not in stand["spalten_vorher"]
    assert "haushaltsgroessen" not in stand["tabellen_vorher"]

    assert stand["stand"] == KOPFREVISION
    # Wohnraum, kein Selbstversorger, nicht eigengenutzt -- auch die leer
    # stehende Einheit, die niemand mehr angefasst hat.
    assert stand["wohnungen"] == [
        ["EG", "wohnen", 0, 0],
        ["OG", "wohnen", 0, 0],
    ]


def test_die_nutzungswanderung_gibt_jedem_mietverhaeltnis_einen_kopf(tmp_path):
    """Ein Kopf ab Einzug -- genau die Zahl, mit der bisher gerechnet wurde.

    Der Stichtag ist das Einzugsdatum und nicht der Tag der Wanderung: sonst
    haette ein Mietverhaeltnis aus 2019 fuer die Jahre davor keine Angabe,
    und eine Nachberechnung liefe auf den Notbehelf statt auf einen
    gepflegten Wert.
    """
    datei = tmp_path / "nutzungskoepfe.db"
    _lauf(CODE_START, datei, tmp_path)

    stand = _lauf(CODE_NUTZUNGS_WANDERUNG, datei, tmp_path)

    assert stand["haushalte"] == [
        [1, "2022-04-15", 1],
        [2, "2019-01-01", 1],
    ]


def test_die_nutzungswanderung_setzt_pflicht_und_check(tmp_path):
    """Nach dem Start weist die Datenbank selbst eine erfundene Art ab.

    Gemessen an der Datenbank, nicht an ``models.py`` und nicht an der
    Eingabepruefung: beide decken die Oberflaeche ab, nicht die eingespielte
    Sicherung und nicht die Zeile per ``sqlite3``.
    """
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "nutzungscheck.db"
    stand = _lauf(CODE_NUTZUNGS_WANDERUNG, datei, tmp_path)

    assert "ck_apartments_nutzungsart" in stand["schema"]

    verbindung = sqlite3.connect(datei)
    try:
        for erfunden in ("buero", "gemischt", "", "Wohnen"):
            with _pytest.raises(sqlite3.IntegrityError):
                verbindung.execute(
                    "INSERT INTO apartments"
                    " (property_id, name, sqm, is_active, nutzungsart)"
                    " VALUES (1, ?, 40.0, 1, ?)", (f"Erfunden {erfunden}", erfunden))
        # Beide Arten des Katalogs gehen durch.
        for gueltig in ("wohnen", "gewerbe"):
            verbindung.execute(
                "INSERT INTO apartments"
                " (property_id, name, sqm, is_active, nutzungsart)"
                " VALUES (1, ?, 40.0, 1, ?)", (f"Neu {gueltig}", gueltig))
        # Und ohne Angabe greift die Vorgabe aus dem Schema.
        verbindung.execute(
            "INSERT INTO apartments (property_id, name, sqm, is_active)"
            " VALUES (1, 'Ohne Angabe', 40.0, 1)")
        art = verbindung.execute(
            "SELECT nutzungsart FROM apartments WHERE name = 'Ohne Angabe'").fetchone()
        assert art[0] == "wohnen"
    finally:
        verbindung.close()


def test_die_haushaltstabelle_haelt_ihre_beiden_bedingungen(tmp_path):
    """Kein Haushalt ohne Kopf, und kein Stichtag zweimal.

    Zwei Zeilen zum selben Tag waeren zwei Wahrheiten: welche gilt, koennte
    niemand sagen -- am wenigsten der Mieter, der die Abrechnung prueft.
    """
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "haushaltscheck.db"
    stand = _lauf(CODE_NUTZUNGS_WANDERUNG, datei, tmp_path)

    assert "ck_haushaltsgroessen_personenanzahl" in stand["schema_haushalte"]
    assert "uq_haushaltsgroessen_tenant_gueltig_ab" in stand["schema_haushalte"]

    verbindung = sqlite3.connect(datei)
    try:
        for kopflos in (0, -1):
            with _pytest.raises(sqlite3.IntegrityError):
                verbindung.execute(
                    "INSERT INTO haushaltsgroessen"
                    " (tenant_id, gueltig_ab, personenanzahl)"
                    " VALUES (1, '2024-01-01', ?)", (kopflos,))
        verbindung.execute(
            "INSERT INTO haushaltsgroessen (tenant_id, gueltig_ab, personenanzahl)"
            " VALUES (1, '2024-01-01', 3)")
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "INSERT INTO haushaltsgroessen (tenant_id, gueltig_ab, personenanzahl)"
                " VALUES (1, '2024-01-01', 4)")
        # Derselbe Tag bei einem anderen Mietverhaeltnis ist kein Widerspruch.
        verbindung.execute(
            "INSERT INTO haushaltsgroessen (tenant_id, gueltig_ab, personenanzahl)"
            " VALUES (2, '2024-01-01', 4)")
    finally:
        verbindung.close()


def test_die_nutzungswanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die drei Spalten und die Tabelle zurueck.

    Zurueckgedreht wird beim Betreiber nur im Notfall, aber dann muss es
    gehen. Anders als bei NK-044 geht dabei wirklich etwas verloren: eine von
    Hand gepflegte Personenhistorie rechnet kein erneutes ``upgrade()``
    wieder aus. Das steht so in der Wanderung und gehoert in die Hinweise
    zum Zurueckdrehen.
    """
    datei = tmp_path / "nutzungzurueck.db"
    _lauf(CODE_NUTZUNGS_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="c9a5d3f81e47")
    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('apartments')")).all()]
    tabellen = [z[0] for z in db.session.execute(text(
        "SELECT name FROM sqlite_master WHERE type = 'table'")).all()]
    namen = [z[0] for z in db.session.execute(text(
        "SELECT name FROM apartments ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"spalten": spalten, "tabellen": tabellen,
                  "namen": namen, "stand": stand}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "c9a5d3f81e47"
    for spalte in ("nutzungsart", "selbstversorger", "eigennutzung"):
        assert spalte not in stand["spalten"]
    assert "haushaltsgroessen" not in stand["tabellen"]
    # Die Einheiten selbst bleiben stehen -- der Tabellenneubau darf sie nicht
    # verlieren.
    assert stand["namen"][:2] == ["EG", "OG"]


# --- NK-048: die Heizungsanlage (Revision e5b2c74f9a16) ---------------------

# Baut einen Bestand aus der Zeit vor NK-048 auf: ein Haus, zwei Rechnungen,
# von denen eine unter der Kostenart "Heizung" laeuft. Genau so sieht es bei
# einem Vermieter aus, der seit Jahren Gasrechnungen eintraegt. Dann wandert
# die Datenbank nach vorn und meldet, was aus dem Bestand geworden ist.
CODE_HEIZUNGS_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="d2f8b16c05a9")

    db.session.execute(text("DELETE FROM cost_invoices"))
    db.session.execute(text("DELETE FROM properties WHERE id = 1"))
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    kategorie = db.session.execute(text(
        "SELECT id FROM cost_categories WHERE betrkv_nr = 4 LIMIT 1")).scalar()
    for kennung, betrag, was in ((1, 8200.00, 'Gas 2024'), (2, 420.00, 'Wartung')):
        db.session.execute(text(
            "INSERT INTO cost_invoices"
            " (id, category_id, property_id, start_date, end_date, amount, description)"
            " VALUES (:i, :k, 1, '2024-01-01', '2024-12-31', :b, :d)"),
            {"i": kennung, "k": kategorie, "b": betrag, "d": was})
    db.session.commit()

    tabellen_vorher = [z[0] for z in db.session.execute(text(
        "SELECT name FROM sqlite_master WHERE type = 'table'")).all()]

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]
    spalten_anlage = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('heizungsanlagen')")).all()]
    anlagen = db.session.execute(text(
        "SELECT COUNT(*) FROM heizungsanlagen")).scalar()
    rechnungen = [(z[0], z[1], z[2], float(z[3])) for z in db.session.execute(text(
        "SELECT description, heizungsanlage_id, heizkostenart, amount"
        " FROM cost_invoices ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'cost_invoices'")).scalar()
    schema_anlagen = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'heizungsanlagen'")).scalar()

print(json.dumps({"tabellen_vorher": tabellen_vorher, "spalten": spalten,
                  "spalten_anlage": spalten_anlage, "anlagen": anlagen,
                  "rechnungen": rechnungen, "stand": stand,
                  "schema": schema, "schema_anlagen": schema_anlagen}))
"""


def test_die_heizungswanderung_legt_die_anlage_an(tmp_path):
    """Tabelle und Spalten stehen danach da, der Stempel auch."""
    datei = tmp_path / "heizung.db"
    stand = _lauf(CODE_HEIZUNGS_WANDERUNG, datei, tmp_path)

    assert "heizungsanlagen" not in stand["tabellen_vorher"]
    # Der Lauf faehrt bis zum Kopf der Kette, nicht bis e5b2c74f9a16: seit
    # NK-049 haengt f3a9c05e8d72 dahinter, und ``upgrade()`` ohne Ziel nimmt
    # immer alles.
    assert stand["stand"] == KOPFREVISION
    # Die ersten sechs Spalten sind die dieser Wanderung, in dieser Folge.
    # Was spaetere Karten anhaengen -- seit NK-050 die sechs Felder des
    # § 9 -- steht dahinter und geht diesen Test nichts an.
    assert stand["spalten_anlage"][:6] == [
        "id", "property_id", "name", "versorgt",
        "verbrauchsanteil_prozent", "sonderfall_70",
    ]
    for spalte in ("heizungsanlage_id", "heizkostenart"):
        assert spalte in stand["spalten"]


def test_die_heizungswanderung_laesst_den_altbestand_in_ruhe(tmp_path):
    """Keine Anlage erfunden, keine Rechnung zugeordnet.

    Der Grund ist derselbe wie bei NK-045: wer hier raet, veraendert
    rueckwirkend eine bereits verschickte Abrechnung. Ordnete die Wanderung
    die Gasrechnung einer erfundenen Anlage zu, verteilte NK-049 sie beim
    naechsten Lauf zu 70 vom Hundert nach Verbrauch statt wie bisher nach
    Flaeche -- und der Mieter bekaeme fuer dasselbe Jahr zwei verschiedene
    Zahlen. Die Zuordnung ist eine Angabe des Vermieters, keine Vermutung
    des Programms.
    """
    datei = tmp_path / "heizungbestand.db"
    stand = _lauf(CODE_HEIZUNGS_WANDERUNG, datei, tmp_path)

    assert stand["anlagen"] == 0
    assert stand["rechnungen"] == [
        ["Gas 2024", None, None, 8200.00],
        ["Wartung", None, None, 420.00],
    ]


def test_die_heizungswanderung_setzt_ihre_fuenf_bedingungen(tmp_path):
    """Drei CHECKs an der Anlage, zwei an der Rechnung -- und sie greifen."""
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "heizungcheck.db"
    stand = _lauf(CODE_HEIZUNGS_WANDERUNG, datei, tmp_path)

    for name in ("ck_heizungsanlagen_versorgt",
                 "ck_heizungsanlagen_verbrauchsanteil",
                 "ck_heizungsanlagen_sonderfall"):
        assert name in stand["schema_anlagen"]
    for name in ("ck_cost_invoices_heizkostenart",
                 "ck_cost_invoices_heizung_vollstaendig",
                 "fk_cost_invoices_heizungsanlage"):
        assert name in stand["schema"]

    verbindung = sqlite3.connect(datei)
    verbindung.execute("PRAGMA foreign_keys = ON")
    try:
        anlegen = ("INSERT INTO heizungsanlagen"
                   " (id, property_id, name, versorgt,"
                   " verbrauchsanteil_prozent, sonderfall_70)"
                   " VALUES (?, 1, 'Kessel', ?, ?, ?)")
        # Eine vierte Versorgungsart gibt es nicht.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(anlegen, (1, "fernwaerme", 70, 0))
        # Der Rahmen des § 7 Abs. 1 gilt auch in der Datenbank.
        for daneben in (49, 71):
            with _pytest.raises(sqlite3.IntegrityError):
                verbindung.execute(anlegen, (1, "heizung", daneben, 0))
        # Im Sonderfall des Satzes 2 sind 70 zwingend.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(anlegen, (1, "heizung", 60, 1))

        verbindung.execute(anlegen, (1, "verbunden", 50, 0))
        verbindung.execute(anlegen, (2, "heizung", 70, 1))

        # An der Rechnung: beides oder keines.
        zuordnen = ("UPDATE cost_invoices SET heizungsanlage_id = ?,"
                    " heizkostenart = ? WHERE id = 1")
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(zuordnen, (1, None))
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(zuordnen, (None, "brennstoff"))
        # Und nur ein Posten, den § 7 Abs. 2 kennt.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(zuordnen, (1, "gartenpflege"))

        verbindung.execute(zuordnen, (1, "brennstoff"))
        verbindung.execute(
            "UPDATE cost_invoices SET heizungsanlage_id = 1,"
            " heizkostenart = 'bedienung' WHERE id = 2")
    finally:
        verbindung.close()


def test_die_heizungswanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt Tabelle, Spalten, Schluessel und Bedingungen zurueck.

    Die Rechnungen selbst bleiben stehen -- der Tabellenneubau darf sie nicht
    verlieren. Was an Anlagen gepflegt war, ist danach weg: vor dieser
    Wanderung gibt es keinen Ort, an dem die Angabe stehen koennte.
    """
    datei = tmp_path / "heizungzurueck.db"
    _lauf(CODE_HEIZUNGS_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    db.session.execute(text(
        "INSERT INTO heizungsanlagen (id, property_id, name, versorgt,"
        " verbrauchsanteil_prozent, sonderfall_70)"
        " VALUES (1, 1, 'Kessel', 'verbunden', 70, 0)"))
    db.session.execute(text(
        "UPDATE cost_invoices SET heizungsanlage_id = 1,"
        " heizkostenart = 'brennstoff' WHERE id = 1"))
    db.session.commit()

    downgrade(revision="d2f8b16c05a9")
    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]
    tabellen = [z[0] for z in db.session.execute(text(
        "SELECT name FROM sqlite_master WHERE type = 'table'")).all()]
    rechnungen = [(z[0], float(z[1])) for z in db.session.execute(text(
        "SELECT description, amount FROM cost_invoices ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'cost_invoices'")).scalar()

print(json.dumps({"spalten": spalten, "tabellen": tabellen,
                  "rechnungen": rechnungen, "stand": stand, "schema": schema}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "d2f8b16c05a9"
    assert "heizungsanlagen" not in stand["tabellen"]
    for spalte in ("heizungsanlage_id", "heizkostenart"):
        assert spalte not in stand["spalten"]
    for name in ("ck_cost_invoices_heizkostenart",
                 "ck_cost_invoices_heizung_vollstaendig",
                 "fk_cost_invoices_heizungsanlage"):
        assert name not in stand["schema"]
    assert stand["rechnungen"] == [["Gas 2024", 8200.00], ["Wartung", 420.00]]


# --- NK-053: die CO2-Angaben an der Rechnung (Revision b8e2f41a90c3) --------

# Baut einen Bestand aus der Zeit vor NK-053 auf: eine Rechnung mit
# Heizkostenart, eine ohne. Dann wandert die Datenbank nach vorn und
# meldet, was aus den Spalten und Bedingungen geworden ist.
CODE_CO2_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="2514fdc3f655")

    db.session.execute(text("DELETE FROM cost_invoices"))
    db.session.execute(text("DELETE FROM properties WHERE id = 1"))
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    kategorie = db.session.execute(text(
        "SELECT id FROM cost_categories WHERE betrkv_nr = 4 LIMIT 1")).scalar()
    for kennung, betrag, was in ((1, 8200.00, 'Gas 2024'), (2, 420.00, 'Wartung')):
        db.session.execute(text(
            "INSERT INTO cost_invoices"
            " (id, category_id, property_id, start_date, end_date, amount, description)"
            " VALUES (:i, :k, 1, '2024-01-01', '2024-12-31', :b, :d)"),
            {"i": kennung, "k": kategorie, "b": betrag, "d": was})
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]
    rechnungen = [(z[0], z[1], z[2]) for z in db.session.execute(text(
        "SELECT description, co2_kosten, co2_emission_kg"
        " FROM cost_invoices ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'cost_invoices'")).scalar()

print(json.dumps({"spalten_vorher": spalten_vorher, "spalten": spalten,
                  "rechnungen": rechnungen, "stand": stand, "schema": schema}))
"""


def test_die_co2wanderung_legt_die_angaben_an(tmp_path):
    """Zwei Spalten, keine Pflicht, kein erfundener Wert.

    NULL heisst "keine Angabe" -- derselbe Grundsatz wie bei der
    Heizkostenart (NK-048): eine Wanderung, die Emissionen rechnete,
    haette Belegsachen erfunden (D-54). Der Altbestand bleibt, wie er ist.
    """
    datei = tmp_path / "co2.db"
    stand = _lauf(CODE_CO2_WANDERUNG, datei, tmp_path)

    assert "co2_kosten" not in stand["spalten_vorher"]
    for spalte in ("co2_kosten", "co2_emission_kg"):
        assert spalte in stand["spalten"]
    assert stand["stand"] == KOPFREVISION
    assert stand["rechnungen"] == [
        ["Gas 2024", None, None],
        ["Wartung", None, None],
    ]
    for name in ("ck_cost_invoices_co2_nichtnegativ",
                 "ck_cost_invoices_co2_nur_heizung"):
        assert name in stand["schema"]


def test_die_co2wanderung_setzt_ihre_bedingungen(tmp_path):
    """Kein Minus, und CO2 nur an einer Rechnung mit Heizkostenart.

    Emissionen und Kosten sind Mengen, keine Salden; ein Minus waere ein
    Vorzeichenfehler beim Erfassen. Und eine Buerorechnung mit
    Emissionsmenge waere entweder ein Tippfehler oder eine warme Vermutung
    -- nur der Brennstoff emittiert.
    """
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "co2check.db"
    stand = _lauf(CODE_CO2_WANDERUNG, datei, tmp_path)

    verbindung = sqlite3.connect(datei)
    verbindung.execute("PRAGMA foreign_keys = ON")
    try:
        zuordnen = ("UPDATE cost_invoices SET co2_kosten = ?,"
                    " co2_emission_kg = ? WHERE id = ?")
        # Kein Minus unter null.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(zuordnen, (-10.00, 1000.00, 1))
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(zuordnen, (10.00, -1000.00, 1))
        # CO2-Angaben nur an der Rechnung mit Heizkostenart: die Wartung
        # (id 2) traegt keinen Posten und damit keine Emission.
        verbindung.execute(
            "INSERT INTO heizungsanlagen (id, property_id, name, versorgt,"
            " verbrauchsanteil_prozent, sonderfall_70)"
            " VALUES (1, 1, 'Kessel', 'heizung', 70, 0)")
        verbindung.execute(
            "UPDATE cost_invoices SET heizungsanlage_id = 1,"
            " heizkostenart = 'brennstoff' WHERE id = 1")
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(zuordnen, (10.00, 1000.00, 2))
        # Und der gueltige Fall steht danach drin.
        verbindung.execute(zuordnen, (820.00, 2200.00, 1))
    finally:
        verbindung.close()


def test_die_co2wanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die Spalten und Bedingungen zurueck, nicht mehr."""
    datei = tmp_path / "co2zurueck.db"
    _lauf(CODE_CO2_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="2514fdc3f655")
    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]
    rechnungen = [(z[0], float(z[1])) for z in db.session.execute(text(
        "SELECT description, amount FROM cost_invoices ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'cost_invoices'")).scalar()

print(json.dumps({"spalten": spalten, "rechnungen": rechnungen,
                  "stand": stand, "schema": schema}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "2514fdc3f655"
    for spalte in ("co2_kosten", "co2_emission_kg"):
        assert spalte not in stand["spalten"]
    for name in ("ck_cost_invoices_co2_nichtnegativ",
                 "ck_cost_invoices_co2_nur_heizung"):
        assert name not in stand["schema"]
    assert stand["rechnungen"] == [["Gas 2024", 8200.00], ["Wartung", 420.00]]


# --- NK-049: der Waermezaehler an der Anlage (Revision f3a9c05e8d72) --------

# Baut einen Bestand aus der Zeit vor NK-049 auf: ein Haus, eine Wohnung,
# zwei Zaehler -- einer fuer Strom, einer fuer die Waerme. Dann wandert die
# Datenbank nach vorn und meldet, was aus den Zaehlern geworden ist.
CODE_ZAEHLER_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="e5b2c74f9a16")

    db.session.execute(text("DELETE FROM meters"))
    db.session.execute(text("DELETE FROM apartments"))
    db.session.execute(text("DELETE FROM properties WHERE id = 1"))
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (1, 1, 'EG', 50, 1)"))
    kategorie = db.session.execute(text(
        "SELECT id FROM cost_categories WHERE betrkv_nr = 4 LIMIT 1")).scalar()
    for kennung, nummer in ((1, 'Strom EG'), (2, 'Waerme EG')):
        db.session.execute(text(
            "INSERT INTO meters (id, category_id, property_id, apartment_id,"
            " is_main_meter, meter_number, has_dual_tariff, is_official)"
            " VALUES (:i, :k, 1, 1, 0, :n, 0, 0)"),
            {"i": kennung, "k": kategorie, "n": nummer})
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('meters')")).all()]

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('meters')")).all()]
    zaehler = [(z[0], z[1]) for z in db.session.execute(text(
        "SELECT meter_number, heizungsanlage_id FROM meters ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'meters'")).scalar()

print(json.dumps({"spalten_vorher": spalten_vorher, "spalten": spalten,
                  "zaehler": zaehler, "stand": stand, "schema": schema}))
"""


def test_die_zaehlerwanderung_legt_die_spalte_an(tmp_path):
    """Die Spalte steht danach da, mitsamt ihrem Fremdschluessel."""
    datei = tmp_path / "zaehler.db"
    stand = _lauf(CODE_ZAEHLER_WANDERUNG, datei, tmp_path)

    assert "heizungsanlage_id" not in stand["spalten_vorher"]
    assert "heizungsanlage_id" in stand["spalten"]
    assert stand["stand"] == KOPFREVISION
    assert "fk_meters_heizungsanlage" in stand["schema"]


def test_die_zaehlerwanderung_ordnet_keinen_zaehler_zu(tmp_path):
    """Auch der Waermezaehler bleibt ohne Anlage -- raten waere hier teuer.

    Der Grund ist derselbe wie bei e5b2c74f9a16 (D-45): eine geratene
    Zuordnung macht aus einem Zaehler einen Waermezaehler, und NK-049
    verteilt die Heizkosten daraufhin zu 50 bis 70 vom Hundert nach seinem
    Verbrauch statt nach Flaeche. Derselbe Zeitraum bekaeme zwei verschiedene
    Abrechnungen, ohne dass jemand etwas angeordnet haette. Die Zuordnung ist
    eine Angabe des Vermieters.
    """
    datei = tmp_path / "zaehlerbestand.db"
    stand = _lauf(CODE_ZAEHLER_WANDERUNG, datei, tmp_path)

    assert stand["zaehler"] == [["Strom EG", None], ["Waerme EG", None]]


def test_die_zaehlerwanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt Spalte und Schluessel zurueck, die Zaehler bleiben."""
    datei = tmp_path / "zaehlerzurueck.db"
    _lauf(CODE_ZAEHLER_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    db.session.execute(text(
        "INSERT INTO heizungsanlagen (id, property_id, name, versorgt,"
        " verbrauchsanteil_prozent, sonderfall_70)"
        " VALUES (1, 1, 'Kessel', 'heizung', 70, 0)"))
    db.session.execute(text(
        "UPDATE meters SET heizungsanlage_id = 1 WHERE id = 2"))
    db.session.commit()

    downgrade(revision="e5b2c74f9a16")

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('meters')")).all()]
    zaehler = [z[0] for z in db.session.execute(text(
        "SELECT meter_number FROM meters ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'meters'")).scalar()

print(json.dumps({"spalten": spalten, "zaehler": zaehler,
                  "stand": stand, "schema": schema}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "e5b2c74f9a16"
    assert "heizungsanlage_id" not in stand["spalten"]
    assert "fk_meters_heizungsanlage" not in stand["schema"]
    assert stand["zaehler"] == ["Strom EG", "Waerme EG"]


# --- NK-050: die Warmwassertrennung an der Anlage (Revision c1d47e93a806) ---

# Baut einen Bestand aus der Zeit vor NK-050 auf: ein Haus mit einer
# verbundenen Anlage, die Heizung und Warmwasser zugleich versorgt. Genau
# der Fall, den § 9 HeizkostenV meint -- und den das Programm bis hierher
# wie eine reine Heizung behandelt hat. Dann wandert die Datenbank nach vorn
# und meldet, was aus der Anlage geworden ist.
CODE_WARMWASSER_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="f3a9c05e8d72")

    db.session.execute(text("DELETE FROM heizungsanlagen"))
    db.session.execute(text("DELETE FROM properties WHERE id = 1"))
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.execute(text(
        "INSERT INTO heizungsanlagen (id, property_id, name, versorgt,"
        " verbrauchsanteil_prozent, sonderfall_70)"
        " VALUES (1, 1, 'Kessel', 'verbunden', 60, 0)"))
    db.session.execute(text(
        "INSERT INTO heizungsanlagen (id, property_id, name, versorgt,"
        " verbrauchsanteil_prozent, sonderfall_70)"
        " VALUES (2, 1, 'Hinterhaus', 'heizung', 70, 1)"))
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('heizungsanlagen')")).all()]

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('heizungsanlagen')")).all()]
    anlagen = [tuple(z) for z in db.session.execute(text(
        "SELECT name, versorgt, verbrauchsanteil_prozent, sonderfall_70,"
        " warmwasser_weg, warmwasser_kwh, warmwasser_volumen_m3,"
        " warmwasser_temperatur_c, brennstoff_menge, heizwert_kwh"
        " FROM heizungsanlagen ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'heizungsanlagen'")).scalar()

print(json.dumps({"spalten_vorher": spalten_vorher, "spalten": spalten,
                  "anlagen": anlagen, "stand": stand, "schema": schema}))
"""


def test_die_warmwasserwanderung_legt_die_sechs_spalten_an(tmp_path):
    """Die Felder des § 9 stehen danach an der Anlage, der Stempel auch."""
    datei = tmp_path / "warmwasser.db"
    stand = _lauf(CODE_WARMWASSER_WANDERUNG, datei, tmp_path)

    neu = ("warmwasser_weg", "warmwasser_kwh", "warmwasser_volumen_m3",
           "warmwasser_temperatur_c", "brennstoff_menge", "heizwert_kwh")
    for spalte in neu:
        assert spalte not in stand["spalten_vorher"]
        assert spalte in stand["spalten"]
    assert stand["stand"] == KOPFREVISION


def test_die_warmwasserwanderung_traegt_nichts_ein(tmp_path):
    """Auch die verbundene Anlage bleibt ohne Trennungsangaben.

    Der Grund ist derselbe wie bei e5b2c74f9a16 und f3a9c05e8d72: eine
    geratene Warmwassermenge verschoebe die naechste Abrechnung gegenueber
    der des Vorjahres, ohne dass jemand sie angeordnet haette. Was die
    Anlage vorher hatte -- Versorgungsart, Anteil, Sonderfall -- steht
    unveraendert da.
    """
    datei = tmp_path / "warmwasserbestand.db"
    stand = _lauf(CODE_WARMWASSER_WANDERUNG, datei, tmp_path)

    assert stand["anlagen"] == [
        ["Kessel", "verbunden", 60, 0, None, None, None, None, None, None],
        ["Hinterhaus", "heizung", 70, 1, None, None, None, None, None, None],
    ]


def test_die_warmwasserwanderung_setzt_ihre_drei_bedingungen(tmp_path):
    """Weg, Versorgungsart und Mengen werden in der Datenbank geprueft."""
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "warmwassercheck.db"
    stand = _lauf(CODE_WARMWASSER_WANDERUNG, datei, tmp_path)

    for name in ("ck_heizungsanlagen_ww_weg",
                 "ck_heizungsanlagen_ww_nur_verbunden",
                 "ck_heizungsanlagen_ww_mengen"):
        assert name in stand["schema"]

    verbindung = sqlite3.connect(datei)
    try:
        setzen = "UPDATE heizungsanlagen SET %s WHERE id = 1"
        # Einen vierten Weg gibt es nicht.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(setzen % "warmwasser_weg = 'gefuehlt'")
        # Die Mengen sind positiv oder gar nicht da.
        for daneben in ("warmwasser_kwh = 0", "warmwasser_kwh = -1",
                        "warmwasser_volumen_m3 = -0.5",
                        "brennstoff_menge = 0", "heizwert_kwh = -10"):
            with _pytest.raises(sqlite3.IntegrityError):
                verbindung.execute(setzen % daneben)
        # Unter zehn Grad gaebe die Formel eine negative Waermemenge her.
        for daneben in (10, 4):
            with _pytest.raises(sqlite3.IntegrityError):
                verbindung.execute(
                    setzen % ("warmwasser_temperatur_c = %d" % daneben))

        # Die verbundene Anlage darf alles davon tragen.
        verbindung.execute(setzen % (
            "warmwasser_weg = 'formel', warmwasser_volumen_m3 = 120,"
            " warmwasser_temperatur_c = 60, brennstoff_menge = 95000"))
        # Die reine Heizung nicht: zu trennen gibt es dort nichts.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "UPDATE heizungsanlagen SET warmwasser_weg = 'zaehler'"
                " WHERE id = 2")
    finally:
        verbindung.close()


def test_die_warmwasserwanderung_laesst_die_alten_bedingungen_stehen(tmp_path):
    """Der Neubau der Tabelle darf den Rahmen des § 7 Abs. 1 nicht verlieren.

    SQLite gibt reflektierte CHECK-Bedingungen nicht heraus. Ohne das
    ``copy_from`` in der Wanderung faende dieser Test eine Tabelle vor, in
    der ein Verbrauchsanteil von 200 vom Hundert durchginge -- und niemand
    haette es bemerkt, weil alle Tests gruen blieben.
    """
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "warmwasseraltecks.db"
    stand = _lauf(CODE_WARMWASSER_WANDERUNG, datei, tmp_path)

    for name in ("ck_heizungsanlagen_versorgt",
                 "ck_heizungsanlagen_verbrauchsanteil",
                 "ck_heizungsanlagen_sonderfall"):
        assert name in stand["schema"]

    verbindung = sqlite3.connect(datei)
    try:
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "UPDATE heizungsanlagen SET verbrauchsanteil_prozent = 200"
                " WHERE id = 1")
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "UPDATE heizungsanlagen SET versorgt = 'fernwaerme'"
                " WHERE id = 1")
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(
                "UPDATE heizungsanlagen SET sonderfall_70 = 1 WHERE id = 1")
    finally:
        verbindung.close()


def test_die_warmwasserwanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die sechs Spalten zurueck, die Anlagen bleiben.

    Und auch hier ueberleben die drei alten Bedingungen den Neubau: der
    Rueckweg baut die Tabelle genauso neu wie der Hinweg.
    """
    datei = tmp_path / "warmwasserzurueck.db"
    _lauf(CODE_WARMWASSER_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    db.session.execute(text(
        "UPDATE heizungsanlagen SET warmwasser_weg = 'zaehler',"
        " warmwasser_kwh = 15000, brennstoff_menge = 95000 WHERE id = 1"))
    db.session.commit()

    downgrade(revision="f3a9c05e8d72")

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('heizungsanlagen')")).all()]
    anlagen = [tuple(z) for z in db.session.execute(text(
        "SELECT name, versorgt, verbrauchsanteil_prozent, sonderfall_70"
        " FROM heizungsanlagen ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'heizungsanlagen'")).scalar()

print(json.dumps({"spalten": spalten, "anlagen": anlagen,
                  "stand": stand, "schema": schema}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "f3a9c05e8d72"
    for spalte in ("warmwasser_weg", "warmwasser_kwh", "warmwasser_volumen_m3",
                   "warmwasser_temperatur_c", "brennstoff_menge",
                   "heizwert_kwh"):
        assert spalte not in stand["spalten"]
    assert stand["anlagen"] == [
        ["Kessel", "verbunden", 60, 0],
        ["Hinterhaus", "heizung", 70, 1],
    ]
    for name in ("ck_heizungsanlagen_versorgt",
                 "ck_heizungsanlagen_verbrauchsanteil",
                 "ck_heizungsanlagen_sonderfall"):
        assert name in stand["schema"]


CODE_ZWISCHENABLESUNG_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="c1d47e93a806")

    db.session.execute(text("DELETE FROM meter_readings"))
    db.session.execute(text("DELETE FROM meters WHERE id = 1"))
    db.session.execute(text("DELETE FROM properties WHERE id = 1"))
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    kategorie = db.session.execute(text(
        "SELECT id FROM cost_categories WHERE betrkv_nr = 4 LIMIT 1")).scalar()
    db.session.execute(text(
        "INSERT INTO meters (id, property_id, category_id, meter_number,"
        " is_main_meter, has_dual_tariff, is_official)"
        " VALUES (1, 1, :k, 'W-1', 0, 0, 0)"), {"k": kategorie})
    for kennung, tag, wert in ((1, "2024-01-01", 100.0), (2, "2024-12-31", 900.0)):
        db.session.execute(text(
            "INSERT INTO meter_readings"
            " (id, meter_id, reading_date, value, is_official_invoice)"
            " VALUES (:i, 1, :t, :w, 0)"),
            {"i": kennung, "t": tag, "w": wert})
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('meter_readings')")).all()]

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('meter_readings')")).all()]
    staende = [tuple(z) for z in db.session.execute(text(
        "SELECT reading_date, value, ablesungsart"
        " FROM meter_readings ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'meter_readings'")).scalar()

print(json.dumps({"spalten_vorher": spalten_vorher, "spalten": spalten,
                  "staende": staende, "stand": stand, "schema": schema}))
"""


def test_die_zwischenablesungswanderung_legt_die_spalte_an(tmp_path):
    """Die Art steht danach am Stand, der Stempel auch."""
    datei = tmp_path / "zwischenablesung.db"
    stand = _lauf(CODE_ZWISCHENABLESUNG_WANDERUNG, datei, tmp_path)

    assert "ablesungsart" not in stand["spalten_vorher"]
    assert "ablesungsart" in stand["spalten"]
    assert stand["stand"] == KOPFREVISION


def test_die_zwischenablesungswanderung_gibt_dem_altbestand_die_ablesung(tmp_path):
    """Jeder Stand des Altbestands ist die gewoehnliche Ablesung.

    Der Grund ist derselbe wie bei den Wanderungen davor: eine Art, die
    diese Wanderung raete, wuerde beim naechsten Lauf nach Verbrauch
    verteilen -- die Zwischenablesung ist der einzige Messwert der Grenze
    zwischen zwei Mietverhaeltnissen, und den setzt, wer ihn macht.
    """
    datei = tmp_path / "zwischenablesungbestand.db"
    stand = _lauf(CODE_ZWISCHENABLESUNG_WANDERUNG, datei, tmp_path)

    assert stand["staende"] == [
        ["2024-01-01", 100.0, "ablesung"],
        ["2024-12-31", 900.0, "ablesung"],
    ]


def test_die_zwischenablesungswanderung_haelt_die_art_fest(tmp_path):
    """Zwei Arten gibt es, und die Datenbank prueft sie."""
    import sqlite3

    import pytest as _pytest

    datei = tmp_path / "zwischenablesungcheck.db"
    stand = _lauf(CODE_ZWISCHENABLESUNG_WANDERUNG, datei, tmp_path)

    assert "ck_meter_readings_ablesungsart" in stand["schema"]

    verbindung = sqlite3.connect(datei)
    try:
        setzen = "UPDATE meter_readings SET ablesungsart = '%s' WHERE id = 1"
        verbindung.execute(setzen % "zwischenablesung")
        verbindung.execute(setzen % "ablesung")
        # Eine dritte Art gibt es nicht.
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(setzen % "gefuehlt")
        with _pytest.raises(sqlite3.IntegrityError):
            verbindung.execute(setzen % "")
    finally:
        verbindung.close()


def test_die_zwischenablesungswanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die Spalte und den CHECK zurueck."""
    datei = tmp_path / "zwischenablesungzurueck.db"
    _lauf(CODE_ZWISCHENABLESUNG_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="c1d47e93a806")

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('meter_readings')")).all()]
    staende = [tuple(z) for z in db.session.execute(text(
        "SELECT reading_date, value FROM meter_readings ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"spalten": spalten, "staende": staende, "stand": stand}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "c1d47e93a806"
    assert "ablesungsart" not in stand["spalten"]
    assert stand["staende"] == [
        ["2024-01-01", 100.0],
        ["2024-12-31", 900.0],
    ]


CODE_FRIST_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="b8e2f41a90c3")

    # Der Bestand, an dem die Frist nachgerechnet wird: zwei Abrechnungen
    # desselben Mieters, einer davon mit dem Schalttag als Zeitraumende.
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (1, 1, 'EG links', 60.0, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (1, 1, 'Fristmieter', '2024-01-01')"))
    for kennung, ende in ((1, "2024-02-29"), (2, "2025-12-31")):
        db.session.execute(text(
            "INSERT INTO tenant_billing_reports"
            " (id, tenant_id, start_date, end_date, created_at)"
            " VALUES (:i, 1, '2024-01-01', :e, '2026-09-01')"),
            {"i": kennung, "e": ende})
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('tenant_billing_reports')")).all()]

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('tenant_billing_reports')")).all()]
    berichte = [tuple(z) for z in db.session.execute(text(
        "SELECT end_date, frist_ende, zugestellt_am"
        " FROM tenant_billing_reports ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'tenant_billing_reports'"
    )).scalar()

print(json.dumps({"spalten_vorher": spalten_vorher, "spalten": spalten,
                  "berichte": berichte, "stand": stand, "schema": schema}))
"""


def test_die_fristwanderung_legt_die_spalten_an(tmp_path):
    """Fristende und Zustelldatum stehen danach am Bericht."""
    datei = tmp_path / "frist.db"
    stand = _lauf(CODE_FRIST_WANDERUNG, datei, tmp_path)

    assert "frist_ende" not in stand["spalten_vorher"]
    assert "frist_ende" in stand["spalten"]
    assert "zugestellt_am" not in stand["spalten_vorher"]
    assert "zugestellt_am" in stand["spalten"]
    assert stand["stand"] == KOPFREVISION


def test_die_fristwanderung_rechnet_den_altbestand_nach(tmp_path):
    """AZ-Ende + 12 Monate, kalendergerecht (§ 188 Abs. 2 BGB).

    Der 29.02.2024 fuehrt zum 28.02.2025 -- die naive Rechnung
    ``date(end_date, '+1 year')`` von SQLite wuerde auf den 01.03.2025
    rollen, und genau darum laeuft die Nachrechnung in Python."""
    datei = tmp_path / "fristbestand.db"
    stand = _lauf(CODE_FRIST_WANDERUNG, datei, tmp_path)

    assert stand["berichte"] == [
        ["2024-02-29", "2025-02-28", None],
        ["2025-12-31", "2026-12-31", None],
    ]


def test_die_fristwanderung_zaemt_die_tuer_zu(tmp_path):
    """Jede Abrechnung hat ein Fristende -- NULL waere eine Luecke, keine
    Angabe. Das Zustelldatum bleibt dagegen optional."""
    datei = tmp_path / "fristnichtnull.db"
    stand = _lauf(CODE_FRIST_WANDERUNG, datei, tmp_path)

    assert "frist_ende DATE NOT NULL" in stand["schema"]
    assert "zugestellt_am DATE" in stand["schema"]


def test_die_fristwanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt beide Spalten zurueck."""
    datei = tmp_path / "fristzurueck.db"
    _lauf(CODE_FRIST_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="b8e2f41a90c3")

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('tenant_billing_reports')")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"spalten": spalten, "stand": stand}))
"""
    datei = tmp_path / "fristzurueck2.db"
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "b8e2f41a90c3"
    assert "frist_ende" not in stand["spalten"]
    assert "zugestellt_am" not in stand["spalten"]


# --- Die Dualtarif-Wanderung (NK-055) ----------------------------------------

CODE_DUALTARIF_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="c7e1a9f30d42")

    # Ein Altbestand ohne Tarifpreise: seine Rechnungen bleiben Einheitstarif.
    # Die Kategorien stammen aus dem Seed des ersten Starts; die IDs hier
    # sind bewusst hoch, um nicht mit ihm zu kollidieren.
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (500, 'Tarifhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO cost_invoices (id, category_id, property_id, amount,"
        " start_date, end_date)"
        " SELECT 9001, MIN(id), 500, 460.0, '2026-01-01', '2026-12-31'"
        " FROM cost_categories"))
    db.session.commit()

    spalten_vorher = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]
    preise = [tuple(z) for z in db.session.execute(text(
        "SELECT amount, preis_ht, preis_nt FROM cost_invoices"
        " ORDER BY id")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'cost_invoices'"
    )).scalar()

print(json.dumps({"spalten_vorher": spalten_vorher, "spalten": spalten,
                  "preise": preise, "stand": stand, "schema": schema}))
"""


def test_die_dualtarifwanderung_legt_die_preise_an(tmp_path):
    """preis_ht und preis_nt stehen danach an der Rechnung -- NULL beim Altbestand."""
    datei = tmp_path / "dualtarif.db"
    stand = _lauf(CODE_DUALTARIF_WANDERUNG, datei, tmp_path)

    assert "preis_ht" not in stand["spalten_vorher"]
    assert "preis_ht" in stand["spalten"]
    assert "preis_nt" not in stand["spalten_vorher"]
    assert "preis_nt" in stand["spalten"]
    # Der Altbestand hat keinen Preis je Tarif: aus einem NULL wird nichts geraten.
    assert stand["preise"] == [[460.0, None, None]]
    assert stand["stand"] == KOPFREVISION


def test_die_dualtarifwanderung_zaemt_sich_zu(tmp_path):
    """Beide Preise gehören zusammen und keines ist negativ."""
    datei = tmp_path / "dualtarifzaun.db"
    stand = _lauf(CODE_DUALTARIF_WANDERUNG, datei, tmp_path)

    assert "ck_cost_invoices_dualtarif_vollstaendig" in stand["schema"]
    assert "ck_cost_invoices_dualtarif_nichtnegativ" in stand["schema"]


def test_die_dualtarifwanderung_haelt_die_beiden_regeln_ein(tmp_path):
    """Ein Preis ohne seinen Partner und ein negativer Preis werden abgewiesen."""
    datei = tmp_path / "dualtarifregeln.db"
    _lauf(CODE_DUALTARIF_WANDERUNG, datei, tmp_path)
    code = """
import json
from sqlalchemy import text
import app as anwendung
from nebenkostenfix.models import db

fehler = []
with anwendung.app.app_context():
    for name, sql in (
        ("halb", "UPDATE cost_invoices SET preis_ht = 0.4 WHERE id = 9001"),
        ("negativ", "UPDATE cost_invoices SET preis_ht = -0.4, preis_nt = 0.3"
         " WHERE id = 9001"),
    ):
        try:
            db.session.execute(text(sql))
            db.session.commit()
        except Exception as ausnahme:
            db.session.rollback()
            fehler.append(name)

print(json.dumps({"fehler": fehler}))
"""
    stand = _lauf(code, datei, tmp_path)

    assert stand["fehler"] == ["halb", "negativ"]


def test_die_dualtarifwanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt beide Preise zurueck."""
    datei = tmp_path / "dualtarifzurueck.db"
    _lauf(CODE_DUALTARIF_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="c7e1a9f30d42")

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"spalten": spalten, "stand": stand}))
"""
    datei = tmp_path / "dualtarifzurueck2.db"
    stand = _lauf(code, datei, tmp_path)

    assert stand["stand"] == "c7e1a9f30d42"
    assert "preis_ht" not in stand["spalten"]
    assert "preis_nt" not in stand["spalten"]


CODE_VERSION_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="d4e6f8a90b12")

    # Der Altbestand: eine Abrechnung aus der Zeit vor der Versionstabelle.
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (1, 1, 'EG links', 60.0, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (1, 1, 'Versionsmieter', '2024-01-01')"))
    db.session.execute(text(
        "INSERT INTO tenant_billing_reports"
        " (id, tenant_id, start_date, end_date, created_at, frist_ende)"
        " VALUES (1, 1, '2024-01-01', '2024-12-31', '2026-09-01', '2025-12-31')"))
    db.session.commit()

    upgrade()

    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('billing_report_versions')")).all()]
    stand = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'billing_report_versions'"
    )).scalar()
    berichte = db.session.execute(
        text("SELECT COUNT(*) FROM tenant_billing_reports")).scalar()
    versionen = db.session.execute(
        text("SELECT COUNT(*) FROM billing_report_versions")).scalar()

print(json.dumps({"spalten": spalten, "stand": stand, "schema": schema,
                  "berichte": berichte, "versionen": versionen}))
"""


def test_die_versionstabelle_legt_sich_an(tmp_path):
    """Die Versionstabelle steht danach, der Altbestand bleibt ohne Version
    -- aus dem nichts zu raten ist derselbe Grundsatz wie bei der
    Heizkostenart; die Detailroute rechnet für ihn weiter live (D-59)."""
    datei = tmp_path / "versionen.db"
    stand = _lauf(CODE_VERSION_WANDERUNG, datei, tmp_path)

    for spalte in ("id", "report_id", "nummer", "eingangsdaten", "ergebnis",
                   "software_version", "regel_version", "erstellt_am",
                   "ersetzt_version_id"):
        assert spalte in stand["spalten"]
    assert stand["stand"] == KOPFREVISION
    assert "UNIQUE" in stand["schema"] and "uq_version_pro_abrechnung" in stand["schema"]
    assert stand["berichte"] == 1
    assert stand["versionen"] == 0


def test_die_versionstabelle_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die Tabelle ganz zurück."""
    datei = tmp_path / "versionenzurueck.db"
    _lauf(CODE_VERSION_WANDERUNG, datei, tmp_path)

    code = """
import json
from sqlalchemy import text
from flask_migrate import downgrade
import app as anwendung
from nebenkostenfix.models import db

with anwendung.app.app_context():
    downgrade(revision="d4e6f8a90b12")

    tabellen = [z[0] for z in db.session.execute(
        text("SELECT name FROM sqlite_master WHERE type = 'table'")).all()]

print(json.dumps({"tabellen": tabellen}))
"""
    stand = _lauf(code, datei, tmp_path)
    assert "billing_report_versions" not in stand["tabellen"]


CODE_ANREDE_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def spalten(tabelle):
    return [z[1] for z in db.session.execute(
        text(f"PRAGMA table_info('{tabelle}')")).all()]


with anwendung.app.app_context():
    downgrade(revision="670627ef0699")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (1, 1, 'EG links', 60.0, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (1, 1, 'Altmieter', '2024-01-01')"))
    db.session.execute(text("INSERT INTO vermieterdaten (id, name) VALUES (1, 'Erika')"))
    db.session.commit()
    vorher = spalten("tenants") + spalten("vermieterdaten")

    upgrade()
    nachher = spalten("tenants") + spalten("vermieterdaten")
    werte = [list(db.session.execute(text("SELECT name, anrede FROM tenants")).one()),
             list(db.session.execute(text("SELECT name, art FROM vermieterdaten")).one())]
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()

    downgrade(revision="670627ef0699")
    zurueck = spalten("tenants") + spalten("vermieterdaten")
    namen = [db.session.execute(text("SELECT name FROM tenants")).scalar(),
             db.session.execute(text("SELECT name FROM vermieterdaten")).scalar()]

print(json.dumps({"vorher": vorher, "nachher": nachher, "werte": werte,
                  "stand": stand, "zurueck": zurueck, "namen": namen}))
"""


def test_die_anredewanderung_legt_die_spalten_leer_an(tmp_path):
    """NK-264: Anrede und Art kommen leer dazu -- leer ist der bisherige
    Stand (neutraler Gruss, neutrale Saetze); der Rueckweg nimmt sie
    wieder weg und laesst die Zeilen stehen."""
    stand = _lauf(CODE_ANREDE_WANDERUNG, tmp_path / "anrede.db", tmp_path)

    assert "anrede" not in stand["vorher"] and "art" not in stand["vorher"]
    assert "anrede" in stand["nachher"] and "art" in stand["nachher"]
    assert stand["werte"] == [["Altmieter", None], ["Erika", None]]
    assert stand["stand"] == KOPFREVISION
    assert "anrede" not in stand["zurueck"] and "art" not in stand["zurueck"]
    assert stand["namen"] == ["Altmieter", "Erika"]


CODE_WECHSEL_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def spalten():
    return [z[1] for z in db.session.execute(
        text("PRAGMA table_info('meters')")).all()]


with anwendung.app.app_context():
    downgrade(revision="b4d8e2a61f37")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    kategorie = db.session.execute(text("SELECT MIN(id) FROM cost_categories")).scalar()
    db.session.execute(text(
        "INSERT INTO meters (id, property_id, category_id, meter_number,"
        " is_main_meter, has_dual_tariff, is_official)"
        " VALUES (1, 1, :k, 'W-1', 0, 0, 0)"), {"k": kategorie})
    db.session.commit()
    vorher = spalten()

    upgrade()
    nachher = spalten()
    werte = list(db.session.execute(text(
        "SELECT meter_number, ersetzt_id, geeicht_bis, ort FROM meters")).one())
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()

    downgrade(revision="b4d8e2a61f37")
    zurueck = spalten()
    nummer = db.session.execute(text("SELECT meter_number FROM meters")).scalar()

print(json.dumps({"vorher": vorher, "nachher": nachher, "werte": werte,
                  "stand": stand, "zurueck": zurueck, "nummer": nummer}))
"""


def test_die_wechselwanderung_legt_die_spalten_leer_an(tmp_path):
    """NK-258: Wechselverweis, Eichfrist und Ort kommen leer dazu -- leer
    heisst: jeder Zaehler steht fuer sich, wie bisher. Der Rueckweg nimmt
    sie wieder weg und laesst den Zaehler stehen."""
    stand = _lauf(CODE_WECHSEL_WANDERUNG, tmp_path / "wechsel.db", tmp_path)

    neu = {"ersetzt_id", "geeicht_bis", "ort"}
    assert not neu & set(stand["vorher"])
    assert neu <= set(stand["nachher"])
    assert stand["werte"] == ["W-1", None, None, None]
    assert stand["stand"] == KOPFREVISION
    assert not neu & set(stand["zurueck"])
    assert stand["nummer"] == "W-1"


CODE_SOLL_WANDERUNG = """
import json
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def tabellen():
    return [z[0] for z in db.session.execute(
        text("SELECT name FROM sqlite_master WHERE type='table'")).all()]


with anwendung.app.app_context():
    downgrade(revision="c7e1f94a2b05")
    vorher = tabellen()
    upgrade()
    nachher = tabellen()
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (1, 1, 'EG', 50, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (1, 1, 'Mieter', '2024-01-01')"))
    db.session.execute(text(
        "INSERT INTO vorauszahlung_soll (tenant_id, gueltig_ab, betrag)"
        " VALUES (1, '2024-01-01', 80)"))
    db.session.commit()
    abgewiesen = []
    for tag, betrag in (("2024-02-01", -1), ("2024-01-01", 90)):
        try:
            db.session.execute(text(
                "INSERT INTO vorauszahlung_soll (tenant_id, gueltig_ab, betrag)"
                " VALUES (1, :t, :b)"), {"t": tag, "b": betrag})
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            abgewiesen.append(tag)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    downgrade(revision="c7e1f94a2b05")
    zurueck = tabellen()

print(json.dumps({"vorher": "vorauszahlung_soll" in vorher,
                  "nachher": "vorauszahlung_soll" in nachher,
                  "abgewiesen": abgewiesen, "stand": stand,
                  "zurueck": "vorauszahlung_soll" in zurueck}))
"""


def test_die_sollwanderung_legt_die_tabelle_mit_pruefungen_an(tmp_path):
    """NK-261: die Tabelle kommt leer dazu -- ohne Soll kein Rueckstand, wie
    bisher. Negativer Betrag und doppelter Stichtag scheitern schon in der
    Datenbank; der Rueckweg nimmt die Tabelle wieder weg."""
    stand = _lauf(CODE_SOLL_WANDERUNG, tmp_path / "soll.db", tmp_path)

    assert stand["vorher"] is False and stand["nachher"] is True
    assert stand["abgewiesen"] == ["2024-02-01", "2024-01-01"]
    assert stand["stand"] == KOPFREVISION
    assert stand["zurueck"] is False


# Kostenart Nr. 11 heisst "Allgemeinstrom". Drei Haeuser in einer
# Datei: der Standardname wird umbenannt, ein eigener Name bleibt, und gibt es
# "Allgemeinstrom" schon, bleibt der alte Name stehen statt an UNIQUE zu
# scheitern.
CODE_ALLGEMEINSTROM = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

ALT = "Beleuchtung (Allgemeinstrom)"

def setze_nr11(name):
    db.session.execute(text("UPDATE cost_categories SET name = :n WHERE betrkv_nr = 11"),
                       {"n": name})
    db.session.commit()

def nr11():
    return sorted(z[0] for z in db.session.execute(
        text("SELECT name FROM cost_categories WHERE betrkv_nr = 11")).all())

ergebnis = {}
with anwendung.app.app_context():
    downgrade(revision="a8c4e2f61d93")
    setze_nr11(ALT)
    upgrade()
    ergebnis["standard"] = nr11()
    ergebnis["stand"] = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

    downgrade(revision="a8c4e2f61d93")
    ergebnis["zurueck"] = nr11()
    setze_nr11("Hausstrom")
    upgrade()
    ergebnis["eigener"] = nr11()

    downgrade(revision="a8c4e2f61d93")
    setze_nr11(ALT)
    db.session.execute(text(
        "INSERT INTO cost_categories (name, allocation_method, requires_meter, betrkv_nr)"
        " VALUES ('Allgemeinstrom', 'PER_SQM', 0, 11)"))
    db.session.commit()
    upgrade()
    ergebnis["kollision"] = nr11()

print(json.dumps(ergebnis))
"""


def test_die_allgemeinstromwanderung_benennt_nur_den_standardnamen_um(tmp_path):
    """im Bestand steht noch "Beleuchtung (Allgemeinstrom)", weil das
    Seed ueber die Nummer abgleicht und nie umbenennt. Die Wanderung zieht den
    Standardnamen nach; selbst vergebene Namen und ein schon vorhandenes
    "Allgemeinstrom" fasst sie nicht an."""
    stand = _lauf(CODE_ALLGEMEINSTROM, tmp_path / "strom.db", tmp_path)

    assert stand["standard"] == ["Allgemeinstrom"]
    assert stand["stand"] == KOPFREVISION
    assert stand["zurueck"] == ["Beleuchtung (Allgemeinstrom)"]
    assert stand["eigener"] == ["Hausstrom"]
    assert stand["kollision"] == ["Allgemeinstrom", "Beleuchtung (Allgemeinstrom)"]


CODE_ANSCHRIFTEN_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def spalten(tabelle):
    return [z[1] for z in db.session.execute(
        text(f"PRAGMA table_info('{tabelle}')")).all()]


with anwendung.app.app_context():
    downgrade(revision="e8b4a7c25f91")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (1, 1, 'EG links', 60.0, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (1, 1, 'Altmieter', '2024-01-01')"))
    db.session.execute(text("INSERT INTO vermieterdaten (id, name) VALUES (1, 'Erika')"))
    db.session.commit()
    vorher = spalten("tenants") + spalten("vermieterdaten")

    upgrade()
    nachher = spalten("tenants") + spalten("vermieterdaten")
    werte = list(db.session.execute(text(
        "SELECT anschrift, zustellanschrift FROM tenants")).one())
    werte.append(db.session.execute(text(
        "SELECT anschrift FROM vermieterdaten")).scalar())
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()

    # Mehrzeilig eintragen und wieder lesen: Text, nicht String(n).
    db.session.execute(text(
        "UPDATE tenants SET anschrift = 'Musterweg 1' || char(10) || '12345 Musterstadt'"))
    db.session.commit()
    mehrzeilig = db.session.execute(text("SELECT anschrift FROM tenants")).scalar()

    downgrade(revision="e8b4a7c25f91")
    zurueck = spalten("tenants") + spalten("vermieterdaten")
    namen = [db.session.execute(text("SELECT name FROM tenants")).scalar(),
             db.session.execute(text("SELECT name FROM vermieterdaten")).scalar()]

print(json.dumps({"vorher": vorher, "nachher": nachher, "werte": werte,
                  "stand": stand, "mehrzeilig": mehrzeilig,
                  "zurueck": zurueck, "namen": namen}))
"""


def test_die_anschriftenwanderung_legt_die_spalten_leer_an(tmp_path):
    """Phase 58 (Issue #35): drei Spalten kommen leer dazu.

    Leer ist der bisherige Stand: Im Bestand hat kein Mietverhaeltnis eine
    Anschrift, und eine Pflichtspalte haette jeden vorhandenen Mieter
    ausgesperrt. Mehrzeilig muss sie sein -- eine Anschrift auf einer Zeile
    ist keine. Der Rueckweg nimmt die Spalten wieder weg und laesst die
    Zeilen stehen.
    """
    stand = _lauf(CODE_ANSCHRIFTEN_WANDERUNG, tmp_path / "anschrift.db", tmp_path)

    for spalte in ("anschrift", "zustellanschrift"):
        assert spalte not in stand["vorher"]
        assert spalte in stand["nachher"]
    assert stand["werte"] == [None, None, None], (
        "Die Wanderung traegt Werte ein. Sie soll nur Spalten anlegen.")
    assert stand["mehrzeilig"] == "Musterweg 1\n12345 Musterstadt"
    assert stand["stand"] == KOPFREVISION
    assert "anschrift" not in stand["zurueck"]
    assert stand["namen"] == ["Altmieter", "Erika"]


CODE_SCHLUESSEL_WANDERUNG = """
import json
from sqlalchemy import inspect, text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def tabellen():
    return sorted(inspect(db.engine).get_table_names())


with anwendung.app.app_context():
    downgrade(revision="f2a6c8b4d013")
    vorher = tabellen()
    db.session.execute(text(
        "INSERT INTO users (id, username, password_hash, is_active, created_at)"
        " VALUES (1, 'verwalter', 'kein-echter-hash', 1, '2026-01-01 00:00:00')"))
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (1, 'Altbau', 0)"))
    db.session.commit()

    upgrade()
    nachher = tabellen()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    zeilen = db.session.execute(text("SELECT COUNT(*) FROM api_schluessel")).scalar()
    spalten = [z[1] for z in db.session.execute(
        text("PRAGMA table_info('api_schluessel')")).all()]

    db.session.execute(text(
        "INSERT INTO api_schluessel (user_id, name, hash, umfang, angelegt_am)"
        " VALUES (1, 'Probe', :h, 'lesen', '2026-01-02 00:00:00')"), {"h": "a" * 64})
    db.session.commit()
    doppelt_abgelehnt = False
    try:
        db.session.execute(text(
            "INSERT INTO api_schluessel (user_id, name, hash, umfang, angelegt_am)"
            " VALUES (1, 'Zweiter', :h, 'lesen', '2026-01-02 00:00:00')"), {"h": "a" * 64})
        db.session.commit()
    except Exception:
        db.session.rollback()
        doppelt_abgelehnt = True

    downgrade(revision="f2a6c8b4d013")
    zurueck = tabellen()
    bestand = [db.session.execute(text("SELECT username FROM users")).scalar(),
               db.session.execute(text("SELECT name FROM properties")).scalar()]

print(json.dumps({"vorher": vorher, "nachher": nachher, "stand": stand,
                  "zeilen": zeilen, "spalten": spalten,
                  "doppelt_abgelehnt": doppelt_abgelehnt,
                  "zurueck": zurueck, "bestand": bestand}))
"""


def test_die_schluesselwanderung_laesst_den_altbestand_in_ruhe(tmp_path):
    """PR #48: die Tabelle ``api_schluessel`` kommt leer dazu.

    Konten und Bestand aus der Zeit davor bleiben, wie sie waren; ein
    Schluesselwert darf nur einmal vorkommen. Der Rueckweg nimmt nur die
    neue Tabelle weg, Konto und Haus stehen danach noch da.
    """
    stand = _lauf(CODE_SCHLUESSEL_WANDERUNG, tmp_path / "schluessel.db", tmp_path)

    assert "api_schluessel" not in stand["vorher"]
    assert "api_schluessel" in stand["nachher"]
    assert stand["stand"] == KOPFREVISION
    assert stand["zeilen"] == 0, "Die Wanderung traegt Schluessel ein."
    assert set(stand["spalten"]) == {
        "id", "user_id", "name", "hash", "umfang", "angelegt_am",
        "zuletzt_benutzt_am"}
    assert stand["doppelt_abgelehnt"], "Derselbe Hash ging zweimal hinein."
    assert "api_schluessel" not in stand["zurueck"]
    assert stand["bestand"] == ["verwalter", "Altbau"]


CODE_EINSPIELEN_VOR_SCHLUESSELN = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import ApiSchluessel, User, db

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="f2a6c8b4d013")
    db.session.execute(text(
        "INSERT INTO users (id, username, password_hash, is_active, created_at)"
        " VALUES (1, 'verwalter', 'kein-echter-hash', 1, '2026-01-01 00:00:00')"))
    db.session.execute(text(
        "INSERT INTO properties (name, is_standalone) VALUES ('Musterhaus', 0)"))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text(
        "INSERT INTO properties (name, is_standalone) VALUES ('Nach dem Update', 0)"))
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    schluessel = ApiSchluessel.query.count()   # die Tabelle muss wieder da sein
    konten = [u.username for u in User.query.all()]
    haeuser = [z[0] for z in db.session.execute(text("SELECT name FROM properties")).all()]
print(json.dumps({"stand": stand, "bericht": bericht, "schluessel": schluessel,
                  "konten": konten, "haeuser": haeuser}))
"""


def test_eine_sicherung_von_vor_den_schluesseln_laesst_sich_einspielen(tmp_path):
    """PR #48: ein Archiv von vor ``db48fb4e8716`` kommt ganz zurueck.

    Nach dem Einspielen steht die Anwendung wieder auf dem Kopf, die Tabelle
    ``api_schluessel`` ist da und leer, Konto und Haus aus der Sicherung
    sind zurueck, das Haus von nach dem Update ist weg.
    """
    ergebnis = _lauf(CODE_EINSPIELEN_VOR_SCHLUESSELN, tmp_path / "vor.db", tmp_path)

    assert ergebnis["bericht"]["alembic_revision"] == "f2a6c8b4d013"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["schluessel"] == 0
    assert ergebnis["konten"] == ["verwalter"]
    assert ergebnis["haeuser"] == ["Musterhaus"]


CODE_MENGEN_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def spalten():
    return [z[1] for z in db.session.execute(
        text("PRAGMA table_info('cost_invoices')")).all()]


with anwendung.app.app_context():
    downgrade(revision="c2e7b9a41d06")
    vorher = spalten()
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (510, 'Mengenhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO cost_invoices (id, category_id, property_id, amount,"
        " start_date, end_date, grundpreis)"
        " SELECT 9101, MIN(id), 510, 812.34, '2025-01-01', '2025-12-31', 96.5"
        " FROM cost_categories"))
    db.session.commit()

    upgrade()
    nachher = spalten()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    zeile = list(db.session.execute(text(
        "SELECT amount, grundpreis, menge_kwh FROM cost_invoices WHERE id = 9101")).one())
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'cost_invoices'")).scalar()

    negativ_abgelehnt = False
    try:
        db.session.execute(text("UPDATE cost_invoices SET menge_kwh = -1 WHERE id = 9101"))
        db.session.commit()
    except Exception:
        db.session.rollback()
        negativ_abgelehnt = True
    db.session.execute(text("UPDATE cost_invoices SET menge_kwh = 5000.5 WHERE id = 9101"))
    db.session.commit()
    gesetzt = db.session.execute(text(
        "SELECT menge_kwh FROM cost_invoices WHERE id = 9101")).scalar()

    downgrade(revision="c2e7b9a41d06")
    zurueck = spalten()
    rest = list(db.session.execute(text(
        "SELECT amount, grundpreis FROM cost_invoices WHERE id = 9101")).one())

print(json.dumps({"vorher": vorher, "nachher": nachher, "stand": stand,
                  "zeile": [float(x) if x is not None else None for x in zeile],
                  "schema": schema, "negativ_abgelehnt": negativ_abgelehnt,
                  "gesetzt": float(gesetzt), "zurueck": zurueck,
                  "rest": [float(x) for x in rest]}))
"""


def test_die_mengenwanderung_laesst_den_altbestand_in_ruhe(tmp_path):
    """``menge_kwh`` kommt leer dazu; Betrag und Grundpreis bleiben, wie sie waren.

    Eine negative Menge weist die Datenbank ab. Der Rueckweg nimmt nur die
    neue Spalte weg, die Rechnung steht danach unveraendert da.
    """
    stand = _lauf(CODE_MENGEN_WANDERUNG, tmp_path / "menge.db", tmp_path)

    assert "menge_kwh" not in stand["vorher"]
    assert "menge_kwh" in stand["nachher"]
    assert stand["stand"] == KOPFREVISION
    assert stand["zeile"] == [812.34, 96.5, None]
    assert "ck_cost_invoices_menge_kwh_nichtnegativ" in stand["schema"]
    assert stand["negativ_abgelehnt"], "Eine negative Menge ging hinein."
    assert stand["gesetzt"] == 5000.5
    assert "menge_kwh" not in stand["zurueck"]
    assert stand["rest"] == [812.34, 96.5]


CODE_EINSPIELEN_VOR_MENGE = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import CostInvoice, db

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="c2e7b9a41d06")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (511, 'Musterhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO cost_invoices (id, category_id, property_id, amount,"
        " start_date, end_date)"
        " SELECT 9102, MIN(id), 511, 640.0, '2025-01-01', '2025-12-31'"
        " FROM cost_categories"))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text(
        "UPDATE cost_invoices SET amount = 1.0, menge_kwh = 99 WHERE id = 9102"))
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    rechnung = CostInvoice.query.get(9102)   # das Modell liest die neue Spalte
    zeile = [float(rechnung.amount), rechnung.menge_kwh]
print(json.dumps({"stand": stand, "bericht": bericht, "zeile": zeile}))
"""


def test_eine_sicherung_von_vor_der_menge_laesst_sich_einspielen(tmp_path):
    """Ein Archiv von vor ``c5e2a8f4d6b1`` kommt ganz zurueck.

    Nach dem Einspielen steht die Anwendung wieder auf dem Kopf, die
    Rechnung hat ihren alten Betrag und keine Menge.
    """
    ergebnis = _lauf(CODE_EINSPIELEN_VOR_MENGE, tmp_path / "vormenge.db", tmp_path)

    assert ergebnis["bericht"]["alembic_revision"] == "c2e7b9a41d06"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["zeile"] == [640.0, None]


def test_prozentmigration_erhaelt_profile_und_prueft_anteile(tmp_path):
    datei = tmp_path / 'prozent.db'
    stand = _lauf('''
import json
import app as anwendung
from flask_migrate import downgrade, upgrade
from sqlalchemy import text
from nebenkostenfix.models import db
with anwendung.app.app_context():
    downgrade(revision="db48fb4e8716")
    db.session.execute(text("INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type) VALUES (1, 1, 'personen')"))
    db.session.commit()
    upgrade()
    zeile = db.session.execute(text("SELECT billing_type, percentage FROM tenant_cost_profiles")).one()
    print(json.dumps(list(zeile)))
''', datei, tmp_path)
    assert stand == ['personen', None]

    import sqlite3
    import pytest
    with sqlite3.connect(datei) as verbindung:
        for art, prozent in [('prozent', None), ('prozent', -1),
                             ('prozent', 101), ('qm', 30)]:
            with pytest.raises(sqlite3.IntegrityError):
                verbindung.execute(
                    'INSERT INTO tenant_cost_profiles '
                    '(tenant_id, category_id, billing_type, percentage) VALUES (1, 1, ?, ?)',
                    (art, prozent))
        verbindung.execute(
            "INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type, percentage) "
            "VALUES (1, 1, 'prozent', 30.25)")
        verbindung.commit()
    # Rückbau darf eine aktive Vereinbarung nicht in eine andere Umlage umdeuten.
    ergebnis = subprocess.run(
        [sys.executable, '-c', '''
import app as anwendung
from flask_migrate import downgrade
with anwendung.app.app_context():
    downgrade(revision="db48fb4e8716")
'''], cwd=WURZEL, env=_umgebung(datei, tmp_path),
        capture_output=True, text=True, timeout=180)
    assert ergebnis.returncode != 0
    assert 'prozentualen Kostenprofile' in ergebnis.stderr
    with sqlite3.connect(datei) as verbindung:
        assert verbindung.execute(
            "SELECT percentage FROM tenant_cost_profiles WHERE billing_type = 'prozent'"
        ).fetchone() == (30.25,)


def test_heizkostenv_bestaetigung_migriert_ohne_stillschweigende_zustimmung(tmp_path):
    stand = _lauf('''
import json
import app as anwendung
from flask_migrate import downgrade, upgrade
from sqlalchemy import text
from nebenkostenfix.models import db
with anwendung.app.app_context():
    downgrade(revision="a6d8f1c3b902")
    db.session.execute(text("INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type, percentage) VALUES (1, 1, 'prozent', 30.25), (2, 1, 'qm', NULL)"))
    db.session.commit()
    upgrade()
    vorher = [list(r) for r in db.session.execute(text("SELECT billing_type, percentage, heizkostenv_bestaetigt FROM tenant_cost_profiles ORDER BY id"))]
    db.session.execute(text("UPDATE tenant_cost_profiles SET heizkostenv_bestaetigt = 1 WHERE billing_type = 'prozent'"))
    db.session.commit()
    downgrade(revision="a6d8f1c3b902")
    upgrade()
    nachher = [list(r) for r in db.session.execute(text("SELECT billing_type, percentage, heizkostenv_bestaetigt FROM tenant_cost_profiles ORDER BY id"))]
    print(json.dumps({'vorher': vorher, 'nachher': nachher}))
''', tmp_path / 'heizkostenv.db', tmp_path)
    erwartet = [['prozent', 30.25, 0], ['qm', None, 0]]
    assert stand == {'vorher': erwartet, 'nachher': erwartet}


# ---------------------------------------------------------------------------
# #52: ``fc8938938dce`` legt die Tabellen der angemeldeten Geraete an

# Die Testdatenbank entsteht mit create_all(), und der Abgleich mit dem
# gewanderten Schema sieht AUTOINCREMENT nicht. Hier wandert sie wirklich.
CODE_GERAETE_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db

TABELLEN = ("geraete", "geraete_ersetzt", "geraete_codes")

def tabellen():
    return sorted(z[0] for z in db.session.execute(text(
        "SELECT name FROM sqlite_master WHERE type = 'table'")).all())

def spalten(tabelle):
    return [z[1] for z in db.session.execute(
        text(f"PRAGMA table_info('{tabelle}')")).all()]

def sequenz():
    # sqlite_sequence gibt es erst, wenn eine Tabelle AUTOINCREMENT hat.
    if "sqlite_sequence" not in tabellen():
        return None
    return db.session.execute(text(
        "SELECT seq FROM sqlite_sequence WHERE name = 'geraete'")).scalar()

with anwendung.app.app_context():
    downgrade(revision="db48fb4e8716")

    # Der Bestand: ein Konto mit einem Zugriffsschluessel.
    db.session.execute(text(
        "INSERT INTO users (id, username, password_hash, is_active, created_at)"
        " VALUES (1, 'vermieter', 'x', 1, '2026-11-01')"))
    db.session.execute(text(
        "INSERT INTO api_schluessel (id, user_id, name, hash, umfang, angelegt_am)"
        " VALUES (1, 1, 'Tabelle', :h, 'lesen', '2026-11-01')"), {"h": "a" * 64})
    db.session.commit()
    vorher = [t for t in TABELLEN if t in tabellen()]

    upgrade()

    nachher = {t: spalten(t) for t in TABELLEN if t in tabellen()}
    schema = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'geraete'")).scalar()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()

    # Ein Geraet anlegen, damit sqlite_sequence eine Zeile fuer geraete hat.
    db.session.execute(text(
        "INSERT INTO geraete (user_id, name, hash, sitzung, angelegt_am, zuletzt_benutzt_am)"
        " VALUES (1, 'Notebook', :h, :s, '2026-11-02', '2026-11-02')"),
        {"h": "b" * 64, "s": "c" * 32})
    db.session.commit()
    sequenz_nachher = sequenz()

    downgrade(revision="db48fb4e8716")
    zurueck = [t for t in TABELLEN if t in tabellen()]
    sequenz_zurueck = sequenz()
    bestand = [db.session.execute(text("SELECT username FROM users")).scalar(),
               db.session.execute(text("SELECT name FROM api_schluessel")).scalar()]
    stand_zurueck = db.session.execute(
        text("SELECT version_num FROM alembic_version")).scalar()

print(json.dumps({"vorher": vorher, "nachher": nachher, "schema": schema,
                  "stand": stand, "sequenz": sequenz_nachher, "zurueck": zurueck,
                  "sequenz_zurueck": sequenz_zurueck, "bestand": bestand,
                  "stand_zurueck": stand_zurueck}))
"""


def test_die_geraetewanderung_legt_die_drei_tabellen_an(tmp_path):
    """#52 (Review): Die Sitzung merkt sich das Geraet ueber einen
    Zufallswert (``sitzung``, eindeutig), nicht ueber die Nummer: Eine aeltere
    Sicherung bringt den Zaehler zurueck (Review zu #57). AUTOINCREMENT bleibt
    trotzdem, damit eine Nummer nach dem Loeschen nicht gleich wiederkommt.
    Beides steht nur im gewanderten Schema, nicht in dem aus create_all()."""
    stand = _lauf(CODE_GERAETE_WANDERUNG, tmp_path / "geraete.db", tmp_path)
    assert stand["vorher"] == []
    assert set(stand["nachher"]) == {"geraete", "geraete_ersetzt", "geraete_codes"}
    for spalte in ("id", "user_id", "name", "hash", "sitzung", "angelegt_am",
                   "zuletzt_benutzt_am"):
        assert spalte in stand["nachher"]["geraete"]
    assert stand["nachher"]["geraete_ersetzt"] == ["hash", "geraet_id", "ersetzt_am"]
    assert stand["nachher"]["geraete_codes"] == ["hash", "zweck", "geraet_id", "gueltig_bis"]
    assert "AUTOINCREMENT" in stand["schema"]
    assert "UNIQUE (hash)" in stand["schema"]
    assert "UNIQUE (sitzung)" in stand["schema"]
    assert stand["stand"] == KOPFREVISION
    assert stand["sequenz"] == 1


def test_die_geraetewanderung_laesst_sich_zurueckdrehen(tmp_path):
    """downgrade() nimmt die drei Tabellen samt Zaehler zurueck. Konto und
    Zugriffsschluessel bleiben."""
    stand = _lauf(CODE_GERAETE_WANDERUNG, tmp_path / "geraete.db", tmp_path)
    assert stand["zurueck"] == []
    assert stand["sequenz_zurueck"] is None
    assert stand["bestand"] == ["vermieter", "Tabelle"]
    assert stand["stand_zurueck"] == "db48fb4e8716"


def test_sicherung_vor_prozentumlage_wird_auf_neuen_kopf_aktualisiert(tmp_path):
    """Eine echte 0.21-Sicherung erhält Profile und durchläuft beide eigenen Schritte."""
    stand = _lauf('''
import json, os
from datetime import date
from pathlib import Path
from sqlalchemy import inspect, text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import Apartment, CostCategory, Geraet, Property, Tenant, User, db

with anwendung.app.app_context():
    downgrade(revision="fc8938938dce")
    haus = Property(name="Altbau", is_standalone=False)
    nutzer = User(username="verwalter", password_hash="kein-echter-hash")
    db.session.add_all([haus, nutzer])
    db.session.flush()
    # Altes Schema: die Wohnung per SQL, nicht ueber das Modell -- das Modell
    # kennt Spalten des Kopfs (etwa heizung_gmodg), die es hier noch nicht gibt.
    wohnung_id = db.session.execute(text(
        "INSERT INTO apartments (property_id, name, sqm, is_active)"
        " VALUES (:haus, 'Wohnung A', 60, 1) RETURNING id"), {"haus": haus.id}).scalar()
    mieter = Tenant(apartment_id=wohnung_id, name="Altpartei", move_in_date=date(2024, 1, 1))
    db.session.add(mieter)
    db.session.flush()
    kat = CostCategory.query.filter_by(betrkv_nr=1).first()
    db.session.execute(text(
        "INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type)"
        " VALUES (:mieter, :kat, 'personen')"), {"mieter": mieter.id, "kat": kat.id})
    db.session.add(Geraet(user_id=nutzer.id, name="Notebook", hash="a" * 64))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, Path(os.environ["DATA_DIR"]) / "sicherungen")

    upgrade()
    geraete_nach_upgrade = Geraet.query.count()
    db.session.execute(text(
        "UPDATE tenant_cost_profiles SET billing_type = 'prozent', percentage = 30.25"))
    db.session.add(Property(name="Nach dem Update", is_standalone=False))
    db.session.commit()

    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    revision = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    profile = [list(r) for r in db.session.execute(text(
        "SELECT billing_type, percentage, heizkostenv_bestaetigt FROM tenant_cost_profiles"))]
    haeuser = [p.name for p in Property.query.all()]
    mieter = [t.name for t in Tenant.query.all()]
    konten = [u.username for u in User.query.all()]
    tabellen = inspect(db.engine).get_table_names()
    geraete_nach_einspielen = Geraet.query.count()

print(json.dumps({"bericht": bericht, "revision": revision, "profile": profile,
    "haeuser": haeuser, "mieter": mieter, "konten": konten, "tabellen": tabellen,
    "geraete_nach_upgrade": geraete_nach_upgrade,
    "geraete_nach_einspielen": geraete_nach_einspielen}))
''', tmp_path / 'vor-prozent.db', tmp_path)
    assert stand['bericht']['alembic_revision'] == 'fc8938938dce'
    assert stand['bericht']['schemastand_nachher'] == stand['revision'] == KOPFREVISION
    assert stand['profile'] == [['personen', None, 0]]
    assert stand['haeuser'] == ['Altbau']
    assert stand['mieter'] == ['Altpartei']
    assert stand['konten'] == ['verwalter']
    assert {'geraete', 'geraete_ersetzt', 'geraete_codes'} <= set(stand['tabellen'])
    assert stand['geraete_nach_upgrade'] == 1
    # Das Einspielen meldet Geräte gemäß der Sicherheitsregel von 0.21 ab.
    assert stand['geraete_nach_einspielen'] == 0


CODE_CO2_DIREKT_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def einfuegen(sql):
    try:
        db.session.execute(text(sql))
        db.session.commit()
        return True
    except Exception:
        db.session.rollback()
        return False


with anwendung.app.app_context():
    downgrade(revision="c5e2a8f4d6b1")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (520, 'Etagenhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (5201, 520, 'EG', 50, 1)"))
    db.session.execute(text(
        "INSERT INTO cost_invoices (id, category_id, property_id, apartment_id,"
        " amount, start_date, end_date)"
        " SELECT 9201, MIN(id), 520, 5201, 700.5, '2025-01-01', '2025-12-31'"
        " FROM cost_categories"))
    db.session.commit()
    vorher_abgelehnt = not einfuegen(
        "UPDATE cost_invoices SET co2_kosten = 60, co2_emission_kg = 950"
        " WHERE id = 9201")

    upgrade()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    zeile = [float(db.session.execute(text(
        "SELECT amount FROM cost_invoices WHERE id = 9201")).scalar())]
    nachher_erlaubt = einfuegen(
        "UPDATE cost_invoices SET co2_kosten = 60, co2_emission_kg = 950"
        " WHERE id = 9201")
    ohne_wohnung_abgelehnt = not einfuegen(
        "INSERT INTO cost_invoices (id, category_id, property_id, amount,"
        " start_date, end_date, co2_kosten, co2_emission_kg)"
        " SELECT 9202, MIN(id), 520, 10, '2025-01-01', '2025-12-31', 1, 1"
        " FROM cost_categories")

    rueckweg_gesperrt = False
    try:
        downgrade(revision="c5e2a8f4d6b1")
    except (Exception, SystemExit):
        # flask_migrate meldet den Abbruch und beendet mit SystemExit.
        db.session.rollback()
        rueckweg_gesperrt = db.session.execute(text(
            "SELECT version_num FROM alembic_version")).scalar() == "d4b7e2a9c013"
    db.session.execute(text(
        "UPDATE cost_invoices SET co2_kosten = NULL, co2_emission_kg = NULL"
        " WHERE id = 9201"))
    db.session.commit()
    downgrade(revision="c5e2a8f4d6b1")
    zurueck = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    rest = float(db.session.execute(text(
        "SELECT amount FROM cost_invoices WHERE id = 9201")).scalar())

print(json.dumps({"vorher_abgelehnt": vorher_abgelehnt, "stand": stand,
                  "zeile": zeile, "nachher_erlaubt": nachher_erlaubt,
                  "ohne_wohnung_abgelehnt": ohne_wohnung_abgelehnt,
                  "rueckweg_gesperrt": rueckweg_gesperrt,
                  "zurueck": zurueck, "rest": rest}))
"""


def test_co2_an_wohnungsrechnungen_wandert_ohne_verlust(tmp_path):
    """CO2-Angaben gehen nach der Wanderung auch an Wohnungsrechnungen.

    Der Rueckweg bricht ab, solange eine solche Rechnung CO2-Angaben traegt;
    danach laeuft er durch, und der Altbestand steht unveraendert da.
    """
    stand = _lauf(CODE_CO2_DIREKT_WANDERUNG, tmp_path / "co2direkt.db", tmp_path)

    assert stand["vorher_abgelehnt"]
    assert stand["stand"] == KOPFREVISION
    assert stand["zeile"] == [700.5]
    assert stand["nachher_erlaubt"]
    assert stand["ohne_wohnung_abgelehnt"]
    assert stand["rueckweg_gesperrt"]
    assert stand["zurueck"] == "c5e2a8f4d6b1"
    assert stand["rest"] == 700.5


CODE_EINSPIELEN_VOR_CO2_DIREKT = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import CostInvoice, db

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="c5e2a8f4d6b1")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (521, 'Musterhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO cost_invoices (id, category_id, property_id, amount,"
        " start_date, end_date, menge_kwh)"
        " SELECT 9203, MIN(id), 521, 640.0, '2025-01-01', '2025-12-31', 12"
        " FROM cost_categories"))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text("UPDATE cost_invoices SET amount = 1.0 WHERE id = 9203"))
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    rechnung = CostInvoice.query.get(9203)
    zeile = [float(rechnung.amount), float(rechnung.menge_kwh), rechnung.co2_kosten]
print(json.dumps({"stand": stand, "bericht": bericht, "zeile": zeile}))
"""


def test_eine_sicherung_von_vor_co2_direkt_laesst_sich_einspielen(tmp_path):
    """Ein Archiv von vor ``d4b7e2a9c013`` kommt ganz zurueck."""
    ergebnis = _lauf(CODE_EINSPIELEN_VOR_CO2_DIREKT, tmp_path / "vorco2.db", tmp_path)

    assert ergebnis["bericht"]["alembic_revision"] == "c5e2a8f4d6b1"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["zeile"] == [640.0, 12.0, None]


CODE_FERNABLESBAR_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def einfuegen(sql):
    try:
        db.session.execute(text(sql))
        db.session.commit()
        return True
    except Exception:
        db.session.rollback()
        return False


with anwendung.app.app_context():
    downgrade(revision="d4b7e2a9c013")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (530, 'Verteilerhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (5301, 530, 'EG', 50, 1)"))
    db.session.execute(text(
        "INSERT INTO meters (id, category_id, property_id, apartment_id,"
        " is_main_meter, meter_number, has_dual_tariff, is_official, ort)"
        " SELECT 7301, MIN(id), 530, 5301, 0, 'HKV-530', 0, 0, 'Bad'"
        " FROM cost_categories"))
    db.session.commit()

    upgrade()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    zeile = list(db.session.execute(text(
        "SELECT meter_number, ort, apartment_id, fernablesbar FROM meters"
        " WHERE id = 7301")).one())
    ja_erlaubt = einfuegen("UPDATE meters SET fernablesbar = 'ja' WHERE id = 7301")
    falsch_abgelehnt = not einfuegen(
        "UPDATE meters SET fernablesbar = 'vielleicht' WHERE id = 7301")

    rueckweg_gesperrt = False
    try:
        downgrade(revision="d4b7e2a9c013")
    except (Exception, SystemExit):
        db.session.rollback()
        rueckweg_gesperrt = db.session.execute(text(
            "SELECT fernablesbar FROM meters WHERE id = 7301")).scalar() == "ja"
    db.session.execute(text("UPDATE meters SET fernablesbar = 'unbekannt' WHERE id = 7301"))
    db.session.commit()
    downgrade(revision="d4b7e2a9c013")
    zurueck = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    rest = list(db.session.execute(text(
        "SELECT meter_number, ort, apartment_id FROM meters WHERE id = 7301")).one())

print(json.dumps({"stand": stand, "zeile": zeile, "ja_erlaubt": ja_erlaubt,
                  "falsch_abgelehnt": falsch_abgelehnt,
                  "rueckweg_gesperrt": rueckweg_gesperrt,
                  "zurueck": zurueck, "rest": rest}))
"""


def test_fernablesbar_an_zaehlern_wandert_ohne_verlust(tmp_path):
    """Bestandszaehler bekommen „unbekannt“; nur drei Werte sind erlaubt.

    Der Rueckweg bricht ab, solange ein Zaehler eine Angabe traegt (sonst
    ginge sie still verloren); danach laeuft er durch, und der Altbestand
    steht unveraendert da.
    """
    stand = _lauf(CODE_FERNABLESBAR_WANDERUNG, tmp_path / "fernablesbar.db", tmp_path)

    assert stand["stand"] == KOPFREVISION
    assert stand["zeile"] == ["HKV-530", "Bad", 5301, "unbekannt"]
    assert stand["ja_erlaubt"]
    assert stand["falsch_abgelehnt"]
    assert stand["rueckweg_gesperrt"]
    assert stand["zurueck"] == "d4b7e2a9c013"
    assert stand["rest"] == ["HKV-530", "Bad", 5301]


CODE_EINSPIELEN_VOR_FERNABLESBAR = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import Meter, db

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="d4b7e2a9c013")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (531, 'Musterhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO meters (id, category_id, property_id, is_main_meter,"
        " meter_number, has_dual_tariff, is_official)"
        " SELECT 7311, MIN(id), 531, 0, 'WMZ-531', 0, 0 FROM cost_categories"))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text("UPDATE meters SET meter_number = 'X' WHERE id = 7311"))
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    zaehler = Meter.query.get(7311)
    zeile = [zaehler.meter_number, zaehler.fernablesbar]
print(json.dumps({"stand": stand, "bericht": bericht, "zeile": zeile}))
"""


def test_eine_sicherung_von_vor_fernablesbar_laesst_sich_einspielen(tmp_path):
    """Ein Archiv von vor ``e6f1a3b8c924`` kommt ganz zurueck."""
    ergebnis = _lauf(CODE_EINSPIELEN_VOR_FERNABLESBAR, tmp_path / "vorfern.db", tmp_path)

    assert ergebnis["bericht"]["alembic_revision"] == "d4b7e2a9c013"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["zeile"] == ["WMZ-531", "unbekannt"]


CODE_NACHBERECHNUNG_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


def ausfuehren(sql):
    try:
        db.session.execute(text(sql))
        db.session.commit()
        return True
    except Exception:
        db.session.rollback()
        return False


with anwendung.app.app_context():
    downgrade(revision="f2c8a1d7b350")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (540, 'Vorbehaltshaus', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (5401, 540, 'OG', 50, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (5402, 5401, 'Mieter Probe', '2024-01-01')"))
    db.session.execute(text(
        "INSERT INTO tenant_billing_reports"
        " (id, tenant_id, start_date, end_date, created_at, frist_ende, document_path)"
        " VALUES (5403, 5402, '2025-01-01', '2025-12-31', '2026-02-01',"
        " '2026-12-31', 'probe/alt.pdf')"))
    db.session.commit()

    upgrade()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    zeile = list(db.session.execute(text(
        "SELECT tenant_id, start_date, end_date, document_path, art, ursprung_id"
        " FROM tenant_billing_reports WHERE id = 5403")).one())
    nach_erlaubt = ausfuehren(
        "INSERT INTO tenant_billing_reports"
        " (id, tenant_id, start_date, end_date, created_at, frist_ende, art, ursprung_id)"
        " VALUES (5404, 5402, '2025-01-01', '2025-12-31', '2026-06-01',"
        " '2026-12-31', 'nachberechnung', 5403)")
    falsch_abgelehnt = not ausfuehren(
        "UPDATE tenant_billing_reports SET art = 'sonstwas' WHERE id = 5403")
    ohne_original_abgelehnt = not ausfuehren(
        "INSERT INTO tenant_billing_reports"
        " (id, tenant_id, start_date, end_date, created_at, frist_ende, art)"
        " VALUES (5405, 5402, '2025-01-01', '2025-12-31', '2026-06-01',"
        " '2026-12-31', 'nachberechnung')")
    abrechnung_mit_original_abgelehnt = not ausfuehren(
        "UPDATE tenant_billing_reports SET ursprung_id = 5403 WHERE id = 5403")

    rueckweg_gesperrt = False
    try:
        downgrade(revision="f2c8a1d7b350")
    except (Exception, SystemExit):
        db.session.rollback()
        rueckweg_gesperrt = db.session.execute(text(
            "SELECT COUNT(*) FROM tenant_billing_reports WHERE id = 5404")).scalar() == 1
    db.session.execute(text("DELETE FROM tenant_billing_reports WHERE id = 5404"))
    db.session.commit()
    downgrade(revision="f2c8a1d7b350")
    zurueck = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    rest = list(db.session.execute(text(
        "SELECT tenant_id, start_date, end_date, document_path"
        " FROM tenant_billing_reports WHERE id = 5403")).one())

print(json.dumps({"stand": stand, "zeile": zeile, "nach_erlaubt": nach_erlaubt,
                  "falsch_abgelehnt": falsch_abgelehnt,
                  "ohne_original_abgelehnt": ohne_original_abgelehnt,
                  "abrechnung_mit_original_abgelehnt": abrechnung_mit_original_abgelehnt,
                  "rueckweg_gesperrt": rueckweg_gesperrt,
                  "zurueck": zurueck, "rest": rest}))
"""


def test_nachberechnungswanderung_wandert_ohne_verlust(tmp_path):
    """Jeder bisherige Bericht wird eine „abrechnung“ ohne Ursprung; nur die
    zwei Arten sind erlaubt. Der Rueckweg bricht ab, solange es eine
    Nachberechnung gibt, danach steht der Altbestand unveraendert da."""
    stand = _lauf(CODE_NACHBERECHNUNG_WANDERUNG, tmp_path / "nachber.db", tmp_path)

    assert stand["stand"] == KOPFREVISION
    assert stand["zeile"] == [5402, "2025-01-01", "2025-12-31", "probe/alt.pdf",
                              "abrechnung", None]
    assert stand["nach_erlaubt"]
    assert stand["falsch_abgelehnt"]
    # art ist an ursprung_id gebunden: Nachberechnung nur mit, Abrechnung nur
    # ohne Original.
    assert stand["ohne_original_abgelehnt"]
    assert stand["abrechnung_mit_original_abgelehnt"]
    assert stand["rueckweg_gesperrt"]
    assert stand["zurueck"] == "f2c8a1d7b350"
    assert stand["rest"] == [5402,"2025-01-01", "2025-12-31", "probe/alt.pdf"]


CODE_EINSPIELEN_VOR_NACHBERECHNUNG = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import TenantBillingReport, db

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="f2c8a1d7b350")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (541, 'Musterhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (5411, 541, 'EG', 50, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (5412, 5411, 'Mieter Probe', '2024-01-01')"))
    db.session.execute(text(
        "INSERT INTO tenant_billing_reports"
        " (id, tenant_id, start_date, end_date, created_at, frist_ende)"
        " VALUES (5413, 5412, '2025-01-01', '2025-12-31', '2026-02-01', '2026-12-31')"))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text("DELETE FROM tenant_billing_reports WHERE id = 5413"))
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    b = TenantBillingReport.query.get(5413)
    zeile = [b.tenant_id, b.end_date.isoformat(), b.art, b.ursprung_id]
print(json.dumps({"stand": stand, "bericht": bericht, "zeile": zeile}))
"""


def test_eine_sicherung_von_vor_der_nachberechnung_laesst_sich_einspielen(tmp_path):
    """Ein Archiv von vor ``a3e9d7c1f480`` kommt ganz zurueck."""
    ergebnis = _lauf(CODE_EINSPIELEN_VOR_NACHBERECHNUNG, tmp_path / "vornach.db", tmp_path)

    assert ergebnis["bericht"]["alembic_revision"] == "f2c8a1d7b350"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["zeile"] == [5412,"2025-12-31", "abrechnung", None]


CODE_CO2_ERSTATTUNG_WANDERUNG = """
import json
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.models import db


with anwendung.app.app_context():
    downgrade(revision="e6f1a3b8c924")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (540, 'Musterhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active, selbstversorger)"
        " VALUES (5401, 540, 'EG', 50, 1, 1)"))
    db.session.execute(text(
        "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
        " VALUES (5411, 5401, 'Mieter A', '2020-01-01')"))
    db.session.commit()

    upgrade()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    zeile = list(db.session.execute(text(
        "SELECT name, sqm, selbstversorger, heizung_gmodg FROM apartments"
        " WHERE id = 5401")).one())
    db.session.execute(text(
        "INSERT INTO co2_erstattungsantraege (id, tenant_id, liefer_beginn,"
        " liefer_ende, emission_kg, co2_kosten, rechnungsdatum, anzeige_datum)"
        " VALUES (1, 5411, '2024-01-01', '2024-12-31', 950, 60, '2025-02-10',"
        " '2025-03-01')"))
    db.session.commit()

    rueckweg_gesperrt = False
    try:
        downgrade(revision="e6f1a3b8c924")
    except (Exception, SystemExit):
        db.session.rollback()
        rueckweg_gesperrt = db.session.execute(text(
            "SELECT COUNT(*) FROM co2_erstattungsantraege")).scalar() == 1
    db.session.execute(text("DELETE FROM co2_erstattungsantraege"))
    db.session.commit()
    downgrade(revision="e6f1a3b8c924")
    zurueck = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    rest = list(db.session.execute(text(
        "SELECT name, sqm, selbstversorger FROM apartments WHERE id = 5401")).one())

print(json.dumps({"stand": stand, "zeile": zeile,
                  "rueckweg_gesperrt": rueckweg_gesperrt,
                  "zurueck": zurueck, "rest": rest}))
"""


def test_co2_erstattungsantraege_wandern_ohne_verlust(tmp_path):
    """Der Altbestand bleibt, das Merkmal ist aus; der Rueckweg sperrt Antraege."""
    stand = _lauf(CODE_CO2_ERSTATTUNG_WANDERUNG, tmp_path / "erstattung.db", tmp_path)

    assert stand["stand"] == KOPFREVISION
    assert stand["zeile"] == ["EG", 50.0, 1, 0]
    assert stand["rueckweg_gesperrt"]
    assert stand["zurueck"] == "e6f1a3b8c924"
    assert stand["rest"] == ["EG", 50.0, 1]


CODE_EINSPIELEN_VOR_CO2_ERSTATTUNG = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import Apartment, db

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="e6f1a3b8c924")
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (541, 'Musterhaus', 0)"))
    db.session.execute(text(
        "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
        " VALUES (5412, 541, 'OG', 60, 1)"))
    db.session.commit()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text("UPDATE apartments SET name = 'X' WHERE id = 5412"))
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    wohnung = Apartment.query.get(5412)
    zeile = [wohnung.name, wohnung.heizung_gmodg]
print(json.dumps({"stand": stand, "bericht": bericht, "zeile": zeile}))
"""


def test_eine_sicherung_von_vor_co2_erstattung_laesst_sich_einspielen(tmp_path):
    """Ein Archiv von vor ``f2c8a1d7b350`` kommt ganz zurueck."""
    ergebnis = _lauf(CODE_EINSPIELEN_VOR_CO2_ERSTATTUNG, tmp_path / "vorerst.db", tmp_path)

    assert ergebnis["bericht"]["alembic_revision"] == "e6f1a3b8c924"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["zeile"] == ["OG", False]


# ---------------------------------------------------------------------------
# ``c8f3b6a2e915``: Umlage nach Wohneinheiten im Kostenprofil

# Vier Mieter mit und ohne Profil, damit auch die Vorgabe qm verglichen wird.
CODE_WOHNEINHEIT_WANDERUNG = """
import json
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix.billing_engine import BillingEngine
from nebenkostenfix.models import db


def zeilen():
    return [list(map(str, z)) for z in db.session.execute(text(
        "SELECT * FROM tenant_cost_profiles ORDER BY id"))]


def schema():
    # Sortiert: der Tabellenumbau stellt die Bedingungen in wechselnder Folge.
    sql = db.session.execute(text(
        "SELECT sql FROM sqlite_master WHERE name = 'tenant_cost_profiles'")).scalar()
    return sorted(z.strip().rstrip(',') for z in sql.splitlines())


def abrechnungen():
    db.session.expire_all()
    return json.dumps([BillingEngine(m, '2025-01-01', '2025-12-31').calculate_bill()
                       for m in (5501, 5502, 5503)], default=str, sort_keys=True)


def erlaubt(art):
    try:
        db.session.execute(text(
            "INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type)"
            " VALUES (5503, :kat, :art)"), {"kat": kats[1], "art": art})
        db.session.commit()
        return True
    except IntegrityError:
        db.session.rollback()
        return False


with anwendung.app.app_context():
    downgrade(revision="a3e9d7c1f480")
    kats = [z[0] for z in db.session.execute(text(
        "SELECT id FROM cost_categories WHERE betrkv_nr IN (13, 14) ORDER BY id"))]
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (550, 'Musterhaus', 0)"))
    for nr, qm in ((1, 50), (2, 80), (3, 120)):
        db.session.execute(text(
            "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
            " VALUES (:id, 550, :name, :qm, 1)"), {"id": 5500 + nr, "name": f"W{nr}", "qm": qm})
        db.session.execute(text(
            "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
            " VALUES (:id, :id, :name, '2020-01-01')"), {"id": 5500 + nr, "name": f"Mieter {nr}"})
    for kat in kats:
        db.session.execute(text(
            "INSERT INTO cost_invoices (category_id, property_id, start_date, end_date, amount)"
            " VALUES (:kat, 550, '2025-01-01', '2025-12-31', 900)"), {"kat": kat})
    db.session.execute(text(
        "INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type, percentage)"
        " VALUES (5501, :a, 'personen', NULL), (5502, :a, 'ignoriert', NULL),"
        " (5501, :b, 'qm', NULL)"), {"a": kats[0], "b": kats[1]})
    db.session.commit()
    profile_vorher, schema_vorher = zeilen(), schema()
    abrechnung_vorher = abrechnungen()
    vorher_erlaubt = erlaubt('einheit')

    upgrade()
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    gleich = zeilen() == profile_vorher and abrechnungen() == abrechnung_vorher
    schema_neu = schema()
    falsch_erlaubt = erlaubt('verbrauch')
    nachher_erlaubt = erlaubt('einheit')

    verweigert = False
    try:
        downgrade(revision="a3e9d7c1f480")
    except (Exception, SystemExit):
        verweigert = True
        db.session.rollback()
    noch_da = db.session.execute(text(
        "SELECT COUNT(*) FROM tenant_cost_profiles WHERE billing_type = 'einheit'")).scalar()
    db.session.execute(text("DELETE FROM tenant_cost_profiles WHERE billing_type = 'einheit'"))
    db.session.commit()
    downgrade(revision="a3e9d7c1f480")
    zurueck = zeilen() == profile_vorher and schema() == schema_vorher

print(json.dumps({"stand": stand, "gleich": gleich, "vorher_erlaubt": vorher_erlaubt,
                  "nachher_erlaubt": nachher_erlaubt, "falsch_erlaubt": falsch_erlaubt,
                  "schema": schema_neu, "verweigert": verweigert, "noch_da": noch_da,
                  "zurueck": zurueck, "posten": abrechnung_vorher.count('"tenant_cost"')}))
"""


def test_wohneinheitwanderung_laesst_profile_und_abrechnungen_gleich(tmp_path):
    """Der Altbestand rechnet nach der Wanderung wie vorher, mit und ohne Profil.
    Der Rückbau verweigert sich, solange ein Profil ``einheit`` benutzt."""
    stand = _lauf(CODE_WOHNEINHEIT_WANDERUNG, tmp_path / "einheit.db", tmp_path)

    assert stand["stand"] == KOPFREVISION
    assert stand["posten"] == 6
    assert stand["gleich"]
    assert not stand["vorher_erlaubt"]
    assert stand["nachher_erlaubt"]
    assert not stand["falsch_erlaubt"]
    # Der Tabellenumbau darf die Bedingung zum Prozentsatz nicht verlieren.
    assert "ck_tenant_cost_profiles_percentage" in " ".join(stand["schema"])
    assert stand["verweigert"]
    assert stand["noch_da"] == 1
    assert stand["zurueck"]


# Die Migration baut tenant_cost_profiles neu auf. Darum liegen hier Zeilen
# darin, auch eine nach Prozentsatz mit krummem Wert.
CODE_EINSPIELEN_VOR_WOHNEINHEIT = """
import json, os
from pathlib import Path
from sqlalchemy import text
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.models import TenantCostProfile, db

def zeilen():
    return [dict(z) for z in db.session.execute(text(
        "SELECT * FROM tenant_cost_profiles ORDER BY id")).mappings()]

ordner = Path(os.environ['DATA_DIR']) / 'probe-sicherungen'
with anwendung.app.app_context():
    downgrade(revision="a3e9d7c1f480")
    kats = [z[0] for z in db.session.execute(text(
        "SELECT id FROM cost_categories WHERE betrkv_nr IN (13, 14) ORDER BY id"))]
    db.session.execute(text(
        "INSERT INTO properties (id, name, is_standalone) VALUES (551, 'Musterhaus', 0)"))
    for nr in (5511, 5512):
        db.session.execute(text(
            "INSERT INTO apartments (id, property_id, name, sqm, is_active)"
            " VALUES (:id, 551, :name, 60, 1)"), {"id": nr, "name": f"W{nr}"})
        db.session.execute(text(
            "INSERT INTO tenants (id, apartment_id, name, move_in_date)"
            " VALUES (:id, :id, :name, '2020-01-01')"), {"id": nr, "name": f"Mieter {nr}"})
    db.session.execute(text(
        "INSERT INTO tenant_cost_profiles"
        " (id, tenant_id, category_id, billing_type, percentage, heizkostenv_bestaetigt)"
        " VALUES (5521, 5511, :a, 'prozent', 33.25, 0),"
        " (5522, 5511, :b, 'personen', NULL, 0),"
        " (5523, 5512, :a, 'ignoriert', NULL, 0),"
        " (5524, 5512, :b, 'qm', NULL, 1)"), {"a": kats[0], "b": kats[1]})
    db.session.commit()
    vorher = zeilen()
    archiv = backup.sicherung_erstellen(anwendung.app, ordner)
    upgrade()
    db.session.execute(text(
        "UPDATE tenant_cost_profiles SET percentage = 50 WHERE id = 5521"))
    db.session.execute(text("DELETE FROM tenant_cost_profiles WHERE id = 5524"))
    db.session.commit()
    verfaelscht = zeilen() != vorher
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    stand = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    nachher = zeilen()
    prozent = db.session.get(TenantCostProfile, 5521)
    prozentprofil = [prozent.billing_type, str(prozent.percentage)]
print(json.dumps({"stand": stand, "bericht": bericht, "vorher": vorher,
                  "verfaelscht": verfaelscht, "nachher": nachher,
                  "prozentprofil": prozentprofil}))
"""


def test_eine_sicherung_von_vor_der_wohneinheit_laesst_sich_einspielen(tmp_path):
    """Ein Archiv von vor ``c8f3b6a2e915`` bringt alle Kostenprofile unverändert zurück."""
    ergebnis = _lauf(CODE_EINSPIELEN_VOR_WOHNEINHEIT, tmp_path / "voreinheit.db", tmp_path)

    assert ergebnis["bericht"]["alembic_revision"] == "a3e9d7c1f480"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["bericht"]["schemastand_nachher"] == KOPFREVISION
    assert ergebnis["verfaelscht"]
    assert len(ergebnis["vorher"]) == 4
    assert ergebnis["nachher"] == ergebnis["vorher"]
    assert ergebnis["prozentprofil"] == ["prozent", "33.25"]


# ---------------------------------------------------------------------------
# ``e4a7c1d9b352``: Standard-Umlageschlüssel je Kostenart (#88)

# Vorher las keine Abrechnung ``allocation_method``. Darum stehen hier Werte,
# die nach der Wanderung etwas änderten, blieben sie stehen: der Katalogwert
# ``direkt`` der Wasserversorgung und frei gesetzte Werte.
STANDARD_AUFBAU = """
import json, os
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from flask_migrate import downgrade, upgrade
import app as anwendung
from nebenkostenfix import backup
from nebenkostenfix.billing_engine import BillingEngine
from nebenkostenfix.models import db

ALTE_WERTE = {'Wasserversorgung': 'direkt', 'Hauswart': 'personen',
              'Gartenpflege': 'ignoriert', 'Grundsteuer': 'qm'}


def sql(befehl, **werte):
    return db.session.execute(text(befehl), werte)


def zeilen(tabelle):
    return [dict(z) for z in sql(f"SELECT * FROM {tabelle} ORDER BY id").mappings()]


def abrechnungen():
    db.session.expire_all()
    return json.dumps([BillingEngine(m, '2025-01-01', '2025-12-31').calculate_bill()
                       for m in (8801, 8802)], default=str, sort_keys=True)


def aufbauen():
    downgrade(revision="c8f3b6a2e915")
    for name, wert in ALTE_WERTE.items():
        sql("UPDATE cost_categories SET allocation_method = :w WHERE name = :n", w=wert, n=name)
    kats = {n: sql("SELECT id FROM cost_categories WHERE name = :n", n=n).scalar()
            for n in ALTE_WERTE}
    assert all(kats.values()), kats
    sql("INSERT INTO properties (id, name, is_standalone) VALUES (880, 'Musterhaus', 0)")
    for nr, qm in ((8801, 50), (8802, 150)):
        sql("INSERT INTO apartments (id, property_id, name, sqm, is_active)"
            " VALUES (:id, 880, :name, :qm, 1)", id=nr, name=f"W{nr}", qm=qm)
        sql("INSERT INTO tenants (id, apartment_id, name, move_in_date)"
            " VALUES (:id, :id, :name, '2020-01-01')", id=nr, name=f"Mieter {nr}")
    for kat in kats.values():
        sql("INSERT INTO cost_invoices (category_id, property_id, start_date, end_date, amount)"
            " VALUES (:kat, 880, '2025-01-01', '2025-12-31', 1200)", kat=kat)
    # 8801 hat eigene Einträge, 8802 keinen einzigen.
    for kat, art, prozent in ((kats['Hauswart'], 'einheit', None),
                              (kats['Grundsteuer'], 'ignoriert', None)):
        sql("INSERT INTO tenant_cost_profiles (tenant_id, category_id, billing_type, percentage)"
            " VALUES (8801, :kat, :art, :p)", kat=kat, art=art, p=prozent)
    db.session.commit()
"""

CODE_STANDARD_WANDERUNG = STANDARD_AUFBAU + """
with anwendung.app.app_context():
    aufbauen()
    vorher, profile = zeilen('cost_categories'), zeilen('tenant_cost_profiles')
    upgrade()
    nachher = zeilen('cost_categories')
    rechnung_neu = abrechnungen()
    falsch = {}
    for art in ('prozent', 'ignoriert', 'verbrauch', 'einheit'):
        try:
            sql("UPDATE cost_categories SET allocation_method = :a WHERE name = 'Hauswart'", a=art)
            db.session.commit()
            falsch[art] = True
        except IntegrityError:
            db.session.rollback()
            falsch[art] = False
    verweigert = False
    try:
        downgrade(revision="c8f3b6a2e915")
    except (Exception, SystemExit):
        verweigert = True
        db.session.rollback()
    sql("UPDATE cost_categories SET allocation_method = 'qm'")
    db.session.commit()
    downgrade(revision="c8f3b6a2e915")
    zurueck = sql("SELECT version_num FROM alembic_version").scalar()
    schema = sql("SELECT sql FROM sqlite_master WHERE name = 'cost_categories'").scalar()
print(json.dumps({"vorher": vorher, "nachher": nachher, "rechnung": rechnung_neu,
                  "erlaubt": falsch, "verweigert": verweigert, "zurueck": zurueck,
                  "schema": schema}, default=str))
"""

CODE_STANDARD_EINSPIELEN = STANDARD_AUFBAU + """
with anwendung.app.app_context():
    aufbauen()
    kostenarten, profile = zeilen('cost_categories'), zeilen('tenant_cost_profiles')
    archiv = backup.sicherung_erstellen(
        anwendung.app, Path(os.environ['DATA_DIR']) / 'probe-sicherungen')
    upgrade()
    sql("UPDATE cost_categories SET allocation_method = 'einheit'")
    sql("DELETE FROM tenant_cost_profiles")
    db.session.commit()
    bericht = backup.sicherung_einspielen(anwendung.app, archiv)
    ergebnis = {"stand": sql("SELECT version_num FROM alembic_version").scalar(),
                "revision": bericht["alembic_revision"],
                "vorher": kostenarten, "nachher": zeilen('cost_categories'),
                "profile_vorher": profile, "profile": zeilen('tenant_cost_profiles'),
                "rechnung": abrechnungen()}
print(json.dumps(ergebnis, default=str))
"""


def _pruefe_unveraenderte_umlage(ergebnis):
    """Alle Spalten wie vorher, nur der Standard steht überall auf ``qm``."""
    assert {z["allocation_method"] for z in ergebnis["vorher"]} == {
        "qm", "direkt", "personen", "ignoriert"}
    assert ergebnis["nachher"] == [
        {**z, "allocation_method": "qm"} for z in ergebnis["vorher"]]
    # Von Hand: 4 × 1200 € auf 50 und 150 m². 8801 zahlt für Wasser und
    # Garten je 300, für den Hauswart 600 (Wohneinheiten), für die
    # Grundsteuer nichts. 8802 hat kein Profil und zahlt 4 × 900.
    betraege = [e["total_amount"] for e in json.loads(ergebnis["rechnung"])]
    assert betraege == ["1200.00", "3600.00"]


def test_standardwanderung_laesst_abrechnungen_gleich(tmp_path):
    """Kein alter Wert in ``allocation_method`` wird nachträglich scharf."""
    ergebnis = _lauf(CODE_STANDARD_WANDERUNG, tmp_path / "standard.db", tmp_path)

    _pruefe_unveraenderte_umlage(ergebnis)
    assert ergebnis["erlaubt"] == {"prozent": False, "ignoriert": False,
                                   "verbrauch": False, "einheit": True}
    assert "ck_cost_categories_betrkv_nr" in ergebnis["schema"]
    # Ein festgelegter Standard ginge beim Rückbau still verloren.
    assert ergebnis["verweigert"]
    assert ergebnis["zurueck"] == "c8f3b6a2e915"


def test_eine_sicherung_von_vor_dem_standard_laesst_sich_einspielen(tmp_path):
    """Ein Archiv von vor ``e4a7c1d9b352`` rechnet nach dem Einspielen wie vorher."""
    ergebnis = _lauf(CODE_STANDARD_EINSPIELEN, tmp_path / "standardein.db", tmp_path)

    assert ergebnis["revision"] == "c8f3b6a2e915"
    assert ergebnis["stand"] == KOPFREVISION
    assert ergebnis["profile"] == ergebnis["profile_vorher"]
    assert len(ergebnis["profile"]) == 2
    _pruefe_unveraenderte_umlage(ergebnis)
