"""rename_paid_distance_to_no_bypass

Переименование колонки deliveries.paid_distance_to_client -> paid_distance_no_bypass.
Поле хранит введённый вручную «Пробег по системе заказчика» (режим «Объезд»),
NULL — объезда не было. Данные не меняются, backfill не требуется.

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
Create Date: 2026-12-22 11:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "f7a8b9c0d1e2"
down_revision: Union[str, None] = "e6f7a8b9c0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "deliveries"
OLD_NAME = "paid_distance_to_client"
NEW_NAME = "paid_distance_no_bypass"


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)
    existing = {col["name"] for col in inspector.get_columns(TABLE)}
    if OLD_NAME in existing and NEW_NAME not in existing:
        op.alter_column(TABLE, OLD_NAME, new_column_name=NEW_NAME)


def downgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)
    existing = {col["name"] for col in inspector.get_columns(TABLE)}
    if NEW_NAME in existing and OLD_NAME not in existing:
        op.alter_column(TABLE, NEW_NAME, new_column_name=OLD_NAME)
