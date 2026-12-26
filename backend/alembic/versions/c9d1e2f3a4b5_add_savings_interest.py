"""add_savings_interest

Revision ID: c9d1e2f3a4b5
Revises: b2c3d4e5f6a7
Create Date: 2026-12-26 12:00:00.000000

Накопительный счёт «Сейв» (type='savings') с ежедневным начислением процентов
по плавающей ставке:

* ``accounting.acc_accounts`` — ставки (базовая / промо / условная), срок промо,
  счёт-условие (FK на ``acc_accounts``, ON DELETE SET NULL), тип/сумма условия,
  периодичность выплаты (``interest_payout``, по умолчанию ``daily``);
* ``accounting.acc_categories`` — флаг ``is_system`` (системная категория
  «Проценты по вкладу»);
* ``accounting.acc_transactions`` — ``source`` (manual/interest/import) и
  ``is_system`` (визуальная пометка «%», операции остаются редактируемыми).

Типы счетов: остаются ``cash``, ``card``, ``savings``; ``bank`` переводится
в ``savings`` (ставка NULL — проценты не начисляются) + CHECK-ограничение.

Миграция НЕ применяется к стенду без согласования.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c9d1e2f3a4b5"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"
FK_NAME = "fk_acc_accounts_condition_account"
INDEX_NAME = "ix_acc_accounts_condition_account"
CHECK_NAME = "ck_acc_accounts_type"


def upgrade() -> None:
    # --- acc_accounts: параметры процентов ---
    op.add_column(
        "acc_accounts",
        sa.Column("interest_rate", sa.Numeric(6, 3), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("interest_rate_promo", sa.Numeric(6, 3), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("promo_until", sa.Date(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("interest_rate_conditional", sa.Numeric(6, 3), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("condition_account_id", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("interest_payout", sa.String(length=20), nullable=False, server_default="daily"),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("condition_type", sa.String(length=20), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_accounts",
        sa.Column("condition_amount", sa.Numeric(12, 2), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        FK_NAME,
        "acc_accounts",
        "acc_accounts",
        ["condition_account_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )
    op.create_index(INDEX_NAME, "acc_accounts", ["condition_account_id"], schema=SCHEMA)

    # --- acc_categories: системная категория «Проценты по вкладу» ---
    op.add_column(
        "acc_categories",
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema=SCHEMA,
    )

    # --- acc_transactions: источник и пометка «%» ---
    op.add_column(
        "acc_transactions",
        sa.Column("source", sa.String(length=20), nullable=False, server_default="manual"),
        schema=SCHEMA,
    )
    op.add_column(
        "acc_transactions",
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()),
        schema=SCHEMA,
    )

    # --- типы счетов: bank → savings (ставка NULL — начисления не идут) ---
    op.execute(f"UPDATE {SCHEMA}.acc_accounts SET type = 'savings' WHERE type = 'bank'")
    op.execute(
        f"UPDATE {SCHEMA}.acc_accounts SET type = 'cash' "
        f"WHERE type NOT IN ('cash', 'card', 'savings')"
    )
    op.create_check_constraint(
        CHECK_NAME,
        "acc_accounts",
        "type IN ('cash', 'card', 'savings')",
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint(CHECK_NAME, "acc_accounts", type_="check", schema=SCHEMA)
    # Обратный перевод savings → bank не выполняется: разделение
    # «накопительный счёт» и «банк» осознанно необратимо.

    op.drop_column("acc_transactions", "is_system", schema=SCHEMA)
    op.drop_column("acc_transactions", "source", schema=SCHEMA)

    op.drop_column("acc_categories", "is_system", schema=SCHEMA)

    op.drop_index(INDEX_NAME, table_name="acc_accounts", schema=SCHEMA)
    op.drop_constraint(FK_NAME, "acc_accounts", type_="foreignkey", schema=SCHEMA)
    op.drop_column("acc_accounts", "condition_amount", schema=SCHEMA)
    op.drop_column("acc_accounts", "condition_type", schema=SCHEMA)
    op.drop_column("acc_accounts", "interest_payout", schema=SCHEMA)
    op.drop_column("acc_accounts", "condition_account_id", schema=SCHEMA)
    op.drop_column("acc_accounts", "interest_rate_conditional", schema=SCHEMA)
    op.drop_column("acc_accounts", "promo_until", schema=SCHEMA)
    op.drop_column("acc_accounts", "interest_rate_promo", schema=SCHEMA)
    op.drop_column("acc_accounts", "interest_rate", schema=SCHEMA)
