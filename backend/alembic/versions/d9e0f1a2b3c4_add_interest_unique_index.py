"""add_interest_unique_index

Идемпотентность ежедневного начисления процентов на уровне БД: частичный
уникальный индекс ``ux_acc_transactions_interest_day`` по
``(account_id, occurred_at) WHERE source = 'interest'``.

``occurred_at`` у начисления процентов всегда равен ``D 00:00``, поэтому пара
``(account_id, occurred_at)`` однозначно задаёт «счёт + день» — индекс не даёт
создать два начисления за один день по одному счёту даже при гонке двух
запусков задачи (beat + ручной пересчёт, две реплики воркера, второй контур
с тем же расписанием на ту же БД).

Перед созданием индекса удаляются уже накопленные дубли: на один счёт за один
день остаётся запись с минимальным ``id``.

Миграция НЕ применяется к стенду без согласования.

Revision ID: d9e0f1a2b3c4
Revises: f5a6b7c8d9e0
Create Date: 2026-12-31 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d9e0f1a2b3c4"
down_revision: Union[str, None] = "f5a6b7c8d9e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"
INDEX_NAME = "ux_acc_transactions_interest_day"


def upgrade() -> None:
    # --- 1. Дедупликация: остаётся одна запись (min id) на счёт за день ---
    op.execute(
        f"""
        DELETE FROM {SCHEMA}.acc_transactions AS dup
        USING {SCHEMA}.acc_transactions AS keep
        WHERE dup.source = 'interest'
          AND keep.source = 'interest'
          AND dup.account_id = keep.account_id
          AND dup.occurred_at = keep.occurred_at
          AND dup.id > keep.id
        """
    )

    # --- 2. Частичный уникальный индекс: одно начисление % на счёт в день ---
    op.create_index(
        INDEX_NAME,
        "acc_transactions",
        ["account_id", "occurred_at"],
        unique=True,
        schema=SCHEMA,
        postgresql_where=sa.text("source = 'interest'"),
    )


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name="acc_transactions", schema=SCHEMA)
