"""Add the manually entered supplier tax invoice number to rings documents."""

import sqlalchemy as sa
from alembic import op

revision = "be81db57c2da"
down_revision = "a83e7c4192bd"


def upgrade():
    op.add_column("rings_documents", sa.Column("supplier_tax_invoice_number", sa.String(100), nullable=True))


def downgrade():
    op.drop_column("rings_documents", "supplier_tax_invoice_number")
