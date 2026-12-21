"""remove_unused_sync_and_address_fields

Удаление неиспользуемых полей синхронизации и адреса клиента:
- shifts.local_id, shifts.is_synced, shifts.synced_at
- orders.is_synced, orders.synced_at
- deliveries.local_id, deliveries.client_address, deliveries.apartment,
  deliveries.is_synced, deliveries.synced_at

orders.local_id НЕ удаляется.

Revision ID: 9c2f4e7a1b55
Revises: 7c9e2a1b4d30
Create Date: 2026-12-21 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "9c2f4e7a1b55"
down_revision: Union[str, None] = "7c9e2a1b4d30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Таблица -> список удаляемых колонок
COLUMNS_TO_DROP = {
    "shifts": ["local_id", "is_synced", "synced_at"],
    "orders": ["is_synced", "synced_at"],
    "deliveries": [
        "local_id",
        "client_address",
        "apartment",
        "is_synced",
        "synced_at",
    ],
}


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    shift_indexes = {idx["name"] for idx in inspector.get_indexes("shifts")}
    if "ix_shifts_is_synced" in shift_indexes:
        op.drop_index("ix_shifts_is_synced", table_name="shifts")

    for table, columns in COLUMNS_TO_DROP.items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column in columns:
            if column in existing:
                op.drop_column(table, column)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    # shifts
    shift_columns = {col["name"] for col in inspector.get_columns("shifts")}
    if "local_id" not in shift_columns:
        op.add_column("shifts", sa.Column("local_id", sa.Integer(), nullable=True))
    if "is_synced" not in shift_columns:
        op.add_column(
            "shifts",
            sa.Column(
                "is_synced", sa.Boolean(), server_default="false", nullable=True
            ),
        )
    if "synced_at" not in shift_columns:
        op.add_column("shifts", sa.Column("synced_at", sa.DateTime(), nullable=True))
    shift_indexes = {idx["name"] for idx in inspector.get_indexes("shifts")}
    if "ix_shifts_is_synced" not in shift_indexes:
        op.create_index("ix_shifts_is_synced", "shifts", ["is_synced"])

    # orders
    order_columns = {col["name"] for col in inspector.get_columns("orders")}
    if "is_synced" not in order_columns:
        op.add_column(
            "orders",
            sa.Column(
                "is_synced", sa.Boolean(), server_default="false", nullable=True
            ),
        )
    if "synced_at" not in order_columns:
        op.add_column("orders", sa.Column("synced_at", sa.DateTime(), nullable=True))

    # deliveries
    delivery_columns = {col["name"] for col in inspector.get_columns("deliveries")}
    if "local_id" not in delivery_columns:
        op.add_column("deliveries", sa.Column("local_id", sa.Integer(), nullable=True))
    if "client_address" not in delivery_columns:
        op.add_column(
            "deliveries",
            sa.Column("client_address", sa.String(length=500), nullable=True),
        )
    if "apartment" not in delivery_columns:
        op.add_column(
            "deliveries",
            sa.Column("apartment", sa.String(length=50), nullable=True),
        )
    if "is_synced" not in delivery_columns:
        op.add_column(
            "deliveries",
            sa.Column(
                "is_synced", sa.Boolean(), server_default="false", nullable=True
            ),
        )
    if "synced_at" not in delivery_columns:
        op.add_column(
            "deliveries", sa.Column("synced_at", sa.DateTime(), nullable=True)
        )
