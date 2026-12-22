"""add_start_end_at_to_orders_deliveries

Добавление таймстампов начала/завершения:
- orders.start_at, orders.end_at
- deliveries.start_at, deliveries.end_at

Длительности считаются как end_at - start_at.
Старые поля (orders.total_time_seconds, deliveries.time_*, created_at)
пока не удаляются.

Revision ID: b3c4d5e6f7a8
Revises: 9c2f4e7a1b55
Create Date: 2026-12-21 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "b3c4d5e6f7a8"
down_revision: Union[str, None] = "9c2f4e7a1b55"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Таблица -> список добавляемых колонок
COLUMNS_TO_ADD = {
    "orders": ["start_at", "end_at"],
    "deliveries": ["start_at", "end_at"],
}



def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    for table, columns in COLUMNS_TO_ADD.items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column in columns:
            if column not in existing:
                op.add_column(table, sa.Column(column, sa.DateTime(), nullable=True))

    order_indexes = {idx["name"] for idx in inspector.get_indexes("orders")}
    if "ix_orders_start_at" not in order_indexes:
        op.create_index("ix_orders_start_at", "orders", ["start_at"])



def downgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    order_indexes = {idx["name"] for idx in inspector.get_indexes("orders")}
    if "ix_orders_start_at" in order_indexes:
        op.drop_index("ix_orders_start_at", table_name="orders")

    for table, columns in COLUMNS_TO_ADD.items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column in reversed(columns):
            if column in existing:
                op.drop_column(table, column)
