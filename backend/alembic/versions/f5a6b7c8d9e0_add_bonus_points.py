"""add_bonus_points

Бонусы/кэшбэк (Яндекс Пэй, Тинькофф):

* ``accounting.acc_transactions.mcc`` — MCC-код операции (4 цифры, NULL пока
  не задан) + CHECK на длину;
* ``accounting.acc_bonus_accounts`` — бонусная программа на счёте-карте
  (program, points_balance, point_value, monthly_limit, level);
* ``accounting.acc_bonus_categories`` — категории кэшбэка на месяц со ставкой;
* ``accounting.acc_category_mcc`` — маппинг «MCC → категория» пользователя;
* ``accounting.acc_bonus_excluded_mcc`` — исключённые из кэшбэка MCC;
* ``accounting.acc_bonus_transactions`` — история начислений/списаний баллов.

Миграция НЕ применяется к стенду без согласования.

Revision ID: f5a6b7c8d9e0
Revises: e8f9a0b1c2d3
Create Date: 2026-12-30 15:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f5a6b7c8d9e0"
down_revision: Union[str, None] = "e8f9a0b1c2d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"


def upgrade() -> None:
    # --- acc_transactions.mcc ---
    op.add_column(
        "acc_transactions",
        sa.Column("mcc", sa.String(length=4), nullable=True),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_transactions_mcc",
        "acc_transactions",
        "mcc IS NULL OR length(mcc) = 4",
        schema=SCHEMA,
    )

    # --- acc_bonus_accounts ---
    op.create_table(
        "acc_bonus_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("program", sa.String(length=20), nullable=False),
        sa.Column("points_balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("point_value", sa.Numeric(8, 3), nullable=False, server_default="1.000"),
        sa.Column("monthly_limit", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column("level", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["account_id"], [f"{SCHEMA}.acc_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", name="uq_acc_bonus_accounts_account"),
        sa.CheckConstraint(
            "program IN ('yandex_pay', 'tinkoff')", name="ck_acc_bonus_accounts_program"
        ),
        sa.CheckConstraint("points_balance >= 0", name="ck_acc_bonus_accounts_points_balance"),
        sa.CheckConstraint("point_value > 0", name="ck_acc_bonus_accounts_point_value"),
        sa.CheckConstraint("monthly_limit >= 0", name="ck_acc_bonus_accounts_monthly_limit"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_bonus_accounts_id", "acc_bonus_accounts", ["id"], unique=False, schema=SCHEMA
    )
    op.create_index(
        "ix_acc_bonus_accounts_user", "acc_bonus_accounts", ["user_id"], unique=False, schema=SCHEMA
    )

    # --- acc_bonus_categories ---
    op.create_table(
        "acc_bonus_categories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bonus_account_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("rate", sa.Numeric(5, 2), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["bonus_account_id"], [f"{SCHEMA}.acc_bonus_accounts.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["category_id"], [f"{SCHEMA}.acc_categories.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "bonus_account_id",
            "category_id",
            "month",
            "year",
            name="uq_acc_bonus_categories_period",
        ),
        sa.CheckConstraint("rate > 0", name="ck_acc_bonus_categories_rate"),
        sa.CheckConstraint("month >= 1 AND month <= 12", name="ck_acc_bonus_categories_month"),
        sa.CheckConstraint("year >= 2000 AND year <= 2100", name="ck_acc_bonus_categories_year"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_bonus_categories_id", "acc_bonus_categories", ["id"], unique=False, schema=SCHEMA
    )
    op.create_index(
        "ix_acc_bonus_categories_bonus_account",
        "acc_bonus_categories",
        ["bonus_account_id"],
        unique=False,
        schema=SCHEMA,
    )

    # --- acc_category_mcc ---
    op.create_table(
        "acc_category_mcc",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("mcc", sa.String(length=4), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["category_id"], [f"{SCHEMA}.acc_categories.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "mcc", name="uq_acc_category_mcc_user_mcc"),
        sa.CheckConstraint("length(mcc) = 4", name="ck_acc_category_mcc_mcc_len"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_category_mcc_id", "acc_category_mcc", ["id"], unique=False, schema=SCHEMA
    )

    # --- acc_bonus_excluded_mcc ---
    op.create_table(
        "acc_bonus_excluded_mcc",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("mcc", sa.String(length=4), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "mcc", name="uq_acc_bonus_excluded_mcc_user_mcc"),
        sa.CheckConstraint("length(mcc) = 4", name="ck_acc_bonus_excluded_mcc_mcc_len"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_bonus_excluded_mcc_id",
        "acc_bonus_excluded_mcc",
        ["id"],
        unique=False,
        schema=SCHEMA,
    )

    # --- acc_bonus_transactions ---
    op.create_table(
        "acc_bonus_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("bonus_account_id", sa.Integer(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("type", sa.String(length=10), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rate", sa.Numeric(5, 2), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=True),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["bonus_account_id"], [f"{SCHEMA}.acc_bonus_accounts.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["transaction_id"], [f"{SCHEMA}.acc_transactions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "bonus_account_id",
            "transaction_id",
            "type",
            name="uq_acc_bonus_transactions_tx_type",
        ),
        sa.CheckConstraint(
            "type IN ('accrual', 'redemption')", name="ck_acc_bonus_transactions_type"
        ),
        sa.CheckConstraint("points >= 0", name="ck_acc_bonus_transactions_points"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_bonus_transactions_id",
        "acc_bonus_transactions",
        ["id"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_bonus_transactions_account_date",
        "acc_bonus_transactions",
        ["bonus_account_id", "date"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_bonus_transactions_user_date",
        "acc_bonus_transactions",
        ["user_id", "date"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_bonus_transactions_transaction",
        "acc_bonus_transactions",
        ["transaction_id"],
        unique=False,
        schema=SCHEMA,
    )


def downgrade() -> None:
    # --- acc_bonus_transactions ---
    op.drop_index(
        "ix_acc_bonus_transactions_transaction",
        table_name="acc_bonus_transactions",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_acc_bonus_transactions_user_date",
        table_name="acc_bonus_transactions",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_acc_bonus_transactions_account_date",
        table_name="acc_bonus_transactions",
        schema=SCHEMA,
    )
    op.drop_index(
        "ix_acc_bonus_transactions_id", table_name="acc_bonus_transactions", schema=SCHEMA
    )
    op.drop_table("acc_bonus_transactions", schema=SCHEMA)

    # --- acc_bonus_excluded_mcc ---
    op.drop_index(
        "ix_acc_bonus_excluded_mcc_id", table_name="acc_bonus_excluded_mcc", schema=SCHEMA
    )
    op.drop_table("acc_bonus_excluded_mcc", schema=SCHEMA)

    # --- acc_category_mcc ---
    op.drop_index("ix_acc_category_mcc_id", table_name="acc_category_mcc", schema=SCHEMA)
    op.drop_table("acc_category_mcc", schema=SCHEMA)

    # --- acc_bonus_categories ---
    op.drop_index(
        "ix_acc_bonus_categories_bonus_account", table_name="acc_bonus_categories", schema=SCHEMA
    )
    op.drop_index("ix_acc_bonus_categories_id", table_name="acc_bonus_categories", schema=SCHEMA)
    op.drop_table("acc_bonus_categories", schema=SCHEMA)

    # --- acc_bonus_accounts ---
    op.drop_index("ix_acc_bonus_accounts_user", table_name="acc_bonus_accounts", schema=SCHEMA)
    op.drop_index("ix_acc_bonus_accounts_id", table_name="acc_bonus_accounts", schema=SCHEMA)
    op.drop_table("acc_bonus_accounts", schema=SCHEMA)

    # --- acc_transactions.mcc ---
    op.drop_constraint("ck_acc_transactions_mcc", "acc_transactions", type_="check", schema=SCHEMA)
    op.drop_column("acc_transactions", "mcc", schema=SCHEMA)
