"""Import aus Excel/CSV und Tabellen-Erfassung (NK-161, F-90).

Wer seine Nebenkosten bisher in Excel gerechnet hat, tippt nicht zweihundert
Rechnungen, fünfzehn Wohnungen und drei Jahre Zählerstände noch einmal ab.
Dieses Modul liest eine Tabelle (XLSX oder CSV), ordnet ihre Spalten den
Feldern der Anwendung zu, prüft jede Zeile und übernimmt alles in **einer**
Transaktion -- oder nichts.

Ablauf (``/api/import/...``):

  1. **Vorlage** herunterladen (XLSX mit Blatt „Daten“, „Beispiel“ und
     „Hinweise“, oder CSV mit Semikolon und UTF-8-BOM, wie Excel sie liest).
  2. **Lesen:** die Datei wird am Inhalt erkannt (``uploads.pruefe_tabelle``),
     die erste nicht leere Zeile ist der Kopf, höchstens ``MAX_ZEILEN``
     Zeilen. Die gelesenen Zeilen liegen eine Stunde im Arbeitsordner.
  3. **Zuordnen:** ein Vorschlag nach Spaltennamen, änderbar.
  4. **Prüfen (Probelauf):** jede Zeile wird gelesen, aufgelöst (Immobilie,
     Wohnung, Kostenart, Mieter, Zähler über ihre Namen) und probeweise
     angelegt -- danach zurückgerollt. Fehler je Zeile mit Excel-Zeilennummer.
  5. **Übernehmen:** derselbe Lauf, festgeschrieben nur ohne einen einzigen
     Fehler.

Die Tabellen-Erfassung der Rechnungen (``/api/import/rechnungen/tabelle``)
schickt ihre Zeilen direkt, ohne Datei -- derselbe Prüf- und Anlegeweg.

Datum: ``31.12.2025``, ``31.12.25``, ``2025-12-31`` oder eine Excel-Datumszelle.
Betrag: ``1.234,56``, ``1234,56``, ``1234.56``, ``1.200``, ``1,234.56``, mit
oder ohne ``€``. Stehen Komma und Punkt beide da, trennt der letzte die
Nachkommastellen. Ein einzelner Punkt mit genau drei Ziffern dahinter trennt
bei Beträgen Tausender (``1.200`` = 1.200,00 €), bei Zählerständen bleibt er
Dezimalpunkt. Was sich nicht eindeutig lesen lässt, wird abgewiesen (Regel
bei ``_zahlentext``).
"""

from __future__ import annotations

import calendar
import csv
import io
import json
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from nebenkostenfix import betrkv, doppelte_rechnung, zeit
from nebenkostenfix.geld import GeldFehler, dec, runde

MAX_ZEILEN = 5000
ARBEIT = 'import-arbeit'
GUELTIG_S = 3600
ZAHLUNGSARTEN = ('Miete', 'Nebenkostenvorauszahlung', 'Kaution', 'Nebenkostenzahlung')
ZAHLUNGSART_ALIASE = {
    'vorauszahlung': 'Nebenkostenvorauszahlung',
    'nkvorauszahlung': 'Nebenkostenvorauszahlung',
    'abschlag': 'Nebenkostenvorauszahlung',
    'nachzahlung': 'Nebenkostenzahlung',
    'abrechnung': 'Nebenkostenzahlung',
    'kaltmiete': 'Miete',
}


# Alltagsnamen aus Excel-Tabellen -> Kostenart der Anwendung (§ 2 BetrKV).
# Greift nur, wenn es keinen gleichnamigen Eintrag gibt; der Bericht nennt,
# wie die Zeile gelesen wurde.
KOSTENART_ALIASE = {
    'muell': 'Straßenreinigung und Müllbeseitigung',
    'muellabfuhr': 'Straßenreinigung und Müllbeseitigung',
    'abfall': 'Straßenreinigung und Müllbeseitigung',
    'strassenreinigung': 'Straßenreinigung und Müllbeseitigung',
    'wasser': 'Wasserversorgung',
    'frischwasser': 'Wasserversorgung',
    'kaltwasser': 'Wasserversorgung',
    'abwasser': 'Entwässerung',
    'kanal': 'Entwässerung',
    'regenwasser': 'Niederschlagswasser',
    'allgemeinstrom': 'Allgemeinstrom',
    'hausstrom': 'Allgemeinstrom',
    'treppenhausbeleuchtung': 'Allgemeinstrom',
    'versicherung': 'Sach- und Haftpflichtversicherung',
    'gebaeudeversicherung': 'Sach- und Haftpflichtversicherung',
    'hausmeister': 'Hauswart',
    'reinigung': 'Gebäudereinigung und Ungezieferbekämpfung',
    'treppenhausreinigung': 'Gebäudereinigung und Ungezieferbekämpfung',
    'schornsteinfeger': 'Schornsteinreinigung',
    'kabel': 'Antenne, Breitband oder Glasfaser',
    'kabelfernsehen': 'Antenne, Breitband oder Glasfaser',
    'fahrstuhl': 'Aufzug',
    'garten': 'Gartenpflege',
}


class ImportFehler(Exception):
    """Die Datei oder die Anfrage taugt nicht; Meldung für Menschen."""


class ZeilenFehler(Exception):
    """Eine Zeile taugt nicht; die Meldung nennt das Feld."""


@dataclass(frozen=True)
class Feld:
    schluessel: str
    titel: str
    pflicht: bool
    beispiel: str
    hinweis: str
    aliase: tuple = ()


@dataclass(frozen=True)
class Art:
    titel: str
    felder: tuple
    erklaerung: str
    beispiele: tuple = field(default_factory=tuple)


_IMMOBILIE = Feld('immobilie', 'Immobilie', True, 'Musterhaus Lindenstraße',
                  'Name des Hauses, wie er in der Anwendung steht.', ('haus', 'objekt', 'gebäude'))
_WOHNUNG = Feld('wohnung', 'Wohnung', True, 'EG links',
                'Name der Einheit in diesem Haus.', ('einheit', 'whg', 'lage'))

