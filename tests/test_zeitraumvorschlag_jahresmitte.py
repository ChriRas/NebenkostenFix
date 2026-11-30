"""Zeitraumvorschlag: eine Rechnung, die mitten im Abrechnungsjahr beginnt oder endet.

Befund: Ein Haus rechnet vom 01.04. bis 31.03. ab, alle laufenden Kostenarten
sind lückenlos belegt. Die Schornsteinreinigung rechnet je Kalenderjahr ab,
ihre Rechnung 01.01.–31.12. beginnt also mitten im Abrechnungsjahr. Die Tage
davor zählten als Lücke, und eine Lücke ab dem ersten Tag sperrte jeden
Vorschlag.

Jetzt sperrt eine Lücke vor dem ersten Rechnungstag der Kostenart nur noch
dann nicht, wenn die Kostenart im Abrechnungsjahr davor gar keine Rechnung
hatte. Dann nennt der Vorschlag die Teilabdeckung als Hinweis. Hatte sie dort
eine, auch eine kürzere, sperrt die Lücke weiter. Eine Lücke nach dem letzten
Rechnungstag kürzt weiter wie bisher: Ohne Vorjahr im Bestand ist sie von
einer noch fehlenden Rechnung des neuen Jahres nicht zu unterscheiden (der
Praxisbestand rechnet so). Die Werte sind erfunden.
"""

from __future__ import annotations

from datetime import date

from nebenkostenfix.zeitraumvorschlag import vorschlag
from tests import billing_factories as f

HEUTE = date(2026, 9, 30)

#: Was nach der Aufzählung steht, je nach Zahl der Kostenarten.
DAVOR_EINZAHL = ('Im Abrechnungsjahr davor hatte die Kostenart keine Rechnung, deshalb gilt '
                 'das nicht als fehlende Rechnung. Kommt für diese Tage doch noch eine, warten '
                 'Sie mit der Abrechnung.')
DAVOR_MEHRZAHL = ('Im Abrechnungsjahr davor hatten diese Kostenarten keine Rechnung, deshalb '
                  'gilt das nicht als fehlende Rechnung. Kommt für diese Tage doch noch eine, '
                  'warten Sie mit der Abrechnung.')
UEBRIGE = 'Die übrigen Kostenarten mit Rechnung sind für den ganzen Zeitraum belegt.'
SCHORNSTEIN = 'Schornsteinreinigung'


def _aprilhaus(mit_muell=True):
    """Abrechnungsjahr ab 01.04., abgerechnet bis 31.03.2025, Müllabfuhr lückenlos."""
    prop = f.house('Aprilhaus')
    prop.abrechnungsjahr_beginn = '04-01'
    mieter = f.tenant(f.apt(prop, 'EG', 60.0), 'Mieter 1', move_in=date(2020, 1, 1))
    mieter.last_billed_until = date(2025, 3, 31)
    if mit_muell:
        _art(prop, mieter, 'Müllabfuhr', (date(2024, 4, 1), date(2025, 3, 31)),
             (date(2025, 4, 1), date(2026, 3, 31)))
    return prop, mieter


def _art(prop, mieter, name, *zeitraeume):
    kat = f.category(name)
    f.profile(mieter, kat, 'qm')
    for i, (von, bis) in enumerate(zeitraeume):
        f.invoice(prop, kat, 120.0, start=von, end=bis, invoice_number=f'{name}-{i}')
    return kat


