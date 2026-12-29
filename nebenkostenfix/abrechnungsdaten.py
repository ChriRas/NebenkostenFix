"""Die Datenbeschaffung fuer den Rechenkern (NK-037).

Hier steht das Fragen, in ``rechenkern.py`` das Rechnen. Die Trennung ist der
ganze Zweck: solange beides ineinanderlag, brauchte jede Probe einen
Objektgraphen, eine Sitzung und ein Schema.

Der Lader holt in einem Zug alles, was eine Abrechnung braucht, und uebergibt
es als eingefrorenen ``Vorgang``. Was er einmal geholt hat, aendert sich
waehrend des Rechnens nicht mehr -- kein Nachladen im Hintergrund, keine
Abhaengigkeit davon, in welcher Reihenfolge der Kern seine Felder anfasst.

Er laedt bewusst etwas mehr als der knappste Fall braucht: alle Zaehler der
Immobilie samt Staenden, alle Mieter, alle Rechnungen des Zeitraums. Bei ein
bis fuenfzehn Einheiten sind das ein paar Dutzend Zeilen; dafuer verschwinden
die Abfragen, die vorher in der Umlageschleife standen und je Rechnung erneut
liefen.
"""

from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from nebenkostenfix.models import (
    Apartment,
    CostCategory,
    CostInvoice,
    Heizungsanlage as HeizungsanlageZeile,
    Meter,
    MeterReading,
    Payment,
    Tenant,
    TenantBillingReport,
    db,
)
from nebenkostenfix.haushalt import normiere as normiere_haushalt
from nebenkostenfix.heizung import ZWISCHENABLESUNG
from nebenkostenfix.nutzung import VORGABE as NUTZUNG_VORGABE
from nebenkostenfix.standardschluessel import abweichende_standards, wirksames_profil
from nebenkostenfix.zeitraum import grenze
from nebenkostenfix.rechenkern import (
    Beleg,
    CO2Erstattung,
    Heizungsanlage,
    Kategorie,
    Mieter,
    Rechnung,
    Stand,
    Vorgang,
    Wohnung,
    Zaehler,
    Zahlung,
)


def _als_datum(wert) -> date:
    """Nimmt ein date oder eine Zeichenkette im ISO-Format."""
    return wert if isinstance(wert, date) else datetime.strptime(wert, '%Y-%m-%d').date()


def _wohnung(apartment: Apartment) -> Wohnung:
    return Wohnung(
        id=apartment.id,
        name=apartment.name,
        qm=apartment.sqm,
        ist_aktiv=bool(apartment.is_active),
        # Die drei Stammdaten aus NK-045. ``or VORGABE`` faengt die Zeile
        # ab, die vor der Wanderung entstanden ist und noch NULL traegt --
        # in einer Sicherung, einem Import, einer Stichprobe.
        nutzungsart=apartment.nutzungsart or NUTZUNG_VORGABE,
        selbstversorger=bool(apartment.selbstversorger),
        eigennutzung=bool(apartment.eigennutzung),
        heizung_gmodg=bool(apartment.heizung_gmodg),
    )


def _co2_erstattung(antrag) -> CO2Erstattung:
    """Ein Erstattungsantrag nach § 6 Abs. 2 CO2KostAufG, wie der Kern ihn sieht."""
    return CO2Erstattung(
        id=antrag.id,
        liefer_beginn=antrag.liefer_beginn,
        liefer_ende=antrag.liefer_ende,
        emission_kg=Decimal(str(antrag.emission_kg)),
        kosten=Decimal(str(antrag.co2_kosten)),
        rechnungsdatum=antrag.rechnungsdatum,
        anzeige=antrag.anzeige_datum,
    )


