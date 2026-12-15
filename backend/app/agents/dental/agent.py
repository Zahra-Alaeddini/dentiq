
"""Dental specialist agent — scorer-first fusion + deterministic safety floor."""
from __future__ import annotations

import logging
import re

from app.agents.base import AgentInput, AgentResult, Language, SpecialistAgent
from app.agents.dental.prompts import get_dental_system_prompt
from app.pipeline.triage_pipeline import TriagePipeline
from app.services.red_flag_service import evaluate_red_flags

logger = logging.getLogger(__name__)

_WEAK = (
    "unable to determine",
    "unknown",
    "n/a",
    "none",
    "علائم دندانی نیازمند معاینه",
    "علائم دندانی نیاز به معاینه",
    "تریاژ بدون الگوی",
    "dental symptoms require clinical",
    "require in-person",
    "need clinical examination",
)


def _weak(cond: str | None) -> bool:
    c = (cond or "").strip().lower()
    if not c:
        return True
    return any(w in c for w in _WEAK)


def _structured(meta: dict | None) -> dict:
    if not isinstance(meta, dict):
        return {}
    st = meta.get("structured") or meta.get("intake") or {}
    return st if isinstance(st, dict) else {}


def _vision_labels(result: AgentResult) -> list[str]:
    if not isinstance(result.raw, dict):
        return []
    labs = list(result.raw.get("vision_labels") or [])
    if labs:
        return [str(x) for x in labs]
    pipe = result.raw.get("pipeline") or {}
    if isinstance(pipe, dict):
        return [str(x) for x in (pipe.get("vision_labels") or [])]
    return []


_VISION_LABEL_FA = {
    "Caries": "پوسیدگی",
    "Gingivitis": "التهاب لثه",
    "Calculus": "جرم دندان",
    "Ulcers": "زخم یا آفت دهانی",
    "Hypodontia": "کم‌دندانی",
    "Tooth_Discoloration": "تغییر رنگ دندان",
    "caries": "پوسیدگی",
    "gingivitis": "التهاب لثه",
    "calculus": "جرم دندان",
    "ulcers": "زخم یا آفت دهانی",
    "hypodontia": "کم‌دندانی",
    "tooth_discoloration": "تغییر رنگ دندان",
}

_VISION_EVIDENCE_FA = {
    "Caries": "الگوی تیرگی یا تغییر بافت سطح دندان که با ضایعه پوسیدگی سازگار است",
    "Gingivitis": "ظاهر قرمزی یا تورم لثه که با التهاب لثه سازگار است",
    "Calculus": "رسوب سخت در حاشیه لثه که با جرم دندانی سازگار است",
    "Ulcers": "ضایعه مخاطی که ممکن است با زخم دهانی هم‌خوان باشد",
    "Hypodontia": "الگوی دندانی که کمبود تعداد دندان را مطرح می‌کند",
    "Tooth_Discoloration": "تغییر رنگ سطح دندان نسبت به بافت اطراف",
}

_VISION_EVIDENCE_EN = {
    "Caries": "surface darkening or texture change consistent with carious change",
    "Gingivitis": "gingival redness or contour change consistent with inflammation",
    "Calculus": "hard deposits near the gum line consistent with calculus",
    "Ulcers": "mucosal lesion appearance that may fit an oral ulcer",
    "Hypodontia": "dental pattern suggesting reduced tooth count",
    "Tooth_Discoloration": "tooth surface color change relative to adjacent tissue",
}


def _vision_reports(result: AgentResult) -> list[dict]:
    if not isinstance(result.raw, dict):
        return []
    candidates: list = []
    for key in ("vision_reports", "vision_detail", "image_reports"):
        v = result.raw.get(key)
        if isinstance(v, list):
            candidates.extend(v)
    pipe = result.raw.get("pipeline")
    if isinstance(pipe, dict):
        for key in ("vision_reports", "vision_detail", "stages"):
            v = pipe.get(key)
            if isinstance(v, list):
                candidates.extend(v)
            if isinstance(v, dict) and "vision_reports" in v:
                candidates.extend(v.get("vision_reports") or [])
    # single report dict
    for key in ("vision", "vision_finding"):
        v = result.raw.get(key)
        if isinstance(v, dict) and (v.get("top_label") or v.get("all_scores")):
            candidates.append(v)
    out: list[dict] = []
    seen_idx: set = set()
    seen_sig: set = set()
    for r in candidates:
        if not isinstance(r, dict):
            continue
        if not (r.get("top_label") is not None or r.get("all_scores") or r.get("visual_summary")):
            continue
        idx = r.get("photo_index")
        # Prefer first report per photo_index; also skip exact duplicate signatures
        sig = (
            str(idx),
            str(r.get("top_label")),
            str(r.get("top_confidence")),
            str(sorted((r.get("all_scores") or {}).items())[:3]) if isinstance(r.get("all_scores"), dict) else "",
        )
        if idx is not None:
            if idx in seen_idx:
                continue
            seen_idx.add(idx)
        if sig in seen_sig:
            continue
        seen_sig.add(sig)
        out.append(r)
    return out



