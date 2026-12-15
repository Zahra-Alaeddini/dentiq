from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "dental_ai_platform",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks.reminder_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Muscat",  # Oman timezone — reminders should feel local
    enable_utc=True,
)

# Runs once a day; dispatch_due_reminders() only sends reminders whose
# `scheduled_for` has actually passed, so this cron just needs to run
# frequently enough (hourly is safer than daily for time-sensitive ones).
celery_app.conf.beat_schedule = {
    "dispatch-due-reminders-hourly": {
        "task": "app.tasks.reminder_tasks.dispatch_due_reminders",
        "schedule": crontab(minute=0),  # every hour, on the hour
    },
}
