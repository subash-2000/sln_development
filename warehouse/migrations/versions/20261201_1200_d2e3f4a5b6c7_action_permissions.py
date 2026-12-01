"""Add separate operations, finance, and report action permissions."""
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import insert

revision = "d2e3f4a5b6c7"
down_revision = "c1d2e3f4a5b6"
branch_labels = None
depends_on = None

PERMISSIONS = (
    ("operations.inward.edit", "operations", "Edit inward receipts"),
    ("operations.inward.delete", "operations", "Delete inward receipts"),
    ("operations.pick.edit", "operations", "Edit picking lists"),
    ("operations.pick.delete", "operations", "Delete picking lists"),
    ("operations.export", "operations", "Export picking lists and challans"),
    ("finance.billing.edit", "finance", "Edit billing totals and add manual charges"),
    ("finance.export", "finance", "Export billing statements"),
    ("reports.export", "reports", "Export reports"),
    ("reports.sales", "reports", "View invoice and sales reports"),
    ("reports.vendor", "reports", "View supplier stock reports"),
    ("reports.jobwork", "reports", "View job work reports"),
)


def upgrade():
    permissions = sa.table(
        "permissions", sa.column("id", sa.Uuid), sa.column("code"),
        sa.column("module"), sa.column("description"), sa.column("is_active"),
        sa.column("created_at"), sa.column("updated_at"),
    )
    for code, module, description in PERMISSIONS:
        op.execute(insert(permissions).values(
            id=uuid.uuid4(), code=code, module=module, description=description, is_active=True,
            created_at=sa.func.now(), updated_at=sa.func.now(),
        ).on_conflict_do_nothing(index_elements=["code"]))


def downgrade():
    permissions = sa.table("permissions", sa.column("code"))
    op.execute(permissions.delete().where(permissions.c.code.in_([row[0] for row in PERMISSIONS])))