def _mieter(tenant: Tenant) -> Mieter:
    """Ein Mietverhaeltnis, wie der Kern es sieht -- samt Haushaltshistorie.

    ``normiere_haushalt`` macht aus den ORM-Zeilen einfache Tupel. Das ist
    hier nicht nur Bequemlichkeit: der Rechenkern darf keine Datenbank
    sehen (NK-037), und eine lazy geladene Beziehung waere genau das.
    """
    return Mieter(
        id=tenant.id,
        name=tenant.name,
        einzug=tenant.move_in_date,
        # F-118: Der Vermieter traegt den letzten Miettag ein ("ausgezogen
        # am 30.09., der Nachmieter kommt am 01.10."). Der Kern rechnet mit
        # der Grenze dahinter (R-NUM-03); umgerechnet wird nur hier.
        auszug=grenze(tenant.move_out_date) if tenant.move_out_date else None,
        wohnung_id=tenant.apartment_id,
        haushaltsgroessen=normiere_haushalt(
            (h.gueltig_ab, h.personenanzahl) for h in tenant.haushaltsgroessen
        ),
    )


def _kategorie(category: CostCategory) -> Kategorie:
    return Kategorie(
        id=category.id,
        name=category.name,
        braucht_zaehler=bool(category.requires_meter),
        betrkv_nr=category.betrkv_nr,
    )


def _beleg(invoice: CostInvoice) -> Beleg:
    """Der Nachweis in beiden Formen, die der Altbestand kennt."""
    if invoice.document:
        return Beleg(
            dateiname=invoice.document.filename,
            pfad=invoice.document.document_path,
            seiten=invoice.document_pages,
        )
    return Beleg(pfad_alt=invoice.document_path)


def _rechnung(invoice: CostInvoice) -> Rechnung:
    return Rechnung(
        id=invoice.id,
        kategorie=_kategorie(invoice.category),
        betrag=invoice.amount,
        beginn=invoice.start_date,
        ende=invoice.end_date,
        wohnung_id=invoice.apartment_id,
        nummer=invoice.invoice_number,
        versorger_id=invoice.provider_id,
        versorger_name=invoice.provider.name if invoice.provider else None,
        # Das Datum des Belegs (NK-058). NULL heisst: keiner angegeben --
        # der Kern rechnet damit nicht, er weist es nur aus.
        rechnungsdatum=invoice.rechnungsdatum,
        beleg=_beleg(invoice),
        heizungsanlage_id=invoice.heizungsanlage_id,
        heizkostenart=invoice.heizkostenart,
        co2_kosten=invoice.co2_kosten,
        co2_emission_kg=invoice.co2_emission_kg,
        preis_ht=invoice.preis_ht,
        preis_nt=invoice.preis_nt,
        grundpreis=invoice.grundpreis,
        art_35a=invoice.art_35a,
        lohnanteil=invoice.lohnanteil,
        menge_kwh=invoice.menge_kwh,
    )


def _heizungsanlage(anlage: HeizungsanlageZeile) -> Heizungsanlage:
    return Heizungsanlage(
        id=anlage.id,
        name=anlage.name,
        versorgt=anlage.versorgt,
        verbrauchsanteil_prozent=anlage.verbrauchsanteil_prozent,
        sonderfall_70=bool(anlage.sonderfall_70),
        # Die Angaben des § 9 zur Warmwassertrennung (NK-050). Sie stehen an
        # der Anlage und gelten fuer den gerechneten Zeitraum -- wer einen
        # anderen Zeitraum rechnet, pflegt sie neu (F-35).
        warmwasser_weg=anlage.warmwasser_weg,
        warmwasser_kwh=anlage.warmwasser_kwh,
        warmwasser_volumen_m3=anlage.warmwasser_volumen_m3,
        warmwasser_temperatur_c=anlage.warmwasser_temperatur_c,
        brennstoff_menge=anlage.brennstoff_menge,
        heizwert_kwh=anlage.heizwert_kwh,
    )


