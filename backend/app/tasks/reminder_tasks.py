"""
Reminder system tasks (Phase 5).

Celery tasks run in a separate worker process from the API, using a
synchronous DB session (simpler and battle-tested for background workers
than async-in-Celery). `dispatch_due_reminders` is triggered hourly by
Celery Beat (see celery_app.py) and fans out one `send_reminder_email`
task per due reminder so a single slow/failing email can't block others.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.email_service import render_email, send_email
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

# Synchronous engine, separate from the async one used by FastAPI
_sync_url = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")
_sync_engine = create_engine(_sync_url, future=True)


@celery_app.task(name="app.tasks.reminder_tasks.dispatch_due_reminders")
def dispatch_due_reminders():
    from app.models.models import Reminder  # local import: avoid circular import at module load

    now = datetime.now(timezone.utc)
    with Session(_sync_engine) as session:
        due = session.execute(
            select(Reminder).where(Reminder.status == "pending", Reminder.scheduled_for <= now)
        ).scalars().all()

        for reminder in due:
            send_reminder_email.delay(str(reminder.id))
            reminder.status = "sent"  # optimistic; task itself logs failures separately
        session.commit()

    logger.info("Dispatched %d due reminders", len(due))
    return len(due)


@celery_app.task(name="app.tasks.reminder_tasks.send_reminder_email", bind=True, max_retries=3)
def send_reminder_email(self, reminder_id: str):
    from app.models.models import Reminder, User  # local import

    with Session(_sync_engine) as session:
        reminder = session.get(Reminder, reminder_id)
        if reminder is None:
            logger.error("Reminder %s not found", reminder_id)
            return

        user = session.get(User, reminder.user_id)
        if user is None:
            logger.error("User for reminder %s not found", reminder_id)
            return

        subject, html_body = render_email(
            template_key=reminder.template_key,
            language=user.preferred_language.value if hasattr(user.preferred_language, "value") else user.preferred_language,
            context={
                "patient_name": user.full_name or "",
                # In a full implementation, pull the last case_result's
                # recommended_action here instead of a static placeholder.
                "recommended_action": "book a dental check-up",
            },
        )

        success = send_email(user.email, subject, html_body)
        if not success:
            raise self.retry(countdown=60 * 5)