def _ensure_vision_reports(result: AgentResult, agent_input: AgentInput) -> list[dict]:
    """Use pipeline reports; if empty but image present, run MobileNet once for XAI."""
    reps = _vision_reports(result)
    if reps and any(r.get("top_label") for r in reps):
        # Already have labeled results from pipeline — never duplicate via re-run
        if not isinstance(result.raw, dict):
            result.raw = {}
        result.raw["vision_reports"] = reps
        labs = [str(r.get("top_label")) for r in reps if r.get("top_label")]
        if labs:
            result.raw["vision_labels"] = labs
        return reps
    if reps:
        # reports exist but unlabeled — try live only if needed
        pass
    urls: list[str] = []
    if getattr(agent_input, "image_data_url", None):
        urls.append(str(agent_input.image_data_url))
    meta = agent_input.metadata if isinstance(agent_input.metadata, dict) else {}
    for u in (meta.get("extra_photos") or [])[:3]:
        if u and str(u) not in urls:
            urls.append(str(u))
    path = getattr(agent_input, "image_path", None)
    if not urls and not path:
        return reps

    try:
        from app.services.vision_service import analyze_dental_image
    except Exception:
        logger.exception("vision_service import for XAI failed")
        return reps

    fresh: list[dict] = []
    def _run_one(image_path=None, data_url=None):
        f = analyze_dental_image(image_path=image_path, data_url=data_url)
        # If someone wrapped it as async, resolve without event loop conflict
        if hasattr(f, "__await__"):
            import asyncio
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # cannot await here; skip live re-run
                    return None
                f = loop.run_until_complete(f)
            except Exception:
                return None
        return f

    def _pack(f, idx: int) -> dict | None:
        if f is None:
            return None
        return {
            "photo_index": idx,
            "top_label": getattr(f, "top_label", None),
            "top_confidence": getattr(f, "top_confidence", None),
            "all_scores": dict(getattr(f, "all_scores", None) or {}),
            "quality_ok": bool(getattr(f, "quality_ok", True)),
            "model_loaded": bool(getattr(f, "model_loaded", False)),
            "visual_summary": getattr(f, "visual_summary", None),
        }

    try:
        if path and not urls:
            packed = _pack(_run_one(image_path=str(path), data_url=None), 1)
            if packed:
                fresh.append(packed)
        for i, url in enumerate(urls[:4], start=1):
            packed = _pack(_run_one(image_path=None, data_url=url), i)
            if packed:
                fresh.append(packed)
    except Exception:
        logger.exception("live vision for XAI failed")
        return reps

    if not isinstance(result.raw, dict):
        result.raw = {}
    if fresh:
        result.raw["vision_reports"] = fresh
        labs = [str(r["top_label"]) for r in fresh if r.get("top_label")]
        if labs:
            result.raw["vision_labels"] = labs
        result.raw["_vision_xai_rerun"] = True
        return fresh
    return reps



def _safe_prob(v) -> bool:
    try:
        fv = float(v)
        return 0 <= fv <= 100
    except (TypeError, ValueError):
        return False

def _vision_label_fa(label: str | None) -> str:
    if not label:
        return "نامشخص"
    return _VISION_LABEL_FA.get(str(label), _VISION_LABEL_FA.get(str(label).replace(" ", "_"), str(label)))


