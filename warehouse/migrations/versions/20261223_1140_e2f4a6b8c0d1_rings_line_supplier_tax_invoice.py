"""Store optional supplier tax invoice number per rings document line."""

import sqlalchemy as sa
from alembic import op

revision = "e2f4a6b8c0d1"
down_revision = "d8f3a91c2b4e"


def upgrade():
    op.add_column(
        "rings_document_lines",
        sa.Column("supplier_tax_invoice_number", sa.String(length=100), nullable=True),
    )


def downgrade():
    op.drop_column("rings_document_lines", "supplier_tax_invoice_number")
