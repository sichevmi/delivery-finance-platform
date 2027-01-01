"""add_card_auto_topup

Авто-пополнение карты (``type='card'``) с накопительного счёта:

* ``funding_account_id`` — счёт-источник пополнения (FK на ``acc_accounts``,
  только ``type='savings'``, проверяется в сервисе);
* ``funding_enabled`` — включено ли авто-пополнение (по умолчанию выключено);
* ``funding_limit`` — лимит авто-пополнений за календарный месяц, ₽
  (NULL — без лимита).

CHECK ``ck_acc_accounts_funding_not_self`` запрещает ссылку счёта на самого
себя. Переводы авто-пополнения пишутся в ``acc_transactions`` с
``source='auto_topup'`` и ``is_system=true``.

Миграция НЕ применяется к стенду без согласования.

Revision ID: e3f4a5b6c7d8
Revises: c8d9e0f1a2b3
Create Date: 2026-12-31 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3f4a5b6c7d8"
down_revision: Union[str, None] = "c8d9e0f1a2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"
TABLE = "acc_accounts"


def upgrade() -> None:
    # --- 1. Счёт-источник авто-пополнения ---
    op.add_column(
        TABLE,
        sa.Column("funding_account_id", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "fk_acc_accounts_funding_account",
        TABLE,
        TABLE,
        ["funding_account_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_acc_accounts_funding_account",
        TABLE,
        ["funding_account_id"],
        schema=SCHEMA,
    )

    # --- 2. Флаг включения и месячный лимит ---
    op.add_column(
        TABLE,
        sa.Column(
            "funding_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        schema=SCHEMA,
    )
    op.add_column(
        TABLE,
        sa.Column("funding_limit", sa.Numeric(12, 2), nullable=True),
        schema=SCHEMA,
    )

    # --- 3. Запреты: ссылка на себя и неположительный лимит ---
    op.create_check_constraint(
        "ck_acc_accounts_funding_not_self",
        TABLE,
        "funding_account_id IS NULL OR funding_account_id <> id",
        schema=SCHEMA,
    )
    op.create_check_constraint(
        "ck_acc_accounts_funding_limit",
        TABLE,
        "funding_limit IS NULL OR funding_limit > 0",
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint("ck_acc_accounts_funding_limit", TABLE, type_="check", schema=SCHEMA)
    op.drop_constraint("ck_acc_accounts_funding_not_self", TABLE, type_="check", schema=SCHEMA)
    op.drop_column(TABLE, "funding_limit", schema=SCHEMA)
    op.drop_column(TABLE, "funding_enabled", schema=SCHEMA)
    op.drop_index("ix_acc_accounts_funding_account", TABLE, schema=SCHEMA)
    op.drop_constraint("fk_acc_accounts_funding_account", TABLE, type_="foreignkey", schema=SCHEMA)
    op.drop_column(TABLE, "funding_account_id", schema=SCHEMA)
