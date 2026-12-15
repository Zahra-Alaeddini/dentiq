"""Deterministic red-flag triage rules — safety path independent of LLM."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RedFlagResult:
    triggered: bool
    level: str  # none | urgent_24h | emergency
    flags: list[str] = field(default_factory=list)
    forced_action: str | None = None
    forced_action_i18n: dict | None = None
    # Combination signals used for audit
    combination_hits: list[str] = field(default_factory=list)


_EMERGENCY_PHRASES = [
    "can't breathe", "cannot breathe", "difficulty breathing", "hard to breathe",
    "can't swallow", "cannot swallow", "difficulty swallowing",
    "throat closing", "stridor",
    "سختی تنفس", "نمی‌تونم نفس", "نمی توانم نفس", "سخت بلع", "نمی‌توانم نفس",
    "صعوبة في التنفس", "صعوبة البلع",
]

_URGENT_PHRASES = [
    "face swollen", "facial swelling", "swollen face", "jaw swollen",
    "fever", "high temperature", "throbbing", "wakes me up", "night pain",
    "spreading", "eye swelling", "floor of mouth",
    "ورم صورت", "تورم صورت", "تب", "درد ضربان", "بیدارم می‌کند", "درد شبانه",
    "تورم الوجه", "حمى", "نابض",
]

_NIGHT_PAIN = [
    "night pain", "wakes me up", "can't sleep", "cannot sleep", "nocturnal",
    "درد شبانه", "بیدارم می‌کند", "از خواب بیدار", "شب‌ها درد",
]
_SEVERE_PAIN = [
    "severe pain", "unbearable", "worst pain", "pain 9", "pain 10", "10/10", "9/10",
    "درد شدید", "درد غیرقابل تحمل", "شدت درد ۱۰", "شدت درد 10",
]
_FEVER = ["fever", "high temperature", "تب", "حمى"]
_FACE_SWELL = [
    "face swollen", "facial swelling", "swollen face", "jaw swollen", "eye swelling",
    "تورم صورت", "ورم صورت", "تورم گونه", "تورم الوجه",
]

_ACTION = {
    "emergency": {
        "en": "Seek emergency medical care immediately (ER). Do not wait for a routine dental appointment.",
        "fa": "فوراً به اورژانس پزشکی مراجعه کنید. منتظر نوبت معمولی دندان‌پزشکی نمانید.",
        "ar": "اطلب الرعاية الطبية الطارئة فوراً. لا تنتظر موعداً روتينياً لطب الأسنان.",
    },
    "urgent_24h": {
        "en": "Contact a dentist or urgent dental service within 24 hours.",
        "fa": "ظرف ۲۴ ساعت با دندان‌پزشک یا خدمات اورژانس دندان‌پزشکی تماس بگیرید.",
        "ar": "تواصل مع طبيب أسنان أو خدمة أسنان عاجلة خلال 24 ساعة.",
    },
}

RULES_VERSION = "rules_v3"


def action_for(level: str, lang: str = "en") -> str | None:
    pack = _ACTION.get(level)
    if not pack:
        return None
    return pack.get(lang) or pack["en"]


def _has_any(text: str, phrases: list[str]) -> bool:
    return any(p in text for p in phrases)


def evaluate_red_flags(
    text: str,
    *,
    fever: bool | None = None,
    swelling: bool | None = None,
    trauma: bool | None = None,
    pain_severity: float | None = None,
) -> RedFlagResult:
    """
    Deterministic safety evaluation.
    LLM must never lower the returned level (enforced in triage pipeline / agent).
    """
    t = (text or "").lower()
    # simple Persian yeh/kaf normalize
    t = t.replace("ي", "ی").replace("ك", "ک")
    flags: list[str] = []
    combination_hits: list[str] = []
    level = "none"

    for p in _EMERGENCY_PHRASES:
        if p in t:
            flags.append(f"phrase:{p}")
            level = "emergency"

    for p in _URGENT_PHRASES:
        if p in t:
            flags.append(f"phrase:{p}")
            if level != "emergency":
                level = "urgent_24h"

    has_fever = bool(fever) or _has_any(t, _FEVER)
    has_swell = bool(swelling) or _has_any(t, _FACE_SWELL)
    has_night = _has_any(t, _NIGHT_PAIN)
    has_severe = _has_any(t, _SEVERE_PAIN) or (
        pain_severity is not None and float(pain_severity) >= 8
    )

    if fever:
        flags.append("structured:fever")
    if swelling:
        flags.append("structured:swelling")
    if trauma:
        flags.append("structured:trauma")
        if level != "emergency":
            level = "urgent_24h"

    if has_fever:
        flags.append("signal:fever")
        if level != "emergency":
            level = "urgent_24h"
    if has_swell:
        flags.append("signal:facial_or_jaw_swelling")
        if level != "emergency":
            level = "urgent_24h"
    if has_night:
        flags.append("signal:night_pain")
        if level != "emergency":
            level = "urgent_24h"
    if has_severe:
        flags.append("signal:severe_pain")
        if level != "emergency":
            level = "urgent_24h"

    # High-risk combinations → at least urgent_24h; fever+face swell+severe/night → emergency floor consideration
    if has_fever and has_swell:
        combination_hits.append("fever+facial_swelling")
        if level != "emergency":
            level = "urgent_24h"
    if has_fever and has_swell and (has_night or has_severe):
        combination_hits.append("fever+facial_swelling+severe_or_night_pain")
        level = "emergency"
    if has_swell and has_night and has_severe:
        combination_hits.append("facial_swelling+night+severe_pain")
        if level != "emergency":
            level = "urgent_24h"

    triggered = level in ("urgent_24h", "emergency")
    forced = action_for(level, "en") if triggered else None
    i18n = _ACTION.get(level) if triggered else None

    return RedFlagResult(
        triggered=triggered,
        level=level if triggered else "none",
        flags=flags,
        forced_action=forced,
        forced_action_i18n=i18n,
        combination_hits=combination_hits,
    )