def _staende(readings, auszugstage=frozenset()) -> tuple:
    """Die Staende in fester Reihenfolge -- Gleichstand eingeschlossen (NK-039).

    Zwei Ablesungen am selben Tag kommen beim Mieterwechsel vor: einmal fuer
    den Auszug, kurz darauf fuer den Einzug. Ohne die Kennung im Schluessel
    haengt ihre Reihenfolge daran, in welcher die Datenbank sie liefert.

    F-118: Eine Zwischenablesung am letzten Miettag ist die Uebergabe -- sie
    misst das Ende dieses Tages, also die Grenze am Tag danach, an der der
    Kern sie sucht.
    """
    return tuple(
        # ``art`` traegt die Ablesungsart mit (NK-051): nur der Stand zum
        # Datum eines Nutzerwechsels ist eine Zwischenablesung und misst die
        # Grenze zwischen zwei Mietverhaeltnissen.
        Stand(datum=(grenze(r.reading_date)
                     if r.ablesungsart == ZWISCHENABLESUNG
                     and r.reading_date in auszugstage else r.reading_date),
              wert=r.value, wert_nt=r.value_nt, art=r.ablesungsart)
        for r in sorted(readings, key=lambda r: (r.reading_date, r.id))
    )


def _zaehler(meter: Meter, readings, auszugstage=frozenset()) -> Zaehler:
    return Zaehler(
        id=meter.id,
        nummer=meter.meter_number,
        kategorie_id=meter.category_id,
        kategorie_name=meter.category.name if meter.category else '',
        # Die Nummer aus dem Katalog wandert mit (NK-121): die Einheit und
        # damit die Trennung § 7 / § 8 entscheidet sie, nicht der Name.
        kategorie_betrkv_nr=(meter.category.betrkv_nr
                             if meter.category else None),
        ist_hauptzaehler=bool(meter.is_main_meter),
        immobilie_id=meter.property_id,
        wohnung_id=meter.apartment_id,
        staende=_staende(readings, auszugstage),
        heizungsanlage_id=meter.heizungsanlage_id,
        ersetzt_id=meter.ersetzt_id,
        # Was das Geraet anzeigt (Phase 55). None heisst: die Kostenart
        # gibt es vor -- so steht es bei jedem Zaehler, den die Wanderung
        # nicht ausdruecklich anders eingetragen hat.
        einheit=meter.einheit,
        # R-HK-05: Auskunft fuer den Hinweis zur 3-%-Kuerzung.
        fernablesbar=meter.fernablesbar,
    )


def lade_zaehler(meter_id: int) -> Optional[Zaehler]:
    """Einen einzelnen Zaehler samt Staenden, oder None.

    Fuer den Weg, den die Oberflaeche direkt geht: ein Zaehler, ein Zeitraum,
    eine Auskunft ueber den Verbrauch -- ohne eine ganze Abrechnung.
    """
    meter = db.session.get(Meter, meter_id)
    if meter is None:
        return None
    readings = (
        MeterReading.query.filter_by(meter_id=meter_id)
        .order_by(MeterReading.reading_date, MeterReading.id)
        .all()
    )
    return _zaehler(meter, readings)


def _wasser_kategorie_id(prop_id: int) -> Optional[int]:
    """Die Kategorie des Frischwassers DIESER Immobilie (NK-055, D-56).

    Abwasser hat keinen eigenen Zaehler: gemessen wird, was an den
    Frischwasserzaehlern des Objekts hineingeht. Gesucht wird deshalb nur
    unter den Kostenarten, die an **dieser** Immobilie einen Zaehler haben
    -- die Suche ueber den Namen allein stammte aus der Engine und traf
    auch Kostenarten, die an keinem Zaehler des Objekts haengen oder deren
    Zaehler woanders haengen.

    Das Warmwasser scheidet aus: seine Zaehler messen den Warmwasseranteil
    des § 8 HeizkostenV (NK-050), nicht das Frischwasser, an dem die
    Abwasserkosten haengen. Dasselbe gilt fuer Schmutzwasser und
    Niederschlagswasser -- beides sind Abwasserposten, keine Messung des
    Frischwassers. Passen mehrere Kategorien (zwei Haeuser, zwei Namen),
    gewinnt die mit der kleinsten Kennung, also die aelteste; dass es bei
    jedem Lauf dieselbe ist, gehoert zu NK-039.
    """
    treffer = (CostCategory.query
               .join(Meter, Meter.category_id == CostCategory.id)
               .filter(Meter.property_id == prop_id,
                       CostCategory.name.ilike('%wasser%'),
                       CostCategory.name.notilike('%abwasser%'),
                       CostCategory.name.notilike('%schmutzwasser%'),
                       CostCategory.name.notilike('%niederschlag%'),
                       CostCategory.name.notilike('%warmwasser%'))
               .order_by(CostCategory.id)
               .first())
    return treffer.id if treffer else None


