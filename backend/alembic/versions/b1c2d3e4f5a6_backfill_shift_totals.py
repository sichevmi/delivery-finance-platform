"""backfill_shift_totals

Пересчёт производных от заказов полей смен (единый источник истины):
- orders_count, total_income — только по заказам status='completed';
- total_expenses, total_distance, total_order_time_seconds — по заказам
  status IN ('completed', 'cancelled') (отмена: 0 дохода и 0 в счётчике,
  но фактические расходы/пробег/время остаются в смене);
- total_expenses дополнительно включает idle-расход:
  total_idle_distance * cost_per_km, где
  cost_per_km = fuel_consumption / 100 * fuel_price + repair_cost
  (активные settings; если настроек нет — 0);
- net_profit = total_income - total_expenses;
- duration_seconds и total_idle_distance (клиентские поля) не меняются;
- пересчитываются только смены, у которых есть заказы в
  status IN ('completed', 'cancelled'): смены без заказов не затрагиваются.

Причина: PATCH /shifts/{id}/state перезаписывал totals клиентскими
значениями, из-за чего счётчик заказов/доход расходились с заказами в БД.

Миграция НЕ применяется к стенду без согласования.

Revision ID: b1c2d3e4f5a6
Revises: a9b8c7d6e5f4
Create Date: 2026-12-22 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b1c2d3e4f5a6"
down_revision: Union[str, None] = "a9b8c7d6e5f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        WITH order_agg AS (
            SELECT
                o.shift_id,
                count(*) FILTER (WHERE o.status = 'completed') AS orders_count,
                coalesce(
                    sum(o.total_income) FILTER (WHERE o.status = 'completed'), 0
                ) AS total_income,
                coalesce(sum(o.total_expenses), 0) AS order_expenses,
                coalesce(sum(o.total_distance), 0) AS total_distance,
                coalesce(
                    sum(extract(epoch FROM (o.end_at - o.start_at))::int)
                        FILTER (
                            WHERE o.start_at IS NOT NULL
                              AND o.end_at IS NOT NULL
                              AND o.end_at > o.start_at
                        ),
                    0
                ) AS order_time
            FROM orders o
            WHERE o.shift_id IS NOT NULL
              AND o.status IN ('completed', 'cancelled')
            GROUP BY o.shift_id
        ),
        cost AS (
            SELECT (fuel_consumption / 100.0 * fuel_price + repair_cost) AS cost_per_km
            FROM settings
            WHERE is_active
            ORDER BY id DESC
            LIMIT 1
        )
        UPDATE shifts s
        SET orders_count = a.orders_count,
            total_income = round(a.total_income::numeric, 2),
            total_distance = round(a.total_distance::numeric, 2),
            total_order_time_seconds = a.order_time,
            total_expenses = round(
                (
                    a.order_expenses
                    + coalesce(s.total_idle_distance, 0)
                      * coalesce((SELECT cost_per_km FROM cost), 0)
                )::numeric,
                2
            ),
            net_profit = round(
                (
                    a.total_income
                    - (
                        a.order_expenses
                        + coalesce(s.total_idle_distance, 0)
                          * coalesce((SELECT cost_per_km FROM cost), 0)
                    )
                )::numeric,
                2
            ),
            updated_at = (now() AT TIME ZONE 'utc')
        FROM order_agg a
        WHERE s.id = a.shift_id
        """
    )


def downgrade() -> None:
    # Пересчёт производных полей смены необратим: исходные (перезаписанные
    # клиентом) значения утрачены, восстановить их неоткуда.
    pass
