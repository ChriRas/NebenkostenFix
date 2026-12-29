<p align="center">
  <img src="docs/bilder/logo.svg" width="96" height="96" alt="">
</p>

<h1 align="center">NebenkostenFix</h1>

<p align="center">
  <strong>Die Nebenkostenabrechnung für private Vermieter. Kostenlos, und Ihre Daten bleiben bei Ihnen.</strong><br>
  <em>Free utility cost statements for private landlords in Germany, self-hosted on your own PC or server.</em>
</p>

<p align="center">
  <a href="https://github.com/Nerbry72/NebenkostenFix/releases/latest"><img src="https://img.shields.io/github/v/release/Nerbry72/NebenkostenFix?label=Version&color=4F46E5" alt="Version"></a>
  <a href="https://github.com/Nerbry72/NebenkostenFix/actions/workflows/ci.yml"><img src="https://github.com/Nerbry72/NebenkostenFix/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/Nerbry72/NebenkostenFix/releases"><img src="https://img.shields.io/github/downloads/Nerbry72/NebenkostenFix/total?label=Downloads" alt="Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Nerbry72/NebenkostenFix?label=Lizenz" alt="Lizenz"></a>
  <a href="https://github.com/Nerbry72/NebenkostenFix/commits/main"><img src="https://img.shields.io/github/last-commit/Nerbry72/NebenkostenFix?label=letzter%20Commit" alt="Letzter Commit"></a>
</p>

<p align="center">
  <a href="https://apps.microsoft.com/detail/9pjqssqgbnz8"><img src="https://get.microsoft.com/images/de%20dark.svg" width="200" alt="Aus dem Microsoft Store herunterladen"></a>
</p>

<p align="center">
  <a href="https://ko-fi.com/nerbry72"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Auf Ko-fi unterstützen"></a>
</p>

<p align="center">
  <a href="https://nebenkostenfix.org"><strong>Website</strong></a> ·
  <a href="https://github.com/Nerbry72/NebenkostenFix/releases/latest"><strong>Herunterladen</strong></a> ·
  <a href="https://apps.microsoft.com/detail/9pjqssqgbnz8">Microsoft Store</a> ·
  <a href="#docker">Docker</a> ·
  <a href="docs/handbuch/handbuch.md">Handbuch</a> ·
  <a href="docs/handbuch/faq.md">Häufige Fragen</a> ·
  <a href="#updates">Updates</a> ·
  <a href="#mitmachen">Mitmachen</a> ·
  <a href="https://ko-fi.com/nerbry72">Unterstützen</a>
</p>

<p align="center">
  <img src="docs/bilder/uebersicht.png" width="880" alt="„Heute“ in NebenkostenFix mit den ersten Schritten bis zur ersten Abrechnung">
</p>