ARTEN = {
    'wohnungen': Art(
        'Immobilien und Wohnungen',
        (
            Feld('immobilie', 'Immobilie', True, 'Musterhaus Lindenstraße',
                 'Name des Hauses. Gibt es das Haus noch nicht, wird es angelegt.',
                 ('haus', 'objekt', 'gebäude')),
            _WOHNUNG,
            Feld('flaeche', 'Fläche (m²)', True, '62,5', 'Wohn- oder Nutzfläche in m².',
                 ('qm', 'm2', 'm²', 'wohnfläche', 'fläche')),
            Feld('nutzungsart', 'Nutzungsart', False, 'Wohnraum',
                 'Wohnraum oder Gewerbe; leer heißt Wohnraum.', ('nutzung',)),
            Feld('selbstversorger', 'Mieter hat eigenen Energievertrag', False, 'nein',
                 'ja, wenn der Mieter Gas oder Wärme selbst beim Versorger bezieht. '
                 'Kauft der Vermieter das Gas für die Etagenheizung ein: nein.',
                 ('selbstversorger', 'eigene heizung')),
            Feld('eigennutzung', 'Selbst bewohnt', False, 'nein',
                 'ja, wenn Sie die Einheit selbst nutzen.', ('eigennutzung',)),
        ),
        'Je Zeile eine Wohnung. Häuser, die es noch nicht gibt, entstehen mit.',
        (('Musterhaus Lindenstraße', 'EG links', '62,5', 'Wohnraum', 'nein', 'nein'),
         ('Musterhaus Lindenstraße', 'OG rechts', '71', 'Wohnraum', 'nein', 'nein')),
    ),
    'mieter': Art(
        'Mieter',
        (
            _IMMOBILIE, _WOHNUNG,
            Feld('name', 'Name', True, 'Anna Mieterin', 'Name des Mieters oder der Mietpartei.',
                 ('mieter', 'mietpartei')),
            Feld('einzug', 'Einzug', True, '01.03.2024', 'Tag des Einzugs (Mietbeginn).',
                 ('mietbeginn', 'einzugsdatum', 'von')),
            Feld('auszug', 'Auszug', False, '', 'Tag des Auszugs; leer, solange er wohnt.',
                 ('mietende', 'auszugsdatum', 'bis')),
            Feld('personen', 'Personen', False, '2',
                 'Wie viele Personen im Haushalt leben (ab Einzug); leer heißt 1.',
                 ('personenanzahl', 'haushalt', 'köpfe')),
        ),
        'Je Zeile ein Mietverhältnis. Haus und Wohnung müssen schon angelegt sein.',
        (('Musterhaus Lindenstraße', 'EG links', 'Anna Mieterin', '01.03.2024', '', '2'),),
    ),
    'rechnungen': Art(
        'Rechnungen',
        (
            _IMMOBILIE,
            Feld('kostenart', 'Kostenart', True, 'Grundsteuer',
                 'Eine Kostenart der Anwendung, z. B. Grundsteuer, Wasserversorgung, Hauswart. '
                 'Übliche Namen wie „Müllabfuhr“ oder „Allgemeinstrom“ werden erkannt.',
                 ('kategorie', 'art', 'position')),
            Feld('betrag', 'Betrag (€)', True, '1.234,56', 'Rechnungsbetrag brutto.',
                 ('betrag', 'summe', 'kosten', 'euro', 'brutto')),
            Feld('von', 'Zeitraum von', True, '01.01.2025', 'Erster Tag des Zeitraums der Rechnung.',
                 ('beginn', 'zeitraum von', 'start', 'von')),
            Feld('bis', 'Zeitraum bis', True, '31.12.2025', 'Letzter Tag des Zeitraums.',
                 ('ende', 'zeitraum bis', 'bis')),
            Feld('rechnungsdatum', 'Rechnungsdatum', False, '15.01.2026', 'Datum auf dem Beleg.',
                 ('belegdatum', 'datum')),
            Feld('rechnungsnummer', 'Rechnungsnummer', False, 'GS-2025-17', 'Nummer auf dem Beleg.',
                 ('nummer', 'rechnungsnr', 'belegnummer', 'nr')),
            Feld('anbieter', 'Anbieter', False, 'Stadtkasse',
                 'Wer die Rechnung gestellt hat. Unbekannte Anbieter werden angelegt.',
                 ('versorger', 'lieferant', 'firma')),
            Feld('wohnung', 'Nur für Wohnung', False, '',
                 'Leer, wenn die Rechnung das ganze Haus betrifft.', ('wohnung', 'einheit')),
            Feld('beschreibung', 'Beschreibung', False, '', 'Freitext.', ('notiz', 'bemerkung', 'text')),
        ),
        'Je Zeile eine Rechnung. Heizkosten mit Anlage und CO2-Angaben erfassen Sie im Dialog.',
        (('Musterhaus Lindenstraße', 'Grundsteuer', '1.234,56', '01.01.2025', '31.12.2025',
          '15.01.2025', 'GS-2025-17', 'Stadtkasse', '', ''),
         ('Musterhaus Lindenstraße', 'Wasserversorgung', '486,00', '01.01.2025', '31.12.2025',
          '', '', 'Stadtwerke', '', '')),
    ),
    'zahlungen': Art(
        'Zahlungen',
        (
            _IMMOBILIE, _WOHNUNG,
            Feld('mieter', 'Mieter', True, 'Anna Mieterin', 'Name des Mieters, wie in der Anwendung.',
                 ('name', 'mietpartei')),
            Feld('datum', 'Datum', True, '03.01.2025', 'Tag des Zahlungseingangs.',
                 ('zahlungsdatum', 'eingang', 'valuta', 'buchungstag')),
            Feld('betrag', 'Betrag (€)', True, '180,00', 'Gezahlter Betrag.', ('summe', 'euro')),
            Feld('art', 'Art', True, 'Nebenkostenvorauszahlung',
                 'Miete, Nebenkostenvorauszahlung, Kaution oder Nebenkostenzahlung.',
                 ('typ', 'zahlungsart', 'zweck')),
        ),
        'Je Zeile ein Zahlungseingang.',
        (('Musterhaus Lindenstraße', 'EG links', 'Anna Mieterin', '03.01.2025', '180,00',
          'Nebenkostenvorauszahlung'),),
    ),
    'zaehlerstaende': Art(
        'Zählerstände',
        (
            _IMMOBILIE,
            Feld('zaehlernummer', 'Zählernummer', True, 'WZ-10442',
                 'Nummer des Zählers, wie in der Anwendung angelegt.', ('zähler', 'zaehler', 'nummer')),
            Feld('datum', 'Ablesedatum', True, '31.12.2025', 'Tag der Ablesung.',
                 ('datum', 'stichtag', 'abgelesen am')),
            Feld('stand', 'Stand', True, '1284,5', 'Abgelesener Wert (bei Zweitarif: Hochtarif).',
                 ('zählerstand', 'wert', 'ht')),
            Feld('stand_nt', 'Stand Niedertarif', False, '', 'Nur bei Zweitarifzählern.',
                 ('nt', 'niedertarif')),
            Feld('zwischenablesung', 'Zwischenablesung', False, 'nein',
                 'ja, wenn der Stand zu einem Mieterwechsel abgelesen wurde.', ('mieterwechsel',)),
        ),
        'Je Zeile ein Zählerstand. Die Zähler müssen schon angelegt sein.',
        (('Musterhaus Lindenstraße', 'WZ-10442', '31.12.2025', '1284,5', '', 'nein'),),
    ),
}


# --- Werte lesen -----------------------------------------------------------------

def _klein(text) -> str:
    """Kleinbuchstaben ohne Umlaute; Leer- und Satzzeichen bleiben stehen."""
    text = unicodedata.normalize('NFKC', str(text or '')).lower()
    return text.replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue').replace('ß', 'ss')


def normiert(text) -> str:
    """Vergleichsform für Spaltenköpfe und feste Begriffe: klein, nur a-z und Ziffern.

    Für Namen aus dem Bestand gilt ``gleicher_name``.
    """
    return re.sub(r'[^a-z0-9²]', '', _klein(text))


def als_text(wert) -> str:
    if wert is None:
        return ''
    if isinstance(wert, float) and wert.is_integer():
        return str(int(wert))
    if isinstance(wert, datetime):
        return wert.date().isoformat()
    if isinstance(wert, date):
        return wert.isoformat()
    return str(wert).strip()


def als_datum(wert, titel: str) -> date:
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    if isinstance(wert, (int, float)) and not isinstance(wert, bool) and 20000 < wert < 80000:
        # Excel-Seriennummer (Zelle ohne Datumsformat).
        return date(1899, 12, 30) + timedelta(days=int(wert))
    text = als_text(wert)
    for muster in ('%d.%m.%Y', '%Y-%m-%d', '%d.%m.%y', '%d/%m/%Y'):
        try:
            return datetime.strptime(text, muster).date()
        except ValueError:
            continue
    raise ZeilenFehler(f'{titel}: „{text}“ ist kein Datum (z. B. 31.12.2025).')


# Regel für Komma und Punkt in Zahltexten aus der Tabelle (Beträge, Flächen,
# Zählerstände). „€“/„EUR“, Leerzeichen und Hochkommas fallen vorher weg,
# ein Vorzeichen vorn bleibt stehen.
#
#   1. Komma und Punkt kommen beide vor: Der **letzte** Trenner trennt die
#      Nachkommastellen, der andere Tausender. „1.234,56“ und „1,234.56“
#      sind beide 1234,56. Der Dezimaltrenner darf nur einmal stehen, die
#      Gruppen davor sind erst 1-3 Ziffern und dann je genau drei.
#   2. Nur Kommas oder nur Punkte, mehr als einer: alle trennen Tausender,
#      in denselben Dreiergruppen („1.234.567“, „1,234,567“).
#   3. Genau ein Komma: Dezimalkomma („1,5“, „1234,56“).
#   4. Genau ein Punkt: Dezimalpunkt („1234.56“, Zählerstand „123.456“).
#      Nur bei Beträgen trennt ein Punkt mit genau drei Ziffern dahinter
#      (davor 1-3 Ziffern ohne führende Null) Tausender: „1.200“ ist 1200 €,
#      drei Nachkommastellen hat kein Betrag.
#
# Was gegen 1. oder 2. verstößt („1,234,56“, „1.23.45“, „1,234.567.89“),
# wird mit Meldung abgewiesen statt still umgedeutet. Für Beträge gilt
# zusätzlich: Ein einzelnes Komma mit genau drei Ziffern dahinter und 1-3
# Ziffern ohne führende Null davor („1,000“) ist nicht eindeutig --
# englisch tausend, deutsch ein Euro mit drei Nachkommastellen -- und wird
# abgewiesen; ein getippter Betrag, der beim Runden auf Cent seinen Wert
# änderte („0,125“), ebenso (``als_betrag``).
_EIN_TAUSENDERPUNKT = re.compile(r'[1-9][0-9]{0,2}\.[0-9]{3}')
_EIN_TAUSENDERKOMMA = re.compile(r'[1-9][0-9]{0,2},[0-9]{3}')
_GRUPPEN = {trenner: re.compile(r'[0-9]{1,3}(?:' + re.escape(trenner) + r'[0-9]{3})+')
            for trenner in ',.'}