def _format_vision_evidence(result: AgentResult, fa: bool, photo_submitted: bool = False) -> list[str]:
    """Patient-facing lines: why vision reached its class, with confidence and scores."""
    reports = _vision_reports(result)
    # Final dedupe by photo_index (pipeline + XAI re-run must not double-print)
    _dedup: list[dict] = []
    _seen: set = set()
    for _r in reports:
        if not isinstance(_r, dict):
            continue
        _i = _r.get("photo_index", id(_r))
        if _i in _seen:
            continue
        _seen.add(_i)
        _dedup.append(_r)
    reports = _dedup
    labels = _vision_labels(result)
    lines: list[str] = []

    if not reports and not labels:
        if photo_submitted:
            if fa:
                return [
                    "شواهد تصویری:",
                    "• عکس دریافت شد، اما مدل طبقه‌بند تصویر (MobileNet) کلاس غالب با امتیاز قابل‌اتکا برنگرداند.",
                    "• علت‌های رایج: وزن مدل در کانتینر لود نشده، کیفیت/نور عکس، یا خطای استنتاج.",
                    "• تصمیم‌یار روی علائم متنی، قوانین ایمنی و الگوهای بالینی تکیه کرد.",
                    "• برای دقت بالاتر: نور کافی، دهان باز، فوکوس واضح؛ و اطمینان از mount بودن models/oral-diseases/model.pt",
                ]
            return [
                "Visual evidence:",
                "• A photo was submitted, but no reliable class score was returned in this run.",
                "• Decision support relied mainly on text symptoms, safety rules, and clinical patterns.",
                "• For better image signal: good light, open mouth, sharp focus, standard angles.",
            ]
        return lines

    if fa:
        lines.append("شواهد تصویری — مدل چطور به این نتیجه رسید:")
    else:
        lines.append("Visual evidence — how the image model reached this:")

    if reports:
        for vr in reports[:4]:
            idx = vr.get("photo_index") or "?"
            label = vr.get("top_label")
            conf = vr.get("top_confidence")
            scores = vr.get("all_scores") or {}
            if not label and isinstance(scores, dict) and scores:
                try:
                    best = max(scores.items(), key=lambda kv: float(kv[1]))
                    label = str(best[0])
                    conf = float(best[1])
                    if conf > 1.0:
                        conf = conf / 100.0
                except Exception:
                    pass
            try:
                conf_pct = int(round(float(conf) * 100)) if conf is not None else None
            except (TypeError, ValueError):
                conf_pct = None
            # scores already bound
            ranked: list[tuple[str, float]] = []
            if isinstance(scores, dict):
                for k, v in scores.items():
                    try:
                        fv = float(v)
                    except (TypeError, ValueError):
                        continue
                    if fv > 1.0:
                        fv = fv / 100.0
                    if 0 <= fv <= 1.5:
                        ranked.append((str(k), fv))
                ranked.sort(key=lambda x: -x[1])
            top3 = ranked[:3]
            qok = vr.get("quality_ok", True)
            evidence_key = str(label or "")
            if fa:
                lab_fa = _vision_label_fa(label)
                conf_s = f"{conf_pct}٪" if conf_pct is not None else "نامشخص"
                evid = _VISION_EVIDENCE_FA.get(evidence_key) or _VISION_EVIDENCE_FA.get(
                    evidence_key.replace(" ", "_"), "الگوی بصری استخراج‌شده از پیکسل‌های عکس"
                )
                lines.append(f"• عکس {idx}")
                lines.append(f"  − نتیجهٔ مدل: «{lab_fa}»")
                lines.append(f"  − امتیاز اطمینان مدل: {conf_s}")
                lines.append(f"  − دلیل/شواهد بصری: {evid}")
                lines.append(
                    f"  − کیفیت ورودی: {'قابل قبول' if qok else 'محدود (نور/وضوح/زاویه)'}"
                )
                if top3:
                    bits = [f"{_vision_label_fa(k)} {int(round(v * 100))}٪" for k, v in top3]
                    lines.append("  − امتیاز سایر کلاس‌ها: " + " · ".join(bits))
                # impact stated once after all photos

            else:
                conf_s = f"{conf_pct}%" if conf_pct is not None else "n/a"
                evid = _VISION_EVIDENCE_EN.get(evidence_key) or _VISION_EVIDENCE_EN.get(
                    evidence_key.replace(" ", "_"), "visual pattern from image pixels"
                )
                lines.append(f"• Photo {idx}")
                lines.append(f"  − Model result: «{label or 'unknown'}»")
                lines.append(f"  − Model confidence score: {conf_s}")
                lines.append(f"  − Visual evidence: {evid}")
                lines.append(
                    f"  − Input quality: {'acceptable' if qok else 'limited (light/focus/angle)'}"
                )
                if top3:
                    bits = [f"{k} {int(round(v * 100))}%" for k, v in top3]
                    lines.append("  − Other class scores: " + " · ".join(bits))
                # impact stated once after all photos

    if reports:
        if fa:
            lines.append("  − تأثیر کلی تصویر: سیگنال کمکی با علائم متنی؛ به‌تنهایی تشخیص نیست.")
        else:
            lines.append("  − Overall image role: assistive signal with text symptoms; not a diagnosis alone.")
    else:
        if fa:
            labs = "، ".join(_vision_label_fa(x) for x in labels[:4])
            lines.append(f"• برچسب تصویری: {labs}")
            lines.append("  − جزئیات امتیاز کلاس کامل در دسترس نبود.")
        else:
            lines.append("• Image labels: " + ", ".join(str(x) for x in labels[:4]))
            lines.append("  − Full per-class scores were not available.")
    return lines



def _apply_scorer(result: AgentResult, agent_input: AgentInput) -> AgentResult:
    """Apply clinical scorer; this is the primary hypothesis source when LLM is weak."""
    try:
        from app.pipeline.clinical_scorer import score_case, hit_to_raw
    except Exception:
        logger.exception("clinical_scorer import failed")
        return result

    lang = agent_input.language if agent_input.language in ("fa", "en", "ar") else "en"
    text = (agent_input.text or agent_input.audio_transcript or "").strip()
    structured = _structured(agent_input.metadata)
    vision = _vision_labels(result)
    photo_submitted = bool(
        getattr(agent_input, "image_data_url", None)
        or getattr(agent_input, "image_path", None)
        or _vision_reports(result)
        or vision
    )

    rf_level = None
    try:
        sev = structured.get("severity") or structured.get("pain_severity")
        try:
            sev_f = float(sev) if sev is not None else None
        except (TypeError, ValueError):
            sev_f = None
        rf = evaluate_red_flags(
            text,
            fever=bool(structured.get("fever")) if structured.get("fever") is not None else None,
            swelling=bool(structured.get("swelling")) if structured.get("swelling") is not None else None,
            trauma=bool(structured.get("trauma")) if structured.get("trauma") is not None else None,
            pain_severity=sev_f,
        )
        if rf.triggered:
            rf_level = rf.level
    except Exception:
        logger.exception("red flags for scorer failed")

    try:
        hit = score_case(
            text,
            language=lang,
            vision_labels=vision,
            structured=structured,
            red_flag_level=rf_level,
        )
    except Exception:
        logger.exception("score_case failed")
        hit = None

    if hit is None:
        return result

    scored = hit_to_raw(hit, lang)
    # Always prefer scorer over weak/generic pipeline output
    if _weak(result.condition_probable) or float(result.confidence or 0) < 0.55:
        result.condition_probable = scored["condition_probable"]
        result.stage_estimate = scored.get("icdas_stage_estimate") or result.stage_estimate
        result.urgency = scored.get("urgency") or result.urgency
        result.confidence = max(float(result.confidence or 0), float(scored.get("confidence") or 0))
        result.recommended_action = scored.get("recommended_action") or result.recommended_action
        if scored.get("differential"):
            result.differential = list(scored["differential"])
    else:
        # Even if LLM ok, take scorer if clearly stronger
        if float(scored.get("confidence") or 0) > float(result.confidence or 0) + 0.05:
            result.condition_probable = scored["condition_probable"]
            result.stage_estimate = scored.get("icdas_stage_estimate") or result.stage_estimate
            result.urgency = scored.get("urgency") or result.urgency
            result.confidence = float(scored.get("confidence") or result.confidence or 0)
            result.recommended_action = scored.get("recommended_action") or result.recommended_action
            if scored.get("differential"):
                result.differential = list(scored["differential"])

    if not isinstance(result.raw, dict):
        result.raw = {}
    result.raw["clinical_scorer"] = scored
    result.raw["agent_scorer_applied"] = True
    if str(result.stage_estimate or "").lower() in ("unknown", "n/a", "none"):
        result.stage_estimate = scored.get("icdas_stage_estimate") or (
            "نیاز به ارزیابی بالینی" if lang == "fa" else "Clinical assessment needed"
        )
    return result


