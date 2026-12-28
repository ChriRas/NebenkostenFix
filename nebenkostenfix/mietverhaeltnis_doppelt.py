"""Wann zwei Mietverhältnisse einer Wohnung gleichzeitig laufen.

Fehlt beim Vormieter das Auszugsdatum, zahlen er und der Nachmieter dieselben
Tage. Verboten wird das nicht: getrennte Verträge in einer Wohnung (WG) gibt es
wirklich. Speichern und Vorprüfung weisen nur darauf hin.

Gezählt wird wie im Rechenkern, halboffen (``zeitraum``). Zwei Sorten Mieter
kommen hier vorbei: Die Zeile aus der Datenbank trägt in ``move_out_date`` den
letzten Miettag (F-118), der ``Mieter`` des Rechenkerns in ``auszug`` schon die
Grenze.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from itertools import combinations

from nebenkostenfix.rechenkern import ueberschneidende_mietverhaeltnisse
from nebenkostenfix.zeitraum import grenze, letzter_tag, mietende, tage

#: Statt des Namens, wenn das Mietverhältnis gelöscht und nur noch zur
#: Aufbewahrung gespeichert ist (``gesperrt_bis``).
GESPERRT = 'ein gelöschter Mieter'


def _gemeinsam(a, b):
    """Die gemeinsame Mietzeit zweier Zeilen als ``(von, bis)``, sonst ``None``.

    Ohne Auszug läuft die Mietzeit bis ``date.max``; dahinter gibt es keine
    Grenze mehr.
    """
    enden = [mietende(grenze(m.move_out_date) if m.move_out_date and m.move_out_date < date.max
                      else None, date.max) for m in (a, b)]
    von, bis = max(a.move_in_date, b.move_in_date), min(enden)
    return (von, bis) if tage(von, bis) else None


def neue_ueberschneidungen(mieter, vorher=None) -> list:
    """Die anderen Mieter der Wohnung, mit denen gemeinsame Tage neu entstehen.

    ``mieter`` und ``vorher`` brauchen ``id``, ``apartment_id``,
    ``move_in_date`` und ``move_out_date`` und müssen nicht gespeichert sein.
    ``vorher`` ist der Stand vor dem Ändern: Lagen alle gemeinsamen Tage schon
    darin, zählt der andere nicht, sonst fragte jede Namenskorrektur neu.
    """
    from nebenkostenfix.models import Tenant
    treffer = []
    for anderer in Tenant.query.filter_by(apartment_id=mieter.apartment_id).order_by(
            Tenant.move_in_date, Tenant.id):
        neu = _gemeinsam(mieter, anderer) if anderer.id != mieter.id else None
        if neu is None:
            continue
        alt = (_gemeinsam(vorher, anderer)
               if vorher and vorher.apartment_id == mieter.apartment_id else None)
        if alt is None or neu[0] < alt[0] or neu[1] > alt[1]:
            treffer.append(anderer)
    return treffer


def _wohnt(anderer, einzug) -> str:
    """„bis 30.09.2025 noch Anna Muster“; wer später einzieht, wohnt „ab …“."""
    name = GESPERRT if anderer.gesperrt_bis else anderer.name
    if anderer.move_in_date > einzug:
        return f'ab {anderer.move_in_date:%d.%m.%Y} {name}'
    if anderer.move_out_date is None:
        return f'ohne Auszugsdatum noch {name}'
    return f'bis {anderer.move_out_date:%d.%m.%Y} noch {name}'


def meldung(mieter, andere) -> str:
    """Der Hinweis zu den Treffern aus ``neue_ueberschneidungen``, sonst leer."""
    if not andere:
        return ''
    *vorne, letzter = [_wohnt(a, mieter.move_in_date) for a in andere]
    wer = f"{', '.join(vorne)} und {letzter}" if vorne else letzter
    return (f'In dieser Wohnung wohnt {wer}. Bitte Auszugsdatum prüfen. Für gemeinsame '
            'Tage können dieselben Kosten doppelt abgerechnet werden.')


def im_abrechnungszeitraum(vorgang) -> list[tuple]:
    """Paare der Wohnung mit gemeinsamen Tagen: ``(Mieter, Mieter, von, letzter Tag)``.

    Nur was der Rechenkern nicht schon meldet. Ob er es tut, sagt er selbst;
    seine Grenzen (Tageszahl, offener Auszug) stehen hier deshalb nicht noch
    einmal. Die Reihenfolge der Mieter bleibt die des Vorgangs: Bei gleichem
    Einzug hängt daran, wen der Kern für den Vormieter hält.
    """
    eigene = sorted((m for m in vorgang.mieter_der_immobilie
                     if m.wohnung_id == vorgang.wohnung.id), key=lambda m: m.einzug)
    ende = vorgang.ende_grenze
    paare = []
    for m1, m2 in combinations(eigene, 2):
        von = max(m2.einzug, vorgang.beginn)
        bis = min(mietende(m1.auszug, ende), mietende(m2.auszug, ende), ende)
        if tage(von, bis) and not ueberschneidende_mietverhaeltnisse(
                replace(vorgang, mieter_der_immobilie=(m1, m2))):
            paare.append((m1, m2, von, letzter_tag(bis)))
    return paare
