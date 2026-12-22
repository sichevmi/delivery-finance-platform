"""add_client_uuid_and_order_statuses

Переход к серверной записи заказа (план B):
- orders.client_uuid (String(36), nullable) — идемпотентный ключ upsert'а,
  совпадает с локальным draftId/OrderDraft.draftId на mobile;
- unique index uq_orders_user_client_uuid (user_id, client_uuid) — один заказ
  на пользователя и client_uuid; NULL в unique-индексе не конфликтует
  (legacy-заказы без client_uuid не мешают);
- index ix_orders_user_status (user_id, status) — выборка истории/незавершённых;
- backfill статусов: старые записи писались как 'active', приводим к новой
  семантике (терминальные статусы — completed/cancelled):
    orders.status = 'active' -> 'completed'
    deliveries.status IN ('active', NULL) -> 'completed'

Миграция НЕ применяется к стенду без согласования.

Revision ID: a9b8c7d6e5f4
Revises: f7a8b9c0d1e2
Create Date: 2026-12-22 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import Column, String, inspect

# revision identifiers, used by Alembic.
revision: str = "a9b8c7d6e5f4"
down_revision: Union[str, None] = "f7a8b9c0d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "orders"
COLUMN = "client_uuid"
UNIQUE_INDEX = "uq_orders_user_client_uuid"
STATUS_INDEX = "ix_orders_user_status"


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)

    columns = {col["name"] for col in inspector.get_columns(TABLE)}
    if COLUMN not in columns:
        op.add_column(TABLE, Column(COLUMN, String(36), nullable=True))

    index_names = {idx["name"] for idx in inspector.get_indexes(TABLE)}
    if UNIQUE_INDEX not in index_names:
        op.create_index(
            UNIQUE_INDEX,
            TABLE,
            ["user_id", COLUMN],
            unique=True,
        )
    if STATUS_INDEX not in index_names:
        op.create_index(
            STATUS_INDEX,
            TABLE,
            ["user_id", "status"],
            unique=False,
        )

    # Backfill статусов: старые записи ('active') -> 'completed'.
    # Условия по status работают и в PostgreSQL, и в SQLite.
    op.execute("UPDATE orders SET status = 'completed' WHERE status = 'active'")
    op.execute(
        "UPDATE deliveries SET status = 'completed' WHERE status = 'active' OR status IS NULL"
    )


def downgrade() -> None:
    # ВНИМАНИЕ: backfill статусов необратим — исходное значение 'active'
    # не восстанавливается (после миграции оно неотличимо от новых записей).
    conn = op.get_bind()
    inspector = inspect(conn)

    index_names = {idx["name"] for idx in inspector.get_indexes(TABLE)}
    if UNIQUE_INDEX in index_names:
        op.drop_index(UNIQUE_INDEX, table_name=TABLE)
    if STATUS_INDEX in index_names:
        op.drop_index(STATUS_INDEX, table_name=TABLE)

    columns = {col["name"] for col in inspector.get_columns(TABLE)}
    if COLUMN in columns:
        op.drop_column(TABLE, COLUMN)
