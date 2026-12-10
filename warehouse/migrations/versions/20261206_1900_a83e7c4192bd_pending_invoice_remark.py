"""Store supplier invoice remarks before invoice capture."""

import sqlalchemy as sa
from alembic import op

revision = "a83e7c4192bd"
down_revision = "d2e3f4a5b6c7"


def upgrade():
    op.add_column("rings_documents", sa.Column("pending_invoice_remark", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("rings_documents", "pending_invoice_remark")
