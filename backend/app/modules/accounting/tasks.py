"""Celery-задачи подсистемы «Домашняя бухгалтерия».

Таск — тонкая обёртка: открывает сессию БД и вызывает чистую функцию
``interest.accrue_daily_interest`` (вся логика и тесты — там, без брокера).
"""

import logging
from datetime import date
from typing import Optional

from app.core.celery_app import celery_app
from app.core.database import SessionLocal
from app.modules.accounting import interest

logger = logging.getLogger(__name__)


@celery_app.task(name="accounting.accrue_daily_interest")
def accrue_daily_interest_task(day_iso: Optional[str] = None) -> dict:
    """Начисляет проценты по накопительным счетам за день ``day_iso`` (YYYY-MM-DD).

    Без аргумента день = вчера UTC (так таск и запускается по расписанию
    в 00:05 UTC). Явная дата — для ручного пересчёта за конкретный день.
    """
    day = date.fromisoformat(day_iso) if day_iso else None
    db = SessionLocal()
    try:
        return interest.accrue_daily_interest(db, day)
    finally:
        db.close()
