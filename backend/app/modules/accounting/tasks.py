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

# Воркер импортирует только accounting-модули (без FastAPI-роутеров, как в
# app.main), поэтому модель User нужно зарегистрировать в Base.metadata явно.
# Иначе FK acc_*.user_id → users.id не резолвится и на первом flush/commit
# SQLAlchemy падает с NoReferencedTableError: could not find table 'users'.
from app.modules.users import models as _users_models  # noqa: F401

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
