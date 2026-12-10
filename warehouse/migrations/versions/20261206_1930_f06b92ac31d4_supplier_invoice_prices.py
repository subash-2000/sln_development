"""Store product prices captured on supplier tax invoices."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f06b92ac31d4"
down_revision = "be81db57c2da"


def upgrade():
    op.add_column("sales_tax_invoice_tracking", sa.Column("product_prices", JSONB(), nullable=True))


def downgrade():
    op.drop_column("sales_tax_invoice_tracking", "product_prices")
