"""Track explicit per-line rate overrides on rings document lines."""

import sqlalchemy as sa
from alembic import op

revision = "d8f3a91c2b4e"
down_revision = "f06b92ac31d4"


def upgrade():
    op.add_column(
        "rings_document_lines",
        sa.Column(
            "is_rate_overridden",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade():
    op.drop_column("rings_document_lines", "is_rate_overridden")
