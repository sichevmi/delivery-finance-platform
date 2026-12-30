"""add_credit_payments_paid_amount

Добавляет ``accounting.acc_credit_payments.paid_amount`` — фактически
уплаченную сумму по строке графика кредита.

Причина: при оплате банк может списать сумму, отличную от плановой строки
графика (округление процентов, частичное досрочное погашение и т.п.).
``amount`` оплаченной строки равен фактическому платежу (``principal +
interest``), ``paid_amount`` хранит именно уплаченную сумму.

Backfill: у уже оплаченных строк ``paid_amount = amount`` — фактическая
сумма до этой миграции не хранилась и совпадала с плановой.

Миграция НЕ применяется к стенду без согласования.

Revision ID: e8f9a0b1c2d3
Revises: c7d8e9f0a1b2
Create Date: 2026-12-30 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e8f9a0b1c2d3"
down_revision: Union[str, None] = "c7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"


def upgrade() -> None:
    op.add_column(
        "acc_credit_payments",
        sa.Column("paid_amount", sa.Numeric(12, 2), nullable=True),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_credit_payments_paid_amount",
        "acc_credit_payments",
        "paid_amount IS NULL OR paid_amount > 0",
        schema=SCHEMA,
    )
    op.execute(
        f"""
        UPDATE {SCHEMA}.acc_credit_payments
        SET paid_amount = amount,
            updated_at = (now() AT TIME ZONE 'utc')
        WHERE paid IS TRUE
          AND paid_amount IS NULL
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_acc_credit_payments_paid_amount",
        "acc_credit_payments",
        type_="check",
        schema=SCHEMA,
    )
    op.drop_column("acc_credit_payments", "paid_amount", schema=SCHEMA)
