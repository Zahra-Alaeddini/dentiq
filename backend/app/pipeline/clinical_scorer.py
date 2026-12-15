"""
Advanced multi-signal clinical scoring for dental triage.
Combines text patterns (EN/FA), structured intake, vision labels, and red flags
to produce a more precise working assessment when the LLM is weak or offline.
"""
from __future__ import annotations

SCORER_VERSION = "scorer_v2"

import re
from dataclasses import dataclass, field


@dataclass
class ScoreHit:
    condition_en: str
    condition_fa: str
    stage_en: str
    stage_fa: str
    urgency: str
    score: float
    reasons_en: list[str] = field(default_factory=list)
    reasons_fa: list[str] = field(default_factory=list)
    differentials_en: list[str] = field(default_factory=list)
    differentials_fa: list[str] = field(default_factory=list)
    action_en: str = ""
    action_fa: str = ""



def _norm(text: str) -> str:
    t = (text or "").lower()
    t = t.replace("ي", "ی").replace("ك", "ک")
    t = t.replace("’", "'").replace("`", "'")
    return t


def _has(text: str, *patterns: str) -> bool:
    """Raw substring match (no negation). Prefer _has_positive for symptoms."""
    return any(p in text for p in patterns)


_NEG_SCOPE_RE = re.compile(
    r"(?:"
    r"\b(?:no|not|never|without|nor|neither|deny|denies|denied|denying|"
    r"don't|dont|do\s+not|doesn't|doesnt|does\s+not|didn't|didnt|did\s+not|"
    r"haven't|havent|have\s+not|hasn't|hasnt|has\s+not|hadn't|hadnt|had\s+not|"
    r"isn't|isnt|is\s+not|aren't|arent|are\s+not|wasn't|wasnt|was\s+not|"
    r"weren't|werent|were\s+not|won't|wont|cannot|can't|cant|"
    r"absence\s+of|free\s+of|negative\s+for|no\s+evidence\s+of|no\s+signs?\s+of|"
    r"not\s+any|no\s+any|without\s+any|not\s+been|never\s+had|never\s+experienced?)\b"
    r"|"
    r"(?:ندارم|ندارد|نداریم|ندارند|نداری|ندارن|نداشتم|نداشته|"
    r"نیست|نبود|نمی\s*باشد|نمیباشد|"
    r"بدون|فاقد|منفی|نه\s+(?:تب|تورم|ورم)|"
    r"اصلا|ابدا|هیچ(?:گونه)?|"
    r"وجود\s+ندار|گزارش\s+نشده|دیده\s+نشده|"
    r"نمی\s*کنم|نمیکنم|نمی\s*کند|نمیکند)"
    r")",
    re.IGNORECASE,
)


