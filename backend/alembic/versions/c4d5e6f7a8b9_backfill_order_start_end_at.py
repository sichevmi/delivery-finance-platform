"""backfill_order_start_end_at

Бэкфилл таймстампов для старых записей:
- orders.end_at   = created_at
- orders.start_at = created_at - total_time_seconds (если total_time_seconds > 0),
                    иначе start_at = end_at

Правила:
- заполняются только строки, где start_at/end_at IS NULL (данные нового клиента
  не перезаписываются);
- deliveries.start_at / deliveries.end_at НЕ заполняются (остаются NULL):
  сегментные таймстампы для старых доставок не сохранялись, данные не выдумываем;
- для orders значения приблизительные (created_at = момент завершения маршрута).

Миграция НЕ применяется к стенду без согласования.

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-12-21 14:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4d5e6f7a8b9"
down_revision: Union[str, None] = "b3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. end_at = created_at (created_at заказа = момент завершения маршрута)
    op.execute(
        """
        UPDATE orders
           SET end_at = created_at
         WHERE end_at IS NULL
           AND created_at IS NOT NULL
        """
    )

    # 2. start_at = end_at - total_time_seconds, если длительность известна
    op.execute(
        """
        UPDATE orders
           SET start_at = end_at - (total_time_seconds * interval '1 second')
         WHERE start_at IS NULL
           AND end_at IS NOT NULL
           AND total_time_seconds > 0
        """
    )

    # 3. остальным (total_time_seconds = 0 / NULL) — нулевая длительность
    op.execute(
        """
        UPDATE orders
           SET start_at = end_at
         WHERE start_at IS NULL
           AND end_at IS NOT NULL
        """
    )

    # deliveries: start_at/end_at намеренно остаются NULL (см. docstring)


def downgrade() -> None:
    # Данные бэкфилла неотличимы от данных, записанных новым клиентом,
    # поэтому откат обнуляет все заполненные start_at/end_at.
    # Старые поля (created_at, total_time_seconds, time_*) не затрагиваются.
    op.execute(
        "UPDATE orders SET start_at = NULL, end_at = NULL WHERE start_at IS NOT NULL OR end_at IS NOT NULL"
    )
    op.execute(
        "UPDATE deliveries SET start_at = NULL, end_at = NULL WHERE start_at IS NOT NULL OR end_at IS NOT NULL"
    )
