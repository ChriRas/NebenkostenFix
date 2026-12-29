"""Standard-Umlageschlüssel je Kostenart (#88).

``cost_categories.allocation_method`` stand bisher unbenutzt in der Datenbank:
Ohne Eintrag im Kostenprofil galt immer die Wohnfläche. Ab jetzt gilt dann
diese Spalte. Damit jede bestehende Datenbank weiter dasselbe rechnet, steht
sie nach der Wanderung überall auf ``qm``, auch wo der Katalog oder ein
Programm etwas anderes eingetragen hatte.

Revision ID: e4a7c1d9b352
Revises: c8f3b6a2e915
"""
from alembic import op
import sqlalchemy as sa

revision = 'e4a7c1d9b352'
down_revision = 'c8f3b6a2e915'
branch_labels = None
depends_on = None

STANDARD_CHECK = 'ck_cost_categories_allocation_method'
ERLAUBT = "allocation_method IN ('direkt', 'einheit', 'nur_allgemein', 'personen', 'qm')"


def upgrade():
    op.execute("UPDATE cost_categories SET allocation_method = 'qm'")
    with op.batch_alter_table('cost_categories') as batch:
        batch.create_check_constraint(STANDARD_CHECK, ERLAUBT)


def downgrade():
    # Der ältere Stand rechnet ohne Standard; ein festgelegter fiele still weg.
    anzahl = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM cost_categories WHERE allocation_method <> 'qm'")).scalar()
    if anzahl:
        raise RuntimeError(
            'Vor dem Rückbau jeden Standard-Umlageschlüssel auf Wohnfläche stellen.')
    with op.batch_alter_table('cost_categories') as batch:
        batch.drop_constraint(STANDARD_CHECK, type_='check')