def _schnappschuss_zahlungen(bericht, beginn, ende) -> Counter:
    """Die Vorauszahlungen im Zeitraum, die eine Abrechnung angerechnet hat.

    Datum und Betrag aus dem Schnappschuss der gueltigen Version. Der
    Altbestand ohne Version oder ohne Zahlungen im Schnappschuss liefert
    nichts; was ausserhalb von ``beginn`` bis ``ende`` liegt, auch nicht.
    """
    angerechnet = Counter()
    version = bericht.aktuelle_version
    if version is None:
        return angerechnet
    for zahlung in (version.eingangsdaten or {}).get('zahlungen') or ():
        if zahlung.get('datum') and zahlung.get('betrag') is not None:
            datum = _als_datum(zahlung['datum'])
            if beginn <= datum <= ende:
                angerechnet[(datum, Decimal(str(zahlung['betrag'])))] += 1
    return angerechnet


def _schon_angerechnet(tenant_id, beginn, ende, vor_abrechnung_id=None):
    """Die Vorauszahlungen, die festgeschriebene Abrechnungen schon anrechnen.

    Teilabrechnungen je Kostenart sind erlaubt (R-FRIST-01), und jede zog
    frueher alle Vorauszahlungen des Zeitraums ab -- der Mieter bekam sie
    mehrfach gutgeschrieben. Jetzt zaehlt jede Vorauszahlung in genau einer
    Abrechnung: in der zuerst festgeschriebenen.

    Gelesen wird der Schnappschuss der gueltigen Version (R-DOC-02), nicht
    die heutige Datenbank: er sagt, welche Zahlungen die Abrechnung wirklich
    angerechnet hat. Der Schnappschuss kennt keine Kennung der Zahlung, nur
    Datum und Betrag; gezaehlt wird deshalb als Multimenge, zwei gleiche
    Zahlungen am selben Tag bleiben zwei. Der Altbestand ohne Version hat
    keinen Schnappschuss und zaehlt nicht mit.

    ``vor_abrechnung_id`` ist die Abrechnung, die gerade nachgerechnet wird
    (Korrektur, zweite PDF-Fassung): dann zaehlen nur die vor ihr
    festgeschriebenen, sonst faende sie ihre eigenen Zahlungen verbraucht.
    Ohne Kennung -- eine neue Abrechnung -- zaehlen alle.

    Liefert ``(frueher, spaeter, mehrfach)``: ``frueher`` sind die Zahlungen
    der vor ihr festgeschriebenen Abrechnungen, die diese nicht noch einmal
    anrechnet. ``spaeter`` sind beim Nachrechnen die der nach ihr
    festgeschriebenen; sie werden nicht ausgeschlossen -- die frühere
    Abrechnung hat Vorrang --, nur im Hinweis genannt. Gezaehlt wird nur
    dieses Mietverhaeltnis: ein Nachbar mit gleichem Betrag am selben Tag
    ist eine andere Zahlung.

    Je Datum und Betrag zaehlt die Hoechstzahl in einer einzelnen
    Abrechnung, nicht die Summe ueber alle: Dieselbe Zahlung kann in
    mehreren Schnappschuessen stehen (Altbestand vor dieser Regel, oder die
    Korrektur einer frueheren Teilabrechnung rechnet eine Zahlung wieder an,
    die eine spaetere schon hat). Zusammengezaehlt saehe der Abgleich mehr
    Zahlungen, als es gibt, und meldete die uebrigen als geaendert oder
    geloescht. ``mehrfach`` nennt je Datum und Betrag, wie viele Zahlungen
    in mehr als einer frueheren Abrechnung stehen -- fuer einen eigenen
    Hinweis.
    """
    abfrage = TenantBillingReport.query.filter(
        TenantBillingReport.tenant_id == tenant_id,
        TenantBillingReport.start_date <= ende,
        TenantBillingReport.end_date >= beginn,
    )
    frueher, spaeter, alle_frueher = Counter(), Counter(), Counter()
    for bericht in abfrage.order_by(TenantBillingReport.id).all():
        angerechnet = _schnappschuss_zahlungen(bericht, beginn, ende)
        if vor_abrechnung_id is None or bericht.id < vor_abrechnung_id:
            frueher |= angerechnet  # Hoechstzahl je Schluessel
            alle_frueher.update(angerechnet)
        elif bericht.id > vor_abrechnung_id:
            spaeter |= angerechnet
    # Ueber die Hoechstzahl hinaus angerechnet heisst: mehrfach. Mehr
    # Zahlungen, als es nach der Hoechstzahl gibt, koennen es nicht sein.
    mehrfach = Counter({
        schluessel: min(anzahl, alle_frueher[schluessel] - anzahl)
        for schluessel, anzahl in frueher.items()
        if alle_frueher[schluessel] > anzahl})
    return frueher, spaeter, mehrfach