class _Zahlformat(ValueError):
    """Ein Zahltext, der sich nicht eindeutig lesen lässt; Text für die Meldung."""


_TRENNER_UNKLAR = ('lässt sich nicht eindeutig lesen. Tausender werden in Dreiergruppen '
                   'getrennt, die Nachkommastellen stehen hinter dem letzten Trenner '
                   '(z. B. 1.234,56 oder 1,234.56).')


def _tausender_weg(ganz: str, trenner: str) -> str:
    if not _GRUPPEN[trenner].fullmatch(ganz):
        raise _Zahlformat(_TRENNER_UNKLAR)
    return ganz.replace(trenner, '')


def _zahlentext(text: str, *, betrag: bool = False) -> str:
    """Text einer Zahl aus der Tabelle, so dass ``Decimal``/``float`` ihn lesen.

    Liest nach der Regel oben und wirft ``_Zahlformat``, wenn die Trenner
    sich nicht eindeutig lesen lassen. ``betrag=True`` schaltet den
    einzelnen Tausenderpunkt („1.200“) und die Prüfung auf „1,000“ zu.
    """
    text = text.replace('€', '').replace('EUR', '').replace(' ', '').replace(' ', '')
    text = text.replace("'", '')
    vorzeichen, rest = (text[0], text[1:]) if text[:1] in ('-', '+') else ('', text)
    komma, punkt = rest.count(','), rest.count('.')
    if komma and punkt:
        dezimal = ',' if rest.rfind(',') > rest.rfind('.') else '.'
        tausender = '.' if dezimal == ',' else ','
        if rest.count(dezimal) > 1:
            raise _Zahlformat(_TRENNER_UNKLAR)
        ganz, nachkomma = rest.split(dezimal)
        return f'{vorzeichen}{_tausender_weg(ganz, tausender)}.{nachkomma}'
    if komma > 1 or punkt > 1:
        return vorzeichen + _tausender_weg(rest, ',' if komma else '.')
    if komma:
        if betrag and _EIN_TAUSENDERKOMMA.fullmatch(rest):
            raise _Zahlformat('ist nicht eindeutig: Ein Komma mit drei Ziffern dahinter kann '
                              'Tausender oder Nachkommastellen trennen. Schreiben Sie z. B. '
                              '1000 oder 1.000 für tausend Euro und 1,00 für einen Euro.')
        return vorzeichen + rest.replace(',', '.')
    if betrag and _EIN_TAUSENDERPUNKT.fullmatch(rest):
        return vorzeichen + rest.replace('.', '')
    return vorzeichen + rest


def als_betrag(wert, titel: str) -> Decimal:
    """Ein Betrag auf Cent.

    Eine Excel-Zahlzelle (``float``) wird gerundet wie bisher: Eine Formel
    wie ``=100/3`` zeigt 33,33 und speichert mehr Stellen. Ein getippter
    Text mit mehr Nachkommastellen, als ein Cent-Betrag hat, wird nicht
    still gerundet, sondern abgewiesen („1234.500“ geht, „0,125“ nicht).
    """
    if isinstance(wert, bool):
        raise ZeilenFehler(f'{titel}: hier steht ja/nein statt eines Betrags.')
    if isinstance(wert, float):
        roh = repr(wert)
    else:
        try:
            roh = _zahlentext(als_text(wert), betrag=True)
        except _Zahlformat as grund:
            raise ZeilenFehler(f'{titel}: „{als_text(wert)}“ {grund}') from None
    try:
        betrag = runde(roh)
        genau = dec(roh)
    except GeldFehler:
        raise ZeilenFehler(f'{titel}: „{als_text(wert)}“ ist kein Betrag (z. B. 1.234,56).') from None
    if not isinstance(wert, float) and betrag != genau:
        raise ZeilenFehler(f'{titel}: „{als_text(wert)}“ hat mehr als zwei Nachkommastellen. '
                           'Bitte geben Sie den Betrag auf den Cent genau an (z. B. 1.234,56).')
    return betrag


def als_zahl(wert, titel: str) -> float:
    if isinstance(wert, (int, float)) and not isinstance(wert, bool):
        return float(wert)
    try:
        zahl = float(_zahlentext(als_text(wert)))
    except _Zahlformat as grund:
        raise ZeilenFehler(f'{titel}: „{als_text(wert)}“ {grund}') from None
    except ValueError:
        raise ZeilenFehler(f'{titel}: „{als_text(wert)}“ ist keine Zahl.') from None
    if zahl != zahl or zahl in (float('inf'), float('-inf')):
        raise ZeilenFehler(f'{titel}: „{als_text(wert)}“ ist keine Zahl.')
    return zahl


def als_wahrheit(wert, titel: str) -> bool:
    text = normiert(als_text(wert))
    if text in ('', 'nein', 'n', '0', 'falsch', 'false', 'no'):
        return False
    if text in ('ja', 'j', 'x', '1', 'wahr', 'true', 'yes', 'y'):
        return True
    raise ZeilenFehler(f'{titel}: bitte ja oder nein, hier stand „{als_text(wert)}“.')


# --- Dateien lesen ---------------------------------------------------------------

def _leer(zeile) -> bool:
    return not any(als_text(w) for w in zeile)


def tabelle_lesen(inhalt: bytes) -> tuple[list[str], list[list], int]:
    """Kopf, Zeilen und die Excel-Nummer der ersten Datenzeile.

    Die erste nicht leere Zeile ist der Kopf. Leere Zeilen dazwischen
    bleiben stehen (``verarbeiten`` überspringt sie), damit die Nummern in
    den Fehlermeldungen die Zeilen sind, die Excel zeigt.
    """
    from nebenkostenfix import uploads
    art = uploads.pruefe_tabelle(inhalt)
    zeilen = _xlsx_zeilen(inhalt) if art == 'xlsx' else _csv_zeilen(inhalt)
    anfang = next((i for i, z in enumerate(zeilen) if not _leer(z)), None)
    if anfang is None:
        raise ImportFehler('Die Tabelle ist leer.')
    while zeilen and _leer(zeilen[-1]):
        zeilen.pop()
    kopf = [als_text(w) for w in zeilen[anfang]]
    daten = zeilen[anfang + 1:]
    if len(daten) > MAX_ZEILEN:
        raise ImportFehler(f'Die Tabelle hat {len(daten)} Zeilen; höchstens {MAX_ZEILEN} gehen '
                           'auf einmal. Bitte teilen Sie sie auf.')
    breite = len(kopf)
    return kopf, [list(z[:breite]) + [None] * (breite - len(z)) for z in daten], anfang + 2


def _xlsx_zeilen(inhalt: bytes) -> list[list]:
    import openpyxl
    try:
        mappe = openpyxl.load_workbook(io.BytesIO(inhalt), read_only=True, data_only=True)
    except Exception as fehler:  # noqa: BLE001 -- openpyxl wirft vieles; alles heißt „kaputt“
        raise ImportFehler('Die Excel-Datei lässt sich nicht öffnen. Speichern Sie sie in Excel '
                           'noch einmal als „Excel-Arbeitsmappe (.xlsx)“.') from fehler
    try:
        blatt = mappe.worksheets[0]
        zeilen = []
        for zeile in blatt.iter_rows(values_only=True):
            zeilen.append(list(zeile))
            if len(zeilen) > MAX_ZEILEN + 50:
                break
        return zeilen
    finally:
        mappe.close()


def _csv_zeilen(inhalt: bytes) -> list[list]:
    for kodierung in ('utf-8-sig', 'cp1252'):
        try:
            text = inhalt.decode(kodierung)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - cp1252 dekodiert fast alles
        raise ImportFehler('Die CSV-Datei ist weder UTF-8 noch Windows-1252.')
    erste = text.split('\n', 1)[0]
    trenner = max((';', ',', '\t'), key=erste.count)
    return [z for z in csv.reader(io.StringIO(text), delimiter=trenner)][:MAX_ZEILEN + 50]


# --- Vorlagen --------------------------------------------------------------------

def vorlage_csv(art: str) -> bytes:
    puffer = io.StringIO()
    schreiber = csv.writer(puffer, delimiter=';', lineterminator='\r\n')
    schreiber.writerow([f.titel for f in ARTEN[art].felder])
    return ('﻿' + puffer.getvalue()).encode('utf-8')


