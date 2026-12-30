"""Die Versionierung finalisierter Abrechnungen (R-DOC-02, NK-061).

Eine als final erzeugte Abrechnung ist ein zugegangenes Dokument: sie darf
nachträglich nicht stillschweigend anders berechnet werden. Deshalb schreibt
die Festsetzung einen Schnappschuss ihrer Eingangsdaten und ihres Ergebnisses
in die Datenbank -- und die Korrektur legt statt einer Änderung eine neue
Version an, die auf die ersetzte verweist.

Dieses Modul trägt drei Dinge:

* die Konstanten ``SOFTWARE_VERSION`` und ``REGEL_VERSION`` -- der Stand, der
  mit jeder Version gespeichert wird und seit NK-062 in den Fußbereich jedes
  PDFs gehört;
* ``json_sicher`` -- die eine Wandlung, die einen Vorgang und ein
  Kern-Ergebnis in JSON-verträgliche Daten überführt (Datum als ISO-Zeichen,
  Geld als Zeichenkette, Aufzählungen als Listen);
* ``schnappschuss`` -- die Zusammensetzung der beiden Snapshots für die
  Versionstabelle.

Geld wird als Zeichenkette gespeichert, nicht als Zahl: die Schnappschüsse
sollen exakt das wiedergeben, was der Kern gerechnet hat, ohne den Weg über
eine Fließkommazahl (R-NUM-01). Die Zeilen des Kerns sind ohnehin bereits
JSON-sicher aufgebaut (D-57); ``json_sicher`` trägt die Ebene darüber.
"""

from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from decimal import Decimal

from nebenkostenfix import betrkv

# Die einzige Stelle der Versionsnummer (x.y.z). Docker-Abbild, Windows-
# Installer und GitHub-Release lesen sie von hier; jeder Merge nach main
# braucht eine neue Nummer, sonst lehnt die CI den Pull Request ab.
SOFTWARE_VERSION = '0.27.0'

# Der Stand der rechtlichen Grundlage (BetrKV, HeizkostenV, CO2KostAufG),
# gegen den die Rechenregeln geprüft sind. Wer eine Regel nach neuer
# Rechtslage ändert, hebt diese Konstante im selben Zug mit. Seit NK-217 hebt
# sie auch eine Änderung, die Zahlen einer Abrechnung ändert (NK-208, NK-213):
# daran erkennt die Anwendung Abrechnungen nach älterem Stand.
REGEL_VERSION = '2026-12-30'