def _zahlung(schluessel) -> Zahlung:
    datum, betrag = schluessel
    return Zahlung(datum=datum, betrag=betrag)


def offene_co2_erstattungen(tenant, zeitraum, vor_abrechnung_id=None,
                            heute=None) -> list:
    """Die Erstattungsantraege, die diese Abrechnung verrechnet.

    § 6 Abs. 2 CO2KostAufG: „mit der nächsten Abrechnung“. Das ist die erste
    Abrechnung, die nach der Anzeige erteilt wird -- gleich, ob die Anzeige
    im Abrechnungszeitraum liegt. Erteilt wird heute; ein Antrag mit
    spaeterem Anzeigedatum wartet.

    Wird eine festgesetzte Abrechnung nachgerechnet (``vor_abrechnung_id``:
    Korrektur, zweite Fassung), traegt sie genau die Antraege, die sie bei
    der Festsetzung verrechnet hat -- keinen, der seither offen ist; sonst
    aenderte sich eine alte Abrechnung durch einen neuen Antrag. Jede neue
    Abrechnung nimmt nur unverrechnete Antraege, auch wenn sie denselben
    Zeitraum hat (Teilabrechnung anderer Kostenarten).
    """
    if vor_abrechnung_id is not None:
        return [antrag for antrag in tenant.co2_erstattungen
                if antrag.verrechnet_in_id == vor_abrechnung_id]
    if heute is None:
        # Der Tag der Erteilung, wie der Vermieter ihn liest (Ortszeit);
        # die Uhr steht in ``zeit``, nicht im Lader.
        from nebenkostenfix import zeit
        heute = zeit.als_ortsdatum(zeit.jetzt_utc())
    return [antrag for antrag in tenant.co2_erstattungen
            if antrag.verrechnet_in_id is None and antrag.anzeige_datum <= heute]


