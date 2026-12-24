"""create_accounting_schema_tables

Revision ID: e1a2c3d4f5a6
Revises: c3d4e5f6a7b8
Create Date: 2026-12-23 12:00:00.000000

Подсистема «Домашняя бухгалтерия»: отдельная схема ``accounting``
с таблицами ``acc_accounts``, ``acc_categories``, ``acc_transactions``.
Таблицы доставки/смен/пользователей (public) не затрагиваются.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e1a2c3d4f5a6"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"


def upgrade() -> None:
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

    op.create_table(
        "acc_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False, server_default="cash"),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="RUB"),
        sa.Column("initial_balance", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema=SCHEMA,
    )
    op.create_index("ix_acc_accounts_id", "acc_accounts", ["id"], unique=False, schema=SCHEMA)
    op.create_index(
        "ix_acc_accounts_user", "acc_accounts", ["user_id"], unique=False, schema=SCHEMA
    )

    op.create_table(
        "acc_categories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("icon", sa.String(length=32), nullable=True),
        sa.Column("color", sa.String(length=16), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["parent_id"], [f"{SCHEMA}.acc_categories.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema=SCHEMA,
    )
    op.create_index("ix_acc_categories_id", "acc_categories", ["id"], unique=False, schema=SCHEMA)
    op.create_index(
        "ix_acc_categories_user_kind",
        "acc_categories",
        ["user_id", "kind"],
        unique=False,
        schema=SCHEMA,
    )

    op.create_table(
        "acc_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["account_id"], [f"{SCHEMA}.acc_accounts.id"]),
        sa.ForeignKeyConstraint(["category_id"], [f"{SCHEMA}.acc_categories.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_transactions_id", "acc_transactions", ["id"], unique=False, schema=SCHEMA
    )
    op.create_index(
        "ix_acc_transactions_user_occurred",
        "acc_transactions",
        ["user_id", "occurred_at"],
        unique=False,
        schema=SCHEMA,
    )
    op.create_index(
        "ix_acc_transactions_user_category",
        "acc_transactions",
        ["user_id", "category_id"],
        unique=False,
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_acc_transactions_user_category", table_name="acc_transactions", schema=SCHEMA)
    op.drop_index("ix_acc_transactions_user_occurred", table_name="acc_transactions", schema=SCHEMA)
    op.drop_index("ix_acc_transactions_id", table_name="acc_transactions", schema=SCHEMA)
    op.drop_table("acc_transactions", schema=SCHEMA)

    op.drop_index("ix_acc_categories_user_kind", table_name="acc_categories", schema=SCHEMA)
    op.drop_index("ix_acc_categories_id", table_name="acc_categories", schema=SCHEMA)
    op.drop_table("acc_categories", schema=SCHEMA)

    op.drop_index("ix_acc_accounts_user", table_name="acc_accounts", schema=SCHEMA)
    op.drop_index("ix_acc_accounts_id", table_name="acc_accounts", schema=SCHEMA)
    op.drop_table("acc_accounts", schema=SCHEMA)

    op.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
