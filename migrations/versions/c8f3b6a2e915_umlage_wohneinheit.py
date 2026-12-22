"""Umlage nach Wohneinheiten im Kostenprofil.

Revision ID: c8f3b6a2e915
Revises: a3e9d7c1f480
"""
from alembic import op
import sqlalchemy as sa

revision = 'c8f3b6a2e915'
down_revision = 'a3e9d7c1f480'
branch_labels = None
depends_on = None

ALT = ('qm', 'personen', 'prozent', 'direkt', 'nur_allgemein', 'ignoriert')
ART_CHECK = 'ck_tenant_cost_profiles_billing_type'


def _arten(werte):
    return 'billing_type IN (%s)' % ', '.join("'%s'" % wert for wert in sorted(werte))


def _setze_check(werte):
    with op.batch_alter_table('tenant_cost_profiles') as batch:
        batch.drop_constraint(ART_CHECK, type_='check')
        batch.create_check_constraint(ART_CHECK, _arten(werte))


def upgrade():
    _setze_check((*ALT, 'einheit'))


def downgrade():
    # Keine stillschweigende Umdeutung der vereinbarten Umlage beim Rückbau.
    anzahl = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM tenant_cost_profiles WHERE billing_type = 'einheit'"
    )).scalar()
    if anzahl:
        raise RuntimeError('Vor dem Rückbau die Kostenprofile nach Wohneinheiten umstellen.')
    _setze_check(ALT)
