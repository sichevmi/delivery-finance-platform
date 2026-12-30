"""zero_credit_initial_balance

Зануляет ``accounting.acc_accounts.initial_balance`` у счетов типов
``credit`` и ``credit_card``.

Причина: «начальный остаток» для этих типов не имеет смысла — кредитная
карта открывается без собственных денег (баланс = «минус долг»), кредит —
«минус долг по графику». Раньше значение из формы сохранялось как есть
(например 170 232,14 ₽ у кредитки) и прибавлялось к балансу, из-за чего
баланс переставал быть равным «минус долг».

API уже игнорирует ``initial_balance`` для этих типов
(``services._account_balance``, ``services._account_out``, create/update
счёта), миграция зануляет уже сохранённые значения, чтобы старые строки не
давали артефактов в БД.

Миграция НЕ применяется к стенду без согласования.

Revision ID: c7d8e9f0a1b2
Revises: b6c7d8e9f0a1
Create Date: 2026-12-30 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, None] = "b6c7d8e9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"


def upgrade() -> None:
    op.execute(
        f"""
        UPDATE {SCHEMA}.acc_accounts
        SET initial_balance = 0,
            updated_at = (now() AT TIME ZONE 'utc')
        WHERE type IN ('credit', 'credit_card')
          AND initial_balance <> 0
        """
    )


def downgrade() -> None:
    # Исходные (ошибочные) значения утрачены: восстановить их неоткуда.
    pass