def _safety_floor(result: AgentResult, agent_input: AgentInput) -> AgentResult:
    """Deterministic urgency floor only — does not overwrite a good scorer hypothesis."""
    lang = agent_input.language if agent_input.language in ("fa", "en", "ar") else "en"
    text = (agent_input.text or agent_input.audio_transcript or "").strip()
    structured = _structured(agent_input.metadata)
    try:
        sev = structured.get("severity") or structured.get("pain_severity")
        try:
            sev_f = float(sev) if sev is not None else None
        except (TypeError, ValueError):
            sev_f = None
        rf = evaluate_red_flags(
            text,
            fever=bool(structured.get("fever")) if structured.get("fever") is not None else None,
            swelling=bool(structured.get("swelling")) if structured.get("swelling") is not None else None,
            trauma=bool(structured.get("trauma")) if structured.get("trauma") is not None else None,
            pain_severity=sev_f,
        )
    except Exception:
        logger.exception("safety floor rf failed")
        return result

    if not rf.triggered:
        return result

    rank = {"routine": 0, "soon": 1, "urgent_24h": 2, "emergency": 3}
    cur = rank.get(str(result.urgency or "soon"), 1)
    floor = rank.get(rf.level, 0)
    if floor > cur:
        result.urgency = rf.level
    if rf.level == "emergency":
        result.confidence = max(float(result.confidence or 0), 0.85)
    elif rf.level == "urgent_24h":
        result.confidence = max(float(result.confidence or 0), 0.72)

    i18n = getattr(rf, "forced_action_i18n", None) or {}
    forced = i18n.get(lang) or i18n.get("en") or rf.forced_action
    # Only replace action when urgency is safety-driven and action is empty/generic
    act = str(result.recommended_action or "")
    if forced and (
        not act
        or "Unable" in act
        or "معاینه حضوری دندان‌پزشکی رزرو" in act and rf.level == "emergency"
    ):
        result.recommended_action = forced

    if not isinstance(result.raw, dict):
        result.raw = {}
    result.raw["safety_path"] = {
        "source": "deterministic_red_flags",
        "level": rf.level,
        "flags": list(rf.flags or []),
        "combination_hits": list(getattr(rf, "combination_hits", None) or []),
        "llm_may_lower_urgency": False,
    }
    return result



def _urgency_label(level: str | None, fa: bool) -> str:
    m_fa = {
        "routine": "پیگیری معمولی",
        "soon": "مراجعه طی چند روز آینده",
        "urgent_24h": "ترجیحاً ظرف ۲۴ ساعت",
        "emergency": "مراجعه فوری / اورژانس",
    }
    m_en = {
        "routine": "routine follow-up",
        "soon": "care within the next few days",
        "urgent_24h": "preferably within 24 hours",
        "emergency": "urgent / emergency care now",
    }
    return (m_fa if fa else m_en).get(str(level or "soon"), str(level or ""))




def _norm(text: str) -> str:
    t = (text or "").lower()
    return t.replace("ي", "ی").replace("ك", "ک")


