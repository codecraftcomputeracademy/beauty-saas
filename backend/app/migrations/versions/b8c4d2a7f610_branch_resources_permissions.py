"""register branch resource permissions"""
from alembic import op
import sqlalchemy as sa


revision = "b8c4d2a7f610"
down_revision = "c4a7d2e9b610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES
          (gen_random_uuid(), 'RESOURCE_VIEW', 'View Branch Resources', 'Allows viewing rooms and appointment resources in authorized branches', 'APPOINTMENT', 'ACTIVE'),
          (gen_random_uuid(), 'RESOURCE_MANAGE', 'Manage Branch Resources', 'Allows maintaining rooms, resources and their weekly schedules in authorized branches', 'APPOINTMENT', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET
          name = EXCLUDED.name, description = EXCLUDED.description, module = EXCLUDED.module,
          status = 'ACTIVE', updated_at = now()
    """))


def downgrade() -> None:
    # Preserve permission rows so any role assignments remain valid.
    pass
