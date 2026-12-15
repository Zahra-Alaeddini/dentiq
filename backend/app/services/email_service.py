"""
Transactional email service for the reminder system (Phase 5).

Uses SMTP (works with SendGrid/Amazon SES/any SMTP relay — just change
.env). Templates are Jinja2 HTML, one per (template_key, language), and
support RTL for fa/ar automatically via the base template's `dir` attr.
"""
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.config import settings

logger = logging.getLogger(__name__)

_env = Environment(
    loader=FileSystemLoader("app/templates/email"),
    autoescape=select_autoescape(["html"]),
)

# Subject lines per (template_key, language) — kept alongside the template
_SUBJECTS: dict[str, dict[str, str]] = {
    "follow_up_48h": {
        "en": "Did you visit your dentist? — Dental AI Assistant",
        "fa": "آیا به دندان‌پزشک مراجعه کردید؟ — دستیار دندان‌پزشکی هوشمند",
        "ar": "هل زرت طبيب الأسنان؟ — مساعد طب الأسنان الذكي",
    },
    "appointment_reminder": {
        "en": "Reminder: your upcoming dental appointment",
        "fa": "یادآوری: نوبت دندان‌پزشکی شما نزدیک است",
        "ar": "تذكير: موعدك القادم لدى طبيب الأسنان",
    },
    "periodic_checkup": {
        "en": "It's time for your 6-month dental checkup",
        "fa": "زمان چکاپ ۶ ماهه دندان شما فرا رسیده است",
        "ar": "حان وقت فحص أسنانك الدوري كل 6 أشهر",
    },
}


def render_email(template_key: str, language: str, context: dict) -> tuple[str, str]:
    """Returns (subject, html_body) for a given reminder template + language."""
    subject = _SUBJECTS.get(template_key, {}).get(language, _SUBJECTS[template_key]["en"])
    template_name = f"{template_key}.{language}.html"
    try:
        template = _env.get_template(template_name)
    except Exception:
        # Fall back to English template if a localized version is missing
        template = _env.get_template(f"{template_key}.en.html")
    html_body = template.render(**context)
    return subject, html_body


def send_email(to_email: str, subject: str, html_body: str) -> bool:
    """Synchronous send (called from a Celery task, which runs off the API thread)."""
    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = f"{settings.EMAIL_FROM_NAME} <{settings.EMAIL_FROM}>"
    message["To"] = to_email
    message.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.starttls()
            if settings.SMTP_USER:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.EMAIL_FROM, [to_email], message.as_string())
        return True
    except Exception:
        logger.exception("Failed to send email to %s", to_email)
        return False
