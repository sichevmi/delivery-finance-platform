"""drop_legacy_duration_fields

Этап 4 перехода на таймстампы: удаление legacy-полей длительностей.

Удаляются:
- orders.total_time_seconds, orders.created_at
- deliveries.time_to_shop, deliveries.time_receiving,
  deliveries.time_to_client, deliveries.time_delivery, deliveries.created_at

Вместо них используются orders.start_at/end_at и deliveries.start_at/end_at
(добавлены в b3c4d5e6f7a8, старые записи забэкфиллены в c4d5e6f7a8b9).
deliveries.start_at/end_at остаются NULL для старых записей — это ожидаемо.

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-22 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, None] = "c4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Таблица -> список удаляемых колонок
COLUMNS_TO_DROP = {
    "orders": ["total_time_seconds", "created_at"],
    "deliveries": [
        "time_to_shop",
        "time_receiving",
        "time_to_client",
        "time_delivery",
        "created_at",
    ],
}

# Таблица -> колонка -> тип для downgrade
DOWNGRADE_COLUMNS = {
    "orders": [
        ("total_time_seconds", sa.Integer(), "0"),
        ("created_at", sa.DateTime(), None),
    ],
    "deliveries": [
        ("time_to_shop", sa.Integer(), "0"),
        ("time_receiving", sa.Integer(), "0"),
        ("time_to_client", sa.Integer(), "0"),
        ("time_delivery", sa.Integer(), "0"),
        ("created_at", sa.DateTime(), None),
    ],
}


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    for table, columns in COLUMNS_TO_DROP.items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column in columns:
            if column in existing:
                op.drop_column(table, column)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    for table, columns in DOWNGRADE_COLUMNS.items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column, column_type, server_default in columns:
            if column not in existing:
                op.add_column(
                    table,
                    sa.Column(column, column_type, server_default=server_default, nullable=True),
                )
