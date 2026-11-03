"""add permission for safe purchase order amendments"""
from alembic import op
import sqlalchemy as sa


revision = "9c2f6a1b7d40"
down_revision = "f4b8c2d6a130"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES (gen_random_uuid(), 'PURCHASE_ORDER_UPDATE', 'Update Purchase Orders',
                'Allows editing unreceived purchase orders in authorized branches', 'INVENTORY', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET
          name = EXCLUDED.name, description = EXCLUDED.description, module = EXCLUDED.module,
          status = 'ACTIVE', updated_at = now()
    """))


def downgrade() -> None:
    # Keep the permission record to avoid breaking existing role assignments.
    pass
