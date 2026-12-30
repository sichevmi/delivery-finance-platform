"""add_credit_accounts

Revision ID: a5b6c7d8e9f0
Revises: f4b5c6d7e8f9
Create Date: 2026-12-29 20:00:00.000000

Тип счёта «Кредит» (аннуитетные/дифференцированные платежи, график с
principal/interest, погашение переводом, проценты отдельным расходом):

* ``accounting.acc_accounts`` — ``term_months`` (срок в месяцах),
  ``payment_type`` (``annuity`` | ``differentiated``), ``first_payment_date``
  (дата первого платежа, вводится вручную); CHECK по типу расширяется
  значением ``credit``; CHECK кредитного лимита распространяется и на
  ``credit``; новые CHECK-и: условия кредита (срок > 0, тип платежей,
  дата первого платежа, ставка, счёт-источник) и допустимые значения
  ``payment_type``;
* ``accounting.acc_credit_payments`` — график платежей по кредиту
  (дата, сумма, principal, interest, признак оплаты, дата оплаты, статус,
  перевод на основной долг, расход на проценты).

Миграция НЕ применяется к стенду без согласования.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a5b6c7d8e9f0"
down_revision: Union[str, None] = "f4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"


def upgrade() -> None:
    # --- acc_accounts: параметры кредита ---
    op.add_column(
        "acc_accounts",
        sa.Column("term_months", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("payment_type", sa.String(length=14), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("first_payment_date", sa.Date(), nullable=True),
        schema=SCHEMA,
    )

    # --- типы счетов: + credit ---
    op.drop_constraint("ck_acc_accounts_type", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_type",
        "acc_accounts",
        "type IN ('cash', 'card', 'savings', 'split', 'credit_card', 'credit')",
        schema=SCHEMA,
    )
    op.drop_constraint("ck_acc_accounts_credit_limit", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_credit_limit",
        "acc_accounts",
        "type NOT IN ('split', 'credit_card', 'credit') "
        "OR (credit_limit IS NOT NULL AND credit_limit > 0)",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_accounts_credit_terms",
        "acc_accounts",
        "type <> 'credit' "
        "OR (term_months IS NOT NULL AND term_months > 0 "
        "AND payment_type IN ('annuity', 'differentiated') "
        "AND first_payment_date IS NOT NULL "
        "AND interest_rate IS NOT NULL AND interest_rate >= 0 "
        "AND payment_account_id IS NOT NULL)",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_accounts_credit_payment_type",
        "acc_accounts",
        "payment_type IS NULL OR payment_type IN ('annuity', 'differentiated')",
        schema=SCHEMA,
    )

    # --- acc_credit_payments: график платежей по кредиту ---
    op.create_table(
        "acc_credit_payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("principal", sa.Numeric(12, 2), nullable=False),
        sa.Column("interest", sa.Numeric(12, 2), nullable=False),
        sa.Column("paid", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paid_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="pending"),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("interest_transaction_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["account_id"], [f"{SCHEMA}.acc_accounts.id"]),
        sa.ForeignKeyConstraint(
            ["transaction_id"], [f"{SCHEMA}.acc_transactions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["interest_transaction_id"], [f"{SCHEMA}.acc_transactions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("status IN ('pending', 'paid')", name="ck_acc_credit_payments_status"),
        sa.CheckConstraint("(paid) = (status = 'paid')", name="ck_acc_credit_payments_status_paid"),
        sa.CheckConstraint("paid OR paid_date IS NULL", name="ck_acc_credit_payments_paid_date"),
        sa.CheckConstraint("amount > 0", name="ck_acc_credit_payments_amount"),
        sa.CheckConstraint(
            "amount = principal + interest", name="ck_acc_credit_payments_amount_parts"
        ),
        sa.CheckConstraint("principal >= 0 AND interest >= 0", name="ck_acc_credit_payments_parts"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_credit_payments_id", "acc_credit_payments", ["id"], unique=False, schema=SCHEMA
    )
    op.create_index(
        "ix_acc_credit_payments_user",
        "acc_credit_payments",
        ["user_id"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_credit_payments_account_due",
        "acc_credit_payments",
        ["account_id", "due_date"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_credit_payments_status_due",
        "acc_credit_payments",
        ["status", "due_date"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_credit_payments_transaction",
        "acc_credit_payments",
        ["transaction_id"],
        unique=False,
        schema=SCHEMA,
    )


def downgrade() -> None:
    conn = op.get_bind()
    credits = conn.execute(
        sa.text(f"SELECT count(*) FROM {SCHEMA}.acc_accounts WHERE type = 'credit'")
    ).scalar()
    if credits:
        raise RuntimeError(
            "Нельзя откатить миграцию: есть счета «Кредит» "
            f"({credits} шт.). Смените им тип вручную."
        )

    op.drop_index(
        "ix_acc_credit_payments_transaction", table_name="acc_credit_payments", schema=SCHEMA
    )
    op.drop_index(
        "ix_acc_credit_payments_status_due", table_name="acc_credit_payments", schema=SCHEMA
    )
    op.drop_index(
        "ix_acc_credit_payments_account_due", table_name="acc_credit_payments", schema=SCHEMA
    )
    op.drop_index("ix_acc_credit_payments_user", table_name="acc_credit_payments", schema=SCHEMA)
    op.drop_index("ix_acc_credit_payments_id", table_name="acc_credit_payments", schema=SCHEMA)
    op.drop_table("acc_credit_payments", schema=SCHEMA)

    op.drop_constraint(
        "ck_acc_accounts_credit_payment_type", "acc_accounts", type_="check", schema=SCHEMA
    )
    op.drop_constraint("ck_acc_accounts_credit_terms", "acc_accounts", type_="check", schema=SCHEMA)
    op.drop_constraint("ck_acc_accounts_credit_limit", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_credit_limit",
        "acc_accounts",
        "type NOT IN ('split', 'credit_card') "
        "OR (credit_limit IS NOT NULL AND credit_limit > 0)",
        schema=SCHEMA,
    )
    op.drop_constraint("ck_acc_accounts_type", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_type",
        "acc_accounts",
        "type IN ('cash', 'card', 'savings', 'split', 'credit_card')",
        schema=SCHEMA,
    )
    op.drop_column("acc_accounts", "first_payment_date", schema=SCHEMA)
    op.drop_column("acc_accounts", "payment_type", schema=SCHEMA)
    op.drop_column("acc_accounts", "term_months", schema=SCHEMA)
