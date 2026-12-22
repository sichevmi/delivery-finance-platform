"""rename_paid_distance_to_total_distance

Переименование колонок, хранящих фактический пробег заказа/смены:
- orders.total_paid_distance -> orders.total_distance
- shifts.total_paid_distance -> shifts.total_distance

Поле фактически хранило фактический пробег (магазин + клиенты), а не
«платный пробег до клиентов» (он остаётся в deliveries.paid_distance_to_client).
Данные не меняются, backfill не требуется.

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-12-22 10:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "e6f7a8b9c0d1"
down_revision: Union[str, None] = "d5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_NAME = "total_paid_distance"
NEW_NAME = "total_distance"

TABLES = ("orders", "shifts")


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    for table in TABLES:
        existing = {col["name"] for col in inspector.get_columns(table)}
        if OLD_NAME in existing and NEW_NAME not in existing:
            op.alter_column(table, OLD_NAME, new_column_name=NEW_NAME)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    for table in TABLES:
        existing = {col["name"] for col in inspector.get_columns(table)}
        if NEW_NAME in existing and OLD_NAME not in existing:
            op.alter_column(table, NEW_NAME, new_column_name=OLD_NAME)