def vorlage_xlsx(art: str, kostenarten: list[str] | None = None) -> bytes:
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    beschreibung = ARTEN[art]
    mappe = openpyxl.Workbook()
    daten = mappe.active
    daten.title = 'Daten'
    beispiel = mappe.create_sheet('Beispiel')
    hinweise = mappe.create_sheet('Hinweise')
    fett = Font(bold=True)
    pflichtfarbe = PatternFill('solid', fgColor='E0E7FF')
    for blatt in (daten, beispiel):
        blatt.append([f.titel for f in beschreibung.felder])
        for spalte, feld in enumerate(beschreibung.felder, 1):
            zelle = blatt.cell(row=1, column=spalte)
            zelle.font = fett
            if feld.pflicht:
                zelle.fill = pflichtfarbe
            blatt.column_dimensions[zelle.column_letter].width = max(14, len(feld.titel) + 4)
        blatt.freeze_panes = 'A2'
    for zeile in beschreibung.beispiele:
        beispiel.append(list(zeile))
    hinweise.append(['Spalte', 'Pflicht', 'Beispiel', 'Was hinein gehört'])
    for zelle in hinweise[1]:
        zelle.font = fett
    for feld in beschreibung.felder:
        hinweise.append([feld.titel, 'ja' if feld.pflicht else '', feld.beispiel, feld.hinweis])
    hinweise.append([])
    hinweise.append([beschreibung.erklaerung])
    hinweise.append(['Tragen Sie Ihre Daten ins Blatt „Daten“ ein. Gelesen wird nur das erste '
                     'Blatt. Pflichtspalten sind farbig hinterlegt.'])
    if kostenarten:
        hinweise.append([])
        hinweise.append(['Kostenarten dieser Installation'])
        hinweise[hinweise.max_row][0].font = fett
        for name in kostenarten:
            hinweise.append([name])
    for buchstabe, breite in zip('ABCD', (22, 8, 26, 80)):
        hinweise.column_dimensions[buchstabe].width = breite
    puffer = io.BytesIO()
    mappe.save(puffer)
    return puffer.getvalue()


# --- Zuordnung -------------------------------------------------------------------

def zuordnung_vorschlagen(art: str, kopf: list[str]) -> dict:
    """Feld -> Spaltennummer, nach Spaltennamen. Jede Spalte höchstens einmal."""
    spalten = {normiert(name): i for i, name in enumerate(kopf) if normiert(name)}
    vergeben = set()
    vorschlag = {}
    for feld in ARTEN[art].felder:
        kandidaten = [feld.titel, feld.schluessel, *feld.aliase]
        for kandidat in kandidaten:
            index = spalten.get(normiert(kandidat))
            if index is not None and index not in vergeben:
                vorschlag[feld.schluessel] = index
                vergeben.add(index)
                break
    return vorschlag


def _zuordnung_pruefen(art: str, zuordnung: dict, breite: int) -> dict:
    felder = {f.schluessel: f for f in ARTEN[art].felder}
    sauber = {}
    for schluessel, index in (zuordnung or {}).items():
        if schluessel not in felder or index in (None, ''):
            continue
        try:
            index = int(index)
        except (TypeError, ValueError):
            raise ImportFehler(f'Die Zuordnung für {felder[schluessel].titel} ist ungültig.') from None
        if not 0 <= index < breite:
            raise ImportFehler(f'Die Zuordnung für {felder[schluessel].titel} zeigt auf keine Spalte.')
        sauber[schluessel] = index
    fehlend = [f.titel for f in felder.values() if f.pflicht and f.schluessel not in sauber]
    if fehlend:
        raise ImportFehler('Diese Pflichtspalten sind keiner Spalte zugeordnet: '
                           + ', '.join(fehlend) + '.')
    return sauber


# --- Arbeitsordner ---------------------------------------------------------------

def _arbeitsordner(basis: Path) -> Path:
    ordner = basis / ARBEIT
    ordner.mkdir(parents=True, exist_ok=True)
    grenze = time.time() - GUELTIG_S
    for alt in ordner.glob('*.json'):
        try:
            if alt.stat().st_mtime < grenze:
                alt.unlink()
        except OSError:
            continue
    return ordner


def ablegen(basis: Path, art: str, kopf: list, zeilen: list, versatz: int = 2) -> str:
    kennung = secrets.token_hex(16)
    werte = [[als_text(w) if isinstance(w, (date, datetime)) else w for w in z] for z in zeilen]
    (_arbeitsordner(basis) / f'{kennung}.json').write_text(
        json.dumps({'art': art, 'kopf': kopf, 'zeilen': werte, 'versatz': versatz},
                   ensure_ascii=False),
        encoding='utf-8')
    return kennung


def abholen(basis: Path, art: str, kennung: str) -> tuple[list, list, int]:
    if not re.fullmatch(r'[0-9a-f]{32}', kennung or ''):
        raise ImportFehler('Die gelesene Tabelle ist abgelaufen. Bitte die Datei noch einmal wählen.')
    datei = _arbeitsordner(basis) / f'{kennung}.json'
    if not datei.is_file():
        raise ImportFehler('Die gelesene Tabelle ist abgelaufen. Bitte die Datei noch einmal wählen.')
    inhalt = json.loads(datei.read_text(encoding='utf-8'))
    if inhalt['art'] != art:
        raise ImportFehler('Die gelesene Tabelle gehört zu einer anderen Importart.')
    return inhalt['kopf'], inhalt['zeilen'], inhalt.get('versatz', 2)


def verwerfen(basis: Path, kennung: str) -> None:
    if re.fullmatch(r'[0-9a-f]{32}', kennung or ''):
        (_arbeitsordner(basis) / f'{kennung}.json').unlink(missing_ok=True)


# --- Zeilen verarbeiten ----------------------------------------------------------

# Eine Zahl mit dem Strich davor: Bindestrich, Halbgeviert-, Geviert- oder Minuszeichen.
_ZAHLENGRUPPE = re.compile(r'(?P<strich>[-\u2010-\u2014\u2212]\s*)?(?P<zahl>\d+)')


def _strichart(text: str, gruppe: re.Match) -> str:
    """Was der Strich vor einer Zahl bedeutet: ``'minus'``, ``'offen'`` oder ``''`` ohne Strich.

    Ein Minus steht frei und direkt vor der Zahl („Etage -1“). Hängt der Strich
    am Wort davor oder folgt ein Leerzeichen („Whg-1“, „Whg.-1“, „Haus - 1“,
    „1-3“), kann er auch nur trennen.
    """
    strich = gruppe['strich']
    if not strich:
        return ''
    davor = text[:gruppe.start()][-1:]
    return 'offen' if len(strich) > 1 or davor.isalnum() or davor == '.' else 'minus'


@lru_cache(maxsize=4096)  # jede Zeile vergleicht mit dem ganzen Bestand
def _namensform(name) -> tuple:
    """(Schlüssel, Striche): der Schlüssel ist der Name ohne Leer- und Satzzeichen
    plus die Zahlengruppen, die Striche sagen je Gruppe, was davor steht.

    „Musterstr. 5“ und „musterstr 5“ haben denselben Schlüssel, „1-3“ und „13“
    (oder „1.1“ und „11“) nicht. Buchstaben jeder Schrift zählen mit.
    """
    text = _klein(name)
    zeichen = ''.join(z for z in text if unicodedata.category(z)[0] in 'LMN')
    gruppen = list(_ZAHLENGRUPPE.finditer(text))
    return ((zeichen or text.strip(), tuple(g['zahl'] for g in gruppen)),
            tuple(_strichart(text, g) for g in gruppen))


def gleicher_name(einer, anderer) -> bool:
    """Sind das zwei Schreibweisen desselben Namens?

    „Etage -1“ und „Etage 1“ sind verschieden. „Etage-1“ kann beides heißen und
    passt deshalb zu beiden; gibt es beide, lehnt der Aufrufer die Zeile ab.
    """
    (schluessel_a, striche_a), (schluessel_b, striche_b) = _namensform(einer), _namensform(anderer)
    return schluessel_a == schluessel_b and _striche_vertragen_sich(striche_a, striche_b)


def _striche_vertragen_sich(einer: tuple, anderer: tuple) -> bool:
    return all({a, b} != {'', 'minus'} for a, b in zip(einer, anderer))


def _namensteil(teil, ganzer) -> bool:
    """Steckt ``teil`` im Namen ``ganzer``, mit denselben Zahlengruppen am Stück?

    „Haftpflichtversicherung“ ist ein Teil von „Sach- und Haftpflichtversicherung“,
    „Kosten 13“ aber keiner von „Kosten 1-3“ und „Wartung 1“ keiner von „Wartung 12“.
    """
    ((zeichen, zahlen), striche), ((alle_zeichen, alle_zahlen), alle_striche) = \
        _namensform(teil), _namensform(ganzer)
    n = len(zahlen)
    return zeichen in alle_zeichen and any(
        alle_zahlen[i:i + n] == zahlen and _striche_vertragen_sich(striche, alle_striche[i:i + n])
        for i in range(len(alle_zahlen) - n + 1))


