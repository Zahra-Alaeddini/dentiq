
# Add after successful case + result commit in create dental case endpoint:

from datetime import datetime, timedelta, timezone
from app.models.models import Reminder
import uuid

def _schedule_case_reminders(db, user_id, case_id):
    """2–3 day clinical follow-up email + 3-month and 6-month checkup emails."""
    now = datetime.now(timezone.utc)
    plans = [
        ("follow_up_48h", now + timedelta(days=2, hours=12)),
        ("periodic_checkup", now + timedelta(days=90)),
        ("periodic_checkup", now + timedelta(days=180)),
    ]
    for key, when in plans:
        db.add(
            Reminder(
                id=uuid.uuid4(),
                user_id=user_id,
                case_id=case_id,
                template_key=key,
                scheduled_for=when,
                status="pending",
            )
        )
