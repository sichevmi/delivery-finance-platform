"""add_bonus_adjustment

Ручная корректировка баланса баллов (``acc_bonus_transactions``):

* ``type`` расширяется значением ``adjustment`` — начальный баланс/правка
  (CHECK ``ck_acc_bonus_transactions_type`` пересоздаётся);
* ``points`` для корректировки знаковое (+N пополнить, −N списать), поэтому
  CHECK ``ck_acc_bonus_transactions_points`` ослабляется до
  ``points >= 0 OR type = 'adjustment'``;
* новая колонка ``comment`` (до 500 символов) — например, «Начальный баланс».

Корректировка не является начислением кэшбэка: месячный лимит
(``monthly_limit``) на неё не распространяется — ``month_accrued`` считает
только ``type = 'accrual'``.

Миграция НЕ применяется к стенду без согласования.

Revision ID: c8d9e0f1a2b3
Revises: b7c8d9e0f1a2
Create Date: 2026-12-31 15:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c8d9e0f1a2b3"
down_revision: Union[str, None] = "b7c8d9e0f1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"
TABLE = "acc_bonus_transactions"
CK_TYPE = "ck_acc_bonus_transactions_type"
CK_POINTS = "ck_acc_bonus_transactions_points"
COMMENT_MAX_LEN = 500


def upgrade() -> None:
    # --- 1. Комментарий записи истории (например, «Начальный баланс») ---
    op.add_column(
        TABLE,
        sa.Column("comment", sa.String(COMMENT_MAX_LEN), nullable=True),
        schema=SCHEMA,
    )

    # --- 2. Тип записи: + adjustment ---
    op.drop_constraint(CK_TYPE, TABLE, type_="check", schema=SCHEMA)
    op.create_check_constraint(
        CK_TYPE,
        TABLE,
        "type IN ('accrual', 'redemption', 'adjustment')",
        schema=SCHEMA,
    )

    # --- 3. Знаковые баллы для корректировки ---
    op.drop_constraint(CK_POINTS, TABLE, type_="check", schema=SCHEMA)
    op.create_check_constraint(
        CK_POINTS,
        TABLE,
        "points >= 0 OR type = 'adjustment'",
        schema=SCHEMA,
    )


def downgrade() -> None:
    # Без типа ``adjustment`` старые CHECK не создадутся — снимаем корректировки.
    op.execute(f"DELETE FROM {SCHEMA}.{TABLE} WHERE type = 'adjustment'")
    op.drop_constraint(CK_POINTS, TABLE, type_="check", schema=SCHEMA)
    op.create_check_constraint(
        CK_POINTS,
        TABLE,
        "points >= 0",
        schema=SCHEMA,
    )
    op.drop_constraint(CK_TYPE, TABLE, type_="check", schema=SCHEMA)
    op.create_check_constraint(
        CK_TYPE,
        TABLE,
        "type IN ('accrual', 'redemption')",
        schema=SCHEMA,
    )
    op.drop_column(TABLE, "comment", schema=SCHEMA)
