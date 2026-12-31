"""add_bonus_base_rate

Базовая ставка «Все покупки» в ``acc_bonus_categories``: ``category_id``
становится nullable, где ``NULL`` — ставка на все покупки месяца (fallback
для категорий без своей ставки; не суммируется со ставкой категории).

Обычный уникальный констрейнт ``uq_acc_bonus_categories_period``
(``bonus_account_id, category_id, month, year``) не защищает от дублей
NULL-строк (в PostgreSQL NULL-значения считаются различными), поэтому
добавляется частичный уникальный индекс ``ux_acc_bonus_categories_base``
по ``(bonus_account_id, month, year) WHERE category_id IS NULL`` — одна
базовая ставка на бонусный счёт и месяц.

Миграция НЕ применяется к стенду без согласования.

Revision ID: b7c8d9e0f1a2
Revises: d9e0f1a2b3c4
Create Date: 2026-12-31 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7c8d9e0f1a2"
down_revision: Union[str, None] = "d9e0f1a2b3c4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"
TABLE = "acc_bonus_categories"
INDEX_NAME = "ux_acc_bonus_categories_base"


def upgrade() -> None:
    # --- 1. category_id = NULL допустим (базовая ставка «Все покупки») ---
    op.alter_column(
        TABLE,
        "category_id",
        existing_type=sa.Integer(),
        nullable=True,
        schema=SCHEMA,
    )

    # --- 2. Частичный уникальный индекс: одна «Все покупки» на месяц ---
    op.create_index(
        INDEX_NAME,
        TABLE,
        ["bonus_account_id", "month", "year"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("category_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name=TABLE, schema=SCHEMA)
    # Без NULL-строки в category_id вернуть NOT NULL нельзя — снимаем базовые ставки.
    op.execute(f"DELETE FROM {SCHEMA}.{TABLE} WHERE category_id IS NULL")
    op.alter_column(
        TABLE,
        "category_id",
        existing_type=sa.Integer(),
        nullable=False,
        schema=SCHEMA,
    )
