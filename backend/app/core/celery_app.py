"""Celery-приложение проекта (worker + beat).

Брокер и result backend — Redis (``settings.REDIS_URL``).
Расписание beat (UTC):

* ``accounting-accrue-daily-interest`` — ежедневно в 00:05 UTC начисление
  процентов по накопительным счетам за прошедший день.

Запуск (см. docker-compose: сервисы ``celery_worker`` и ``celery_beat``)::

    celery -A app.core.celery_app worker --loglevel=info --concurrency=1
    celery -A app.core.celery_app beat --loglevel=info
"""

from app.core.config import settings
from celery import Celery
from celery.schedules import crontab

celery_app = Celery(
    "delivery_finance",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.modules.accounting.tasks"],
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    beat_schedule={
        "accounting-accrue-daily-interest": {
            "task": "accounting.accrue_daily_interest",
            "schedule": crontab(hour=0, minute=5),
        }
    },
)