def _ohne_ziffernluecken(nummer: str) -> str:
    """„1234 5678“ → „12345678“: Auf dem Zähler stehen die Ziffern oft in Blöcken."""
    return re.sub(r'(?<=\d)\s+(?=\d)', '', nummer)


def _genau(kandidaten: list, name: str) -> list:
    return [k for k in kandidaten if k.name.strip() == name.strip()]


def _namen(datensaetze: list) -> list:
    return list(dict.fromkeys(d.name.strip() for d in datensaetze))


def _mehrere_namen(titel: str, name: str, namen: list, ort: str = '') -> ZeilenFehler:
    return ZeilenFehler(f'{titel}: „{name}“ passt{ort} auf mehrere Namen: '
                        + ', '.join(f'„{n}“' for n in namen)
                        + '. Bitte schreiben Sie den Namen genau so wie in der Anwendung.')


def _nach_namen(kandidaten: list, name: str, titel: str, ort: str = ''):
    """Der Datensatz zum Namen, ``None`` ohne Kandidaten; geraten wird nicht.

    ``kandidaten`` sind Schreibweisen von ``name`` (``gleicher_name``). Der
    genaue Name geht vor. Bleiben mehrere, wird die Zeile abgelehnt: Sonst
    stünde die Buchung still beim falschen Haus oder Mieter.
    """
    treffer = _genau(kandidaten, name) or kandidaten
    if len(treffer) < 2:
        return treffer[0] if treffer else None
    namen = _namen(treffer)
    if len(namen) == 1:
        raise ZeilenFehler(f'{titel}: „{namen[0]}“ gibt es{ort} mehrfach. Bitte vergeben Sie '
                           'in der Anwendung eindeutige Namen.')
    raise _mehrere_namen(titel, name, namen, ort)


class _Aufloeser:
    """Namen -> Datensätze, mit dem, was in diesem Lauf schon angelegt wurde."""

    def __init__(self):
        from nebenkostenfix.models import CostCategory, Property, Provider
        self.haeuser = Property.query.order_by(Property.id).all()
        self.kostenarten = CostCategory.query.order_by(CostCategory.id).all()
        # Anbieter lassen sich nicht umbenennen. Ein doppelter Name hält die
        # Rechnung deshalb nicht auf: Es gilt der zuletzt angelegte.
        self.anbieter = {a.name.strip(): a for a in Provider.query.order_by(Provider.id)}
        self.angelegt = {'immobilien': 0, 'wohnungen': 0, 'mieter': 0, 'rechnungen': 0,
                         'anbieter': 0, 'zahlungen': 0, 'zaehlerstaende': 0}

    def haus(self, name: str, anlegen: bool = False):
        from nebenkostenfix.models import Property, db
        treffer = _nach_namen([h for h in self.haeuser if gleicher_name(h.name, name)],
                              name, 'Immobilie')
        if treffer is None and anlegen:
            from nebenkostenfix import beispielimmobilie
            if name[:100] == beispielimmobilie.NAME:
                raise ZeilenFehler(f'Immobilie: {beispielimmobilie.NAME_VERGEBEN}')
            treffer = Property(name=name[:100], is_standalone=False)
            db.session.add(treffer)
            db.session.flush()
            self.haeuser.append(treffer)
            self.angelegt['immobilien'] += 1
        if treffer is None:
            raise ZeilenFehler(f'Immobilie: „{name}“ gibt es nicht. Legen Sie sie zuerst an '
                               '(oder importieren Sie zuerst die Wohnungen).')
        return treffer

    def haus_mit_id(self, kennung):
        """Das in der Oberfläche ausgewählte Haus. Der Name entscheidet hier nicht mit."""
        treffer = [h for h in self.haeuser if type(kennung) is int and h.id == kennung]
        if not treffer:
            raise ZeilenFehler('Immobilie: Die ausgewählte Immobilie gibt es nicht mehr. '
                               'Bitte laden Sie die Seite neu und wählen Sie sie noch einmal.')
        return treffer[0]

    @staticmethod
    def _wohnungen(haus, name: str) -> list:
        from nebenkostenfix.models import Apartment
        return [w for w in Apartment.query.filter_by(property_id=haus.id).order_by(Apartment.id)
                if gleicher_name(w.name, name)]

    def wohnung_vorhanden(self, haus, name: str) -> bool:
        return bool(self._wohnungen(haus, name))

    def wohnung(self, haus, name: str):
        treffer = _nach_namen(self._wohnungen(haus, name), name, 'Wohnung', f' in „{haus.name}“')
        if treffer is None:
            raise ZeilenFehler(f'Wohnung: „{name}“ gibt es in „{haus.name}“ nicht.')
        return treffer

    def _kostenart_namens(self, name: str):
        return _nach_namen([k for k in self.kostenarten if gleicher_name(k.name, name)],
                           name, 'Kostenart')

    def kostenart(self, name: str, hinweise: list | None = None):
        treffer = self._kostenart_namens(name)
        if treffer is None:
            # Nicht ``normiert``: Dort fällt fremde Schrift weg, und aus einem
            # Namen mit „Müll“ darin würde das Stichwort „Müll“ allein.
            (schluessel, _zahlen), _striche = _namensform(name)
            ziel = KOSTENART_ALIASE.get(schluessel)
            # Ein früherer Katalogname im Bestand ist die Katalog-Kostenart
            # (Migration übersprungen); ein gleichnamiger Eintrag daneben ist eigener.
            for kandidat in ([f for f, h in betrkv.FRUEHERE_NAMEN.items() if h == ziel] + [ziel]
                             if ziel else []):
                treffer = self._kostenart_namens(kandidat)
                if treffer is not None:
                    break
            if treffer is None and len(schluessel) >= 4:
                treffer = _nach_namen([k for k in self.kostenarten if _namensteil(name, k.name)],
                                      name, 'Kostenart')
            if treffer is not None and hinweise is not None:
                hinweise.append(f'Kostenart „{name}“ als „{treffer.name}“ übernommen.')
        if treffer is None:
            namen = sorted(k.name for k in self.kostenarten)
            bekannte = ', '.join(namen[:6]) + (' …' if len(namen) > 6 else '')
            raise ZeilenFehler(f'Kostenart: „{name}“ gibt es nicht. Die Liste steht in der Vorlage '
                               f'(Blatt „Hinweise“) und unter Einstellungen; z. B. {bekannte}')
        return treffer

    def anbieter_zu(self, name: str):
        from nebenkostenfix.models import Provider, db
        if not name:
            return None
        treffer = _nach_namen([a for a in self.anbieter.values() if gleicher_name(a.name, name)],
                              name, 'Anbieter')
        if treffer is None:
            treffer = Provider(name=name[:100])
            db.session.add(treffer)
            db.session.flush()
            self.anbieter[name] = treffer
            self.angelegt['anbieter'] += 1
        return treffer


def _wert(zeile: list, zuordnung: dict, schluessel: str):
    index = zuordnung.get(schluessel)
    return None if index is None else zeile[index]


def _pflicht_text(zeile, zuordnung, feld: Feld, maxlaenge: int = 200) -> str:
    text = als_text(_wert(zeile, zuordnung, feld.schluessel))
    if feld.pflicht and not text:
        raise ZeilenFehler(f'{feld.titel}: fehlt.')
    if len(text) > maxlaenge:
        raise ZeilenFehler(f'{feld.titel}: zu lang ({len(text)} Zeichen, erlaubt {maxlaenge}).')
    return text


def _zeile_wohnungen(z, zu, felder, aufl, hinweise):
    from nebenkostenfix.models import Apartment, db
    from nebenkostenfix.nutzung import ARTEN as NUTZUNGEN
    haus_name = _pflicht_text(z, zu, felder['immobilie'], 100)
    name = _pflicht_text(z, zu, felder['wohnung'], 100)
    flaeche = als_zahl(_wert(z, zu, 'flaeche'), felder['flaeche'].titel)
    if flaeche <= 0:
        raise ZeilenFehler(f'{felder["flaeche"].titel}: muss größer als 0 sein.')
    roh_art = normiert(als_text(_wert(z, zu, 'nutzungsart')))
    nutzungsart = 'wohnen'
    if roh_art:
        passend = [schluessel for schluessel, text in NUTZUNGEN.items()
                   if roh_art in (normiert(schluessel), normiert(text))]
        if not passend:
            raise ZeilenFehler(f'Nutzungsart: bitte {" oder ".join(NUTZUNGEN.values())}.')
        nutzungsart = passend[0]
    haus = aufl.haus(haus_name, anlegen=True)
    if aufl.wohnung_vorhanden(haus, name):
        raise ZeilenFehler(f'Wohnung: „{name}“ gibt es in „{haus.name}“ schon.')
    db.session.add(Apartment(
        property_id=haus.id, name=name, sqm=flaeche, nutzungsart=nutzungsart,
        selbstversorger=als_wahrheit(_wert(z, zu, 'selbstversorger'), felder['selbstversorger'].titel),
        eigennutzung=als_wahrheit(_wert(z, zu, 'eigennutzung'), felder['eigennutzung'].titel)))
    db.session.flush()
    aufl.angelegt['wohnungen'] += 1