# NK-229 (R-DOC-03): was sich mit einem Regelstand an der Rechnung geändert
# hat, in Worten für den Vermieter. Wer REGEL_VERSION hebt, trägt hier ein,
# warum -- der Hinweis „Nach älterem Regelstand erstellt“ zeigt es an.
REGEL_AENDERUNGEN = {
    '2026-10-06': 'Der Allgemeinverbrauch (Hauptzähler minus Wohnungszähler) wird bei einem '
                  'Mieterwechsel nur noch zwischen Tagen geteilt, an denen alle Zähler abgelesen '
                  'sind, und dort nach Personentagen; die Anteile aller Parteien ergeben zusammen '
                  'genau den Allgemeinverbrauch. Der Verbrauchsnachweis nennt die '
                  'Zählerstände genau an den Zeitraumgrenzen.',
    # Mehrere Bauten seit 2026-10-06 ändern Zahlen. Die beiden CO2-Regeln kamen
    # erst nach dem Heben dazu, aber vor der ersten Veröffentlichung mit diesem
    # Stand (0.24.0): Jede veröffentlichte Fassung mit 2026-12-03 rechnet sie.
    '2026-12-03': 'Hat eine Wohnung mehrere Zähler derselben Kostenart, etwa Kaltwasser in '
                  'Küche und Bad, zählt der Verbrauch aller zusammen; bisher zählte nur der '
                  'erste. Dasselbe gilt bei den Heizkosten nach HeizkostenV für mehrere '
                  'Heizungs- oder Warmwasserzähler einer Wohnung. Ein Zähler in einer anderen '
                  'Einheit zählt nicht mit, ein Hinweis nennt ihn. Rechnen Sie einen Zeitraum '
                  'in mehreren Teilabrechnungen mit verschiedenen Kostenarten ab, zählt jede '
                  'Vorauszahlung nur noch in einer davon: in der zuerst festgesetzten. '
                  'Spätere Teilabrechnungen ziehen nur die übrigen Vorauszahlungen ab. '
                  'CO2-Kosten einer Heizrechnung, die direkt der Wohnung zugeordnet ist, '
                  'etwa bei einer Gasetagenheizung, werden nach dem Stufenmodell zwischen '
                  'Vermieter und Mieter geteilt. Zeigt ein Mieter mit eigenem Energievertrag '
                  'seine CO2-Kosten an, wird ihm der Vermieteranteil gutgeschrieben.',
    '2026-12-28': '„Wird diesem Mieter nicht berechnet“ im Kostenprofil gilt jetzt auch für '
                  'Rechnungen, die der Wohnung zugeordnet sind: Sie stehen mit 0,00 € auf der '
                  'Abrechnung, bisher zahlte der Mieter sie voll. Eine Heizrechnung aus einem '
                  'Zeitraum ohne Verbrauch wird nach Wohnfläche verteilt; bisher ließ sich die '
                  'Abrechnung dann nicht erstellen.',
    # Eigener Stand, einen Tag nach dem vorigen: 2026-12-28 steht schon in einer
    # Fassung für die Veröffentlichung, die diese Änderung nicht enthält.
    '2026-12-29': 'Wird nach Zählern abgerechnet und gibt es keinen Hauptzähler, steht der '
                  'Verbrauch einer leeren oder selbst genutzten Wohnung jetzt als '
                  'Vermieteranteil auf der Abrechnung; bisher fehlte er dort. Die Beträge der '
                  'Mieter ändern sich dadurch nicht.',
    '2026-12-30': 'Messen die Wohnungszähler zusammen mehr als der Hauptzähler, wird der '
                  'Rechnungsbetrag jetzt im Verhältnis der Wohnungszähler verteilt. Bisher '
                  'zahlten alle zusammen mehr, als auf der Rechnung steht. Beim Zweitarif gilt '
                  'das je Tarif. Zeigt der Hauptzähler gar keinen Verbrauch, wurde bisher nichts '
                  'verteilt; jetzt zählen auch dann die Wohnungszähler.',
}


def aenderungen_seit(regelstand):
    """Die Änderungstexte aller Regelstände nach ``regelstand``, älteste zuerst."""
    return [text for stand, text in sorted(REGEL_AENDERUNGEN.items()) if stand > (regelstand or '')]


def json_sicher(objekt):
    """Wandelt einen Wert in JSON-verträgliche Daten (R-DOC-02).

    Datum und Uhrzeit werden zu ISO-Zeichen, Dezimalzahlen zu Zeichenketten,
    Aufzählungen zu Listen, Datenklassen zu Wörterbüchern. Alles andere geht
    durch, oder -- falls JSON es nicht kennt -- als Zeichenkette, damit kein
    Schnappschuss an einem einzelnen Feld scheitert.
    """
    if objekt is None or isinstance(objekt, (str, int, bool, float)):
        return objekt
    if isinstance(objekt, Decimal):
        return str(objekt)
    if isinstance(objekt, (date, datetime)):
        return objekt.isoformat()
    if is_dataclass(objekt) and not isinstance(objekt, type):
        return {schluessel: json_sicher(wert)
                for schluessel, wert in asdict(objekt).items()}
    if isinstance(objekt, Mapping):
        return {str(schluessel): json_sicher(wert)
                for schluessel, wert in objekt.items()}
    if isinstance(objekt, (list, tuple, set, frozenset)):
        return [json_sicher(wert) for wert in objekt]
    return str(objekt)


# Felder, die nur in Worten sagen, was die Zahlen daneben schon tragen.
# Ändert eine neue Fassung allein ihren Wortlaut (Zahlformat, „m²“), rechnet
# die Abrechnung gleich und braucht keine Korrektur (NK-235). Die Hinweise
# an den Vermieter gehören dazu: 0.17.0 schreibt Beträge darin mit
# Tausenderpunkt und ergänzt den Zustellhinweis, an den Zahlen ändert beides nichts.
PROSA = frozenset({'description', 'rechenweg', 'warnings'})

