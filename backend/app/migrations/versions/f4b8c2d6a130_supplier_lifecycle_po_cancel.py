"""add supplier lifecycle and safe purchase order cancellation"""
from alembic import op
import sqlalchemy as sa


revision = "f4b8c2d6a130"
down_revision = "a3d7f9c2b510"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("inventory_purchase_orders", sa.Column("supplier_name_snapshot", sa.String(180), nullable=True))
    op.execute(sa.text("""
        UPDATE inventory_purchase_orders po
        SET supplier_name_snapshot = s.name
        FROM inventory_suppliers s
        WHERE s.id = po.supplier_id AND s.organization_id = po.organization_id
    """))
    op.alter_column("inventory_purchase_orders", "supplier_name_snapshot", existing_type=sa.String(180), nullable=False)
    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES
          (gen_random_uuid(), 'SUPPLIER_UPDATE', 'Update Suppliers', 'Allows updating and deactivating organization suppliers', 'INVENTORY', 'ACTIVE'),
          (gen_random_uuid(), 'PURCHASE_ORDER_CANCEL', 'Cancel Purchase Orders', 'Allows cancelling unreceived purchase orders in authorized branches', 'INVENTORY', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET
          name = EXCLUDED.name, description = EXCLUDED.description, module = EXCLUDED.module,
          status = 'ACTIVE', updated_at = now()
    """))


def downgrade() -> None:
    op.drop_column("inventory_purchase_orders", "supplier_name_snapshot")
