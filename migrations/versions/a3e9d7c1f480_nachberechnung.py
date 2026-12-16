"""Nachberechnung als eigener Berichtstyp

Revision ID: a3e9d7c1f480
Revises: f2c8a1d7b350
Create Date: 2026-12-08

Zwei Spalten an ``tenant_billing_reports``: ``art`` (``abrechnung`` oder
``nachberechnung``) und ``ursprung_id``, der Verweis einer Nachberechnung
auf die festgeschriebene Abrechnung unter Vorbehalt, zu der sie gehoert.

Der Altbestand bekommt durch den serverseitigen Vorgabewert ``abrechnung``
-- jeder bisherige Bericht ist eine Abrechnung. ``ursprung_id`` bleibt dort
leer. Der CHECK haelt ``art`` auf den beiden Werten fest und bindet sie an
``ursprung_id``: Abrechnung ohne, Nachberechnung mit Original.

Keine Spalte faellt still weg: Der Rueckweg bricht mit einer Meldung ab,
solange es eine Nachberechnung gibt.
"""

from alembic import op
import sqlalchemy as sa

revision = 'a3e9d7c1f480'
down_revision = 'f2c8a1d7b350'
branch_labels = None
depends_on = None

CHECK = 'ck_tenant_billing_reports_art'
FK = 'fk_tenant_billing_reports_ursprung'
# Eine Abrechnung hat kein Original, eine Nachberechnung immer eines.
BEDINGUNG = ("(art = 'abrechnung' AND ursprung_id IS NULL)"
             " OR (art = 'nachberechnung' AND ursprung_id IS NOT NULL)")


def upgrade() -> None:
    with op.batch_alter_table('tenant_billing_reports') as batch:
        batch.add_column(sa.Column(
            'art', sa.String(length=20), nullable=False,
            server_default='abrechnung'))
        batch.add_column(sa.Column('ursprung_id', sa.Integer(), nullable=True))
        batch.create_foreign_key(FK, 'tenant_billing_reports',
                                 ['ursprung_id'], ['id'])
        batch.create_check_constraint(CHECK, BEDINGUNG)


def downgrade() -> None:
    anzahl = op.get_bind().execute(sa.text(
        "SELECT COUNT(*) FROM tenant_billing_reports"
        " WHERE art != 'abrechnung' OR ursprung_id IS NOT NULL")).scalar()
    if anzahl:
        raise RuntimeError(
            f'Rückweg abgebrochen: {anzahl} Nachberechnungen kennt der ältere '
            'Stand nicht. Löschen Sie sie dort zuerst, wenn Sie zurück wollen.')
    with op.batch_alter_table('tenant_billing_reports') as batch:
        batch.drop_constraint(CHECK, type_='check')
        batch.drop_constraint(FK, type_='foreignkey')
        batch.drop_column('ursprung_id')
        batch.drop_column('art')
