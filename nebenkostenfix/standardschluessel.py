"""Der wirksame Umlageschlüssel eines Mieters (#88).

Es gilt der Reihe nach: der Eintrag im Kostenprofil des Mieters, der
Standard-Umlageschlüssel der Kostenart, sonst die Wohnfläche. Wer wissen
will, wie eine Kostenart umgelegt wird, fragt hier und nicht das Kostenprofil
allein.
"""
from nebenkostenfix.abrechnungsart import VORGABE
from nebenkostenfix.models import CostCategory


def abweichende_standards() -> dict[int, str]:
    """Kostenart -> Standard, nur wo er nicht die Wohnfläche ist.

    Eine fehlende Kostenart liest der Rechenkern ohnehin als Wohnfläche. So
    bleiben die Eingangsdaten einer Abrechnung ohne festgelegten Standard
    genau die bisherigen.
    """
    return {k.id: k.allocation_method for k in CostCategory.query.filter(
        CostCategory.allocation_method != VORGABE)}


def wirksames_profil(mieter, standards: dict[int, str]) -> dict[int, str]:
    """Kostenart -> Umlageschlüssel; der Eintrag des Mieters geht vor."""
    return {**standards, **{p.category_id: p.billing_type for p in mieter.cost_profiles}}