def _zeile_mieter(z, zu, felder, aufl, hinweise):
    from nebenkostenfix.models import Haushaltsgroesse, Tenant, db
    haus = aufl.haus(_pflicht_text(z, zu, felder['immobilie'], 100))
    wohnung = aufl.wohnung(haus, _pflicht_text(z, zu, felder['wohnung'], 100))
    name = _pflicht_text(z, zu, felder['name'], 100)  # Spalte tenants.name
    einzug = als_datum(_wert(z, zu, 'einzug'), felder['einzug'].titel)
    auszug_roh = _wert(z, zu, 'auszug')
    auszug = als_datum(auszug_roh, felder['auszug'].titel) if als_text(auszug_roh) else None
    if auszug and auszug < einzug:
        raise ZeilenFehler('Auszug: liegt vor dem Einzug.')
    personen_roh = als_text(_wert(z, zu, 'personen'))
    personen = 1
    if personen_roh:
        titel = felder['personen'].titel
        zahl = als_zahl(personen_roh, titel)
        # Nicht abschneiden: „2,5“ als 2 verschöbe über die Personentage
        # (R-NUM-04) Kosten zwischen den Mietern. Von Hand geht „2,5“ auch nicht.
        if not zahl.is_integer():
            raise ZeilenFehler(f'{titel}: bitte eine ganze Zahl, hier stand „{personen_roh}“.')
        personen = int(zahl)
        if personen < 1:
            raise ZeilenFehler('Personen: mindestens 1.')
    for anderer in Tenant.query.filter_by(apartment_id=wohnung.id).all():
        if gleicher_name(anderer.name, name) and anderer.move_in_date == einzug:
            raise ZeilenFehler(f'Name: „{name}“ mit diesem Einzug gibt es in dieser Wohnung schon.')
        ende = anderer.move_out_date or date.max
        if anderer.gesperrt_bis is None and anderer.move_in_date <= (auszug or date.max) \
                and einzug <= ende:
            hinweise.append(f'Überschneidet sich mit „{anderer.name}“ in derselben Wohnung.')
    mieter = Tenant(apartment_id=wohnung.id, name=name, move_in_date=einzug, move_out_date=auszug)
    db.session.add(mieter)
    db.session.flush()
    if personen_roh:
        db.session.add(Haushaltsgroesse(tenant_id=mieter.id, gueltig_ab=einzug,
                                        personenanzahl=personen))
    aufl.angelegt['mieter'] += 1


def _zeile_rechnungen(z, zu, felder, aufl, hinweise):
    from nebenkostenfix.models import CostInvoice, db
    # Die id schickt nur die Tabellen-Erfassung mit; eine Datei nennt das Haus beim Namen.
    haus_id = _wert(z, zu, 'immobilie_id')
    haus = aufl.haus(_pflicht_text(z, zu, felder['immobilie'], 100)) if haus_id is None \
        else aufl.haus_mit_id(haus_id)
    kostenart = aufl.kostenart(_pflicht_text(z, zu, felder['kostenart'], 100), hinweise)
    betrag = als_betrag(_wert(z, zu, 'betrag'), felder['betrag'].titel)
    von = als_datum(_wert(z, zu, 'von'), felder['von'].titel)
    bis = als_datum(_wert(z, zu, 'bis'), felder['bis'].titel)
    if bis < von:
        raise ZeilenFehler('Zeitraum bis: liegt vor dem Beginn.')
    datum_roh = _wert(z, zu, 'rechnungsdatum')
    rechnungsdatum = als_datum(datum_roh, felder['rechnungsdatum'].titel) \
        if als_text(datum_roh) else None
    nummer = _pflicht_text(z, zu, felder['rechnungsnummer'], 100)
    wohnung_name = _pflicht_text(z, zu, felder['wohnung'], 100)
    wohnung = aufl.wohnung(haus, wohnung_name) if wohnung_name else None
    anbieter = aufl.anbieter_zu(_pflicht_text(z, zu, felder['anbieter'], 100))
    rechnung = CostInvoice(
        property_id=haus.id, category_id=kostenart.id, amount=betrag,
        start_date=von, end_date=bis, rechnungsdatum=rechnungsdatum, invoice_number=nummer,
        provider_id=anbieter.id if anbieter else None,
        apartment_id=wohnung.id if wohnung else None,
        description=_pflicht_text(z, zu, felder['beschreibung'], 1000))
    # Frühere Zeilen derselben Datei stehen schon in der Sitzung und zählen mit.
    gleich = doppelte_rechnung.gleiche_im_bestand(rechnung)
    if gleich:
        hinweise.append(doppelte_rechnung.meldung(gleich))
    # Der Import kennt keine Heizungsanlage und meldete schon immer auch gleiche
    # Rechnungen, die sich nur in Wohnung oder Anlage unterscheiden. Das bleibt.
    elif any(r.amount == betrag and (r.invoice_number or '') == nummer
             for r in CostInvoice.query.filter_by(
                 property_id=haus.id, category_id=kostenart.id, start_date=von, end_date=bis)):
        hinweise.append('Eine gleiche Rechnung (Kostenart, Zeitraum, Betrag, Nummer) gibt es schon.')
    db.session.add(rechnung)
    db.session.flush()
    aufl.angelegt['rechnungen'] += 1


def _zeile_zahlungen(z, zu, felder, aufl, hinweise):
    from nebenkostenfix.models import Payment, Tenant, db
    haus = aufl.haus(_pflicht_text(z, zu, felder['immobilie'], 100))
    wohnung = aufl.wohnung(haus, _pflicht_text(z, zu, felder['wohnung'], 100))
    name = _pflicht_text(z, zu, felder['mieter'], 200)
    datum = als_datum(_wert(z, zu, 'datum'), felder['datum'].titel)
    betrag = als_betrag(_wert(z, zu, 'betrag'), felder['betrag'].titel)
    art_roh = normiert(_pflicht_text(z, zu, felder['art'], 100))
    art = next((a for a in ZAHLUNGSARTEN if normiert(a) == art_roh), None) \
        or ZAHLUNGSART_ALIASE.get(art_roh)
    if art is None:
        raise ZeilenFehler(f'Art: bitte {", ".join(ZAHLUNGSARTEN)}.')
    gleichnamige = [t for t in Tenant.query.filter_by(apartment_id=wohnung.id).all()
                    if gleicher_name(t.name, name)]
    kandidaten = [t for t in gleichnamige if t.gesperrt_bis is None]
    if not kandidaten:
        raise ZeilenFehler(f'Mieter: „{name}“ wohnt nicht in „{wohnung.name}“.')
    genau = _genau(kandidaten, name)
    # „anna müller“ nach dem Wechsel von „Anna Müller“ zu „Anna Mueller“: Das
    # Datum sagt nicht, wer gemeint ist. Ein gelöschtes, noch gesperrtes
    # Mietverhältnis zählt dabei mit, die Meldung nennt es aber nicht.
    if not genau and len(_namen(gleichnamige)) > 1:
        namen = _namen(kandidaten)
        if len(namen) > 1:
            raise _mehrere_namen('Mieter', name, namen, f' in „{wohnung.name}“')
        raise ZeilenFehler(
            f'Mieter: Genau „{name}“ heißt in „{wohnung.name}“ niemand, ähnlich geschrieben ist '
            f'„{namen[0]}“. Ist dieses Mietverhältnis gemeint, schreiben Sie den Namen bitte '
            'genau so.')

    def zur_zeit(liste, nachfrist=0):
        return [t for t in liste if t.move_in_date <= datum
                and (t.move_out_date is None or datum <= t.move_out_date + timedelta(days=nachfrist))]

    # Der genaue Name geht vor, aber nicht gegen das Datum: Wohnt am Zahltag nur
    # die andere Schreibweise dort („Anna Müller“ zog aus, „Anna Mueller“ ein),
    # ist offen, wer gemeint ist.
    if genau and not zur_zeit(genau) and zur_zeit(kandidaten):
        andere = ', '.join(f'„{n}“' for n in _namen(zur_zeit(kandidaten)))
        raise ZeilenFehler(
            f'Mieter: „{name}“ ist am {datum:%d.%m.%Y} schon ausgezogen oder noch nicht '
            f'eingezogen, in „{wohnung.name}“ wohnt dann {andere}. Bitte schreiben Sie den Namen '
            'genau wie beim gemeinten Mietverhältnis oder erfassen Sie die Zahlung von Hand.')
    kandidaten = genau or kandidaten  # ab hier alle in derselben Schreibweise
    # Gestuft: Zieht jemand aus und unter demselben Namen wieder ein (Folgevertrag),
    # passen in den 62 Tagen Nachfrist beide Verträge. Die Nachfrist darf den
    # laufenden Vertrag nicht verdrängen, sonst landet die Zahlung nach dem Auszug
    # beim alten Vertrag und fehlt in der Abrechnung des neuen. Erst die Mietzeit,
    # dann die Nachfrist; bei mehreren der jüngste Einzug (dann die höhere id).
    passend = zur_zeit(kandidaten) or zur_zeit(kandidaten, 62)
    mieter = max(passend, key=lambda t: (t.move_in_date, t.id)) if passend else kandidaten[0]
    if not passend:
        hinweise.append(f'Die Zahlung liegt außerhalb der Mietzeit von „{mieter.name}“.')
    db.session.add(Payment(tenant_id=mieter.id, amount=betrag, payment_date=datum, type=art))
    db.session.flush()
    aufl.angelegt['zahlungen'] += 1


