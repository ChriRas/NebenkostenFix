"""Der Wechseltag eines Nachfolgezählers (NK-258).

Beim Zählerwechsel stehen Endstand des alten und Anfangsstand des neuen
Zählers am selben Tag. Der Rechenkern hängt den neuen Zähler an seinem
frühesten Stand an den alten. Ein Stand am Nachfolger vor dem Wechseltag
verschöbe diesen Anschluss, und der Verbrauch des alten Zählers ginge
verloren. Formular, Berichtigung und Tabellenimport weisen ihn deshalb ab.

Die Gegenrichtung gilt genauso: ein Stand am ausgebauten Zähler nach dem
Wechseltag verschöbe dessen letzten Stand und damit den Wechseltag des
Nachfolgers, dessen echte Stände dann als „davor“ abgewiesen würden. Die
Grenze am alten Zähler ist der früheste Stand seines Nachfolgers (der
Anfangsstand aus dem Wechsel), denn dort hängt der Rechenkern den neuen
Zähler an. Sie hängt bewusst nicht am letzten Stand des alten Zählers: Wird
gerade dessen Endstand berichtigt, wäre das der Stand selbst.

Aus demselben Grund lassen sich Endstand und Anfangsstand nicht einzeln
löschen: ohne einen der beiden hinge der neue Zähler an einem anderen Stand.

Das Modul hängt nur an ``models``, damit ``app`` und ``tabellenimport`` es
ohne Zirkelimport nutzen können.
"""

from __future__ import annotations

from datetime import date


def wechseltag(zaehler) -> date | None:
    """Der Tag des letzten Stands am Vorgänger, also der Endstand aus dem Wechsel.

    None, wenn der Zähler keinen ersetzt oder der Vorgänger keinen Stand hat.
    """
    if not zaehler.ersetzt_id:
        return None
    from nebenkostenfix.models import MeterReading
    letzter = (MeterReading.query.filter_by(meter_id=zaehler.ersetzt_id)
               .order_by(MeterReading.reading_date.desc()).first())
    return letzter.reading_date if letzter else None


def vor_dem_wechseltag(zaehler, datum: date) -> str | None:
    """Der Text der Absage, wenn ``datum`` vor dem Wechseltag liegt, sonst None.

    Der Wechseltag selbst gilt nicht als „davor“: dort steht der Anfangsstand.
    """
    tag = wechseltag(zaehler)
    if tag is None or datum >= tag:
        return None
    return (f'Der Zähler ersetzt seit dem {tag:%d.%m.%Y} einen alten Zähler. '
            'Stände davor gehören an den alten Zähler.')


def ersetzt_am(zaehler) -> date | None:
    """Der Tag des frühesten Stands am Nachfolger, also der Anfangsstand aus dem Wechsel.

    None, wenn kein Zähler diesen ersetzt oder der Nachfolger keinen Stand hat.
    """
    from nebenkostenfix.models import Meter, MeterReading
    nachfolger = [m.id for m in Meter.query.filter_by(ersetzt_id=zaehler.id)]
    if not nachfolger:
        return None
    erster = (MeterReading.query.filter(MeterReading.meter_id.in_(nachfolger))
              .order_by(MeterReading.reading_date.asc()).first())
    return erster.reading_date if erster else None


def nach_dem_wechseltag(zaehler, datum: date) -> str | None:
    """Der Text der Absage, wenn ``datum`` nach dem Ausbau des Zählers liegt, sonst None.

    Der Wechseltag selbst gilt nicht als „danach“: dort steht der Endstand.
    """
    tag = ersetzt_am(zaehler)
    if tag is None or datum <= tag:
        return None
    return (f'Der Zähler wurde am {tag:%d.%m.%Y} durch einen neuen Zähler ersetzt. '
            'Stände danach gehören an den neuen Zähler.')


def ausserhalb_der_kette(zaehler, datum: date) -> str | None:
    """Die Absage, wenn ``datum`` vor dem Einbau oder nach dem Ausbau des Zählers liegt."""
    return vor_dem_wechseltag(zaehler, datum) or nach_dem_wechseltag(zaehler, datum)


def loeschen_verschiebt_den_wechsel(stand) -> str | None:
    """Der Text der Absage, wenn am ``stand`` ein Zählerwechsel hängt, sonst None.

    Am alten Zähler ist das der letzte Stand bis zum Wechseltag (im Altbestand
    kann er davor liegen), am neuen der früheste. Löschbar bleibt ein doppelter
    Stand vom selben Tag, ebenso ein falscher Altstand am neuen Zähler, wenn
    dessen dann frühester Stand auf einen Tag mit einem Stand des alten fällt:
    das stellt den Anschluss wieder her.
    """
    from nebenkostenfix.models import MeterReading

    def tage(zaehler_id) -> list[date]:
        return [r.reading_date for r in MeterReading.query.filter_by(meter_id=zaehler_id)
                if r.id != stand.id]

    zaehler, datum = stand.meter, stand.reading_date
    uebrig = tage(zaehler.id)
    if datum in uebrig:
        return None

    wechsel = None
    ausbau = ersetzt_am(zaehler)
    if ausbau and datum <= ausbau and not any(datum < tag <= ausbau for tag in uebrig):
        wechsel = ausbau
    elif zaehler.ersetzt_id and not any(tag < datum for tag in uebrig):
        am_alten = tage(zaehler.ersetzt_id)
        if am_alten and min(uebrig, default=None) not in am_alten:
            wechsel = datum
    if wechsel is None:
        return None
    return (f'Dieser Stand gehört zum Zählerwechsel vom {wechsel:%d.%m.%Y} und lässt sich '
            'nicht einzeln löschen, sonst stimmt der Verbrauch nicht mehr. Ist der Wert '
            'falsch, bearbeiten Sie den Stand. War der ganze Wechsel falsch, löschen Sie '
            'den neuen Zähler.')