Immobilien, Wohnungen, Mieter, Zählerstände und Rechnungen liegen an einer Stelle. Am Ende
steht eine fertige Abrechnung als PDF. Die Regeln folgen BetrKV, HeizkostenV und CO2KostAufG.
Gedacht für private Vermieter mit ein bis fünfzehn Wohnungen. Einen Überblick mit Bildern
gibt die Website [nebenkostenfix.org](https://nebenkostenfix.org).

Wie Sie Ihre erste Abrechnung erstellen, erklärt das [Handbuch](docs/handbuch/handbuch.md).
Kurze Antworten stehen in den [häufigen Fragen](docs/handbuch/faq.md).

## Was es kann

- **Oberfläche** mit vier Arbeitsbereichen (Heute, Haus, Kosten, Abrechnung), Befehlspalette (Strg+K)
  und Beleg-Eingang: Beleg und Rechnungsformular nebeneinander; Dunkelmodus
- **Immobilien und Wohnungen** mit beliebig vielen Einheiten und Umlageschlüsseln
- **Mieter** mit Ein- und Auszug, anteilige Abrechnung und Leerstand inbegriffen, eigene Anrede je Mieter;
  Wohnungs- und Zustellanschrift, nach dem Auszug geht die Abrechnung an die Zustellanschrift;
  Soll und Ist der Vorauszahlungen je Monat mit Zahlungserinnerung
- **Rechnungen** einzeln, als Sammelrechnung oder als Tabelle, Belege als PDF oder Foto; die Tabelle lässt sich wie im Vorjahr vorbelegen;
  Auswahl nach Rechnungsdatum je Jahr mit Summenzeile
- **Zähler** mit Beweisfoto, Zwischenablesung und Doppeltarif (HT/NT), Rückfrage bei unplausiblen Ständen;
  alle Zähler einer Immobilie in einem Rutsch ablesen, am Handy mit Foto von der Kamera; Zählerwechsel und Eichfrist
- **Allgemeinverbrauch** (Hauptzähler abzüglich der Wohnungszähler) gemessen zwischen gemeinsamen Ablesungen,
  nach Personentagen geteilt; der Verbrauchsnachweis zeigt die Stände an den Stichtagen
- **Heizkosten** nach HeizkostenV, CO₂-Kostenaufteilung nach Stufenmodell
- **Abrechnung** als PDF: Brief mit Anschriften, Übersichtsblatt mit allen Kostenpositionen, dann der
  Rechenweg je Position; bei Nachzahlung mit Zahlungs-QR-Code (GiroCode). Dazu ein Vorschlag
  zur Anpassung der Vorauszahlung (§ 560 Abs. 4 BGB); Lohnanteile nach § 35a EStG in eigener Tabelle,
  Belegeinsicht als Paket mit Belegen und Ablesefotos
- **Korrektur** mit Vorschau alt → neu, zugunsten oder zulasten des Mieters; Abrechnungen nach älterem Regelstand
  sind gekennzeichnet und erklärt.
  Ab 0.12.0 rechnet der Allgemeinverbrauch bei Mieterwechseln anders, Beträge können sich ändern.
- **Assistent „Jahr abrechnen“** mit Hinweis auf Sprünge gegenüber dem Vorjahr und Prüfstand vor dem Festsetzen,
  geführter Jahreswechsel, Beispielimmobilie, Hilfe mit Begriffen A–Z
- **Fristenkalender** mit Download als `.ics`-Datei, **Mehrjahresblick** je Wohnung in Euro je m²
- **Import** aus Excel oder CSV, **Umzug** zwischen Rechnern als eine `.nkfix`-Datei
- **Anmeldung** mit Benutzername und Passwort, bis zu zwei Konten. Vorgabe: in der Windows-App ohne Anmeldung, in Docker mit Anmeldung. Beides lässt sich in den Einstellungen unter „Konto“ umschalten.

<table>
  <tr>
    <td width="50%"><img src="docs/bilder/abrechnung.png" alt="Abrechnungen mit Historie"></td>
    <td width="50%"><img src="docs/bilder/hilfe.png" alt="Hilfe mit Grundlagen und der Liste „Was Sie vorher sammeln“"></td>
  </tr>
  <tr>
    <td align="center"><sub>Abrechnung: jede Kostenart, jeder Schlüssel, nachvollziehbar</sub></td>
    <td align="center"><sub>Hilfe mit Begriffen A–Z, direkt in der App</sub></td>
  </tr>
</table>

## Ihre Daten bleiben bei Ihnen

- **Kein Konto beim Herausgeber, kein Server, keine Telemetrie, keine Werbung.** Alles liegt in
  einem Ordner auf Ihrem PC oder Server.
- **Von sich aus** geht die App nur für die Suche nach Updates ins Netz, höchstens einmal am
  Tag und ohne Ihre Daten. Abschalten lässt sich das unter Einstellungen → Updates.
- **Umzug und Sicherung** sind eine einzige `.nkfix`-Datei. Sie sind an kein Gerät und an
  keinen Anbieter gebunden.

Mehr dazu in [PRIVACY.md](PRIVACY.md).

## Installation

Es gibt NebenkostenFix in drei Formen. Alle nutzen denselben Datenbestand, ein Umzug in jede
Richtung ist eine Datei (siehe [Umzug](#umzug-auf-einen-anderen-rechner)).

| | Windows-App | Mac-App | Docker |
| --- | --- | --- | --- |
| für | einen einzelnen Windows-PC | einen einzelnen Mac mit Apple-Chip | NAS (z. B. Synology), Raspberry Pi, Heimserver |
| Zugriff | eigenes Fenster auf dem PC | eigenes Fenster auf dem Mac | Browser, von jedem Gerät im Netz |
| Installation | [Microsoft Store](https://apps.microsoft.com/detail/9pjqssqgbnz8) oder [`NebenkostenFix-<Version>-Setup.exe`](https://github.com/Nerbry72/NebenkostenFix/releases/latest) | [`NebenkostenFix-<Version>-macOS-arm64.dmg`](https://github.com/Nerbry72/NebenkostenFix/releases/latest) | `docker compose up -d` |

### Windows-App

Für einen einzelnen PC (Windows 10 ab 1809 oder Windows 11) gibt es die App im Microsoft Store
und als Installer. Beide brauchen weder Python noch Docker noch eine Kommandozeile.

**Aus dem Microsoft Store (empfohlen):** [NebenkostenFix im Store](https://apps.microsoft.com/detail/9pjqssqgbnz8)
öffnen und auf „Herunterladen“ klicken. Windows warnt dabei nicht, und Updates kommen über den
Store. Die Daten liegen wie beim Installer unter `Dokumente\NebenkostenFix`.

**Mit dem Installer:**

1. Unter [**Releases**](https://github.com/Nerbry72/NebenkostenFix/releases/latest) die neueste `NebenkostenFix-<Version>-Setup.exe` herunterladen.
2. Ausführen und den Schritten folgen. Die App startet in ihrem eigenen Fenster (Edge WebView2).
3. Die App startet direkt, ohne Anmeldung. Wer ein Konto möchte, legt es in den Einstellungen unter „Konto“ an. Auf dem eigenen PC braucht das keinen Einmal-Code.

- **Programm:** `C:\Program Files\NebenkostenFix`
- **Daten:** `Dokumente\NebenkostenFix`, im Installer änderbar und nie im Programmordner.
  Liegt „Dokumente“ in OneDrive, schlägt die App einen lokalen Ort vor.
- **Update:** Die App meldet neue Versionen selbst (siehe [Updates](#updates)). Die neue
  Setup-Exe über die alte zu installieren geht ebenso, die Daten bleiben. Gesichert wird
  automatisch beim Update aus der App und bei jeder Änderung am Datenbankschema.
- **Deinstallation:** Die Daten bleiben stehen, der Deinstaller sagt, wo sie liegen.
- **Passwort vergessen:** Menü „Hilfe“. Ohne Anmeldung gibt es kein Passwort.

Die Prüfsumme jeder Setup-Exe steht im Release (`SHA256SUMS.txt`):

```powershell
Get-FileHash .\NebenkostenFix-0.18.0-Setup.exe -Algorithm SHA256
```

**Warnung von Windows SmartScreen:** Die Setup-Exe ist nicht mit einem Code-Signing-Zertifikat
signiert, das kostet jedes Jahr Geld. Windows zeigt deshalb beim ersten Start „Der Computer
wurde durch Windows geschützt“. Laden Sie das Setup nur hier unter Releases herunter und
vergleichen Sie die Prüfsumme. Stimmt sie, klicken Sie auf „Weitere Informationen“ und dann
auf „Trotzdem ausführen“. Updates aus der App heraus prüft NebenkostenFix selbst über eine
digitale Signatur. Die Fassung aus dem [Microsoft Store](https://apps.microsoft.com/detail/9pjqssqgbnz8)
kommt ohne diese Warnung aus.

#### Mit einem Server verbinden

Die Windows-App kann statt der lokalen Daten eine NebenkostenFix-Instanz auf einem Server
öffnen, zum Beispiel eine Docker-Instanz im Heimnetz: Einstellungen → Datensicherung → Karte
„Mit einem Server verbinden“. Die App prüft die Adresse, trägt sie in
`%LOCALAPPDATA%\NebenkostenFix\einstellungen.ini` ein und startet neu. Im Servermodus läuft
kein lokaler Server, die lokalen Daten bleiben unberührt. Zurück geht es über Datei →
„Auf diesem Rechner arbeiten …“. Zertifikate, Anmeldung über http und die Prüfliste stehen
in `docs/servermodus.md`.

### Mac-App

Für einen einzelnen Mac mit Apple-Chip (M1 oder neuer) ab macOS 15. Wie die Windows-App
braucht sie weder Python noch Docker noch eine Kommandozeile.

1. Unter [**Releases**](https://github.com/Nerbry72/NebenkostenFix/releases/latest) die neueste `NebenkostenFix-<Version>-macOS-arm64.dmg` herunterladen.
2. Öffnen und NebenkostenFix auf „Programme“ ziehen.
3. Beim ersten Start fragt macOS mehrmals nach, denn die App ist nicht bei Apple registriert
   und nicht notarisiert. Alle Schritte mit Bildern stehen in der
   [Anleitung für den Mac](docs/handbuch/mac-installation.md). Dieselbe Anleitung liegt als
   PDF im DMG.

- **Daten:** `~/Library/Application Support/NebenkostenFix/Daten`, bewusst nicht in
  „Dokumente“, das iCloud oft abgleicht.
- **Update:** Die App meldet neue Versionen, installiert sie aber nicht selbst. Das neue DMG
  installieren Sie wie beim ersten Mal, Finder fragt dann, ob er die alte App ersetzen soll.
  Die Daten bleiben.
- **Mit einem Server verbinden:** wie unter Windows. Am Server fehlen auf dem Mac noch
  Speichern und Belege öffnen, siehe `docs/servermodus.md`.

Die Prüfsumme jedes DMG steht im Release (`SHA256SUMS.txt`):

```bash
shasum -a 256 ~/Downloads/NebenkostenFix-*-macOS-arm64.dmg
```

Das Ergebnis muss mit der Zeile für das DMG in `SHA256SUMS.txt` übereinstimmen.

### Docker

Nötig ist ein Rechner mit Docker und dem Compose-Plugin. Eine Datenbank, einen
Webserver, Python oder eine `.env` braucht es nicht. Das Abbild gibt es für amd64 und
arm64.

**1. Ordner anlegen und `docker-compose.yml` hineinlegen**

```bash
mkdir nebenkostenfix && cd nebenkostenfix
# docker-compose.yml aus diesem Repository hierher kopieren
```

**2. Starten**

```bash
docker compose up -d
```

Neben der Compose-Datei entsteht der Datenordner `daten/`. Wer aus dem Quellcode
bauen will, startet mit `docker compose up -d --build`.

**3. Einrichten im Browser**

In Docker gilt die Anmeldung. Wer sie nicht braucht, schaltet sie in den Einstellungen unter
„Konto“ aus. Im offenen Modus sieht jeder im Netz alle Daten, deshalb nur hinter einer Firewall
und nie aus dem Internet erreichbar.

`http://<rechner>:6060` öffnen. Solange es noch kein Konto gibt, zeigt die Anwendung die
Einrichtung. Dort vergeben Sie Benutzername und Passwort (mindestens zehn Zeichen)
und geben den **Einmal-Code** ein. Der Code steht nur auf dem Server, damit sich niemand
im Netz ein Konto anlegen kann:

```bash
cat daten/ERSTEINRICHTUNG-CODE.txt
docker compose logs web | grep Einmal-Code
```

Nach fünf falschen Versuchen gilt ein neuer Code. Nach der Einrichtung verschwindet die
Datei. Den Sitzungsschlüssel erzeugt die Anwendung selbst, er liegt in `daten/secret_key`.

**4. Prüfen**

```bash
docker compose ps                         # STATUS: Up (healthy)
curl http://localhost:6060/api/health     # {"status":"ok", ...}
```

#### Synology (ohne Kommandozeile)

1. **Ordner anlegen:** In der File Station einen Ordner anlegen, z. B. `docker/nebenkostenfix`.
2. **Projekt anlegen:** Container Manager → Projekt → Erstellen. Als Name `nebenkostenfix`
   eintragen, als Pfad den Ordner aus Schritt 1. Bei Quelle „docker-compose.yml hochladen“
   wählen.
3. **Nutzer eintragen:** In der Compose-Datei (oder einer `.env` daneben) `PUID` und `PGID`
   auf den DSM-Nutzer setzen, dem der Ordner gehört (per SSH: `id <name>`). Sonst kann der
   Container nicht in `daten/` schreiben.
4. **Starten:** Mit „Weiter“ bis „Fertig“. Der Container Manager lädt das Abbild und startet
   es.
5. **Einrichtung öffnen:** `http://<synology>:6060` im Browser öffnen. Erst dabei entsteht der
   Einmal-Code.
6. **Einmal-Code:** In der File Station `docker/nebenkostenfix/daten/ERSTEINRICHTUNG-CODE.txt`
   öffnen, dann im Browser das Konto anlegen und den Code eintragen.

#### Einstellungen

Die Anwendung läuft ohne jede Einstellung. Wer etwas ändern will, legt eine `.env` neben
die Compose-Datei. `.env.example` erklärt jeden Wert. Die wichtigsten:

| Variable | Wirkung | Standard |
| --- | --- | --- |
| `APP_PORT` | Port auf dem Wirt | `6060` |
| `PUID` / `PGID` | Nutzer, dem der Datenordner gehört | `1000` |
| `NK_VERSION` | Welche Version Compose startet | `latest` |
| `BEHIND_HTTPS` | `1` hinter einem HTTPS-Proxy | aus |
| `ERLAUBTE_URSPRUENGE` | öffentliche Adresse, wenn der Proxy den Host umschreibt | leer |
| `SITZUNG_LEERLAUF_MIN` | Abmeldung nach so vielen Minuten ohne Aktivität | `60` |
| `MAX_UPLOAD_MB` | größter Beleg | `32` |
| `BACKUP_ZIELE` | zusätzliche Ordner für Sicherungen, mit `:` getrennt | leer |
| `VERMIETER_NAME` / `VERMIETER_IBAN` | Zahlungs-QR-Code auf der Abrechnung | leer |
| `LOG_LEVEL` | `DEBUG` … `CRITICAL` | `INFO` |

#### HTTPS und Reverse Proxy

Im eigenen LAN reicht `http://`. Passwort und Mieterdaten gehen dann aber im Klartext
durchs Netz, und die Anwendung warnt beim Start. Für den Zugriff von außen gehört ein
Reverse Proxy mit Zertifikat davor:

- **Synology:** Systemsteuerung → Anmeldeportal → Erweitert → Reverse Proxy. Als Quelle
  `https://nk.<ihre-domain>:443` eintragen, als Ziel `http://localhost:6060`.
- **Caddy:**

  ```
  nk.example.org {
      reverse_proxy 127.0.0.1:6060
  }
  ```

- **nginx:** `proxy_pass http://127.0.0.1:6060;` mit `proxy_set_header Host $host;`,
  `proxy_set_header X-Forwarded-Proto https;` und `client_max_body_size 32m;`.

Danach in der `.env` `BEHIND_HTTPS=1` setzen und den Port nur noch lokal binden:
`APP_PORT=127.0.0.1:6060`.

#### Betrieb

```bash
docker compose logs -f web                     # Protokoll mitlesen
docker compose restart web                     # neu starten
docker compose down                            # anhalten, Daten bleiben
docker compose pull && docker compose up -d    # Update auf die neueste Version
```

Nach einem Update passt die Anwendung das Datenbankschema beim Start selbst an und sichert
vorher automatisch. Eine bestimmte Version starten Sie mit `NK_VERSION=0.18.0` in der `.env`.
Mit `NK_VERSION=0.17` bleiben Sie bei der Reihe 0.17 und erhalten trotzdem deren Fehlerbehebungen.

Tritt ein unerwarteter Fehler auf, zeigt die Anwendung eine **Vorgangsnummer**. Unter dieser
Nummer steht im Protokoll, was passiert ist:

```bash
grep A1B2C3D4 daten/nebenkosten.log
```

#### Konten auf der Kommandozeile

Ein zweites Konto legen Sie in der Oberfläche unter Einstellungen an. Für den Notfall gibt
es die Kommandozeile:

```bash
docker compose exec web flask users list
docker compose exec web flask users passwd <name>    # Passwort vergessen, hebt auch eine Sperre auf
docker compose exec web flask users add <name>
docker compose exec web flask users disable <name>
```

---

## Updates

Beim Start sieht NebenkostenFix höchstens einmal am Tag nach, ob es eine neue Version gibt,
und meldet sie mit einem kurzen Hinweis. „Später erinnern“ schiebt ihn auf, unter
Einstellungen → Updates lässt sich die Suche abschalten oder von Hand anstoßen.

- **Windows-App:** „Update installieren“ lädt die neue Setup-Exe, prüft Signatur und
  Prüfsumme, sichert Ihre Daten und installiert. Die App startet danach neu.
- **Mac-App:** Die App nennt die neue Version. Das neue DMG installieren Sie wie beim ersten
  Mal (siehe [Mac-App](#mac-app)), die Daten bleiben.
- **Docker:** Die App nennt die neue Version. Aktualisiert wird wie gewohnt mit
  `docker compose pull && docker compose up -d`.
- **Microsoft Store:** Dort aktualisiert der Store, die App sucht nicht selbst.

Jede Version beschreiben die [Releases](https://github.com/Nerbry72/NebenkostenFix/releases).

---

## Daten

### Wo die Daten liegen

Alles liegt in einem Ordner: bei Docker in `daten/` neben der Compose-Datei (im Container
`/data`), bei Windows in `Dokumente\NebenkostenFix`, auf dem Mac in
`~/Library/Application Support/NebenkostenFix/Daten`.

| Pfad | Inhalt |
| --- | --- |
| `nebenkosten.db` | die gesamte Datenbank (SQLite) |
| `belege/` | Rechnungen, Verträge, Zählerfotos und Abrechnungs-PDFs |
| `backups/` | Sicherungen |
| `import/` | hier abgelegte `.nkfix`-Pakete bietet die Übernahme zur Auswahl an |
| `secret_key` | Sitzungsschlüssel, entsteht beim ersten Start |
| `nebenkosten.log` | Protokoll, bei 5 MB umgeschichtet, höchstens fünf alte Stände |

Die Anwendung spricht selbst kein SMB oder NFS. Soll der Ordner auf einem NAS liegen,
binden Sie ihn dort ein oder betreiben den Container direkt auf dem NAS.

### Sichern und Zurückholen

Eine Sicherung ist eine `.nkfix`-Datei, also ein ZIP. Darin stecken die Datenbank, alle
Belege, Vermieterdaten, Logo und Einstellungen sowie eine Prüfsumme je Datei. In der Oberfläche
steht das unter Einstellungen → Datensicherung. Auf der Kommandozeile:

```bash
docker compose exec web flask backup create --ziel /data/backups
docker compose exec web flask backup info /data/backups/sicherung-20260315-030000.nkfix
```

Zurückholen ersetzt Datenbank und Belege, die Anwendung sollte dabei nicht laufen:

```bash
docker compose stop web
docker compose run --rm --no-deps web flask backup restore /data/backups/sicherung-20260315-030000.nkfix
docker compose up -d
```

Vor dem Ersetzen prüft die Anwendung jede Prüfsumme und sichert den aktuellen Stand als
`sicherung-vor-einspielen-*.nkfix`. Ein älteres Archiv hebt sie auf den aktuellen
Schemastand. Ein Archiv aus einer neueren Version lehnt sie ab. Angemeldete Geräte gelten
danach nicht mehr, in der Desktop-App melden Sie sich einmal neu an.

Auch Zugriffsschlüssel gelten danach nicht mehr, weder die bisherigen noch die aus dem
Archiv. Programme, die einen benutzen, etwa ein MCP-Server oder ein Skript, brauchen einen
neuen: Einstellungen → Konto → Zugriffsschlüssel. Für einen Umzug gilt dasselbe.

Eine Sicherung auf derselben Platte schützt nicht vor einem Plattenschaden. Kopieren Sie sie
deshalb auf einen anderen Rechner oder eine externe Platte, oder tragen Sie ein zweites Ziel
in `BACKUP_ZIELE` ein.

### Umzug auf einen anderen Rechner

Dieselbe `.nkfix`-Datei ist auch das Umzugspaket, zwischen Docker, Windows und Mac in jede
Richtung.

1. **Alter Rechner:** Einstellungen → Datensicherung → „Alles exportieren“
   (oder `docker compose exec web flask umzug export`).
2. **Neuer Rechner, frisch installiert:** Auf der Einrichtungsseite „Daten aus einer anderen
   Installation übernehmen“ wählen. Danach melden Sie sich mit dem bisherigen Konto an.
3. **Neuer Rechner, schon in Benutzung:** Einstellungen → Datensicherung → „Daten übernehmen
   (ersetzt alles)“. Der jetzige Stand wird vorher gesichert.

Große Pakete lädt der Browser in Stücken hoch. Nach einem Abbruch geht es an derselben
Stelle weiter. Unter Docker können Sie das Paket auch nach `daten/import/` legen. Nicht im
Paket sind Sitzungsschlüssel, Sicherungsziele und Anmeldesperren. Angemeldete Geräte und
Zugriffsschlüssel übernimmt das Einspielen nicht. In der Desktop-App melden Sie sich einmal
neu an.

### Daten aus Excel übernehmen

In den Bereichen Immobilien, Mieter, Zähler, Rechnungen und Zahlungen führt „Aus Excel
importieren“ durch drei Schritte: Vorlage (XLSX oder CSV), Zuordnung der Spalten und ein
Probelauf mit Fehlern je Zeile. Übernommen wird nur, wenn keine Zeile einen Fehler hat.

---

## Mit einem KI-Assistenten (optional)

Einen Zugriff für Programme ohne Browser legen Sie unter Einstellungen → Konto →
Zugriffsschlüssel an (englisch API-Key). Das geht nur mit eingeschalteter Anmeldung. Wer die
Anmeldung ausschaltet, löscht damit auch alle Zugriffsschlüssel. Nötig ist ein Schlüssel nur,
wenn Sie einen KI-Assistenten an Ihre Daten lassen möchten. Ohne Schlüssel bleibt alles beim
Alten.

> **Achtung:** Ein Programm mit Zugriffsschlüssel sieht alles, was Sie hier sehen: Mieter,
> Beträge, Zählerstände. Verbinden Sie einen KI-Assistenten, gehen diese Daten an dessen
> Anbieter. Mit einem lokalen Modell bleiben sie auf Ihrem Rechner.

Für die Verbindung gibt es einen eigenständigen MCP-Server:
[nkfix-mcp](https://github.com/ChriRas/nkfix-mcp). Er ist ein separates Projekt mit eigenen
Versionen. Er ist nicht Teil von NebenkostenFix, wird nicht mit NebenkostenFix ausgeliefert
und stammt nicht vom Maintainer dieses Repos. Fehler und Wünsche dazu gehören in die Issues
von nkfix-mcp, nicht hierher.

---

## Sicherheit

- Mit Anmeldung (Vorgabe in Docker) ist ohne Anmeldung nur `/api/health` sowie die Anmelde- und
  Einrichtungsseite erreichbar.
- Nach 5 Fehlversuchen für ein Konto (oder 20 von einer Adresse) ist die Anmeldung
  15 Minuten gesperrt.
- Mit „Angemeldet bleiben“ bekommt die Desktop-App ein Gerätetoken statt eines Passworts. Es
  wechselt bei jedem Start und etwa einmal am Tag, die Datenbank kennt nur seinen Hash. Taucht ein altes Token wieder
  auf, ist der Rechner abgemeldet. Die Liste steht unter Einstellungen → Konto → Angemeldete
  Geräte, nach 30 Tagen ohne Nutzung fällt ein Rechner heraus.
- Schreibende Anfragen von fremden Seiten lehnt die Anwendung ab. Jede Antwort trägt eine
  Content-Security-Policy ohne fremde Quellen.
- Der Container läuft nicht als root.
- Updates sind signiert. Ein verändertes Manifest oder ein Installer mit falscher Prüfsumme
  wird verworfen.

Sicherheitslücken bitte nicht als öffentliches Issue melden, sondern vertraulich wie in
[SECURITY.md](SECURITY.md) beschrieben.

---

## Haftung

NebenkostenFix ist kostenlos, quelloffen (GPL-3.0) und wird ohne Gewähr bereitgestellt. Die
Anwendung ist keine Rechtsberatung. Prüfen Sie jede Abrechnung selbst, bevor Sie sie
verschicken.

## Unterstützen

NebenkostenFix ist kostenlos und bleibt es. Wenn es Ihnen Arbeit spart, freue ich mich über
einen Kaffee:

<a href="https://ko-fi.com/nerbry72"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Auf Ko-fi unterstützen"></a>

Genauso hilft ein Stern für das Repository, ein Fehlerbericht oder eine Empfehlung an andere
Vermieter.

## Mitmachen

- **Fehler gefunden?** [Fehler melden](https://github.com/Nerbry72/NebenkostenFix/issues/new?template=fehler.yml),
  in der App auch über Hilfe → „Über NebenkostenFix“. Bitte ohne echte Mieterdaten.
- **Idee oder Frage?** In den [Discussions](https://github.com/Nerbry72/NebenkostenFix/discussions).
- **Code beitragen?** [CONTRIBUTING.md](CONTRIBUTING.md) erklärt Umgebung, Tests und Ablauf.

---

## Entwicklung

Wie Sie mitmachen, steht in [CONTRIBUTING.md](CONTRIBUTING.md).

### Voraussetzungen

Python 3.11. Die Werkzeuge kommen aus `requirements-dev.txt`, Playwright für den Rundgang
installieren Sie separat (`pip install playwright` und `playwright install chromium`).

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
make install-dev
make check          # Lint, Glossar, Bandit, Tests, Einzelschwelle, Abdeckung Rechenkern
flask --app app run --port 6070
```

Weitere Prüfungen:

| Befehl | Was |
| --- | --- |
| `make audit` | bekannte Lücken in den Abhängigkeiten (pip-audit) |
| `python scripts/rundgang.py` | Browser-Rundgang in drei Breiten (Playwright) |
| `python desktop.py` | Windows-App aus den Quellen starten |

Tests laufen nie gegen einen Datenordner mit echten Daten.

### Arbeitsablauf

`main` ist immer veröffentlichbar. Direkte Pushes auf `main` gibt es nicht.

1. Einen Feature-Branch von `main` abzweigen, z. B. `feature/zaehler-import` oder
   `fix/pdf-umbruch`.
2. Committen und pushen.
3. Einen Pull Request nach `main` öffnen. Dann laufen die CI (`ci.yml`), der Windows-Bau
   mit Installer-, Update- und Umzugsprobe (`windows.yml`) und der Browser-Rundgang
   (`rundgang.yml`), jeweils einmal pro Stand.
4. `SOFTWARE_VERSION` in `nebenkostenfix/abrechnung_version.py` anheben und
   `docs/release-notizen/<version>.md` anlegen (Vorlage: `docs/release-notizen/LIESMICH.md`).
   Die CI lehnt einen Pull Request ab, dessen Version schon veröffentlicht ist oder dem die
   Release-Notizen fehlen.
5. Nach dem Merge baut `release.yml` alles und veröffentlicht es.

### Versionen und Releases

Die Versionsnummer steht an genau einer Stelle: `SOFTWARE_VERSION` in `nebenkostenfix/abrechnung_version.py`
(Schema `x.y.z`). Jeder Merge nach `main` löst `release.yml` aus:

1. Die Tests laufen nicht noch einmal: `main` nimmt nur aktuelle Pull Requests mit grünen
   Checks an. Ein Commit ohne gemergten Pull Request wird nicht veröffentlicht.
2. Windows-App bauen (PyInstaller und Inno Setup), still installieren, über eine Vorversion
   aktualisieren und wieder deinstallieren. Daneben die Mac-App bauen (PyInstaller, DMG) und
   mit Selbsttest, Umzug und Fensterprobe prüfen.
3. Docker-Abbild bauen, Rauchtest, dann für amd64 und arm64 nach
   `ghcr.io/nerbry72/nebenkostenfix:<version>`, `:<major.minor>` (z. B. `:0.17`) und `:latest` schieben.
4. GitHub-Release `v<version>` mit `NebenkostenFix-<version>-Setup.exe`,
   `NebenkostenFix-<version>-macOS-arm64.dmg`, `SHA256SUMS.txt`,
   `THIRD_PARTY_LICENSES.txt` und dem signierten `update.json` anlegen. Aus dem `update.json`
   erfahren die installierten Apps von der neuen Version. Der Release-Text besteht aus der
   Installationsanleitung, dem Inhalt von `docs/release-notizen/<version>.md` und einem
   Vergleichslink zur Vorversion.
5. Die MSIX als Einreichung in den Microsoft Store geben.

### Aufbau

| Pfad | Inhalt |
| --- | --- |
| `app.py` | Flask-Anwendung und API |
| `nebenkostenfix/` | Anwendungscode, den `app.py` und `desktop.py` einbinden |
| `nebenkostenfix/rechenkern.py`, `betrkv.py`, `heizung.py`, `co2.py` | Abrechnungsregeln |
| `nebenkostenfix/models.py`, `migrations/` | Datenmodell (SQLAlchemy) und Schema-Wanderungen (Alembic) |
| `nebenkostenfix/pdf_generator.py`, `pdf_cover_page.py` | PDF-Abrechnung (reportlab) |
| `nebenkostenfix/backup.py`, `umzug.py` | Sicherung, Einspielen, Umzugspaket |
| `desktop.py`, `packaging/windows/` | Windows-App und Installer |
| `static/` | Oberfläche (HTML, CSS, JavaScript ohne Framework) |
| `docs/glossar.md` | verbindliche Begriffe der Oberfläche, gegen die `make ui` prüft |
| `tests/` | pytest |

---

## Lizenz

NebenkostenFix steht unter der [GNU General Public License v3.0](LICENSE) oder, nach Ihrer
Wahl, einer späteren Fassung (GPL-3.0-or-later). Sie dürfen es nutzen, weitergeben und
verändern. Veränderte Fassungen müssen unter derselben Lizenz stehen und ihren Quellcode
offenlegen.

NebenkostenFix bringt Software anderer Urheber mit, etwa Python, Flask und reportlab. Deren
Lizenztexte liegen jedem Release als `THIRD_PARTY_LICENSES.txt` bei, stehen im Programmordner
der Windows-App und in der App unter „Über NebenkostenFix“.