def test_rechnung_ab_jahresmitte_sperrt_den_vorschlag_nicht(app_ctx):
    """Der Aufbau aus dem Befund: Schornsteinreinigung 01.01.2026–31.12.2026."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, SCHORNSTEIN, (date(2026, 1, 1), date(2026, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2026-03-31')
    assert v['gruende'] == [
        'Abgerechnet ist bis 31.03.2025, weiter geht es ab 01.04.2025.',
        'Das Abrechnungsjahr beginnt am 01.04. (so eingestellt am Haus), '
        'höchstens zwölf Monate (§ 556 Abs. 3 BGB).',
        f'Nur teilweise belegt ist „{SCHORNSTEIN}“ (90 von 365 Tagen, '
        f'es fehlt 01.04.2025–31.12.2025). {DAVOR_EINZAHL}',
        UEBRIGE,
        'Zustellen bis spätestens 31.03.2027 (§ 556 Abs. 3 BGB).',
    ]


def test_mehrere_kostenarten_in_einem_hinweis(app_ctx):
    """Mehrzahl: zwei Kostenarten beginnen mitten im Abrechnungsjahr."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, SCHORNSTEIN, (date(2026, 1, 1), date(2026, 12, 31)))
    _art(prop, mieter, 'Gartenpflege', (date(2025, 10, 1), date(2026, 3, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2026-03-31')
    assert v['gruende'][2:4] == [
        'Nur teilweise belegt sind „Gartenpflege“ (182 von 365 Tagen, es fehlt '
        f'01.04.2025–30.09.2025) und „{SCHORNSTEIN}“ (90 von 365 Tagen, es fehlt '
        f'01.04.2025–31.12.2025). {DAVOR_MEHRZAHL}',
        UEBRIGE,
    ]


def test_luecke_am_anfang_geduldet_am_ende_gekuerzt(app_ctx):
    """Eine Rechnung 01.07.–31.12.2025: Der Anfang sperrt nicht mehr, das Ende kürzt.
    Der Hinweis zählt die Tage des gekürzten Vorschlags."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, 'Gartenpflege', (date(2025, 7, 1), date(2025, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2025-12-31')
    assert v['gruende'][2:4] == [
        'Ab 01.01.2026 fehlt die Rechnung für „Gartenpflege“. '
        'Deshalb endet der Vorschlag am 31.12.2025.',
        'Nur teilweise belegt ist „Gartenpflege“ (184 von 275 Tagen, '
        f'es fehlt 01.04.2025–30.06.2025). {DAVOR_EINZAHL}',
    ]


def test_geduldete_kostenart_ohne_rechnung_im_gekuerzten_zeitraum(app_ctx):
    """Die Schornsteinreinigung ist geduldet (Rechnung ab 01.01.2026), der Hauswart
    kürzt ab 01.10.2025. Im gekürzten Zeitraum hat die Schornsteinreinigung keine
    Rechnung; der Hinweis darf trotzdem nicht still wegfallen."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, SCHORNSTEIN, (date(2026, 1, 1), date(2026, 12, 31)))
    _art(prop, mieter, 'Hauswart', (date(2024, 4, 1), date(2025, 3, 31)),
         (date(2025, 4, 1), date(2025, 9, 30)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2025-09-30')
    assert v['gruende'][2:4] == [
        'Ab 01.10.2025 fehlt die Rechnung für „Hauswart“. '
        'Deshalb endet der Vorschlag am 30.09.2025.',
        f'„{SCHORNSTEIN}“ hat im vorgeschlagenen Zeitraum keine Rechnung. {DAVOR_EINZAHL}',
    ]


def test_teilweise_belegt_und_ohne_rechnung_im_gekuerzten_zeitraum(app_ctx):
    """Gemischt: Die Gartenpflege ist im gekürzten Zeitraum teilweise belegt, die
    Schornsteinreinigung gar nicht. Beides steht in einem Hinweis, der Schluss in
    der Mehrzahl."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, 'Gartenpflege', (date(2025, 7, 1), date(2026, 3, 31)))
    _art(prop, mieter, SCHORNSTEIN, (date(2026, 1, 1), date(2026, 12, 31)))
    _art(prop, mieter, 'Hauswart', (date(2024, 4, 1), date(2025, 3, 31)),
         (date(2025, 4, 1), date(2025, 9, 30)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2025-09-30')
    assert v['gruende'][2:4] == [
        'Ab 01.10.2025 fehlt die Rechnung für „Hauswart“. '
        'Deshalb endet der Vorschlag am 30.09.2025.',
        'Nur teilweise belegt ist „Gartenpflege“ (92 von 183 Tagen, es fehlt '
        f'01.04.2025–30.06.2025). „{SCHORNSTEIN}“ hat im vorgeschlagenen Zeitraum keine '
        f'Rechnung. {DAVOR_MEHRZAHL}',
    ]


def test_nur_teilweise_belegt_ohne_uebrige_kostenart(app_ctx):
    """Hat nur die eine Kostenart eine Rechnung, gibt es keine „übrigen“."""
    prop, mieter = _aprilhaus(mit_muell=False)
    _art(prop, mieter, SCHORNSTEIN, (date(2026, 1, 1), date(2026, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2026-03-31')
    assert UEBRIGE not in v['gruende']
    assert 'Die vorhandenen Rechnungen decken den ganzen Zeitraum ab.' not in v['gruende']
    assert v['gruende'][2].startswith(f'Nur teilweise belegt ist „{SCHORNSTEIN}“')


# --- Gegenproben: im Vorjahr eine Rechnung, die Lücke zählt weiter --------------------

def test_im_vorjahr_lueckenlos_sperrt_die_luecke_am_anfang_weiter(app_ctx):
    """Kam die Rechnung bisher jedes Jahr, fehlt sie jetzt wirklich."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, SCHORNSTEIN, (date(2024, 4, 1), date(2025, 3, 31)),
         (date(2026, 1, 1), date(2026, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert v['beginn'] is None
    assert v['gruende'][-1] == (f'Für „{SCHORNSTEIN}“ liegt ab 01.04.2025 noch keine '
                                'Rechnung vor. Abrechnen, sobald sie da ist.')


def test_vorjahr_mit_luecke_aber_mit_rechnung_sperrt_weiter(app_ctx):
    """Schornsteinreinigung je Kalenderjahr, 2024 und 2026 erfasst, 2025 fehlt. Das
    Vorjahr 01.04.2024–31.03.2025 hat eine Lücke ab 01.01.2025, aber eine Rechnung:
    Die neun Monate ab 01.04.2025 fehlen wirklich."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, SCHORNSTEIN, (date(2024, 1, 1), date(2024, 12, 31)),
         (date(2026, 1, 1), date(2026, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert v['beginn'] is None
    assert v['gruende'][-1] == (f'Für „{SCHORNSTEIN}“ liegt ab 01.04.2025 noch keine '
                                'Rechnung vor. Abrechnen, sobald sie da ist.')


def test_vorjahr_ab_der_mitte_belegt_sperrt_weiter(app_ctx):
    """Eine Rechnung 01.07.2024–31.03.2025 deckt das Vorjahr bis zum Ende, die nächste
    beginnt erst 01.01.2026: Die Lücke ab 01.04.2025 ist eine fehlende Rechnung."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, 'Gartenpflege', (date(2024, 7, 1), date(2025, 3, 31)),
         (date(2026, 1, 1), date(2026, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert v['beginn'] is None
    assert v['gruende'][-1] == ('Für „Gartenpflege“ liegt ab 01.04.2025 noch keine '
                                'Rechnung vor. Abrechnen, sobald sie da ist.')


def test_im_vorjahr_lueckenlos_kuerzt_die_luecke_am_ende_weiter(app_ctx):
    """Zwei Rechnungen decken das Vorjahr ganz; ab 01.01.2026 fehlt die nächste."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, 'Allgemeinstrom', (date(2024, 4, 1), date(2024, 12, 31)),
         (date(2025, 1, 1), date(2025, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2025-12-31')
    assert v['gruende'][2] == ('Ab 01.01.2026 fehlt die Rechnung für „Allgemeinstrom“. '
                               'Deshalb endet der Vorschlag am 31.12.2025.')
    assert not any(g.startswith('Nur teilweise belegt') for g in v['gruende'])


def test_luecke_am_ende_kuerzt_weiter_auch_ohne_vorjahr(app_ctx):
    """Schornsteinreinigung 01.01.2025–31.12.2025, im Vorjahr nur ab 01.01.2025: Die
    Lücke am Ende ist von einer noch fehlenden Rechnung 2026 nicht zu unterscheiden."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, SCHORNSTEIN, (date(2025, 1, 1), date(2025, 12, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2025-12-31')
    assert v['gruende'][2] == (f'Ab 01.01.2026 fehlt die Rechnung für „{SCHORNSTEIN}“. '
                               'Deshalb endet der Vorschlag am 31.12.2025.')
    assert not any(g.startswith('Nur teilweise belegt') for g in v['gruende'])


def test_luecke_in_der_mitte_kuerzt_weiter(app_ctx):
    """Nur der Rand ist geduldet: eine Lücke zwischen zwei Rechnungen kürzt wie bisher."""
    prop, mieter = _aprilhaus()
    _art(prop, mieter, 'Hauswart', (date(2025, 4, 1), date(2025, 8, 31)),
         (date(2025, 10, 1), date(2026, 3, 31)))

    v = vorschlag(mieter.id, HEUTE)

    assert (v['beginn'], v['ende']) == ('2025-04-01', '2025-08-31')
    assert v['gruende'][2] == ('Ab 01.09.2025 fehlt die Rechnung für „Hauswart“. '
                               'Deshalb endet der Vorschlag am 31.08.2025.')