def _strip_denied_symptoms(text: str) -> str:
    t = _norm(text)
    patterns = [
        r"تب\s*و\s*تورم\s*(?:و\s*[\w\u0600-\u06FF]+)?\s*(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نمی\s*باشد)",
        r"تورم\s*و\s*تب\s*(?:و\s*[\w\u0600-\u06FF]+)?\s*(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نمی\s*باشد)",
        r"(?:تب|تورم|ورم|خونریزی|ضربه|التهاب)\s*(?:و\s*(?:تب|تورم|ورم|خونریزی))?\s*(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نداشتم|نداشته)",
        r"(?:بدون|فاقد|منفی)\s*(?:هر\s*گونه\s*)?(?:تب|تورم|ورم|خونریزی|fever|swelling)",
        r"نه\s*تب\s*نه\s*تورم",
        r"نه\s*تورم\s*نه\s*تب",
        r"(?:تب|تورم|ورم)\s*هم\s*(?:ندارم|ندارد|نیست)",
        r"(?:اصلا|ابدا|هیچ(?:گونه)?)\s*(?:تب|تورم|ورم)\s*(?:ندارم|ندارد|نیست)?",
        r"(?:تب|تورم|ورم)\s*(?:وجود\s+ندارد|گزارش\s+نشده|دیده\s+نشده)",
        r"\bno\s+(?:fever|swelling|bleed(?:ing)?|trauma|pain)\b(?:\s+or\s+(?:fever|swelling|bleed(?:ing)?|trauma))*",
        r"\bwithout\s+(?:any\s+)?(?:fever|swelling|bleed(?:ing)?|trauma)\b(?:\s+or\s+(?:fever|swelling))*",
        r"\bdenies?\s+(?:any\s+)?(?:fever|swelling|bleed(?:ing)?|trauma|pain)\b",
        r"\bdenied\s+(?:any\s+)?(?:fever|swelling)\b",
        r"\bdon'?t\s+have\s+(?:a\s+|any\s+)?(?:fever|swelling|bleed(?:ing)?)\b",
        r"\bdo\s+not\s+have\s+(?:a\s+|any\s+)?(?:fever|swelling)\b",
        r"\bdoes\s+not\s+have\s+(?:a\s+|any\s+)?(?:fever|swelling)\b",
        r"\bdidn'?t\s+have\s+(?:a\s+|any\s+)?(?:fever|swelling)\b",
        r"\bnot\s+(?:feverish|swollen)\b",
        r"\bno\s+signs?\s+of\s+(?:fever|swelling)\b",
        r"\bno\s+evidence\s+of\s+(?:fever|swelling)\b",
        r"\bnegative\s+for\s+(?:fever|swelling)\b",
        r"\bneither\s+fever\s+nor\s+swelling\b",
        r"\bneither\s+swelling\s+nor\s+fever\b",
        r"\b(?:fever|swelling)\s+is\s+not\s+present\b",
        r"\b(?:fever|swelling)\s+absent\b",
        r"\bhaven'?t\s+(?:any\s+)?(?:fever|swelling)(?:\s+or\s+(?:fever|swelling))+",
        r"\bhave\s+not\s+(?:any\s+)?(?:fever|swelling)(?:\s+or\s+(?:fever|swelling))+",
        r"\bhaven'?t\s+fever\s+or\s+swelling\b",
        r"\bhave\s+not\s+fever\s+or\s+swelling\b",
        r"\bno\s+fever\s+or\s+swelling\b",
        r"\bwithout\s+fever\s+or\s+swelling\b",

        r"\babsence\s+of\s+(?:fever|swelling)\b",
        r"\bfree\s+of\s+(?:fever|swelling)\b",
        r"\bnever\s+had\s+(?:a\s+|any\s+)?(?:fever|swelling)\b",
        r"\bhave\s+not\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?(?:fever|swelling|bleed(?:ing)?)\b",
        r"\bhaven'?t\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?(?:fever|swelling|bleed(?:ing)?)\b",
        r"\bhas\s+not\s+(?:had\s+)?(?:any\s+)?(?:fever|swelling)\b",
        r"\bhasn'?t\s+(?:had\s+)?(?:any\s+)?(?:fever|swelling)\b",
        r"\bi\s+have\s+not\s+any\s+fever\b",
        r"\bi\s+haven'?t\s+any\s+fever\b",
        r"\bhave\s+not\s+any\s+fever\b",
        r"\bhaven'?t\s+any\s+fever\b",
        r"\bno\s+fever\s+during\b",
        r"\bwithout\s+any\s+(?:fever|swelling)\b",
        r"\bnot\s+any\s+(?:fever|swelling)\b",
        r"\bhaven'?t\s+any\s+\w+(?:\s+\w+){0,10}\s+swelling\b",
        r"\bhaven'?t\s+(?:been\s+)?experienc\w*.{0,80}swelling\b",
        r"\bhave\s+not\s+(?:been\s+)?experienc\w*.{0,80}(?:fever|swelling)\b",
        r"\bnot\s+experienc\w*.{0,50}(?:fever|swelling)\b",
        r"\bno\s+experienc\w*.{0,50}(?:fever|swelling)\b",
        r"\bi\s+haven'?t\s+any\s+experienc\w*.{0,80}swelling\b",
        r"\bnever\s+experienced?\s+(?:any\s+)?(?:fever|swelling)\b",
    ]
    for pat in patterns:
        t = re.sub(pat, " ", t, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip()


def _is_negated_near(text: str, keyword: str, idx: int) -> bool:
    k = re.escape(keyword)
    left = text[max(0, idx - 90) : idx]
    right = text[idx : min(len(text), idx + len(keyword) + 55)]
    window = f"{left}{right}"
    neg_patterns = [
        rf"{k}\s*(?:و\s*[\w\u0600-\u06FF]+\s*)?(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نداشتم|نداشته|نمی\s*باشد|وجود\s+ندارد)",
        rf"(?:بدون|فاقد|منفی(?:\s*بودن)?)\s*{k}",
        rf"نه\s*{k}",
        rf"(?:هیچ|اصلا|ابدا)\s*{k}",
        rf"{k}\s*هم\s*(?:ندارم|ندارد|نیست)",
        rf"\bno\s+{k}\b",
        rf"\bwithout\s+(?:any\s+)?{k}\b",
        rf"\bdenies?\s+(?:any\s+)?{k}\b",
        rf"\bdenied\s+(?:any\s+)?{k}\b",
        rf"\bdon'?t\s+have\s+(?:a\s+|any\s+)?{k}\b",
        rf"\bdo\s+not\s+have\s+(?:a\s+|any\s+)?{k}\b",
        rf"\bdoes\s+not\s+have\s+(?:a\s+|any\s+)?{k}\b",
        rf"\bnot\s+{k}\b",
        rf"\bno\s+signs?\s+of\s+{k}\b",
        rf"\bno\s+evidence\s+of\s+{k}\b",
        rf"\bnegative\s+for\s+{k}\b",
        rf"\b{k}\s+(?:is\s+)?(?:not\s+present|absent)\b",
        rf"\bneither\s+{k}\b",
        rf"\bnor\s+{k}\b",
        rf"\babsence\s+of\s+{k}\b",
        rf"\bfree\s+of\s+{k}\b",
        rf"\bnever\s+had\s+(?:a\s+|any\s+)?{k}\b",
        rf"\bhave\s+not\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?{k}\b",
        rf"\bhaven'?t\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?{k}\b",
    ]
    for pat in neg_patterns:
        if re.search(pat, window, flags=re.IGNORECASE):
            return True
    after = text[idx : min(len(text), idx + 56)]
    if re.search(
        r"(ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نداشتم|نداشته|absent|not present|وجود ندارد)",
        after,
        flags=re.I,
    ):
        return True
    if re.search(r"(?:و\s*[\w\u0600-\u06FF]+\s*){0,3}(ندارم|ندارد|نیست)", after):
        return True
    if _NEG_SCOPE_RE.search(left):
        if re.search(
            r"\b(have\s+not|haven'?t|has\s+not|hasn'?t|did\s+not|didn'?t|do\s+not|don'?t|"
            r"does\s+not|doesn'?t|never|without|no|not\s+any|absence\s+of|free\s+of|"
            r"negative\s+for|denies?|denied)\b(?:\s+\w+){0,12}\s*$",
            left,
            flags=re.I,
        ):
            return True
        if re.search(r"\bhaven'?t\s+any\b(?:\s+\w+){0,12}$", left, flags=re.I):
            return True
        if re.search(r"\bhave\s+not\s+any\b(?:\s+\w+){0,8}$", left, flags=re.I):
            return True
        if re.search(r"\bnot\s+(?:been\s+)?experienc\w*\b(?:\s+\w+){0,8}$", left, flags=re.I):
            return True
    return False


def _has_positive(text: str, *patterns: str) -> bool:
    cleaned = _strip_denied_symptoms(text)
    t = _norm(cleaned)
    for p in patterns:
        if not p:
            continue
        p_n = _norm(p)
        if p_n not in t:
            continue
        start = 0
        while True:
            i = t.find(p_n, start)
            if i < 0:
                break
            if not _is_negated_near(t, p_n, i):
                return True
            start = i + max(1, len(p_n))
    return False


def _struct_flag(st: dict, key: str) -> bool:
    v = st.get(key)
    if v is True or v == 1 or v == "1" or v == "true" or v == "True":
        return True
    return False


def _denied_symptom(text: str, kind: str) -> bool:
    t = _norm(text)
    if kind == "fever":
        return bool(
            re.search(
                r"(تب.{0,45}(ندارم|ندارد|نیست|نداشتم))|((بدون|فاقد)\s*تب)"
                r"|(no\s+fever)|(without\s+(?:any\s+)?fever)|(denies?\s+(?:any\s+)?fever)"
                r"|(have\s+not\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?fever)"
                r"|(haven'?t\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?fever)"
                r"|(i\s+have\s+not\s+any\s+fever)|(have\s+not\s+any\s+fever)"
                r"|(no\s+fever\s+during)|(never\s+had\s+(?:a\s+|any\s+)?fever)"
                r"|(absence\s+of\s+fever)|(free\s+of\s+fever)|(negative\s+for\s+fever)",
                t,
                re.I,
            )
        )
    if kind == "swelling":
        return bool(
            re.search(
                r"((تورم|ورم).{0,45}(ندارم|ندارد|نیست|نداشتم))|((بدون|فاقد)\s*(تورم|ورم))"
                r"|(no\s+swelling)|(without\s+(?:any\s+)?swelling)|(denies?\s+(?:any\s+)?swelling)"
                r"|(have\s+not\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?swelling)"
                r"|(haven'?t\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?swelling)"
                r"|(haven'?t\s+any\s+\w+(?:\s+\w+){0,12}\s+swelling)"
                r"|(haven'?t\s+(?:been\s+)?experienc\w*.{0,80}swelling)"
                r"|(not\s+experienc\w*.{0,50}swelling)"
                r"|(never\s+had\s+(?:a\s+|any\s+)?swelling)|(absence\s+of\s+swelling)",
                t,
                re.I,
            )
        )
    return False


def score_case(
    text: str,
    *,
    language: str = "en",
    vision_labels: list[str] | None = None,
    structured: dict | None = None,
    red_flag_level: str | None = None,
) -> ScoreHit | None:
    """
    Returns the best clinical hypothesis from multi-signal scoring, or None.
    """
    raw = text or ""
    t = _norm(raw)
    st = structured or {}
    vision = [str(v).lower() for v in (vision_labels or [])]

    severity = st.get("severity")
    try:
        severity = float(severity) if severity is not None else None
    except (TypeError, ValueError):
        severity = None

    duration = st.get("duration_days")
    try:
        duration = float(duration) if duration is not None else None
    except (TypeError, ValueError):
        duration = None

    # Explicit True from form wins; text uses negation-aware match
    swelling = _struct_flag(st, "swelling") or _has_positive(
        t, "swelling", "swollen", "تورم", "ورم", "باد کرده", "بادكرده"
    )
    fever = _struct_flag(st, "fever") or _has_positive(t, "fever", "تب")

    _coord_deny = re.search(
        r"haven'?t\s+(?:any\s+)?(?:fever|swelling)(?:\s+or\s+(?:fever|swelling))+|"
        r"have\s+not\s+(?:any\s+)?(?:fever|swelling)(?:\s+or\s+(?:fever|swelling))+|"
        r"haven'?t\s+fever\s+or\s+swelling|"
        r"no\s+fever\s+or\s+swelling|"
        r"without\s+fever\s+or\s+swelling|"
        r"تب\s*و\s*تورم\s*(?:ندارم|ندارد|نیست)|"
        r"تورم\s*و\s*تب\s*(?:ندارم|ندارد|نیست)",
        t,
        re.I,
    )
    if _coord_deny:
        fever = False
        swelling = False
    bleeding = _struct_flag(st, "bleeding") or _has_positive(
        t, "bleeding", "blood", "خونریزی", "خون اومد", "خون آمد"
    )
    trauma = _struct_flag(st, "trauma") or _has_positive(
        t, "trauma", "hit", "blow", "accident", "ضربه", "تصادف", "افتاد"
    )
    triggers = [str(x).lower() for x in (st.get("triggers") or [])]
    cold = "cold" in triggers or _has_positive(t, "cold", "ice", "سرد", "سرما", "یخ")
    sweet = "sweet" in triggers or _has_positive(t, "sweet", "sugar", "شیرین", "شیرینی")
    chewing = "chewing" in triggers or _has_positive(t, "chewing", "bite", "جویدن", "هنگام غذا")
    night = _has_positive(
        t, "night", "nocturnal", "wakes", "can't sleep", "شب", "نیمه‌شب", "از خواب", "بیدارم می‌کند", "بیدار"
    )
    throbbing = _has_positive(t, "throb", "pulsat", "ضربان", "تپش", "نبض")
    spontaneous = _has_positive(t, "spontaneous", "without trigger", "خودبه‌خود", "بدون محرک")
    sensitivity = _has_positive(t, "sensitive", "sensitivity", "حساس", "حساسیت")
    hole = _has(t, "hole", "cavity", "dark spot", "پوسیدگی", "سوراخ", "لکه تیره", "سیاه")
    gum = _has(t, "gum", "gingiva", "لثه")
    loose = _has(t, "loose tooth", "mobility", "لق", "شل شدن دندان")
    white = _has(t, "white patch", "ulcer", "sore", "آفت", "زخم", "لکه سفید")
    dry = _has(t, "dry socket", "after extraction", "کشیدن دندان", "حفره خشک")

    vis_caries = any(("caries" in v) or ("discoloration" in v) for v in vision)
    vis_ging = any("gingiv" in v for v in vision)
    vis_calc = any("calculus" in v or "tartar" in v for v in vision)
    vis_ulcer = any("ulcer" in v for v in vision)

    candidates: list[ScoreHit] = []

    # --- Acute infection / abscess ---
    s = 0.0
    re_en, re_fa = [], []
    if throbbing:
        s += 1.2
        re_en.append("throbbing pain")
        re_fa.append("درد ضربان‌دار")
    if swelling:
        s += 1.6
        re_en.append("swelling")
        re_fa.append("تورم")
    if fever:
        s += 1.8
        re_en.append("fever")
        re_fa.append("تب")
    if night:
        s += 1.0
        re_en.append("night pain")
        re_fa.append("درد شبانه")
    if severity is not None and severity >= 7:
        s += 1.0
        re_en.append("high pain score")
        re_fa.append("شدت درد بالا")
    if duration is not None and duration >= 2 and (swelling or fever or throbbing):
        s += 0.6
    if s >= 2.0:
        urg = "emergency" if (fever and swelling and (severity or 0) >= 8) else "urgent_24h"
        if red_flag_level == "emergency":
            urg = "emergency"
        if vis_caries:
            re_en = list(re_en) + ["MobileNet caries signal"]
            re_fa = list(re_fa) + ["سیگنال پوسیدگی MobileNet"]
            candidates.append(
                ScoreHit(
                    condition_en="Deep caries with possible pulpitis or early abscess",
                    condition_fa="پوسیدگی عمیق با احتمال پالپیت یا شروع آبسه",
                    stage_en="Advanced carious lesion — rule out pulpal/systemic spread",
                    stage_fa="ضایعه پوسیدگی پیشرفته — رد پالپیت یا گسترش سیستمیک",
                    urgency=urg,
                    score=s + 2.2,
                    reasons_en=re_en,
                    reasons_fa=re_fa,
                    differentials_en=["Advanced caries", "Irreversible pulpitis", "Dental abscess"],
                    differentials_fa=["پوسیدگی پیشرفته", "پالپیت غیرقابل‌برگشت", "آبسه دندانی"],
                    action_en="See a dentist within 24 hours. Imaging and pulp testing may be needed; antibiotics alone are not enough.",
                    action_fa="طی ۲۴ ساعت به دندان‌پزشک مراجعه کنید. ممکن است تصویربرداری و تست پالپ لازم باشد؛ آنتی‌بیوتیک به‌تنهایی کافی نیست.",
                )
            )
        else:
            candidates.append(
                ScoreHit(
                    condition_en="Possible acute dental infection or abscess",
                    condition_fa="احتمال عفونت حاد دندانی یا آبسه",
                    stage_en="Infection triage",
                    stage_fa="تریاژ عفونت",
                    urgency=urg,
                    score=s + 2.0,
                    reasons_en=re_en,
                    reasons_fa=re_fa,
                    differentials_en=["Dental abscess", "Periodontal abscess", "Irreversible pulpitis"],
                    differentials_fa=["آبسه دندانی", "آبسه لثه‌ای", "پالپیت غیرقابل‌برگشت"],
                    action_en="Contact a dentist or urgent dental service within 24 hours. Antibiotics alone are not enough.",
                    action_fa="طی ۲۴ ساعت با دندان‌پزشک یا مرکز اورژانس دندان‌پزشکی تماس بگیرید. آنتی‌بیوتیک به‌تنهایی کافی نیست.",
                )
            )

    # --- Irreversible pulpitis ---
    s = 0.0
    re_en, re_fa = [], []
    if night or spontaneous:
        s += 1.5
        re_en.append("spontaneous or night pain")
        re_fa.append("درد خودبه‌خودی یا شبانه")
    if throbbing:
        s += 0.8
        re_en.append("throbbing quality")
        re_fa.append("ماهیت ضربان‌دار")
    if severity is not None and severity >= 6:
        s += 0.8
    if cold and duration and duration >= 1:
        s += 0.5
    if not swelling and not fever and s >= 1.5:
        candidates.append(
            ScoreHit(
                condition_en="Possible irreversible pulpitis",
                condition_fa="احتمال پالپیت غیرقابل‌برگشت",
                stage_en="Pulpal involvement suspected",
                stage_fa="احتمال درگیری پالپ",
                urgency="soon" if severity and severity < 7 else "urgent_24h",
                score=s + 1.2,
                reasons_en=re_en,
                reasons_fa=re_fa,
                differentials_en=["Irreversible pulpitis", "Cracked tooth", "Early abscess"],
                differentials_fa=["پالپیت غیرقابل‌برگشت", "دندان ترک‌خورده", "شروع آبسه"],
                action_en="Book a dental visit within a few days; avoid delaying if pain is escalating.",
                action_fa="طی چند روز نوبت دندان‌پزشکی بگیرید؛ اگر درد شدیدتر می‌شود تعلل نکنید.",
            )
        )

    # --- Early caries / dentin hypersensitivity ---
    s = 0.0
    re_en, re_fa = [], []
    if cold or sweet or sensitivity:
        s += 1.2
        re_en.append("triggered sensitivity")
        re_fa.append("حساسیت تحریک‌پذیر")
    if hole or vis_caries:
        s += 1.4
        re_en.append("cavity or visual caries signal")
        re_fa.append("نشانه پوسیدگی یا حفره")
    if chewing and not night:
        s += 0.5
    if severity is not None and severity <= 6:
        s += 0.4
    if s >= 1.0:
        if fever or swelling:
            # Vision/text caries + systemic signs → do not drop caries; escalate
            if vis_caries or hole:
                candidates.append(
                    ScoreHit(
                        condition_en="Caries with warning signs of pulpal or systemic involvement",
                        condition_fa="پوسیدگی با نشانه‌های هشدار درگیری پالپ یا سیستمیک",
                        stage_en="Caries on image/text with systemic warning signs — rule out pulpitis or early abscess",
                        stage_fa="پوسیدگی در تصویر یا شرح همراه نشانه‌های سیستمیک — رد پالپیت یا شروع آبسه",
                        urgency="urgent_24h",
                        score=s + 1.6 + (0.8 if vis_caries else 0),
                        reasons_en=re_en + (["fever or swelling with caries signal"]),
                        reasons_fa=re_fa + (["تب یا تورم همراه سیگنال پوسیدگی"]),
                        differentials_en=["Deep caries", "Irreversible pulpitis", "Early dental abscess"],
                        differentials_fa=["پوسیدگی عمیق", "پالپیت غیرقابل‌برگشت", "شروع آبسه دندانی"],
                        action_en="Dental review within 24 hours recommended. Do not rely on painkillers or antibiotics alone.",
                        action_fa="ترجیحاً ظرف ۲۴ ساعت معاینه دندان‌پزشکی. فقط مسکن یا آنتی‌بیوتیک کافی نیست.",
                    )
                )
        else:
            candidates.append(
                ScoreHit(
                    condition_en="Likely early caries or dentin hypersensitivity",
                    condition_fa="احتمال پوسیدگی اولیه یا حساسیت عاج دندان",
                    stage_en="Estimated early enamel or outer dentin change",
                    stage_fa="برآورد تغییر اولیه مینا یا عاج سطحی",
                    urgency="routine",
                    score=s + 0.8 + (0.5 if vis_caries else 0),
                    reasons_en=re_en,
                    reasons_fa=re_fa,
                    differentials_en=["Early caries", "Exposed dentin", "Cracked tooth syndrome"],
                    differentials_fa=["پوسیدگی اولیه", "عاج در معرض", "سندرم دندان ترک‌خورده"],
                    action_en="Book a routine dental visit within 1–2 weeks. Avoid very cold or sweet triggers until then.",
                    action_fa="طی ۱ تا ۲ هفته برای معاینه معمولی نوبت بگیرید. تا آن زمان از محرک‌های خیلی سرد یا شیرین پرهیز کنید.",
                )
            )

    # --- Gingivitis / periodontal ---
    s = 0.0
    re_en, re_fa = [], []
    if gum or bleeding or vis_ging or vis_calc:
        s += 1.3
        re_en.append("gum or bleeding signs")
        re_fa.append("نشانه‌های لثه یا خونریزی")
    if vis_calc:
        s += 0.7
        re_en.append("calculus signal")
        re_fa.append("نشانه جرم")
    if not fever and s >= 1.0:
        candidates.append(
            ScoreHit(
                condition_en="Possible gingivitis or early periodontal irritation",
                condition_fa="احتمال التهاب لثه یا تحریک پریودنتال اولیه",
                stage_en="Soft-tissue focus",
                stage_fa="تمرکز روی بافت نرم",
                urgency="routine",
                score=s + 0.5,
                reasons_en=re_en,
                reasons_fa=re_fa,
                differentials_en=["Gingivitis", "Periodontitis", "Trauma from brushing"],
                differentials_fa=["ژنژیویت", "پریودنتیت", "آسیب مسواک"],
                action_en="Improve gentle cleaning and schedule a dental cleaning/check within 2 weeks.",
                action_fa="مسواک‌زدن ملایم را رعایت کنید و طی ۲ هفته برای معاینه و جرم‌گیری نوبت بگیرید.",
            )
        )

    # --- Trauma ---
    s = 0.0
    if trauma:
        s += 2.0
        if bleeding:
            s += 0.8
        if loose:
            s += 1.2
        candidates.append(
            ScoreHit(
                condition_en="Dental trauma — urgent clinical review advised",
                condition_fa="ترومای دندانی — بررسی فوری بالینی توصیه می‌شود",
                stage_en="Trauma pathway",
                stage_fa="مسیر تروما",
                urgency="urgent_24h" if not (loose and bleeding) else "emergency",
                score=s + 1.5,
                reasons_en=["reported trauma"],
                reasons_fa=["گزارش ضربه"],
                differentials_en=["Luxation", "Fracture", "Contusion"],
                differentials_fa=["جابه‌جایی", "شکستگی", "کوفتگی"],
                action_en="See a dentist urgently; save any tooth fragments in milk if applicable.",
                action_fa="فوری به دندان‌پزشک مراجعه کنید؛ در صورت شکستگی قطعه دندان را در شیر نگه دارید.",
            )
        )

    # --- Ulcer / mucosal ---
    if white or vis_ulcer:
        candidates.append(
            ScoreHit(
                condition_en="Possible oral ulcer or mucosal lesion",
                condition_fa="احتمال آفت یا ضایعه مخاطی دهان",
                stage_en="Mucosal assessment",
                stage_fa="بررسی مخاط",
                urgency="soon" if duration and duration >= 10 else "routine",
                score=1.8 + (0.8 if vis_ulcer else 0),
                reasons_en=["ulcer or white patch described"],
                reasons_fa=["شرح زخم یا لکه"],
                differentials_en=["Aphthous ulcer", "Traumatic ulcer", "Other mucosal lesion"],
                differentials_fa=["آفت", "زخم تروماتیک", "سایر ضایعات مخاطی"],
                action_en="If a lesion lasts more than 10–14 days, arrange an in-person oral exam.",
                action_fa="اگر ضایعه بیش از ۱۰–۱۴ روز ماند، معاینه حضوری لازم است.",
            )
        )

    # --- Dry socket ---
    if dry:
        candidates.append(
            ScoreHit(
                condition_en="Possible alveolar osteitis (dry socket)",
                condition_fa="احتمال حفره خشک پس از کشیدن دندان",
                stage_en="Post-extraction complication",
                stage_fa="عارضه پس از کشیدن",
                urgency="urgent_24h",
                score=3.5,
                reasons_en=["post-extraction severe pain pattern"],
                reasons_fa=["الگوی درد شدید پس از کشیدن"],
                differentials_en=["Dry socket", "Post-op infection"],
                differentials_fa=["حفره خشک", "عفونت بعد عمل"],
                action_en="Contact the treating dentist promptly for socket care.",
                action_fa="هرچه زودتر با دندان‌پزشک معالج برای مراقبت حفره تماس بگیرید.",
            )
        )

    # Vision-only pathway when text is sparse
    if not candidates and vision:
        if vis_caries:
            candidates.append(
                ScoreHit(
                    condition_en="Possible caries based on image analysis",
                    condition_fa="احتمال پوسیدگی بر اساس تحلیل تصویر",
                    stage_en="Visual triage — clinical confirmation needed",
                    stage_fa="تریاژ تصویری — تأیید حضوری لازم است",
                    urgency="soon",
                    score=2.2,
                    reasons_en=["vision label: caries/discoloration"],
                    reasons_fa=["برچسب تصویر: پوسیدگی/تغییر رنگ"],
                    differentials_en=["Caries", "Tooth discoloration", "Exposed dentin"],
                    differentials_fa=["پوسیدگی", "تغییر رنگ دندان", "عاج در معرض"],
                    action_en="Book a dental visit for examination and possible restoration. Image analysis is assistive only.",
                    action_fa="برای معاینه و در صورت نیاز ترمیم نوبت بگیرید. تحلیل تصویر فقط پشتیبان است.",
                )
            )
        elif vis_ging or vis_calc:
            candidates.append(
                ScoreHit(
                    condition_en="Possible gingival inflammation or calculus (image-assisted)",
                    condition_fa="احتمال التهاب لثه یا جرم (به کمک تصویر)",
                    stage_en="Soft-tissue visual triage",
                    stage_fa="تریاژ بصری بافت نرم",
                    urgency="routine",
                    score=1.8,
                    reasons_en=["vision soft-tissue/calculus signal"],
                    reasons_fa=["سیگنال تصویر بافت نرم/جرم"],
                    differentials_en=["Gingivitis", "Calculus", "Periodontal irritation"],
                    differentials_fa=["ژنژیویت", "جرم", "تحریک پریودنتال"],
                    action_en="Schedule a dental cleaning and gum check within 1–2 weeks.",
                    action_fa="طی ۱ تا ۲ هفته برای جرم‌گیری و بررسی لثه نوبت بگیرید.",
                )
            )
        elif vis_ulcer:
            candidates.append(
                ScoreHit(
                    condition_en="Possible mucosal lesion (image-assisted)",
                    condition_fa="احتمال ضایعه مخاطی (به کمک تصویر)",
                    stage_en="Mucosal visual triage",
                    stage_fa="تریاژ بصری مخاط",
                    urgency="soon",
                    score=1.8,
                    reasons_en=["vision ulcer signal"],
                    reasons_fa=["سیگنال تصویر زخم"],
                    differentials_en=["Aphthous ulcer", "Traumatic ulcer"],
                    differentials_fa=["آفت", "زخم تروماتیک"],
                    action_en="If the lesion persists beyond 10–14 days, arrange an in-person oral exam.",
                    action_fa="اگر ضایعه بیش از ۱۰–۱۴ روز ماند، معاینه حضوری لازم است.",
                )
            )
        else:
            candidates.append(
                ScoreHit(
                    condition_en="Dental findings need clinical confirmation (image reviewed)",
                    condition_fa="یافته‌های دندانی نیاز به تأیید حضوری دارند (تصویر بررسی شد)",
                    stage_en="Visual triage non-specific",
                    stage_fa="تریاژ تصویری غیر اختصاصی",
                    urgency="soon",
                    score=1.2,
                    reasons_en=["photo analyzed; non-specific visual pattern"],
                    reasons_fa=["عکس تحلیل شد؛ الگوی غیر اختصاصی"],
                    differentials_en=["Caries", "Gingival disease", "Other dental condition"],
                    differentials_fa=["پوسیدگی", "بیماری لثه", "سایر شرایط دندانی"],
                    action_en="Please book an in-person dental examination for a definitive assessment.",
                    action_fa="لطفاً برای ارزیابی قطعی یک معاینه حضوری دندان‌پزشکی رزرو کنید.",
                )
            )

    # Absolute text-only fallback — never return empty when user wrote something
    if not candidates and (t.strip() or vision):
        candidates.append(
            ScoreHit(
                condition_en="Dental symptoms require clinical examination",
                condition_fa="علائم دندانی نیاز به معاینه حضوری دارند",
                stage_en="Triage incomplete without clearer pattern",
                stage_fa="تریاژ بدون الگوی واضح‌تر کامل نیست",
                urgency="soon",
                score=1.0,
                reasons_en=["insufficient specific pattern match"],
                reasons_fa=["عدم تطابق الگوی اختصاصی کافی"],
                differentials_en=["Caries", "Pulpitis", "Periodontal disease"],
                differentials_fa=["پوسیدگی", "پالپیت", "بیماری پریودنتال"],
                action_en="Please book an in-person dental examination. If pain, swelling, or fever worsens, seek care sooner.",
                action_fa="لطفاً معاینه حضوری رزرو کنید. اگر درد، تورم یا تب بدتر شد، زودتر مراجعه کنید.",
            )
        )

    if not candidates:
        return None

    # Red flag urgency floor
    def _rank(c: ScoreHit) -> float:
        bonus = 0.0
        if vis_caries and any(
            x in (c.condition_en or "").lower()
            for x in ("caries", "carious")
        ):
            bonus += 0.9
        if vis_caries and "abscess" in (c.condition_en or "").lower() and "caries" not in (c.condition_en or "").lower():
            bonus -= 0.4
        return c.score + bonus

    best = max(candidates, key=_rank)
    if red_flag_level == "emergency":
        best.urgency = "emergency"
    elif red_flag_level == "urgent_24h" and best.urgency in ("routine", "soon"):
        best.urgency = "urgent_24h"

    # Confidence proxy from score
    return best


def hit_to_raw(hit: ScoreHit, language: str) -> dict:
    fa = (language or "").startswith("fa")
    conf = min(0.92, 0.42 + hit.score * 0.09)
    return {
        "condition_probable": hit.condition_fa if fa else hit.condition_en,
        "icdas_stage_estimate": hit.stage_fa if fa else hit.stage_en,
        "urgency": hit.urgency,
        "confidence": conf,
        "recommended_action": hit.action_fa if fa else hit.action_en,
        "differential": hit.differentials_fa if fa else hit.differentials_en,
        "response_language": "fa" if fa else "en",
        "explanation": (
            (
                "امتیازدهی چندسیگناله بالینی: "
                + "، ".join(hit.reasons_fa[:8])
                + f". امتیاز خام الگو ≈ {hit.score:.1f}. "
                + "این فقط لایه پشتیبان فرضیه است و با قوانین ایمنی، دانش بازیابی‌شده و تصویر ترکیب می‌شود."
            )
            if fa
            else (
                "Multi-signal clinical scoring features: "
                + ", ".join(hit.reasons_en[:8])
                + f". Pattern score ≈ {hit.score:.1f}. "
                + "This supports the working hypothesis and is combined with safety rules, retrieved knowledge, and imaging."
            )
        ),
        "_scorer": "clinical_scorer_v2",
        "_score": hit.score,
    }
