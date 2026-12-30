"""Welcher Abrechnungszeitraum passt für diesen Mieter -- und warum (NK-186).

Befund auf 6061: Mieter 3 zieht am 30.09.2026 aus. Abgerechnet wurde
01.09.2025–30.09.2026, aber die Rechnungen für 2026 fehlen noch zum Teil:
ein Guthaben, das nur aus fehlenden Rechnungen entstand. Sinnvoll wäre
01.09.2025–31.12.2025 gewesen, den Rest später. Das soll die App selbst
vorschlagen und den Vorschlag begründen.

Die Regeln, in dieser Reihenfolge:

1. **Beginn** -- der Tag nach der letzten Abrechnung, sonst der Einzug.
2. **Ziel** -- das Ende des Abrechnungsjahres des Hauses, in dem der Beginn
   liegt (D-114: eingestellt am Haus, sonst wie die bisherigen Abrechnungen,
   sonst das Kalenderjahr); zieht der Mieter vorher aus, sein letzter
   Miettag. So bleibt der Zeitraum innerhalb der zwölf Monate des
   § 556 Abs. 3 BGB.
3. **Noch nicht vorbei** -- liegt das Ziel nach heute, gibt es keinen
   Vorschlag.
4. **Rechnungen** -- fehlt für eine Kostenart ab einem Tag die Rechnung,
   endet der Vorschlag am Tag davor.
   **Anfang** -- eine Lücke vor dem ersten Rechnungstag einer Kostenart
   sperrt den Vorschlag, sobald die Kostenart im Abrechnungsjahr davor
   eine Rechnung hatte, auch eine kürzere. Nur ohne jede Rechnung im Jahr
   davor sagt der Vorschlag stattdessen die Teilabdeckung dazu:
   Eine Rechnung je Kalenderjahr in einem Haus, das ab 01.04. abrechnet,
   beginnt mitten im Abrechnungsjahr (etwa die Schornsteinreinigung), und
   sperrte vorher jeden Vorschlag. Eine Lücke nach dem letzten
   Rechnungstag kürzt dagegen weiter: Ohne Vorjahr im Bestand sieht eine
   noch fehlende Rechnung des neuen Jahres genauso aus, und vor ihr soll
   der Vorschlag gerade schützen.
5. **Vorjahr** -- hatte eine Kostenart im Jahr vor dem Beginn eine
   Rechnung, im Zeitraum aber keine, sagt der Vorschlag es dazu. Er endet
   deshalb nicht früher: Ob die Rechnung noch kommt, weiß nur der Vermieter
   (auf 6061: der Schornsteinfeger von 2024).
   **Kostenprofil** -- ebenso jede Kostenart, die ein Mieter des Hauses im
   Zeitraum laut Kostenprofil umlegt, die aber keine Rechnung für das
   ganze Haus oder diese Wohnung hat; alle zusammen in einem Grund, der sie
   aufzählt. Vorjahr und Kostenprofil zusammen sind die Soll-Liste; „decken
   den ganzen Zeitraum ab“ heißt es nur, wenn sie vollständig belegt ist.
   Vorher zählte eine Kostenart ganz ohne Rechnung nicht als fehlend, denn
   ``abdeckungsluecken`` meldet nur Kostenarten mit Rechnung.
6. **Keine Rechnung** -- liegt für den Zeitraum keine Rechnung für das ganze
   Haus oder diese Wohnung vor, gibt es keinen Vorschlag (F-126: eine leere
   Menge hat keine Lücke, und der Vorschlag sagte „decken den ganzen Zeitraum
   ab“). Rechnungen nur für andere Wohnungen zählen nicht, der Grund sagt das.
   Liegen für das ganze Haus oder diese Wohnung nur Rechnungen vor, deren
   Kostenart der Mieter laut Kostenprofil nicht trägt („ignoriert“), sagt
   der Grund das und nennt die Kostenarten.
7. **Heizungsstand** -- hat ein Wärmezähler der Wohnung oder des Hauses
   keinen Stand innerhalb einer Woche um das Ende, nennt der Vorschlag die
   nächste Ablesung. Abrechnen geht trotzdem; die App schätzt dann nach
   Gradtagszahlen (D-115).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

from nebenkostenfix.abrechnungsdaten import lade_vorgang
from nebenkostenfix.frist import frist_ende
from nebenkostenfix.rechenkern import (abdeckungsluecken, abrechnungsart_von,
                                       ist_heizwaermezaehler)
from nebenkostenfix.validation import EingabeFehler

EIN_TAG = timedelta(days=1)
#: So weit darf die Ablesung vom Stichtag liegen, ohne dass der Vorschlag es sagt.
NAHE = 7


def _d(tag: date) -> str:
    return tag.strftime('%d.%m.%Y')


def _ohne(gruende: list) -> dict:
    return {'beginn': None, 'ende': None, 'gruende': gruende}


def _ein_jahr(start: date, danach: date) -> bool:
    """Liegen genau zwölf Monate zwischen ``start`` und ``danach``?"""
    return (danach.year - start.year) * 12 + danach.month - start.month == 12 \
        and danach.day == start.day


def jahresbeginn(prop) -> tuple[int, int, str]:
    """(Monat, Tag, Quelle) des Abrechnungsjahres eines Hauses (D-114).

    Quelle ``feld``: am Haus eingestellt. ``abrechnungen``: so endeten die
    bisherigen Abrechnungen des Hauses über genau zwölf Monate, ein Auszug
    zählt nicht mit. Eine kürzere Abrechnung sagt über den Takt nichts: Sie
    endet etwa früher, weil die Rechnungen fehlten (Copilot-Review zu PR #25).
    ``vorgabe``: der 01.01.
    """
    from nebenkostenfix.models import Apartment, Tenant, TenantBillingReport

    if prop.abrechnungsjahr_beginn:
        monat, tag = map(int, prop.abrechnungsjahr_beginn.split('-'))
        return monat, tag, 'feld'
    zeitraeume = (TenantBillingReport.query.join(Tenant).join(Apartment)
                  .filter(Apartment.property_id == prop.id)
                  .with_entities(TenantBillingReport.start_date, TenantBillingReport.end_date,
                                 Tenant.move_out_date).all())
    tage = [ende + EIN_TAG for start, ende, auszug in zeitraeume
            if ende != auszug and _ein_jahr(start, ende + EIN_TAG)]
    if not tage:
        return 1, 1, 'vorgabe'
    anzahl = Counter((t.month, t.day) for t in tage)
    # Der häufigste Beginn; bei Gleichstand der jüngste.
    bester = max(tage, key=lambda t: (anzahl[(t.month, t.day)], t))
    if (bester.month, bester.day) == (2, 29):
        return 3, 1, 'abrechnungen'
    return bester.month, bester.day, 'abrechnungen'


def jahresbeginn_aus_text(text: str | None) -> str | None:
    """'TT.MM.' aus dem Formular als 'MM-TT'; leer heißt: ableiten."""
    if not text or not text.strip():
        return None
    treffer = re.fullmatch(r'\s*(\d{1,2})\.(\d{1,2})\.?\s*', text)
    try:
        # Ein Jahr ohne 29. Februar: das Abrechnungsjahr beginnt jedes Jahr am selben Tag.
        tag = date(2025, int(treffer[2]), int(treffer[1])) if treffer else None
    except ValueError:
        tag = None
    if tag is None:
        raise EingabeFehler('Das Abrechnungsjahr beginnt an einem Tag wie 01.04. '
                            '(Tag und Monat, der 29.02. geht nicht).', 'abrechnungsjahr_beginn')
    return f'{tag.month:02d}-{tag.day:02d}'


def jahresbeginn_text(monat: int, tag: int) -> str:
    return f'{tag:02d}.{monat:02d}.'


def _jahresende(beginn: date, monat: int, tag: int) -> date:
    """Letzter Tag des Abrechnungsjahres, in dem ``beginn`` liegt."""
    start = date(beginn.year, monat, tag)
    if start > beginn:
        start = date(beginn.year - 1, monat, tag)
    return date(start.year + 1, monat, tag) - EIN_TAG


def fristbezug(t, start: date, ende: date) -> date:
    """Der Tag, ab dem die Abrechnungsfrist für ``start`` bis ``ende`` läuft.

    § 556 Abs. 3 S. 2 BGB meint das Ende des Abrechnungszeitraums, und der
    gehört zum Haus: Endet die Abrechnung mit dem Auszug, zählt das Ende des
    Abrechnungsjahres. In allen anderen Fällen bleibt es bei ``ende``, auch
    über einen Jahreswechsel hinweg -- für den älteren Teil liefe die Frist
    sonst zu lang.
    """
    if ende != t.move_out_date:
        return ende
    monat, tag, _ = jahresbeginn(t.apartment.property)
    return max(ende, _jahresende(start, monat, tag))


def abgerechnet_bis(t) -> date | None:
    """Bis wann dieser Mieter abgerechnet ist (F-127).

    Das Spaetere aus dem Ende seiner letzten Abrechnung und dem Feld
    ``last_billed_until``, das von Hand gepflegt wird, etwa fuer Jahre vor der
    App. Liste, Uebersicht, Vorschlaege und Zeitraumvorschlag fragen alle hier.
    """
    from nebenkostenfix.models import TenantBillingReport

    letzte = (TenantBillingReport.query.filter_by(tenant_id=t.id)
              .order_by(TenantBillingReport.end_date.desc()).first())
    return max(filter(None, (letzte and letzte.end_date, t.last_billed_until)), default=None)


def naechster_zeitraum(t) -> dict | None:
    """Regel 1 und 2: ``{'beginn', 'ziel', 'abgerechnet', 'jahr'}`` des nächsten Zeitraums.

    ``abgerechnet`` ist ``None``, wenn der Beginn der Einzug ist; ``jahr`` ist
    (Monat, Tag, Quelle) aus :func:`jahresbeginn`. ``None``, wenn das
    Mietverhältnis bis zum Auszug abgerechnet ist. Fällig ist der Zeitraum ab
    dem Tag ``ziel`` (Regel 3) -- Vorschlag und Übersicht fragen beide hier.
    """
    abgerechnet = abgerechnet_bis(t)
    if not (abgerechnet and abgerechnet >= t.move_in_date):
        abgerechnet = None
    beginn = abgerechnet + EIN_TAG if abgerechnet else t.move_in_date
    auszug = t.move_out_date
    if auszug and auszug < beginn:
        return None
    jahr = jahresbeginn(t.apartment.property)
    jahresende = _jahresende(beginn, jahr[0], jahr[1])
    ziel = auszug if auszug and auszug <= jahresende else jahresende
    return {'beginn': beginn, 'ziel': ziel, 'abgerechnet': abgerechnet, 'jahr': jahr}


def im_profil_umgelegt(property_id: int, beginn: date, ende: date) -> list:
    """Die Kostenarten, die ein Mieter des Hauses laut Kostenprofil umlegt.

    Gezählt werden die Mieter, die zwischen ``beginn`` und ``ende`` dort
    wohnen; ein längst ausgezogener bestimmt nicht, was heute fehlt. Ein
    Profil auf „Wird diesem Mieter nicht berechnet“ (``ignoriert``) zählt
    nicht. Ob die Kostenart den einen Mieter trifft, entscheidet danach
    dessen eigenes Profil.
    """
    from nebenkostenfix.models import (Apartment, CostCategory, Tenant, TenantCostProfile,
                                       db)

    return (CostCategory.query
            .join(TenantCostProfile, TenantCostProfile.category_id == CostCategory.id)
            .join(Tenant, Tenant.id == TenantCostProfile.tenant_id)
            .join(Apartment, Apartment.id == Tenant.apartment_id)
            .filter(Apartment.property_id == property_id,
                    TenantCostProfile.billing_type != 'ignoriert',
                    Tenant.move_in_date <= ende,
                    db.or_(Tenant.move_out_date.is_(None), Tenant.move_out_date >= beginn))
            .distinct().all())


def _und(teile: list) -> str:
    """A, B und C."""
    return teile[0] if len(teile) == 1 else f'{", ".join(teile[:-1])} und {teile[-1]}'


def _aufzaehlung(namen: list) -> str:
    """„A“, „B“ und „C“."""
    return _und([f'„{n}“' for n in namen])


def _davor_mit_rechnung(vorgang, monat: int, tag: int) -> set:
    """Die Kostenarten mit einer Rechnung im Abrechnungsjahr vor dem Zeitraum.

    Das Abrechnungsjahr davor ist das des Hauses vor dem, in dem der Zeitraum
    beginnt. Es zählt jede Rechnung für das ganze Haus oder diese Wohnung, die
    mindestens einen Tag jenes Jahres trifft, auch eine mit Lücke: Hatte die
    Kostenart dort eine Rechnung, fehlt die des Zeitraums wirklich.
    """
    from nebenkostenfix.models import CostInvoice, db

    # Der erste Tag des Abrechnungsjahres, in dem der Zeitraum beginnt.
    jahr = date((_jahresende(vorgang.beginn, monat, tag) + EIN_TAG).year - 1, monat, tag)
    davor_beginn, davor_ende = date(jahr.year - 1, monat, tag), jahr - EIN_TAG
    return {r.category.name for r in CostInvoice.query.filter(
        CostInvoice.property_id == vorgang.immobilie_id,
        CostInvoice.start_date <= davor_ende,
        CostInvoice.end_date >= davor_beginn,
        db.or_(CostInvoice.apartment_id.is_(None),
               CostInvoice.apartment_id == vorgang.wohnung.id)).all()}


def _geduldet_hinweis(eintraege: list, ohne: list) -> str:
    """Ein Grund für alle Kostenarten, deren Lücke am Anfang nicht zählt.

    ``eintraege`` sind die im vorgeschlagenen Zeitraum nur teilweise belegten;
    jede andere Lücke dieser Kostenarten kürzt den Vorschlag, dort bleibt also
    genau die am Anfang. ``ohne`` sind die Namen derer, deren erste Rechnung
    erst nach dem gekürzten Ende beginnt.
    """
    saetze = []
    teile = [f'„{e["kategorie"]}“ ({e["tage"]} von {e["von_tagen"]} Tagen, es fehlt '
             f'{_d(e["luecken"][0][0])}–{_d(e["luecken"][0][1])})' for e in eintraege]
    if teile:
        saetze.append(f'Nur teilweise belegt {"ist" if len(teile) == 1 else "sind"} '
                      f'{_und(teile)}.')
    if ohne:
        saetze.append(f'{_aufzaehlung(ohne)} {"hat" if len(ohne) == 1 else "haben"} im '
                      'vorgeschlagenen Zeitraum keine Rechnung.')
    if len(teile) + len(ohne) == 1:
        davor = 'Im Abrechnungsjahr davor hatte die Kostenart keine Rechnung'
    else:
        davor = 'Im Abrechnungsjahr davor hatten diese Kostenarten keine Rechnung'
    return (f'{" ".join(saetze)} {davor}, deshalb gilt das nicht als fehlende Rechnung. '
            'Kommt für diese Tage doch noch eine, warten Sie mit der Abrechnung.')


def _soll_hinweis(namen: list, eigenes: dict) -> str:
    """Ein Grund für alle Kostenarten aus dem Kostenprofil ohne Rechnung.

    Ein einmal gespeichertes Kostenprofil hat eine Zeile je Kostenart; je
    Kostenart ein eigener Grund wäre eine lange Liste. ``eigenes`` sagt je
    Name, ob das Profil dieses Mieters sie umlegt oder nur das eines anderen
    Mieters im Haus; dann gilt für diesen Mieter die Vorgabe Wohnfläche.
    Eine Rechnung nur für eine andere Wohnung zählt nicht, deshalb nennt der
    Grund das ganze Haus und diese Wohnung.
    """
    selbst = [n for n in namen if eigenes[n]]
    nachbar = [n for n in namen if not eigenes[n]]
    if not nachbar:
        woher = 'Laut seinem Kostenprofil zahlt der Mieter daran einen Anteil.'
    elif not selbst:
        woher = ('Andere Mieter im Haus zahlen laut ihrem Kostenprofil daran einen Anteil; '
                 'dieser Mieter hat dafür kein eigenes Kostenprofil und zahlt deshalb nach '
                 'Wohnfläche mit.')
    else:
        woher = (f'An {_aufzaehlung(selbst)} zahlt der Mieter laut seinem Kostenprofil einen '
                 f'Anteil. An {_aufzaehlung(nachbar)} zahlt er nach Wohnfläche mit: Dafür hat '
                 'er kein eigenes Kostenprofil, aber andere Mieter im Haus.')
    if len(namen) == 1:
        schluss = ('Kommt die Rechnung noch, warten Sie mit der Abrechnung. Fällt die Kostenart '
                   'nicht an, stellen Sie sie im Kostenprofil dieses Mieters auf „Wird diesem '
                   'Mieter nicht berechnet“.')
    else:
        schluss = ('Kommt eine Rechnung noch, warten Sie mit der Abrechnung. Fällt eine dieser '
                   'Kostenarten nicht an, stellen Sie sie im Kostenprofil dieses Mieters auf '
                   '„Wird diesem Mieter nicht berechnet“.')
    return (f'Für {_aufzaehlung(namen)} ist im Zeitraum noch keine Rechnung für das ganze Haus '
            f'oder diese Wohnung erfasst. {woher} {schluss}')


def _nur_ignoriert_hinweis(beginn: date, ziel: date, ignoriert: list) -> str:
    """Der Grund, wenn im Zeitraum nur Rechnungen liegen, die der Mieter nicht trägt.

    ``ignoriert`` sind die Rechnungen für das ganze Haus oder diese Wohnung,
    deren Kostenart im Kostenprofil des Mieters auf „Wird diesem Mieter nicht
    berechnet“ steht. „Keine Rechnung erfasst“ stimmte dann nicht: Die
    Rechnungsliste zeigt sie. Die Zahl der Rechnungen bestimmt „ist … wird“
    oder „sind … werden“, die Zahl der Kostenarten „steht“ oder „stehen“.
    """
    namen = sorted({r.kategorie.name for r in ignoriert})
    if len(ignoriert) == 1:
        erfasst = ('ist nur eine Rechnung für das ganze Haus oder diese Wohnung erfasst, '
                   'die diesem Mieter nicht berechnet wird')
    else:
        erfasst = ('sind nur Rechnungen für das ganze Haus oder diese Wohnung erfasst, '
                   'die diesem Mieter nicht berechnet werden')
    steht = 'steht' if len(namen) == 1 else 'stehen'
    return (f'Für {_d(beginn)}–{_d(ziel)} {erfasst}: {_aufzaehlung(namen)} {steht} in seinem '
            'Kostenprofil auf „Wird diesem Mieter nicht berechnet“. Erfassen Sie die übrigen '
            'Rechnungen, dann schlägt die App den Zeitraum vor.')


def vorschlag(tenant_id: int, heute: date) -> dict:
    """``{'beginn', 'ende', 'gruende'}``; ohne Vorschlag sind beide ``None``."""
    from nebenkostenfix.models import CostInvoice, Tenant, TenantBillingReport, db

    t = db.session.get(Tenant, tenant_id)
    gruende = []

    auszug = t.move_out_date
    zeitraum = naechster_zeitraum(t)
    if zeitraum is None:
        return _ohne([f'Das Mietverhältnis ist bis zum Auszug am {_d(auszug)} abgerechnet.'])
    beginn, ziel, abgerechnet = zeitraum['beginn'], zeitraum['ziel'], zeitraum['abgerechnet']
    monat, tag, quelle = zeitraum['jahr']
    if abgerechnet:
        gruende.append(f'Abgerechnet ist bis {_d(abgerechnet)}, '
                       f'weiter geht es ab {_d(beginn)}.')
    else:
        gruende.append(f'Noch keine Abrechnung: Beginn ist der Einzug am {_d(beginn)}.')

    if ziel == auszug:
        gruende.append(f'Der letzte Miettag ist der {_d(auszug)}.')
    elif (monat, tag) == (1, 1):
        gruende.append('Abgerechnet wird je Kalenderjahr, höchstens zwölf Monate '
                       '(§ 556 Abs. 3 BGB).')
    else:
        woher = {'feld': 'so eingestellt am Haus',
                 'abrechnungen': 'wie die bisherigen Abrechnungen des Hauses'}[quelle]
        gruende.append(f'Das Abrechnungsjahr beginnt am {jahresbeginn_text(monat, tag)} '
                       f'({woher}), höchstens zwölf Monate (§ 556 Abs. 3 BGB).')
    if ziel > heute:
        return _ohne(gruende + [f'Der Zeitraum läuft noch bis {_d(ziel)}. '
                                'Abrechnen lässt er sich erst danach.'])

    vorgang = lade_vorgang(t.id, beginn, ziel)

    def zaehlt(kategorie):
        return abrechnungsart_von(vorgang.profile, kategorie) != 'ignoriert'

    rechnungen = [r for r in vorgang.rechnungen if zaehlt(r.kategorie)
                  and (not r.wohnung_id or r.wohnung_id == vorgang.wohnung.id)]
    luecken = abdeckungsluecken(vorgang, rechnungen)
    # Regel 4, Anfang: Eine Lücke ab dem ersten Tag zählt nur, wenn die
    # Kostenart im Abrechnungsjahr davor irgendeine Rechnung hatte.
    am_anfang = {e['kategorie'] for e in luecken if e['luecken'][0][0] <= beginn}
    geduldet = am_anfang - _davor_mit_rechnung(vorgang, monat, tag) if am_anfang else set()
    fehlt_ab = {}
    for e in luecken:
        zaehlende = e['luecken'][1:] if e['kategorie'] in geduldet else e['luecken']
        if zaehlende:
            fehlt_ab[e['kategorie']] = zaehlende[0][0]
    im_zeitraum = {r.kategorie.name for r in rechnungen}
    vorjahr = CostInvoice.query.filter(
        CostInvoice.property_id == vorgang.immobilie_id,
        CostInvoice.end_date >= beginn - timedelta(days=365),
        CostInvoice.end_date < beginn,
        db.or_(CostInvoice.apartment_id.is_(None),
               CostInvoice.apartment_id == vorgang.wohnung.id)).all()
    ohne_rechnung = sorted({r.category.name for r in vorjahr
                            if r.category.name not in im_zeitraum and zaehlt(r.category)})
    # Die Soll-Liste: was im Vorjahr schon genannt ist, steht hier nicht noch einmal.
    soll = {k.name: k.id in vorgang.profile
            for k in im_profil_umgelegt(vorgang.immobilie_id, beginn, ziel) if zaehlt(k)}
    profil_ohne_rechnung = sorted(set(soll) - im_zeitraum - set(ohne_rechnung))

    if not rechnungen:
        ignoriert = [r for r in vorgang.rechnungen if not zaehlt(r.kategorie)
                     and (not r.wohnung_id or r.wohnung_id == vorgang.wohnung.id)]
        if ignoriert:
            return _ohne(gruende + [_nur_ignoriert_hinweis(beginn, ziel, ignoriert)])
        # Rechnungen nur für andere Wohnungen zählen nicht; „keine Rechnung
        # erfasst“ allein stimmte dann nicht, die Rechnungsliste zeigt sie.
        return _ohne(gruende + [f'Für {_d(beginn)}–{_d(ziel)} ist noch keine Rechnung für '
                                'das ganze Haus oder diese Wohnung erfasst. Erfassen Sie '
                                'die Rechnungen, dann schlägt die App den Zeitraum vor.'])
    if fehlt_ab:
        erster = min(fehlt_ab.values())
        namen = ', '.join(f'„{n}“' for n in sorted(fehlt_ab) if fehlt_ab[n] == erster)
        if erster <= beginn:
            return _ohne(gruende + [f'Für {namen} liegt ab {_d(beginn)} noch keine '
                                    'Rechnung vor. Abrechnen, sobald sie da ist.'])
        ende = erster - EIN_TAG
        gruende.append(f'Ab {_d(erster)} fehlt die Rechnung für {namen}. '
                       f'Deshalb endet der Vorschlag am {_d(ende)}.')
    else:
        ende = ziel
    # Die geduldeten Kostenarten, gemessen am vorgeschlagenen Zeitraum: Endet
    # er früher, zählen auch nur dessen Tage. Beginnt die erste Rechnung erst
    # nach dem gekürzten Ende, meldet abdeckungsluecken die Kostenart nicht
    # mehr; genannt wird sie trotzdem.
    teilweise = [e for e in abdeckungsluecken(replace(vorgang, ende=ende), rechnungen)
                 if e['kategorie'] in geduldet] if geduldet else []
    geduldet_ohne = sorted(geduldet - {e['kategorie'] for e in teilweise})
    if teilweise or geduldet_ohne:
        gruende.append(_geduldet_hinweis(teilweise, geduldet_ohne))
    if not fehlt_ab:
        if teilweise:
            if im_zeitraum - {e['kategorie'] for e in teilweise}:
                gruende.append('Die übrigen Kostenarten mit Rechnung sind für den ganzen '
                               'Zeitraum belegt.')
        else:
            # F-126: neben dem Vorjahreshinweis wäre „decken ab“ ein Widerspruch,
            # ebenso neben einer Kostenart aus dem Profil ohne jede Rechnung.
            gruende.append('Die vorhandenen Rechnungen decken den ganzen Zeitraum ab.'
                           if not (ohne_rechnung or profil_ohne_rechnung)
                           else 'Jede Kostenart mit Rechnung ist für den ganzen Zeitraum '
                                'belegt.')
    if ohne_rechnung:
        if len(ohne_rechnung) == 1:
            vorjahr_satz = ('gab es im Jahr davor eine Rechnung, für diesen Zeitraum noch '
                            'nicht. Kommt sie noch')
        else:
            vorjahr_satz = ('gab es im Jahr davor Rechnungen, für diesen Zeitraum noch '
                            'nicht. Kommen sie noch')
        gruende.append(f'Für {_aufzaehlung(ohne_rechnung)} {vorjahr_satz}, warten Sie mit der '
                       'Abrechnung; sonst fehlen diese Kosten.')
    if profil_ohne_rechnung:
        gruende.append(_soll_hinweis(profil_ohne_rechnung, soll))

    for z in sorted(vorgang.zaehler, key=lambda z: z.nummer or ''):
        if not (ist_heizwaermezaehler(z) and z.staende
                and (z.wohnung_id == vorgang.wohnung.id or z.ist_hauptzaehler)):
            continue
        tage = [s.datum for s in z.staende]
        if min(abs((d - ende).days) for d in tage) > NAHE:
            # „nächste“ läse sich als „folgende“, auch wenn die nächstgelegene davor liegt.
            davor = max((d for d in tage if d <= ende), default=None)
            danach = min((d for d in tage if d > ende), default=None)
            stand = ', '.join(t for t in (davor and f'die letzte davor ist vom {_d(davor)}',
                                          danach and f'die erste danach vom {_d(danach)}') if t)
            gruende.append(f'Der Wärmezähler {z.nummer} hat um den {_d(ende)} keine Ablesung, '
                           f'{stand}. Lesen Sie zum {_d(ende)} ab, dann rechnet die Abrechnung '
                           'genau; sonst schätzt sie nach Gradtagszahlen.')

    rest_bis = auszug if auszug and auszug > ende else None
    if rest_bis:
        gruende.append(f'Den Rest bis zum Auszug ({_d(ende + EIN_TAG)}–{_d(rest_bis)}) '
                       'rechnen Sie getrennt ab, sobald die Rechnungen da sind.')
    elif not auszug and ende < ziel:
        gruende.append(f'Den Rest ab {_d(ende + EIN_TAG)} rechnen Sie mit dem '
                       'nächsten Zeitraum ab.')
    gruende.append(f'Zustellen bis spätestens {_d(frist_ende(fristbezug(t, beginn, ende)))} '
                   '(§ 556 Abs. 3 BGB).')
    return {'beginn': beginn.isoformat(), 'ende': ende.isoformat(), 'gruende': gruende}
