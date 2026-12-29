"""add_split_accounts_and_transfers

Revision ID: d1e2f3a4b5c6
Revises: c9d1e2f3a4b5
Create Date: 2026-12-28 12:00:00.000000

Тип счёта «Сплит» (кредитная карта с лимитом и графиком платежей) + переводы
между счетами:

* ``accounting.acc_accounts`` — ``credit_limit`` (лимит, только для
  ``type='split'``), ``payment_account_id`` (счёт-источник платежей по сплиту,
  FK на ``acc_accounts``, ON DELETE SET NULL); CHECK по типу расширяется
  значением ``split``;
* ``accounting.acc_transactions`` — ``category_id`` становится nullable
  (перевод идёт без категории), ``to_account_id`` (счёт-получатель перевода,
  FK на ``acc_accounts``, ON DELETE SET NULL), ``transfer_group_id``
  (UUID бизнес-операции перевода); CHECK-и по ``kind``
  (``income|expense|transfer``) и согласованности полей;
* ``accounting.acc_split_purchases`` — покупки в сплит (сумма, дата, срок,
  частота, дата первого платежа, размер платежа, статус, расходная операция);
* ``accounting.acc_split_payments`` — строки графика платежей (дата, сумма,
  признак оплаты, дата оплаты, статус, перевод-оплата).

Миграция НЕ применяется к стенду без согласования.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, None] = "c9d1e2f3a4b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"


def upgrade() -> None:
    # --- acc_accounts: лимит и счёт-источник платежей по сплиту ---
    op.add_column(
        "acc_accounts",
        sa.Column("credit_limit", sa.Numeric(12, 2), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("payment_account_id", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_acc_accounts_payment_account",
        "acc_accounts",
        "acc_accounts",
        ["payment_account_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_acc_accounts_payment_account",
        "acc_accounts",
        ["payment_account_id"],
        schema=SCHEMA,
    )

    # --- типы счетов: + split ---
    op.drop_constraint("ck_acc_accounts_type", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_type",
        "acc_accounts",
        "type IN ('cash', 'card', 'savings', 'split')",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_accounts_credit_limit",
        "acc_accounts",
        "type <> 'split' OR (credit_limit IS NOT NULL AND credit_limit > 0)",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_accounts_payment_not_self",
        "acc_accounts",
        "payment_account_id IS NULL OR payment_account_id <> id",
        schema=SCHEMA,
    )

    # --- acc_transactions: переводы между счетами ---
    op.alter_column(
        "acc_transactions",
        "category_id",
        existing_type=sa.Integer(),
        nullable=True,
        schema=SCHEMA,
    )
    op.add_column(
        "acc_transactions",
        sa.Column("to_account_id", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_transactions",
        sa.Column("transfer_group_id", sa.String(length=36), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_acc_transactions_to_account",
        "acc_transactions",
        "acc_accounts",
        ["to_account_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_acc_transactions_to_account",
        "acc_transactions",
        ["to_account_id"],
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_transactions_kind",
        "acc_transactions",
        "kind IN ('income', 'expense', 'transfer')",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_transactions_category",
        "acc_transactions",
        "(kind = 'transfer' AND category_id IS NULL) "
        "OR (kind <> 'transfer' AND category_id IS NOT NULL)",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_transactions_transfer_to",
        "acc_transactions",
        "(kind = 'transfer' AND to_account_id IS NOT NULL AND to_account_id <> account_id) "
        "OR (kind <> 'transfer' AND to_account_id IS NULL)",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_transactions_group",
        "acc_transactions",
        "transfer_group_id IS NULL OR kind = 'transfer'",
        schema=SCHEMA,
    )

    # --- acc_split_purchases ---
    op.create_table(
        "acc_split_purchases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("purchase_date", sa.Date(), nullable=False),
        sa.Column("term_months", sa.Integer(), nullable=False),
        sa.Column("frequency", sa.String(length=10), nullable=False),
        sa.Column("first_payment_date", sa.Date(), nullable=False),
        sa.Column("payment_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="active"),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["account_id"], [f"{SCHEMA}.acc_accounts.id"]),
        sa.ForeignKeyConstraint(
            ["transaction_id"], [f"{SCHEMA}.acc_transactions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("term_months IN (2, 4, 6, 12, 24)", name="ck_acc_split_purchases_term"),
        sa.CheckConstraint(
            "frequency IN ('monthly', 'biweekly')", name="ck_acc_split_purchases_frequency"
        ),
        sa.CheckConstraint(
            "frequency <> 'biweekly' OR term_months = 2",
            name="ck_acc_split_purchases_biweekly_term",
        ),
        sa.CheckConstraint("status IN ('active', 'closed')", name="ck_acc_split_purchases_status"),
        sa.CheckConstraint("amount > 0", name="ck_acc_split_purchases_amount"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_split_purchases_id", "acc_split_purchases", ["id"], unique=False, schema=SCHEMA
    )
    op.create_index(
        "ix_acc_split_purchases_user",
        "acc_split_purchases",
        ["user_id"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_split_purchases_account",
        "acc_split_purchases",
        ["account_id"],
        unique=False,
        schema=SCHEMA,
    )

    # --- acc_split_payments ---
    op.create_table(
        "acc_split_payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("paid", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paid_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="pending"),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["purchase_id"], [f"{SCHEMA}.acc_split_purchases.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["account_id"], [f"{SCHEMA}.acc_accounts.id"]),
        sa.ForeignKeyConstraint(
            ["transaction_id"], [f"{SCHEMA}.acc_transactions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("status IN ('pending', 'paid')", name="ck_acc_split_payments_status"),
        sa.CheckConstraint("(paid) = (status = 'paid')", name="ck_acc_split_payments_status_paid"),
        sa.CheckConstraint("paid OR paid_date IS NULL", name="ck_acc_split_payments_paid_date"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_split_payments_id", "acc_split_payments", ["id"], unique=False, schema=SCHEMA
    )
    op.create_index(
        "ix_acc_split_payments_purchase",
        "acc_split_payments",
        ["purchase_id"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_split_payments_account_due",
        "acc_split_payments",
        ["account_id", "due_date"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_split_payments_status_due",
        "acc_split_payments",
        ["status", "due_date"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_split_payments_transaction",
        "acc_split_payments",
        ["transaction_id"],
        unique=False,
        schema=SCHEMA,
    )


def downgrade() -> None:
    conn = op.get_bind()
    transfers = conn.execute(
        sa.text(f"SELECT count(*) FROM {SCHEMA}.acc_transactions WHERE kind = 'transfer'")
    ).scalar()
    if transfers:
        raise RuntimeError(
            "Нельзя откатить миграцию: есть операции-переводы "
            f"(kind='transfer', {transfers} шт.). Удалите их вручную."
        )

    op.drop_index(
        "ix_acc_split_payments_transaction", table_name="acc_split_payments", schema=SCHEMA
    )
    op.drop_index(
        "ix_acc_split_payments_status_due", table_name="acc_split_payments", schema=SCHEMA
    )
    op.drop_index(
        "ix_acc_split_payments_account_due", table_name="acc_split_payments", schema=SCHEMA
    )
    op.drop_index("ix_acc_split_payments_purchase", table_name="acc_split_payments", schema=SCHEMA)
    op.drop_index("ix_acc_split_payments_id", table_name="acc_split_payments", schema=SCHEMA)
    op.drop_table("acc_split_payments", schema=SCHEMA)

    op.drop_index("ix_acc_split_purchases_account", table_name="acc_split_purchases", schema=SCHEMA)
    op.drop_index("ix_acc_split_purchases_user", table_name="acc_split_purchases", schema=SCHEMA)
    op.drop_index("ix_acc_split_purchases_id", table_name="acc_split_purchases", schema=SCHEMA)
    op.drop_table("acc_split_purchases", schema=SCHEMA)

    op.drop_constraint(
        "ck_acc_transactions_group", "acc_transactions", type_="check", schema=SCHEMA
    )
    op.drop_constraint(
        "ck_acc_transactions_transfer_to", "acc_transactions", type_="check", schema=SCHEMA
    )
    op.drop_constraint(
        "ck_acc_transactions_category", "acc_transactions", type_="check", schema=SCHEMA
    )
    op.drop_constraint("ck_acc_transactions_kind", "acc_transactions", type_="check", schema=SCHEMA)
    op.drop_index("ix_acc_transactions_to_account", table_name="acc_transactions", schema=SCHEMA)
    op.drop_constraint(
        "fk_acc_transactions_to_account", "acc_transactions", type_="foreignkey", schema=SCHEMA
    )
    op.drop_column("acc_transactions", "transfer_group_id", schema=SCHEMA)
    op.drop_column("acc_transactions", "to_account_id", schema=SCHEMA)
    op.alter_column(
        "acc_transactions",
        "category_id",
        existing_type=sa.Integer(),
        nullable=False,
        schema=SCHEMA,
    )

    # Сплит-счета при откате становятся обычными картами
    op.execute(f"UPDATE {SCHEMA}.acc_accounts SET type = 'card' WHERE type = 'split'")
    op.drop_constraint(
        "ck_acc_accounts_payment_not_self", "acc_accounts", type_="check", schema=SCHEMA
    )
    op.drop_constraint("ck_acc_accounts_credit_limit", "acc_accounts", type_="check", schema=SCHEMA)
    op.drop_constraint("ck_acc_accounts_type", "acc_accounts", type_="check", schema=SCHEMA)
    op.create_check_constraint(
        "ck_acc_accounts_type",
        "acc_accounts",
        "type IN ('cash', 'card', 'savings')",
        schema=SCHEMA,
    )
    op.drop_index("ix_acc_accounts_payment_account", table_name="acc_accounts", schema=SCHEMA)
    op.drop_constraint(
        "fk_acc_accounts_payment_account", "acc_accounts", type_="foreignkey", schema=SCHEMA
    )
    op.drop_column("acc_accounts", "payment_account_id", schema=SCHEMA)
    op.drop_column("acc_accounts", "credit_limit", schema=SCHEMA)