# Felder, die nur innerhalb eines bestimmten Blocks reine Anzeige sind.
# Die Einheit der Zeile in ``meter_details`` war bei einer Direktrechnung
# früher die der Kostenart (Gas: „kWh“), heute ist sie die des Zählers
# („m³“). Ein Schnappschuss mit der alten Einheit rechnet trotzdem gleich:
# Die Einheit ist eine Angabe, keine Rechengröße (``zaehler_einheit``).
# Eng begrenzt: Die Einheit an den Zählern selbst und an anderer Stelle
# zählt weiter mit.
ANZEIGE_IM_BLOCK = {'meter_details': frozenset({'unit'})}


def _ohne_prosa(wert, anzeige=frozenset()):
    if isinstance(wert, Mapping):
        return {k: _ohne_prosa(v, ANZEIGE_IM_BLOCK.get(k, frozenset()))
                for k, v in wert.items() if k not in PROSA and k not in anzeige}
    if isinstance(wert, list):
        return [_ohne_prosa(v) for v in wert]
    return wert


def _texte(wert):
    if isinstance(wert, Mapping):
        for k, v in wert.items():
            yield k
            yield from _texte(v)
    elif isinstance(wert, list):
        for v in wert:
            yield from _texte(v)
    elif isinstance(wert, str):
        yield wert


def _traegt(text, name):
    # „Allgemeinstrom (Allgemeinverbrauch)“ und Ähnliches zählen mit.
    return text == name or text.startswith(name + ' (')


def _umbenannt(wert, frueher, heute):
    if isinstance(wert, Mapping):
        return {_umbenannt(k, frueher, heute): _umbenannt(v, frueher, heute)
                for k, v in wert.items()}
    if isinstance(wert, list):
        return [_umbenannt(v, frueher, heute) for v in wert]
    if isinstance(wert, str) and _traegt(wert, frueher):
        return heute + wert[len(frueher):]
    return wert


def mit_heutigen_namen(alt, neu):
    """Das alte Ergebnis mit den heutigen Katalognamen (betrkv.FRUEHERE_NAMEN).

    Nur wo das neue Ergebnis den früheren Namen nicht mehr trägt: gibt es
    ihn im Bestand noch (eigene Kostenart, Migration übersprungen), ist er
    eine andere Kostenart und bleibt stehen.
    """
    texte = set(_texte(neu))
    for frueher, heute in betrkv.FRUEHERE_NAMEN.items():
        if not any(_traegt(t, frueher) for t in texte):
            alt = _umbenannt(alt, frueher, heute)
    return alt


# Schlüssel, die eine spätere Fassung dem Ergebnis hinzugefügt hat und die
# nur wiederholen, was ein anderes Feld schon trägt. Ein Schnappschuss von
# davor kennt sie nicht und rechnet trotzdem gleich. ``vorbehalt_kostenarten``
# sind die IDs der Kostenarten, die ``vorbehalt`` beim Namen nennt.
NACHGETRAGEN = frozenset({'vorbehalt_kostenarten'})


def _ohne_nachgetragene(wert):
    if isinstance(wert, Mapping):
        return {k: v for k, v in wert.items() if k not in NACHGETRAGEN}
    return wert


def gleich_gerechnet(alt, neu):
    """Ob zwei Ergebnisse dieselben Zahlen tragen, gleich wie sie beschrieben sind."""
    alt, neu = _ohne_nachgetragene(alt), _ohne_nachgetragene(neu)
    return _ohne_prosa(mit_heutigen_namen(alt, neu)) == _ohne_prosa(neu)


def schnappschuss(vorgang, bill_data):
    """Liefert (eingangsdaten, ergebnis) für eine Version (R-DOC-02).

    Die Eingangsdaten sind der geladene Vorgang -- genau die Abschrift, auf
    der gerechnet wurde, nicht die Datenbank, die sich danach ändern kann.
    Das Ergebnis ist das volle Kern-Ergebnis mit Zeilen, Rechenweg, Belegliste,
    CO2-Ausweis und Vermieteranteil.
    """
    return json_sicher(vorgang), json_sicher(bill_data)
