"""convert_order_times_to_utc

Единое хранение времени в БД — naive UTC.

До этой миграции:
- orders.start_at/end_at и deliveries.start_at/end_at сохранялись в локальном
  времени устройства (naive MSK, +03:00 к UTC) — клиент слал
  DateTime.toIso8601String() без offset, а бэкенд трактовал строку как UTC;
- shifts (start_time/end_time/paused_at/resumed_at — varchar ISO с +00:00,
  created_at/updated_at — timestamp) уже хранятся в UTC.

Миграция приводит orders/deliveries к UTC: вычитает 3 часа из существующих
naive-таймстампов (orders.start_at/end_at, deliveries.start_at/end_at).
Смены не затрагиваются.

ВАЖНО: downgrade возвращает +3 часа, но преобразование неприменимо к
записям, созданным НОВЫМ APK (они уже в UTC) — поэтому downgrade безопасен
только сразу после upgrade, до появления новых данных.

Миграция НЕ применяется к стенду без согласования.

Revision ID: c3d4e5f6a7b8
Revises: b1c2d3e4f5a6
Create Date: 2026-12-23 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b1c2d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE orders
        SET start_at = start_at - interval '3 hours'
        WHERE start_at IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE orders
        SET end_at = end_at - interval '3 hours'
        WHERE end_at IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE deliveries
        SET start_at = start_at - interval '3 hours'
        WHERE start_at IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE deliveries
        SET end_at = end_at - interval '3 hours'
        WHERE end_at IS NOT NULL
        """
    )


def downgrade() -> None:
    # Обратный сдвиг (+3 часа). Корректен только до появления записей,
    # созданных новым APK (уже в UTC): для них он дал бы неверное время.
    op.execute(
        """
        UPDATE orders
        SET start_at = start_at + interval '3 hours'
        WHERE start_at IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE orders
        SET end_at = end_at + interval '3 hours'
        WHERE end_at IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE deliveries
        SET start_at = start_at + interval '3 hours'
        WHERE start_at IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE deliveries
        SET end_at = end_at + interval '3 hours'
        WHERE end_at IS NOT NULL
        """
    )
