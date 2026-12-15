"""Send analysis result email (plain HTML, no extra templates required)."""
from __future__ import annotations

import logging

from app.services.email_service import send_email

logger = logging.getLogger(__name__)


def send_case_result_email(
    to_email: str,
    *,
    language: str,
    condition: str,
    action: str,
    urgency: str,
    explanation: str | None = None,
) -> bool:
    subjects = {
        "en": "Your Dentiq assessment result",
        "fa": "نتیجه ارزیابی Dentiq شما",
        "ar": "نتيجة تقييم Dentiq",
    }
    labels = {
        "en": ("Condition", "Recommended action", "Urgency", "Details", "Decision support only — not a diagnosis."),
        "fa": ("تشخیص محتمل", "اقدام پیشنهادی", "فوریت", "جزئیات", "فقط پشتیبانی تصمیم — جایگزین معاینه نیست."),
        "ar": ("التشخيص المحتمل", "الإجراء الموصى به", "الاستعجال", "التفاصيل", "لدعم القرار فقط — ليس تشخيصاً."),
    }
    lab = labels.get(language, labels["en"])
    expl = f"<p><strong>{lab[3]}:</strong> {explanation}</p>" if explanation else ""
    html = f"""
    <div style="font-family:sans-serif;line-height:1.5">
      <p><strong>{lab[0]}:</strong> {condition}</p>
      <p><strong>{lab[1]}:</strong> {action}</p>
      <p><strong>{lab[2]}:</strong> {urgency}</p>
      {expl}
      <p style="color:#666;font-size:12px">{lab[4]}</p>
    </div>
    """
    ok = send_email(to_email, subjects.get(language, subjects["en"]), html)
    if not ok:
        logger.warning("Result email failed for %s", to_email)
    return ok