def _zaehler_am_tag(zaehler, datum, nummer, haus):
    """Der Zähler zur Nummer, der am ``datum`` eingebaut ist.

    Die App verlangt keine eindeutigen Nummern je Haus, und ein getauschter
    Zähler darf seine Nummer behalten (NK-258). Bei mehreren Treffern bleibt
    nur der Zähler, an dessen Kette das Datum passt: ein Stand nach dem Wechsel
    geht an den neuen, einer davor an den alten. Passen mehrere (zwei Wohnungen
    mit gleicher Nummer, der Wechseltag selbst), wird nicht geraten. Passt
    keiner, bleibt der erste, und seine Kettenabsage gilt wie bisher.
    """
    from nebenkostenfix.zaehlerkette import ausserhalb_der_kette
    if len(zaehler) == 1:
        return zaehler[0]
    eingebaut = [m for m in zaehler if ausserhalb_der_kette(m, datum) is None]
    if len(eingebaut) > 1:
        orte = list(dict.fromkeys(m.apartment.name if m.apartment else 'Hauszähler'
                                  for m in eingebaut))
        nummern = list(dict.fromkeys(m.meter_number.strip() for m in eingebaut))
        passende = '' if nummern == [nummer] else ': ' + ', '.join(f'„{n}“' for n in nummern)
        raise ZeilenFehler(
            f'Zählernummer: „{nummer}“ gibt es in „{haus.name}“ mehrfach '
            f'({", ".join(orte)}){passende}. Bitte geben Sie diesen Stand von Hand am richtigen '
            'Zähler ein oder vergeben Sie eindeutige Nummern.')
    return eingebaut[0] if eingebaut else zaehler[0]


def _zeile_zaehlerstaende(z, zu, felder, aufl, hinweise):
    from nebenkostenfix.heizung import ABLESUNG, ZWISCHENABLESUNG
    from nebenkostenfix.models import Meter, MeterReading, db
    from nebenkostenfix.zaehlerkette import ausserhalb_der_kette
    haus = aufl.haus(_pflicht_text(z, zu, felder['immobilie'], 100))
    nummer = _pflicht_text(z, zu, felder['zaehlernummer'], 100)
    zaehler = [m for m in Meter.query.filter_by(property_id=haus.id).order_by(Meter.id).all()
               if gleicher_name(_ohne_ziffernluecken(m.meter_number), _ohne_ziffernluecken(nummer))]
    if not zaehler:
        raise ZeilenFehler(f'Zählernummer: „{nummer}“ gibt es in „{haus.name}“ nicht.')
    # Die genaue Nummer geht vor. „WZ-100“ und „wz-100“ sind dieselbe Nummer.
    zaehler = [m for m in zaehler if m.meter_number.strip().lower() == nummer.lower()] or zaehler
    datum = als_datum(_wert(z, zu, 'datum'), felder['datum'].titel)
    stand = als_zahl(_wert(z, zu, 'stand'), felder['stand'].titel)
    nt_roh = _wert(z, zu, 'stand_nt')
    stand_nt = als_zahl(nt_roh, felder['stand_nt'].titel) if als_text(nt_roh) else None
    # Was nie stimmen kann, weist auch die Handeingabe hart ab (NK-216):
    # ein negativer Stand und eine Ablesung nach dem heutigen Tag in Berlin.
    if stand < 0:
        raise ZeilenFehler(f"{felder['stand'].titel}: ein Zählerstand kann nicht negativ sein.")
    if stand_nt is not None and stand_nt < 0:
        raise ZeilenFehler(f"{felder['stand_nt'].titel}: ein Zählerstand kann nicht negativ sein.")
    if datum > zeit.als_ortsdatum(zeit.jetzt_utc()):
        raise ZeilenFehler(f"{felder['datum'].titel}: das Datum liegt in der Zukunft.")
    gewaehlt = _zaehler_am_tag(zaehler, datum, nummer, haus)
    if stand_nt is not None and not gewaehlt.has_dual_tariff:
        raise ZeilenFehler('Stand Niedertarif: der Zähler hat nur einen Tarif.')
    if stand_nt is None and gewaehlt.has_dual_tariff:
        raise ZeilenFehler('Stand Niedertarif: der Zähler hat zwei Tarife, der NT-Stand fehlt.')
    absage = ausserhalb_der_kette(gewaehlt, datum)
    if absage:
        raise ZeilenFehler(f'Ablesedatum: {absage}')
    if any(r.reading_date == datum for r in gewaehlt.readings):
        raise ZeilenFehler(f'Ablesedatum: für {datum:%d.%m.%Y} gibt es schon einen Stand.')
    zwischen = als_wahrheit(_wert(z, zu, 'zwischenablesung'), felder['zwischenablesung'].titel)
    db.session.add(MeterReading(meter_id=gewaehlt.id, reading_date=datum, value=stand,
                                value_nt=stand_nt,
                                ablesungsart=ZWISCHENABLESUNG if zwischen else ABLESUNG))
    db.session.flush()
    aufl.angelegt['zaehlerstaende'] += 1


_VERARBEITER = {
    'wohnungen': _zeile_wohnungen,
    'mieter': _zeile_mieter,
    'rechnungen': _zeile_rechnungen,
    'zahlungen': _zeile_zahlungen,
    'zaehlerstaende': _zeile_zaehlerstaende,
}


def verarbeiten(art: str, kopf: list, zeilen: list, zuordnung: dict, uebernehmen: bool,
                zeilenversatz: int = 2, haus_id_spalte: int | None = None) -> dict:
    """Jede Zeile prüfen und anlegen; festschreiben nur ohne Fehler und nur auf Wunsch.

    ``zeilenversatz``: die Nummer der ersten Datenzeile, wie Excel sie zeigt
    (Kopf in Zeile 1 → 2). Die Tabellen-Erfassung zählt ab 1.
    ``haus_id_spalte``: wo die Tabellen-Erfassung die id des gewählten Hauses
    mitschickt. Kein Feld der Importart, eine Datei kann sie nicht zuordnen.
    """
    from nebenkostenfix.models import db
    if art not in ARTEN:
        raise ImportFehler('Diese Importart gibt es nicht.')
    zuordnung = _zuordnung_pruefen(art, zuordnung, len(kopf))
    if haus_id_spalte is not None:
        zuordnung['immobilie_id'] = haus_id_spalte
    felder = {f.schluessel: f for f in ARTEN[art].felder}
    aufl = _Aufloeser()
    fehler, hinweise_alle, gelesen = [], [], 0
    for nummer, zeile in enumerate(zeilen, zeilenversatz):
        if _leer(zeile):
            continue
        gelesen += 1
        hinweise = []
        # Keine Savepoints: unter pysqlite beginnt ein SAVEPOINT vor dem
        # ersten INSERT die Transaktion selbst, und sein RELEASE schriebe
        # alles fest -- auch im Probelauf. Jede Zeile wird deshalb ganz
        # geprüft, bevor sie schreibt; ein Fehler bricht nur die Zeile ab.
        try:
            _VERARBEITER[art](zeile, zuordnung, felder, aufl, hinweise)
        except ZeilenFehler as grund:
            fehler.append({'zeile': nummer, 'meldung': str(grund)})
        except SQLAlchemyError as grund:
            # Unerwartet (die Prüfung oben deckt die Regeln der Datenbank
            # ab): die Sitzung ist danach unbrauchbar, der Lauf endet hier.
            db.session.rollback()
            fehler.append({'zeile': nummer, 'meldung': 'Die Zeile ließ sich nicht anlegen; '
                           f'weitere Zeilen wurden nicht geprüft ({type(grund).__name__}).'})
            break
        hinweise_alle += [{'zeile': nummer, 'meldung': h} for h in hinweise]
    uebernommen = uebernehmen and not fehler and gelesen > 0
    if uebernommen:
        db.session.commit()
    else:
        db.session.rollback()
    return {
        'art': art,
        'zeilen': gelesen,
        'fehlerfrei': gelesen - len({f['zeile'] for f in fehler}),
        'fehler': fehler,
        'hinweise': hinweise_alle,
        'angelegt': {k: v for k, v in aufl.angelegt.items() if v},
        'uebernommen': uebernommen,
    }


