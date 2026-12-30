"""Der Rechenkern der Nebenkostenabrechnung -- ohne Datenbank (NK-037).

Bis zu dieser Karte rechnete ``billing_engine.py`` mitten im Rechnen:
``Tenant.query.get``, ``Meter.query.filter_by``, ``db.or_`` standen zwischen
den Zeilen, die Geld verteilen. Wer eine Umlage pruefen wollte, brauchte eine
Flask-App, eine Sitzung, ein Schema und einen aufgebauten Objektgraphen. Das
ist der Grund, warum es fuer die Rechenregeln bisher keine
Stichprobe ueber hundert Faelle gab: jeder Fall kostete einen halben Graphen.

Hier steht nur noch das Rechnen. Das Modul importiert ``geld`` und die
Standardbibliothek, sonst nichts -- kein ``models``, kein ``db``, kein
``flask``. Die Eingabe ist ein ``Vorgang``: eine flache, eingefrorene
Abschrift dessen, was eine Abrechnung an Daten braucht. Wer ihn baut, steht in
``abrechnungsdaten.py``; dort und nur dort wird gefragt.

Was das einbringt:

* Ein Fall ist ein Datensatz, kein Objektgraph. NK-038 kann damit 200
  Zufallsfaelle durchrechnen, NK-039 zweimal denselben und die Ergebnisse
  vergleichen.
* Der Lesende sieht, woran eine Zahl haengt: am ``Vorgang``, an nichts sonst.
  Kein Nachladen im Hintergrund, keine Reihenfolgeabhaengigkeit.

Was diese Karte **nicht** tut: das Verhalten aendern. Die Umlageschleife ist
Zeile fuer Zeile dieselbe, samt ihrer Eigenheiten -- der Verbrauch bleibt
``float`` (nur Geld ist ``Decimal``) und die Tageszaehlung bleibt uneinheitlich
(NK-041 raeumt das auf). Ein Refactoring, das nebenbei Zahlen aendert, ist kein
Refactoring. Die Charakterisierungstests aus NK-003 sind das Netz darunter.

Der Ablauf im Bild -- rechne()
------------------------------

Das Bild stand bis NK-037 ueber ``billing_engine.py`` (NK-033). Es gehoert
dorthin, wo gerechnet wird, also hierher. Die Namen sind nachgezogen, der Weg
ist derselbe.

  Eingabe: ein Vorgang. Sein Zeitraum ist schon auf das Mietverhaeltnis
  gestutzt -- Einzug nach dem Beginn zieht den Beginn hoch, Auszug vor dem
  Ende zieht das Ende runter. Das erledigt der Lader.
      |
      v
  Umlageprofile des Mieters: kategorie_id -> billing_type.
  Fehlt fuer eine Kategorie das Profil, gilt 'qm'.
      |
      v
  rechnungen_im_umfang(): die Rechnungen des Zeitraums, eingeschraenkt auf
  kategorien_filter, wenn eine Auswahl uebergeben wurde. Der Vorgang traegt
  immer alle -- pruefe() braucht sie ungefiltert.
      |
      v
  flaechen_pruefung(): Gesamtflaeche und Befunde
      |   'warning' -> wandert in die Warnungen und spaeter in den Bericht
      |   'blocker' -> nur gemerkt. Geworfen wird er erst, wenn wirklich eine
      |                Position nach qm umgelegt werden soll (s.u.).
      v
  +---------------------- fuer jede Rechnung ----------------------+
  |                                                                 |
  |  Ueberschneidung mit dem Zeitraum?  nein -> Rechnung faellt raus |
  |      |                                                          |
  |      v                                                          |
  |  anteilig = betrag * (ueberschneidungstage / rechnungstage)     |
  |      |                                                          |
  |      v                                                          |
  |  welcher Weg?                                                   |
  |                                                                 |
  |   wohnung_id gesetzt (Rechnung gehoert einer Wohnung)           |
  |       fremde Wohnung -> Rechnung faellt raus                    |
  |       eigene Wohnung -> 100 % des anteiligen Betrags,           |
  |                         ausser beim Profil 'ignoriert' (unten)  |
  |                                                                 |
  |   'qm'             blocker aus flaechen_pruefung -> BillingDataError
  |                    sonst anteilig * (Wohnflaeche / Gesamtflaeche)
  |                                                                 |
  |   'personen'       voller Betrag * eigene / alle Personentage   |
  |                                                                 |
  |   'einheit'        anteilig * 1 / Zahl der aktiven Wohnungen    |
  |                                                                 |
  |   'direkt'         ueber Zaehler -- zweites Bild unten          |
  |   'nur_allgemein'                                               |
  |                                                                 |
  |   'ignoriert'      0,00 EUR, Position bleibt trotzdem sichtbar, |
  |                    auch bei einer Rechnung der eigenen Wohnung  |
  |                                                                 |
  |      |                                                          |
  |      v                                                          |
  |  Position bauen: Beschreibung, sub_items (Eigenverbrauch und    |
  |  Anteil Allgemein getrennt), meter_details, Belegname --        |
  |  und den Betrag auf die Summe addieren                          |
  +-----------------------------------------------------------------+
      |
      v
  Vorauszahlungen des Mieters im Zeitraum summieren
      |
      v
  balance = Summe der Positionen - Vorauszahlungen
      |
      v
  Ausgabe: line_items, total_amount, prepayments, prepaid_amount,
           balance, warnings

Eine Position mit 0,00 EUR verschwindet nicht immer: bei 'direkt',
'ignoriert' und 'nur_allgemein' bleibt sie stehen. Ein Mieter soll sehen, dass
die Kategorie bedacht wurde, statt sie im Bericht zu vermissen. 'ignoriert' ist
ein Verzicht des Vermieters (D-46): Er gilt fuer Haus- und Wohnungsrechnungen
gleich und erzeugt keine eigene Vermieterposition.

Der Zaehlerweg -- 'direkt' und 'nur_allgemein'
----------------------------------------------

  Kategorie mit Zaehler (braucht_zaehler) oder Abwasser?
      nein -> 0,00 EUR, "Nur Allgemein (Fehler: Kategorie hat keinen Zaehler)"
      ja
      |
      v
  Abwasser wird am Wasserzaehler gemessen, nicht an einem eigenen. Traegt der
  Vorgang eine wasser_kategorie_id, rechnet der Zweig ab hier auf deren
  Zaehlern.
      |
      v
  Hauptzaehler der Immobilie vorhanden?
      |
      +-- ja --> Allgemein = max(0, Hauptzaehler - Summe aller Wohnungszaehler)
      |          Preis je Einheit = betrag / Hauptzaehlerverbrauch
      |          Die Allgemeinkosten werden nach Personentagen verteilt, nicht
      |          nach Koepfen: wer zwei Monate im Jahr da war, traegt zwei
      |          Monate.
      |             'direkt' mit eigenem Zaehler
      |                 -> Eigenverbrauch * Preis + Anteil Allgemein
      |             sonst
      |                 -> nur der Anteil Allgemein
      |
      +-- nein -> Preis je Einheit = betrag / Summe der Wohnungszaehler
                  'direkt' mit eigenem Zaehler
                      -> Eigenverbrauch * Preis (ohne Allgemein-Anteil, weil
                         ohne Hauptzaehler niemand weiss, wie gross er ist)
                      -> der Verbrauch leerer und eigengenutzter Wohnungen
                         * Preis steht im Vermieteranteil (R-NUM-05)
                  sonst
                      -> 0,00 EUR, "Entfaellt, da kein Hauptzaehler existiert"

Zaehlerstaende liegen selten genau auf den Stichtagen. verbrauch_detail()
rechnet deshalb zwischen den beiden umliegenden Staenden linear und gibt neben
dem Verbrauch immer mit aus, wie weit der naechste echte Stand vom Stichtag
entfernt lag (TOLERANCE_DAYS als Mass fuer "noch gut"). Die Ampel in pruefe()
und die Anzeige im Bericht haengen an genau diesen Feldern.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Mapping, NamedTuple, Optional, Sequence

from nebenkostenfix.abrechnungsart import VORGABE, aufzaehlung, ist_gueltig
from nebenkostenfix import betrkv
from nebenkostenfix import co2
from nebenkostenfix.geld import (NULL, dec, restcent_auf_letzte, runde,
                                 runde_einheitspreis, summe,
                                 text as geld_text)
from nebenkostenfix import heizung
from nebenkostenfix import lohnausweis
from nebenkostenfix.haushalt import Stand as Haushaltsstand
# Zwei Vorgaben mit demselben Namen, aber verschiedenen Dingen: die
# Abrechnungsart 'qm' fuer Kostenarten ohne Profil (oben), und die
# Haushaltsgrösse 1 fuer Haushalte ohne Eintrag (NK-046). Das Alias folgt
# dem Muster der Nutzungsart darunter.
from nebenkostenfix.haushalt import VORGABE as HAUSHALT_VORGABE, personentage
from nebenkostenfix.leerstand import EIGENNUTZUNG, GRUND_TEXT, LEERSTAND
from nebenkostenfix.leerstand import Einheit as Leerstandseinheit
from nebenkostenfix.leerstand import bilanzen as leerstandsbilanzen
from nebenkostenfix.leerstand import unbelegte_flaechentage, unbelegte_tage
from nebenkostenfix.nutzung import VORGABE as NUTZUNG_VORGABE
from nebenkostenfix.nutzung import ablehnung as nutzungs_ablehnung
from nebenkostenfix.nutzung import ist_abrechenbar, objektart
from nebenkostenfix.zeitraum import grenze, letzter_tag, mietende, tage, ueberschneidung

#: Fenster fuer die Zaehlerstandssuche, unveraendert aus BillingEngine.
TOLERANCE_DAYS = 10


class BillingDataError(Exception):
    """Die Stammdaten reichen fuer diese Abrechnung nicht aus.

    Traegt eine fertige deutsche Meldung fuer den Vermieter. Die Routen in
    app.py geben sie als 400 zurueck, nicht als 500 mit Stacktrace (NK-027).
    Sie steht hier und nicht in ``billing_engine.py``, weil der Kern sie wirft;
    ``billing_engine`` reicht den Namen nur weiter, damit bestehende Importe
    und ``except``-Zweige unveraendert bleiben.
    """


# ---------------------------------------------------------------------------
# Die Eingabe: ein Vorgang
# ---------------------------------------------------------------------------
#
# Alle Bestandteile sind eingefroren. Das ist keine Zierde: der Kern darf seine
# Eingabe nicht veraendern, sonst haengt das Ergebnis des zweiten Aufrufs am
# ersten -- genau die Eigenschaft, die NK-039 ausschliessen soll.


@dataclass(frozen=True)
class Stand:
    """Ein Zaehlerstand. ``wert_nt`` ist der Niedertarif, meist None.

    ``art`` ist die Ablesungsart (NK-051, R-HK-04): die gewoehnliche
    Ablesung, oder -- nur zum Datum eines Nutzerwechsels -- die
    Zwischenablesung, die die Grenze zwischen zwei Mietverhaeltnissen
    misst (§ 9b HeizkostenV).
    """

    datum: date
    wert: float
    wert_nt: Optional[float] = None
    art: str = heizung.ABLESUNG

    @property
    def gesamt(self) -> Decimal:
        """Hoch- plus Niedertarif als Decimal -- so rechnete es die Engine."""
        return Decimal(str(self.wert)) + Decimal(str(self.wert_nt or 0))


@dataclass(frozen=True)
class Wechsel:
    """Ein Zaehlerwechsel in einer Kette (NK-258): am ``datum`` endet der
    alte Zaehler mit ``endstand``, der neue beginnt mit ``anfangsstand``.

    Beide Staende sind die echten, abgelesenen. ``versatz`` ist, was die
    Kette auf jeden spaeteren Stand addiert, damit sie stetig weiterlaeuft
    -- ueber mehrere Wechsel aufsummiert.
    """

    datum: date
    alt: str
    endstand: Decimal
    neu: str
    anfangsstand: Decimal
    versatz: Decimal


@dataclass(frozen=True)
class Zaehler:
    id: int
    nummer: str
    kategorie_id: int
    kategorie_name: str
    ist_hauptzaehler: bool
    immobilie_id: int
    wohnung_id: Optional[int] = None
    staende: tuple = ()
    # Fuer welche Heizungsanlage dieser Zaehler erfasst (NK-049, D-45).
    # None heisst: fuer keine -- der Regelfall. Ein gesetzter Wert macht ihn
    # zum Zaehler dieser Anlage, und nur solche Zaehler bilden den Nenner des
    # Verbrauchsanteils nach § 7 Abs. 1 Satz 1. Seit NK-050 entscheidet die
    # Einheit, was er zaehlt: Kubikmeter das Warmwasser (§ 8), sonst die
    # Waerme (§ 7) -- siehe ist_warmwasserzaehler.
    heizungsanlage_id: Optional[int] = None
    # Die BetrKV-Nummer der Kostenart dieses Zaehlers (NK-121, F-51). Aus
    # ihr kommt die Einheit -- nicht aus dem Namen: die verbundene Anlage
    # (Nr. 6) heisst "Warmwasser" und misst trotzdem Kilowattstunden.
    # None heisst: eine Probe ohne Katalog, dann raet der Name.
    kategorie_betrkv_nr: Optional[int] = None
    # Der Zaehler, den dieser ersetzt hat (NK-258), oder None. Der Kern
    # verbindet beide in verkette() zu einer Kette.
    ersetzt_id: Optional[int] = None
    # Die Wechsel, aus denen verkette() diese Kette gebaut hat, nach Datum.
    wechsel: tuple = ()
    # Was dieser Zaehler misst (Phase 55) -- 'm³' oder 'kWh', oder None.
    # None heisst: nimm, was die Kostenart vorgibt; so rechnen alle
    # Bestandszaehler weiter wie bisher. Gesetzt wird das Feld, wo die
    # Kostenart nicht passt: ein Warmwasser-Waermemengenzaehler misst
    # Kilowattstunden (§ 9 Abs. 2 Satz 1 HeizkostenV), obwohl Nr. 5 im
    # Katalog eine Kubikmeter-Kostenart ist. Es aendert **nur** die
    # Angabe in der Abrechnung, nie die Zuordnung zu § 7 oder § 8 --
    # die entscheidet der Zweck, siehe ist_warmwasserzaehler.
    einheit: Optional[str] = None
    # Ob das Geraet fernablesbar ist (R-HK-05):
    # 'ja', 'nein' oder 'unbekannt'. Nur Auskunft fuer den Hinweis zur
    # 3-%-Kuerzung; gerechnet wird damit nicht.
    fernablesbar: str = heizung.FERNABLESBAR_UNBEKANNT


@dataclass(frozen=True)
class Kategorie:
    id: int
    name: str
    braucht_zaehler: bool
    #: Nummer nach § 2 BetrKV (NK-044); ``None`` bei Proben ohne Katalog.
    betrkv_nr: Optional[int] = None


#: § 2 Nr. 3 BetrKV, im Katalog „Entwässerung“.
BETRKV_NR_ENTWAESSERUNG = 3


def ist_abwasser(kategorie: Kategorie) -> bool:
    """Wird die Kostenart am Frischwasser gemessen (NK-114, D-56)?

    Entscheidet die Katalognummer: Nr. 3 ist das Abwasser, ausser dem
    Niederschlagswasser, das nach Flaeche geht und an keinem Zaehler haengt.
    Bis NK-114 fragte der Rechenkern den Namen nach „abwasser“ ab -- seit
    dem Katalog (NK-044) heisst die Nr. 3 aber „Entwässerung“, und die
    Position fiel still auf 0,00. Ohne Nummer (Proben ohne Katalog) bleibt
    der Name die Auskunft.
    """
    name = (kategorie.name or '').lower()
    # Der Katalog kennt das Niederschlagswasser als eigenen Eintrag der
    # Nr. 3 (NK-117, D-72); woran es zu erkennen ist, sagt betrkv.
    if betrkv.ist_niederschlag(kategorie.name):
        return False
    if kategorie.betrkv_nr is not None:
        return kategorie.betrkv_nr == BETRKV_NR_ENTWAESSERUNG
    return any(x in name for x in ('abwasser', 'schmutzwasser', 'entwäss'))


@dataclass(frozen=True)
class Beleg:
    """Der Nachweis zu einer Rechnung, in beiden Formen des Altbestands.

    Entweder haengt ein ``InvoiceDocument`` daran (``dateiname``/``pfad``,
    dazu die Seitenangabe) oder nur ein Dateipfad aus der Zeit davor
    (``pfad_alt``). Welche Form gewinnt, entscheidet ``beleg_angabe``.
    """

    dateiname: Optional[str] = None
    pfad: Optional[str] = None
    seiten: Optional[str] = None
    pfad_alt: Optional[str] = None


@dataclass(frozen=True)
class Rechnung:
    id: int
    kategorie: Kategorie
    betrag: Decimal
    beginn: date
    ende: date
    wohnung_id: Optional[int] = None
    nummer: Optional[str] = None
    versorger_id: Optional[int] = None
    versorger_name: Optional[str] = None
    # Das Datum des Belegs (NK-058), wie er es ausweist. NULL heisst: nicht
    # angegeben -- der Kern rechnet damit nicht, die Belegliste weist es
    # aus, wo es da ist, und schweigt, wo es fehlt.
    rechnungsdatum: Optional[date] = None
    beleg: Beleg = field(default_factory=Beleg)
    # Zu welcher Heizungsanlage diese Rechnung gehoert und welcher der acht
    # Posten des § 7 Abs. 2 HeizkostenV sie ist (NK-048, D-44). Beides steht
    # an der Rechnung, nicht an der Kostenart: dieselbe Kostenart "Heizung"
    # traegt im Jahr den Brennstoff, die Wartung und den Ablesedienst.
    heizungsanlage_id: Optional[int] = None
    heizkostenart: Optional[str] = None
    # Die CO2-Angaben der Lieferantenrechnung (NK-053): Emissionsmenge in
    # kg und CO2-Kosten in Euro, wie der Beleg sie ausweist. ``None`` heisst
    # keine Angabe -- und ohne Angabe gibt es keine Einstufung, sondern die
    # blockierende Warnung des R-CO2-02. Emissionen zu rechnen statt zu
    # uebernehmen waere ein erfundener Messwert (D-54).
    co2_kosten: Optional[Decimal] = None
    co2_emission_kg: Optional[Decimal] = None
    # Die Preise je Tarif einer Dualtarifrechnung (NK-055). ``None`` heisst
    # Einheitstarif oder keine Angabe -- dann faellt der Zaehlerweg auf den
    # einen Mischpreis zurueck, den es vor dieser Karte gab. Der Betrag der
    # Rechnung bleibt auch beim Dualtarif die verbindliche Summe: die Preise
    # bestimmen nur, wie er zwischen HT und NT gesplitet wird.
    preis_ht: Optional[Decimal] = None
    preis_nt: Optional[Decimal] = None
    # Der verbrauchsunabhaengige Teil des Betrags (F-137). Bei einer
    # Wohnungsrechnung mit Zaehler folgt er den Tagen, nur der Rest dem
    # Zaehler. ``None`` heisst keine Angabe: alles nach Zaehler wie bisher.
    grundpreis: Optional[Decimal] = None
    # Art und Lohnanteil nach § 35a EStG (NK-268, R-35A-01). Nur fuer den
    # Ausweis; kein Betrag haengt daran. ``None`` heisst keine Angabe.
    art_35a: Optional[str] = None
    lohnanteil: Optional[Decimal] = None
    # Die abgerechnete Menge in kWh, wie der Beleg sie ausweist. Nur zur
    # Plausibilisierung der Zaehlereinheit (siehe einheit_gegen_rechnung);
    # kein Betrag haengt daran. ``None`` heisst keine Angabe, keine Pruefung.
    menge_kwh: Optional[Decimal] = None

    @property
    def ende_grenze(self) -> date:
        """Die obere Grenze des Rechnungszeitraums, halboffen (R-NUM-03).

        Eine Rechnung ueber "01.01. bis 31.12." meint beide Raender, also
        liegt ihre Grenze auf dem 01.01. des Folgejahres.
        """
        return grenze(self.ende)


@dataclass(frozen=True)
class Heizungsanlage:
    """Eine zentrale Heizungsanlage, wie der Kern sie sieht (NK-048/NK-049).

    ``verbrauchsanteil_prozent`` ist der Satz des § 7 Abs. 1 Satz 1: 50 bis
    70 vom Hundert der Kosten gehen nach erfasstem Waermeverbrauch, der Rest
    nach Wohnflaeche. Der Satz haengt am Gebaeude, nicht an der Kostenart und
    nicht am Mieter -- deshalb steht er hier und nicht im Kostenprofil.

    ``sonderfall_70`` ist § 7 Abs. 1 Satz 2: erfuellt das Gebaeude das
    Anforderungsniveau der WSchV 1994 nicht, wird mit Oel oder Gas geheizt
    und sind die freiliegenden Leitungen ueberwiegend gedaemmt, dann sind es
    **zwingend** 70 vom Hundert. Die Datenbank haelt das als Bedingung fest;
    hier ist es eine Angabe fuer die Begruendung auf dem Blatt.

    Die sechs Felder ab ``warmwasser_weg`` sind § 9 HeizkostenV (NK-050): bei
    einer verbundenen Anlage wird die auf das Warmwasser entfallende
    Waermemenge ermittelt -- gemessen, gerechnet oder geschaetzt -- und die
    Kosten werden danach getrennt, **bevor** irgendetwas verteilt wird. Sie
    stehen an der Anlage und nicht am Zaehler (D-50), gelten fuer den
    gerechneten Zeitraum und tragen keine Historie (F-35).
    """

    id: int
    name: str
    versorgt: str = heizung.HEIZUNG
    verbrauchsanteil_prozent: int = heizung.ANTEIL_VORGABE
    sonderfall_70: bool = False
    warmwasser_weg: Optional[str] = None
    warmwasser_kwh: Optional[Decimal] = None
    warmwasser_volumen_m3: Optional[Decimal] = None
    warmwasser_temperatur_c: Optional[Decimal] = None
    brennstoff_menge: Optional[Decimal] = None
    heizwert_kwh: Optional[Decimal] = None


@dataclass(frozen=True)
class Wohnung:
    id: int
    name: str
    qm: Optional[float]
    ist_aktiv: bool = True
    # Die drei Stammdaten aus NK-045. Sie haben Vorgabewerte, weil jede
    # Stichprobe und jeder Altbestand ohne sie auskommen muss -- und weil
    # die Vorgabe genau das ist, was vor NK-045 gerechnet wurde: Wohnraum,
    # kein Selbstversorger, vom Vermieter nicht bewohnt.
    nutzungsart: str = NUTZUNG_VORGABE
    # Wer seine Waerme selbst erzeugt, nimmt an der Heizungsanlage des
    # Hauses nicht teil (R-CO2-03). Gerechnet wird damit noch nicht -- das
    # kommt mit dem Heizkostenmodul; hier steht der Wert, damit der Kern
    # ihn nicht erst nachtraeglich geliefert bekommen muss.
    selbstversorger: bool = False
    # Eine vom Vermieter bewohnte Einheit ist nicht leer und hat doch
    # keinen Mieter (R-NUM-05, Leerstandsausweis in NK-047).
    eigennutzung: bool = False
    # Heizungsanlage nach § 43 Abs. 1 GModG: nur der Hinweis auf § 5a
    # CO2KostAufG ab 01.01.2028, gerechnet wird damit nicht.
    heizung_gmodg: bool = False


@dataclass(frozen=True)
class CO2Erstattung:
    """Ein Erstattungsantrag des Mieters mit eigenem Liefervertrag.

    § 6 Abs. 2 CO2KostAufG: Der Mieter ermittelt die CO2-Kosten seines
    Lieferzeitraums selbst und zeigt den Vermieteranteil in Textform an;
    der Vermieter verrechnet ihn mit der naechsten Abrechnung. ``anzeige``
    ist der Tag der Anzeige, ``rechnungsdatum`` der der Lieferantenrechnung.
    """

    id: int
    liefer_beginn: date
    liefer_ende: date
    emission_kg: Decimal
    kosten: Decimal
    rechnungsdatum: Optional[date]
    anzeige: date


@dataclass(frozen=True)
class Mieter:
    id: int
    name: str
    einzug: date
    auszug: Optional[date]
    wohnung_id: int
    # Wie viele Personen ab wann zu diesem Mietverhaeltnis gehoeren
    # (R-NUM-04). Eine Folge von ``(gueltig_ab, personen)`` und keine Zahl:
    # ein Kind wird geboren, ein Partner zieht ein, und die Umlage muss dem
    # taggenau folgen. Leer heisst Einpersonenhaushalt -- ``haushalt.VORGABE``
    # und der Wert, den die Wanderung aus NK-045 dem Altbestand gab.
    haushaltsgroessen: Sequence[Haushaltsstand] = ()


@dataclass(frozen=True)
class Zahlung:
    datum: date
    betrag: Decimal


@dataclass(frozen=True)
class Vorgang:
    """Alles, was eine Abrechnung an Daten braucht -- und nichts sonst.

    ``beginn`` und ``ende`` sind bereits auf das Mietverhaeltnis gestutzt: ein
    Mieter, der im Maerz einzieht, hat hier den 1. Maerz stehen, nicht den
    1. Januar. Das Stutzen gehoert zum Laden, nicht zum Rechnen, sonst muesste
    jeder Stichprobenfall es nachbauen.

    Genau dieses Stutzen macht ``ende`` zweideutig: mal ist es das Ende des
    Abrechnungszeitraums, mal der letzte Miettag des Mieters. Gerechnet wird
    deshalb nie mit ``ende``, sondern mit ``ende_grenze`` -- das Feld bleibt
    fuer die Anzeige, die Grenze fuer die Tage.
    """

    mieter: Mieter
    wohnung: Wohnung
    immobilie_id: int
    immobilie_name: str
    beginn: date
    ende: date
    wohnungen: tuple = ()
    mieter_der_immobilie: tuple = ()
    profile: Mapping[int, str] = field(default_factory=dict)
    prozentanteile: Mapping[int, Decimal] = field(default_factory=dict)
    # Für Summenprüfung und Restanteil braucht die Umlage auch die Profile
    # der Nachbarn, einschließlich Vor- und Nachmietern.
    profile_der_immobilie: Mapping[int, Mapping[int, str]] = field(default_factory=dict)
    prozentanteile_der_immobilie: Mapping[int, Mapping[int, Decimal]] = field(default_factory=dict)
    heizkostenv_bestaetigungen: frozenset[tuple[int, int]] = frozenset()
    rechnungen: tuple = ()
    zaehler: tuple = ()
    zahlungen: tuple = ()
    # Die Heizungsanlagen der Immobilie (NK-048/NK-049). Leer heisst: das
    # Objekt hat keine erfasste Anlage, und Heizkosten laufen wie bisher als
    # gewoehnliche Kostenarten ueber das Kostenprofil.
    heizungsanlagen: tuple = ()
    #: Die Kategorie, an deren Zaehler das Abwasser haengt (objektweit).
    wasser_kategorie_id: Optional[int] = None
    #: Auf diese Kategorien beschraenkt der Vermieter die Abrechnung; None
    #: heisst: alle. ``rechnungen`` enthaelt immer alle Rechnungen des
    #: Zeitraums, weil die Vorpruefung sie auch ungefiltert braucht.
    kategorien_filter: Optional[tuple] = None
    #: Der vereinbarte, nicht auf den Mieter gestutzte Abrechnungszeitraum
    #: ``(beginn, ende)`` und die Rechnungen darin. Nur die Einstufung der
    #: gesondert versorgten Wohnungen (§ 5 Abs. 1 S. 2/S. 5 CO2KostAufG)
    #: liest sie. ``None`` heisst: wie ``beginn``/``ende``/``rechnungen``.
    abrechnungszeitraum: Optional[tuple] = None
    rechnungen_des_zeitraums: Optional[tuple] = None
    #: Vorauszahlungen des Zeitraums, die eine früher festgeschriebene
    #: Abrechnung desselben Mietverhältnisses schon angerechnet hat (etwa
    #: eine Teilabrechnung mit anderen Kostenarten). Sie stehen nicht in
    #: ``zahlungen`` und werden nur im Hinweis genannt.
    zahlungen_anderswo: tuple = ()
    #: Vorauszahlungen, die der Schnappschuss einer früher festgeschriebenen
    #: Abrechnung nennt, die es so aber nicht mehr gibt (danach geändert
    #: oder gelöscht). Nur für den Hinweis.
    zahlungen_entfallen: tuple = ()
    #: Vorauszahlungen, die mehr als eine früher festgeschriebene Abrechnung
    #: desselben Mietverhältnisses angerechnet hat (Altbestand oder Korrektur
    #: einer früheren Teilabrechnung). Nur für den Hinweis.
    zahlungen_mehrfach: tuple = ()
    #: Beim Nachrechnen einer Abrechnung: Vorauszahlungen in ``zahlungen``,
    #: die eine später festgeschriebene Abrechnung desselben
    #: Mietverhältnisses auch angerechnet hat. Sie bleiben angerechnet und
    #: werden nur im Hinweis genannt.
    zahlungen_auch_spaeter: tuple = ()
    #: Die Erstattungsantraege dieses Mietverhaeltnisses nach § 6 Abs. 2
    #: CO2KostAufG (``CO2Erstattung``), die diese Abrechnung verrechnet:
    #: angezeigt und noch in keiner anderen festgesetzten Abrechnung.
    co2_erstattungen: tuple = ()

    @property
    def ende_grenze(self) -> date:
        """Die obere Grenze des abzurechnenden Zeitraums, halboffen (R-NUM-03).

        Hier loest sich die Zweideutigkeit von ``ende`` auf, und zwar an der
        einzigen Stelle, an der die noetige Auskunft vorliegt: am Mieter.
        ``Mieter.auszug`` ist schon die Grenze, der Tag nach dem letzten
        Miettag (der Lader rechnet um, F-118). Liegt sie im Zeitraum, gilt
        sie. Sonst ist ``ende`` ein Zeitraumende und die Grenze liegt einen
        Tag weiter.

        Ohne diese Unterscheidung bekommt der Wechseltag zwei Rechnungen: bei
        einem Auszug am 30.06. zahlten Vor- und Nachmieter zusammen 367 von
        366 Tagen.
        """
        return mietende(
            self.mieter.auszug if self.mieter.auszug and self.mieter.auszug <= self.ende else None,
            grenze(self.ende),
        )


# ---------------------------------------------------------------------------
# Zaehler im Vorgang finden
# ---------------------------------------------------------------------------
#
# Die Engine fragte ``Meter.query.filter_by(...).first()`` -- ohne
# ``order_by``, also in der Reihenfolge, die SQLite liefert, praktisch nach
# ``id``. Die Suche hier sortiert ausdruecklich nach ``id`` und ist damit
# festgelegt statt zufaellig gleich.


def _anschliessen(alt: Zaehler, neu: Zaehler) -> Zaehler:
    """Den neuen Zaehler an den alten haengen: eine Kette mit stetigen Staenden.

    Der erste Stand des neuen ist der Wechseltag. Bis dahin gelten die Staende
    des alten, danach die des neuen, um den Unterschied von Endstand und
    Anfangsstand verschoben -- je Zaehlwerk, damit Hoch- und Niedertarif
    getrennt bleiben (NK-055). Der Verbrauch ueber den Wechsel ist dann die
    Summe beider Teile, und verbrauch_in() rechnet ohne Sonderfall.
    """
    neu_staende = sorted(neu.staende, key=lambda s: s.datum)
    if not neu_staende:
        return alt  # ohne Anfangsstand ist der Wechseltag unbekannt
    wechseltag = neu_staende[0].datum
    # shortcut: fehlt der Endstand genau am Wechseltag, gilt der letzte davor und
    # der Verbrauch dazwischen fehlt; der Wechseldialog legt beide Staende zugleich an.
    vorher = [s for s in sorted(alt.staende, key=lambda s: s.datum) if s.datum <= wechseltag]
    if not vorher:
        return neu
    ende, anfang = vorher[-1], neu_staende[0]
    d_ht = dec(ende.wert) - dec(anfang.wert)
    d_nt = dec(ende.wert_nt or 0) - dec(anfang.wert_nt or 0)

    def verschoben(s: Stand) -> Stand:
        nt = (None if s.wert_nt is None and ende.wert_nt is None
              else float(dec(s.wert_nt or 0) + d_nt))
        return replace(s, wert=float(dec(s.wert) + d_ht), wert_nt=nt)

    bisher = alt.wechsel[-1].versatz if alt.wechsel else Decimal(0)
    wechsel = Wechsel(datum=wechseltag, alt=alt.wechsel[-1].neu if alt.wechsel else alt.nummer,
                      endstand=ende.gesamt - bisher, neu=neu.nummer,
                      anfangsstand=anfang.gesamt, versatz=ende.gesamt - anfang.gesamt)
    return replace(neu, nummer=f'{alt.nummer} / {neu.nummer}',
                   staende=tuple(vorher) + tuple(verschoben(s) for s in neu_staende[1:]),
                   wechsel=alt.wechsel + (wechsel,))


def verkette(zaehler: Sequence[Zaehler]) -> list:
    """Jeder ersetzte Zaehler geht in der Kette seines Nachfolgers auf (NK-258).

    Ohne ``ersetzt_id`` bleibt die Liste, wie sie ist. Ein Verweis auf einen
    Zaehler ausserhalb der Liste zaehlt nicht.
    """
    nach_id = {z.id: z for z in zaehler}
    ersetzt = {z.ersetzt_id for z in zaehler if z.ersetzt_id in nach_id}

    def kette(z: Zaehler, gesehen: frozenset) -> Zaehler:
        alt = nach_id.get(z.ersetzt_id)
        if alt is None or alt.id in gesehen:  # ein Kreis endet hier
            return z
        return _anschliessen(kette(alt, gesehen | {z.id}), z)

    return [kette(z, frozenset()) for z in zaehler if z.id not in ersetzt]


def _nach_id(zaehler: Sequence[Zaehler]) -> list:
    return sorted(verkette(zaehler), key=lambda z: z.id)


def hauptzaehler(vorgang: Vorgang, kategorie_id: int) -> Optional[Zaehler]:
    """Der Hauptzaehler der Immobilie fuer diese Kategorie, oder None."""
    for z in _nach_id(vorgang.zaehler):
        if z.immobilie_id == vorgang.immobilie_id and z.kategorie_id == kategorie_id and z.ist_hauptzaehler:
            return z
    return None


def wohnungszaehler(vorgang: Vorgang, kategorie_id: int,
                    wohnung_id: Optional[int] = None) -> Optional[Zaehler]:
    """Der Zaehler dieser (oder der genannten) Wohnung fuer diese Kategorie, oder None."""
    wohnung_id = wohnung_id or vorgang.wohnung.id
    for z in _nach_id(vorgang.zaehler):
        if z.wohnung_id == wohnung_id and z.kategorie_id == kategorie_id and not z.ist_hauptzaehler:
            return z
    return None


def wohnungszaehler_alle(vorgang: Vorgang, kategorie_id: int,
                         wohnung_id: Optional[int] = None) -> list:
    """Alle Zaehler dieser (oder der genannten) Wohnung fuer diese Kategorie.

    Eine Wohnung kann zwei Zaehler derselben Kostenart haben, Kaltwasser in
    Kueche und Bad. ``wohnungszaehler`` nennt nur den ersten; wer den
    Verbrauch der Wohnung braucht, nimmt alle. Ein getauschter Zaehler ist
    mit seinem Nachfolger schon eine Kette (verkette) und steht hier einmal.
    """
    wohnung_id = wohnung_id or vorgang.wohnung.id
    return [
        z for z in _nach_id(vorgang.zaehler)
        if z.wohnung_id == wohnung_id and z.kategorie_id == kategorie_id and not z.ist_hauptzaehler
    ]


def unterzaehler(vorgang: Vorgang, kategorie_id: int) -> list:
    """Alle Nicht-Hauptzaehler der Immobilie fuer diese Kategorie."""
    return [
        z for z in _nach_id(vorgang.zaehler)
        if z.immobilie_id == vorgang.immobilie_id and z.kategorie_id == kategorie_id and not z.ist_hauptzaehler
    ]


def einheitlich_je_wohnung(zaehler: Sequence[Zaehler]) -> tuple:
    """Teilt Zaehler in die, deren Verbrauch je Wohnung addiert wird, und den Rest.

    Zusammengezaehlt wird nur, was dieselbe Masse zeigt: m³ und kWh ergeben
    zusammen keine Zahl mit Bedeutung. Massgeblich ist in jeder Wohnung der
    erste Zaehler (kleinste id) -- der, den die Abrechnung schon immer nahm.
    Zurueck kommt ``(gerechnet, ausgelassen)``; ``ausgelassen`` als Paare
    ``(zaehler, erster Zaehler seiner Wohnung)``.

    Hauszaehler ohne Wohnung (``wohnung_id`` None) gehoeren zu keiner
    Wohnung und werden unveraendert durchgereicht: Sie sind keine Gruppe,
    ihre Einheiten werden nicht gegeneinander geprueft.
    """
    erste: dict = {}
    gerechnet, ausgelassen = [], []
    for z in zaehler:
        if z.wohnung_id is None:
            gerechnet.append(z)
            continue
        erster = erste.setdefault(z.wohnung_id, z)
        if zaehler_einheit(z) == zaehler_einheit(erster):
            gerechnet.append(z)
        else:
            ausgelassen.append((z, erster))
    return gerechnet, ausgelassen


def _je_wohnung(zaehler: Sequence[Zaehler]) -> dict:
    """Die Zaehler nach Wohnung, je Wohnung eine Liste (fuer den Vermieteranteil)."""
    gruppen: dict = {}
    for z in zaehler:
        gruppen.setdefault(z.wohnung_id, []).append(z)
    return gruppen


def zaehler_vorhanden(vorgang: Vorgang, kategorie_id: int) -> bool:
    """Haengt an dieser Kostenart irgendein Zaehler des Hauses? (NK-105, D-63)

    ``braucht_zaehler`` heisst nur, dass ohne Zählerstand keine Abrechnung
    moeglich ist -- es ist kein Erlaubniskennzeichen. Ob der Zaehlerweg
    beschritten wird, entscheidet die Existenz eines Zaehlers, nicht die
    Pflicht: ein Allgemeinstromzaehler ist real, auch wenn § 2 BetrKV fuer
    Beleuchtung keinen Pflichtzaehler kennt.
    """
    return (
        hauptzaehler(vorgang, kategorie_id) is not None
        or wohnungszaehler(vorgang, kategorie_id) is not None
        or bool(unterzaehler(vorgang, kategorie_id))
    )


# ---------------------------------------------------------------------------
# Einheiten und Belege
# ---------------------------------------------------------------------------


def zaehler_einheit(zaehler) -> str:
    """Die Masseinheit, die dieser Zaehler anzeigt.

    Erst das Feld am Zaehler (Phase 55), dann die Ableitung aus der
    Kostenart. So rechnet jeder Bestandszaehler unveraendert weiter -- die
    Wanderung ``e8b4a7c25f91`` hat ihm genau die abgeleitete Einheit
    eingetragen --, und wer ein Geraet hat, das die Kostenart nicht
    vorhersieht, traegt sie von Hand ein.

    Die Einheit ist eine **Angabe**, keine Rechengroesse: sie steht in der
    Abrechnung, damit der Mieter den Rechenweg lesen kann (R-DOC-01). Die
    Verteilung selbst ist einheitenneutral, weil der Anteil
    ``eigener / gesamt`` sich herauskuerzt. Welche Vorschrift gilt, sagt
    ``ist_warmwasserzaehler`` -- und das haengt am Zweck, nicht hier.
    """
    return zaehler.einheit or einheit_fuer(
        zaehler.kategorie_name, zaehler.kategorie_betrkv_nr)


def pruefe_heizkosten_zuordnung(vorgang: Vorgang) -> list:
    """Heizkostenrechnungen, die nach Flaeche zerfallen, ohne es zu sollen.

    Gibt die Warntexte zurueck -- je betroffener Rechnung einen, nicht
    einen pauschalen Satz. Welche Rechnung es ist, muss dastehen: der
    Vermieter soll sie finden, nicht suchen.

    Die vier Bedingungen stehen bei ``HINWEIS_HEIZKOSTEN_OHNE_ZUORDNUNG``
    und sind der eigentliche Inhalt dieser Funktion.
    """
    if len(vorgang.wohnungen) < 2:
        return []
    offen = []
    for posten in vorgang.rechnungen:
        nummer = posten.kategorie.betrkv_nr if posten.kategorie else None
        if nummer not in betrkv.GESPERRT:
            continue
        if posten.wohnung_id is not None or posten.heizungsanlage_id is not None:
            continue
        # Fuenfte Bedingung, und sie hat die erste Fassung widerlegt: hat
        # die Kostenart Zaehler, verteilt der Kern nach Verbrauch und
        # nicht nach Flaeche. Die Warnung haette dort etwas behauptet, was
        # nicht stimmt -- gefunden im Praxisbestand, nicht im Entwurf.
        # Gefragt wird mit derselben Funktion, die der Kern selbst nimmt.
        if zaehler_vorhanden(vorgang, posten.kategorie.id):
            continue
        offen.append(HINWEIS_HEIZKOSTEN_OHNE_ZUORDNUNG.format(
            kategorie=posten.kategorie.name,
            # euro_text, nicht zahl_text: der Betrag muss aussehen wie
            # in der Betragsspalte, sonst liest der Vermieter „über 402 €“
            # als gerundet und sucht die falsche Rechnung.
            betrag=euro_text(posten.betrag),
            beginn=posten.beginn.strftime('%d.%m.%Y'),
            ende=posten.ende.strftime('%d.%m.%Y'),
            verteilung={
                'prozent': 'Sie wird nach dem im Kostenprofil vereinbarten Prozentsatz '
                           'verteilt. Beachten Sie § 2 HeizkostenV.',
                'einheit': 'Sie wird laut Kostenprofil nach Wohneinheiten zu gleichen '
                           'Teilen auf die Wohnungen des Objekts verteilt.',
            }.get(abrechnungsart_von(vorgang.profile, posten.kategorie),
                  f'Sie wird deshalb nach Wohnfläche auf alle {len(vorgang.wohnungen)} '
                  'Wohnungen des Objekts verteilt.')))
    return offen


#: Der Anfang der Beschreibung einer Rechnung, die einer Wohnung direkt
#: zugewiesen ist. ``billing_type`` ist dort 'direkt' wie beim eigenen
#: Zaehler; das Uebersichtsblatt unterscheidet die beiden an diesem Wort.
DIREKT_ZUGEWIESEN = 'Direkt zugewiesen'


def einheit_fuer(kategorie_name: str, betrkv_nr: Optional[int] = None) -> str:
    """Die Einheit der Menge, die ein Zaehler dieser Kostenart misst.

    Die Quelle ist der Katalog: die BetrKV-Nummer der Kostenart entscheidet
    (F-51, NK-121). Nur ein Name ohne Nummer -- eine Probe ohne Seed, ein
    im Test von Hand gebauter Zaehler -- faellt auf das Wort zurueck; das
    Wort raet schlechter und bleibt nur, damit der Kern auch ohne Katalog
    lesbar bleibt.
    """
    if betrkv_nr is not None:
        return betrkv.einheit(betrkv_nr)
    name = (kategorie_name or '').lower()
    if 'strom' in name:
        return 'kWh'
    if any(x in name for x in ['wasser', 'gas', 'entwäss']):
        return 'm³'
    # Waermezaehler zaehlen Waermemenge, und die misst die HeizkostenV in
    # Kilowattstunden (§ 5 Abs. 1 nennt Waermezaehler ausdruecklich).
    if any(x in name for x in ['wärme', 'waerme', 'heiz']):
        return 'kWh'
    return 'Einheiten'


def beleg_angabe(beleg: Beleg) -> tuple:
    """Gibt (Anzeigename, Pfad) des Nachweises zurueck, beide notfalls ''."""
    if beleg.dateiname:
        name = beleg.dateiname
        if beleg.seiten:
            name += f", Seiten {beleg.seiten}"
        return name, beleg.pfad
    if beleg.pfad_alt:
        return os.path.basename(beleg.pfad_alt), beleg.pfad_alt
    return "", ""


def rechnungsdatum_angabe(datum: Optional[date]) -> Optional[str]:
    """Das Ausstellungsdatum einer Rechnung als ISO-Zeichenkette -- oder None.

    Die Zeilen des Ergebnisses wandern als JSON ueber die Leitung; ein
    Datumsobjekt ist dort nicht uebertragbar (Auslegung an der JSON-Grenze,
    NK-036). Die Formatierung fuer das Dokument uebernimmt der PDF-Erbauer,
    nicht der Kern -- der Kern liefert die Rohangabe fuer R-DOC-01 Punkt 8
    (Rechnungsnummer, Anbieter, Datum, Dokumentseite).
    """
    return datum.isoformat() if datum else None


#: Der Vorsatz jeder Vermieteranteil-Beschreibung. Das PDF streicht ihn
#: wieder, weil seine Überschrift dasselbe sagt (Phase 61) -- dafür muss
#: er an einer Stelle stehen und nicht dreimal als Zeichenkette.
VERMIETERANTEIL_VORSATZ = 'Nicht auf die Mieter umgelegt: '


def euro_text(betrag) -> str:
    """Ein Betrag als Klartext: "1.200,00 €" -- wie die Tabelle ihn zeigt.

    Der Rechenweg (R-DOC-01 Punkt 6) ist ein Satz, keine Formel: er mischt
    Zahlen und Woerter, und die Betraege darin muessen so aussehen wie die
    in der Betragsspalte, sonst rechnet der Mieter zwei Schriften
    gegeneinander. Genau das war der Grund, hier **kein**
    Tausendertrennzeichen zu setzen -- und genau deshalb aendert sich das
    jetzt: Seit Phase 60 setzt die Betragsspalte eines, also setzt der Satz
    daneben auch eins. Geschrieben wird es an einer Stelle (``geld.text``).
    """
    return geld_text(betrag)


def zahl_text(wert) -> str:
    """Eine Zahl als Klartext: 72.0 wird "72", 0.5 wird "0,5".

    Dieselbe Regel wie fuer die Betraege: der Punkt eines floats gehoert
    nicht in ein deutsches Dokument.
    """
    # Decimal statt :g -- :g kappt bei sechs Stellen und schreibt grosse
    # Zahlen als Exponent (NK-222). Ein float erst auf 12 gueltige Stellen:
    # 55.1 + 62.2 ist 117.30000000000001 (NK-234).
    zahl = Decimal(f'{wert:.12g}') if isinstance(wert, float) else Decimal(str(wert))
    return format(zahl.normalize(), 'f').replace('.', ',')


def menge_text(wert) -> str:
    """Eine Verbrauchsmenge mit einer Nachkommastelle: 1234.56 wird "1234,6"."""
    return f"{float(wert):.1f}".replace('.', ',')


class Schritt(NamedTuple):
    """Ein Schritt des Rechenwegs: was gerechnet wird, und was herauskommt.

    Phase 61 (Durchsicht am 2026-10-22). Vorher war ein Schritt **ein Satz** --
    „36,00 € Rechnungsbetrag, anteilig 30 von 120 Tagen = 9,00 €" --, und
    der naechste Schritt begann wieder mit 9,00 €. Auf dem Blatt standen
    dadurch fuenf Geldbetraege, von denen nur drei verschieden waren: das
    Zwischenergebnis zweimal (als Ergebnis und als Ausgangswert) und das
    Endergebnis zweimal (im Satz und in der Betragsspalte). Befund: „2x ein =
    mit Geldbetrag … fuer ein schnelles Ueberfliegen unuebersichtlich."

    Getrennt gehalten kann das Blatt die Betraege **in einer Flucht**
    untereinander setzen, rechtsbuendig, ohne Gleichheitszeichen:

        Rechnungsbetrag                      36,00 EUR
        anteilig 30 von 120 Tagen             9,00 EUR
        nach Wohnflaeche 52,40 von 210,00 m2  2,25 EUR

    Der Wert bleibt ``Decimal`` -- der Kern rechnet, das Blatt schreibt
    (R-NUM-01). Gerundet wird erst beim Ausweisen, in ``geld.text``.
    """

    text: str
    betrag: Decimal


def rechenweg_rechnungsbetrag(betrag, anteilige_tage: int,
                              rechnungstage: int,
                              anteiliger_betrag) -> list:
    """Der Anfang des Rechenwegs: die Rechnung, und ihr Zeitanteil.

    R-DOC-01 Punkt 7 -- bei unterjaehrigem Mietverhaeltnis steht die
    Tageszahl als eigener Schritt, und das Zwischenergebnis (der
    zeitanteilige Betrag) ist sichtbar, nicht verschluckt. Deckt die
    Rechnung den ganzen Zeitraum, bleibt es beim Ausgangswert.
    """
    anfang = [Schritt('Rechnungsbetrag', dec(betrag))]
    if anteilige_tage >= rechnungstage:
        return anfang
    return anfang + [Schritt(f"anteilig {anteilige_tage} von "
                             f"{rechnungstage} Tagen", dec(anteiliger_betrag))]


# ---------------------------------------------------------------------------
# Tage
# ---------------------------------------------------------------------------


def ueberschneidungstage(d1_start: date, d1_end: date, d2_start: date, d2_end: date) -> int:
    """Gemeinsame Tage zweier Zeitraeume, **einschliesslich** beider Raender.

    Fuer Zeitraeume, die so gemeint sind, wie der Vermieter sie eingibt:
    "01.01. bis 31.12." sind 365 Tage. Gerechnet wird halboffen, die Raender
    werden dafuer nach ``zeitraum.grenze()`` verschoben -- das ``+ 1`` steht
    nicht mehr hier (NK-041, R-NUM-03).

    **Nicht fuer Mietverhaeltnisse.** ``Mieter.auszug`` ist kein letzter Tag,
    sondern schon die Grenze; wer es hier hineingibt, berechnet einen Tag zu
    viel. Dafuer gibt es ``Vorgang.ende_grenze``.
    """
    return ueberschneidung(d1_start, grenze(d1_end), d2_start, grenze(d2_end))


# ---------------------------------------------------------------------------
# Flaechendaten pruefen
# ---------------------------------------------------------------------------


def flaechen_pruefung(vorgang: Vorgang) -> tuple:
    """Pruefklasse Flaechendaten. Gibt (gesamtflaeche, befunde) zurueck.

    preflight_check hat bis NK-027 nur Zaehler geprueft und dabei jeden
    billing_type ausser direkt und nur_allgemein uebersprungen. qm ist der
    Standard, also lief ausgerechnet die haeufigste Umlageart ungeprueft.
    Ohne diese Pruefung endete eine Immobilie ohne Flaechendaten in einer
    Division durch null, und der Vermieter sah "float division by zero".

    Befunde sind Paare (status, meldung). status 'blocker' heisst: die
    Umlage nach qm ist rechnerisch unmoeglich. status 'warning' heisst:
    sie laeuft, aber auf unvollstaendigen Daten.
    """
    aktive = [w for w in vorgang.wohnungen if w.ist_aktiv]
    gesamt_qm = sum(w.qm or 0 for w in aktive)
    befunde = []

    if not aktive:
        befunde.append((
            'blocker',
            f"Die Immobilie '{vorgang.immobilie_name}' hat keine aktive Wohnung. "
            f"Eine Umlage nach Quadratmetern ist damit nicht möglich. "
            f"Setzen Sie mindestens eine Wohnung auf aktiv."
        ))
    elif gesamt_qm <= 0:
        befunde.append((
            'blocker',
            f"Für die Immobilie '{vorgang.immobilie_name}' ist bei keiner aktiven Wohnung "
            f"eine Wohnfläche hinterlegt. Die Umlage nach Quadratmetern braucht die "
            f"Gesamtfläche. Tragen Sie die Quadratmeter bei den Wohnungen ein."
        ))
    elif not vorgang.wohnung.qm:
        befunde.append((
            'blocker',
            f"Für die Wohnung '{vorgang.wohnung.name}' ist keine Wohnfläche hinterlegt. "
            f"Ohne sie lässt sich ihr Anteil an {zahl_text(gesamt_qm)} m² Gesamtfläche nicht "
            f"berechnen. Tragen Sie die Quadratmeter bei dieser Wohnung ein."
        ))
    else:
        ohne_flaeche = [w.name for w in aktive if not w.qm]
        if ohne_flaeche:
            befunde.append((
                'warning',
                f"Bei {len(ohne_flaeche)} aktiven Wohnungen fehlt die Wohnfläche "
                f"({', '.join(ohne_flaeche)}). Die Gesamtfläche von {zahl_text(gesamt_qm)} m² "
                f"ist damit zu klein und der Anteil dieses Mieters zu hoch. "
                f"Tragen Sie die fehlenden Quadratmeter nach."
            ))

    return gesamt_qm, befunde


def einheiten_pruefung(vorgang: Vorgang) -> tuple:
    """Der Nenner der Umlage nach Wohneinheiten. Gibt (anzahl, befunde) zurueck.

    Gezaehlt werden dieselben Wohnungen wie beim Flaechennenner: alle
    aktiven, auch leere und selbst genutzte. Wohnflaechen braucht dieser
    Schluessel nicht, ihr Fehlen ist hier kein Befund.
    """
    anzahl = sum(1 for w in vorgang.wohnungen if w.ist_aktiv)
    if anzahl:
        return anzahl, []
    return anzahl, [(
        'blocker',
        f"Die Immobilie '{vorgang.immobilie_name}' hat keine aktive Wohnung. "
        f"Eine Umlage nach Wohneinheiten ist damit nicht möglich. "
        f"Setzen Sie mindestens eine Wohnung auf aktiv."
    )]


def nutzungs_pruefung(vorgang: Vorgang) -> tuple:
    """Pruefklasse Nutzungsart. Gibt (objektart, befunde) zurueck.

    Dieses Programm rechnet nach dem Recht fuer Wohngebaeude. Fuer Gewerbe
    und fuer gemischt genutzte Haeuser gilt anderes -- § 8 CO2KostAufG
    sieht fuer Nichtwohngebaeude eine haelftige Teilung vor, bis ein
    Stufenmodell fuer sie in Kraft tritt, das es noch nicht gibt
    (R-CO2-04). Ein halb richtig gerechnetes Gewerbeobjekt waere schlimmer
    als gar keines: es saehe aus wie eine Abrechnung.

    Gezaehlt werden **alle** Einheiten, auch die inaktiven. Ein leer
    stehender Laden macht das Haus nicht zum Wohngebaeude -- die Kosten,
    die auf ihn entfallen, fallen trotzdem an.

    Ein Objekt ohne jede Einheit bleibt hier ohne Befund. Dafuer gibt es
    schon ``flaechen_pruefung()``, die genauer sagt, was fehlt; zwei
    Absagen auf denselben Mangel helfen niemandem.

    Befunde sind Paare (status, meldung), wie bei der Flaeche. Hier gibt
    es nur ``blocker``: an der Nutzungsart gibt es nichts, was man mit
    einer Warnung durchrechnen koennte.
    """
    art = objektart(w.nutzungsart for w in vorgang.wohnungen)
    if art == 'leer' or ist_abrechenbar(art):
        return art, []
    return art, [('blocker', nutzungs_ablehnung(vorgang.immobilie_name, art))]


def art_meldung(kategorie_name: str, art) -> str:
    """Der Satz, den der Vermieter zu einer unbrauchbaren Abrechnungsart liest.

    Er nennt die Kostenart, damit klar ist, welche Zeile im Kostenprofil
    gemeint ist, und zaehlt auf, was stattdessen dort stehen darf. Ohne die
    Aufzaehlung muesste der Vermieter raten -- und geraten hat in F-25
    jemand "verbrauch" statt "direkt".
    """
    gezeigt = art if isinstance(art, str) and art.strip() else repr(art)
    return (
        f'Die Kostenart „{kategorie_name}“ ist mit der Abrechnungsart „{gezeigt}“ '
        f'hinterlegt, die es nicht gibt. Bitte stellen Sie im Kostenprofil des '
        f'Mieters eine der folgenden ein: {aufzaehlung()}.'
    )


def abrechnungsart_von(profile: Mapping[int, str], kategorie) -> str:
    """Die Abrechnungsart einer Kostenart -- oder die Absage (F-25).

    Frueher lief ein unbekannter Wert durch die ganze Fallunterscheidung in
    ``rechne()`` und fiel hinten lautlos heraus: die Kostenart fehlte im
    Blatt, die Summe war zu niedrig, gewarnt hat niemand. Eine Abrechnung,
    der eine Kostenart fehlt, sieht vollstaendig aus -- deshalb bricht der
    Kern hier lieber ab, als weiterzurechnen.

    Gelesen wird ohne ``normiere()``: was in der Datenbank steht, muss exakt
    stimmen. Zurechtgebogen wird an der Eingabe, nicht hier -- sonst rechnete
    der Kern mit etwas anderem, als gespeichert ist.
    """
    art = profile.get(kategorie.id, VORGABE)
    if not ist_gueltig(art):
        raise BillingDataError(art_meldung(kategorie.name, art))
    return art


def qm_relevante_rechnungen(rechnungen: Sequence[Rechnung], profile: Mapping[int, str]) -> list:
    """Rechnungen, die fuer diesen Mieter nach Flaeche umgelegt werden.

    qm ist der Standard, wenn kein Profil gesetzt ist. Rechnungen mit
    Wohnungsbezug gehen zu 100 Prozent an eine Wohnung und brauchen keine
    Flaeche.
    """
    return [
        r for r in rechnungen
        if not r.wohnung_id and profile.get(r.kategorie.id, VORGABE) == 'qm'
    ]


# ---------------------------------------------------------------------------
# Verbrauch aus Zaehlerstaenden
# ---------------------------------------------------------------------------


def leerer_verbrauch(zaehler_nummer: str = '', einheit: str = '') -> dict:
    """Das Ergebnis, wenn sich aus den Staenden nichts ableiten laesst."""
    return {
        'consumption': 0.0, 'ht': 0.0, 'nt': 0.0,
        'r_start': None, 'r_end': None, 'reading_span_days': 0,
        'target_days': 0, 'start_offset_days': 0, 'end_offset_days': 0,
        'status': 'no_data', 'is_interpolated': True, 'gradtage': False,
        'meter_number': zaehler_nummer, 'unit': einheit,
    }


def _stand_angabe(stand: Stand) -> dict:
    return {
        'date': stand.datum.isoformat(),
        'value': stand.wert,
        'value_nt': stand.wert_nt or 0,
        'total': float(stand.gesamt),
    }


# ---------------------------------------------------------------------------
# Dualtarif (NK-055, IST-Stand Risiko 8)
# ---------------------------------------------------------------------------


#: Kennung der Warnung zum Preisfuss. Sie steht im Text, damit Oberflaeche
#: und PDF die Warnung wiederfinden, ohne den Satz zu parsen (dieselbe
#: Konvention wie W-HKV-KUERZUNG-15 und W-FRIST-30TAGE). Eine Warnung je
#: Zaehler, nicht je Rechnung (F-125): {zeitraeume} zaehlt alle Rechnungen auf.
HINWEIS_PREIS_HOCHGERECHNET = (
    "W-ZAEHLER-PREIS-HOCHGERECHNET · Der Einheitspreis für „{kategorie}“ ist "
    "geschätzt: Die Ablesungen von Zähler {zaehler} decken {zeitraeume} nicht "
    "ab. Tragen Sie Ablesungen zu Beginn und Ende der {rechnungen} nach und "
    "erstellen Sie die Abrechnung erneut."
)


def _zaehlername(nummer: Optional[str]) -> str:
    """Die Nummer ohne vorangestelltes „Zähler“ -- der Satz bringt es selbst (F-125)."""
    name = nummer or '?'
    return name[7:].lstrip() if name.lower().startswith('zähler ') else name


def meldungen_buendeln(meldungen: Sequence[str]) -> list[str]:
    """Jede Meldung nur einmal; gleiche Meldungen, die sich nur in der
    Kostenart („…“) unterscheiden, werden zu einer (F-132). Wasserversorgung
    und Entwässerung lesen meist denselben Hauptzähler -- eine Ursache, eine
    Meldung: „Für „Wasserversorgung“ und „Entwässerung“ …“."""
    gruppen: dict[str, list] = {}
    for text in meldungen:
        kat = re.search(r'„[^“]*“', text)
        schluessel = text.replace(kat.group(0), '„…“', 1) if kat else text
        gruppe = gruppen.setdefault(schluessel, [text, []])
        if kat and kat.group(0) not in gruppe[1]:
            gruppe[1].append(kat.group(0))
    ergebnis = []
    for text, kats in gruppen.values():
        if len(kats) > 1:
            text = text.replace(kats[0], ', '.join(kats[:-1]) + ' und ' + kats[-1], 1)
        ergebnis.append(text)
    return ergebnis


def _zeitraeume(spannen: list[str]) -> str:
    """„den Rechnungszeitraum X“ oder „die Rechnungszeiträume X, Y und Z“."""
    if len(spannen) == 1:
        return f"den Rechnungszeitraum {spannen[0]}"
    return f"die Rechnungszeiträume {', '.join(spannen[:-1])} und {spannen[-1]}"

#: Kennung der Warnung zur negativen Allgemeinmenge (NK-115). Seit NK-213
#: wird der Allgemeinverbrauch je Abschnitt zwischen gemeinsamen Ablesungen
#: aller Zaehler gemessen. Uebersteigt die Summe der Wohnungszaehler in einem
#: Abschnitt den Hauptzaehler, ist der Allgemeinverbrauch dort rechnerisch
#: negativ.
#: Angesetzt wird dann 0; still darf das nicht geschehen. ``folge`` sagt, was
#: das fuer die Betraege heisst: Stimmt die Rechnung insgesamt, faellt nur in
#: diesem Abschnitt kein Allgemeinanteil an. Messen die Wohnungszaehler auch
#: ueber die ganze Rechnung mehr, sind sie der Preisfuss.
FOLGE_KEIN_ALLGEMEINANTEIL = "auf die Mieter wird dafür kein Allgemeinanteil verteilt."
FOLGE_WOHNUNGEN_DARUEBER = (
    "auch über den ganzen Rechnungszeitraum messen die Wohnungszähler mehr. Verteilt wird "
    "deshalb im Verhältnis der Wohnungszähler, zusammen höchstens der Rechnungsbetrag.")
FOLGE_TARIF_DARUEBER = (
    "in mindestens einem Tarif messen die Wohnungszähler auch über den ganzen "
    "Rechnungszeitraum mehr. Den Preis dieses Tarifs bestimmt deshalb ihre Summe, damit "
    "zusammen höchstens der Rechnungsbetrag verteilt wird.")
HINWEIS_ALLGEMEIN_NEGATIV = (
    "W-ZAEHLER-ALLGEMEIN-NEGATIV · Für „{kategorie}“ zeigen die "
    "Wohnungszähler im Zeitraum {beginn} – {ende} zusammen "
    "mehr Verbrauch als der Hauptzähler {zaehler}: Der Allgemeinverbrauch"
    "{register} wäre rechnerisch {menge} {einheit}. Angesetzt wird 0 — {folge} "
    "Das entsteht "
    "meist, wenn Haupt- und Wohnungszähler an verschiedenen Tagen abgelesen "
    "wurden und der Verbrauch dazwischen geschätzt wird. Lesen Sie alle "
    "Zähler am selben Tag ab — beim Mieterwechsel am Einzugs- bzw. "
    "Auszugstag — und erstellen Sie die Abrechnung erneut. Zeigt der "
    "Hauptzähler auch dann weniger, ist ein Stand falsch erfasst oder ein "
    "Wohnungszähler dem falschen Hauptzähler zugeordnet. Prüfen Sie die "
    "Stände und die Zuordnung der Zähler."
)
#: Ein Verbrauch braucht zwei Staende. Fehlen sie dem Hauptzaehler, liegt es
#: nicht an den Ablesetagen; dieselbe Kennung, eine andere Ursache.
FOLGE_NACH_WOHNUNGEN = (
    "Verteilt wird nach den Wohnungszählern, zusammen höchstens der Rechnungsbetrag.")
FOLGE_NICHTS_VERTEILT = "Die Rechnung wird nicht verteilt."
FOLGE_ALLGEMEIN_UNBEKANNT = "Ein Allgemeinanteil lässt sich deshalb nicht berechnen."
HINWEIS_HAUPTZAEHLER_OHNE_STAENDE = (
    "W-ZAEHLER-ALLGEMEIN-NEGATIV · Für „{kategorie}“ fehlen Zählerstände: Beim "
    "Hauptzähler {zaehler} ist {erfasst} erfasst, für einen Verbrauch sind mindestens "
    "zwei nötig. {folge} Tragen Sie die Stände des Hauptzählers nach und erstellen Sie die Abrechnung erneut."
)

#: Hat eine Wohnung mehrere Zaehler derselben Kostenart, zaehlt ihr
#: Verbrauch zusammen. Ein Zaehler mit anderer Masse als der erste der
#: Wohnung laesst sich nicht dazuzaehlen; er bleibt aus der Wohnung und aus
#: der Summe aller Wohnungen heraus -- nicht still, sondern mit diesem Satz.
HINWEIS_ZAEHLER_EINHEITEN_WOHNUNG = (
    "W-ZAEHLER-EINHEITEN-WOHNUNG · Für „{kategorie}“ hat {wohnung} mehrere "
    "Zähler, aber in verschiedenen Einheiten: {zaehler} zählt nicht in {einheit} "
    "wie {erster}. Verschiedene Einheiten lassen sich nicht zusammenzählen. "
    "Verteilt wird deshalb nur der Verbrauch in {einheit}; {zaehler} bleibt "
    "außen vor. Prüfen Sie die Einheit an den Zählern der Wohnung."
)

#: Mehrere Zaehler einer Wohnung werden addiert. Hat einer davon im
#: Zeitraum keine Staende -- endet er mitten im Jahr oder faengt er erst
#: an --, wird er hochgerechnet. Meist ist das ein Tausch, der nicht als
#: Zaehlerwechsel erfasst wurde: dann zaehlte der Verbrauch doppelt.
HINWEIS_ZAEHLER_MEHRERE_LUECKE = (
    "W-ZAEHLER-MEHRERE-LUECKE · Für „{kategorie}“ werden die Zähler von "
    "{wohnung} zusammengezählt. Für {zaehler} fehlen im Zeitraum {beginn} – "
    "{ende} Ablesungen; der Verbrauch dort ist hochgerechnet. Wurde ein Zähler "
    "getauscht, erfassen Sie den Tausch als Zählerwechsel und erstellen Sie die "
    "Abrechnung erneut — sonst zählt der Verbrauch des Zeitraums doppelt."
)

#: Ab so vielen Tagen ohne Stand im Zeitraum gilt ein Zaehler als nicht
#: durchgehend (dieselbe Schwelle wie die Ampel in verbrauch_in).
LUECKE_TAGE = 10

#: Phase 50: eine Heizkostenrechnung, die niemand zugeordnet hat. Der
#: Messdienst rechnet je Wohnung ab; wer seinen Betrag als Rechnung
#: eintraegt und die Zuordnung vergisst, dem teilt die App ihn nach
#: Wohnflaeche auf alle Wohnungen -- rechnerisch sauber, fachlich falsch,
#: und bisher ohne ein Wort. Dieselbe Familie wie die ungepruefte
#: Zahlungsart und die gemischten Masseinheiten.
#:
#: **Die Warnung ist eng gefasst, und das ist Absicht.** Sie kommt nur bei
#: den drei Heizkostennummern (``betrkv.GESPERRT``), nur ohne Zuordnung zu
#: Wohnung **und** Anlage, nur ohne Zaehler an der Kostenart, und nur in
#: einem Objekt mit mehr als einer Wohnung. Bei einer Wohnung ist die Flaechenverteilung 100 %, also
#: richtig; mit Anlage gilt die HeizkostenV und der Kern warnt mit seinen
#: eigenen Meldungen; und fast jede gewoehnliche Rechnung hat keine
#: Wohnungszuordnung -- waere die Warnung breiter, erschiene sie in jeder
#: Abrechnung und niemand laese sie mehr.
HINWEIS_HEIZKOSTEN_OHNE_ZUORDNUNG = (
    "W-HEIZKOSTEN-OHNE-ZUORDNUNG · Die Heizkostenrechnung „{kategorie}“ "
    "über {betrag} ({beginn} – {ende}) ist weder einer Wohnung noch einer "
    "Heizungsanlage zugeordnet. {verteilung} Gehört die Rechnung zu einer "
    "Etagenheizung (die Wohnung versorgt sich selbst mit Brennstoff), ordnen "
    "Sie sie der Wohnung zu — dann geht der Betrag ungeteilt an deren Mieter. "
    "Bei einer Zentralheizung, auch wenn Ihr Messdienst je Wohnung abrechnet, "
    "legen Sie eine Heizungsanlage an und ordnen die Rechnung ihr zu, damit "
    "nach § 7 und § 8 HeizkostenV gerechnet wird."
)


#: F-137: eine Wohnungsrechnung mit Zaehler wird nach Verbrauch geteilt. Ein
#: Grundpreis faellt aber auch im Leerstand an; ohne die Angabe, wie viel
#: davon Grundpreis ist, traegt der Mieter mehr als seine Tage.
HINWEIS_GRUNDPREIS_LEERSTAND = (
    "W-GRUNDPREIS-LEERSTAND · Die Rechnung „{kategorie}“ für {wohnung} "
    "({beginn} – {ende}) wird nach dem Zähler der Wohnung verteilt, und die "
    "Wohnung war darin {tage} Tage nicht vermietet. Ein Grundpreis oder eine "
    "Zählermiete fällt auch dann an. Nach Verbrauch geteilt trägt der Mieter "
    "davon mehr, als auf seine Tage entfällt. Tragen Sie bei der Rechnung "
    "„davon Grundpreis/Zählermiete“ ein, dann teilt die App ihn nach Tagen "
    "und gibt den Anteil der leeren Tage an den Vermieter."
)


def tarifpreise(betrag, ht_menge, nt_menge, preis_ht, preis_nt):
    """Den Rechnungsbetrag auf die Tarife verteilen, oder (NULL, NULL).

    Ein Dualtarif hat zwei Mengen und zwei Preise. Der Betrag der Rechnung
    bleibt die verbindliche Summe -- was sich verteilt, ist **er**, nicht
    das, was die Preise rechnen wuerden; die Preise bestimmen nur den
    Schnitt. Der Weg geht ueber den Wertanteil: die HT-Menge mal der
    HT-Preis geteilt durch den Gesamtwert beider Tarife ist der Anteil des
    Betrags, der auf den Hochtarif entfaellt. Die effektiven Preise sind
    die Anteile je Menge -- sie summieren sich wieder zum Betrag, und ein
    Mieter mit NT-lastigem Verbrauch zahlt den NT-Anteil, nicht den
    Mischpreis des ganzen Hauses.

    (None, None) heisst: kein Dualtarif -- Preise fehlen (Altbestand,
    Einheitstarif), eine der Mengen ist null (dann traegt der eine Tarif
    ohnehin alles, und der Mischpreis trifft exakt), oder der Gesamtwert
    ist null (Preise von 0 -- nichts zu verteilen). Der Aufrufer faellt
    dann auf den einen Preis zurueck, den es vor NK-055 gab. ``None`` und
    nicht ``NULL``: NULL waere ein Preis von null, hier ist gemeint, dass
    es keinen Preis gibt.

    Beispielfall: 60 kWh HT zum Preis 0,30 und 40 kWh NT zum Preis 0,20,
    der Betrag 100,00 EUR -- der Wertanteil des HT ist 18 von 26, also
    entfaellt ein Betrag von rund 69,23 EUR auf HT und 30,77 auf NT;
    daraus wieder die effektiven Preise je kWh. Ausgewiesen und gerechnet
    wird ungerundet; die vierte Stelle im Nachweis rundet
    ``runde_einheitspreis``.
    """
    if preis_ht is None or preis_nt is None:
        return None, None
    if ht_menge <= 0 or nt_menge <= 0:
        return None, None
    gesamtwert = ht_menge * preis_ht + nt_menge * preis_nt
    if gesamtwert <= 0:
        return None, None
    betrag_ht = betrag * (ht_menge * preis_ht) / gesamtwert
    return betrag_ht / ht_menge, (betrag - betrag_ht) / nt_menge


def verbrauch_detail(zaehler: Zaehler, start_date: date, end_date: date) -> dict:
    """Verbrauch im Zeitraum, samt Auskunft darueber, worauf er beruht.

    Die Hochrechnung ist die der Engine: zwischen je zwei Staenden wird ein
    Tagesmittel gebildet und mit den Tagen multipliziert, die in den Zeitraum
    fallen. Was am Rand fehlt, wird mit dem Mittel ueber alle Staende
    aufgefuellt. ``status`` ist die Ampel fuer die Oberflaeche, sie bewertet
    den Abstand der naechsten Ablesung zum Zeitraumrand.

    Der Verbrauch geht als ``float`` zurueck, nicht als ``Decimal``: er ist
    kein Geld, sondern eine Messgroesse mit eigener Unsicherheit (R-NUM-01
    bindet nur Euro-Betraege). Gerechnet wird trotzdem mit ``Decimal``, damit
    die Division durch die Tage nicht schon vor der Multiplikation abrutscht.

    ``end_date`` ist der **letzte Tag** des Zeitraums, einschliesslich -- so,
    wie eine Rechnung ihn nennt. Wer bereits eine Grenze hat, etwa aus
    ``Vorgang.ende_grenze``, nimmt ``verbrauch_in()`` und spart sich das
    Zurueckrechnen.
    """
    return verbrauch_in(zaehler, start_date, grenze(end_date))


def eigenverbrauch_text(menge, unit: str, detail: dict | None) -> str:
    """Der Unterposten Eigenverbrauch. Ein nach Gradtagszahlen geschaetzter
    Stichtag steht auch im einfachen PDF dabei, nicht nur im detaillierten (D-115);
    die Schwelle von 7 Tagen ist dieselbe wie dort."""
    text = f"Eigenverbrauch ({menge_text(menge)} {unit}"
    if detail and detail.get('gradtage') and max(detail['start_offset_days'], detail['end_offset_days']) > 7:
        text += ", Stichtag nach Gradtagszahlen geschätzt"
    return text + ")"


def verbrauch_in(zaehler: Zaehler, von: date, bis: date) -> dict:
    """Verbrauch in ``[von, bis)`` -- der erste Tag zaehlt, der letzte nicht.

    Die halboffene Form ist die, in der der Kern rechnet (R-NUM-03). Sie ist
    hier noetig, weil ein auf das Mietverhaeltnis gestutzter Zeitraum an
    ``Mieter.auszug`` endet, und das ist bereits eine Grenze und kein letzter
    Tag.

    Liegt eine **Zwischenablesung** (NK-051, R-HK-04) genau auf einer der
    beiden Grenzen, dann misst sie diese Grenze: liegt ein Ablesungspaar an
    beiden Raendern, geht nichts durch Interpolation verloren, und der
    Verbrauch ist exakt die Differenz der Staende. Die Auskunft nennt die
    Zwischenablesungen mit Datum und Stand, damit die Abrechnung sagen
    kann, worauf ihre Zahlen beruhen.

    Bei einem Dualtarifzaehler (NK-055) tragen ``ht`` und ``nt`` die Mengen
    getrennt, nach derselben Interpolation wie die Gesamtmenge; ihre Summe
    ist der Verbrauch. Ohne Niedertarif steht in ``nt`` die 0.

    Ein **Heizwaermezaehler** ohne Stand am Stichtag wird nach
    Gradtagszahlen geschaetzt, nicht nach Tagen (D-115, VDI 2067): der
    Winteranteil eines Ablesejahrs traegt den Grossteil der Waerme. Die
    Auskunft sagt es mit ``gradtage``. Wasser und Strom bleiben linear.
    """
    einheit = zaehler_einheit(zaehler)
    heiz = ist_heizwaermezaehler(zaehler)

    def wirksame_tage(a: date, b: date, basis_von: date, basis_bis: date) -> Decimal:
        """Tage in ``[a, b)``, beim Heizwaermezaehler nach Gradtagen gewichtet."""
        if not heiz:
            return Decimal(str((b - a).days))
        anteil = heizung.gradtage(a, b) / heizung.gradtage(basis_von, basis_bis)
        return (Decimal((basis_bis - basis_von).days) * anteil.numerator) / anteil.denominator
    leer = leerer_verbrauch(zaehler.nummer or '', einheit)

    staende = sorted(zaehler.staende, key=lambda s: s.datum)
    if len(staende) < 2:
        return leer

    target_days = tage(von, bis)
    if target_days <= 0:
        return leer

    total_consumption = Decimal('0.0')
    total_ht = Decimal('0.0')
    total_nt = Decimal('0.0')
    total_covered_days = 0
    r_start_global = None
    r_end_global = None
    # Indizes statt der Staende selbst: zwei Ablesungen mit gleichem Datum und
    # gleichem Wert sind als eingefrorener Datensatz dasselbe Objekt und
    # fielen in einer Menge zusammen.
    benutzt = set()

    for i in range(len(staende) - 1):
        s1 = staende[i]
        s2 = staende[i + 1]

        interval_days = (s2.datum - s1.datum).days
        if interval_days <= 0:
            continue

        overlap_start = max(von, s1.datum)
        overlap_end = min(bis, s2.datum)
        overlap_days = (overlap_end - overlap_start).days

        if overlap_days > 0:
            interval_consumption = s2.gesamt - s1.gesamt
            daily_rate = interval_consumption / Decimal(str(interval_days))
            wirksam = wirksame_tage(overlap_start, overlap_end, s1.datum, s2.datum)
            total_consumption += daily_rate * wirksam
            # Der Dualtarif braucht die Mengen getrennt (NK-055): dieselbe
            # Interpolation, zweimal -- einmal je Register. Die Differenzen
            # addieren sich wieder zum Gesamtbetrag, denn gesamt ist HT
            # plus NT.
            ht_rate = (dec(s2.wert) - dec(s1.wert)) / Decimal(str(interval_days))
            nt_rate = (dec(s2.wert_nt or 0) - dec(s1.wert_nt or 0)) / Decimal(str(interval_days))
            total_ht += ht_rate * wirksam
            total_nt += nt_rate * wirksam
            total_covered_days += overlap_days

            benutzt.add(i)
            benutzt.add(i + 1)

            if r_start_global is None:
                r_start_global = s1
            r_end_global = s2

    # Was der Zeitraum ueber die Staende hinausragt, wird mit dem Mittel ueber
    # alle Staende aufgefuellt -- etwa wenn das Mietverhaeltnis vor der ersten
    # Ablesung beginnt.
    missing_days = target_days - total_covered_days
    if missing_days > 0 and len(staende) >= 2:
        erster = staende[0]
        letzter = staende[-1]
        global_days = (letzter.datum - erster.datum).days
        if global_days > 0:
            global_rate = (letzter.gesamt - erster.gesamt) / Decimal(str(global_days))
            # Die Luecken liegen vor der ersten und nach der letzten Ablesung.
            fehlend = Decimal(str(missing_days))
            if heiz:
                fehlend = sum((wirksame_tage(a, b, erster.datum, letzter.datum)
                               for a, b in ((von, min(bis, erster.datum)),
                                            (max(von, letzter.datum), bis)) if a < b),
                              Decimal(0))
            total_consumption += global_rate * fehlend
            global_rate_ht = (dec(letzter.wert) - dec(erster.wert)) / Decimal(str(global_days))
            global_rate_nt = (dec(letzter.wert_nt or 0) - dec(erster.wert_nt or 0)) / Decimal(str(global_days))
            total_ht += global_rate_ht * fehlend
            total_nt += global_rate_nt * fehlend
            benutzt.add(0)
            benutzt.add(len(staende) - 1)

    if r_start_global is None:
        r_start_global = staende[0]
    if r_end_global is None:
        r_end_global = staende[-1]

    # Die Ampel misst den Abstand zum letzten Tag, nicht zur Grenze: sie
    # beantwortet dem Vermieter, wie nah die Ablesung am Zeitraumrand lag.
    letzter = letzter_tag(bis)
    start_offset = min(abs((s.datum - von).days) for s in staende)
    end_offset = min(abs((s.datum - letzter).days) for s in staende)

    is_interpolated = start_offset > 1 or end_offset > 1 or missing_days > 10
    consumption = float(total_consumption)

    max_offset = max(start_offset, end_offset)
    if missing_days > 10:
        status = 'warning'      # zu viel hochgerechnet
    elif max_offset <= 7:
        status = 'excellent'
    elif max_offset <= 14:
        status = 'acceptable'
    else:
        status = 'warning'

    # NK-258: in einer Kette tragen die Staende nach einem Wechsel dessen
    # Versatz. Angezeigt wird der echte Stand; am Wechseltag selbst ist das
    # der Endstand des alten, mit ``ab_dem_tag`` der Anfangsstand des neuen.
    def versatz(d: date, ab_dem_tag: bool = False) -> Decimal:
        v = Decimal(0)
        for w in zaehler.wechsel:
            if w.datum < d or (ab_dem_tag and w.datum == d):
                v = w.versatz
        return v

    basis_readings = [
        {'date': staende[i].datum.isoformat(),
         'total': float(staende[i].gesamt - versatz(staende[i].datum)),
         'zwischenablesung': staende[i].art == heizung.ZWISCHENABLESUNG}
        for i in sorted(benutzt)
    ]

    # NK-208: der Stand an der Grenze ``von`` nach derselben Rechnung wie der
    # Verbrauch -- zwischen zwei Staenden stueckweise, ausserhalb mit dem
    # Mittel ueber alle Staende. Der Stand am Ende ist Anfang plus Verbrauch,
    # damit das Blatt "Ende - Anfang = Eigenverbrauch" immer aufgeht, auch
    # wenn zwei Staende am selben Tag liegen.
    def stand_an(d: date) -> Decimal:
        erster, letzter_stand = staende[0], staende[-1]
        spanne = (letzter_stand.datum - erster.datum).days
        if spanne <= 0:
            return erster.gesamt
        rate = (letzter_stand.gesamt - erster.gesamt) / Decimal(str(spanne))
        if d <= erster.datum:
            return erster.gesamt - rate * wirksame_tage(d, erster.datum, erster.datum, letzter_stand.datum)
        if d >= letzter_stand.datum:
            return letzter_stand.gesamt + rate * wirksame_tage(letzter_stand.datum, d, erster.datum, letzter_stand.datum)
        for s1, s2 in zip(staende, staende[1:]):
            tage_dazwischen = (s2.datum - s1.datum).days
            if tage_dazwischen > 0 and s1.datum <= d < s2.datum:
                return s1.gesamt + ((s2.gesamt - s1.gesamt) / Decimal(str(tage_dazwischen))
                                    * wirksame_tage(s1.datum, d, s1.datum, s2.datum))
        raise AssertionError(d)  # pragma: no cover -- d liegt immer in einem Abschnitt

    stand_beginn = stand_an(von)

    # Die Zwischenablesungen an den Grenzen (NK-051): der Messwert, der die
    # Grenze zwischen zwei Mietverhaeltnissen wirklich misst (§ 9b).
    zwischen = [
        {
            'datum': s.datum.isoformat(),
            'stand': float(s.gesamt),
            'seite': 'beginn' if s.datum == von else 'ende',
        }
        for s in staende
        if s.art == heizung.ZWISCHENABLESUNG and s.datum in (von, bis)
    ]

    return {
        'consumption': consumption,
        'ht': float(total_ht),
        'nt': float(total_nt),
        'r_start': _stand_angabe(r_start_global),
        'r_end': _stand_angabe(r_end_global),
        'basis_readings': basis_readings,
        'stand_beginn': float(stand_beginn - versatz(von, ab_dem_tag=True)),
        'stand_ende': float(stand_beginn + total_consumption - versatz(bis)),
        'zaehlerwechsel': [
            {'datum': w.datum.isoformat(), 'alt': w.alt, 'endstand': float(w.endstand),
             'neu': w.neu, 'anfangsstand': float(w.anfangsstand)}
            for w in zaehler.wechsel if von < w.datum < bis
        ],
        'beginn_abgelesen': any(s.datum == von for s in staende),
        'ende_abgelesen': any(s.datum == bis for s in staende),
        'reading_span_days': (r_end_global.datum - r_start_global.datum).days,
        'target_days': target_days,
        'target_start_date': von.isoformat(),
        'target_end_date': letzter.isoformat(),
        'start_offset_days': start_offset,
        'end_offset_days': end_offset,
        'status': status,
        'is_interpolated': is_interpolated,
        'gradtage': heiz and is_interpolated,
        'zwischenablesungen': zwischen,
        'meter_id': zaehler.id,
        'meter_number': zaehler.nummer or '',
        'unit': einheit,
    }


def verbrauch(zaehler: Zaehler, start_date: date, end_date: date) -> float:
    """Nur die Zahl, ohne die Auskunft darueber, worauf sie beruht."""
    return verbrauch_detail(zaehler, start_date, end_date)['consumption']


#: Die Ampel einer Summe ist die ihres schwaechsten Teils.
_AMPEL = ('excellent', 'acceptable', 'warning')


def verbrauch_zusammen(zaehler: Sequence[Zaehler], von: date, bis: date) -> dict:
    """Der Verbrauch mehrerer Zaehler einer Wohnung in ``[von, bis)``, addiert.

    Mit einem Zaehler ist das genau ``verbrauch_in`` -- die Auskunft bleibt
    dieselbe wie vorher. Mit mehreren stehen Menge, Hoch- und Niedertarif
    als Summe da, die Einzelauskuenfte unter ``teilzaehler``: das Blatt zeigt
    jeden Zaehler mit seinen Staenden und darunter die Summe.

    Die Ampel ist die des schwaechsten Zaehlers. Ein Zaehler ohne Staende
    macht die Summe nicht leer, sondern unsicher ('warning'); leer
    ('no_data') ist sie nur, wenn kein Zaehler etwas zeigt.
    """
    teile = [verbrauch_in(z, von, bis) for z in zaehler]
    if len(teile) == 1:
        return teile[0]
    erster = teile[0]
    mit_daten = [t for t in teile if t['status'] != 'no_data']
    if not mit_daten:
        status = 'no_data'
    elif len(mit_daten) < len(teile):
        status = 'warning'
    else:
        status = _AMPEL[max(_AMPEL.index(t['status']) for t in teile)]
    return {
        'consumption': sum(t['consumption'] for t in teile),
        'ht': sum(t['ht'] for t in teile),
        'nt': sum(t['nt'] for t in teile),
        'target_days': erster['target_days'],
        'target_start_date': von.isoformat(),
        'target_end_date': letzter_tag(bis).isoformat(),
        'start_offset_days': max(t['start_offset_days'] for t in teile),
        'end_offset_days': max(t['end_offset_days'] for t in teile),
        'status': status,
        'is_interpolated': any(t['is_interpolated'] for t in teile),
        'gradtage': any(t['gradtage'] for t in teile),
        'zaehlerwechsel': [w for t in teile for w in t.get('zaehlerwechsel', [])],
        'zwischenablesungen': [a for t in teile for a in t.get('zwischenablesungen', [])],
        'meter_id': zaehler[0].id,
        'meter_number': ' + '.join(t['meter_number'] for t in teile),
        'unit': erster['unit'],
        'teilzaehler': teile,
    }


def tage_ohne_stand(zaehler: Zaehler, von: date, bis: date) -> int:
    """Wie viele Tage von ``[von, bis)`` vor dem ersten oder nach dem letzten Stand liegen."""
    if not zaehler.staende:
        return tage(von, bis)
    erster = min(s.datum for s in zaehler.staende)
    letzter = max(s.datum for s in zaehler.staende)
    return max(0, tage(von, min(erster, bis))) + max(0, tage(max(letzter, von), bis))


# ---------------------------------------------------------------------------
# Die Umlage
# ---------------------------------------------------------------------------


def _aktive_mieter(vorgang: Vorgang, von: date, bis: date) -> list:
    """Mieter der Immobilie, deren Mietzeit nach ``[von, bis)`` hineinreicht.

    Die Grenzen sind halboffen (R-NUM-03), und das aendert den Wechselfall:
    wer am ``von`` auszieht, war in diesem Zeitraum keinen Tag mehr da und
    zaehlt nicht mit. Vorher tat er es, und am Wechseltag standen zwei Mieter
    in der Liste, durch die die Personenumlage teilt.

    Die Bedingung stand als ``db.or_`` in der Datenbank und lautete: eingezogen
    spaetestens am letzten Tag, nicht ausgezogen vor dem ersten.
    """
    return sorted(
        [
            m for m in vorgang.mieter_der_immobilie
            if m.einzug < bis and (m.auszug is None or m.auszug > von)
        ],
        key=lambda m: m.id,
    )


def _personentage_des_mieters(mieter: Mieter, von: date, bis: date) -> int:
    """Die Personentage eines Mietverhaeltnisses im Schnitt mit ``[von, bis)``.

    Erst wird die Mietzeit mit dem Zeitraum geschnitten, dann zaehlt jeder Tag
    so oft, wie an ihm Personen im Haushalt lebten (R-NUM-04). Der Einzugstag
    zaehlt und der letzte Miettag auch -- ``Mieter.auszug`` ist der Tag
    danach, die Grenze (R-NUM-03, F-118).
    """
    m_von = max(von, mieter.einzug)
    m_bis = min(bis, mietende(mieter.auszug, bis))
    return personentage(mieter.haushaltsgroessen, m_von, m_bis)


def _personentage_im_haus(vorgang: Vorgang, von: date, bis: date):
    """``(eigene, alle, Parteien)`` Personentage in ``[von, bis)``.

    ``alle`` ist der Nenner aus R-NUM-04: die Summe der Personentage **aller**
    Mietverhaeltnisse der Immobilie im Zeitraum. ``eigene`` ist der Zaehler
    fuer den Mieter, um den es geht -- null, wenn er im Zeitraum nicht da war.
    ``Parteien`` zaehlt die Mietverhaeltnisse, nicht die Koepfe; die Zahl geht
    nur noch in die Zaehlerdetails, nicht mehr in eine Division.

    Leerstand taucht hier gar nicht auf: wo kein Mietverhaeltnis ist, gibt es
    keine Personentage. Wer den Leerstandsanteil traegt, ist eine andere Frage
    -- die von R-NUM-05 und NK-047.
    """
    eigene = 0
    alle = 0
    parteien = 0
    for m in _aktive_mieter(vorgang, von, bis):
        pt = _personentage_des_mieters(m, von, bis)
        if pt <= 0:
            continue
        alle += pt
        parteien += 1
        if m.id == vorgang.mieter.id:
            eigene = pt
    return eigene, alle, parteien


def _allgemeinquoten(vorgang: Vorgang, haupt: Zaehler, unter, von: date, bis: date,
                     fenster_von: date, fenster_bis: date, preise=None):
    """``(Mieter, Vermieter, Abschnitte, negativ)``: die Anteile am Allgemeinverbrauch
    der Rechnung ``[von, bis)``.

    NK-213: gemessen wird nur, wo abgelesen wurde. Die Rechnung zerfaellt
    an jedem Tag, an dem der Haupt- und alle Wohnungszaehler einen Stand
    haben, in Abschnitte. Bis dahin (F-122) schnitt sie an jedem Einzug,
    Auszug und jeder Aenderung der Haushaltsgroesse und schaetzte dort den
    Hauptzaehler, waehrend der Wohnungszaehler beim Wechsel abgelesen war. Der
    Abschnitt des Ausziehenden wurde so rechnerisch negativ und zaehlte als
    null: er trug keinen Allgemeinanteil, die anderen trugen ihn mit.

    In jedem Abschnitt wird der Allgemeinverbrauch nach Personentagen geteilt,
    Leerstand zaehlt wie ein Einpersonenhaushalt (F-121). Mieter wie Vermieter
    tragen nur die Tage im Abrechnungsfenster ``[fenster_von, fenster_bis)``
    (F-128), der Nenner sind alle Personentage des Abschnitts. Die Quote ist
    der Anteil an der Summe der Abschnitte. Mal dem Allgemeinbetrag der
    Rechnung ergeben die Anteile aller Parteien aller Zeitraeume genau diesen
    Betrag, auch wenn der Verbrauch uebers Jahr ungleich liegt.

    ``preise`` (HT, NT) beim Dualtarif: dann wiegt jeder Abschnitt mit seinem
    Betrag statt seiner Menge, je Register nie negativ wie ``allgemein_voll``.

    D-73 je Abschnitt: misst ein Abschnitt negativen Allgemeinverbrauch, zaehlt
    er als null. Niemand bekommt eine Gutschrift, und die positiven Abschnitte
    teilen sich, was die Rechnung netto an Allgemeinverbrauch hat. ``negativ``
    nennt diese Abschnitte als ``(von, bis, Register, Menge)`` fuer die
    Warnung (NK-115). ``Abschnitte`` zaehlt alle Abschnitte; bei einem ist die
    Quote das Verhaeltnis der Personentage. Ist kein Abschnitt positiv, sind
    beide Quoten null.
    """
    def leer_pt(a, e):
        return sum(b.unbelegt for b in _leerstandsbilanz(vorgang, a, e)
                   if b.traegt_der_vermieter)

    abgelesen = {s.datum for s in haupt.staende}
    for z in unter:
        abgelesen &= {s.datum for s in z.staende}
    grenzen = sorted({von, bis}.union(d for d in sorted(abgelesen) if von < d < bis))

    summe = mieter = vermieter = NULL
    negativ = []
    for a, e in zip(grenzen, grenzen[1:]):
        h = verbrauch_in(haupt, a, e)
        u = [verbrauch_in(z, a, e) for z in unter]
        roh = {r: dec(h[r]) - sum(dec(d[r]) for d in u) for r in ('consumption', 'ht', 'nt')}
        if preise:
            allgemein = sum(max(NULL, roh[r]) * preis for r, preis in zip(('ht', 'nt'), preise))
        else:
            allgemein = roh['consumption']
        # Beim Dualtarif (der Hauptzaehler misst einen Niedertarif) zaehlt
        # auch ein einzelnes Register -- auch dort bliebe sonst ein Teil der
        # Kosten still liegen.
        register = [('', roh['consumption'])]
        if dec(h['nt']) > 0:
            register += [(' im Hochtarif', roh['ht']), (' im Niedertarif', roh['nt'])]
        name, menge = min(register, key=lambda r: r[1])
        if menge < 0:
            negativ.append((a, e, name, menge))
        if allgemein <= 0:
            continue
        _, alle, _ = _personentage_im_haus(vorgang, a, e)
        nenner = alle + leer_pt(a, e)
        if nenner <= 0:
            continue
        summe += allgemein
        fa, fe = max(a, fenster_von), min(e, fenster_bis)
        if fa < fe:
            eigene, _, _ = _personentage_im_haus(vorgang, fa, fe)
            mieter += allgemein * dec(eigene) / dec(nenner)
            vermieter += allgemein * dec(leer_pt(fa, fe)) / dec(nenner)
    if summe <= 0:
        return NULL, NULL, len(grenzen) - 1, negativ
    return mieter / summe, vermieter / summe, len(grenzen) - 1, negativ


def _leerstandsbilanz(vorgang: Vorgang, von: date, bis: date, nur=None) -> list:
    """Je aktiver Wohnung eine Bilanz belegter und unbelegter Tage (R-NUM-05).

    Die Mietzeiten kommen aus **allen** Mietverhaeltnissen der Immobilie, nicht
    nur aus dem, um den es gerade geht: eine Wohnung steht nicht deshalb leer,
    weil ein anderer Mieter dort wohnt.

    ``nur`` schraenkt auf eine Menge von Wohnungskennungen ein. Das braucht die
    Heizkostenverteilung (NK-049): ihr Nenner ist nicht das ganze Haus, sondern
    die Flaeche, die an der Anlage haengt -- ohne die Selbstversorger, die ihre
    Waerme selbst erzeugen (R-CO2-03), und bei zwei Anlagen ohne die Wohnungen
    der anderen. Ohne ``nur`` bleibt es bei allen aktiven Wohnungen.
    """
    mietzeiten = {}
    for m in vorgang.mieter_der_immobilie:
        mietzeiten.setdefault(m.wohnung_id, []).append(
            (m.einzug, mietende(m.auszug, bis))
        )
    einheiten = [
        Leerstandseinheit(
            wohnung_id=w.id,
            name=w.name,
            qm=w.qm or 0,
            eigennutzung=w.eigennutzung,
            mietzeiten=tuple(mietzeiten.get(w.id, ())),
        )
        for w in vorgang.wohnungen
        if w.ist_aktiv and (nur is None or w.id in nur)
    ]
    return leerstandsbilanzen(einheiten, von, bis)


def _vermieterprozentanteil(vorgang, rechnung, von, bis):
    """Nicht vergebene Prozentanteile, taggenau einschließlich Leerstand."""
    # Anlagenrechnungen folgen der Heizkostenverteilung, nicht den
    # Prozentprofilen. Bei „ignoriert“ bleiben sie in der allgemeinen
    # Schleife, erzeugen aber auch dort keinen Prozentrest.
    if any(a.id == rechnung.heizungsanlage_id for a in vorgang.heizungsanlagen):
        return None

    from nebenkostenfix.prozent import pruefe_prozent, summenabschnitte

    kat = rechnung.kategorie
    profile = dict(vorgang.profile_der_immobilie)
    profile[vorgang.mieter.id] = vorgang.profile
    prozente = dict(vorgang.prozentanteile_der_immobilie)
    prozente[vorgang.mieter.id] = vorgang.prozentanteile
    # Vergangene Prozentprofile sollen eine spätere Umstellung der
    # Kostenart nicht blockieren. Entscheidend ist die Rechnungsperiode.
    prozentmieter = [m for m in vorgang.mieter_der_immobilie
                    if profile.get(m.id, {}).get(kat.id) == 'prozent'
                    and m.einzug < rechnung.ende_grenze
                    and (m.auszug is None or m.auszug > rechnung.beginn)]
    if not prozentmieter:
        return None
    anteile = []
    andere_umlage = []
    for mieter in vorgang.mieter_der_immobilie:
        art = profile.get(mieter.id, {}).get(kat.id)
        if art == 'prozent':
            if (betrkv.ist_heizkosten(kat.name, kat.betrkv_nr)
                    and mieter.einzug < bis and (mieter.auszug is None or mieter.auszug > von)
                    and (mieter.id, kat.id) not in vorgang.heizkostenv_bestaetigungen):
                raise BillingDataError(
                    f'Kostenart „{kat.name}“: Für „{mieter.name}“ fehlt die ausdrückliche '
                    'Bestätigung zum Hinweis auf § 2 HeizkostenV im Kostenprofil.')
            try:
                wert = pruefe_prozent(prozente.get(mieter.id, {}).get(kat.id))
            except ValueError as fehler:
                raise BillingDataError(f'Kostenart „{kat.name}“: {fehler}') from None
            anteile.append((mieter.einzug, mieter.auszug, wert))
        elif (vorgang.profile_der_immobilie and art != 'ignoriert'
              and mieter.einzug < bis and (mieter.auszug is None or mieter.auszug > von)):
            andere_umlage.append((mieter.einzug, mieter.auszug, dec(1)))
            if any(max(mieter.einzug, p.einzug, von)
                   < min(mieter.auszug or bis, p.auszug or bis, bis)
                   for p in prozentmieter):
                raise BillingDataError(
                    f'Kostenart „{kat.name}“: Prozentumlage und andere Umlagearten '
                    'sind im selben Zeitraum gemischt. Bitte für alle beteiligten '
                    'Mietparteien Prozentsätze hinterlegen oder die Kostenart ignorieren.')
    resttage = NULL
    for start, ende, summe in summenabschnitte(anteile, von, bis):
        if summe > 100:
            raise BillingDataError(
                f'Kostenart „{kat.name}“: Ab {start:%d.%m.%Y} sind '
                f'{zahl_text(summe)} % vergeben; erlaubt sind höchstens 100 %.')
        resttage += dec(tage(start, ende)) * (dec(100) - summe) / dec(100)
    # Außerhalb der Prozentumlage bleibt der bisherige Verteilerschlüssel
    # zuständig. Vor- und Nachmieter dürfen verschiedene Arten verwenden,
    # solange sich ihre Zeiträume nicht überschneiden.
    for start, ende, anzahl in summenabschnitte(andere_umlage, von, bis):
        if anzahl:
            resttage -= dec(tage(start, ende))
    betrag = runde(rechnung.betrag * resttage / dec(tage(rechnung.beginn, rechnung.ende_grenze)))
    if not betrag:
        return None
    return {
        'category': kat.name,
        'invoice_id': rechnung.id,
        'invoice_number': rechnung.nummer,
        'rechnungsdatum': rechnungsdatum_angabe(rechnung.rechnungsdatum),
        'period': f"{von:%d.%m.%Y} - {bis - timedelta(days=1):%d.%m.%Y}",
        'prorated_amount': runde(rechnung.betrag * dec(tage(von, bis))
                                 / dec(tage(rechnung.beginn, rechnung.ende_grenze))),
        'leerstand_amount': NULL,
        'eigennutzung_amount': NULL,
        'prozent_amount': betrag,
        'amount': betrag,
        'units': [],
        'description': VERMIETERANTEIL_VORSATZ +
            'Rest der vereinbarten Prozentanteile einschließlich Leerstand',
    }


def _vermieteranteil(vorgang, kategorie_name, rechnung, anteiliger_betrag,
                     gesamt_qm, von, bis, nur=None, wohneinheiten=None) -> Optional[dict]:
    """Was von einer Flaechen- oder Einheitenrechnung beim Vermieter bleibt -- oder ``None``.

    Der Nenner der Flaechenumlage ist die **volle** Gesamtflaeche; eine
    leerstehende Wohnung faellt nicht aus ihm heraus. Genau dadurch traegt der
    Vermieter den Leerstand, und zwar schon immer. Neu ist seit NK-047 nur,
    dass es jemand sieht: der Anteil wird ausgewiesen statt zwischen den
    Zeilen zu verschwinden (R-NUM-05, Produktprinzip 3).

    Gemessen wird im selben Fenster wie ``prorated_amount``, also in
    ``[von, bis)``. Damit gilt Zeile fuer Zeile: die Anteile aller Mieter plus
    der Vermieteranteil ergeben den anteiligen Rechnungsbetrag.

    ``wohneinheiten`` ist die Zahl der Wohnungen bei der Umlage nach
    Wohneinheiten. Dann wiegt jede Wohnung gleich, und ``gesamt_qm`` zaehlt
    nicht.
    """
    laenge = tage(von, bis)
    nach_einheiten = wohneinheiten is not None
    nenner = dec(wohneinheiten if nach_einheiten else gesamt_qm) * dec(laenge)
    if nenner <= 0:
        return None

    bilanz = _leerstandsbilanz(vorgang, von, bis, nur)
    unbelegt = unbelegte_tage if nach_einheiten else unbelegte_flaechentage
    leer = dec(unbelegt(bilanz, LEERSTAND))
    eigen = dec(unbelegt(bilanz, EIGENNUTZUNG))
    if leer <= 0 and eigen <= 0:
        return None

    leer_betrag = runde(anteiliger_betrag * (leer / nenner))
    eigen_betrag = runde(anteiliger_betrag * (eigen / nenner))

    einheiten = [
        {
            'apartment': b.name,
            'sqm': b.qm,
            'vacant_days': b.unbelegt,
            'period_days': laenge,
            'reason': b.grund,
            'reason_text': GRUND_TEXT[b.grund],
        }
        for b in bilanz if b.traegt_der_vermieter
    ]
    namen = {
        LEERSTAND: [e['apartment'] for e in einheiten if e['reason'] == LEERSTAND],
        EIGENNUTZUNG: [e['apartment'] for e in einheiten if e['reason'] == EIGENNUTZUNG],
    }
    teile = [
        f"{GRUND_TEXT[grund]} ({', '.join(namen[grund])})"
        for grund in (LEERSTAND, EIGENNUTZUNG) if namen[grund]
    ]

    return {
        'category': kategorie_name,
        'invoice_id': rechnung.id,
        'invoice_number': rechnung.nummer,
        'rechnungsdatum': rechnungsdatum_angabe(rechnung.rechnungsdatum),
        'period': f"{rechnung.beginn.strftime('%d.%m.%Y')} - {rechnung.ende.strftime('%d.%m.%Y')}",
        'prorated_amount': runde(anteiliger_betrag),
        **({'total_units': wohneinheiten} if nach_einheiten else {'total_sqm': gesamt_qm}),
        'leerstand_amount': leer_betrag,
        'eigennutzung_amount': eigen_betrag,
        'amount': leer_betrag + eigen_betrag,
        'units': einheiten,
        'description': VERMIETERANTEIL_VORSATZ + ', '.join(teile),
    }


def _vermieterpersonenanteil(vorgang, kategorie_name, rechnung, bilanz,
                             vermieter_pt, nenner, betrag=None,
                             quote=None) -> Optional[dict]:
    """Was von einer Personen-Umlage beim Vermieter bleibt -- oder ``None``.

    Der Personennenner zaehlte nur Mietverhaeltnisse; eine Wohnung ohne
    laufendes Mietverhaeltnis tauchte darin gar nicht auf, und ihr Anteil
    verteilte sich stillschweigend auf die uebrigen Mieter (F-34). Seit
    NK-098 zaehlt sie wie ein Einpersonenhaushalt (``haushalt.VORGABE``):
    ihre Personentage stehen im Nenner, und ihr Anteil bleibt beim Vermieter
    -- ausgewiesen statt zwischen den Zeilen zu verschwinden (R-NUM-05,
    Produktprinzip 3).

    Der Nenner ist der des vollen Rechnungszeitraums -- derselbe, an dem auch
    die Personentage der Mieter haengen, denn beim Personenschluessel steckt
    die Zeitanteiligkeit im Verhaeltnis und nicht im Betrag (R-NUM-04). Die
    ``bilanz`` und ``vermieter_pt`` gelten dagegen nur fuer den Zeitraum der
    Abrechnung (F-128): ueber alle Zeitraeume zusammen ergeben die Anteile
    aller Mieter plus der Vermieteranteile den vollen Rechnungsbetrag, und
    keiner zeigt Leerstand, der ausserhalb seines Zeitraums liegt.

    ``betrag`` ersetzt den Rechnungsbetrag, wenn nur ein Teil nach Personen
    geht -- im Zaehlerzweig die Kosten des Allgemeinverbrauchs (F-121).
    ``quote`` ersetzt dort das Verhaeltnis der Personentage, wenn der
    Verbrauch je Belegungsabschnitt gemessen wurde (F-122).
    """
    if vermieter_pt <= 0 or nenner <= 0:
        return None

    basis = rechnung.betrag if betrag is None else betrag
    if quote is None:
        quote = dec(vermieter_pt) / dec(nenner)
    anteiliger_betrag = runde(dec(basis) * quote)
    leer_tage = sum(b.unbelegt for b in bilanz if b.grund == LEERSTAND)
    eigen_tage = sum(b.unbelegt for b in bilanz if b.grund == EIGENNUTZUNG)
    leer_betrag = runde(anteiliger_betrag * (dec(leer_tage) / dec(vermieter_pt)))
    eigen_betrag = runde(anteiliger_betrag * (dec(eigen_tage) / dec(vermieter_pt)))

    einheiten = [
        {
            'apartment': b.name,
            # Die Köpfe einer Wohnung ohne Mietverhaeltnis sind nicht bekannt.
            # Es gilt dieselbe Vorgabe wie fuer ein Mietverhaeltnis ohne
            # Haushaltseintrag: eine Person (Entscheidung zu NK-098).
            'personen': HAUSHALT_VORGABE,
            'vacant_days': b.unbelegt,
            'period_days': b.belegt + b.unbelegt,
            'reason': b.grund,
            'reason_text': GRUND_TEXT[b.grund],
        }
        for b in bilanz if b.traegt_der_vermieter
    ]
    namen = {
        LEERSTAND: [e['apartment'] for e in einheiten if e['reason'] == LEERSTAND],
        EIGENNUTZUNG: [e['apartment'] for e in einheiten if e['reason'] == EIGENNUTZUNG],
    }
    teile = [
        f"{GRUND_TEXT[grund]} ({', '.join(namen[grund])})"
        for grund in (LEERSTAND, EIGENNUTZUNG) if namen[grund]
    ]

    return {
        'category': kategorie_name,
        'invoice_id': rechnung.id,
        'invoice_number': rechnung.nummer,
        'rechnungsdatum': rechnungsdatum_angabe(rechnung.rechnungsdatum),
        'period': f"{rechnung.beginn.strftime('%d.%m.%Y')} - {rechnung.ende.strftime('%d.%m.%Y')}",
        'prorated_amount': anteiliger_betrag,
        'total_person_days': nenner,
        'vermieter_personentage': vermieter_pt,
        'leerstand_amount': leer_betrag,
        'eigennutzung_amount': eigen_betrag,
        'amount': leer_betrag + eigen_betrag,
        'units': einheiten,
        'description': VERMIETERANTEIL_VORSATZ + ', '.join(teile),
    }


def _belegte_verbrauchsmenge(vorgang: Vorgang, zaehler: Zaehler,
                             rechnung: Rechnung, gemessen: bool = False,
                             fenster=None, register: str = 'consumption') -> float:
    """Wie viel der Menge eines Zaehlers auf Mietverhaeltnisse entfaellt.

    Fuer jede Wohnung zaehlt dasselbe, was auch ihre Zeile als
    verbrauchsabhaengige Menge annimmt (D-52; im Zaehlerzweig mit
    ``gemessen`` immer die Menge im Fenster, F-120): liegt an jedem Mietrand des
    Mietverhaeltnisses eine Zwischenablesung, die gemessene Menge des
    Fensters -- sonst der Ersatzmassstab, die gemessene Menge der Wohnung,
    zeitanteilig geteilt. Fuer eine ganz belegte Wohnung ergibt das genau
    ihre gemessene Menge, und der Rest fuer den Vermieter ist null.

    Zusammen mit dem Rest dieser Funktion haelt sie die Bilanz der Zeile:
    was die Mieter verbrauchsabhaengig zahlen und was beim Vermieter
    verbleibt, ergibt zusammen den Verbrauchsteil der Rechnung.

    ``fenster`` (``(von, bis)``) zaehlt nur die Mietzeit darin (F-128).
    ``register`` ('ht' oder 'nt') zaehlt beim Dualtarif nur dieses Register;
    gilt nur gemessen.
    """
    von = rechnung.beginn
    bis = rechnung.ende_grenze
    laenge = tage(von, bis)
    if laenge <= 0:
        return 0.0
    f_von, f_bis = fenster or (von, bis)
    volle_menge = verbrauch(zaehler, rechnung.beginn, rechnung.ende)
    menge = 0.0
    for m in vorgang.mieter_der_immobilie:
        if m.wohnung_id != zaehler.wohnung_id:
            continue
        fenster_von = max(m.einzug, von, f_von)
        fenster_bis = min(m.auszug or bis, bis, f_bis)
        if tage(fenster_von, fenster_bis) <= 0:
            continue
        raende = [
            g for g in (m.einzug, m.auszug)
            if g and von < g < bis]
        fehlen = [
            g for g in raende
            if not any(s.art == heizung.ZWISCHENABLESUNG and s.datum == g
                       for s in zaehler.staende)]
        if fehlen and not gemessen:
            # Ersatzmassstab: die Tage des Mietverhaeltnisses im Zeitraum.
            menge += volle_menge * (tage(fenster_von, fenster_bis) / laenge)
        else:
            # Gemessen -- eine Zwischenablesung an jedem Mietrand.
            menge += verbrauch_in(zaehler, fenster_von, fenster_bis)[register]
    return menge


def _vermieterverbrauchsanteil(vorgang: Vorgang, kategorie_name: str,
                               rechnung: Rechnung, verbrauchsteil,
                               summe_zaehler: float, zaehler: dict,
                               einheit: str, ids: set,
                               gemessen: bool = False,
                               fenster=None, preise=None) -> Optional[dict]:
    """Was vom Verbrauchsteil einer Rechnung beim Vermieter bleibt.

    Eine leer stehende oder eigengenutzte Wohnung verbraucht dennoch Waerme
    von der Anlage; ihr Zaehler steht im Nenner der Verteilung, und ihr
    Anteil bleibt beim Vermieter (R-NUM-05). Gemessen wird er als Rest: die
    gemessene Menge des Zaehlers abzueglich dessen, was die Mietverhaeltnisse
    der Wohnung fuer sich nehmen. Damit gilt Zeile fuer Zeile: die
    verbrauchsabhaengigen Anteile aller Mieter plus dieser Rest ergeben
    zusammen den Verbrauchsteil der Rechnung -- nichts wird doppelt
    verteilt, nichts verschwindet.

    ``fenster`` (``(von, bis)``, der Teil der Rechnung im Zeitraum der
    Abrechnung) misst nur den Rest darin (F-128): keine Abrechnung zeigt
    Leerstand ausserhalb ihres Zeitraums, und ueber alle Zeitraeume ergibt
    sich der Rest der ganzen Rechnung.

    ``preise`` (``(ht, nt)``, die effektiven Tarifpreise) rechnet den Rest
    beim Dualtarif je Register wie die Mieterzeile; nur mit ``gemessen``
    und ``fenster``.
    """
    if verbrauchsteil is None or summe_zaehler <= 0:
        return None
    von, bis = fenster or (rechnung.beginn, rechnung.ende_grenze)
    bilanz = _leerstandsbilanz(vorgang, von, bis, ids)
    # F-133: ohne ``gemessen`` zahlen die Mieter ihren Teil im Ersatzmassstab
    # (Tage). Der Rest im Fenster ist dann der Rest der ganzen Rechnung, nach
    # den Leertagen geteilt -- so ergeben alle Zeitraeume zusammen genau ihn.
    leertage = ({b.wohnung_id: b.unbelegt for b in _leerstandsbilanz(
        vorgang, rechnung.beginn, rechnung.ende_grenze, ids)}
        if fenster and not gemessen else None)
    def zaehlerrest(z: Zaehler, unbelegt: int, wohnung_id: int) -> tuple:
        """Der Rest eines Zaehlers: (Menge, Kosten beim Dualtarif oder None)."""
        if leertage is not None:
            ganz = (verbrauch(z, rechnung.beginn, rechnung.ende)
                    - _belegte_verbrauchsmenge(vorgang, z, rechnung))
            return ganz * unbelegt / leertage[wohnung_id], None
        if preise:
            gesamt = verbrauch_in(z, von, bis)
            rest_ht, rest_nt = (
                gesamt[r] - _belegte_verbrauchsmenge(vorgang, z, rechnung, True, fenster, r)
                for r in ('ht', 'nt'))
            return rest_ht + rest_nt, dec(rest_ht) * preise[0] + dec(rest_nt) * preise[1]
        menge = (verbrauch_in(z, von, bis)['consumption'] if fenster
                 else verbrauch(z, rechnung.beginn, rechnung.ende))
        return menge - _belegte_verbrauchsmenge(vorgang, z, rechnung, gemessen, fenster), None

    einheiten = []
    mengen = {LEERSTAND: 0.0, EIGENNUTZUNG: 0.0}
    betraege = {LEERSTAND: NULL, EIGENNUTZUNG: NULL}
    for b in bilanz:
        if not b.traegt_der_vermieter:
            continue
        z = zaehler.get(b.wohnung_id)
        if not z:
            continue
        # Eine Wohnung kann mehrere Zaehler derselben Kostenart haben (Kueche
        # und Bad): ihr Rest ist die Summe der Reste aller ihrer Zaehler.
        reste = [zaehlerrest(t, b.unbelegt, b.wohnung_id)
                 for t in (z if isinstance(z, (list, tuple)) else (z,))]
        rest = sum(r for r, _ in reste)
        if rest <= 0:
            continue
        if preise:
            betraege[b.grund] += sum((k for _, k in reste), NULL)
        einheiten.append({
            'apartment': b.name,
            'vacant_days': b.unbelegt,
            'period_days': tage(von, bis),
            'consumption': round(rest, 1),
            'reason': b.grund,
            'reason_text': GRUND_TEXT[b.grund],
        })
        mengen[b.grund] += rest
    if not einheiten:
        return None
    rest_menge = mengen[LEERSTAND] + mengen[EIGENNUTZUNG]
    if preise:
        leer_betrag, eigen_betrag = runde(betraege[LEERSTAND]), runde(betraege[EIGENNUTZUNG])
    else:
        leer_betrag = runde(
            dec(verbrauchsteil) * dec(mengen[LEERSTAND]) / dec(summe_zaehler))
        eigen_betrag = runde(
            dec(verbrauchsteil) * dec(mengen[EIGENNUTZUNG]) / dec(summe_zaehler))

    namen = {
        LEERSTAND: [e['apartment'] for e in einheiten if e['reason'] == LEERSTAND],
        EIGENNUTZUNG: [e['apartment'] for e in einheiten if e['reason'] == EIGENNUTZUNG],
    }
    teile = [
        f"{GRUND_TEXT[grund]}: {', '.join(namen[grund])} "
        f"({menge_text(mengen[grund])} von {menge_text(summe_zaehler)} {einheit})"
        for grund in (LEERSTAND, EIGENNUTZUNG) if namen[grund]
    ]

    return {
        'category': kategorie_name,
        'invoice_id': rechnung.id,
        'invoice_number': rechnung.nummer,
        'rechnungsdatum': rechnungsdatum_angabe(rechnung.rechnungsdatum),
        'period': f"{rechnung.beginn.strftime('%d.%m.%Y')} - {rechnung.ende.strftime('%d.%m.%Y')}",
        'prorated_amount': runde(verbrauchsteil),
        'total_consumption': round(summe_zaehler, 1),
        'vermieter_consumption': round(rest_menge, 1),
        'leerstand_amount': leer_betrag,
        'eigennutzung_amount': eigen_betrag,
        'amount': leer_betrag + eigen_betrag,
        'units': einheiten,
        'description': VERMIETERANTEIL_VORSATZ + ', '.join(teile),
    }


# ---------------------------------------------------------------------------
# Die Heizkosten (R-HK-01, NK-049)
# ---------------------------------------------------------------------------
# Heizkosten verteilt nicht das Kostenprofil, sondern § 7 HeizkostenV. Die
# Vorschrift ist zwingend (§ 2 HeizkostenV geht sogar rechtsgeschaeftlichen
# Bestimmungen vor), und sie verteilt nicht die einzelne Rechnung, sondern
# die **Summe** der Posten des § 7 Abs. 2: 50 bis 70 vom Hundert nach
# erfasstem Waermeverbrauch, der Rest nach Wohnflaeche.
#
# Deshalb laufen diese Rechnungen nicht durch die Umlageschleife. Sie werden
# vorher abgetrennt, je Anlage zu einer Masse zusammengelegt und als **eine**
# Zeile mit zwei Unterposten ausgewiesen (D-47). Eine Zeile je Rechnung waere
# eine Aufteilung, die das Gesetz nicht kennt: der Verbrauchsanteil bezieht
# sich auf die Masse, nicht auf den Brennstoff allein.


def ist_heizwaermezaehler(zaehler) -> bool:
    """Ob dieser Zaehler Raumwaerme misst, deren Verbrauch dem Wetter folgt (D-115).

    Heizung (Nr. 4) und verbundene Anlage (Nr. 6), jeder Zaehler einer
    Heizungsanlage, ohne Katalog der Name -- aber nie das Warmwasser in
    Kubikmetern, das fliesst im Sommer wie im Winter.
    """
    if ist_warmwasserzaehler(zaehler):
        return False
    if zaehler.kategorie_betrkv_nr in (4, 6) or zaehler.heizungsanlage_id is not None:
        return True
    name = (zaehler.kategorie_name or '').lower()
    return zaehler.kategorie_betrkv_nr is None and any(
        x in name for x in ('heiz', 'wärme', 'waerme'))


def ist_warmwasserzaehler(zaehler) -> bool:
    """Ob dieser Zaehler das Warmwasser erfasst und nicht die Waerme.

    Entschieden wird nach dem **Zweck** der Kostenart, nicht nach der
    Masseinheit: ``betrkv.NUMMERN_WARMWASSER`` zaehlt die drei Nummern auf,
    deren Zaehler nach § 8 verteilt werden. Der Wärmezähler der verbundenen
    Anlage (Nr. 6) heisst "Warmwasser" und bleibt trotzdem § 7 (NK-121).

    Bis Phase 55 stand hier die Einheit, und sie entschied dieselben Faelle
    -- Nr. 2, 3 und 5 sind genau die Kubikmeter-Nummern. Seit der Zaehler
    seine Einheit selbst tragen kann, faellt das auseinander: ein
    Warmwasser-Waermemengenzaehler (Nr. 5, kWh nach § 9 Abs. 2 Satz 1, bei
    Waermepumpen der uebliche Aufbau) gehoert in den Nenner des § 8, nicht
    in den des § 7. Wuerde die Einheit entscheiden, zahlte der Mieter
    Heizkosten nach seinem Warmwasserverbrauch.

    Ein Zaehler ohne Nummer -- eine Probe ohne Katalog, ein von Hand
    gebauter Testzaehler -- faellt auf die alte Ableitung zurueck.
    """
    if zaehler.kategorie_betrkv_nr is not None:
        return zaehler.kategorie_betrkv_nr in betrkv.NUMMERN_WARMWASSER
    return einheit_fuer(zaehler.kategorie_name, None) == 'm³'


def _anlagenzaehler(vorgang: Vorgang, anlage_id: int,
                    zweck: Optional[str] = None) -> list:
    """Die Zaehler, die fuer diese Anlage erfassen -- je Wohnung einer.

    Die Zuordnung steht am Zaehler (D-45) und wird nicht aus der Kostenart
    erraten. Ein Hauptzaehler taucht hier nicht auf: erfasst wird, was die
    einzelne Wohnung verbraucht hat, und daraus bildet sich der Nenner.

    Ohne ``zweck`` kommen alle Zaehler der Anlage; mit ``zweck`` nur die des
    einen Zwecks. Eine verbundene Anlage hat seit NK-050 beides nebeneinander
    -- Waermezaehler fuer § 7, Warmwasserzaehler fuer § 8 --, und in jeden
    Nenner gehoeren nur die eigenen.
    """
    zaehler = [
        z for z in _nach_id(vorgang.zaehler)
        if z.heizungsanlage_id == anlage_id and z.wohnung_id is not None
    ]
    if zweck is None:
        return zaehler
    warm = zweck == heizung.WARMWASSER
    return [z for z in zaehler if ist_warmwasserzaehler(z) is warm]


def _anlagen_zweckzaehler_geteilt(vorgang: Vorgang, anlage_id: int, zweck: str, ids) -> tuple:
    """``(gerechnet, ausgelassen)`` eines Zwecks für die Wohnungen ``ids``.

    Wie ``einheitlich_je_wohnung``: ein Zähler in anderer Einheit als der
    erste seiner Wohnung zählt nicht mit und steht in ``ausgelassen``.
    """
    return einheitlich_je_wohnung(
        [z for z in _anlagenzaehler(vorgang, anlage_id, zweck) if z.wohnung_id in ids])


def anlagen_zweckzaehler(vorgang: Vorgang, anlage_id: int, zweck: str, ids) -> dict:
    """``{wohnung_id: [zaehler, ...]}`` eines Zwecks für die Wohnungen ``ids``.

    Abrechnung (``_anlagenzeilen``) und Schätzquote (``schaetzquoten``)
    holen ihre Zähler hier, damit die Warnung nie andere zählt als das Blatt.

    Eine Wohnung kann für denselben Zweck mehrere Zähler haben, zwei
    Wärmemengenzähler etwa; ihr Verbrauch zählt zusammen. Ein getauschter
    Zähler ist mit seinem Nachfolger schon eine Kette (``verkette``) und
    steht einmal da. Ein Zähler in anderer Einheit als der erste der Wohnung
    bleibt draußen -- genannt wird er in ``hinweise_anlagenzaehler``.
    """
    gerechnet, _ = _anlagen_zweckzaehler_geteilt(vorgang, anlage_id, zweck, ids)
    return _je_wohnung(gerechnet)


def hinweise_anlagenzaehler(vorgang: Vorgang, anlage_id: int, zweck: str, ids,
                            kategorie_name: str, von: date, bis: date) -> list:
    """Die Sätze zu mehreren Zählern einer Wohnung an dieser Anlage.

    Zähler in anderer Einheit nennt der Satz für jede Wohnung der Anlage --
    sie fehlen im Nenner aller. Den Lückensatz gibt es nur für die eigenen
    Zähler des Mieters, wie bei den übrigen Kostenarten.
    """
    gerechnet, ausgelassen = _anlagen_zweckzaehler_geteilt(vorgang, anlage_id, zweck, ids)
    eigene = [z for z in gerechnet if z.wohnung_id == vorgang.wohnung.id]
    return (hinweise_einheiten(vorgang, kategorie_name, ausgelassen)
            + hinweis_luecke(vorgang, kategorie_name, eigene, von, bis))


def anlagen_wohnungen(vorgang: Vorgang, anlage, mehrere: bool) -> list:
    """Die Wohnungen, die an dieser Anlage haengen.

    Zwei Faelle, eine Regel dahinter: gezaehlt wird, wer von der Anlage
    versorgt wird.

    Hat das Objekt **eine** Anlage, versorgt sie jede aktive Wohnung -- ausser
    den Selbstversorgern. Wer seine Waerme selbst erzeugt, nimmt an der Anlage
    des Hauses nicht teil und gehoert in keinen der beiden Nenner (R-CO2-03);
    stuende seine Flaeche im Nenner, truege er einen Teil fremder Heizkosten.

    Hat das Objekt **zwei** Anlagen -- Vorderhaus und Hinterhaus --, laesst
    sich das nicht mehr sagen, und dann entscheidet der Waermezaehler: eine
    Wohnung haengt an der Anlage, fuer die sie einen Zaehler hat. Wer die
    zweite Anlage anlegt, pflegt damit auch die Zuordnung.
    """
    aktive = [w for w in vorgang.wohnungen if w.ist_aktiv and not w.selbstversorger]
    if not mehrere:
        return aktive
    zugeordnet = {z.wohnung_id for z in _anlagenzaehler(vorgang, anlage.id)}
    return [w for w in aktive if w.id in zugeordnet]


def heizkosten_abtrennen(vorgang: Vorgang, rechnungen: Sequence[Rechnung]) -> tuple:
    """``(uebrige, {anlage_id: [rechnungen]})`` -- die Heizkosten heraus.

    Abgetrennt wird, was einer Anlage zugeordnet ist. Die Abrechnungsart aus
    dem Kostenprofil wird dabei uebergangen (D-46): § 7 HeizkostenV ist
    zwingendes Recht, und eine Heizkostenrechnung nach Personen oder nach
    Flaeche allein zu verteilen waere eine Abrechnung, die der Mieter nicht
    gegen sich gelten lassen muesste.

    **Eine Ausnahme: ``ignoriert``.** Das ist keine andere Verteilung, sondern
    der Verzicht des Vermieters -- er nimmt diesen Mieter aus der Kostenart
    heraus. Das steht ihm frei, es geht nur zu seinen Lasten, und es bleibt
    deshalb wirksam. Der Kategorienfilter wirkt ohnehin schon frueher.
    """
    bekannt = {a.id: a for a in vorgang.heizungsanlagen}
    uebrig = []
    je_anlage = {}
    for r in rechnungen:
        anlage = bekannt.get(r.heizungsanlage_id)
        if anlage is None:
            uebrig.append(r)
            continue
        if abrechnungsart_von(vorgang.profile, r.kategorie) == 'ignoriert':
            uebrig.append(r)
            continue
        je_anlage.setdefault(anlage.id, []).append(r)
    return uebrig, je_anlage


def _co2_einstufung(vorgang: Vorgang, je_anlage: Mapping[int, list],
                    warnings: list) -> Optional[dict]:
    """Die Einstufung des Gebaeudes nach § 5 CO2KostAufG -- oder ``None``.

    ``None`` heisst: keine Aufteilung. Dafuer gibt es drei Gruende, und nur
    einer von ihnen ist still: keine Heizkostenrechnung im Spiel (keine
    Anlage, nichts zu teilen); **fehlende CO2-Angaben** an mindestens einer
    Rechnung -- dann steht die blockierende Warnung ``E-CO2-AUSWEIS-FEHLT``
    in den Warnungen, denn ein Ausweis nach § 7 CO2KostAufG ohne die
    Angaben ist unvollstaendig, und eine halbe Einstufung waere schlimmer
    als keine (D-54: alles oder nichts); oder keine Wohnflaeche, die als
    Nenner bleiben koennte.

    Ermittelt wird **fuers Gebaeude**, nicht fuer das Mietverhaeltnis: alle
    Heizrechnungen der Abrechnung zaehlen, auch die vor dem Einzug oder
    nach dem Auszug (§ 5 Abs. 1: der Ausstoss des Gebaeudes im Zuge der
    jaehrlichen Abrechnung). Die Bezugsflaeche sind alle aktiven Wohnungen
    ohne die Selbstversorger (R-CO2-03) -- dieselbe Grundlage, auf der die
    Anlagen ihre Einheiten finden (D-45).
    """
    heizrechnungen = [r for gruppe in je_anlage.values() for r in gruppe]
    if not heizrechnungen:
        return None

    fehlend = [r for r in heizrechnungen
               if r.co2_kosten is None or r.co2_emission_kg is None]
    if fehlend:
        warnings.append(co2.HINWEIS_AUSWEIS_FEHLT.format(
            rechnungen=', '.join(r.nummer or f'#{r.id}' for r in fehlend)))
        return None

    flaeche = sum(
        (w.qm or 0) for w in vorgang.wohnungen
        if w.ist_aktiv and not w.selbstversorger)
    if flaeche <= 0:
        return None

    emission = sum(
        (dec(r.co2_emission_kg) for r in heizrechnungen), NULL)
    kosten = sum(
        (dec(r.co2_kosten) for r in heizrechnungen), NULL)
    wert = float(emission) / flaeche
    # Die Tabelle bleibt jaehrlich: die anteilige Kuerzung des § 5 Abs. 1
    # Satz 4 greift nur bei einem **vereinbarten** unterjaehrigen
    # Abrechnungszeitraum (F-31), nicht bei einem Zeitraum, der faktisch
    # kuerzer ist, weil der Mieter unterjaehrig wechselt. Das gestutzte
    # Mietzeitfenster ist keine Vereinbarung -- der Kern stuft deshalb
    # gegen die Jahestabelle ein. ``co2.stufe_fuer`` kennt die Kuerzung
    # dennoch; sie anzuschliessen, braucht den vereinbarten Zeitraum am
    # Vorgang, nicht das Fenster des einzelnen Mieters.
    stufe = co2.stufe_fuer(wert)
    mieter_prozent, vermieter_prozent = co2.anteile(stufe)
    return {
        'stufe': stufe,
        'mieter_prozent': mieter_prozent,
        'vermieter_prozent': vermieter_prozent,
        'emission_kg': float(co2.runde_wert(emission)),
        'kg_pro_qm': float(co2.runde_wert(wert)),
        'kosten': runde(kosten),
        'quellen': [
            {
                'invoice_id': r.id,
                'invoice_number': r.nummer,
                'rechnungsdatum': rechnungsdatum_angabe(r.rechnungsdatum),
                'emission_kg': float(dec(r.co2_emission_kg)),
                'kosten': runde(r.co2_kosten),
            }
            for r in heizrechnungen
        ],
    }


def _ein_jahr_spaeter(tag: date) -> date:
    """Derselbe Kalendertag ein Jahr spaeter; der 29.02. wird zum 28.02."""
    try:
        return tag.replace(year=tag.year + 1)
    except ValueError:
        return tag.replace(year=tag.year + 1, day=28)


def co2_erstattung_rechnen(antrag: CO2Erstattung, qm) -> dict:
    """Stufe und Vermieteranteil eines Erstattungsantrags (§ 6 Abs. 2).

    Dieselbe Einstufung wie ``_co2_einstufung``: die Tabelle aus ``co2``,
    keine zweite. Die Emission des Lieferzeitraums wird nach § 5 Abs. 1
    S. 5 auf ein Jahr umgerechnet (ab dem ersten Liefertag, 365 oder 366
    Tage), dann je m² gebildet und nach S. 3 gerundet. Erstattet wird der
    Vermieteranteil an den CO2-Kosten des Lieferzeitraums, auf Cent.

    ``frist_abgelaufen``: Die Anzeige liegt mehr als zwoelf Monate nach der
    Lieferantenrechnung (§ 6 Abs. 2 S. 1). Nur ein Hinweis.
    """
    if not qm or qm <= 0:
        raise co2.CO2Fehler('Ohne Wohnfläche gibt es keine Einstufung.')
    liefertage = tage(antrag.liefer_beginn, grenze(antrag.liefer_ende))
    jahr = tage(antrag.liefer_beginn, _ein_jahr_spaeter(antrag.liefer_beginn))
    emission = co2.auf_abrechnungszeitraum(antrag.emission_kg, liefertage, jahr)
    wert = emission / dec(qm)
    stufe = co2.stufe_fuer(wert)
    mieter_prozent, vermieter_prozent = co2.anteile(stufe)
    _, vermieter = co2.teile_aufteilung(antrag.kosten, mieter_prozent)
    frist = (antrag.rechnungsdatum is not None
             and antrag.anzeige > _ein_jahr_spaeter(antrag.rechnungsdatum))
    return {
        'id': antrag.id,
        'stufe': stufe,
        'mieter_prozent': mieter_prozent,
        'vermieter_prozent': vermieter_prozent,
        'emission_jahr_kg': float(co2.runde_wert(emission)),
        'kg_pro_qm': float(co2.runde_wert(wert)),
        'kosten': runde(antrag.kosten),
        'betrag': runde(vermieter),
        'frist_abgelaufen': frist,
    }


def _co2_erstattungszeilen(vorgang: Vorgang, warnings: list) -> list:
    """Die Gutschriften der Erstattungsantraege dieser Abrechnung.

    § 6 Abs. 2 CO2KostAufG: verrechnet wird „mit der nächsten Abrechnung“
    nach der Anzeige -- unabhaengig davon, ob die Anzeige im
    Abrechnungszeitraum liegt. Welche Antraege noch offen sind (angezeigt,
    noch in keiner festgesetzten Abrechnung verrechnet), entscheidet der
    Lader (``abrechnungsdaten.offene_co2_erstattungen``); der Kern
    verrechnet jeden, den er bekommt. Jede Gutschrift ist eine eigene Zeile
    mit Verweis auf den Antrag; sie mindert den Betrag des Mieters.
    """
    zeilen = []
    for antrag in sorted(vorgang.co2_erstattungen, key=lambda a: (a.anzeige, a.id)):
        e = co2_erstattung_rechnen(antrag, vorgang.wohnung.qm)
        zeitraum = f"{_d(antrag.liefer_beginn)} - {_d(antrag.liefer_ende)}"
        if e['frist_abgelaufen']:
            warnings.append(co2.HINWEIS_ERSTATTUNG_FRIST.format(
                anzeige=_d(antrag.anzeige), zeitraum=zeitraum,
                rechnung=_d(antrag.rechnungsdatum)))
        gutschrift = -e['betrag']
        zeilen.append({
            'category': co2.ERSTATTUNG_KATEGORIE,
            'invoice_id': None,
            'invoice_number': None,
            'rechnungsdatum': None,
            'provider_id': None,
            'provider_name': None,
            'period': zeitraum,
            'total_amount': e['kosten'],
            'prorated_amount': gutschrift,
            'billing_type': co2.ERSTATTUNG_ART,
            'description': (
                f"Gutschrift zum Erstattungsantrag vom {_d(antrag.anzeige)}: "
                f"Vermieteranteil an CO2-Kosten von {euro_text(e['kosten'])} "
                f"(Stufe {e['stufe']}, {zahl_text(e['kg_pro_qm'])} kg CO2/m²a: "
                f"{e['vermieter_prozent']} % Vermieter, "
                f"{e['mieter_prozent']} % Mieter)"),
            'tenant_cost': gutschrift,
            'overlap_days': None,
            'invoice_days': None,
            'invoice_total_amount': e['kosten'],
            'doc_name': None,
            'doc_path': None,
            'sub_items': [],
            'meter_details': None,
            'rechenweg': '',
            'co2_erstattung': {**e, 'anzeige': antrag.anzeige.isoformat()},
        })
    return zeilen


def ist_direkte_heizrechnung(rechnung: Rechnung) -> bool:
    """Eine Heizrechnung, die direkt an einer Wohnung haengt (Gasetagenheizung).

    BetrKV Nr. 4, 5 oder 6, einer Wohnung zugeordnet und keiner Anlage. Die
    Erkennung haengt an der Nummer der Kostenart, nicht am Namen.
    """
    return (rechnung.kategorie.betrkv_nr in betrkv.GESPERRT
            and bool(rechnung.wohnung_id)
            and not rechnung.heizungsanlage_id)


def _vermietet_im_zeitraum(vorgang: Vorgang, wohnung_id: int,
                           von: date, bis_grenze: date) -> bool:
    """Mindestens ein vermieteter Tag im Zeitraum (``auszug`` ist die Grenze)."""
    return any(
        m.wohnung_id == wohnung_id and m.einzug < bis_grenze
        and (m.auszug is None or m.auszug > von)
        for m in vorgang.mieter_der_immobilie)


def _abgedeckte_tage(rechnungen: Sequence[Rechnung]) -> int:
    """Tage, die mindestens eine der Rechnungen abdeckt (halboffen, R-NUM-03)."""
    gesamt = 0
    bis = None
    for r in sorted(rechnungen, key=lambda r: r.beginn):
        von = r.beginn if bis is None else max(r.beginn, bis)
        if r.ende_grenze > von:
            gesamt += tage(von, r.ende_grenze)
        bis = r.ende_grenze if bis is None else max(bis, r.ende_grenze)
    return gesamt


def _hinweise_heizkostenv(vorgang: Vorgang, warnings: list) -> None:
    """Info-Hinweise je Haus zu HeizkostenV und CO2KostAufG, keine Sperre.

    W-HKV-OHNE-ANLAGE (R-HK-07): das Haus hat keine Heizungsanlage, aber
    Heizrechnungen direkt an Wohnungen (``ist_direkte_heizrechnung``).
    W-CO2-ERSTATTUNG (R-CO2-03): die Wohnung dieses Mieters ist als „Mieter
    hat eigenen Energievertrag“ (``selbstversorger``) eingetragen.
    """
    if not vorgang.heizungsanlagen:
        alle = (vorgang.rechnungen_des_zeitraums
                if vorgang.rechnungen_des_zeitraums is not None
                else vorgang.rechnungen)
        heiz = [r for r in alle if ist_direkte_heizrechnung(r)]
        direkt = {r.wohnung_id for r in heiz}
        # Bei einer Auswahl der Kostenarten kommt der Hinweis nur, wenn eine
        # Heizrechnung im Umfang liegt, die diese Wohnung betrifft: hat sie
        # eine eigene direkte Heizrechnung, diese (dieselbe Bedingung wie die
        # Einstufung), sonst irgendeine des Hauses. Die Namen bleiben
        # ungefiltert, der Hinweis lautet dann wie bei der vollen Abrechnung.
        if vorgang.wohnung.id in direkt:
            betrifft = [r for r in heiz if r.wohnung_id == vorgang.wohnung.id]
        else:
            betrifft = heiz
        if direkt and (not vorgang.kategorien_filter
                       or any(im_umfang(vorgang, r) for r in betrifft)):
            namen = [w.name for w in vorgang.wohnungen if w.id in direkt]
            warnings.append(co2.HINWEIS_HKV_OHNE_ANLAGE.format(
                wohnungen=', '.join(namen)))
    if vorgang.wohnung.selbstversorger:
        warnings.append(co2.HINWEIS_ERSTATTUNG_MIETER.format(
            wohnung=vorgang.wohnung.name))
    if vorgang.wohnung.heizung_gmodg:
        warnings.append(co2.HINWEIS_PARAGRAF_5A.format(
            wohnung=vorgang.wohnung.name))
    _hinweis_fernablesbar(vorgang, warnings)


def nicht_fernablesbar(vorgang: Vorgang) -> list:
    """Die Erfassungsgeraete der Heizkosten, die nicht als fernablesbar gelten.

    Gemeint sind Waerme- und Warmwasserzaehler und Heizkostenverteiler
    dieses Hauses: jeder Zaehler einer Heizungsanlage oder einer Kostenart
    nach § 2 Nr. 4 bis 6 BetrKV, aber kein Hauptzaehler (der misst die
    Lieferung, nicht den Nutzer) und kein Zaehler, den ein anderer beim
    Wechsel abgeloest hat. Gelistet wird jedes Geraet ohne „ja“.
    """
    abgeloest = {z.ersetzt_id for z in vorgang.zaehler if z.ersetzt_id is not None}
    return [
        z for z in sorted(vorgang.zaehler, key=lambda z: z.id)
        if z.immobilie_id == vorgang.immobilie_id
        and not z.ist_hauptzaehler
        and z.id not in abgeloest
        and (z.heizungsanlage_id is not None
             or z.kategorie_betrkv_nr in betrkv.GESPERRT)
        and z.fernablesbar != heizung.FERNABLESBAR_JA
    ]


def _hinweis_fernablesbar(vorgang: Vorgang, warnings: list) -> None:
    """W-HKV-KUERZUNG-3 oder W-HKV-FERNABLESBAR (R-HK-05), einmal je Abrechnung.

    Nur in einem Haus mit zentraler Heizungsanlage. Reicht der
    Abrechnungszeitraum ueber den 31.12.2026 hinaus (``FRIST_FERNABLESBAR``,
    Wortlaut der Frist ungeprueft), ist es die Warnung zum Kuerzungsrecht
    nach § 12 Abs. 1 Satz 2, sonst ein Hinweis. Massgeblich ist der
    vereinbarte Zeitraum, nicht das Mietfenster: ein Auszug vor dem
    Fristende aendert am Zeitraum nichts. Gekuerzt wird nicht.
    """
    if not vorgang.heizungsanlagen:
        return
    geraete = nicht_fernablesbar(vorgang)
    if not geraete:
        return
    wohnungen = {w.id: w.name for w in vorgang.wohnungen}
    liste = ', '.join(
        f'{z.nummer} in {wohnungen[z.wohnung_id]} ({z.fernablesbar})'
        if z.wohnung_id in wohnungen else f'{z.nummer} im Haus ({z.fernablesbar})'
        for z in geraete)
    _, bis = vorgang.abrechnungszeitraum or (vorgang.beginn, vorgang.ende)
    vorlage = (heizung.HINWEIS_KUERZUNG_3 if bis > heizung.FRIST_FERNABLESBAR
               else heizung.HINWEIS_FERNABLESBAR)
    warnings.append(vorlage.format(geraete=liste))


def _eigene_heizung_im_umfang(vorgang: Vorgang) -> bool:
    """Rechnet diese Abrechnung eine direkte Heizrechnung der eigenen Wohnung ab?

    Eine Teilabrechnung ohne die Heizkosten (Auswahl der Kostenarten, auch die
    Nachberechnung) braucht keine Einstufung: kein Ausweis mit 0,00 € und
    keine Sperre wegen fehlender CO2-Angaben im Pool. Gefragt wird nur nach
    der eigenen Wohnung; den Pool bildet ``_co2_einstufung_gesondert`` weiter
    aus allen Rechnungen des Zeitraums.
    """
    alle = (vorgang.rechnungen_des_zeitraums
            if vorgang.rechnungen_des_zeitraums is not None
            else vorgang.rechnungen)
    return any(ist_direkte_heizrechnung(r) and r.wohnung_id == vorgang.wohnung.id
               and im_umfang(vorgang, r) for r in alle)


def _co2_einstufung_gesondert(vorgang: Vorgang,
                              warnings: list) -> Optional[dict]:
    """Die Einstufung der gesondert versorgten Wohnungen -- oder ``None``.

    § 5 Abs. 1 S. 2 CO2KostAufG: Hat die Wohnung ihre eigene Therme und
    kauft der Vermieter den Brennstoff (Heizrechnung direkt an der Wohnung,
    ``ist_direkte_heizrechnung``), wird sie nach ihrem eigenen Ausstoss
    eingestuft; mehrere solche vermietete Wohnungen werden zusammengezaehlt
    (Emission und Wohnflaeche). In den Pool kommt jede aktive Wohnung mit
    direkter Heizrechnung, die im vereinbarten Zeitraum mindestens einen Tag
    vermietet war -- ohne Eigennutzung und ohne „eigenen Energievertrag“
    (``selbstversorger``). Eine Wohnung mit eigenem Energievertrag und
    trotzdem einer Heizrechnung bekommt den Hinweis W-CO2-EIGENER-VERTRAG.

    Gerechnet wird nur, wenn die Wohnung dieses Mieters selbst im Pool ist
    und ihre eigene direkte Heizrechnung im Umfang der Abrechnung liegt
    (``_eigene_heizung_im_umfang``, Auswahl der Kostenarten); der
    Anlagenweg (``_co2_einstufung``) bleibt davon unberuehrt. Die
    Einstufung liest alle Rechnungen des Zeitraums, Kosten und Quellen der
    eigenen Wohnung im Ausweis nur die im Umfang (``im_umfang``).

    § 5 Abs. 1 S. 5: die Emission jeder Wohnung wird vom Lieferzeitraum
    ihrer Rechnungen auf den Abrechnungszeitraum umgerechnet, bevor der
    Wert je m² gebildet und nach S. 3 gerundet wird. Fehlt an einer
    Rechnung des Pools eine Angabe, steht E-CO2-AUSWEIS-FEHLT in den
    Warnungen und es gibt keine Einstufung (alles oder nichts, D-54).
    """
    if not _eigene_heizung_im_umfang(vorgang):
        return None
    von, bis = vorgang.abrechnungszeitraum or (vorgang.beginn, vorgang.ende)
    bis_grenze = grenze(bis)
    alle = (vorgang.rechnungen_des_zeitraums
            if vorgang.rechnungen_des_zeitraums is not None
            else vorgang.rechnungen)
    je_wohnung: dict = {}
    for r in alle:
        if not (ist_direkte_heizrechnung(r) and r.beginn < bis_grenze
                and r.ende_grenze > von):
            continue
        # Das Profil gehoert diesem Mieter: es nimmt nur seine eigene Wohnung
        # heraus (Verzicht des Vermieters), nicht die Nachbarn aus dem Pool.
        if (r.wohnung_id == vorgang.wohnung.id
                and abrechnungsart_von(vorgang.profile, r.kategorie) == 'ignoriert'):
            continue
        je_wohnung.setdefault(r.wohnung_id, []).append(r)
    if vorgang.wohnung.id not in je_wohnung:
        return None

    pool = []
    for w in vorgang.wohnungen:
        rechnungen = je_wohnung.get(w.id)
        if not rechnungen or not w.ist_aktiv or w.eigennutzung:
            continue
        if w.selbstversorger:
            warnings.append(co2.HINWEIS_EIGENER_VERTRAG.format(
                wohnung=w.name,
                rechnungen=', '.join(r.nummer or f'#{r.id}' for r in rechnungen)))
            continue
        if not _vermietet_im_zeitraum(vorgang, w.id, von, bis_grenze):
            continue
        pool.append((w, rechnungen))
    if vorgang.wohnung.id not in {w.id for w, _ in pool}:
        return None

    fehlend = [r for _, rs in pool for r in rs
               if r.co2_kosten is None or r.co2_emission_kg is None]
    if fehlend:
        warnings.append(co2.HINWEIS_AUSWEIS_FEHLT_DIREKT.format(
            rechnungen=', '.join(r.nummer or f'#{r.id}' for r in fehlend)))
        return None

    flaeche = sum((w.qm or 0) for w, _ in pool)
    if flaeche <= 0:
        return None
    abrechnungstage = tage(von, bis_grenze)
    emission = NULL
    for _, rs in pool:
        # Der Lieferzeitraum ist, was die Rechnungen mit Emission abdecken
        # (Vereinigung, kein Tag doppelt). Eine Wartungsrechnung mit 0 kg
        # liefert keinen Brennstoff und verlaengert ihn nicht.
        liefernd = [r for r in rs if dec(r.co2_emission_kg) > 0]
        if not liefernd:
            continue
        emission += co2.auf_abrechnungszeitraum(
            sum((dec(r.co2_emission_kg) for r in liefernd), NULL),
            _abgedeckte_tage(liefernd), abrechnungstage)
    # Die CO2-Kosten nur der eigenen Wohnung: Fuer die Einstufung zaehlen
    # Emission und Flaeche des Pools, die Euro-Betraege gehoeren zu diesem
    # Mietverhaeltnis. Die Summe des Pools liesse den Mieter die Kosten der
    # Nachbarwohnung ausrechnen (Datenschutz) und passte nicht zu „davon X
    # auf dieses Mietverhaeltnis“. Gerechnet wird damit nichts.
    eigene, uebrige = _co2_quellen_im_mietfenster(
        vorgang, [r for w, rs in pool if w.id == vorgang.wohnung.id for r in rs])
    # Kosten und Quellen nur aus Rechnungen im Umfang (Auswahl der
    # Kostenarten): eine nicht gewaehlte eigene Heiz-Kostenart legt diese
    # Abrechnung nicht um. Fuer die Einstufung zaehlt sie oben weiter mit.
    eigene = [r for r in eigene if im_umfang(vorgang, r)]
    kosten = sum((dec(r.co2_kosten) for r in eigene), NULL)
    wert = emission / dec(flaeche)
    # § 5 Abs. 1 S. 4: ein vereinbarter Zeitraum unter einem Jahr kuerzt die
    # Tabelle; ein volles Jahr (auch 366 Tage) bleibt bei der Jahrestabelle.
    stufe = co2.stufe_fuer(wert, min(abrechnungstage, co2.JAHR))
    mieter_prozent, vermieter_prozent = co2.anteile(stufe)
    return {
        'stufe': stufe,
        'mieter_prozent': mieter_prozent,
        'vermieter_prozent': vermieter_prozent,
        'emission_kg': float(co2.runde_wert(emission)),
        'kg_pro_qm': float(co2.runde_wert(wert)),
        'kosten': runde(kosten),
        'gesondert_versorgt': True,
        # Fuer den Pool nur Summen von Emission und Flaeche: die Rechnungen
        # und CO2-Kosten fremder Wohnungen gehoeren nicht in das Blatt
        # dieses Mieters (Datenschutz).
        'wohnungen_anzahl': len(pool),
        'flaeche_qm': float(flaeche),
        'quellen': [
            {
                'invoice_id': r.id,
                'invoice_number': r.nummer,
                'rechnungsdatum': rechnungsdatum_angabe(r.rechnungsdatum),
                'emission_kg': float(dec(r.co2_emission_kg)),
                'kosten': runde(r.co2_kosten),
            }
            for r in eigene
        ],
        'uebrige_rechnungen': uebrige,
    }


def _co2_quellen_im_mietfenster(vorgang: Vorgang, rechnungen: list) -> tuple:
    """``(eigene, uebrige)``: die Rechnungen der eigenen Wohnung im Ausweis.

    Mit Nummer, kg und Euro stehen nur die Rechnungen, die das Mietfenster
    dieses Mietverhaeltnisses (``vorgang.beginn`` bis vor
    ``vorgang.ende_grenze``) mindestens einen Tag beruehren. Bei einem Mieterwechsel gehoert der Rest
    in die Zeit des anderen Mietverhaeltnisses: er zaehlt fuer die
    Einstufung mit, steht aber nur als Summe da (Anzahl und kg, ohne Nummer
    und ohne Euro), wie die Nachbarwohnungen im Pool (Datenschutz).
    ``uebrige`` ist ``None``, wenn alle Rechnungen im Fenster liegen.
    """
    ende_grenze = vorgang.ende_grenze
    eigene, rest = [], []
    for r in rechnungen:
        if r.beginn < ende_grenze and r.ende_grenze > vorgang.beginn:
            eigene.append(r)
        else:
            rest.append(r)
    if not rest:
        return eigene, None
    return eigene, {
        'anzahl': len(rest),
        'emission_kg': float(co2.runde_wert(
            sum((dec(r.co2_emission_kg) for r in rest), NULL))),
    }


def anlagen_warmwassermenge(anlage, gesamt_qm) -> tuple:
    """``(Waermemenge, Fehlgrund)`` fuer das Warmwasser der Anlage (§ 9 Abs. 2).

    Die drei Wege in der Rangfolge des Gesetzes -- gemessen, gerechnet,
    geschaetzt --, und welcher gilt, steht an der Anlage (D-50). Fehlt die
    Angabe, ist das kein Fehler, sondern ein Grund: der Aufrufer verteilt
    dann alles als Heizkosten und weist darauf hin.
    """
    if not anlage.warmwasser_weg:
        return None, heizung.OHNE_WEG

    weg = heizung.pruefe_warmwasserweg(anlage.warmwasser_weg)
    if weg == heizung.WW_ZAEHLER:
        if anlage.warmwasser_kwh is None:
            return None, heizung.OHNE_WERTE
        return dec(anlage.warmwasser_kwh), None

    if weg == heizung.WW_FORMEL:
        if (anlage.warmwasser_volumen_m3 is None
                or anlage.warmwasser_temperatur_c is None):
            return None, heizung.OHNE_WERTE
        return heizung.warmwassermenge_formel(
            anlage.warmwasser_volumen_m3,
            anlage.warmwasser_temperatur_c), None

    # Die Ersatzformel rechnet mit der Wohnflaeche **an dieser Anlage**, nicht
    # mit der des Hauses -- derselbe Nenner wie beim Grundkostenanteil.
    if not gesamt_qm:
        return None, heizung.OHNE_WERTE
    return heizung.warmwassermenge_ersatz(gesamt_qm), None


def anlagen_warmwasseranteil(anlage, gesamt_qm) -> tuple:
    """``(Anteil zwischen 0 und 1, Fehlgrund)`` -- § 9 Abs. 1 HeizkostenV.

    Wie viel der Masse auf das Warmwasser entfaellt. Eine reine Heizung gibt
    nichts ab, eine reine Warmwasseranlage alles; nur die verbundene Anlage
    wird gerechnet.

    Ein Fehlgrund heisst: es bleibt bei einer Zeile, und der Vermieter
    erfaehrt, was fehlt. Auch widersprechende Angaben brechen die Abrechnung
    nicht ab, sondern werden zum Grund -- dieselbe Linie wie bei der
    unvollstaendigen Erfassung (D-48). Eine Abrechnung, die der Mieter nicht
    gegen sich gelten lassen muss, ist immer noch besser als gar keine, und
    der Weg zurueck ist derselbe: die Angabe nachtragen.
    """
    if anlage.versorgt == heizung.WARMWASSER:
        return dec(1), None
    if anlage.versorgt != heizung.VERBUNDEN:
        return dec(0), None

    try:
        menge, grund = anlagen_warmwassermenge(anlage, gesamt_qm)
        if grund:
            return dec(0), grund
        if anlage.brennstoff_menge is None or dec(anlage.brennstoff_menge) <= 0:
            return dec(0), heizung.OHNE_GESAMTMENGE
        # Steht der Gesamtverbrauch in Litern oder Kubikmetern Brennstoff,
        # muss die Waermemenge erst in dieselbe Einheit -- sonst nicht.
        if anlage.heizwert_kwh is not None:
            menge = heizung.brennstoffanteil(menge, anlage.heizwert_kwh)
        return heizung.warmwasseranteil(menge, anlage.brennstoff_menge), None
    except heizung.HeizungsFehler as fehler:
        return dec(0), str(fehler)


def rechnungen_genannt(stille: Sequence[dict]) -> str:
    """„Rechnung vom A bis B (Nummer X)“, bei mehreren „Rechnungen vom … und vom …“."""
    teile = [
        'vom ' + s['period'].replace(' - ', ' bis ')
        + (f" (Nummer {s['invoice_number']})" if s['invoice_number'] else '')
        for s in stille]
    if len(teile) == 1:
        return f'Rechnung {teile[0]}'
    return f"Rechnungen {', '.join(teile[:-1])} und {teile[-1]}"


def _verteilzeile(vorgang: Vorgang, anlage, rechnungen: Sequence[Rechnung],
                  vermieter_positionen: list, *, zweck: str, ww_anteil,
                  wohnungen: list, ids: set, gesamt_qm,
                  zaehler: dict, trennungsgrund,
                  co2_aufteilung: Optional[dict] = None,
                  lohn_35a: Optional[dict] = None) -> Optional[dict]:
    """Eine Abrechnungszeile fuer **einen Zweck** einer Anlage, oder ``None``.

    ``None`` heisst: keine der Rechnungen faellt in den Abrechnungszeitraum.

    ``zweck`` ist ``heizung.HEIZUNG`` oder ``heizung.WARMWASSER``, ``ww_anteil``
    der Bruch aus ``anlagen_warmwasseranteil``. Getrennt wird je Rechnung und
    genau einmal: ``trenne_verbundene`` gibt beide Teile zurueck, und diese
    Zeile nimmt sich ihren. Zweimal zu multiplizieren waere derselbe Fehler
    wie zweimal zu runden -- die Teile ergaeben zusammen nicht mehr die Masse.

    Gerechnet wird je Rechnung und erst danach summiert. Das ist kein
    Widerspruch dazu, dass § 7 Abs. 1 die **Masse** teilt: der Satz ist ein
    fester Anteil, die Teilung also linear, und alle Rechnungen einer Anlage
    tragen denselben Satz -- er haengt an der Anlage. Je Rechnung zu rechnen
    ist noetig, weil die Rechnungen verschiedene Zeitraeume haben und der
    Grundkostenanteil zeitanteilig faellt.

    Der **Verbrauchsanteil** faellt dagegen nicht zeitanteilig: die
    Zeitanteiligkeit steckt schon in der gemessenen Menge. Wer im halben Jahr
    auszieht, hat in diesem halben Jahr eine bestimmte Menge verbraucht, und
    genau die zaehlt -- dieselbe Ueberlegung wie beim Personenschluessel
    (R-NUM-04) und beim Eigenverbrauch am Zaehler.
    """
    # Je Wohnung eine Liste: mehrere Zaehler eines Zwecks zaehlen zusammen,
    # beim Mieter wie im Nenner. Der erste gibt die Einheit an.
    eigene = list(zaehler.get(vorgang.wohnung.id) or ())
    eigener_zaehler = eigene[0] if eigene else None
    alle_zaehler = [z for liste in zaehler.values() for z in liste]

    # Erfasst ist der Verbrauch nur, wenn ihn **jede** Wohnung der Anlage
    # erfasst. Fehlt auch nur ein Zaehler, laesst sich kein Nenner bilden,
    # der die Wahrheit sagt: der Anteil der uebrigen waere zu hoch.
    ohne_zaehler = [w.name for w in wohnungen if w.id not in zaehler]

    # Phase 55: alle Zaehler eines Nenners muessen dieselbe Masse zeigen.
    # Seit die Einheit am Zaehler steht, kann ein Nenner gemischt sein --
    # beim Umbau etwa, wenn eine Wohnung schon den Waermemengenzaehler hat
    # und die andere noch den Wasserzaehler. Die Summe waere eine Zahl ohne
    # Bedeutung, und der Anteil daran verschiebt Geld zwischen den Mietern.
    # Behandelt wird das wie ein fehlender Zaehler: nach Flaeche, mit Grund.
    masse_im_nenner = sorted({zaehler_einheit(z) for z in alle_zaehler})
    gemischte_masse = masse_im_nenner if len(masse_im_nenner) > 1 else []

    # Derselbe Satz fuer beide Zwecke: § 8 Abs. 1 verweist fuer die
    # Warmwasserkosten auf denselben Rahmen wie § 7 Abs. 1. Ein zweiter Satz
    # waere ein zweites Feld -- und eine Angabe, die kaum jemand pflegt.
    satz = heizung.pruefe_anteil(
        anlage.verbrauchsanteil_prozent, anlage.sonderfall_70)
    eigener = eigener_zaehler is not None
    # Die Einheit kommt vom eigenen Zaehler, wenn es einen gibt -- sie ist
    # die Angabe, die der Mieter in seiner Zeile liest (Phase 55). Ohne
    # eigenen Zaehler bleibt der Katalog die Quelle; dann steht in der Zeile
    # ohnehin kein gemessener Verbrauch.
    einheit = (
        zaehler_einheit(eigener_zaehler) if eigener
        else einheit_fuer(
            'Warmwasser' if zweck == heizung.WARMWASSER else 'Waerme',
            betrkv.NR_WARMWASSER if zweck == heizung.WARMWASSER
            else betrkv.NR_HEIZUNG))

    verbrauchsanteil = NULL
    flaechenanteil = NULL
    # Die CO2-Kosten des Mieters und was beim Vermieter bleibt (NK-053,
    # D-54). Ohne Einstufung des Gebäudes bleiben alle vier null und
    # unberuehrt -- dann gibt es in dieser Zeile kein CO2.
    co2_verbrauchsanteil = NULL
    co2_flaechenanteil = NULL
    co2_flat = NULL
    masse = NULL
    masse_anteilig = NULL
    eigener_verbrauch = 0.0
    gesamtverbrauch = 0.0
    # Die Rechnungen ohne erfassten Verbrauch in ihrem Zeitraum und was der
    # Mieter davon nach Flaeche traegt (steckt auch in ``flaechenanteil``).
    # Solange eine andere Rechnung der Zeile erfasst ist, gilt „ganz nach
    # Wohnflaeche“ nur fuer sie und nicht fuer die Zeile (D-48).
    stille = []
    flaeche_still = NULL
    ersatz_still = []
    # § 9b (NK-051): welche Wechseldaten ohne Zwischenablesung blieben und
    # welche gelesen wurden -- fuer Ausweis und Warnung.
    ersatz_daten = []
    gelesen_gesamt = []
    belege = []
    beginn = min(r.beginn for r in rechnungen)
    ende = max(r.ende for r in rechnungen)
    ende_g = max(r.ende_grenze for r in rechnungen)

    for inv in rechnungen:
        invoice_days = tage(inv.beginn, inv.ende_grenze)
        overlap_von = max(inv.beginn, vorgang.beginn)
        overlap_bis = min(inv.ende_grenze, vorgang.ende_grenze)
        overlap_days = tage(overlap_von, overlap_bis)
        if overlap_days <= 0:
            continue

        # § 9 vor § 7: erst die Masse trennen, dann verteilen. Beide Teile
        # kommen aus einem Aufruf, damit sie zusammen die Rechnung ergeben.
        warm, heiz = heizung.trenne_verbundene(inv.betrag, ww_anteil)
        betrag = warm if zweck == heizung.WARMWASSER else heiz

        time_fraction = dec(overlap_days) / dec(invoice_days)
        # § 6 vor § 7 (NK-053, D-54): die CO2-Kosten sind keine Masse der
        # Heizkostenverordnung. § 6 Abs. 1 teilt sie nach der Stufe des
        # Gebaeudes zwischen Vermieter und Mieter, und nur der Mieteranteil
        # laeuft danach durch die § 7-Maschinerie -- mit demselben Satz,
        # denn § 6 Abs. 3 verweist auf § 7 Abs. 1 Saetze 1 bis 3. Erst
        # herausziehen, dann verteilen: bei einer verbundenen Anlage
        # zerfaellt der CO2-Teil je Zweck, und beide Zeilen nehmen sich
        # ihren -- dieselbe einmalige Trennung wie beim Rechnungsbetrag.
        # Ohne Einstufung (fehlende Angaben, R-CO2-02) bleibt alles null.
        co2_teil = NULL
        co2_mieter = NULL
        co2_vermieter = NULL
        if co2_aufteilung:
            co2_warm, co2_heiz = heizung.trenne_verbundene(
                dec(inv.co2_kosten), ww_anteil)
            co2_teil = dec(
                co2_warm if zweck == heizung.WARMWASSER else co2_heiz
            ) * time_fraction
            co2_mieter, co2_vermieter = co2.teile_aufteilung(
                co2_teil, co2_aufteilung['mieter_prozent'])
            co2_flat += co2_vermieter
            betrag -= co2_teil
        masse += betrag
        masse_anteilig += betrag * time_fraction

        summe_zaehler = sum(
            verbrauch(z, inv.beginn, inv.ende) for z in alle_zaehler)
        erfasst = (not ohne_zaehler and not gemischte_masse
                   and summe_zaehler > 0)
        # § 9b (NK-051, D-52): liegt ein Mietrand -- Einzug oder Auszug --
        # innerhalb des Rechnungszeitraums, misst nur eine **Zwischenablesung**
        # an diesem Datum die Grenze zwischen den Mietverhaeltnissen. Fehlt
        # sie, wird nicht still interpoliert: die gemessene Menge der Wohnung
        # wird zeitanteilig geteilt (Ersatzmassstab), und die Zeile sagt es.
        # Nur der als Zwischenablesung markierte Stand zaehlt -- ob eine
        # Ablesung wirklich die des Wechsels ist, kann nur der Vermieter
        # sagen; ein zufaelliger Stand in der Naehe ist kein Messwert der
        # Grenze.
        mietraende = [
            g for g in (vorgang.mieter.einzug, vorgang.mieter.auszug)
            if g and inv.beginn < g < inv.ende_grenze]
        gelesen = []
        fehlende = []
        for g in mietraende:
            # Bei mehreren Zaehlern misst die Grenze nur, wer an **jedem**
            # eine Zwischenablesung hat; fehlt sie an einem, gilt fuer die
            # Wohnung der Ersatzmassstab.
            treffer = [
                [s for s in z.staende
                 if s.art == heizung.ZWISCHENABLESUNG and s.datum == g]
                for z in eigene]
            if treffer and all(treffer):
                gelesen.extend(
                    {'datum': g.isoformat(), 'stand': float(t[0].gesamt)}
                    for t in treffer)
            else:
                fehlende.append(g)
        if fehlende:
            # Ersatzmassstab: die gemessene Menge der Wohnung, zeitanteilig
            # geteilt. Sie bleibt in der Wohnung -- nicht die interpolierten
            # Stuecke zweier Schranken verteilen die Kosten, sondern die Tage.
            eigen = (
                sum(verbrauch(z, inv.beginn, inv.ende) for z in eigene)
                * float(time_fraction)
                if eigene else 0.0
            )
            (ersatz_daten if erfasst else ersatz_still).extend(
                g.strftime('%d.%m.%Y') for g in fehlende)
        else:
            eigen = sum(
                (verbrauch_in(z, overlap_von, overlap_bis)['consumption']
                 for z in eigene), 0.0)
        gelesen_gesamt.extend(gelesen)
        gesamtverbrauch += summe_zaehler
        eigener_verbrauch += eigen

        if not erfasst:
            # Kein erfasster Verbrauch heisst nicht: keine Verteilung. Die
            # Kosten sind angefallen und muessen getragen werden. Sie gehen
            # dann ganz nach Flaeche -- mit einer Warnung, denn dem Mieter
            # steht dafuer das Kuerzungsrecht des § 12 zu (NK-052).
            verbrauchsteil, grundteil = NULL, betrag
            # Und die CO2-Masse ebenso (D-54): dieselbe Degradation, auf
            # der anderen Masse.
            co2_verbrauchsteil, co2_grundteil = NULL, co2_mieter
        else:
            verbrauchsteil, grundteil = heizung.teile_masse(betrag, satz)
            co2_verbrauchsteil, co2_grundteil = heizung.teile_masse(
                co2_mieter, satz)

        nach_verbrauch = heizung.nach_verbrauch(
            verbrauchsteil, eigen, summe_zaehler)
        grundteil_anteilig = grundteil * time_fraction
        nach_flaeche = heizung.nach_flaeche(
            grundteil_anteilig, vorgang.wohnung.qm or 0, gesamt_qm)
        verbrauchsanteil += nach_verbrauch
        flaechenanteil += nach_flaeche
        period = (f"{inv.beginn.strftime('%d.%m.%Y')} - "
                  f"{inv.ende.strftime('%d.%m.%Y')}")
        if not erfasst:
            flaeche_still += nach_flaeche
            stille.append({
                'invoice_id': inv.id,
                'invoice_number': inv.nummer,
                'period': period,
                # Abgelesen und nichts gezaehlt ist etwas anderes als nicht
                # abgelesen: nur dort fehlt die Erfassung (§ 12 Abs. 1).
                'abgelesen': all(
                    tage_ohne_stand(z, inv.beginn, inv.ende_grenze) == 0
                    and verbrauch(z, inv.beginn, inv.ende) == 0
                    for z in alle_zaehler),
            })
        # § 35a (R-35A-01): der Lohn wird getrennt wie der Betrag und folgt
        # dem Anteil des Mieters an der Masse ohne CO2 -- Lohn ist nie CO2.
        if inv.lohnanteil is not None and lohn_35a is not None:
            lohn_warm, lohn_heiz = heizung.trenne_verbundene(
                inv.lohnanteil, ww_anteil)
            schluessel = (f"{heizung.ZEILENTITEL[zweck]} ({anlage.name})",
                          inv.art_35a)
            lohn_35a[schluessel] = lohn_35a.get(schluessel, NULL) + lohnausweis.mieteranteil(
                lohn_warm if zweck == heizung.WARMWASSER else lohn_heiz,
                nach_verbrauch + nach_flaeche, betrag)
        co2_verbrauchsanteil += heizung.nach_verbrauch(
            co2_verbrauchsteil, eigen, summe_zaehler)
        co2_flaechenanteil += heizung.nach_flaeche(
            co2_grundteil * time_fraction, vorgang.wohnung.qm or 0, gesamt_qm)

        # Was vom Grundteil beim Vermieter bleibt (R-NUM-05). Der Nenner ist
        # hier nicht das ganze Haus, sondern die Flaeche an dieser Anlage --
        # deshalb ``nur``. Der Verbrauchsteil braucht keine qm-Position:
        # die leerstehende Wohnung hat einen Waermezaehler, ihr Verbrauch
        # steht im Nenner, ihr Anteil bleibt also schon von selbst beim
        # Vermieter. Ausgewiesen wird er unten als verbrauchsabhaengige
        # Vermieterposition (NK-051).
        anteil = _vermieteranteil(
            vorgang, f"{heizung.ZEILENTITEL[zweck]} ({anlage.name})", inv,
            grundteil_anteilig, gesamt_qm, overlap_von, overlap_bis, nur=ids)
        if anteil:
            vermieter_positionen.append(anteil)

        # Und der Verbrauchsteil: was leer steht oder eigengenutzt wird,
        # verbraucht dennoch Waerme von dieser Anlage. Sein Anteil bleibt
        # beim Vermieter -- ausgewiesen, nicht zwischen den Zeilen
        # verschwunden (D-47, R-NUM-05).
        if erfasst:
            anteil = _vermieterverbrauchsanteil(
                vorgang, f"{heizung.ZEILENTITEL[zweck]} ({anlage.name})", inv,
                verbrauchsteil, summe_zaehler, zaehler, einheit, ids,
                fenster=(overlap_von, overlap_bis))  # F-133: nur dieser Zeitraum
            if anteil:
                vermieter_positionen.append(anteil)

        # Und dasselbe fuer die CO2-Masse (D-54): Leerstand und Eigennutzung
        # tragen auch am Mieteranteil der CO2-Kosten -- nach denselben
        # Regeln und denselben Messwerten wie oben, nur an der anderen
        # Masse. Die Zuordnungslogik ist dieselbe Funktion; nur der Betrag,
        # den sie verteilt, ist der CO2-Teil.
        co2_rest = _vermieteranteil(
            vorgang, f"CO2-Kosten ({anlage.name})", inv,
            co2_grundteil * time_fraction, gesamt_qm,
            overlap_von, overlap_bis, nur=ids)
        if co2_rest:
            vermieter_positionen.append(co2_rest)
        if erfasst:
            co2_rest = _vermieterverbrauchsanteil(
                vorgang, f"CO2-Kosten ({anlage.name})", inv,
                co2_verbrauchsteil, summe_zaehler, zaehler, einheit, ids,
                fenster=(overlap_von, overlap_bis))
            if co2_rest:
                vermieter_positionen.append(co2_rest)

        belege.append({
            'invoice_id': inv.id,
            'invoice_number': inv.nummer,
            'rechnungsdatum': rechnungsdatum_angabe(inv.rechnungsdatum),
            'kostenart': inv.heizkostenart,
            'kostenart_text': heizung.bezeichnung(inv.heizkostenart)
                              if inv.heizkostenart else None,
            'provider_name': inv.versorger_name or None,  # NK-246: nichts erfinden
            'period': period,
            # R-DOC-01 Punkt 8: der Verweis auf den Beleg -- Name und Seiten
            # wie bei den uebrigen Zeilen (beleg_angabe haengt ", Seiten N"
            # an), damit die Belegliste je Rechnung dasselbe zeigen kann.
            'doc_name': beleg_angabe(inv.beleg)[0] or None,
            'doc_path': beleg_angabe(inv.beleg)[1],
            # ``amount`` ist der Teil der Rechnung, der auf diesen Zweck
            # entfaellt; bei einer getrennten Anlage steht der volle Betrag
            # daneben, sonst sind beide gleich.
            'amount': runde(betrag),
            'rechnungsbetrag': inv.betrag,
            'prorated_amount': runde(betrag * time_fraction),
            # Mit erfasstem Verbrauch ist ``prorated_amount`` nur der Tagesanteil
            # der Rechnung -- angesetzt wird aber der Verbrauch am Zaehler (am
            # Stichtag nach Gradtagen geschaetzt). Die Belegliste darf den
            # Tagesbetrag dann nicht als angesetzt ausweisen.
            'nach_verbrauch': erfasst,
            'grundteil': runde(grundteil * time_fraction),
            'verbrauchsteil': runde(verbrauchsteil),
            # § 6 CO2KostAufG (NK-053): der Teil der Rechnung, der vor der
            # Verteilung herausgenommen wurde, und wie er sich teilte.
            'co2_kosten': runde(co2_teil),
            'co2_mieteranteil': runde(co2_mieter),
            'co2_vermieteranteil': runde(co2_vermieter),
            # § 9b: an welchen Wechseldaten dieser Rechnung der Ersatzmassstab
            # galt (NK-051). Ohne solchen Wechsel: None.
            'ersatzmassstab': (
                sorted({g.strftime('%d.%m.%Y') for g in fehlende})
                if fehlende else None),
        })

    if not belege:
        return None

    nichts_erfasst = len(stille) == len(belege)
    if nichts_erfasst:
        # Keine Rechnung ist erfasst: die ganze Zeile geht nach Flaeche, und
        # der Grund steht an der Zeile, nicht an einzelnen Rechnungen.
        ersatz_daten = ersatz_still
        stille = []

    fehlgrund = None
    if ohne_zaehler:
        fehlgrund = heizung.OHNE_ZAEHLER.format(
            zaehler=heizung.ZAEHLERART[zweck],
            wohnungen=', '.join(ohne_zaehler))
    elif gemischte_masse:
        fehlgrund = heizung.GEMISCHTE_MASSE.format(
            masse=' und '.join(gemischte_masse))
    elif nichts_erfasst:
        fehlgrund = heizung.OHNE_STAENDE

    tenant_cost = verbrauchsanteil + flaechenanteil
    co2_anteil = co2_verbrauchsanteil + co2_flaechenanteil
    if co2_aufteilung:
        tenant_cost += co2_anteil
    einzeln = rechnungen[0] if len(rechnungen) == 1 else None

    if co2_aufteilung and co2_flat:
        # Der flache Vermieteranteil des § 6: er folgt keiner der beiden
        # Verteilmassen, sondern gehoert dem Vermieter von vornherein. Ein
        # Positionsposten je Zeile, damit das Blatt sagt, wohin er ging
        # (R-NUM-05) -- und damit der Ausweis des § 7 seine Eurosumme hat.
        vermieter_positionen.append({
            'category': f"CO2-Kosten ({anlage.name})",
            'invoice_id': einzeln.id if einzeln else None,
            'invoice_number': einzeln.nummer if einzeln else None,
            'rechnungsdatum': (
                rechnungsdatum_angabe(einzeln.rechnungsdatum)
                if einzeln else None),
            'period': (
                f"{beginn.strftime('%d.%m.%Y')} - "
                f"{ende.strftime('%d.%m.%Y')}"),
            'prorated_amount': runde(co2_flat),
            'amount': runde(co2_flat),
            # Die Bilanzschluessel jeder Vermieterposition (R-NUM-05): der
            # flache Anteil traegt zu keiner der beiden Ruicken.
            'leerstand_amount': NULL,
            'eigennutzung_amount': NULL,
            'description': (
                f"Vermieteranteil an den CO2-Kosten nach § 6 CO2KostAufG "
                f"(Stufe {co2_aufteilung['stufe']}: "
                f"{co2_aufteilung['vermieter_prozent']} % Vermieter, "
                f"{co2_aufteilung['mieter_prozent']} % Mieter)"),
        })
    doc_name, doc_path = beleg_angabe(einzeln.beleg) if einzeln else (None, None)

    titel = heizung.ZEILENTITEL[zweck]
    vorschrift = heizung.VORSCHRIFT[zweck]

    if fehlgrund:
        beschreibung = (
            f"{titel} nach {vorschrift}, ganz nach Wohnfläche "
            f"(kein erfasster Verbrauch)"
        )
        unterposten = [{
            'type': 'heizung_flaeche',
            'description': (
                f"Grundkosten 100 % nach Wohnfläche "
                f"({zahl_text(vorgang.wohnung.qm or 0)} von {zahl_text(gesamt_qm)} m²)"
            ),
            'cost': runde(flaechenanteil),
        }]
    else:
        beschreibung = (
            f"{titel} nach {vorschrift}: {satz} % nach erfasstem "
            f"Verbrauch, {heizung.flaechenanteil(satz)} % nach Wohnfläche"
        )
        if stille:
            beschreibung += (
                f"; {len(stille)} {'Rechnung' if len(stille) == 1 else 'Rechnungen'} "
                "ohne erfassten Verbrauch ganz nach Wohnfläche")
        # § 9b (NK-051): blieben Wechseldaten ohne Zwischenablesung, sagt die
        # Zeile es -- der Ersatzmassstab ist kein stiller.
        if ersatz_daten:
            beschreibung += (
                ". Keine Zwischenablesung am "
                f"{', '.join(sorted(set(ersatz_daten)))}: die Verbrauchskosten "
                "wurden zeitanteilig verteilt (Ersatzmaßstab nach § 9b "
                "HeizkostenV)."
            )
        unterposten = [
            {
                'type': 'heizung_verbrauch',
                'description': (
                    f"Verbrauchskosten {satz} % "
                    f"({menge_text(eigener_verbrauch)} von {menge_text(gesamtverbrauch)} {einheit})"
                ),
                'cost': runde(verbrauchsanteil),
            },
            {
                'type': 'heizung_flaeche',
                'description': (
                    f"Grundkosten {heizung.flaechenanteil(satz)} % nach Wohnfläche "
                    f"({zahl_text(vorgang.wohnung.qm or 0)} von {zahl_text(gesamt_qm)} m²)"
                ),
                'cost': runde(flaechenanteil - flaeche_still),
            },
        ]
        if stille:
            # Eigener Posten: „Grundkosten 30 %“ darf nicht ueber einem Betrag
            # stehen, in dem Rechnungen zu 100 % nach Flaeche stecken.
            unterposten.append({
                'type': 'heizung_ohne_verbrauch',
                'description': (
                    f"{rechnungen_genannt(stille)} ohne erfassten Verbrauch: "
                    f"100 % nach Wohnfläche "
                    f"({zahl_text(vorgang.wohnung.qm or 0)} von {zahl_text(gesamt_qm)} m²)"
                ),
                'cost': runde(flaeche_still),
            })

    if co2_aufteilung:
        unterposten.append({
            'type': 'heizung_co2',
            'description': (
                f"davon CO2-Kosten (Stufe {co2_aufteilung['stufe']}: "
                f"{co2_aufteilung['mieter_prozent']} % Mieteranteil, "
                f"{co2_aufteilung['vermieter_prozent']} % Vermieteranteil)"),
            'cost': runde(co2_anteil),
        })

    # Restcent-Regel R1 (R-NUM-02), wie bei jeder anderen Zeile: die
    # Unterposten muessen sich zum Zeilenbetrag addieren.
    # Vorher der eigene CO2-Anteil (§ 6 CO2KostAufG, NK-053, D-54) als
    # eigener Unterposten -- er rechnet nach einem anderen Gesetz als die
    # Zeile ueber ihm, und der Mieter sieht das.
    unterposten = [
        dict(posten, cost=betrag)
        for posten, betrag in zip(
            unterposten,
            restcent_auf_letzte([p['cost'] for p in unterposten], tenant_cost),
        )
    ]

    getrennt = anlage.versorgt == heizung.VERBUNDEN and not trennungsgrund
    return {
        'category': f"{titel} ({anlage.name})",
        'invoice_id': einzeln.id if einzeln else None,
        'invoice_number': einzeln.nummer if einzeln else None,
        'rechnungsdatum': (
            rechnungsdatum_angabe(einzeln.rechnungsdatum)
            if einzeln else None),
        'provider_id': einzeln.versorger_id if einzeln else None,
        'provider_name': (
            einzeln.versorger_name or None if einzeln
            else f"{len(belege)} Rechnungen"
        ),
        'period': f"{beginn.strftime('%d.%m.%Y')} - {ende.strftime('%d.%m.%Y')}",
        'total_amount': runde(masse),
        'prorated_amount': runde(masse_anteilig),
        'billing_type': 'heizkosten',
        'description': beschreibung,
        'tenant_cost': runde(tenant_cost),
        'overlap_days': tage(max(beginn, vorgang.beginn),
                             min(ende_g, vorgang.ende_grenze)),
        'invoice_days': tage(beginn, ende_g),
        'invoice_total_amount': runde(masse),
        'doc_name': doc_name,
        'doc_path': doc_path,
        'sub_items': unterposten,
        'meter_details': None,
        # R-DOC-01 Punkt 6/7: der Weg vom Rechnungsbetrag zur Masse steht
        # als Satz an der Zeile -- bei unterjaehrigem Zeitraum mit Tagen
        # und Zwischenergebnis. Die Teilposten darunter sagen dann, wie
        # sich die Masse auf Grund- und Verbrauchsteil teilt.
        'rechenweg': rechenweg_rechnungsbetrag(
            masse,
            tage(max(beginn, vorgang.beginn), min(ende_g, vorgang.ende_grenze)),
            tage(beginn, ende_g),
            masse_anteilig,
        ),
        # Alles, was das Blatt zur Begruendung braucht (R-DOC-01): die Anlage,
        # der Satz und woher er kommt, die Zaehlerstaende und die einzelnen
        # Rechnungen, die zur Masse zusammengelegt wurden.
        'heizung_details': {
            'anlage_id': anlage.id,
            'anlage': anlage.name,
            'versorgt': anlage.versorgt,
            'zweck': zweck,
            # Nr. 4 fuer die Waerme, Nr. 5 fuer das Warmwasser -- aber Nr. 6,
            # solange eine verbundene Anlage ungetrennt bleibt. Die Nummer
            # sagt dem Mieter, welche Betriebskosten er vor sich hat.
            'betrkv_nr': heizung.betrkv_nr(
                anlage.versorgt if trennungsgrund else zweck),
            'verbrauchsanteil_prozent': satz,
            'flaechenanteil_prozent': heizung.flaechenanteil(satz),
            'sonderfall_70': bool(anlage.sonderfall_70),
            'erfasst': fehlgrund is None,
            'fehlgrund': fehlgrund,
            'tenant_consumption': round(eigener_verbrauch, 1),
            'total_consumption': round(gesamtverbrauch, 1),
            'unit': einheit,
            'tenant_sqm': vorgang.wohnung.qm,
            'total_sqm': gesamt_qm,
            'apartments': len(wohnungen),
            # Die Trennung nach § 9, zum Ausweisen auf dem Blatt (R-HK-03):
            # welcher Weg, welcher Anteil -- und warum es nicht ging.
            'warmwasser_weg': anlage.warmwasser_weg if getrennt else None,
            'warmwasser_weg_text': (
                heizung.WW_WEG_TEXT.get(anlage.warmwasser_weg)
                if getrennt else None),
            'warmwasser_anteil_prozent': (
                (dec(ww_anteil) * 100).quantize(Decimal('0.01'))
                if getrennt else None),
            'trennungsgrund': trennungsgrund,
            # § 6 CO2KostAufG (NK-053): Stufe und Anteile des Gebaeudes,
            # der eigene Anteil in Euro, und was der Vermieter von den
            # CO2-Kosten dieser Zeile behaelt. None ohne Einstufung --
            # dann steht die blockierende Warnung im Ergebnis.
            'co2': {
                'stufe': co2_aufteilung['stufe'],
                'mieter_prozent': co2_aufteilung['mieter_prozent'],
                'vermieter_prozent': co2_aufteilung['vermieter_prozent'],
                'anteil': runde(co2_anteil),
                'vermieteranteil': runde(co2_flat),
            } if co2_aufteilung else None,
            # § 9b (NK-051, R-HK-04): die Zwischenablesungen der Mietraender
            # (Datum und Stand) und die Wechseldaten, an denen der
            # Ersatzmassstab galt. Beides None, wenn kein Nutzerwechsel
            # innerhalb des Zeitraums lag.
            'zwischenablesung': gelesen_gesamt or None,
            'ersatzmassstab': (
                {'daten': sorted(set(ersatz_daten))} if ersatz_daten else None),
            'rechnungen': belege,
            # Nur im gemischten Fall (D-48): Ein Schluessel mit leerem Wert an
            # jeder Zeile liesse jede gespeicherte Heizabrechnung in der
            # Korrekturvorschau als geaendert erscheinen.
            **({'rechnungen_ohne_verbrauch': stille} if stille else {}),
        },
    }


def _anlagenzeilen(vorgang: Vorgang, anlage, rechnungen: Sequence[Rechnung],
                   mehrere: bool, vermieter_positionen: list,
                   co2_aufteilung: Optional[dict] = None,
                   lohn_35a: Optional[dict] = None) -> list:
    """Die Zeilen einer Anlage -- eine je Zweck, hoechstens zwei.

    Eine leere Liste heisst: diese Anlage versorgt den Mieter nicht (er ist
    Selbstversorger oder wohnt im anderen Haus), oder keine ihrer Rechnungen
    faellt in den Zeitraum.

    Zwei Zeilen entstehen nur bei einer verbundenen Anlage, deren Trennung
    gelingt: dann sind es zwei Kostenarten (§ 2 Nr. 4 und Nr. 5 BetrKV) mit
    zwei Vorschriften und zwei Erfassungen, und sie gehoeren auch auf dem
    Blatt getrennt ausgewiesen. Gelingt die Trennung nicht, bleibt es bei
    einer Zeile unter Nr. 6 -- mit Hinweis.

    Eine **reine Warmwasseranlage** faellt hier nebenbei auf ihre Fuesse: sie
    bekommt den Anteil 1 und damit die Zeile nach § 8. Bis NK-050 wurde sie
    wie eine Heizung behandelt.
    """
    wohnungen = anlagen_wohnungen(vorgang, anlage, mehrere)
    ids = {w.id for w in wohnungen}
    if vorgang.wohnung.id not in ids:
        return []

    gesamt_qm = sum(w.qm or 0 for w in wohnungen)
    ww_anteil, trennungsgrund = anlagen_warmwasseranteil(anlage, gesamt_qm)

    zeilen = []
    # § 7 vor § 8 -- die Reihenfolge des Gesetzes und die der Nummern 4 und 5.
    for zweck, teil in ((heizung.HEIZUNG, dec(1) - ww_anteil),
                        (heizung.WARMWASSER, ww_anteil)):
        if teil <= 0:
            continue
        zaehler = anlagen_zweckzaehler(vorgang, anlage.id, zweck, ids)
        zeile = _verteilzeile(
            vorgang, anlage, rechnungen, vermieter_positionen,
            zweck=zweck, ww_anteil=ww_anteil, wohnungen=wohnungen, ids=ids,
            gesamt_qm=gesamt_qm, zaehler=zaehler,
            trennungsgrund=trennungsgrund,
            co2_aufteilung=co2_aufteilung, lohn_35a=lohn_35a)
        if zeile is not None:
            zeilen.append(zeile)
    return zeilen


#: § 9a Abs. 2 HeizkostenV: „überschreitet“ die betroffene Fläche 25 %, ist
#: nur nach Fläche zu verteilen. Strikt größer, verglichen ungerundet.
SCHAETZQUOTE_GRENZE = Decimal(25)


def _erfassung(z: Zaehler, angabe: dict, von: date, bis_grenze: date) -> tuple:
    """``(gemessen, abgedeckte Tage oder None)`` eines Zaehlers fuer ``schaetzquoten``."""
    if angabe['status'] == 'no_data':
        return False, None
    erste = date.fromisoformat(angabe['r_start']['date'])
    letzte = date.fromisoformat(angabe['r_end']['date'])
    mess_von, mess_bis = max(von, erste), min(bis_grenze, letzte)
    abgedeckt = max(0, (mess_bis - mess_von).days)
    if ist_heizwaermezaehler(z):
        # Gemessen wie hochgerechnet wird: nach Gradtagen (D-115).
        return (heizung.gradtage(mess_von, mess_bis) * 2
                >= heizung.gradtage(von, bis_grenze)), abgedeckt
    return abgedeckt * 2 >= angabe['target_days'], abgedeckt


def schaetzquoten(vorgang: Vorgang, anlage_ids, von: date, bis: date) -> list:
    """Je Anlage und Zweck der Flächenanteil ohne ordnungsgemäße Erfassung.

    Nur eine Auskunft für den Prüfstand (§ 9a HeizkostenV), gerechnet wird
    damit nichts. Sie nimmt dieselben Wohnungen (``anlagen_wohnungen``) und
    dieselben Zähler (``anlagen_zweckzaehler``, Zählerwechsel schon verkettet)
    wie ``_anlagenzeilen`` -- sonst stünde in der Warnung ein anderer Nenner
    als auf dem Blatt. ``anlage_ids`` sind die Anlagen mit Rechnungen im
    Jahr; ihre Zahl entscheidet wie im Kern, ob die Zähler die Zuordnung
    tragen. ``bis`` ist der letzte Tag.

    Nicht erfasst ist eine Wohnung, wenn ihr Zähler weniger als zwei Stände
    hat (die Abrechnung setzt dann 0 an) oder seine Ablesungen weniger als
    die Hälfte des Zeitraums abdecken. Ein Randversatz, den der Kern nach
    Gradtagen umrechnet, ist eine ordnungsgemäße Erfassung; liegt aber mehr
    als die Hälfte außerhalb jeder Ablesung, ist die Zahl überwiegend
    hochgerechnet und keine Messung mehr. Die Hälfte ist eine Wertung, die
    Verordnung nennt keine Grenze. Gemessen wird sie so, wie der Kern
    hochrechnet: beim Heizwärmezähler nach Gradtagen, sonst nach Tagen.
    Hat eine Wohnung mehrere Zähler eines Zwecks, ist sie erfasst, wenn es
    jeder ihrer Zähler ist; genannt wird der erste, der es nicht ist.

    Fehlt einer Wohnung der Zähler, sind die Einheiten gemischt oder ist gar
    nichts gemessen, steht hier nichts: dann verteilt der Kern die ganze
    Masse schon nach Fläche und warnt selbst.
    """
    bis_grenze = grenze(bis)
    mehrere = len(anlage_ids) > 1
    quoten = []
    for anlage in vorgang.heizungsanlagen:
        if anlage.id not in anlage_ids:
            continue
        wohnungen = anlagen_wohnungen(vorgang, anlage, mehrere)
        ids = {w.id for w in wohnungen}
        gesamt_qm = sum((dec(w.qm or 0) for w in wohnungen), NULL)
        if gesamt_qm <= 0:
            continue
        ww_anteil, _ = anlagen_warmwasseranteil(anlage, gesamt_qm)
        for zweck, teil in ((heizung.HEIZUNG, dec(1) - ww_anteil),
                            (heizung.WARMWASSER, ww_anteil)):
            if teil <= 0:
                continue
            zaehler = anlagen_zweckzaehler(vorgang, anlage.id, zweck, ids)
            if (any(w.id not in zaehler for w in wohnungen)
                    or len({zaehler_einheit(z) for liste in zaehler.values()
                            for z in liste}) > 1):
                continue
            angaben = {z.id: verbrauch_in(z, von, bis_grenze)
                       for w in wohnungen for z in zaehler[w.id]}
            if sum(a['consumption'] for a in angaben.values()) <= 0:
                continue
            betroffen = []
            for w in wohnungen:
                # Hat die Wohnung mehrere Zaehler, ist sie erfasst, wenn es
                # jeder ist: der Verbrauch eines nicht erfassten fehlt in ihr.
                ungemessen = [
                    (z, abgedeckt) for z in zaehler[w.id]
                    for gemessen, abgedeckt in (
                        _erfassung(z, angaben[z.id], von, bis_grenze),)
                    if not gemessen]
                if not ungemessen:
                    continue
                z, abgedeckt = ungemessen[0]
                betroffen.append({
                    'wohnung': w.name, 'qm': dec(w.qm or 0),
                    'zaehler_id': z.id, 'nummer': z.nummer or '',
                    'abgedeckt': abgedeckt, 'tage': tage(von, bis_grenze)})
            qm = sum((b['qm'] for b in betroffen), NULL)
            if qm <= 0:
                continue
            quote = qm * 100 / gesamt_qm
            quoten.append({
                'anlage_id': anlage.id, 'anlage': anlage.name, 'zweck': zweck,
                'gesamt_qm': gesamt_qm, 'qm': qm, 'quote': quote,
                'ueberschritten': quote > SCHAETZQUOTE_GRENZE,
                'wohnungen': betroffen,
            })
    return quoten


def rechnungen_im_umfang(vorgang: Vorgang) -> list:
    """Die Rechnungen, die der Vermieter abrechnen will.

    Ohne Filter sind es alle des Zeitraums. Die Vorpruefung nimmt bewusst die
    ungefilterte Liste: sie soll auch auf einen Zaehler hinweisen, der zu einer
    gerade abgewaehlten Kategorie gehoert.
    """
    return [r for r in vorgang.rechnungen if im_umfang(vorgang, r)]


def im_umfang(vorgang: Vorgang, rechnung: Rechnung) -> bool:
    """Gehoert die Rechnung zu einer Kostenart, die der Vermieter abrechnen will?

    Ohne Auswahl der Kostenarten gehoert jede dazu. Dieselbe Pruefung fuer
    ``rechnungen_im_umfang`` und fuer die Wege, die alle Rechnungen des
    vereinbarten Zeitraums lesen (Gasetagenheizung).
    """
    return (not vorgang.kategorien_filter
            or rechnung.kategorie.id in vorgang.kategorien_filter)


def _fuer_die_wohnung(vorgang: Vorgang, rechnungen: Sequence[Rechnung]) -> list:
    return [r for r in rechnungen
            if not r.wohnung_id or r.wohnung_id == vorgang.wohnung.id]


def _d(tag: date) -> str:
    return tag.strftime('%d.%m.%Y')


def _wohnungsname(vorgang: Vorgang, wohnung_id: Optional[int]) -> str:
    return next((w.name for w in vorgang.wohnungen if w.id == wohnung_id),
                vorgang.wohnung.name)


def hinweise_einheiten(vorgang: Vorgang, kategorie_name: str, ausgelassen: Sequence) -> list:
    """Je Wohnung ein Satz zu den Zaehlern, die ihrer Einheit wegen nicht zaehlen."""
    je_wohnung: dict = {}
    for z, erster in ausgelassen:
        je_wohnung.setdefault(z.wohnung_id, (erster, []))[1].append(z)
    return [
        HINWEIS_ZAEHLER_EINHEITEN_WOHNUNG.format(
            kategorie=kategorie_name, wohnung=_wohnungsname(vorgang, wohnung_id),
            zaehler=', '.join(f"{_zaehlername(z.nummer)} ({zaehler_einheit(z)})"
                              for z in andere),
            einheit=zaehler_einheit(erster), erster=_zaehlername(erster.nummer))
        for wohnung_id, (erster, andere) in je_wohnung.items()
    ]


def hinweis_luecke(vorgang: Vorgang, kategorie_name: str, zaehler: Sequence[Zaehler],
                   von: date, bis: date) -> list:
    """Der Satz, wenn von mehreren Zaehlern einer Wohnung einer nicht durchlaeuft."""
    if len(zaehler) < 2:
        return []
    luecken = [z for z in zaehler if tage_ohne_stand(z, von, bis) > LUECKE_TAGE]
    if not luecken:
        return []
    return [HINWEIS_ZAEHLER_MEHRERE_LUECKE.format(
        kategorie=kategorie_name, wohnung=_wohnungsname(vorgang, zaehler[0].wohnung_id),
        zaehler=', '.join(_zaehlername(z.nummer) for z in luecken),
        beginn=_d(von), ende=_d(letzter_tag(bis)))]


def abdeckungsluecken(vorgang: Vorgang, rechnungen: Sequence[Rechnung]) -> list:
    """Je Kostenart die Tage des Zeitraums, fuer die keine Rechnung da ist (F-115).

    Eine Rechnung, die vor dem Zeitraumende aufhoert, rechnet nur ihre Tage
    ab; die Vorauszahlungen zaehlen trotzdem voll. Das ergab ein Guthaben,
    das nur aus fehlenden Rechnungen entstand, ohne jeden Hinweis. Gemeldet
    werden nur Kostenarten, die im Zeitraum ueberhaupt eine Rechnung haben.
    Luecken sind ``(erster, letzter)`` Tag, beide einschliesslich.
    """
    von, bis = vorgang.beginn, vorgang.ende_grenze
    je_art: dict = {}
    ids: dict = {}
    for r in _fuer_die_wohnung(vorgang, rechnungen):
        a, b = max(r.beginn, von), min(r.ende_grenze, bis)
        if a < b:
            je_art.setdefault(r.kategorie.name, []).append((a, b))
            ids.setdefault(r.kategorie.name, r.kategorie.id)
    ergebnis = []
    for name in sorted(je_art):
        luecken, stand = [], von
        for a, b in sorted(je_art[name]):
            if a > stand:
                luecken.append((stand, a))
            stand = max(stand, b)
        if stand < bis:
            luecken.append((stand, bis))
        if luecken:
            ergebnis.append({
                'kategorie': name,
                'kategorie_id': ids[name],
                'tage': tage(von, bis) - sum(tage(a, b) for a, b in luecken),
                'von_tagen': tage(von, bis),
                'luecken': [(a, letzter_tag(b)) for a, b in luecken],
            })
    return ergebnis


def _lueckentext(eintrag: dict) -> str:
    return ', '.join(f'{_d(a)}–{_d(b)}' for a, b in eintrag['luecken'])


def abdeckungs_warnung(vorgang: Vorgang, luecken: list) -> Optional[str]:
    """Der Hinweis an den Vermieter samt Vorschlag, den Zeitraum zu teilen."""
    if not luecken:
        return None
    arten = '; '.join(
        f"„{e['kategorie']}“ {e['tage']} von {e['von_tagen']} Tagen "
        f"(fehlt {_lueckentext(e)})" for e in luecken)
    text = (f'Die Rechnungen decken den Zeitraum nicht ganz ab: {arten}. '
            'Die fehlenden Tage werden nicht abgerechnet, die Vorauszahlungen '
            'zählen aber voll.')
    # Bis wohin ist jede Kostenart lueckenlos da? Dahin laesst sich jetzt
    # abrechnen, der Rest spaeter in einem eigenen Zeitraum.
    teilbar_bis = min(e['luecken'][0][0] for e in luecken)
    if teilbar_bis > vorgang.beginn:
        text += (f' Vorschlag: Zeitraum aufteilen – jetzt bis '
                 f'{_d(letzter_tag(teilbar_bis))} abrechnen, den Rest, sobald '
                 'die Rechnungen vorliegen.')
    return text


def abdeckungs_vorbehalt(luecken: list) -> Optional[str]:
    """Der Satz fuer den Mieter im PDF: was noch nicht abgerechnet ist."""
    if not luecken:
        return None
    arten = '; '.join(f"{e['kategorie']} ({_lueckentext(e)})" for e in luecken)
    return ('Vorbehalt: Für folgende Kostenarten lagen bei Erstellung noch '
            f'nicht alle Rechnungen vor: {arten}. Diese Zeiträume sind hier '
            'nicht abgerechnet und werden nachberechnet, sobald die '
            'Rechnungen vorliegen.')


# ponytail: kurze Ueberschneidung = Tippfehler an der Grenze. Laengere
# Ueberschneidungen sind oft echt (zwei Policen einer Versicherung, Brennstoff
# und Wartung einer Anlage) und bleiben still; bei Bedarf je Versorger pruefen.
UEBERSCHNEIDUNG_MAX_TAGE = 7


def ueberschneidende_rechnungen(vorgang: Vorgang, rechnungen: Sequence[Rechnung]) -> list:
    """Rechnungen derselben Kostenart, die sich am Rand ueberlappen (F-117).

    Rechnung 1 bis 01.01., Rechnung 2 ab 01.01.: der 01.01. zaehlt doppelt.
    Gemeldet wird nur, was im Abrechnungszeitraum liegt.
    """
    meldungen = []
    gruppen: dict = {}
    for r in _fuer_die_wohnung(vorgang, rechnungen):
        schluessel = (r.kategorie.id, r.wohnung_id, r.heizungsanlage_id, r.heizkostenart)
        gruppen.setdefault(schluessel, []).append(r)
    for gruppe in gruppen.values():
        gruppe.sort(key=lambda r: (r.beginn, r.ende))
        for i, r1 in enumerate(gruppe):
            for r2 in gruppe[i + 1:]:
                a = max(r2.beginn, vorgang.beginn)
                b = min(r1.ende_grenze, r2.ende_grenze, vorgang.ende_grenze)
                doppelt = tage(a, b)
                if 0 < doppelt <= UEBERSCHNEIDUNG_MAX_TAGE:
                    tage_text = (f'am {_d(a)}' if doppelt == 1
                                 else f'vom {_d(a)} bis {_d(letzter_tag(b))}')
                    meldungen.append(
                        f'Zwei Rechnungen für „{r1.kategorie.name}“ überschneiden '
                        f'sich {tage_text} ({_d(r1.beginn)}–{_d(r1.ende)} und '
                        f'{_d(r2.beginn)}–{_d(r2.ende)}). Diese Tage werden '
                        'doppelt umgelegt. Meist endet die erste Rechnung einen '
                        'Tag früher; prüfen Sie die Daten.')
    return meldungen



def ueberschneidende_mietverhaeltnisse(vorgang: Vorgang) -> list:
    """Mietverhaeltnisse dieser Wohnung, die sich am Rand ueberlappen.

    Seit F-118 ist das Auszugsdatum der letzte Miettag. Im Altbestand steht
    beim Vormieter oft der Einzugstag des Nachmieters; dieser Tag zaehlt
    jetzt bei beiden. Umgeschrieben wird nichts -- welches Datum gemeint
    war, weiss nur der Vermieter. Laengere Ueberlappungen bleiben still,
    zwei Vertraege fuer eine Wohnung (WG) sind echt.
    """
    meldungen = []
    eigene = sorted((m for m in vorgang.mieter_der_immobilie
                     if m.wohnung_id == vorgang.wohnung.id), key=lambda m: m.einzug)
    for i, m1 in enumerate(eigene):
        if m1.auszug is None:
            continue
        for m2 in eigene[i + 1:]:
            a = max(m2.einzug, vorgang.beginn)
            b = min(m1.auszug, mietende(m2.auszug, vorgang.ende_grenze), vorgang.ende_grenze)
            doppelt = tage(a, b)
            if 0 < doppelt <= UEBERSCHNEIDUNG_MAX_TAGE:
                tage_text = (f'am {_d(a)}' if doppelt == 1
                             else f'vom {_d(a)} bis {_d(letzter_tag(b))}')
                meldungen.append(
                    f'Zwei Mietverhältnisse in {vorgang.wohnung.name} überschneiden '
                    f'sich {tage_text}: Das eine endet am {_d(letzter_tag(m1.auszug))}, '
                    f'das nächste beginnt am {_d(m2.einzug)}. Diese Tage zählen bei '
                    'beiden. Das Auszugsdatum ist der letzte Miettag; tragen Sie beim '
                    'Vormieter den Tag vor dem Einzug ein.')
    return meldungen

HINWEIS_STAND_FAELLT = (
    "W-ZAEHLER-STAND-FAELLT · Zähler {zaehler} fällt vom {d1} ({w1}) auf den "
    "{d2} ({w2}). Ein Zähler zählt nur vorwärts; gerechnet wird damit ein "
    "negativer Verbrauch. Prüfen Sie beide Stände auf Tippfehler und "
    "korrigieren Sie den falschen. Wurde der Zähler getauscht, legen Sie den "
    "neuen Zähler an und tragen Sie seine Stände dort ein."
)


def fallende_staende(vorgang: Vorgang, rechnungen: Sequence[Rechnung]) -> list:
    """Zaehlerstaende, die rueckwaerts laufen (Punkt 3 aus dem Vergleich).

    Ein fallendes Paar rechnet still einen negativen Verbrauch. Korrigiert
    wird nichts -- welcher der beiden Staende falsch ist, weiss nur der
    Vermieter. Gemeldet wird jedes Paar, dessen Intervall den Zeitraum der
    Abrechnung oder einer ihrer Rechnungen beruehrt.
    """
    von = min([vorgang.beginn, *(r.beginn for r in rechnungen)])
    bis = max([vorgang.ende_grenze, *(r.ende_grenze for r in rechnungen)])
    meldungen = []
    for z in vorgang.zaehler:
        staende = sorted(z.staende, key=lambda s: s.datum)
        for s1, s2 in zip(staende, staende[1:]):
            if s2.datum > s1.datum and s2.gesamt < s1.gesamt and s1.datum < bis and s2.datum > von:
                meldungen.append(HINWEIS_STAND_FAELLT.format(
                    zaehler=_zaehlername(z.nummer), d1=_d(s1.datum), w1=zahl_text(s1.gesamt),
                    d2=_d(s2.datum), w2=zahl_text(s2.gesamt)))
    return meldungen


#: Ab welchem Verhaeltnis Rechnungsmenge zu Zaehlermenge die Einheit verdaechtig
#: ist. Ein Kubikmeter Erdgas ergibt rund 10 kWh (Brennwert mal Zustandszahl);
#: Faktor 5 laesst Raum fuer Brennwert, Ablesetage und Schaetzungen.
EINHEIT_FAKTOR = Decimal(5)

#: Misst ein Zaehler die Rechnung, spricht der Hinweis von ihm; misst die
#: Summe mehrerer, gelten Frage und Rat fuer jeden. Geprueft wird ohnehin nur,
#: wenn alle Zaehler der Rechnung kWh zaehlen (einheit_gegen_rechnung).
HINWEIS_ZAEHLER_EINHEIT = (
    "W-ZAEHLER-EINHEIT · Die Rechnung „{kategorie}“ ({beginn} – {ende}) weist "
    "{rechnung} kWh aus, {ablesungen} im selben Zeitraum nur {zaehlermenge} kWh, "
    "weniger als ein Fünftel. {frage} Gaszähler zählen meist Kubikmeter, der "
    "Versorger rechnet sie über Brennwert und Zustandszahl in kWh um. Stellen "
    "Sie dann bei {wem} die Maßeinheit „m³“ ein."
)
_EINHEIT_EIN_ZAEHLER = {
    'ablesungen': "die Ablesungen von Zähler {zaehler} ergeben",
    'frage': "Zählt der Zähler vielleicht m³?",
    'wem': "diesem Zähler",
}
_EINHEIT_MEHRERE_ZAEHLER = {
    'ablesungen': "die Ablesungen der Zähler {zaehler} ergeben zusammen",
    'frage': "Zählen die Zähler vielleicht m³?",
    'wem': "jedem dieser Zähler",
}


def _zaehler_der_rechnung(vorgang: Vorgang, rechnung: Rechnung) -> list:
    """Die Zaehler, deren Ablesungen die Menge dieser Rechnung messen.

    Eine Wohnungsrechnung messen alle Zaehler der Wohnung zusammen (Kueche
    und Bad), nicht nur der erste; sonst laege der erste allein unter der
    Rechnung und die Pruefung schluege falsch an. Zeigt einer davon eine
    andere Einheit, bleibt die Pruefung stumm (``einheit_gegen_rechnung``
    verlangt kWh bei jedem). Eine Hausrechnung misst
    der Hauptzaehler, ohne ihn die Summe aller Zaehler der Kostenart -- aber
    nur, wenn jede Wohnung des Hauses einen solchen Zaehler hat. Fehlt einer,
    misst die Summe nur einen Teil des Hauses und liegt ohnehin unter der
    Rechnung; das waere ein falscher Alarm. Dann bleibt die Liste leer.
    Inaktive Wohnungen zaehlen dabei mit: Sie stehen im Haus, ihr Verbrauch
    steckt in der Hausrechnung, auch wenn sie an der Umlage nicht teilnehmen.
    Fehlt ihnen der Zaehler, ist das eine Luecke; haben sie einen, geht er in
    die Summe ein. Mit Hauptzaehler spielt keine Wohnung eine Rolle.
    """
    kat_id = rechnung.kategorie.id
    if rechnung.wohnung_id:
        return wohnungszaehler_alle(vorgang, kat_id, rechnung.wohnung_id)
    haupt = hauptzaehler(vorgang, kat_id)
    if haupt:
        return [haupt]
    if any(wohnungszaehler(vorgang, kat_id, w.id) is None for w in vorgang.wohnungen):
        return []
    return unterzaehler(vorgang, kat_id)


def einheit_gegen_rechnung(vorgang: Vorgang, rechnungen: Sequence[Rechnung]) -> list:
    """Zaehlt ein kWh-Zaehler vielleicht Kubikmeter?

    Gaszaehler zaehlen meist m³, die Kostenart Heizung (Nr. 4) leitet aber
    kWh ab. Weist die Rechnung ihre Menge in kWh aus (``menge_kwh``) und
    ergeben die Ablesungen der Zaehler dieser Rechnung zusammen weniger als
    ein Fuenftel davon, wird nachgefragt. Nur diese Richtung: ein m³-Zaehler
    liegt um rund den Faktor 10 unter der kWh-Menge, nie darueber.

    Geprueft wird nur, was eindeutig ist: Menge angegeben, jeder Zaehler in
    kWh und mit Ablesungen im Zeitraum, Verbrauch groesser null. Korrigiert
    wird nichts; die Einheit stellt der Vermieter selbst ein.
    """
    meldungen = []
    for inv in _fuer_die_wohnung(vorgang, rechnungen):
        if not inv.menge_kwh or inv.menge_kwh <= 0:
            continue
        zaehler = _zaehler_der_rechnung(vorgang, inv)
        if not zaehler or any(zaehler_einheit(z) != 'kWh' for z in zaehler):
            continue
        mengen = [verbrauch_in(z, inv.beginn, inv.ende_grenze) for z in zaehler]
        if any(m['status'] == 'no_data' for m in mengen):
            continue
        summe = sum((dec(m['consumption']) for m in mengen), NULL)
        if summe <= 0 or dec(inv.menge_kwh) <= EINHEIT_FAKTOR * summe:
            continue
        satz = _EINHEIT_EIN_ZAEHLER if len(zaehler) == 1 else _EINHEIT_MEHRERE_ZAEHLER
        namen = ', '.join(_zaehlername(z.nummer) for z in zaehler)
        meldungen.append(HINWEIS_ZAEHLER_EINHEIT.format(
            kategorie=inv.kategorie.name, beginn=_d(inv.beginn), ende=_d(inv.ende),
            rechnung=menge_text(inv.menge_kwh), zaehlermenge=menge_text(summe),
            ablesungen=satz['ablesungen'].format(zaehler=namen),
            frage=satz['frage'], wem=satz['wem']))
    return meldungen


HINWEIS_LEERSTAND_EINZIGE_WOHNUNG = (
    "W-LEERSTAND-OHNE-ABRECHNUNG · „{wohnung}“ ist die einzige Wohnung im Haus "
    "und war an {tage} nicht vermietet, über die Rechnungen dieser "
    "Abrechnung auch laufen ({spannen}). Die Kosten dieser Tage trägt der "
    "Vermieter. Sie stehen in keiner Abrechnung, weil kein anderer Mieter sie "
    "als Vermieteranteil ausweist. Vermerken Sie sie bei Bedarf selbst, etwa für "
    "die Steuer."
)


def _tage_text(n: int) -> str:
    return '1 Tag' if n == 1 else f'{n} Tagen'


def leerstand_der_einzigen_wohnung(vorgang: Vorgang, rechnungen: Sequence[Rechnung]) -> list:
    """Leerstand, den keine Abrechnung zeigt (Punkt 2 aus dem Vergleich).

    Im Haus mit mehreren Wohnungen steht der Leerstand einer Wohnung als
    Vermieteranteil in den Abrechnungen der anderen. Hat das Haus nur eine
    Wohnung, faellt er in keinen Abrechnungszeitraum: er blieb richtig beim
    Vermieter, aber unsichtbar. Gemeldet werden die unvermieteten Tage der
    Rechnungen dieser Abrechnung ausserhalb ihres Zeitraums.
    """
    aktiv = [w for w in vorgang.wohnungen if w.ist_aktiv]
    rechnungen = _fuer_die_wohnung(vorgang, rechnungen)
    if len(aktiv) != 1 or not rechnungen:
        return []
    von = min(r.beginn for r in rechnungen)
    bis = max(r.ende_grenze for r in rechnungen)
    stuecke = []
    for a, b in ((von, vorgang.beginn), (vorgang.ende_grenze, bis)):
        if a < b:
            leer = sum(x.unbelegt for x in _leerstandsbilanz(vorgang, a, b))
            if leer:
                stuecke.append((leer, f'{_d(a)}–{_d(letzter_tag(b))}'))
    if not stuecke:
        return []
    return [HINWEIS_LEERSTAND_EINZIGE_WOHNUNG.format(
        wohnung=aktiv[0].name, tage=_tage_text(sum(t for t, _ in stuecke)),
        spannen=' und '.join(f'{t} von {s}' for t, s in stuecke))]


def rechne(vorgang: Vorgang) -> dict:
    """Die Abrechnung fuer einen Mieter. Rein: gleiche Eingabe, gleiches Bild.

    Das Ergebnis ist das der bisherigen ``BillingEngine.calculate_bill`` --
    dieselben Schluessel, dieselben Betraege, dieselben Texte. Geld ist
    ``Decimal``, jede Zeile ist auf Cent gerundet, und ``total_amount`` ist die
    Summe der **gerundeten** Zeilen (R-NUM-01).
    """
    line_items = []
    warnings = []
    # Phase 50: die Heizkostenrechnung, die niemand zugeordnet hat. Frueh
    # geprueft, damit die Warnung oben steht -- sie betrifft das Geld der
    # ganzen Zeile, nicht ein Detail darin.
    warnings.extend(pruefe_heizkosten_zuordnung(vorgang))
    # Was von den qm-Rechnungen beim Vermieter bleibt (R-NUM-05, NK-047).
    vermieter_positionen = []
    # Geld ist Decimal (R-NUM-01). Ein 0.0 hier vergiftet die ganze
    # Summenkette, weil Decimal + float ein TypeError ist -- und das ist
    # gut so: der Fehler faellt sofort auf, statt still zu rechnen.
    total_amount = NULL

    # Zuerst die Nutzungsart, und zwar vor allem anderen: ein Objekt, das
    # dieses Programm nicht abrechnen darf, darf auch keine halbe Zeile
    # bekommen. Die Flaeche erst danach -- sie waere auf einem gemischt
    # genutzten Haus ohnehin der falsche Nenner (R-CO2-04).
    _, nutzungs_befunde = nutzungs_pruefung(vorgang)
    if nutzungs_befunde:
        raise BillingDataError(nutzungs_befunde[0][1])

    profiles = vorgang.profile
    invoices = rechnungen_im_umfang(vorgang)

    # Vor der Heizkostentrennung, damit auch Heizrechnungen mitzaehlen:
    # Luecken im Zeitraum (F-115) und doppelt gezaehlte Tage (F-117).
    luecken = abdeckungsluecken(vorgang, invoices)
    if not _fuer_die_wohnung(vorgang, invoices):
        # H8: ohne Rechnung kostet der Zeitraum 0 und jede Vorauszahlung
        # geht zurueck -- ohne jeden Hinweis sah das wie ein Ergebnis aus.
        folge = (', die Abrechnung erstattet deshalb alle Vorauszahlungen.'
                 if vorgang.zahlungen else '.')
        warnings.append(
            f'Für {_d(vorgang.beginn)}–{_d(vorgang.ende)} ist keine Rechnung erfasst{folge}'
            ' Erfassen Sie zuerst die Rechnungen des Zeitraums.')
    if luecken:
        warnings.append(abdeckungs_warnung(vorgang, luecken))
    warnings.extend(ueberschneidende_rechnungen(vorgang, invoices))
    warnings.extend(ueberschneidende_mietverhaeltnisse(vorgang))
    warnings.extend(fallende_staende(vorgang, invoices))
    warnings.extend(einheit_gegen_rechnung(vorgang, invoices))
    warnings.extend(leerstand_der_einzigen_wohnung(vorgang, invoices))

    # Die Heizkosten gehen ihren eigenen Weg (R-HK-01, D-46/D-47): sie
    # laufen nicht durch die Fallunterscheidung darunter, sondern werden je
    # Anlage zusammengelegt und nach § 7 HeizkostenV verteilt.
    invoices, heizrechnungen = heizkosten_abtrennen(vorgang, invoices)

    # Die Einstufung des Gebaeudes nach § 5 CO2KostAufG (NK-053, D-54).
    # Sie ist einmal je Abrechnung, nicht je Anlage: das Haus hat eine
    # Stufe, auch wenn es zwei Anlagen hat. Fehlt an einer Rechnung die
    # CO2-Angabe, steht hier die blockierende Warnung und die Aufteilung
    # bleibt ganz weg (alles oder nichts, R-CO2-02).
    co2_aufteilung = _co2_einstufung(vorgang, heizrechnungen, warnings)
    # Gesondert versorgte Wohnungen (Gasetagenheizung, § 5 Abs. 1 S. 2):
    # eigener Weg neben der Anlage; der Anlagenweg bleibt unveraendert.
    co2_direkt = _co2_einstufung_gesondert(vorgang, warnings)
    co2_direkt_summen = [NULL, NULL]
    _hinweise_heizkostenv(vorgang, warnings)

    property_sqm, area_findings = flaechen_pruefung(vorgang)
    area_blocker = next((msg for status, msg in area_findings if status == 'blocker'), None)
    # Wird nach Wohneinheiten umgelegt und braucht sonst nichts die Flaeche,
    # waere "Anteil zu hoch" falsch: der Nenner sind dann die Wohnungen.
    # Die CO2-Stufe gesondert versorgter Wohnungen teilt durch ihre Flaechen.
    flaeche_entbehrlich = (
        any(not r.wohnung_id and profiles.get(r.kategorie.id) == 'einheit' for r in invoices)
        and not qm_relevante_rechnungen(invoices, profiles) and not heizrechnungen
        and co2_direkt is None)
    for status, msg in area_findings:
        if status == 'warning' and not flaeche_entbehrlich:
            warnings.append(msg)

    # F-125: geschaetzter Preisfuss je (Kostenart, Zaehler) -> Rechnungszeitraeume
    preis_geschaetzt: dict[tuple[str, str], list[str]] = {}
    # § 35a (NK-268): Mieteranteil am Lohn je (Kostenart, Art), ungerundet.
    lohn_35a: dict[tuple[str, str], Decimal] = {}
    for inv in invoices:
        cat = inv.kategorie
        billing_type = abrechnungsart_von(profiles, cat)

        # Nichts aus der vorigen Rechnung darf in diese hineinlecken. Die
        # Engine hatte diese Liste schon, nur unvollstaendig -- die sieben
        # Namen darunter fehlten, und genau daran starb jede Rechnung, die
        # auf eine Wohnung gebucht war (F-19). Wer kein Leck will, muss alle
        # Namen setzen, nicht die meisten.
        tenant_meter = None
        tenant_consumption = 0
        tenant_direct_cost = NULL
        tenant_allgemein_share_prorated = NULL
        allgemein_consumption = 0
        active_tenants = 0
        unit = ""
        main_detail = None
        tenant_detail = None
        is_abwasser = False
        main_meter = None
        main_consumption = 0
        sum_sub_consumption = 0
        cost_per_unit = NULL
        # Preisfuss: der Hauptzaehlerverbrauch des vollen Rechnungszeitraums
        # (NK-097), mindestens die Summe der Wohnungszaehler. Wird nur im
        # Zaehlerzweig gesetzt, das Zuruecksetzen verhindert, dass eine vorige Rechnung hineinleckt (F-19).
        preisfuss = 0
        # NK-105 (D-63): haengt an der Kostenart ein Zaehler? Frisch je
        # Rechnung gesetzt, damit nichts aus der vorigen hineinleckt (F-19).
        hat_zaehler = zaehler_vorhanden(vorgang, cat.id)
        # Die effektiven Tarifpreile (NK-055): NULL heisst Einheitstarif.
        preis_ht_eff = None
        preis_nt_eff = None
        this_tenant_days = 0
        total_person_days = 0
        # NK-213: steht hinter "Personentagen", wenn der Allgemeinanteil in
        # mehreren Abschnitten zwischen gemeinsamen Ablesungen gemessen wurde.
        abschnitte_text = ''
        quote_mieter = NULL

        # Halboffen (R-NUM-03): der erste Tag zaehlt, der letzte nicht.
        # ``ende_grenze`` entscheidet dabei, ob das Ende ein Zeitraumende ist
        # -- dann liegt die Grenze einen Tag weiter -- oder ein Mietende,
        # das schon die Grenze ist. Der Lader stutzt beides in dasselbe Feld.
        invoice_days = tage(inv.beginn, inv.ende_grenze)
        overlap_von = max(inv.beginn, vorgang.beginn)
        overlap_bis = min(inv.ende_grenze, vorgang.ende_grenze)
        overlap_days = tage(overlap_von, overlap_bis)

        if overlap_days <= 0:
            continue

        # Der Zeitanteil ist ein exakter Bruch, kein float: 181/365
        # laesst sich binaer nicht darstellen, und der Fehler wanderte
        # sonst in jeden Betrag, der damit multipliziert wird.
        time_fraction = dec(overlap_days) / dec(invoice_days)
        prorated_invoice_amount = inv.betrag * time_fraction

        tenant_cost = NULL
        description = ""
        is_apartment_direct = False
        # Der Rechenweg der Zeile als Satz (R-DOC-01 Punkt 6/7): leer bei
        # allen Wegen, die ihre Schritte schon anders zeigen -- Direkt- und
        # Zaelerzeilen ueber die Teilposten und Zaehlerdetails, Wohnungs-
        # rechnungen ueber den hundertprozentigen Betrag.
        rechenweg: list = []

        if not inv.wohnung_id:
            prozentrest = _vermieterprozentanteil(vorgang, inv, overlap_von, overlap_bis)
            if prozentrest:
                vermieter_positionen.append(prozentrest)

        if inv.wohnung_id:
            # F-123: was die Wohnung verbraucht, waehrend niemand dort wohnt,
            # zahlt kein Mieter. Es bleibt beim Vermieter und steht, wie jeder
            # Vermieteranteil, in jeder Abrechnung des Hauses -- auch wenn die
            # Wohnung die ganze Zeit leer stand und es ihre eigene nicht gibt.
            # Gemessen am Zaehler der Wohnung, ohne Zaehler nach Tagen.
            # Alle Zaehler der Wohnung, nicht nur der erste: Kueche und Bad
            # zaehlen zusammen. Was in anderer Einheit misst, bleibt draussen
            # und wird genannt.
            leer_zaehler, leer_ausgelassen = einheitlich_je_wohnung(
                wohnungszaehler_alle(vorgang, cat.id, inv.wohnung_id))
            warnings.extend(hinweise_einheiten(vorgang, cat.name, leer_ausgelassen))
            qm = next((w.qm for w in vorgang.wohnungen if w.id == inv.wohnung_id), None)
            # F-137: der Grundpreis faellt auch im Leerstand an, unabhaengig
            # vom Verbrauch. Er folgt den Tagen, nur der Rest dem Zaehler.
            grundpreis = inv.grundpreis if leer_zaehler else None
            # PR #25: beim Dualtarif kostet jedes Register seinen Preis, in
            # der Mieterzeile wie im Leerstand -- wie beim Hauszaehler.
            preise = None
            if leer_zaehler:
                ganz = verbrauch_zusammen(leer_zaehler, inv.beginn, inv.ende_grenze)
                preis_ht_eff, preis_nt_eff = tarifpreise(
                    inv.betrag - (grundpreis or NULL), dec(ganz['ht']), dec(ganz['nt']),
                    inv.preis_ht, inv.preis_nt)
                if preis_ht_eff is not None:
                    preise = (preis_ht_eff, preis_nt_eff)
                anteil = _vermieterverbrauchsanteil(
                    vorgang, cat.name, inv, inv.betrag - (grundpreis or NULL),
                    sum(verbrauch(z, inv.beginn, inv.ende) for z in leer_zaehler),
                    {inv.wohnung_id: leer_zaehler},
                    # einheitlich_je_wohnung laesst nur Zaehler in der Einheit
                    # des ersten uebrig: seine Einheit ist die aller.
                    zaehler_einheit(leer_zaehler[0]), {inv.wohnung_id},
                    gemessen=True, fenster=(overlap_von, overlap_bis), preise=preise)
                if grundpreis:
                    grundanteil = qm and _vermieteranteil(
                        vorgang, cat.name, inv, grundpreis * time_fraction, qm,
                        overlap_von, overlap_bis, nur={inv.wohnung_id})
                    if grundanteil:
                        # Der Vorsatz bleibt vorn, das PDF schneidet ihn dort ab.
                        grundanteil['description'] = (
                            VERMIETERANTEIL_VORSATZ + 'Grundpreis/Zählermiete nach Tagen, '
                            + grundanteil['description'][len(VERMIETERANTEIL_VORSATZ):])
                        vermieter_positionen.append(grundanteil)
                elif grundpreis is None and vorgang.wohnung.id == inv.wohnung_id:
                    leertage = sum(
                        b.unbelegt for b in _leerstandsbilanz(
                            vorgang, inv.beginn, inv.ende_grenze, {inv.wohnung_id})
                        if b.traegt_der_vermieter)
                    if leertage > 0:
                        warnings.append(HINWEIS_GRUNDPREIS_LEERSTAND.format(
                            kategorie=cat.name, wohnung=vorgang.wohnung.name,
                            beginn=inv.beginn.strftime('%d.%m.%Y'),
                            ende=inv.ende.strftime('%d.%m.%Y'), tage=leertage))
            else:
                # F-128: nur der Leerstand im Zeitraum dieser Abrechnung.
                anteil = qm and _vermieteranteil(
                    vorgang, cat.name, inv, prorated_invoice_amount, qm,
                    overlap_von, overlap_bis, nur={inv.wohnung_id})
            if anteil:
                vermieter_positionen.append(anteil)
            if vorgang.wohnung.id != inv.wohnung_id:
                continue  # Not for this apartment

        # Der Verzicht des Vermieters (D-46) gilt auch fuer die Rechnung der
        # eigenen Wohnung: 'ignoriert' laeuft in denselben Zweig wie bei einer
        # Hausrechnung. Jedes andere Profil traegt die Wohnungsrechnung ganz.
        if inv.wohnung_id and billing_type != 'ignoriert':
            tenant_cost = prorated_invoice_amount
            billing_type = 'direkt'
            is_apartment_direct = True
            description = f"{DIREKT_ZUGEWIESEN} (100 % der Rechnung für diese Wohnung)"

            # Zaehlerdetails auch bei einer Direktrechnung, der Nachvollziehbarkeit wegen
            if cat.braucht_zaehler or hat_zaehler:
                unit = einheit_fuer(cat.name, cat.betrkv_nr)

                # Die Rechnung gehoert dieser Wohnung: ihre Zaehler sind die
                # oben gefundenen, alle zusammen.
                tenant_meter = leer_zaehler
                if tenant_meter:
                    # Die Einheit des Zaehlers, nicht der Kostenart: ein
                    # Gaszaehler zaehlt m³, auch wenn Nr. 4 kWh ableitet.
                    # Alle Zaehler der Liste zeigen die Einheit des ersten.
                    unit = zaehler_einheit(tenant_meter[0])
                    # Nur der Verbrauch im Abrechnungszeitraum (F-114). Ragt
                    # die Rechnung hinaus, teilt der Zaehler den Betrag, nicht
                    # die Tage: Gas im Winter ist nicht Gas im Sommer.
                    tenant_detail = verbrauch_zusammen(tenant_meter, overlap_von, overlap_bis)
                    tenant_consumption = tenant_detail['consumption']
                    gesamt = verbrauch_zusammen(
                        tenant_meter, inv.beginn, inv.ende_grenze)['consumption']
                    warnings.extend(hinweis_luecke(
                        vorgang, cat.name, tenant_meter, overlap_von, overlap_bis))
                    if overlap_days < invoice_days and gesamt > 0:
                        anteil = min(max(dec(tenant_consumption) / dec(gesamt), NULL), dec(1))
                        verbrauchsteil = inv.betrag - (grundpreis or NULL)
                        if preise:
                            verbrauchskosten = (dec(tenant_detail['ht']) * preise[0]
                                                + dec(tenant_detail['nt']) * preise[1])
                        else:
                            verbrauchskosten = verbrauchsteil * anteil
                        tenant_cost = verbrauchskosten
                        description = (f"{DIREKT_ZUGEWIESEN}, nach Verbrauch: "
                                       f"{zahl_text(round(tenant_consumption, 1))} von "
                                       f"{zahl_text(round(gesamt, 1))} {unit} der Rechnung")
                        if grundpreis:
                            # F-137: der Grundpreis nach Tagen, der Rest nach Zaehler.
                            grund_kosten = grundpreis * time_fraction
                            tenant_cost += grund_kosten
                            description += ", Grundpreis/Zählermiete nach Tagen"
                            rechenweg.append(
                                Schritt('Grundpreis/Zählermiete',
                                        dec(grundpreis)))
                            rechenweg.append(
                                Schritt(f"anteilig {overlap_days} von "
                                        f"{invoice_days} Tagen",
                                        dec(grund_kosten)))
                        if preise:
                            rechenweg.append(Schritt(
                                f"{zahl_text(round(tenant_detail['ht'], 1))} {unit} HT × "
                                f"{zahl_text(runde_einheitspreis(preise[0]))} €/{unit} + "
                                f"{zahl_text(round(tenant_detail['nt'], 1))} {unit} NT × "
                                f"{zahl_text(runde_einheitspreis(preise[1]))} €/{unit}",
                                dec(verbrauchskosten)))
                        else:
                            rechenweg.append(Schritt(
                                'übriger Betrag' if grundpreis else 'Rechnungsbetrag',
                                dec(verbrauchsteil)))
                            rechenweg.append(Schritt(
                                f"nach Verbrauch "
                                f"{zahl_text(round(tenant_consumption, 1))} von "
                                f"{zahl_text(round(gesamt, 1))} {unit}",
                                dec(verbrauchskosten)))
                        if grundpreis:
                            # Grundpreis und Verbrauch zusammen, damit der
                            # letzte Schritt den Betrag der Zeile trägt.
                            rechenweg.append(Schritt('zusammen', dec(tenant_cost)))

        elif billing_type == 'qm':
            # Erst hier abbrechen, nicht schon oben: eine Abrechnung ohne
            # einzige qm-Position braucht die Gesamtflaeche gar nicht.
            if area_blocker:
                raise BillingDataError(area_blocker)
            tenant_cost = prorated_invoice_amount * (dec(vorgang.wohnung.qm) / dec(property_sqm))
            description = f"Umlage nach Wohnfläche ({zahl_text(vorgang.wohnung.qm)} von {zahl_text(property_sqm)} m²)"
            # Der Rechenweg sagt es mit Zwischenergebnis (R-DOC-01 Punkt 6):
            # erst der Zeitanteil mit Tagen (Punkt 7), dann der Schluessel.
            # Ohne Zeitanteil faellt der erste Schritt weg -- die Rechnung
            # steht schon als Ausgangswert des Schluesselschritts.
            rechenweg.extend(rechenweg_rechnungsbetrag(
                inv.betrag, overlap_days, invoice_days,
                prorated_invoice_amount))
            rechenweg.append(Schritt(
                f"nach Wohnfläche {zahl_text(vorgang.wohnung.qm)} von "
                f"{zahl_text(property_sqm)} m²", dec(tenant_cost)))

            # Der Rest dieser Rechnung faellt auf Flaeche, die im Zeitraum
            # niemand gemietet hatte. Er bleibt beim Vermieter -- und steht
            # ab jetzt auch da (R-NUM-05).
            anteil = _vermieteranteil(
                vorgang, cat.name, inv, prorated_invoice_amount,
                property_sqm, overlap_von, overlap_bis)
            if anteil:
                vermieter_positionen.append(anteil)

        elif billing_type == 'einheit':
            # Wie qm, nur mit Gewicht 1 je Wohnung. Die Flaechenpruefung gilt
            # hier nicht: ohne Wohnflaechen geht dieser Schluessel trotzdem auf.
            einheiten, befunde = einheiten_pruefung(vorgang)
            if befunde:
                raise BillingDataError(befunde[0][1])
            tenant_cost = prorated_invoice_amount / dec(einheiten)
            description = f"Umlage nach Wohneinheiten (1 von {einheiten} Wohnungen)"
            rechenweg.extend(rechenweg_rechnungsbetrag(
                inv.betrag, overlap_days, invoice_days, prorated_invoice_amount))
            rechenweg.append(Schritt(
                f"nach Wohneinheiten 1 von {einheiten}", dec(tenant_cost)))
            anteil = _vermieteranteil(
                vorgang, cat.name, inv, prorated_invoice_amount,
                None, overlap_von, overlap_bis, wohneinheiten=einheiten)
            if anteil:
                vermieter_positionen.append(anteil)

        elif billing_type == 'prozent':
            from nebenkostenfix.prozent import pruefe_prozent

            try:
                prozent = pruefe_prozent(vorgang.prozentanteile.get(cat.id))
            except ValueError as fehler:
                raise BillingDataError(f'Kostenart „{cat.name}“: {fehler}') from None
            tenant_cost = prorated_invoice_amount * prozent / Decimal(100)
            description = f"Umlage nach vereinbartem Prozentsatz ({zahl_text(prozent)} %)"
            rechenweg.extend(rechenweg_rechnungsbetrag(
                inv.betrag, overlap_days, invoice_days, prorated_invoice_amount))
            rechenweg.append(Schritt(
                f"vereinbarter Anteil {zahl_text(prozent)} %", dec(tenant_cost)))

        elif billing_type == 'personen':
            # R-NUM-04: verteilt wird nach Personentagen, nicht nach der Zahl
            # der Mietverhaeltnisse. Gewichtet wird der **volle** Betrag der
            # Rechnung, nicht der schon auf die Mietzeit gestutzte: die
            # Zeitanteiligkeit steckt bereits in den eigenen Personentagen.
            # Beides zu nehmen hiesse, denselben Mieter zweimal zu kuerzen.
            this_tenant_days = _personentage_des_mieters(
                vorgang.mieter, overlap_von, overlap_bis)
            _, total_person_days, active_tenants = _personentage_im_haus(
                vorgang, inv.beginn, inv.ende_grenze)

            # Wohnungen ohne laufendes Mietverhaeltnis standen bis NK-098
            # gar nicht im Nenner -- ihr Anteil verteilte sich stillschweigend
            # auf die uebrigen Mieter (F-34). Sie zaehlen jetzt wie ein
            # Einpersonenhaushalt (haushalt.VORGABE): dieselbe Vorgabe, die
            # jedes Mietverhaeltnis ohne Haushaltseintrag hat. Der Anteil
            # bleibt beim Vermieter und wird ausgewiesen (R-NUM-05).
            bilanz = _leerstandsbilanz(vorgang, inv.beginn, inv.ende_grenze)
            vermieter_pt = sum(b.unbelegt for b in bilanz if b.traegt_der_vermieter)
            nenner = total_person_days + vermieter_pt

            if nenner > 0 and this_tenant_days > 0:
                tenant_cost = inv.betrag * (dec(this_tenant_days) / dec(nenner))
                description = (
                    f"Umlage nach Personen ({this_tenant_days} von "
                    f"{nenner} Personentagen)"
                )
                # R-NUM-04: die Zeit steckt schon in den Personentagen --
                # der Rechenweg kennt deshalb keinen zweiten, zeitlichen
                # Schritt. Der volle Rechnungsbetrag mal der Personentag-
                # anteil ergibt die Zeile.
                rechenweg.append(Schritt('Rechnungsbetrag', dec(inv.betrag)))
                rechenweg.append(Schritt(
                    f"nach Personentagen {this_tenant_days} von {nenner}",
                    dec(tenant_cost)))
                # F-128: ausgewiesen wird nur der Leerstand im Zeitraum dieser
                # Abrechnung, wie beim qm-Schluessel -- der Nenner bleibt der
                # der ganzen Rechnung, wie bei den Mietern.
                zeitraum = _leerstandsbilanz(vorgang, overlap_von, overlap_bis)
                zeitraum_pt = sum(b.unbelegt for b in zeitraum if b.traegt_der_vermieter)
                if zeitraum_pt > 0:
                    anteil = _vermieterpersonenanteil(
                        vorgang, cat.name, inv, zeitraum, zeitraum_pt, nenner)
                    if anteil:
                        vermieter_positionen.append(anteil)

        elif billing_type in ['direkt', 'nur_allgemein']:
            is_abwasser = ist_abwasser(cat)

            # NK-105 (D-63): der Zaehlerweg gilt fuer jede Kostenart, an der
            # ein Zaehler haengt. ``braucht_zaehler`` entscheidet weiter nur
            # die Pflichtfrage (fehlt ein Zähler, wo einer Pflicht ist ->
            # Fehlerkachel), nicht mehr, ob gemessen werden darf.
            if cat.braucht_zaehler or is_abwasser or hat_zaehler:
                # Abwasser hat keinen eigenen Zaehler: gemessen wird das
                # Frischwasser, abgerechnet beides ueber denselben Stand.
                actual_cat_id = cat.id
                if is_abwasser and vorgang.wasser_kategorie_id:
                    actual_cat_id = vorgang.wasser_kategorie_id

                # Allgemein-Logik: Hauptzaehler minus Summe der Unterzaehler
                main_meter = hauptzaehler(vorgang, actual_cat_id)
                # Hat eine Wohnung mehrere Zaehler dieser Kostenart, zaehlen
                # sie zusammen -- beim Mieter wie in der Summe aller Wohnungen.
                # Ein Zaehler in anderer Einheit als der erste seiner Wohnung
                # bleibt aus beidem heraus und wird genannt; so bleiben Zaehler
                # und Nenner dieselben Zaehler.
                all_sub_meters, ausgelassen = einheitlich_je_wohnung(
                    unterzaehler(vorgang, actual_cat_id))
                warnings.extend(hinweise_einheiten(vorgang, cat.name, ausgelassen))
                tenant_meter, _ = einheitlich_je_wohnung(
                    wohnungszaehler_alle(vorgang, actual_cat_id))

                # Die Einheit des Zaehlers, nicht der Kostenart -- wie in der
                # Wohnungsrechnung: ein Gaszaehler zaehlt m³, auch wenn Nr. 4
                # kWh ableitet. Vorrang hat der Hauptzaehler, er misst die
                # Rechnung und setzt den Preis je Einheit; sonst der erste
                # Zaehler der Wohnung; ohne Zaehler bleibt die Kostenart.
                # Abwasser misst das Frischwasser und rechnet in m³ -- gleich,
                # wie die Kostenart heisst (NK-114).
                if is_abwasser:
                    unit = 'm³'
                elif main_meter:
                    unit = zaehler_einheit(main_meter)
                elif tenant_meter:
                    unit = zaehler_einheit(tenant_meter[0])
                else:
                    unit = einheit_fuer(cat.name, cat.betrkv_nr)
                if billing_type == 'direkt':
                    warnings.extend(hinweis_luecke(
                        vorgang, cat.name, tenant_meter, overlap_von, overlap_bis))

                main_detail = None
                tenant_detail = None

                if main_meter:
                    # Der Preis je Einheit bleibt der der Rechnung:
                    # Rechnungsbetrag durch den Gesamtverbrauch des
                    # Hauptzaehlers ueber den vollen Rechnungszeitraum. Wuerde
                    # der Preis aus dem geschnittenen Verbrauch entstehen,
                    # truenge jede Teilabrechnung den vollen Betrag je
                    # Einheit -- und vier Quartale ergaeben das Vierfache.
                    # Nur so addieren sich die Abschnitte wieder zum
                    # Rechnungsbetrag; der volle Verbrauch steht deshalb als
                    # eigener Schluessel in den Zaehlerdetails. Messen die
                    # Wohnungszaehler zusammen mehr als der Hauptzaehler, ist
                    # ihre Summe der Preisfuss: sonst zahlten alle zusammen
                    # mehr als den Rechnungsbetrag.
                    # Dieselbe Ablesung liefert seit NK-055 auch die
                    # Zeitraumpruefung des Preisfusses (Risiko 8): beruht
                    # der Preis auf hochgerechnetem Verbrauch, weil die
                    # Ablesungen den Rechnungszeitraum nicht decken, steht
                    # das in den Warnungen -- verteilt wird trotzdem, den
                    # Einheitspreis absagen hiesse die Abrechnung absagen.
                    rechnung_main_detail = verbrauch_detail(main_meter, inv.beginn, inv.ende)
                    rechnung_main_consumption = rechnung_main_detail['consumption']
                    if rechnung_main_detail['status'] == 'warning':
                        spannen = preis_geschaetzt.setdefault(
                            (cat.name, _zaehlername(main_meter.nummer)), [])
                        spanne = f"{_d(inv.beginn)}–{_d(inv.ende)}"
                        if spanne not in spannen:
                            spannen.append(spanne)

                    # Beim Dualtarif (NK-055) werden HT und NT getrennt
                    # gerechnet: der Betrag wird nach Wertanteil auf die
                    # Tarife gesplitet, und jeder Verbrauchstraeger zahlt
                    # mit dem Preis seines Registers. Basis ist die Menge
                    # des Rechnungszeitraums. Gibt ``tarifpreise`` (None, None)
                    # zurueck, gilt der Einheitstarif weiter.
                    # Den Betrag teilt der Hauptzaehler auf die Tarife auf,
                    # der Preisfuss gilt danach je Register: misst nur der
                    # Niedertarif zu viel, bleibt der Preis des Hochtarifs.
                    # Ohne Verbrauch am Hauptzaehler teilen die Wohnungen
                    # auf, wie ganz ohne Hauptzaehler. Misst er nur einen
                    # Tarif, bleibt es beim Mischpreis: sonst waere der
                    # Strom im anderen Tarif kostenlos.
                    unter = [verbrauch_in(m, inv.beginn, inv.ende_grenze)
                             for m in all_sub_meters]
                    sum_sub_consumption = sum(d['consumption'] for d in unter)
                    # In Decimal: 51,0 + 84,8 + 37,4 liegt als float knapp
                    # ueber 173,2 und hiesse sonst "mehr als der Hauptzaehler".
                    preisfuss = float(max(dec(rechnung_main_consumption),
                                          sum(dec(d['consumption']) for d in unter)))
                    fuss_ht, fuss_nt = haupt_ht, haupt_nt = (
                        dec(rechnung_main_detail['ht']), dec(rechnung_main_detail['nt']))
                    ohne_hauptmenge = haupt_ht <= 0 and haupt_nt <= 0
                    if ohne_hauptmenge or (haupt_ht > 0 and haupt_nt > 0):
                        fuss_ht = max(haupt_ht, sum(dec(d['ht']) for d in unter))
                        fuss_nt = max(haupt_nt, sum(dec(d['nt']) for d in unter))
                    teil_ht, teil_nt = (
                        (fuss_ht, fuss_nt) if ohne_hauptmenge else (haupt_ht, haupt_nt))
                    preis_ht_eff, preis_nt_eff = tarifpreise(
                        inv.betrag, teil_ht, teil_nt, inv.preis_ht, inv.preis_nt)
                    if preis_ht_eff is not None:
                        if fuss_ht > teil_ht:
                            preis_ht_eff = preis_ht_eff * teil_ht / fuss_ht
                        if fuss_nt > teil_nt:
                            preis_nt_eff = preis_nt_eff * teil_nt / fuss_nt
                    wohnungen_darueber = (
                        preisfuss > rechnung_main_consumption if preis_ht_eff is None
                        else (fuss_ht, fuss_nt) != (haupt_ht, haupt_nt))

                    if preis_ht_eff is not None:
                        cost_per_unit = NULL
                    else:
                        cost_per_unit = (
                            inv.betrag / dec(preisfuss) if preisfuss > 0 else NULL)

                    # Der Allgemeinverbrauch der ganzen Rechnung (D-73: nie
                    # negativ). Seit NK-213 stehen Haus, Wohnungen und
                    # Allgemein auch in den Zaehlerdetails fuer den
                    # Rechnungszeitraum -- verteilt wird die Rechnung, gezeigt
                    # wurden bis dahin die im Fenster geschaetzten Mengen.
                    main_detail = verbrauch_in(main_meter, inv.beginn, inv.ende_grenze)
                    main_consumption = main_detail['consumption']
                    allgemein_consumption = max(0, main_consumption - sum_sub_consumption)
                    if preis_ht_eff is not None:
                        allgemein_voll = (
                            max(NULL, dec(main_detail['ht']) - sum(dec(d['ht']) for d in unter))
                            * preis_ht_eff
                            + max(NULL, dec(main_detail['nt']) - sum(dec(d['nt']) for d in unter))
                            * preis_nt_eff)
                    else:
                        allgemein_voll = dec(allgemein_consumption) * cost_per_unit

                    # Personentage verteilen den Allgemeinverbrauch (R-NUM-04):
                    # die eigenen im Fenster, der Nenner ueber die ganze
                    # Rechnung. F-121: Wohnungen ohne Mietverhaeltnis zaehlen
                    # wie ein Einpersonenhaushalt -- sonst truegen die Mieter
                    # ihren Anteil still mit.
                    this_tenant_days, _, active_tenants = (
                        _personentage_im_haus(vorgang, overlap_von, overlap_bis))
                    zeitraum = _leerstandsbilanz(vorgang, overlap_von, overlap_bis)
                    vermieter_pt = sum(b.unbelegt for b in zeitraum if b.traegt_der_vermieter)
                    _, total_person_days, _ = _personentage_im_haus(
                        vorgang, inv.beginn, inv.ende_grenze)
                    total_person_days += sum(
                        b.unbelegt for b in _leerstandsbilanz(vorgang, inv.beginn, inv.ende_grenze)
                        if b.traegt_der_vermieter)

                    # NK-213: gemessen je Abschnitt zwischen gemeinsamen
                    # Ablesungen, geteilt nach Personentagen. Stehen alle
                    # Zaehler nur an den Rechnungsgrenzen, ist es ein Abschnitt
                    # und die Quote this_tenant_days / total_person_days.
                    quote_mieter, quote_vermieter, abschnitte, negativ = _allgemeinquoten(
                        vorgang, main_meter, all_sub_meters, inv.beginn, inv.ende_grenze,
                        overlap_von, overlap_bis,
                        (preis_ht_eff, preis_nt_eff) if preis_ht_eff is not None else None)
                    tenant_allgemein_share_prorated = allgemein_voll * quote_mieter
                    if abschnitte > 1:
                        prozent = f"{quote_mieter * 100:.2f}".replace('.', ',')
                        abschnitte_text = (
                            f", gemessen in {abschnitte} Abschnitten zwischen gemeinsamen "
                            f"Ablesungen: {prozent} % des Allgemeinverbrauchs")
                    # NK-115: das Klemmen auf 0 wird benannt, je Abschnitt.
                    if len(main_meter.staende) < 2:
                        warnings.append(HINWEIS_HAUPTZAEHLER_OHNE_STAENDE.format(
                            kategorie=cat.name, zaehler=_zaehlername(main_meter.nummer),
                            erfasst="nur ein Stand" if main_meter.staende else "kein Stand",
                            folge=(FOLGE_ALLGEMEIN_UNBEKANNT if billing_type != 'direkt'
                                   else FOLGE_NACH_WOHNUNGEN if preisfuss > 0
                                   else FOLGE_NICHTS_VERTEILT)))
                        negativ = []
                    for a, e, register, roh_menge in negativ:
                        warnings.append(HINWEIS_ALLGEMEIN_NEGATIV.format(
                            kategorie=cat.name,
                            zaehler=_zaehlername(main_meter.nummer),
                            beginn=a.strftime('%d.%m.%Y'),
                            ende=(e - timedelta(days=1)).strftime('%d.%m.%Y'),
                            register=register,
                            menge=f"{roh_menge:.1f}".replace('.', ','),
                            einheit=unit,
                            folge=(FOLGE_KEIN_ALLGEMEINANTEIL if not wohnungen_darueber
                                   else FOLGE_WOHNUNGEN_DARUEBER if preis_ht_eff is None
                                   else FOLGE_TARIF_DARUEBER)))

                    # Ausgewiesen wird der Vermieteranteil im selben Fenster
                    # wie die Mieterzeile (F-128): keine Abrechnung zeigt
                    # Leerstand ausserhalb ihres Zeitraums.
                    if vermieter_pt > 0:
                        anteil = _vermieterpersonenanteil(
                            vorgang, f"{cat.name} (Allgemeinverbrauch)", inv, zeitraum,
                            vermieter_pt, total_person_days,
                            betrag=allgemein_voll, quote=quote_vermieter)
                        if anteil:
                            vermieter_positionen.append(anteil)

                    # F-120: was der Unterzaehler einer leeren oder
                    # eigengenutzten Wohnung misst, zahlt kein Mieter. Es
                    # bleibt beim Vermieter -- ausgewiesen wie bei der Heizung.
                    # Gemessen wird wie in der Mieterzeile (verbrauch_in), damit
                    # die Rechnung aufgeht -- beim Dualtarif je Register.
                    if billing_type == 'direkt':
                        anteil = _vermieterverbrauchsanteil(
                            vorgang, f"{cat.name} (Verbrauch der Wohnung)", inv,
                            inv.betrag, preisfuss,
                            _je_wohnung(all_sub_meters), unit, None,
                            gemessen=True, fenster=(overlap_von, overlap_bis),
                            preise=((preis_ht_eff, preis_nt_eff)
                                    if preis_ht_eff is not None else None))
                        if anteil:
                            vermieter_positionen.append(anteil)

                    if billing_type == 'direkt' and tenant_meter:
                        tenant_detail = verbrauch_zusammen(tenant_meter, overlap_von, overlap_bis)
                        tenant_consumption = tenant_detail['consumption']
                        if preis_ht_eff is not None:
                            tenant_direct_cost = (
                                dec(tenant_detail['ht']) * preis_ht_eff
                                + dec(tenant_detail['nt']) * preis_nt_eff)
                        else:
                            tenant_direct_cost = dec(tenant_consumption) * cost_per_unit

                        tenant_cost = tenant_direct_cost + tenant_allgemein_share_prorated
                        description = f"Eigenverbrauch ({menge_text(tenant_consumption)} {unit}) + Anteil Allgemein (Haus gesamt: {menge_text(allgemein_consumption)} {unit}, Anteil: {this_tenant_days} von {total_person_days} Personentagen{abschnitte_text})"
                    else:
                        tenant_cost = tenant_allgemein_share_prorated
                        description = f"Anteil am Allgemeinverbrauch (Haus gesamt: {menge_text(allgemein_consumption)} {unit}, Anteil: {this_tenant_days} von {total_person_days} Personentagen{abschnitte_text})"
                else:
                    # Kein Hauptzaehler: der Preis je Einheit kommt aus der Summe der Unterzaehler
                    unter_rechnung_details = [verbrauch_detail(m, inv.beginn, inv.ende)
                                              for m in all_sub_meters]
                    sum_sub_consumption = sum(
                        d['consumption'] for d in unter_rechnung_details)
                    preis_ht_eff, preis_nt_eff = tarifpreise(
                        inv.betrag,
                        sum(dec(d['ht']) for d in unter_rechnung_details),
                        sum(dec(d['nt']) for d in unter_rechnung_details),
                        inv.preis_ht, inv.preis_nt)
                    if preis_ht_eff is not None:
                        cost_per_unit = NULL
                    else:
                        cost_per_unit = inv.betrag / dec(sum_sub_consumption) if sum_sub_consumption > 0 else NULL

                    # Wie mit Hauptzaehler (F-120): der Verbrauch einer leeren
                    # oder eigengenutzten Wohnung steht im Nenner, den kein
                    # Mieter zahlt. Er bleibt beim Vermieter und wird
                    # ausgewiesen (R-NUM-05), zum selben Preis je Einheit.
                    if billing_type == 'direkt':
                        anteil = _vermieterverbrauchsanteil(
                            vorgang, f"{cat.name} (Verbrauch der Wohnung)", inv,
                            inv.betrag, sum_sub_consumption,
                            _je_wohnung(all_sub_meters), unit, None,
                            gemessen=True, fenster=(overlap_von, overlap_bis),
                            preise=((preis_ht_eff, preis_nt_eff)
                                    if preis_ht_eff is not None else None))
                        if anteil:
                            vermieter_positionen.append(anteil)

                    if billing_type == 'direkt' and tenant_meter:
                        tenant_detail = verbrauch_zusammen(tenant_meter, overlap_von, overlap_bis)
                        tenant_consumption = tenant_detail['consumption']
                        if preis_ht_eff is not None:
                            tenant_direct_cost = (
                                dec(tenant_detail['ht']) * preis_ht_eff
                                + dec(tenant_detail['nt']) * preis_nt_eff)
                        else:
                            tenant_direct_cost = dec(tenant_consumption) * cost_per_unit
                        tenant_cost = tenant_direct_cost
                        description = f"Eigenverbrauch ohne Hauptzähler ({menge_text(tenant_consumption)} {unit} / {menge_text(sum_sub_consumption)} {unit} Anteil)"
                    else:
                        tenant_cost = NULL
                        description = "Nur Allgemein (Entfällt, da kein Hauptzähler existiert)"
            else:
                tenant_cost = NULL
                description = "Nur Allgemein (Fehler: Kategorie hat keinen Zähler)"

        elif billing_type == 'ignoriert':
            tenant_cost = NULL
            description = "Ignoriert (Zahlt absolut nichts für diese Kategorie)"

        doc_name, doc_path = beleg_angabe(inv.beleg)

        # § 6 CO2KostAufG fuer die gesondert versorgte Wohnung (§ 5 Abs. 1
        # S. 2): der Vermieteranteil an den CO2-Kosten dieser Rechnung geht
        # aus der Mieterzeile heraus und steht als Vermieterposition da. Der
        # Anteil des Mieters an den CO2-Kosten folgt seinem Anteil am Betrag.
        if (co2_direkt and is_apartment_direct and ist_direkte_heizrechnung(inv)
                and inv.co2_kosten is not None and inv.betrag):
            co2_teil = dec(inv.co2_kosten) * tenant_cost / inv.betrag
            co2_mieter, co2_vermieter = co2.teile_aufteilung(
                co2_teil, co2_direkt['mieter_prozent'])
            tenant_cost -= co2_vermieter
            co2_direkt_summen[0] += co2_mieter
            co2_direkt_summen[1] += co2_vermieter
            description += (
                f"; abzüglich Vermieteranteil an den CO2-Kosten nach § 6 "
                f"CO2KostAufG (Stufe {co2_direkt['stufe']}: "
                f"{co2_direkt['vermieter_prozent']} % Vermieter)")
            if co2_vermieter:
                vermieter_positionen.append({
                    'category': f"CO2-Kosten ({cat.name})",
                    'invoice_id': inv.id,
                    'invoice_number': inv.nummer,
                    'rechnungsdatum': rechnungsdatum_angabe(inv.rechnungsdatum),
                    'period': (f"{inv.beginn.strftime('%d.%m.%Y')} - "
                               f"{inv.ende.strftime('%d.%m.%Y')}"),
                    'prorated_amount': runde(co2_vermieter),
                    'amount': runde(co2_vermieter),
                    'leerstand_amount': NULL,
                    'eigennutzung_amount': NULL,
                    'description': (
                        f"Vermieteranteil an den CO2-Kosten nach § 6 CO2KostAufG "
                        f"(Stufe {co2_direkt['stufe']}: "
                        f"{co2_direkt['vermieter_prozent']} % Vermieter, "
                        f"{co2_direkt['mieter_prozent']} % Mieter)"),
                })

        # Eine Gutschrift (negativer Rechnungsbetrag) ergibt nach Flaeche oder
        # Personen einen negativen Anteil. Er gehoert auf das Blatt, sonst
        # bekommt der Mieter die Rueckerstattung nicht. Ein negativer Anteil,
        # der auf 0,00 rundet, bleibt draussen -- eine Zeile "-0,00 EUR" sagt
        # nichts. Positive Anteile stehen wie bisher.
        if (tenant_cost > 0 or runde(tenant_cost) < 0
                or billing_type in ['direkt', 'ignoriert', 'nur_allgemein']):
            sub_items = []

            # Die Unterposten folgen dem Weg, auf dem die Beschreibung entstand
            if is_apartment_direct:
                desc = "Direkt zugewiesen (100 % der Rechnung)"
                if tenant_consumption and tenant_consumption > 0:
                    desc = eigenverbrauch_text(tenant_consumption, unit, tenant_detail)
                sub_items.append({
                    'type': 'eigenverbrauch',
                    'description': desc,
                    'cost': runde(tenant_cost)
                })
            elif billing_type == 'direkt' and tenant_meter:
                if 'Hauptzähler' in description:
                    sub_items.append({
                        'type': 'eigenverbrauch',
                        'description': eigenverbrauch_text(tenant_consumption, unit, tenant_detail),
                        'cost': runde(tenant_direct_cost)
                    })
                else:
                    # Der Nachweis zeigt den Hauptzaehler; ohne den Zusatz
                    # liesse sich der Betrag damit nicht nachrechnen.
                    nenner = (f", verteilt nach der Summe aller Wohnungen "
                              f"({menge_text(sum_sub_consumption)} {unit})"
                              if wohnungen_darueber and preis_ht_eff is None
                              else ", verteilt je Tarif nach der Summe aller Wohnungen"
                              if ohne_hauptmenge and preis_ht_eff is not None else "")
                    sub_items.append({
                        'type': 'eigenverbrauch',
                        'description': eigenverbrauch_text(
                            tenant_consumption, unit, tenant_detail) + nenner,
                        'cost': runde(tenant_direct_cost)
                    })
                    sub_desc = f"Anteil Allgemein (Haus gesamt: {menge_text(allgemein_consumption)} {unit}, Anteil: {this_tenant_days} von {total_person_days} Personentagen{abschnitte_text})"
                    sub_items.append({
                        'type': 'allgemein',
                        'description': sub_desc,
                        'cost': runde(tenant_allgemein_share_prorated)
                    })
            elif billing_type == 'nur_allgemein' or (billing_type == 'direkt' and not tenant_meter):
                if 'Entfällt' not in description and 'Fehler' not in description:
                    sub_desc = f"Anteil Allgemein (Haus gesamt: {menge_text(allgemein_consumption)} {unit}, Anteil: {this_tenant_days} von {total_person_days} Personentagen{abschnitte_text})"
                    sub_items.append({
                        'type': 'allgemein',
                        'description': sub_desc,
                        'cost': runde(tenant_cost)
                    })
            elif billing_type == 'personen':
                sub_items.append({
                    'type': 'allgemein',
                    'description': description,
                    'cost': runde(tenant_cost)
                })
            elif billing_type in ('qm', 'einheit', 'prozent'):
                sub_items.append({
                    'type': 'allgemein',
                    'description': description,
                    'cost': runde(tenant_cost)
                })

            # Restcent-Regel R1 (R-NUM-02). Der Mieter addiert die
            # Unterposten und muss auf den Zeilenbetrag kommen. Jeder Posten
            # wird fuer sich gerundet, der Zeilenbetrag ebenfalls -- bei
            # Eigenverbrauch plus Allgemeinanteil liegt die Summe der beiden
            # in jedem vierten Fall einen Cent daneben. Der Cent wird nicht
            # verschluckt, er geht auf den letzten Posten.
            sub_items = [
                dict(posten, cost=betrag)
                for posten, betrag in zip(
                    sub_items,
                    restcent_auf_letzte([p['cost'] for p in sub_items], tenant_cost),
                )
            ]

            # Zaehlerdetails fuer die Nachvollziehbarkeit
            meter_details = None
            # Dieselbe Bedingung wie beim Eintritt in den Zaehlerweg oben --
            # sonst wuerden die Details fehlen, wo gerechnet wurde (NK-105).
            if billing_type in ['direkt', 'nur_allgemein'] and (cat.braucht_zaehler or is_abwasser or hat_zaehler):
                meter_details = {
                    'main_meter': main_detail,
                    'tenant_meter': tenant_detail,
                    'main_consumption': round(main_consumption, 1) if main_meter and main_detail else None,
                    'sum_sub_consumption': round(sum_sub_consumption, 1) if main_meter and main_detail else None,
                    'allgemein_consumption': round(allgemein_consumption, 1) if main_meter and main_detail else None,
                    # NK-213: der Anteil des Mieters am Allgemeinverbrauch,
                    # wie er gerechnet wurde -- das Blatt zeigt ihn statt 1/n.
                    'allgemein_quote': (float(round(quote_mieter, 6))
                                        if main_meter and main_detail else None),
                    'allgemein_anteil': (round(float(quote_mieter) * allgemein_consumption, 1)
                                         if main_meter and main_detail else None),
                    # Der Preisfuss des Einheitspreises: der Gesamtverbrauch
                    # des Hauptzaehlers ueber den vollen Rechnungszeitraum
                    # (NK-097), oder die Summe der Wohnungszaehler, wenn sie
                    # hoeher ist. Ohne ihn liesse sich cost_per_unit aus den
                    # geschnittenen Zahlen nicht nachrechnen.
                    'rechnung_main_consumption': (
                        round(preisfuss, 1)
                        if main_meter and main_detail else None),
                    # Beim Einheitstarif der Mischpreis (wie bisher); beim
                    # Dualtarif None -- sein Preis steht bei preis_ht/
                    # preis_nt, ein Mischpreis von 0,0000 wuerde nur
                    # verwirren.
                    'cost_per_unit': (
                        runde_einheitspreis(cost_per_unit)
                        if main_meter and main_detail and preis_ht_eff is None
                        else None),
                    # Der Dualtarif nennt seine Preise (NK-055): die
                    # effektiven Preise je Register, damit der Nachweis
                    # nachrechenbar bleibt -- Menge mal Preis je Register,
                    # summiert ueber beide, ergibt den Zeilenbetrag. Beim
                    # Einheitstarif bleibt alles None.
                    'preis_ht': runde_einheitspreis(preis_ht_eff) if preis_ht_eff is not None and main_meter and main_detail else None,
                    'preis_nt': runde_einheitspreis(preis_nt_eff) if preis_nt_eff is not None and main_meter and main_detail else None,
                    'tenant_consumption': round(tenant_consumption, 1) if tenant_meter else None,
                    'active_tenants': active_tenants,
                    'unit': unit
                }

            line_items.append({
                'category': cat.name,
                'invoice_id': inv.id,
                'invoice_number': inv.nummer,
                'rechnungsdatum': rechnungsdatum_angabe(inv.rechnungsdatum),
                'provider_id': inv.versorger_id,
                'provider_name': inv.versorger_name or None,
                'period': f"{inv.beginn.strftime('%d.%m.%Y')} - {inv.ende.strftime('%d.%m.%Y')}",
                'total_amount': inv.betrag,
                'prorated_amount': runde(prorated_invoice_amount),
                'billing_type': billing_type,
                'description': description,
                # Ohne Prozentumlage bleibt das Ergebnis mit gespeicherten
                # Abrechnungen vor Einführung der Prozentfelder vergleichbar.
                **({'percentage': vorgang.prozentanteile.get(cat.id)}
                   if billing_type == 'prozent' else {}),
                'tenant_cost': runde(tenant_cost),
                'overlap_days': overlap_days,
                'invoice_days': invoice_days,
                'invoice_total_amount': inv.betrag,
                'doc_name': doc_name,
                'doc_path': doc_path,
                'sub_items': sub_items,
                'meter_details': meter_details,
                # R-DOC-01 Punkt 6/7: der Rechenweg der Zeile als Satz --
                # bei qm mit Zeitanteil und Zwischenergebnis, bei Personen
                # mit dem Personentaganteil. Leer bei Direkt- und Zaeler-
                # zeilen: deren Schritte stehen in den Teilposten.
                'rechenweg': rechenweg,
            })
            total_amount += runde(tenant_cost)
            if inv.lohnanteil is not None:
                lohn_35a[(cat.name, inv.art_35a)] = lohn_35a.get(
                    (cat.name, inv.art_35a), NULL) + lohnausweis.mieteranteil(
                        inv.lohnanteil, tenant_cost, inv.betrag)

    for (kategorie, zaehler), spannen in preis_geschaetzt.items():
        warnings.append(HINWEIS_PREIS_HOCHGERECHNET.format(
            kategorie=kategorie, zaehler=zaehler, zeitraeume=_zeitraeume(spannen),
            rechnungen='Rechnungen' if len(spannen) > 1 else 'Rechnung'))

    # Und jetzt die Heizkosten -- eine Zeile je Anlage, in der Reihenfolge,
    # in der die Anlagen am Vorgang haengen, damit zwei Laeufe dasselbe Blatt
    # ergeben.
    mehrere = len(heizrechnungen) > 1
    for anlage in vorgang.heizungsanlagen:
        gruppe = heizrechnungen.get(anlage.id)
        if not gruppe:
            continue
        # Der Grundkostenanteil geht nach Flaeche, und ohne verlaessliche
        # Flaechen gibt es keinen Nenner -- derselbe Abbruch wie bei qm.
        if area_blocker:
            raise BillingDataError(area_blocker)
        for zeile in _anlagenzeilen(
                vorgang, anlage, gruppe, mehrere, vermieter_positionen,
                co2_aufteilung, lohn_35a):
            line_items.append(zeile)
            total_amount += zeile['tenant_cost']
            details = zeile['heizung_details']
            # Mehrere Zaehler einer Wohnung fuer denselben Zweck zaehlen
            # zusammen; wo das nicht stimmen kann, steht es hier.
            warnings.extend(hinweise_anlagenzaehler(
                vorgang, anlage.id, details['zweck'],
                {w.id for w in anlagen_wohnungen(vorgang, anlage, mehrere)},
                zeile['category'], vorgang.beginn, vorgang.ende_grenze))
            # Die misslungene Trennung gibt es hoechstens einmal je Anlage:
            # ohne Trennung entsteht nur die eine Zeile nach § 7.
            if details['trennungsgrund']:
                warnings.append(heizung.HINWEIS_OHNE_TRENNUNG.format(
                    anlage=anlage.name,
                    grund=details['trennungsgrund'],
                ))
            if details['fehlgrund']:
                warnings.append(heizung.HINWEIS_OHNE_VERBRAUCH.format(
                    anlage=anlage.name,
                    verbrauch=heizung.VERBRAUCHSART[details['zweck']],
                    zaehler=heizung.ZAEHLERART[details['zweck']],
                    grund=details['fehlgrund'],
                ))
                # § 12 Abs. 1 (NK-052, R-HK-05): die Software kürzt nicht
                # selbst -- sie sagt dem Vermieter, dass der Mieter es darf.
                # Nur der Fall ohne jede Verbrauchsbasis löst die Warnung
                # aus; der Ersatzmaßstab des § 9b (NK-051, D-52) verteilt
                # ausdrücklich auf Grundlage der Messung und trägt seinen
                # eigenen Ausweis.
                warnings.append(heizung.HINWEIS_KUERZUNG_15.format(
                    anlage=anlage.name,
                    verbrauch=heizung.VERBRAUCHSART[details['zweck']],
                ))
            # Einzelne Rechnungen ohne Verbrauch: der Hinweis nennt nur sie.
            # Das Kuerzungsrecht steht nur dabei, wo die Ablesung fehlt.
            stille = details.get('rechnungen_ohne_verbrauch', [])
            for vorlage, betroffen in (
                    (heizung.HINWEIS_RECHNUNG_OHNE_VERBRAUCH,
                     [s for s in stille if s['abgelesen']]),
                    (heizung.HINWEIS_RECHNUNG_NICHT_ABGELESEN,
                     [s for s in stille if not s['abgelesen']])):
                if betroffen:
                    warnings.append(vorlage.format(
                        anlage=anlage.name,
                        verbrauch=heizung.VERBRAUCHSART[details['zweck']],
                        zaehler=heizung.ZAEHLERART[details['zweck']],
                        rechnungen=rechnungen_genannt(betroffen),
                    ))
            # § 9b (NK-051): der Ersatzmassstab ist ausdruecklich gewaehlt --
            # die Warnung nennt die Anlage und die Wechseldaten ohne Ablesung.
            if details['ersatzmassstab']:
                warnings.append(heizung.HINWEIS_ERSATZMASSSTAB.format(
                    anlage=anlage.name,
                    daten=', '.join(details['ersatzmassstab']['daten']),
                ))

    # Dieselbe Regel eine Ebene tiefer: der Mieter addiert die aufgelisteten
    # Vorauszahlungen und muss auf die ausgewiesene Summe kommen, und die
    # Nachzahlung muss die Differenz der beiden Zahlen sein, die auf dem Blatt
    # stehen -- nicht die gerundete Differenz zweier Zahlen, die dort nicht
    # stehen. Beides faellt erst auf, wenn eine Zahlung krumm hereinkommt;
    # aus der Datenbank kommt sie auf Cent, aus einem Import kann sie es
    # nicht (F-21).
    # Vorher die Gutschriften nach § 6 Abs. 2 CO2KostAufG: je Antrag eine
    # eigene Zeile, die den Betrag des Mieters mindert.
    for zeile in _co2_erstattungszeilen(vorgang, warnings):
        line_items.append(zeile)
        total_amount += zeile['tenant_cost']
    roh = [z.betrag for z in vorgang.zahlungen]
    prepaid_amount = runde(summe(roh))
    prepayments = [
        {'date': z.datum.isoformat(), 'amount': betrag}
        for z, betrag in zip(vorgang.zahlungen, restcent_auf_letzte(roh, summe(roh)))
    ]
    balance = total_amount - prepaid_amount
    # Jede Vorauszahlung zählt in genau einer Abrechnung: was eine andere
    # Abrechnung desselben Zeitraums schon angerechnet hat, fehlt hier.
    if vorgang.zahlungen_anderswo:
        warnings.append(
            f'Vorauszahlungen über {euro_text(summe(z.betrag for z in vorgang.zahlungen_anderswo))} '
            'sind schon in einer anderen Abrechnung dieses Zeitraums angerechnet '
            'und werden hier nicht noch einmal abgezogen.')
    # Die Hinweise sperren nichts; der Vermieter prüft die andere Abrechnung.
    if vorgang.zahlungen_entfallen:
        warnings.append(
            'Eine früher festgesetzte Abrechnung dieses Zeitraums hat '
            f'Vorauszahlungen über {euro_text(summe(z.betrag for z in vorgang.zahlungen_entfallen))} '
            'angerechnet, die es so nicht mehr gibt: Sie wurden danach geändert oder '
            'gelöscht. Prüfen Sie diese Abrechnung; eine geänderte Zahlung kann hier '
            'noch einmal angerechnet sein.')
    if vorgang.zahlungen_mehrfach:
        warnings.append(
            f'Vorauszahlungen über {euro_text(summe(z.betrag for z in vorgang.zahlungen_mehrfach))} '
            'sind in mehreren früheren Abrechnungen dieses Zeitraums angerechnet. '
            'Hier werden sie nicht noch einmal abgezogen; prüfen Sie die früheren '
            'Abrechnungen, dort sind sie mehr als einmal gutgeschrieben.')
    if vorgang.zahlungen_auch_spaeter:
        warnings.append(
            f'Vorauszahlungen über {euro_text(summe(z.betrag for z in vorgang.zahlungen_auch_spaeter))} '
            'sind auch in einer später festgesetzten Abrechnung dieses Zeitraums '
            'angerechnet. Diese Abrechnung rechnet sie trotzdem an; prüfen Sie die '
            'spätere Abrechnung.')

    # Der Ausweis des § 7 CO2KostAufG (NK-053, R-CO2-02). Die Emission
    # gilt fuer das Gebaeude und den Abrechnungszeitraum; die Eurobetræge
    # sind die dieses Mietverhaeltnisses -- der Mieteranteil steckt in den
    # Unterposten der Heizzeilen, der flache Vermieteranteil in den
    # Vermieterpositionen. Fehlt der Ausweis, fehlt er ganz: dann steht
    # die blockierende Warnung E-CO2-AUSWEIS-FEHLT in den Warnungen.
    co2_ausweis = None
    if co2_aufteilung:
        co2_zeilen = [
            z['heizung_details']['co2'] for z in line_items
            if z.get('billing_type') == 'heizkosten'
            and z.get('heizung_details', {}).get('co2')]
        co2_ausweis = {
            **co2_aufteilung,
            'mieter_anteil_euro': runde(sum(
                (d['anteil'] for d in co2_zeilen), NULL)),
            'vermieter_anteil_euro': runde(sum(
                (d['vermieteranteil'] for d in co2_zeilen), NULL)),
        }
    elif co2_direkt:
        # Die gesondert versorgte Wohnung (§ 5 Abs. 1 S. 2): Einstufung des
        # Pools, Eurobetraege dieses Mietverhaeltnisses.
        co2_ausweis = {
            **co2_direkt,
            'mieter_anteil_euro': runde(co2_direkt_summen[0]),
            'vermieter_anteil_euro': runde(co2_direkt_summen[1]),
        }

    return {
        'tenant_name': vorgang.mieter.name,
        'apartment': vorgang.wohnung.name,
        'property': vorgang.immobilie_name,
        'start_date': vorgang.beginn.isoformat(),
        'end_date': vorgang.ende.isoformat(),
        'line_items': line_items,
        # total_amount ist bereits die Summe gerundeter Zeilen; runde()
        # bestaetigt hier nur die zwei Stellen, es rechnet nichts um.
        'total_amount': runde(total_amount),
        'prepayments': prepayments,
        'prepaid_amount': prepaid_amount,
        'balance': balance,
        # Der ausgewiesene Vermieteranteil. Er gehoert nicht in
        # total_amount -- der Mieter schuldet ihn nicht, er soll ihn nur
        # sehen koennen (R-NUM-05).
        'landlord_share': {
            'positions': vermieter_positionen,
            'leerstand_amount': summe(p['leerstand_amount'] for p in vermieter_positionen),
            'eigennutzung_amount': summe(p['eigennutzung_amount'] for p in vermieter_positionen),
            **({'prozent_amount': summe(p.get('prozent_amount', NULL) for p in vermieter_positionen)}
               if any('prozent_amount' in p for p in vermieter_positionen) else {}),
            'total_amount': summe(p['amount'] for p in vermieter_positionen),
        },
        # Der Ausweis des § 7 CO2KostAufG (NK-053): Emission, Einstufung,
        # Anteile in Prozent und Euro, Herkunft der Zahlen. None heisst:
        # keine Einstufung -- dann erklaert die blockierende Warnung, warum.
        'co2': co2_ausweis,
        # Der Ausweis der Lohnanteile nach § 35a EStG (NK-268, R-35A-01).
        # None heisst: keine Rechnung mit Angabe -- dann keine Tabelle.
        'ausweis_35a': lohnausweis.ausweis(lohn_35a),
        # Der Satz fuers PDF, wenn Rechnungen im Zeitraum fehlen (F-115).
        'vorbehalt': abdeckungs_vorbehalt(luecken),
        # Dieselben Kostenarten als ID: die Nachberechnung erkennt an ihnen,
        # was sie rechnet -- der Satz traegt nur den Namen von damals.
        'vorbehalt_kostenarten': [e['kategorie_id'] for e in luecken],
        # D-116: dieselbe Meldung nur einmal, in der Reihenfolge des Auftretens.
        'warnings': meldungen_buendeln(warnings)
    }


# ---------------------------------------------------------------------------
# Die Vorpruefung
# ---------------------------------------------------------------------------


def _zaehler_pruefung(kategorie_name, art, zaehler, wohnung_name, rechnung, detail) -> dict:
    """Eine Kachel der Vorpruefung, wie die Oberflaeche sie erwartet."""
    return {
        'category': kategorie_name,
        'meter_type': art,
        'meter_number': zaehler.nummer,
        'meter_id': zaehler.id,
        'apartment': wohnung_name,
        'invoice_period': f"{rechnung.beginn.strftime('%d.%m.%Y')} - {rechnung.ende.strftime('%d.%m.%Y')}",
        'status': detail['status'],
        'r_start': detail['r_start'],
        'r_end': detail['r_end'],
        'start_offset_days': detail['start_offset_days'],
        'end_offset_days': detail['end_offset_days'],
        'reading_span_days': detail['reading_span_days'],
        'target_days': detail['target_days'],
        'is_interpolated': detail['is_interpolated'],
    }


def _abwasser_kachel(vorgang: Vorgang, kategorie) -> dict:
    """Eine nicht-blockierende Kachel fuer Abwasser ohne Frischwasserzaehler.

    Gebaut wie die Art-Kachel, nur ohne Absage: die Abrechnung selbst ist
    moeglich, sie misst nur nichts -- die Position bleibt bei 0,00 (D-56).
    """
    return {
        'category': kategorie.name,
        'meter_type': 'Frischwasser',
        'meter_number': None,
        'meter_id': None,
        'apartment': vorgang.wohnung.name,
        'invoice_period': None,
        'status': 'no_data',
        'blocking': False,
        'message': (
            f"Für die Kostenart „{kategorie.name}“ gibt es am Objekt keinen "
            "Frischwasserzähler. Die Abwasserkosten werden am "
            "Frischwasserverbrauch gemessen; ohne Zähler bleibt die Position "
            "unbebilligt (0,00). Tragen Sie den Frischwasserzähler des Objekts "
            "mit seiner Kostenart und seinen Ablesungen nach."
        ),
        'r_start': None,
        'r_end': None,
        'start_offset_days': None,
        'end_offset_days': None,
        'reading_span_days': None,
        'target_days': None,
        'is_interpolated': False,
    }


def _art_kachel(vorgang: Vorgang, kategorie, art) -> dict:
    """Eine blockierende Kachel fuer eine Abrechnungsart, die es nicht gibt.

    Gebaut wie die Flaechenkachel aus NK-027: ``no_data`` faerbt sie rot und
    blendet die Zaehlerabweichungen aus, die es hier nicht gibt.
    """
    return {
        'category': kategorie.name,
        'meter_type': 'Abrechnungsart',
        'meter_number': None,
        'meter_id': None,
        'apartment': vorgang.wohnung.name,
        'invoice_period': None,
        'status': 'no_data',
        'blocking': True,
        'message': art_meldung(kategorie.name, art),
        'r_start': None,
        'r_end': None,
        'start_offset_days': None,
        'end_offset_days': None,
        'reading_span_days': None,
        'target_days': None,
        'is_interpolated': False,
    }


def pruefe(vorgang: Vorgang) -> dict:
    """Vorpruefung: wie gut decken die Ablesungen den Abrechnungszeitraum ab?

    Gibt je Zaehler eine Ampel zurueck und darueber ein Gesamturteil. Sie
    laeuft ueber **alle** Rechnungen des Zeitraums, auch ueber die gerade
    abgewaehlten -- ein fehlender Zaehlerstand bleibt ein fehlender
    Zaehlerstand.
    """
    checks = []
    profiles = vorgang.profile
    invoices = list(vorgang.rechnungen)

    checked_meters = set()
    # Je Kostenart eine Kachel, nicht je Rechnung: dieselbe Kostenart
    # kommt im Zeitraum mehrfach vor, das Profil ist trotzdem eines.
    gemeldete_arten = set()

    for inv in invoices:
        cat = inv.kategorie
        # Die Vorpruefung warnt, wo rechne() abbricht -- dieselbe
        # Arbeitsteilung wie bei der Flaeche. Wer hier eine Absage wuerfe,
        # naehme dem Vermieter die Ampel weg und mit ihr den Hinweis,
        # welche Kostenart es ist (F-25).
        art = profiles.get(cat.id, VORGABE)
        if not ist_gueltig(art):
            if cat.id not in gemeldete_arten:
                gemeldete_arten.add(cat.id)
                checks.append(_art_kachel(vorgang, cat, art))
            continue
        billing_type = art
        if billing_type not in ('direkt', 'nur_allgemein'):
            continue
        # NK-105 (D-63): geprueft wird jede Kostenart, an der ein Zaehler
        # haengt. Ohne Zaehler und ohne Pflicht gibt es nichts zu messen;
        # das bisherige stille Ueberspringen bleibt.
        if (not cat.braucht_zaehler
                and not ist_abwasser(cat)
                and not zaehler_vorhanden(vorgang, cat.id)):
            continue
        if inv.wohnung_id and inv.wohnung_id != vorgang.wohnung.id:
            continue

        actual_cat_id = cat.id
        is_abwasser = ist_abwasser(cat)
        if is_abwasser and vorgang.wasser_kategorie_id:
            actual_cat_id = vorgang.wasser_kategorie_id

        # Abwasser ohne Anknuepfung (NK-055, D-56): die Kopplung findet das
        # Frischwasser ueber die Zaehler des Objekts. Findet sie keins, misst
        # die Abrechnung nichts, und die Position bleibt still bei 0,00 --
        # derselbe lautlose Ausfall, den NK-096 aus dem Kostenprofil gejagt
        # hat. Die Kachel sagt es, statt es stillzuhalten; sie blockiert
        # nicht, denn die Abrechnung an sich ist moeglich.
        if (is_abwasser and not vorgang.wasser_kategorie_id
                and cat.id not in gemeldete_arten):
            gemeldete_arten.add(cat.id)
            checks.append(_abwasser_kachel(vorgang, cat))
            continue

        main_meter = hauptzaehler(vorgang, actual_cat_id)
        if main_meter and main_meter.id not in checked_meters:
            checked_meters.add(main_meter.id)
            detail = verbrauch_detail(main_meter, inv.beginn, inv.ende)
            checks.append(_zaehler_pruefung(cat.name, 'Hauptzähler', main_meter, None, inv, detail))

        # Jeder Zaehler der Wohnung bekommt seine Kachel -- gerechnet wird
        # mit allen, also wird auch jeder geprueft.
        for tenant_meter in wohnungszaehler_alle(vorgang, actual_cat_id):
            if tenant_meter.id in checked_meters:
                continue
            checked_meters.add(tenant_meter.id)
            detail = verbrauch_detail(tenant_meter, inv.beginn, inv.ende)
            checks.append(_zaehler_pruefung(cat.name, 'Wohnungszähler', tenant_meter, vorgang.wohnung.name, inv, detail))

    # Pruefklasse Nutzungsart (NK-045). Sie haengt an keiner Rechnung und
    # an keinem Zaehler, deshalb steht sie ausserhalb der Schleife: sie
    # gilt fuer das Haus, nicht fuer eine Kostenart. rechne() sagt hier ab
    # -- die Vorpruefung soll es vorher zeigen, damit der Vermieter die
    # Absage nicht erst nach dem Klick auf "Abrechnung erstellen" liest.
    _, nutzungs_befunde = nutzungs_pruefung(vorgang)
    for status, message in nutzungs_befunde:
        checks.append({
            'category': 'Nutzungsart',
            'meter_type': 'Wohngebäude',
            'meter_number': None,
            'meter_id': None,
            'apartment': vorgang.wohnung.name,
            'invoice_period': None,
            'status': 'no_data',
            'blocking': status == 'blocker',
            'message': message,
            'r_start': None,
            'r_end': None,
            'start_offset_days': None,
            'end_offset_days': None,
            'reading_span_days': None,
            'target_days': None,
            'is_interpolated': False,
        })

    # Pruefklasse Flaechendaten (NK-027). Die Zaehlerschleife oben
    # ueberspringt jeden billing_type ausser direkt und nur_allgemein und
    # hat den qm-Fall darum nie gesehen.
    nenner_befunde = []
    if qm_relevante_rechnungen(invoices, profiles):
        nenner_befunde.append(
            ('Wohnflaeche', 'Umlage nach Wohnfläche', flaechen_pruefung(vorgang)[1]))
    if any(not r.wohnung_id and profiles.get(r.kategorie.id) == 'einheit' for r in invoices):
        nenner_befunde.append(
            ('Wohneinheiten', 'Umlage nach Wohneinheiten', einheiten_pruefung(vorgang)[1]))
    for kategorie, art_text, befunde in nenner_befunde:
        for status, message in befunde:
            checks.append({
                'category': kategorie,
                'meter_type': art_text,
                'meter_number': None,
                'meter_id': None,
                'apartment': vorgang.wohnung.name,
                'invoice_period': None,
                # no_data faerbt die Kachel im Frontend rot und blendet die
                # Zaehlerabweichungen aus, die es hier nicht gibt.
                'status': 'no_data',
                'blocking': status == 'blocker',
                'message': message,
                'r_start': None,
                'r_end': None,
                'start_offset_days': None,
                'end_offset_days': None,
                'reading_span_days': None,
                'target_days': None,
                'is_interpolated': False
            })

    # Luecken (F-115) und doppelte Tage (F-117) als Hinweis, nicht als
    # Sperre: eine Abrechnung bis zur Luecke ist ja der Vorschlag.
    hinweise = [('Rechnungen', 'Abdeckung', abdeckungs_warnung(
        vorgang, abdeckungsluecken(vorgang, invoices)))]
    hinweise += [('Rechnungen', 'Überschneidung', m)
                 for m in ueberschneidende_rechnungen(vorgang, invoices)]
    hinweise += [('Mieter', 'Überschneidung', m)
                 for m in ueberschneidende_mietverhaeltnisse(vorgang)]
    hinweise += [('Zähler', 'Stand', m) for m in fallende_staende(vorgang, invoices)]
    for kategorie, art_text, message in hinweise:
        if message:
            checks.append({
                'category': kategorie, 'meter_type': art_text,
                'meter_number': None, 'meter_id': None,
                'apartment': vorgang.wohnung.name, 'invoice_period': None,
                'status': 'warning', 'blocking': False, 'message': message,
                'r_start': None, 'r_end': None, 'start_offset_days': None,
                'end_offset_days': None, 'reading_span_days': None,
                'target_days': None, 'is_interpolated': False,
            })

    statuses = [c['status'] for c in checks]
    if 'warning' in statuses or 'no_data' in statuses:
        overall = 'warning'
    elif 'acceptable' in statuses:
        overall = 'acceptable'
    elif checks:
        overall = 'excellent'
    else:
        overall = 'no_meters'

    return {'overall': overall, 'checks': checks}
