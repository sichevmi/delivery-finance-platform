"""migrate_category_icons_to_lucide_keys

Revision ID: b2c3d4e5f6a7
Revises: e1a2c3d4f5a6
Create Date: 2026-12-25 12:00:00.000000

Перевод иконок категорий бухгалтерии с эмодзи на ключи lucide-react
(kebab-case) + простановка цвета из палитры, если он не задан.
Затрагивает только схему ``accounting`` (таблицы public не трогаются).

Эмодзи в SQL заданы через ``chr(кодовая_точка)``: файл остаётся ASCII-only,
поэтому ``alembic upgrade --sql`` работает в консоли с любой кодировкой
(cp1251 не умеет печатать эмодзи).

Миграция НЕ применяется к стенду без согласования.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "e1a2c3d4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "accounting"

# (кодовые точки эмодзи, ключ lucide, цвет палитры). Покрывает дефолтные
# категории (services.DEFAULT_*_CATEGORIES) и часто встречающиеся ручные.
ICON_MAP = [
    ((0x1F6D2,), "shopping-cart", "#f97316"),  # корзина
    ((0x1F68C,), "bus", "#3b82f6"),  # автобус
    ((0x1F3E0,), "house", "#eab308"),  # дом
    ((0x1F48A,), "pill", "#ef4444"),  # таблетка
    ((0x1F3AE,), "gamepad-2", "#a855f7"),  # геймпад
    ((0x2796,), "circle-minus", "#6366f1"),  # тяжёлый минус
    ((0x1F4BC,), "briefcase", "#22c55e"),  # портфель
    ((0x1F4BB,), "laptop", "#3b82f6"),  # ноутбук
    ((0x1F381,), "gift", "#ec4899"),  # подарок
    ((0x2795,), "circle-plus", "#14b8a6"),  # тяжёлый плюс
    ((0x1F695,), "car", "#eab308"),  # такси
    ((0x1F354,), "utensils", "#f97316"),  # бургер
    ((0x2615,), "coffee", "#eab308"),  # кофе
    ((0x1F3E5,), "heart-pulse", "#ef4444"),  # больница
    ((0x1F3AC,), "film", "#a855f7"),  # кино
    ((0x1F4F1,), "smartphone", "#3b82f6"),  # телефон
    ((0x1F455,), "shirt", "#ec4899"),  # футболка
    ((0x1F43E,), "paw-print", "#14b8a6"),  # лапа
    ((0x2708, 0xFE0F), "plane", "#3b82f6"),  # самолёт (с variation selector)
    ((0x1F4DA,), "book-open", "#6366f1"),  # книги
]


def _emoji_sql(codepoints: tuple[int, ...]) -> str:
    """SQL-выражение для эмодзи (ASCII-only, работает в offline --sql)."""
    return " || ".join(f"chr({cp})" for cp in codepoints)


def upgrade() -> None:
    for codepoints, icon, color in ICON_MAP:
        op.execute(
            f"UPDATE {SCHEMA}.acc_categories "
            f"SET icon = '{icon}', color = COALESCE(color, '{color}') "
            f"WHERE icon = {_emoji_sql(codepoints)}"
        )


def downgrade() -> None:
    for codepoints, icon, _color in ICON_MAP:
        op.execute(
            f"UPDATE {SCHEMA}.acc_categories "
            f"SET icon = {_emoji_sql(codepoints)} WHERE icon = '{icon}'"
        )
