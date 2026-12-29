"""add_magnit_settings

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-29 12:00:00.000000

Справочник настроек магазина «Магнит» (аналог ``x5_settings``):

* ``magnit_settings`` — pickup_price / delivery_price / per_km_price /
  per_kg_price (дефолты 250 / 150 / 25 / 10), version, is_active,
  created_at, updated_at.

Миграция НЕ применяется к стенду без согласования.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "magnit_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pickup_price", sa.Float(), nullable=True, server_default="250.0"),
        sa.Column("delivery_price", sa.Float(), nullable=True, server_default="150.0"),
        sa.Column("per_km_price", sa.Float(), nullable=True, server_default="25.0"),
        sa.Column("per_kg_price", sa.Float(), nullable=True, server_default="10.0"),
        sa.Column("version", sa.Integer(), nullable=True, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=True, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_magnit_settings_id", "magnit_settings", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_magnit_settings_id", table_name="magnit_settings")
    op.drop_table("magnit_settings")