def _strip_denied_symptoms(text: str) -> str:
    """
    Remove clearly denied symptom phrases so leftover keywords are not treated as positive.
    Covers FA + EN patterns such as «تب و تورم ندارم», «no fever or swelling».
    """
    t = _norm(text)
    patterns = [
        # FA coordinated / single denials
        r"تب\s*و\s*تورم\s*(?:و\s*[\w\u0600-\u06FF]+)?\s*(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نمی\s*باشد)",
        r"تورم\s*و\s*تب\s*(?:و\s*[\w\u0600-\u06FF]+)?\s*(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نمی\s*باشد)",
        r"(?:تب|تورم|ورم|خونریزی|ضربه|تب\s*دار|التهاب)\s*(?:و\s*(?:تب|تورم|ورم|خونریزی))?\s*(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود)",
        r"(?:بدون|فاقد|منفی)\s*(?:هر\s*گونه\s*)?(?:تب|تورم|ورم|خونریزی|fever|swelling)",
        r"نه\s*تب\s*نه\s*تورم",
        r"نه\s*تورم\s*نه\s*تب",
        r"(?:تب|تورم|ورم)\s*هم\s*(?:ندارم|ندارد|نیست)",
        r"(?:اصلا|ابدا|هیچ)\s*(?:تب|تورم|ورم)\s*(?:ندارم|ندارد|نیست)?",
        # EN
        r"\bno\s+(?:fever|swelling|bleed(?:ing)?|trauma)\b(?:\s+or\s+(?:fever|swelling|bleed(?:ing)?|trauma))*",
        r"\bwithout\s+(?:fever|swelling|bleed(?:ing)?|trauma)\b(?:\s+or\s+(?:fever|swelling))*",
        r"\bdenies?\s+(?:fever|swelling|bleed(?:ing)?|trauma|pain)\b",
        r"\bdon'?t\s+have\s+(?:a\s+)?(?:fever|swelling|bleed(?:ing)?)\b",
        r"\bdo\s+not\s+have\s+(?:a\s+)?(?:fever|swelling)\b",
        r"\bnot\s+(?:feverish|swollen)\b",
        r"\bno\s+signs?\s+of\s+(?:fever|swelling)\b",
        r"\bnegative\s+for\s+(?:fever|swelling)\b",
        r"\bneither\s+fever\s+nor\s+swelling\b",
        r"\bneither\s+swelling\s+nor\s+fever\b",
        r"\b(?:fever|swelling)\s+is\s+not\s+present\b",
        r"\b(?:fever|swelling)\s+absent\b",
        # EN informal / non-native denials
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

    ]
    for pat in patterns:
        t = re.sub(pat, " ", t, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", t).strip()


def _is_negated_near(text: str, keyword: str, idx: int) -> bool:
    """Local-window negation check around a keyword hit."""
    left = text[max(0, idx - 56) : idx]
    right = text[idx : min(len(text), idx + len(keyword) + 48)]
    window = f"{left}{right}"
    k = re.escape(keyword)
    neg_patterns = [
        rf"{k}\s*(?:و\s*[\w\u0600-\u06FF]+\s*)?(?:ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|نمی\s*باشد)",
        rf"(?:بدون|فاقد|منفی(?:\s*بودن)?)\s*{k}",
        rf"نه\s*{k}",
        rf"(?:هیچ|اصلا|ابدا)\s*{k}",
        rf"{k}\s*هم\s*(?:ندارم|ندارد|نیست)",
        rf"\bno\s+{k}\b",
        rf"\bwithout\s+{k}\b",
        rf"\bdenies?\s+{k}\b",
        rf"\bdon'?t\s+have\s+(?:a\s+)?{k}\b",
        rf"\bdo\s+not\s+have\s+(?:a\s+)?{k}\b",
        rf"\bnot\s+{k}\b",
        rf"\bno\s+signs?\s+of\s+{k}\b",
        rf"\bnegative\s+for\s+{k}\b",
        rf"\b{k}\s+(?:is\s+)?(?:not\s+present|absent)\b",
        rf"\bneither\s+{k}\b",
        rf"\bnor\s+{k}\b",
    ]
    for pat in neg_patterns:
        if re.search(pat, window, flags=re.IGNORECASE):
            return True
    after = text[idx : min(len(text), idx + 56)]
    if re.search(r"(ندارم|ندارد|نداریم|ندارن|نداری|نیست|نبود|absent|not present)", after, flags=re.I):
        return True
    # "X و Y ندارم" — keyword may be first item; ندارم appears after partner word
    if re.search(r"(?:و\s*[\w\u0600-\u06FF]+\s*){0,3}(ندارم|ندارد|نیست)", after):
        return True
    # EN: negation often appears BEFORE the keyword (wider left window)
    left_wide = text[max(0, idx - 90) : idx]
    if re.search(
        r"\b(have\s+not|haven'?t|has\s+not|hasn'?t|did\s+not|didn'?t|do\s+not|don'?t|no|without|not\s+any)\b",
        left_wide,
        flags=re.I,
    ):
        # avoid matching positive "not only fever but..." rarely; require proximity
        if re.search(
            r"\b(have\s+not|haven'?t|has\s+not|hasn'?t|did\s+not|didn'?t|do\s+not|don'?t)\b(?:\s+\w+){0,8}\s*$",
            left_wide,
            flags=re.I,
        ) or re.search(r"\b(not\s+any|without\s+any|no)\s+\w*$", left_wide, flags=re.I):
            return True
        if re.search(r"\bhaven'?t\s+any\b(?:\s+\w+){0,12}$", left_wide, flags=re.I):
            return True
        if re.search(r"\bhave\s+not\s+any\b(?:\s+\w+){0,6}$", left_wide, flags=re.I):
            return True
    return False


def _has_positive(text: str, *patterns: str) -> bool:
    """
    True only if pattern appears as a positive mention.
    1) Strip whole denied phrases first
    2) Require non-negated local hit
    """
    cleaned = _strip_denied_symptoms(text)
    t = cleaned if cleaned == _norm(cleaned) else _norm(cleaned)
    for p in patterns:
        if not p:
            continue
        p_n = _norm(p)
        # If keyword was fully removed by strip, skip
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
    """Only explicit True from structured form counts (not string leftovers)."""
    v = st.get(key)
    if v is True or v == 1 or v == "1" or v == "true" or v == "True":
        return True
    return False
def _build_explanation(result: AgentResult, agent_input: AgentInput) -> AgentResult:
    """Patient-facing clinical note — professional, structured, no internal jargon."""
    lang = agent_input.language if agent_input.language in ("fa", "en", "ar") else "en"
    fa = lang == "fa"
    text = (agent_input.text or agent_input.audio_transcript or "").strip()
    structured = _structured(agent_input.metadata)
    if not isinstance(result.raw, dict):
        result.raw = {}

    t = text.lower().replace("ي", "ی").replace("ك", "ک")
    triggers = [str(x).lower() for x in (structured.get("triggers") or [])]
    signals_fa: list[str] = []
    signals_en: list[str] = []
    checks = [
        (
            _struct_flag(structured, "fever") or _has_positive(t, "تب", "fever"),
            "تب",
            "fever",
        ),
        (
            _struct_flag(structured, "swelling")
            or _has_positive(t, "تورم", "ورم", "swelling", "swollen"),
            "تورم",
            "swelling",
        ),
        (
            _has_positive(t, "درد شبانه", "night pain", "nocturnal", "wakes me")
            or (
                _has_positive(t, "شب", "بیدار")
                and _has_positive(t, "درد", "pain")
            ),
            "درد شبانه",
            "night pain",
        ),
        (
            _has_positive(t, "ضربان", "throb", "pulsat"),
            "درد ضربان‌دار",
            "throbbing pain",
        ),
        (
            "cold" in triggers or _has_positive(t, "سرد", "سرما", "cold"),
            "حساسیت به سرما",
            "cold sensitivity",
        ),
        (
            "sweet" in triggers or _has_positive(t, "شیرین", "شیرینی", "sweet"),
            "حساسیت به شیرینی",
            "sweet sensitivity",
        ),
        (
            _struct_flag(structured, "trauma") or _has_positive(t, "ضربه", "trauma"),
            "ضربهٔ اخیر",
            "recent trauma",
        ),
    ]
    for ok, fa_s, en_s in checks:
        if ok:
            signals_fa.append(fa_s)
            signals_en.append(en_s)

    # Hard override: explicit denial in free text wins over weak keyword residue
    t_raw = _norm(text)
    denied_fever = bool(
        re.search(
            r"(تب.{0,40}(ندارم|ندارد|نیست))|((بدون|فاقد)\s*تب)"
            r"|(no\s+fever)|(without\s+(?:any\s+)?fever)|(denies?\s+fever)"
            r"|(have\s+not\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?fever)"
            r"|(haven'?t\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?fever)"
            r"|(i\s+have\s+not\s+any\s+fever)|(have\s+not\s+any\s+fever)"
            r"|(no\s+fever\s+during)",
            t_raw,
            re.I,
        )
    )
    denied_swell = bool(
        re.search(
            r"((تورم|ورم).{0,40}(ندارم|ندارد|نیست))|((بدون|فاقد)\s*(تورم|ورم))"
            r"|(no\s+swelling)|(without\s+(?:any\s+)?swelling)|(denies?\s+swelling)"
            r"|(have\s+not\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?swelling)"
            r"|(haven'?t\s+(?:had\s+)?(?:any\s+)?(?:a\s+)?swelling)"
            r"|(haven'?t\s+any\s+\w+(?:\s+\w+){0,12}\s+swelling)"
            r"|(haven'?t\s+(?:been\s+)?experienc\w*.{0,80}swelling)"
            r"|(not\s+experienc\w*.{0,50}swelling)",
            t_raw,
            re.I,
        )
    )
    if denied_fever:
        signals_fa = [s for s in signals_fa if s != "تب"]
        signals_en = [s for s in signals_en if s != "fever"]
    if denied_swell:
        signals_fa = [s for s in signals_fa if s != "تورم"]
        signals_en = [s for s in signals_en if s != "swelling"]
    # Coordinated STT-style denial: "I haven't fever or swelling"
    if re.search(
        r"haven'?t\s+(?:any\s+)?(?:fever|swelling)(?:\s+or\s+(?:fever|swelling))+|"
        r"have\s+not\s+(?:any\s+)?(?:fever|swelling)(?:\s+or\s+(?:fever|swelling))+|"
        r"haven'?t\s+fever\s+or\s+swelling|"
        r"no\s+fever\s+or\s+swelling|"
        r"without\s+fever\s+or\s+swelling",
        t_raw,
        re.I,
    ):
        signals_fa = [s for s in signals_fa if s not in ("تب", "تورم")]
        signals_en = [s for s in signals_en if s not in ("fever", "swelling")]
        denied_fever = True
        denied_swell = True

    cond = str(result.condition_probable or "").strip()
    stage = str(result.stage_estimate or "").strip()
    if stage.lower() in ("unknown", "n/a", "none", "null"):
        stage = ""
    # Remove fever/swelling wording from stage/condition when patient denied them
    has_fev = "تب" in signals_fa or "fever" in signals_en
    has_sw = "تورم" in signals_fa or "swelling" in signals_en
    if not has_fev and not has_sw:
        for bad in (
            "تب یا تورم",
            "تب/تورم",
            "fever/swelling",
            "fever or swelling",
            "fever, swelling",
            "with fever",
            "with swelling",
        ):
            stage = stage.replace(bad, "").replace("  ", " ").strip(" ؛;-")
            cond = cond.replace(bad, "").replace("  ", " ").strip(" ؛;-")
        # common scorer template cleanup
        stage = re.sub(
            r"پوسیدگی در تصویر/شرح؛\s*",
            "پوسیدگی در تصویر یا شرح؛ ",
            stage,
        )
        stage = re.sub(
            r"احتمال پالپیت تا آبسه را مطرح می‌کند",
            "بررسی پالپیت در معاینه حضوری توصیه می‌شود",
            stage,
        ) if ("پالپیت" in stage and not has_fev and not has_sw) else stage
    action = str(result.recommended_action or "").strip()
    diffs = [str(d) for d in (result.differential or []) if str(d).strip()][:5]
    try:
        conf_pct = int(round(min(0.95, max(0.0, float(result.confidence or 0))) * 100))
    except (TypeError, ValueError):
        conf_pct = 0
    vision = _vision_labels(result)
    photo_submitted = bool(
        getattr(agent_input, "image_data_url", None)
        or getattr(agent_input, "image_path", None)
        or _vision_reports(result)
        or vision
    )
    if photo_submitted:
        try:
            _ensure_vision_reports(result, agent_input)
            vision = _vision_labels(result)
        except Exception:
            logger.exception("ensure vision reports failed")
    urgency = _urgency_label(result.urgency, fa)

    # Clinical narrative reasoning (no engine scores / no "LLM" wording)
    if fa:
        reason_bits: list[str] = []
        if any(s in signals_fa for s in ("حساسیت به سرما", "حساسیت به شیرینی")):
            reason_bits.append(
                "حساسیت کوتاه‌مدت به سرما یا شیرینی معمولاً با درگیری سطحی‌تر دندان (مینا یا عاج) هم‌خوانی دارد"
            )
        if "درد شبانه" in signals_fa or "درد ضربان‌دار" in signals_fa:
            reason_bits.append(
                "درد شبانه یا ضربان‌دار می‌تواند نشانهٔ تحریک یا التهاب پالپ باشد و بررسی زودتر را توجیه می‌کند"
            )
        if "تب" in signals_fa or "تورم" in signals_fa:
            reason_bits.append(
                "همراهی تورم یا تب احتمال گسترش عفونت دندانی را مطرح می‌کند و تأخیر در معاینه توصیه نمی‌شود"
            )
        elif denied_fever or denied_swell:
            reason_bits.append(
                "در شرح شما تب یا تورم به‌صورت منفی بیان شده است؛ بنابراین منطق فعلی بیشتر بر الگوی درد و حساسیت و در صورت وجود یافتهٔ تصویری استوار است نه مسیر عفونت سیستمیک"
            )
        if "ضربهٔ اخیر" in signals_fa:
            reason_bits.append(
                "سابقهٔ ضربه، ارزیابی از نظر شکستگی، جابه‌جایی یا آسیب پالپ را ضروری می‌کند"
            )
        if vision:
            reason_bits.append(
                "یافته‌های تصویری تنها نقش کمکی دارند و باید در کنار معاینهٔ بالینی تفسیر شوند"
            )
        if not reason_bits:
            reason_bits.append(
                "بر اساس شرح فعلی، الگوی کلی با مشکلات شایع دندانی سازگار است و معاینه حضوری برای تأیید لازم است"
            )
        reasoning = " ".join(
            (b.rstrip(" .") + ".") for b in reason_bits if (b or "").strip()
        )

        photo = photo_submitted
        vis_lines = _format_vision_evidence(result, fa=True, photo_submitted=photo)

        lines = [
            "چرا این نتیجه؟",
            "",
            "یافته‌های کلیدی از شرح شما:",
            ("• " + "\n• ".join(signals_fa)) if signals_fa else "• شرح علائم محدود بود.",
            "",
            "برداشت تصمیم‌یار (نه تشخیص قطعی):",
            f"• {cond or 'نیاز به بررسی حضوری'}",
        ]
        if stage:
            lines.append(f"• مسیر بررسی: {stage}")
        if diffs:
            lines.append("• افتراقی در مطب: " + "؛ ".join(diffs))
        lines.extend([
            f"• فوریت: {urgency}",
            f"• اقدام: {action}" if action else "• اقدام: هماهنگی معاینه حضوری",
            f"• اطمینان تصمیم‌یار: حدود {conf_pct}٪",
            "",
            "منطق بالینی:",
            f"• {reasoning}",
        ])
        if vis_lines:
            lines.extend([""] + vis_lines)
        elif photo:
            lines.extend([
                "",
                "شواهد تصویری:",
                "• عکس در درخواست بود؛ جزئیات امتیاز مدل در خروجی نهایی موجود نشد.",
            ])
        lines.extend([
            "",
            "منابع تصمیم (بدون تکرار جزئیات بالا):",
            "• علائم و فرم ساختاریافته"
            + ("؛ تصویر" if (vis_lines or photo) else "")
            + "؛ قوانین ایمنی فوریت؛ الگوهای بالینی / امتیازدهی چندسیگناله",
            "",
            "محدودیت:",
            "• راهنمای تریاژ است، نه تشخیص یا درمان. در سختی تنفس/بلع یا تورم سریع صورت به اورژانس مراجعه کنید.",
        ])
        result.raw["explanation"] = "\n".join(lines)

    else:
        reason_bits = []
        if any(s in signals_en for s in ("cold sensitivity", "sweet sensitivity")):
            reason_bits.append(
                "Short-lived cold or sweet sensitivity is often consistent with enamel or dentin involvement"
            )
        if "night pain" in signals_en or "throbbing pain" in signals_en:
            reason_bits.append(
                "Night or throbbing pain can suggest pulpal irritation and warrants earlier review"
            )
        if "fever" in signals_en or "swelling" in signals_en:
            reason_bits.append(
                "Swelling or fever raises concern for spreading odontogenic infection; delay is not advised"
            )
        elif denied_fever or denied_swell:
            reason_bits.append(
                "Fever or swelling was reported as absent, so reasoning focuses on pain/sensitivity pattern and any photo findings rather than systemic infection"
            )
        if "recent trauma" in signals_en:
            reason_bits.append(
                "Recent trauma requires assessment for fracture, luxation, or pulpal injury"
            )
        if vision:
            reason_bits.append(
                "Photo findings are assistive only and must be interpreted with clinical examination"
            )
        if not reason_bits:
            reason_bits.append(
                "Based on the available description, the pattern fits common dental complaints and needs in-person confirmation"
            )
        reasoning = " ".join(
            (b.rstrip(" .") + ".") for b in reason_bits if (b or "").strip()
        )

        photo = photo_submitted
        vis_lines = _format_vision_evidence(result, fa=False, photo_submitted=photo)

        lines = [
            "Why this result?",
            "",
            "Key findings from your description:",
            ("• " + "\n• ".join(signals_en)) if signals_en else "• Symptom detail was limited.",
            "",
            "Decision-support impression (not a final diagnosis):",
            f"• {cond or 'In-person review needed'}",
        ]
        if stage:
            lines.append(f"• Pathway: {stage}")
        if diffs:
            lines.append("• Clinic differentials: " + "; ".join(diffs))
        lines.extend([
            f"• Urgency: {urgency}",
            f"• Action: {action}" if action else "• Action: arrange an in-person dental visit",
            f"• Decision-support confidence: about {conf_pct}%",
            "",
            "Clinical rationale:",
            f"• {reasoning}",
        ])
        if vis_lines:
            lines.extend([""] + vis_lines)
        elif photo:
            lines.extend([
                "",
                "Visual evidence:",
                "• A photo was included; model score details were not present in the final output.",
            ])
        lines.extend([
            "",
            "Decision sources (summary):",
            "• Symptoms and structured form"
            + ("; image analysis" if (vis_lines or photo) else "")
            + "; urgency safety rules; clinical patterns / multi-signal scoring",
            "",
            "Limit:",
            "• Triage guidance only — not a diagnosis or treatment plan. Seek emergency care for breathing/swallowing difficulty or rapidly progressive facial swelling.",
        ])
        result.raw["explanation"] = "\n".join(lines)

    return result



class DentalAgent(SpecialistAgent):
    specialty_key = "dental"
    supported_inputs = ["text", "image", "audio"]

    def __init__(self) -> None:
        self._pipeline = TriagePipeline()

    def get_system_prompt(self, language: Language) -> str:
        return get_dental_system_prompt(language)

    async def analyze(self, agent_input: AgentInput) -> AgentResult:
        lang = agent_input.language if agent_input.language in ("fa", "en", "ar") else "en"

        try:
            result = await self._pipeline.run(agent_input)
        except Exception:
            logger.exception("pipeline failed — scorer-only path")
            result = AgentResult(
                condition_probable="Unable to determine automatically",
                stage_estimate="",
                urgency="soon",
                confidence=0.0,
                recommended_action=(
                    "لطفاً یک معاینه حضوری دندان‌پزشکی رزرو کنید."
                    if lang == "fa"
                    else "Please book an in-person dental examination."
                ),
                differential=[],
                disclaimer=(
                    "این تحلیل جایگزین معاینه حضوری نیست."
                    if lang == "fa"
                    else "This analysis does not replace an in-person dental examination."
                ),
                response_language=lang,  # type: ignore[arg-type]
                raw={"fallback": "pipeline_error"},
            )

        # 1) Scorer is primary fixer for weak LLM/pipeline output
        result = _apply_scorer(result, agent_input)
        # 2) Safety may raise urgency only
        result = _safety_floor(result, agent_input)
        # 3) Explainability from actual signals + scorer + optional KG

        # Keep vision signals visible for XAI even if scorer overwrote fields
        try:
            if isinstance(result.raw, dict):
                reps = result.raw.get("vision_reports") or []
                if isinstance(reps, list) and reps and not result.raw.get("vision_labels"):
                    labs = [str(r.get("top_label")) for r in reps if isinstance(r, dict) and r.get("top_label")]
                    if labs:
                        result.raw["vision_labels"] = labs
        except Exception:
            pass

        try:
            result = _build_explanation(result, agent_input)
        except Exception:
            logger.exception("explanation build skip")
            if not isinstance(result.raw, dict):
                result.raw = {}
            if not result.raw.get("explanation"):
                result.raw["explanation"] = (
                    "ارزیابی بر اساس علائم و قوانین ایمنی انجام شد. این خروجی پشتیبان تصمیم است."
                    if (agent_input.language or "").startswith("fa")
                    else "Assessment based on symptoms and safety rules. Decision support only."
                )

        # Optional algorithm lock (non-breaking)
        try:
            from app.services.algorithm_lock import build_algorithm_lock, intended_use_text

            if not isinstance(result.raw, dict):
                result.raw = {}
            result.raw.setdefault("algorithm_lock", build_algorithm_lock(extra={"agent": "DentalAgent"}))
            result.raw.setdefault("intended_use", intended_use_text(lang))
            result.raw["decision_support_only"] = True
            result.raw["diagnosis_claim"] = False
        except Exception:
            pass

        if lang == "fa" or str(lang).startswith("fa"):
            result.disclaimer = (
                "فقط پشتیبانی تصمیم‌گیری است و جایگزین معاینه حضوری دندان‌پزشک نیست."
            )
            result.response_language = "fa"  # type: ignore[assignment]
        else:
            result.disclaimer = (
                "Decision-support only. Not a substitute for an in-person dental examination."
            )
            result.response_language = "en"  # type: ignore[assignment]

        return result
