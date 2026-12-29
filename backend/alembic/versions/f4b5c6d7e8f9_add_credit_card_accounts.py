"""add_credit_card_accounts

Revision ID: f4b5c6d7e8f9
Revises: e2f3a4b5c6d7
Create Date: 2026-12-29 18:00:00.000000

Тип счёта «Кредитная карта» (льготный период, выписка 8-го, платёж 1-го,
лимит на переводы за расчётный месяц):

* ``accounting.acc_accounts`` — ``statement_day`` (день выписки, фикс 8),
  ``payment_day`` (день платежа, фикс 1), ``grace_period_days`` (длина
  льготного периода в днях), ``transfer_limit`` (лимит переводов за
  расчётный месяц 8–7, редактируемый);
* CHECK по типу расширяется значением ``credit_card``; CHECK кредитного
  лимита распространяется и на ``credit_card``; новые CHECK-и: сроки
  кредитной карты (выписка 8, платёж 1, грейс > 0) и неотрицательный
  лимит переводов.

Миграция НЕ применяется к стенду без согласования.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4b5c6d7e8f9"
down_revision: Union[str, None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"


def upgrade() -> None:
    # --- acc_accounts: параметры кредитной карты ---
    op.add_column(
        "acc_accounts",
        sa.Column("statement_day", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("payment_day", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("grace_period_days", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("transfer_limit", sa.Numeric(12, 2), nullable=True),
        schema=SCHEMA,
    )

    # --- типы счетов: + credit_card ---
    op.drop_constraint("ck_acc_accounts_type", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_type",
        "acc_accounts",
        "type IN ('cash', 'card', 'savings', 'split', 'credit_card')",
        schema=SCHEMA,
    )
    op.drop_constraint("ck_acc_accounts_credit_limit", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_credit_limit",
        "acc_accounts",
        "type NOT IN ('split', 'credit_card') "
        "OR (credit_limit IS NOT NULL AND credit_limit > 0)",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_accounts_credit_card_terms",
        "acc_accounts",
        "type <> 'credit_card' "
        "OR (statement_day = 8 AND payment_day = 1 "
        "AND grace_period_days IS NOT NULL AND grace_period_days > 0)",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_accounts_transfer_limit",
        "acc_accounts",
        "transfer_limit IS NULL OR transfer_limit >= 0",
        schema=SCHEMA,
    )


def downgrade() -> None:
    conn = op.get_bind()
    credit_cards = conn.execute(
        sa.text(f"SELECT count(*) FROM {SCHEMA}.acc_accounts WHERE type = 'credit_card'")
    ).scalar()
    if credit_cards:
        raise RuntimeError(
            "Нельзя откатить миграцию: есть счета «Кредитная карта» "
            f"({credit_cards} шт.). Смените им тип вручную."
        )

    op.drop_constraint(
        "ck_acc_accounts_transfer_limit", "acc_accounts", type_="check", schema=SCHEMA
    )
    op.drop_constraint(
        "ck_acc_accounts_credit_card_terms", "acc_accounts", type_="check", schema=SCHEMA
    )
    op.drop_constraint("ck_acc_accounts_credit_limit", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_credit_limit",
        "acc_accounts",
        "type <> 'split' OR (credit_limit IS NOT NULL AND credit_limit > 0)",
        schema=SCHEMA,
    )
    op.drop_constraint("ck_acc_accounts_type", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_type",
        "acc_accounts",
        "type IN ('cash', 'card', 'savings', 'split')",
        schema=SCHEMA,
    )
    op.drop_column("acc_accounts", "transfer_limit", schema=SCHEMA)
    op.drop_column("acc_accounts", "grace_period_days", schema=SCHEMA)
    op.drop_column("acc_accounts", "payment_day", schema=SCHEMA)
    op.drop_column("acc_accounts", "statement_day", schema=SCHEMA)
