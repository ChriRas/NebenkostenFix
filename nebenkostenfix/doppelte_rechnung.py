"""Wann zwei Rechnungen dieselbe sind.

Dieselbe Rechnung, zweimal erfasst, legt ihren Betrag zweimal um. Verboten
wird sie nicht: zwei gleiche Rechnungen kann es wirklich geben. Speichern,
Vorprüfung und Tabellenimport weisen nur darauf hin, und alle drei fragen
hier.

Gleich sind Haus, Kostenart, Wohnung (auch beide hausweit), Zeitraum und
Betrag. Heizungsanlage und Heizposten zählen mit, wie im Rechenkern:
Brennstoff und Wartung einer Anlage sind zwei Rechnungen. Verschiedene
Rechnungsnummern heißen verschiedene Rechnungen; fehlt die Nummer bei einer,
passt sie zu jeder.

Das Modul hängt nur an ``geld`` und ``models``, damit ``app`` und
``tabellenimport`` es ohne Zirkelimport nutzen können.
"""

from __future__ import annotations

from nebenkostenfix.geld import runde, text as geld_text


def _nummer(rechnung) -> str:
    return (rechnung.invoice_number or '').strip().casefold()


def _schluessel(rechnung) -> tuple:
    """Alles außer der Nummer. Gerundet wie die Spalte ``Geld`` es speichert."""
    return (rechnung.property_id, rechnung.category_id, rechnung.apartment_id,
            rechnung.start_date, rechnung.end_date, runde(rechnung.amount),
            rechnung.heizungsanlage_id, rechnung.heizkostenart or None)


def gleiche_im_bestand(rechnung) -> list:
    """Die gespeicherten Rechnungen, die dieser gleichen; sie selbst zählt nicht.

    ``rechnung`` braucht nur die Felder von ``CostInvoice`` und muss nicht
    gespeichert sein.
    """
    from nebenkostenfix.models import CostInvoice
    kandidaten = CostInvoice.query.filter_by(
        property_id=rechnung.property_id, category_id=rechnung.category_id,
        start_date=rechnung.start_date, end_date=rechnung.end_date,
    ).order_by(CostInvoice.id).all()
    schluessel, nummer = _schluessel(rechnung), _nummer(rechnung)
    return [r for r in kandidaten
            if r.id != rechnung.id and _schluessel(r) == schluessel
            and (not nummer or _nummer(r) in ('', nummer))]


def gruppen(rechnungen) -> list[list]:
    """Die Rechnungen, die mehrfach vorkommen, je Gruppe eine Liste."""
    je_schluessel: dict = {}
    for r in rechnungen:
        je_schluessel.setdefault(_schluessel(r), {}).setdefault(_nummer(r), []).append(r)
    ergebnis = []
    for je_nummer in je_schluessel.values():
        # Eine ohne Nummer passt zu jeder und verbindet damit alle.
        teile = ([[r for teil in je_nummer.values() for r in teil]] if '' in je_nummer
                 else je_nummer.values())
        ergebnis += [sorted(teil, key=lambda r: r.id) for teil in teile if len(teil) > 1]
    return ergebnis


def beschreibung(rechnung) -> str:
    """„Grundsteuer, Nr. 4711, 01.01.2025–31.12.2025, 1.200,00 €“."""
    nummer = (rechnung.invoice_number or '').strip()
    return (f"{rechnung.category.name}, {f'Nr. {nummer}' if nummer else 'ohne Nummer'}, "
            f'{rechnung.start_date:%d.%m.%Y}–{rechnung.end_date:%d.%m.%Y}, '
            f'{geld_text(rechnung.amount)}')


def meldung(vorhandene) -> str:
    """Der Hinweis zu den Treffern aus ``gleiche_im_bestand``, sonst leer."""
    if not vorhandene:
        return ''
    weitere = len(vorhandene) - 1
    return (f'Eine gleiche Rechnung gibt es schon: {beschreibung(vorhandene[0])}'
            + (f' (und {weitere} weitere)' if weitere else '')
            + '. Sind beide gespeichert, wird der Betrag doppelt abgerechnet.')