def lade_vorgang(tenant_id, start_date, end_date, category_ids=None,
                 vor_abrechnung_id=None) -> Vorgang:
    """Alles, was die Abrechnung dieses Mieters braucht, in einem Zug.

    ``start_date`` und ``end_date`` werden auf das Mietverhaeltnis gestutzt:
    wer im Maerz einzieht, wird ab Maerz abgerechnet. Das gehoert hierher und
    nicht in den Kern, sonst muesste jede Probe es nachbauen.

    ``vor_abrechnung_id``: die festgeschriebene Abrechnung, die nachgerechnet
    wird; siehe ``_schon_angerechnet``.
    """
    tenant = db.session.get(Tenant, tenant_id)
    # Dass ein fehlender Mieter hier mit AttributeError endet, ist das
    # Verhalten der Engine. NK-037 aendert es nicht; die Routen in app.py
    # kommen nur mit einer Kennung aus der eigenen Liste hierher.
    apartment = tenant.apartment
    prop = apartment.property

    beginn = _als_datum(start_date)
    ende = _als_datum(end_date)
    zeitraum = (beginn, ende)
    if tenant.move_in_date > beginn:
        beginn = tenant.move_in_date
    if tenant.move_out_date and tenant.move_out_date < ende:
        ende = tenant.move_out_date

    wohnungen = sorted(prop.apartments, key=lambda a: a.id)
    wohnungs_ids = [a.id for a in wohnungen]

    mieter_der_immobilie = (
        Tenant.query.filter(Tenant.apartment_id.in_(wohnungs_ids)).order_by(Tenant.id).all()
        if wohnungs_ids else []
    )

    # Auszugstage je Wohnung: der Auszug nebenan verschiebt die Ablesung
    # dieser Wohnung nicht. Haus- und Hauptzaehler messen jeden Wechsel im
    # Haus (F-122) und bekommen alle Auszugstage.
    auszugstage: dict = {}
    for t in mieter_der_immobilie:
        if t.move_out_date:
            auszugstage.setdefault(t.apartment_id, set()).add(t.move_out_date)
    alle_auszugstage = frozenset().union(*auszugstage.values())

    rechnungen = CostInvoice.query.filter(
        CostInvoice.property_id == prop.id,
        CostInvoice.start_date <= ende,
        CostInvoice.end_date >= beginn,
    ).order_by(CostInvoice.id).all()
    # Die Einstufung gesondert versorgter Wohnungen (§ 5 Abs. 1 S. 2/S. 5
    # CO2KostAufG) gilt fuer den vereinbarten Zeitraum, nicht fuer das
    # gestutzte Mietfenster: dafuer die Rechnungen des ganzen Zeitraums.
    rechnungen_des_zeitraums = CostInvoice.query.filter(
        CostInvoice.property_id == prop.id,
        CostInvoice.start_date <= zeitraum[1],
        CostInvoice.end_date >= zeitraum[0],
    ).order_by(CostInvoice.id).all()

    # Die Umlage fragt nach Zaehlern der Immobilie (Haupt- und Unterzaehler)
    # und nach dem Zaehler dieser Wohnung. Beides in einem Zug.
    meters = Meter.query.filter(
        db.or_(Meter.property_id == prop.id, Meter.apartment_id == apartment.id)
    ).order_by(Meter.id).all()

    staende_je_zaehler = {}
    if meters:
        alle_staende = MeterReading.query.filter(
            MeterReading.meter_id.in_([m.id for m in meters])
        ).order_by(MeterReading.reading_date, MeterReading.id).all()
        for stand in alle_staende:
            staende_je_zaehler.setdefault(stand.meter_id, []).append(stand)

    # Die Anlagen der Immobilie. Ohne sie verteilt der Kern die Heizkosten
    # wie gewoehnliche Kostenarten -- genau das Verhalten vor NK-049.
    anlagen = HeizungsanlageZeile.query.filter(
        HeizungsanlageZeile.property_id == prop.id
    ).order_by(HeizungsanlageZeile.id).all()

    zahlungen = Payment.query.filter(
        Payment.tenant_id == tenant_id,
        Payment.type == 'Nebenkostenvorauszahlung',
        Payment.payment_date >= beginn,
        Payment.payment_date <= ende,
    ).order_by(Payment.payment_date, Payment.id).all()

    # Was eine andere Abrechnung schon angerechnet hat, rechnet diese nicht
    # noch einmal an (Teilabrechnungen je Kostenart).
    rest, spaeter, mehrfach = _schon_angerechnet(tenant_id, beginn, ende,
                                                 vor_abrechnung_id)
    offen, anderswo, auch_spaeter = [], [], []
    for z in zahlungen:
        schluessel = (z.payment_date, Decimal(str(z.amount)))
        if rest[schluessel] > 0:
            rest[schluessel] -= 1
            anderswo.append(z)
        else:
            offen.append(z)
            # Beim Nachrechnen: eine spaetere Teilabrechnung hat sie auch.
            if spaeter[schluessel] > 0:
                spaeter[schluessel] -= 1
                auch_spaeter.append(z)
    # Was der Schnappschuss nennt und die Datenbank nicht mehr hat: die
    # Zahlung wurde nach dem Festschreiben geaendert oder geloescht. ``rest``
    # traegt je Schluessel die Hoechstzahl einer einzelnen Abrechnung; was
    # davon uebrig ist, ist max(0, Hoechstzahl - Anzahl in der Datenbank).
    entfallen = sorted(rest.elements())
    standards = abweichende_standards()

    return Vorgang(
        mieter=_mieter(tenant),
        wohnung=_wohnung(apartment),
        immobilie_id=prop.id,
        immobilie_name=prop.name,
        beginn=beginn,
        ende=ende,
        wohnungen=tuple(_wohnung(a) for a in wohnungen),
        mieter_der_immobilie=tuple(_mieter(t) for t in mieter_der_immobilie),
        profile=wirksames_profil(tenant, standards),
        prozentanteile={p.category_id: p.percentage for p in tenant.cost_profiles
                       if p.billing_type == 'prozent'},
        profile_der_immobilie={
            t.id: wirksames_profil(t, standards) for t in mieter_der_immobilie},
        prozentanteile_der_immobilie={
            t.id: {p.category_id: p.percentage for p in t.cost_profiles
                   if p.billing_type == 'prozent'} for t in mieter_der_immobilie},
        heizkostenv_bestaetigungen=frozenset(
            (t.id, p.category_id) for t in mieter_der_immobilie for p in t.cost_profiles
            if p.billing_type == 'prozent' and p.heizkostenv_bestaetigt),
        rechnungen=tuple(_rechnung(i) for i in rechnungen),
        zaehler=tuple(_zaehler(m, staende_je_zaehler.get(m.id, []),
                               auszugstage.get(m.apartment_id, frozenset())
                               if m.apartment_id else alle_auszugstage)
                      for m in meters),
        zahlungen=tuple(Zahlung(datum=z.payment_date, betrag=z.amount) for z in offen),
        zahlungen_anderswo=tuple(Zahlung(datum=z.payment_date, betrag=z.amount)
                                 for z in anderswo),
        zahlungen_entfallen=tuple(_zahlung(s) for s in entfallen),
        zahlungen_mehrfach=tuple(_zahlung(s) for s in sorted(mehrfach.elements())),
        zahlungen_auch_spaeter=tuple(Zahlung(datum=z.payment_date, betrag=z.amount)
                                     for z in auch_spaeter),
        heizungsanlagen=tuple(_heizungsanlage(a) for a in anlagen),
        wasser_kategorie_id=_wasser_kategorie_id(prop.id),
        kategorien_filter=tuple(category_ids) if category_ids else None,
        abrechnungszeitraum=zeitraum,
        rechnungen_des_zeitraums=tuple(_rechnung(i) for i in rechnungen_des_zeitraums),
        co2_erstattungen=tuple(
            _co2_erstattung(a) for a in offene_co2_erstattungen(
                tenant, zeitraum, vor_abrechnung_id)),
    )