# --- Routen ----------------------------------------------------------------------

def _ein_jahr_weiter(tag: date) -> date:
    """Derselbe Tag ein Jahr später; ein Monatsletzter bleibt Monatsletzter.

    Der 29.02. wird zum 28.02., der 28.02. vor einem Schaltjahr zum 29.02.
    (NK-236), sonst fiele der letzte Tag eines Zeitraums weg.
    """
    letzter = calendar.monthrange(tag.year + 1, tag.month)[1]
    if tag.day == calendar.monthrange(tag.year, tag.month)[1]:
        return tag.replace(year=tag.year + 1, day=letzter)
    return tag.replace(year=tag.year + 1)


def init_tabellenimport(app):
    from flask import Response, jsonify, request

    from nebenkostenfix import datenordner
    from nebenkostenfix.validation import EingabeFehler

    def _basis() -> Path:
        try:
            return datenordner.datenordner()
        except datenordner.DatenordnerFehler:
            return Path(app.config.get('LOCAL_TEMP_PATH') or '.')

    def _art(art: str) -> str:
        if art not in ARTEN:
            raise EingabeFehler('Diese Importart gibt es nicht.', 'art')
        return art

    def _fehler(text):
        return jsonify({'error': text}), 400

    @app.route('/api/import/arten', methods=['GET'])
    def import_arten():
        return jsonify([{
            'art': schluessel, 'titel': art.titel, 'erklaerung': art.erklaerung,
            'felder': [{'schluessel': f.schluessel, 'titel': f.titel, 'pflicht': f.pflicht,
                        'beispiel': f.beispiel, 'hinweis': f.hinweis} for f in art.felder],
        } for schluessel, art in ARTEN.items()])

    @app.route('/api/import/vorlage/<art>.<endung>', methods=['GET'])
    def import_vorlage(art, endung):
        _art(art)
        if endung == 'xlsx':
            from nebenkostenfix.models import CostCategory
            namen = [k.name for k in CostCategory.query.order_by(CostCategory.name).all()] \
                if art == 'rechnungen' else None
            inhalt = vorlage_xlsx(art, namen)
            typ = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        elif endung == 'csv':
            inhalt, typ = vorlage_csv(art), 'text/csv; charset=utf-8'
        else:
            return _fehler('Vorlagen gibt es als .xlsx und .csv.')
        return Response(inhalt, mimetype=typ, headers={
            'Content-Disposition': f'attachment; filename="NebenkostenFix-Vorlage-{art}.{endung}"',
            'X-Content-Type-Options': 'nosniff',
        })

    @app.route('/api/import/<art>/lesen', methods=['POST'])
    def import_lesen(art):
        _art(art)
        datei = request.files.get('datei')
        if datei is None or not datei.filename:
            raise EingabeFehler('Bitte wählen Sie eine Datei aus.', 'datei')
        try:
            kopf, zeilen, versatz = tabelle_lesen(datei.read())
        except ImportFehler as fehler:
            return _fehler(str(fehler))
        kennung = ablegen(_basis(), art, kopf, zeilen, versatz)
        return jsonify({
            'kennung': kennung, 'kopf': kopf, 'zeilen': sum(1 for z in zeilen if not _leer(z)),
            'zuordnung': zuordnung_vorschlagen(art, kopf),
            'beispiel': [[als_text(w) for w in z] for z in zeilen if not _leer(z)][:5],
        })

    def _lauf(art, uebernehmen):
        _art(art)
        daten = request.get_json(silent=True) or {}
        try:
            kopf, zeilen, versatz = abholen(_basis(), art, daten.get('kennung'))
            bericht = verarbeiten(art, kopf, zeilen, daten.get('zuordnung') or {}, uebernehmen,
                                  zeilenversatz=versatz)
        except ImportFehler as fehler:
            return _fehler(str(fehler))
        if bericht['uebernommen']:
            verwerfen(_basis(), daten.get('kennung'))
        return jsonify(bericht), (400 if uebernehmen and not bericht['uebernommen'] else 200)

    @app.route('/api/import/<art>/pruefen', methods=['POST'])
    def import_pruefen(art):
        """Probelauf: alles prüfen und probeweise anlegen, dann zurückrollen."""
        return _lauf(art, False)

    @app.route('/api/import/<art>/uebernehmen', methods=['POST'])
    def import_uebernehmen(art):
        """In einer Transaktion festschreiben -- nur ohne einen einzigen Fehler."""
        return _lauf(art, True)

    @app.route('/api/import/<art>/tabelle', methods=['POST'])
    def import_tabelle(art):
        """Tabellen-Erfassung (Zeilen direkt, ohne Datei): Zeilen als Objekte
        mit den Feldschlüsseln der Art; ``uebernehmen`` wie oben. Eine Rechnung
        darf das Haus mit ``immobilie_id`` nennen, die geht vor dem Namen."""
        _art(art)
        daten = request.get_json(silent=True) or {}
        roh = daten.get('zeilen')
        if not isinstance(roh, list) or not roh:
            return _fehler('Die Tabelle ist leer.')
        if len(roh) > MAX_ZEILEN:
            return _fehler(f'Höchstens {MAX_ZEILEN} Zeilen auf einmal.')
        kopf = [f.schluessel for f in ARTEN[art].felder]
        zeilen = [[(z.get(k) if isinstance(z, dict) else None) for k in (*kopf, 'immobilie_id')]
                  for z in roh]
        try:
            bericht = verarbeiten(art, kopf, zeilen, {k: i for i, k in enumerate(kopf)},
                                  bool(daten.get('uebernehmen')), zeilenversatz=1,
                                  haus_id_spalte=len(kopf))
        except ImportFehler as fehler:
            return _fehler(str(fehler))
        return jsonify(bericht), (400 if daten.get('uebernehmen') and not bericht['uebernommen']
                                  else 200)

    @app.route('/api/import/rechnungen/vorjahr', methods=['GET'])
    def import_rechnungen_vorjahr():
        """NK-230: die Rechnungen des Vorjahres als Zeilen der Tabellen-Erfassung,
        Zeitraum ein Jahr weiter. Betrag, Nummer und Datum bleiben leer -- nichts
        geschätzt, nichts in der Datenbank. Heizkosten einer Anlage gehen nur
        über den Dialog (Anlage, CO2) und werden nur gezählt."""
        from nebenkostenfix.models import Apartment, CostInvoice, Property
        haus = request.args.get('property_id', type=int)
        jahr = request.args.get('jahr', type=int)
        if haus is None or jahr is None:
            raise EingabeFehler('Bitte Immobilie und Jahr angeben.', 'jahr')
        Property.query.get_or_404(haus)
        wohnungen = {w.id: w.name for w in Apartment.query.filter_by(property_id=haus)}
        vorjahr = [r for r in CostInvoice.query.filter_by(property_id=haus).all()
                   if r.start_date.year == jahr - 1]
        zeilen = [{
            'kostenart': r.category.name,
            'von': f'{_ein_jahr_weiter(r.start_date):%d.%m.%Y}',
            'bis': f'{_ein_jahr_weiter(r.end_date):%d.%m.%Y}',
            'anbieter': r.provider.name if r.provider else '',
            'wohnung': wohnungen.get(r.apartment_id, ''),
            'betrag': '', 'rechnungsnummer': '', 'rechnungsdatum': '',
        } for r in sorted(vorjahr, key=lambda r: (r.category.name, r.start_date))
            if r.heizungsanlage_id is None]
        return jsonify({'zeilen': zeilen,
                        'heizung': sum(1 for r in vorjahr if r.heizungsanlage_id is not None)})
