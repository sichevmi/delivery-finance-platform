"""add_credit_disbursement_transaction

Revision ID: b6c7d8e9f0a1
Revises: a5b6c7d8e9f0
Create Date: 2026-12-30 09:00:00.000000

Счёт «Кредит»: ссылка на операцию выдачи кредита
(``accounting.acc_accounts.disbursement_transaction_id``).

Дополняет ревизию ``a5b6c7d8e9f0`` (условия кредита и график платежей): при
выдаче кредита создаётся income-операция на счёте-источнике
(``source='credit_disbursement'``), а счёт хранит ссылку на неё — по ссылке
операция исключается из отчётов, пересоздаётся при изменении условий до
первой оплаты и попадает в «Операции по кредиту».
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b6c7d8e9f0a1"
down_revision: Union[str, None] = "a5b6c7d8e9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"

FK_NAME = "fk_acc_accounts_disbursement_transaction"


def upgrade() -> None:
    op.add_column(
        "acc_accounts",
        sa.Column("disbursement_transaction_id", sa.Integer(), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        FK_NAME,
        "acc_accounts",
        "acc_transactions",
        ["disbursement_transaction_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(FK_NAME, "acc_accounts", type_="foreignkey", schema=SCHEMA)
    op.drop_column("acc_accounts", "disbursement_transaction_id", schema=SCHEMA)
