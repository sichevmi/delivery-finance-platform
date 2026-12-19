"""add_paid_distance_to_client_to_deliveries

Revision ID: 7c9e2a1b4d30
Revises: f3e828969fd3
Create Date: 2026-12-19 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "7c9e2a1b4d30"
down_revision: Union[str, None] = "f3e828969fd3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)
    columns = [col["name"] for col in inspector.get_columns("deliveries")]

    if "paid_distance_to_client" not in columns:
        op.add_column(
            "deliveries",
            sa.Column("paid_distance_to_client", sa.Float(), nullable=True),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)
    columns = [col["name"] for col in inspector.get_columns("deliveries")]

    if "paid_distance_to_client" in columns:
        op.drop_column("deliveries", "paid_distance_to_client")
