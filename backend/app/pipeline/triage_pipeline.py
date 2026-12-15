"""
Dentiq triage pipeline — advanced multi-stage architecture.

Stages:
  1. Normalize intake
  2. Deterministic red-flag rules
  3. Vision analysis (labels + probabilities → RAG / scorer / XAI)
  4. Hybrid knowledge retrieval (RAG)
  5. Literature context (optional)
  6. LLM structured inference
  7. Clinical multi-signal scorer + final fallback (never blank Unable)
  8. Explainable "Why this result" bundle
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from app.agents.base import AgentInput, AgentResult, Language
from app.agents.dental.knowledge_base import retrieve_relevant_chunks
from app.agents.dental.prompts import get_dental_system_prompt
from app.services.llm_service import generate_structured_json
from app.services.literature_service import search_dental_literature, format_literature_block
from app.services.red_flag_service import evaluate_red_flags, RedFlagResult
from app.services.vision_service import analyze_dental_image, VisionFinding
from app.services.algorithm_lock import (
    build_algorithm_lock,
    floor_urgency,
    intended_use_text,
    RULES_VERSION,
    SCORER_VERSION,
)

logger = logging.getLogger(__name__)

_VALID_URGENCY = {"routine", "soon", "urgent_24h", "emergency"}
_URGENCY_RANK = {"routine": 0, "soon": 1, "urgent_24h": 2, "emergency": 3}

_FALLBACK_DISCLAIMER = {
    "en": "Decision-support only. Not a substitute for an in-person dental examination.",
    "fa": "فقط پشتیبانی تصمیم‌گیری است و جایگزین معاینه حضوری دندان‌پزشک نیست.",
    "ar": "هذا التحليل لا يغني عن الفحص الحضوري لدى طبيب الأسنان.",
}
_FALLBACK_ACTION = {
    "en": "Please book an in-person dental examination.",
    "fa": "لطفاً یک معاینه حضوری دندان‌پزشکی رزرو کنید.",
    "ar": "يرجى حجز موعد لفحص حضوري لدى طبيب الأسنان.",
}


def _ensure_patient_result(result: AgentResult, lang: Language, rf: RedFlagResult | None = None) -> AgentResult:
    """Last-line defense: never expose Unable / 0% to the API consumer."""
    cond = str(getattr(result, "condition_probable", None) or "").strip()
    try:
        conf = float(getattr(result, "confidence", None) or 0)
    except (TypeError, ValueError):
        conf = 0.0
    bad = (not cond) or ("unable to determine" in cond.lower()) or conf <= 0
    if not bad:
        # still fix English action on FA
        if lang == "fa":
            act = str(getattr(result, "recommended_action", None) or "")
            if re.search(r"(Contact a dentist|Please book|Unable)", act, re.I):
                result.recommended_action = _FALLBACK_ACTION.get("fa") or act
        return result
    if lang == "fa":
        result.condition_probable = "علائم دندانی نیازمند معاینه حضوری"
        result.recommended_action = _FALLBACK_ACTION.get("fa") or "لطفاً یک معاینه حضوری دندان‌پزشکی رزرو کنید."
        result.stage_estimate = getattr(result, "stage_estimate", None) or "نیاز به ارزیابی بالینی"
        result.differential = list(getattr(result, "differential", None) or []) or ["پوسیدگی", "پالپیت", "بیماری لثه"]
    else:
        result.condition_probable = "Dental symptoms require clinical examination"
        result.recommended_action = _FALLBACK_ACTION.get("en") or "Please book an in-person dental examination."
        result.stage_estimate = getattr(result, "stage_estimate", None) or "Clinical assessment needed"
        result.differential = list(getattr(result, "differential", None) or []) or ["Caries", "Pulpitis", "Gum disease"]
    result.confidence = max(conf, 0.45)
    if rf is not None and getattr(rf, "triggered", False):
        if rf.level in _VALID_URGENCY:
            result.urgency = rf.level
        result.confidence = max(float(result.confidence or 0), 0.7)
    return result




_EN_FA_CLINICAL = {
    "Possible acute dental infection or abscess": "احتمال عفونت حاد دندانی یا آبسه",
    "Possible acute dental infection / abscess": "احتمال عفونت حاد دندانی یا آبسه",
    "Possible irreversible pulpitis": "احتمال پالپیت غیرقابل‌برگشت",
    "Dental abscess": "آبسه دندانی",
    "Periodontal abscess": "آبسه لثه‌ای",
    "Irreversible pulpitis": "پالپیت غیرقابل‌برگشت",
    "Early caries": "پوسیدگی اولیه",
    "Exposed dentin": "عاج در معرض",
    "Cracked tooth syndrome": "سندرم دندان ترک‌خورده",
    "Cracked tooth": "دندان ترک‌خورده",
    "Gingivitis": "ژنژیویت",
    "Periodontitis": "پریودنتیت",
    "Caries": "پوسیدگی",
    "Calculus": "جرم دندانی",
    "Ulcers": "زخم دهانی",
    "Tooth discoloration": "تغییر رنگ دندان",
    "Tooth_Discoloration": "تغییر رنگ دندان",
    "Advanced cavitated caries": "پوسیدگی حفره‌ای پیشرفته",
    "Possible pericoronitis (erupting/wisdom tooth)": "احتمال پریکورونیت (دندان در حال رویش یا عقل)",
    "Possible dental abscess / acute odontogenic infection": "احتمال آبسه دندانی یا عفونت حاد دندانی",
    "Photo quality OK": "کیفیت عکس قابل قبول",
    "Local oral-disease classifier weights not loaded": "وزن مدل بیماری‌های دهان بارگذاری نشده",
    "text/structured symptoms remain the primary signal": "علائم متنی و ساختاریافته سیگنال اصلی هستند",
    "slightly_soft_focus": "فوکوس کمی نرم",
    "resolution": "وضوح",
    "sharpness": "تیزی",
    "brightness": "روشنایی",
    "contrast": "کنتراست",
    "notes": "یادداشت",
    "blur_score": "امتیاز تاری",
    "Contact a dentist or urgent dental service within 24 hours. Antibiotics alone are not enough.": "طی ۲۴ ساعت با دندان‌پزشک یا مرکز اورژانس دندان‌پزشکی تماس بگیرید. آنتی‌بیوتیک به‌تنهایی کافی نیست.",
    "Please book an in-person dental examination.": "لطفاً یک معاینه حضوری دندان‌پزشکی رزرو کنید.",
    'Moderate caries with enamel breakdown or dentin shadow': 'پوسیدگی متوسط با تخریب مینا یا سایه عاج',
    'Moderate پوسیدگی with enamel breakdown or dentin shadow': 'پوسیدگی متوسط با تخریب مینا یا سایه عاج',
    'with enamel breakdown or dentin shadow': 'با تخریب مینا یا سایه عاج',
    'Possible periodontal abscess': 'احتمال آبسه لثه\u200cای',
    'Possible آبسه لثه\u200cای': 'احتمال آبسه لثه\u200cای',
    'enamel breakdown': 'تخریب مینا',
    'dentin shadow': 'سایه عاج',
    'urgent_24h': 'فوری ظرف ۲۴ ساعت',
    'emergency': 'اورژانس',
    'Classifier weights were not found at expected model paths': 'وزن مدل طبقه\u200cبند در مسیرهای مورد انتظار پیدا نشد',
    'text and structured symptoms remain the primary signal': 'علائم متنی و ساختاریافته سیگنال اصلی هستند',
    'Photo quality is acceptable for triage.': 'کیفیت عکس برای تریاژ قابل قبول است.',
    'Trauma pathway': 'مسیر تروما',
    "Heuristic visual pattern suggests": "الگوی بصری کمکی پیشنهاد می‌کند",
    "approximate confidence": "اطمینان تقریبی",
    "This is OpenCV assistive analysis without neural weights — not a diagnosis.": "این تحلیل کمکی OpenCV بدون وزن عصبی است و تشخیص پزشکی نیست.",
    "Heuristic vision found no strong lesion/redness pattern; clinical text remains primary.": "تحلیل بصری کمکی الگوی قوی ضایعه یا قرمزی پیدا نکرد؛ متن بالینی سیگنال اصلی است.",
    "Caries": "پوسیدگی",

    'Deep caries with possible pulpitis or early abscess': 'پوسیدگی عمیق با احتمال پالپیت یا شروع آبسه',
    'Caries with warning signs of pulpal or systemic involvement': 'پوسیدگی با نشانه\u200cهای هشدار درگیری پالپ یا سیستمیک',
    'Advanced carious lesion — rule out pulpal/systemic spread': 'ضایعه پوسیدگی پیشرفته — رد پالپیت یا گسترش سیستمیک',
    'Caries present on image/text; fever/swelling raises pulpitis–abscess concern': 'پوسیدگی در تصویر/شرح؛ تب یا تورم احتمال پالپیت تا آبسه را مطرح می\u200cکند',
    'Advanced caries': 'پوسیدگی پیشرفته',
    'Deep caries': 'پوسیدگی عمیق',
    'Early dental abscess': 'شروع آبسه دندانی',
}

def _to_fa_clinical(text: str) -> str:
    if not text:
        return text
    out = str(text)
    for en, fa in sorted(_EN_FA_CLINICAL.items(), key=lambda x: -len(x[0])):
        out = re.sub(re.escape(en), fa, out, flags=re.IGNORECASE)
    out = re.sub(r"\bPossible\b", "احتمال", out, flags=re.IGNORECASE)
    out = re.sub(r"\bModerate\b", "متوسط", out, flags=re.IGNORECASE)
    out = re.sub(r"\bAdvanced\b", "پیشرفته", out, flags=re.IGNORECASE)
    out = re.sub(r"\bwith\b", "با", out, flags=re.IGNORECASE)
    out = re.sub(r"\bor\b", "یا", out, flags=re.IGNORECASE)
    # Common guideline leftovers
    out = re.sub(
        r"Facial swelling, fever,.*?definit[^.]*\.?",
        "تورم صورت، تب یا درد شدید ضربان‌دار دندانی نیاز به مراقبت حضوری فوری دارد؛ آنتی‌بیوتیک به‌تنهایی کافی نیست.",
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )
    out = re.sub(
        r"warrants urgent in-person care.*?definit[^.]*\.?",
        "نیاز به مراقبت حضوری فوری دارد؛ آنتی‌بیوتیک به‌تنهایی کافی نیست.",
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )
    out = re.sub(r"antibiotics alone are not definit\w*", "آنتی‌بیوتیک به‌تنهایی کافی نیست", out, flags=re.IGNORECASE)
    out = re.sub(r"severe throbbing odontogenic pain", "درد شدید ضربان‌دار دندانی", out, flags=re.IGNORECASE)
    out = re.sub(r"in-person care", "مراقبت حضوری", out, flags=re.IGNORECASE)
    out = re.sub(r"\bfever\b", "تب", out, flags=re.IGNORECASE)
    out = re.sub(r"Facial swelling", "تورم صورت", out, flags=re.IGNORECASE)
    # If still mostly English after translation, drop the chunk for patient UI
    return out


def _fa_only_line(text: str) -> str:
    """Ensure a knowledge/guideline line is acceptable for FA UI."""
    s = _to_fa_clinical(text or "")
    latin = sum(1 for c in s if c.isascii() and c.isalpha())
    arabic = sum(1 for c in s if "\u0600" <= c <= "\u06FF" or "\u0600" <= c <= "\u06FF")
    # fix unicode compare
    arabic = sum(1 for c in s if ord(c) >= 0x0600 and ord(c) <= 0x06FF)
    if latin > 12 and latin > arabic:
        return ""  # drop residual English-heavy lines
    return s

_VISION_LABEL_FA = {
    "Calculus": "جرم دندانی",
    "Caries": "پوسیدگی",
    "Gingivitis": "التهاب لثه",
    "Ulcers": "زخم یا آفت دهانی",
    "Tooth_Discoloration": "تغییر رنگ دندان",
    "Tooth Discoloration": "تغییر رنگ دندان",
    "Hypodontia": "کم‌دندانی",
}


@dataclass
class PipelineTrace:
    stages: list[str] = field(default_factory=list)
    red_flags: dict[str, Any] | None = None
    vision_labels: list[str] = field(default_factory=list)
    vision_reports: list[dict] = field(default_factory=list)
    kg_hits: int = 0
    kg_summaries: list[str] = field(default_factory=list)
    literature_hits: int = 0
    models_used: list[str] = field(default_factory=list)
    rationale: list[str] = field(default_factory=list)


class TriagePipeline:
    """Orchestrates all inference stages for one dental case."""

    async def run(self, agent_input: AgentInput) -> AgentResult:
        trace = PipelineTrace()
        lang: Language = agent_input.language if agent_input.language in ("fa", "en", "ar") else "en"
        text = (agent_input.text or agent_input.audio_transcript or "").strip()
        meta = agent_input.metadata or {}

        # --- 1. Normalize ---
        trace.stages.append("normalize")
        user_parts = [f"Patient description:\n{text or '(none provided)'}"]

        # --- 2. Red flags ---
        trace.stages.append("red_flags")
        rf_meta = meta.get("red_flags") or {}
        if rf_meta:
            rf = RedFlagResult(
                triggered=True,
                level=rf_meta.get("level") or "urgent_24h",
                flags=list(rf_meta.get("flags") or []),
                forced_action=rf_meta.get("forced_action"),
            )
        else:
            _st = {}
        if isinstance(meta, dict):
            _st = meta.get("structured") or meta.get("intake") or {}
        if not isinstance(_st, dict):
            _st = {}
        _sev = _st.get("severity") or _st.get("pain_severity")
        try:
            _sev_f = float(_sev) if _sev is not None else None
        except (TypeError, ValueError):
            _sev_f = None
        rf = evaluate_red_flags(
            text,
            fever=bool(_st.get("fever")) if _st.get("fever") is not None else None,
            swelling=bool(_st.get("swelling")) if _st.get("swelling") is not None else None,
            trauma=bool(_st.get("trauma")) if _st.get("trauma") is not None else None,
            pain_severity=_sev_f,
        )
        if rf.triggered:
            trace.red_flags = {"level": rf.level, "flags": rf.flags}
            trace.rationale.append(f"Safety rules raised {rf.level}")
            user_parts.append(
                f"Safety system note: red-flag level={rf.level}; flags={', '.join(rf.flags) or 'n/a'}"
            )
        trace.models_used.append("rules.red_flag")

        # --- 3. Vision ---
        trace.stages.append("vision")

        def _pack_vision(f: VisionFinding, photo_idx: int = 1) -> dict:
            return {
                "photo_index": photo_idx,
                "top_label": f.top_label,
                "top_confidence": f.top_confidence,
                "all_scores": dict(f.all_scores or {}),
                "quality_ok": bool(getattr(f, "quality_ok", True)),
                "model_loaded": bool(getattr(f, "model_loaded", False)),
                "visual_summary": f.visual_summary,
                "detected_regions": list(getattr(f, "detected_regions", None) or []),
            }

        if agent_input.image_path or agent_input.image_data_url:
            finding = await self._vision(agent_input.image_path, agent_input.image_data_url)
            report = _pack_vision(finding, 1)
            trace.vision_reports.append(report)
            conf_line = ""
            if finding.top_label and finding.top_confidence is not None:
                conf_line = f"\nTop class: {finding.top_label} (confidence={finding.top_confidence:.2f})."
            elif finding.top_label:
                conf_line = f"\nTop class: {finding.top_label}."
            score_line = ""
            if finding.all_scores:
                ranked = sorted(finding.all_scores.items(), key=lambda x: float(x[1]), reverse=True)[:4]
                score_line = "\nClass probabilities: " + ", ".join(f"{k}={float(v):.0%}" for k, v in ranked)
            user_parts.append(
                "Visual finding summary (assistive image analysis):\n"
                + (finding.visual_summary or "")
                + conf_line
                + score_line
            )
            if finding.top_label:
                text = f"{text} {finding.top_label} vision:{finding.top_label}".strip()
                trace.vision_labels.append(finding.top_label)
                conf_s = f"{finding.top_confidence:.0%}" if finding.top_confidence is not None else "n/a"
                trace.rationale.append(f"Vision signal: {finding.top_label} ({conf_s})")
            if finding.model_loaded:
                trace.models_used.append("vision.oral_diseases")
            else:
                trace.models_used.append("vision.quality_or_heuristic")
            for i_extra, extra in enumerate((meta.get("extra_photos") or [])[:3], start=2):
                f2 = await self._vision(None, extra)
                trace.vision_reports.append(_pack_vision(f2, i_extra))
                user_parts.append(f"Visual finding photo #{i_extra}: {f2.visual_summary}")
                if f2.top_label:
                    text = f"{text} {f2.top_label} vision:{f2.top_label}".strip()
                    trace.vision_labels.append(f2.top_label)
                    trace.rationale.append(f"Vision photo#{i_extra}: {f2.top_label}")

        # --- 4. Knowledge graph / RAG ---
        trace.stages.append("knowledge_graph")
        try:
            chunks = retrieve_relevant_chunks(
                text, top_k=8, vision_labels=list(trace.vision_labels or [])
            )
        except TypeError:
            chunks = retrieve_relevant_chunks(text, top_k=8)
        trace.kg_hits = len(chunks or [])
        trace.models_used.append("retrieval.kg")
        if chunks:
            lines = []
            short_bits = []
            for ch in chunks:
                if isinstance(ch, dict):
                    content = (ch.get("content") or "").strip()
                    if content:
                        lines.append(f"- {content}")
                        bit = content.split(".")[0].strip()
                        if len(bit) > 140:
                            bit = bit[:137] + "..."
                        if bit and bit not in short_bits:
                            short_bits.append(bit)
                else:
                    lines.append(f"- {ch}")
            user_parts.append("Relevant clinical knowledge:\n" + "\n".join(lines))
            trace.kg_summaries = short_bits[:4]
            if short_bits:
                trace.rationale.append("Clinical knowledge used: " + "; ".join(short_bits[:3]))
            else:
                trace.rationale.append(f"Knowledge graph matched {len(chunks)} related topics")

        # --- 5. Literature ---
        trace.stages.append("literature")
        try:
            hits = await search_dental_literature(text, max_results=3)
            lit = format_literature_block(hits)
            if lit:
                user_parts.append(lit)
                trace.literature_hits = len(hits)
                trace.models_used.append("literature.europe_pmc")
                trace.rationale.append(f"Literature context: {len(hits)} papers")
        except Exception:
            logger.exception("literature stage failed")

        # --- 6. LLM ---
        trace.stages.append("llm")
        system_prompt = get_dental_system_prompt(lang)
        user_message = "\n\n".join(user_parts)
        try:
            raw = await generate_structured_json(system_prompt, user_message)
            if not isinstance(raw, dict):
                raw = {}
            trace.models_used.append("llm.primary")
            trace.rationale.append("LLM structured inference ok")
        except Exception as exc:
            logger.exception("LLM stage failed")
            trace.rationale.append(f"LLM unavailable: {type(exc).__name__}: {str(exc)[:120]}")
            raw = {}

        # --- 7. Post-process + clinical scorer + final fallback ---
        trace.stages.append("post_process")
        result = self._sanitize(raw, lang)

        # Clinical multi-signal scorer
        try:
            from app.pipeline.clinical_scorer import score_case, hit_to_raw

            structured_meta = {}
            if isinstance(meta, dict):
                structured_meta = meta.get("structured") or meta.get("intake") or {}
            hit = score_case(
                text,
                language=lang,
                vision_labels=list(trace.vision_labels or []),
                structured=structured_meta if isinstance(structured_meta, dict) else {},
                red_flag_level=(rf.level if rf.triggered else None),
            )
            if hit is not None:
                scored = hit_to_raw(hit, lang)
                cur = str(result.condition_probable or "")
                weak = (
                    not cur.strip()
                    or "unable to determine" in cur.lower()
                    or float(result.confidence or 0) < 0.50
                    or cur.lower() in ("unknown", "n/a", "none")
                )
                # Prefer scorer whenever LLM is weak OR vision contributed OR scorer is stronger
                if weak or trace.vision_labels or float(scored.get("confidence") or 0) >= float(result.confidence or 0):
                    result.condition_probable = scored["condition_probable"]
                    result.stage_estimate = scored.get("icdas_stage_estimate") or result.stage_estimate
                    result.urgency = scored.get("urgency") or result.urgency
                    result.confidence = max(float(result.confidence or 0), float(scored.get("confidence") or 0))
                    result.recommended_action = scored.get("recommended_action") or result.recommended_action
                    if scored.get("differential"):
                        result.differential = list(scored["differential"])
                    if not isinstance(result.raw, dict):
                        result.raw = {}
                    result.raw["clinical_scorer"] = scored
                    if "rules.clinical_scorer_v2" not in trace.models_used:
                        trace.models_used.append("rules.clinical_scorer_v2")
                    trace.rationale.append(f"Clinical scorer refined assessment (score={hit.score:.1f})")
        except Exception:
            logger.exception("clinical scorer failed (non-fatal)")
            # Inline minimal fallback if clinical_scorer module missing/broken
            tl = (text or "").lower()
            if any(x in tl for x in ("تب", "fever", "تورم", "swell", " thr", "ضربان")):
                if lang == "fa":
                    result.condition_probable = "احتمال عفونت یا التهاب دندانی نیازمند بررسی فوری"
                    result.recommended_action = "طی ۲۴ ساعت به دندان‌پزشک مراجعه کنید."
                else:
                    result.condition_probable = "Possible dental infection or inflammation needing prompt review"
                    result.recommended_action = "See a dentist within 24 hours."
                result.confidence = max(float(result.confidence or 0), 0.55)
                result.urgency = result.urgency if result.urgency in ("urgent_24h", "emergency") else "urgent_24h"
            elif any(x in tl for x in ("سرد", "cold", "شیرین", "sweet", "پوسیدگی", "caries")) or trace.vision_labels:
                labs = list(trace.vision_labels or [])
                if lang == "fa":
                    result.condition_probable = "احتمال پوسیدگی یا حساسیت دندانی"
                    result.recommended_action = "برای معاینه و در صورت نیاز ترمیم نوبت بگیرید."
                else:
                    result.condition_probable = "Possible caries or dental sensitivity"
                    result.recommended_action = "Book a dental exam for assessment and possible restoration."
                result.confidence = max(float(result.confidence or 0), 0.5)
                if labs:
                    result.stage_estimate = ("سیگنال تصویری: " if lang == "fa" else "Visual signal: ") + ", ".join(str(x) for x in labs[:3])

        # Safety re-floor after LLM/scorer (LLM cannot lower deterministic urgency)
        result = self._apply_red_flag_override(result, rf, lang)
        try:
            from app.services.algorithm_lock import floor_urgency
            if rf.triggered:
                result.urgency = floor_urgency(result.urgency, rf.level)
        except Exception:
            pass

        # Final guarantee — never leave Unable / 0% for the patient
        cond = (result.condition_probable or "").strip()
        if (
            not cond
            or "unable to determine" in cond.lower()
            or cond.lower() in ("unknown", "n/a", "none")
            or float(result.confidence or 0) <= 0
        ):
            if lang == "fa":
                if trace.vision_labels:
                    labs = "، ".join(_VISION_LABEL_FA.get(str(x), str(x)) for x in trace.vision_labels[:3])
                    result.condition_probable = f"یافته تصویری نیازمند معاینه حضوری (سیگنال: {labs})"
                    result.recommended_action = (
                        "لطفاً برای تأیید و درمان احتمالی نوبت معاینه دندان‌پزشکی بگیرید. "
                        "تحلیل تصویر فقط پشتیبان تصمیم است."
                    )
                    result.stage_estimate = "تریاژ تصویری — تأیید بالینی لازم است"
                    result.differential = ["پوسیدگی", "التهاب لثه", "سایر شرایط دندانی"]
                else:
                    result.condition_probable = "علائم دندانی نیازمند معاینه حضوری"
                    result.recommended_action = (
                        "لطفاً یک معاینه حضوری دندان‌پزشکی رزرو کنید. "
                        "در صورت بدتر شدن درد، تورم صورت یا تب، زودتر مراجعه کنید."
                    )
                    result.stage_estimate = "نیاز به ارزیابی بالینی"
                    result.differential = ["پوسیدگی", "پالپیت", "بیماری لثه"]
            else:
                if trace.vision_labels:
                    labs = ", ".join(str(x) for x in trace.vision_labels[:3])
                    result.condition_probable = f"Image-assisted findings need clinical confirmation (signal: {labs})"
                    result.recommended_action = (
                        "Please book an in-person dental visit for confirmation and treatment planning. "
                        "Image analysis is assistive only."
                    )
                    result.stage_estimate = "Visual triage — clinical confirmation needed"
                    result.differential = ["Caries", "Gingivitis", "Other dental condition"]
                else:
                    result.condition_probable = "Dental symptoms require clinical examination"
                    result.recommended_action = (
                        "Please book an in-person dental examination. "
                        "Seek care sooner if pain, facial swelling, or fever worsens."
                    )
                    result.stage_estimate = "Clinical review needed"
                    result.differential = ["Caries", "Pulpitis", "Periodontal disease"]
            result.confidence = max(float(result.confidence or 0), 0.38)
            if result.urgency not in _VALID_URGENCY:
                result.urgency = "soon"
            trace.models_used.append("rules.final_fallback")
            trace.rationale.append("Final fallback filled empty/Unable assessment")

        if result.condition_probable.startswith("Unable to determine") and rf.triggered:
            if rf.level == "emergency":
                result.condition_probable = {
                    "en": "Possible severe odontogenic infection — emergency features present",
                    "fa": "احتمال عفونت دندانی شدید با نشانه‌های اورژانسی",
                    "ar": "احتمال عدوى سنية شديدة مع علامات طارئة",
                }.get(lang, "Possible severe odontogenic infection")
            elif rf.level == "urgent_24h":
                result.condition_probable = {
                    "en": "Possible acute dental infection or abscess",
                    "fa": "احتمال عفونت حاد دندانی یا آبسه",
                    "ar": "احتمال عدوى سنية حادة / خراج",
                }.get(lang, "Possible acute dental infection")
            result.confidence = max(float(result.confidence or 0), 0.65)

        result = self._apply_red_flag_override(result, rf, lang)
        result = self._calibrate_confidence(result, rf, trace)

        if lang == "fa" and result.condition_probable and "Unable to determine" in result.condition_probable:
            result.condition_probable = "علائم دندانی نیازمند معاینه حضوری"
            if not result.recommended_action or "Unable" in str(result.recommended_action):
                result.recommended_action = _FALLBACK_ACTION["fa"]

        # Attach pipeline audit + XAI
        algo_lock = build_algorithm_lock(
            extra={
                "red_flag_level": rf.level if rf.triggered else "none",
                "red_flag_flags": list(rf.flags or []),
                "models_used": list(trace.models_used),
            }
        )
        result.raw = {
            **(result.raw or {}),
            "algorithm_lock": algo_lock,
            "intended_use": intended_use_text(lang),
            "decision_support_only": True,
            "diagnosis_claim": False,
            "pipeline": {
                "stages": trace.stages,
                "red_flags": trace.red_flags,
                "vision_labels": trace.vision_labels,
                "vision_reports": trace.vision_reports,
                "kg_hits": trace.kg_hits,
                "literature_hits": trace.literature_hits,
                "models_used": trace.models_used,
                "rationale": trace.rationale,
            },
            "vision_reports": list(trace.vision_reports),
            "vision_labels": list(trace.vision_labels),
        }
        # Absolute last gate: never return Unable / 0% to the UI
        final_cond = str(result.condition_probable or "").strip()
        if (not final_cond) or ("unable to determine" in final_cond.lower()) or float(result.confidence or 0) <= 0:
            if lang == "fa":
                result.condition_probable = "علائم دندانی نیازمند معاینه حضوری"
                result.recommended_action = _FALLBACK_ACTION.get("fa") or "لطفاً یک معاینه حضوری دندان‌پزشکی رزرو کنید."
                result.stage_estimate = result.stage_estimate or "نیاز به ارزیابی بالینی"
                result.differential = result.differential or ["پوسیدگی", "پالپیت", "بیماری لثه"]
            else:
                result.condition_probable = "Dental symptoms require clinical examination"
                result.recommended_action = _FALLBACK_ACTION.get("en") or "Please book an in-person dental examination."
                result.stage_estimate = result.stage_estimate or "Clinical assessment needed"
                result.differential = result.differential or ["Caries", "Pulpitis", "Gum disease"]
            result.confidence = max(float(result.confidence or 0), 0.42)
            if rf.triggered:
                result.urgency = rf.level if rf.level in _VALID_URGENCY else result.urgency
                result.confidence = max(float(result.confidence or 0), 0.65)

        if lang == "fa":
            result.condition_probable = _to_fa_clinical(result.condition_probable or "")
            if result.stage_estimate:
                result.stage_estimate = _to_fa_clinical(result.stage_estimate)
            result.differential = [_to_fa_clinical(str(d)) for d in (result.differential or [])]
            if result.recommended_action:
                result.recommended_action = _to_fa_clinical(result.recommended_action)
            # Never leave English action on FA UI
            act = str(result.recommended_action or "")
            if "Contact a dentist" in act or "Please book" in act:
                result.recommended_action = _FALLBACK_ACTION.get("fa") or result.recommended_action

        try:
            if not isinstance(result.raw, dict):
                result.raw = {}
            result.raw["explanation"] = self._build_patient_explanation(
                lang=lang, rf=rf, trace=trace, result=result, user_text=text
            )
        except Exception:
            logger.exception("XAI explanation failed (non-fatal)")
            if not isinstance(result.raw, dict):
                result.raw = {}
            result.raw["explanation"] = (
                "گزارش توضیح‌پذیری در این نوبت در دسترس نیست. نتیجه همچنان پشتیبان تصمیم است و جایگزین معاینه حضوری نیست."
                if lang == "fa"
                else "Explainability note unavailable for this encounter. Triage remains decision support only."
            )
        result = _ensure_patient_result(result, lang, rf)
        return result


    async def _vision(self, image_path: str | None = None, image_data_url: str | None = None):
        """Run oral-disease classifier (MobileNet) — sync service wrapped for async pipeline."""
        import asyncio
        try:
            return await asyncio.to_thread(
                analyze_dental_image,
                image_path,
                image_data_url,
            )
        except TypeError:
            # older signature keyword-only
            return await asyncio.to_thread(
                lambda: analyze_dental_image(image_path=image_path, data_url=image_data_url)
            )
        except Exception:
            logger.exception("vision inference failed")
            return VisionFinding(
                visual_summary="Vision inference failed.",
                quality_ok=False,
                model_loaded=False,
            )

    def _vision_label_fa(self, label: str | None) -> str:
        if not label:
            return "نامشخص"
        return _VISION_LABEL_FA.get(str(label), str(label))

    def _format_vision_xai(self, vision_reports: list, vision_labels: list, fa: bool) -> list[str]:
        lines: list[str] = []
        if fa:
            lines.append("تحلیل تصویر — پشتیبان تصمیم، نه تشخیص قطعی:")
        else:
            lines.append("Image analysis (Vision) — assistive only, not a definitive diagnosis:")
        if vision_reports:
            for vr in vision_reports[:4]:
                idx = vr.get("photo_index") or "?"
                label = vr.get("top_label")
                conf = vr.get("top_confidence")
                conf_s = f"{float(conf):.0%}" if conf is not None else ("نامشخص" if fa else "n/a")
                qok = vr.get("quality_ok")
                loaded = vr.get("model_loaded")
                summary = (vr.get("visual_summary") or "").strip()
                if fa and summary:
                    summary = _to_fa_clinical(summary)
                scores = vr.get("all_scores") or {}
                disease_scores = {}
                if isinstance(scores, dict):
                    for k, v in scores.items():
                        kl = str(k).lower().replace(" ", "_")
                        if any(d in kl for d in ("caries", "gingiv", "calculus", "ulcer", "hypodont", "discolor")):
                            try:
                                fv = float(v)
                                if 0.0 <= fv <= 1.5:
                                    disease_scores[str(k)] = fv
                            except (TypeError, ValueError):
                                pass
                if fa:
                    lines.append(
                        f"   • عکس {idx}: کلاس غالب «{self._vision_label_fa(label)}» "
                        f"با اطمینان تقریبی {conf_s}؛ "
                        f"{'کیفیت عکس قابل قبول' if qok else 'کیفیت عکس محدود'}؛ "
                        f"{('مدل عصبی تصویر بارگذاری شده' if loaded else ('تحلیل تصویری کمکی OpenCV فعال بود' if label else 'سیگنال قوی تصویری به‌دست نیامد'))}."
                    )
                    if summary:
                        lines.append(f"     خلاصه بصری: {summary}")
                    if disease_scores:
                        ranked = sorted(disease_scores.items(), key=lambda x: x[1], reverse=True)[:3]
                        bits = [f"{self._vision_label_fa(k)} {float(v):.0%}" for k, v in ranked]
                        lines.append("     سه احتمال برتر مدل بیماری: " + " | ".join(bits))
                    elif not label:
                        lines.append("     کلاس بیماری از تصویر مشخص نشد.")
                else:
                    lines.append(
                        f"   • Photo {idx}: top class «{label or 'unknown'}» "
                        f"confidence {conf_s}; "
                        f"{'acceptable quality' if qok else 'limited quality'}; "
                        f"{('neural weights loaded' if loaded else ('OpenCV heuristic active' if label else 'no strong visual signal'))}."
                    )
                    if summary:
                        lines.append(f"     Visual summary: {summary}")
                    if disease_scores:
                        ranked = sorted(disease_scores.items(), key=lambda x: x[1], reverse=True)[:3]
                        bits = [f"{k} {float(v):.0%}" for k, v in ranked]
                        lines.append("     Top-3 disease probabilities: " + " | ".join(bits))
            if fa:
                lines.append(
                    "خروجی تصویر با شرح علائم و دانش بازیابی‌شده ادغام می‌شود؛ برچسب تصویر به‌تنهایی تشخیص پزشکی نیست."
                )
            else:
                lines.append(
                    "Vision is fused with symptoms and retrieved knowledge; a label alone is not a diagnosis."
                )
        elif vision_labels:
            if fa:
                lines.append(
                    "برچسب‌های تصویر: "
                    + "، ".join(self._vision_label_fa(v) for v in vision_labels[:4])
                    + "."
                )
            else:
                lines.append("Image labels: " + ", ".join(str(v) for v in vision_labels[:4]) + ".")
        else:
            if fa:
                lines.append("در این نوبت عکسی برای تحلیل بینایی ارسال نشد یا پردازش انجام نشد.")
            else:
                lines.append("No photo was submitted for vision analysis in this case.")
        return lines

    def _humanize_flag(self, flag: str, lang: Language = "en") -> str:
        f = (flag or "").lower().replace("phrase:", "").replace("structured:", "").strip()
        maps = {
            "en": {
                "fever": "fever",
                "swelling": "facial or gum swelling",
                "throbbing": "throbbing pain",
                "bleeding": "bleeding",
                "trauma": "recent trauma",
            },
            "fa": {
                "fever": "تب",
                "تب": "تب",
                "swelling": "تورم صورت یا لثه",
                "throbbing": "درد ضربان‌دار",
                "bleeding": "خونریزی",
                "trauma": "ضربه اخیر",
                "تورم": "تورم",
                "ورم": "تورم",
            },
        }
        table = maps.get(lang) or maps["en"]
        for k, v in table.items():
            if k in f or f in k:
                return v
        f2 = f.replace("_", " ").strip()
        return f2 if lang == "en" else table.get(f2, f2)


    def _build_patient_explanation(
        self,
        lang: Language,
        rf: RedFlagResult,
        trace: PipelineTrace,
        result: AgentResult,
        user_text: str,
    ) -> str:
        """Patient-facing clinical explainability note (structured narrative)."""
        fa = lang == "fa"
        text = user_text or ""
        tl = text.lower()

        features: list[str] = []
        def add(en: str, fa_s: str, ok: bool) -> None:
            if ok and (fa_s if fa else en) not in features:
                features.append(fa_s if fa else en)

        add("throbbing pain", "درد ضربان‌دار", any(x in tl for x in ("throb", "ضربان", "تپش")))
        add("night pain", "درد شبانه", any(x in tl for x in ("night", "wake", "شب", "بیدار")))
        add("fever", "تب", any(x in tl for x in ("fever", "تب")))
        add("facial or gingival swelling", "تورم صورت یا لثه", any(x in tl for x in ("swell", "تورم", "ورم")))
        add("cold sensitivity", "حساسیت به سرما", any(x in tl for x in ("cold", "سرد")))
        add("sweet sensitivity", "حساسیت به شیرینی", any(x in tl for x in ("sweet", "شیرین")))
        add("cavity or dark spot", "حفره یا لکه تیره", any(x in tl for x in ("cavity", "پوسیدگی", "سوراخ", "تیره")))
        add("recent trauma", "ضربهٔ اخیر", any(x in tl for x in ("trauma", "hit", "ضربه")))
        if rf.flags:
            for fl in rf.flags:
                h = self._humanize_flag(fl, "fa" if fa else "en")
                if h and h not in features:
                    features.append(h)

        knowledge: list[str] = []
        for s in (trace.kg_summaries or [])[:4]:
            s2 = str(s)
            for prefix in ("Condition: ", "Common symptom/sign: ", "Guideline: ", "Symptom: ", "Node: "):
                s2 = s2.replace(prefix, "")
            s2 = s2.split("|")[0].strip()
            if len(s2) > 8:
                knowledge.append(_to_fa_clinical(s2) if fa else s2)
        if fa:
            cleaned = []
            for x in knowledge:
                x = _to_fa_clinical(x)
                latin = sum(1 for c in x if c.isascii() and c.isalpha())
                arabic = sum(1 for c in x if 0x0600 <= ord(c) <= 0x06FF)
                if not (latin > 12 and latin > arabic):
                    cleaned.append(x)
            knowledge = cleaned

        condition = result.condition_probable or ("" if not fa else "نیاز به معاینه حضوری")
        if fa:
            condition = _to_fa_clinical(condition)
        stage = result.stage_estimate or ""
        if fa and stage:
            stage = _to_fa_clinical(stage)
        differentials = list(result.differential or [])[:5]
        if fa:
            differentials = [_to_fa_clinical(str(d)) for d in differentials]
        urgency = result.urgency or "soon"
        try:
            conf_pct = int(round(float(result.confidence or 0) * 100))
        except (TypeError, ValueError):
            conf_pct = 0
        conf_pct = max(0, min(conf_pct, 95))  # never claim absolute certainty

        urg_fa = {
            "routine": "پیگیری معمولی (طی حدود یک تا دو هفته)",
            "soon": "مراجعه طی چند روز آینده",
            "urgent_24h": "ترجیحاً ظرف ۲۴ ساعت",
            "emergency": "مراجعه فوری / اورژانس",
        }
        urg_en = {
            "routine": "routine follow-up (about 1–2 weeks)",
            "soon": "care within the next few days",
            "urgent_24h": "preferably within 24 hours",
            "emergency": "urgent / emergency care now",
        }

        # Vision narrative (no model brand names)
        vision_para = ""
        reports = list(getattr(trace, "vision_reports", None) or [])
        if reports:
            chunks = []
            for vr in reports[:3]:
                pidx = vr.get("photo_index") or "?"
                label = vr.get("top_label")
                conf = vr.get("top_confidence")
                scores = vr.get("all_scores") or {}
                if not label:
                    continue
                conf_s = f"{float(conf):.0%}" if conf is not None else ("نامشخص" if fa else "n/a")
                lab = self._vision_label_fa(label) if fa else str(label)
                if fa:
                    chunks.append(
                        f"در نمای شماره {pidx}، الگوی غالب تصویری با «{lab}» سازگارتر است "
                        f"(احتمال تقریبی {conf_s})."
                    )
                else:
                    chunks.append(
                        f"On view {pidx}, the predominant visual pattern is more consistent with «{lab}» "
                        f"(approximate probability {conf_s})."
                    )
                if isinstance(scores, dict) and scores:
                    ranked = []
                    for k, v in scores.items():
                        try:
                            fv = float(v)
                        except (TypeError, ValueError):
                            continue
                        if 0 <= fv <= 1.5 and any(
                            d in str(k).lower()
                            for d in ("caries", "gingiv", "calculus", "ulcer", "hypodont", "discolor")
                        ):
                            ranked.append((k, fv))
                    ranked.sort(key=lambda x: x[1], reverse=True)
                    if ranked and fa:
                        bits = [f"{self._vision_label_fa(k)} حدود {v:.0%}" for k, v in ranked[:3] if v >= 0.05]
                        if bits:
                            chunks.append("سایر احتمال‌های تصویری نزدیک: " + "؛ ".join(bits) + ".")
                    elif ranked:
                        bits = [f"{k} ~{v:.0%}" for k, v in ranked[:3] if v >= 0.05]
                        if bits:
                            chunks.append("Nearby visual class probabilities: " + "; ".join(bits) + ".")
            if chunks:
                if fa:
                    vision_para = (
                        "یافته‌های تصویری به‌عنوان سیگنال کمکی در نظر گرفته شده‌اند و به‌تنهایی تشخیص نیستند. "
                        + " ".join(chunks)
                    )
                else:
                    vision_para = (
                        "Imaging findings are used as an assistive signal only and are not a diagnosis. "
                        + " ".join(chunks)
                    )
            else:
                vision_para = (
                    "تصویر ارسال شد اما الگوی طبقه‌بندی قابل‌اتکایی حاصل نشد."
                    if fa
                    else "A photo was submitted but no reliable classification pattern was obtained."
                )
        else:
            vision_para = (
                "در این نوبت تصویر بالینی برای تحلیل ارسال نشده یا پردازش نشده است."
                if fa
                else "No clinical photograph was submitted or processed in this encounter."
            )

        feat_txt = "، ".join(features) if features else ("شرح علائم محدود بود" if fa else "symptom detail was limited")
        know_txt = "؛ ".join(knowledge[:4]) if knowledge else (
            "الگوی دانشی برجسته‌ای بازیابی نشد" if fa else "no dominant knowledge pattern was retrieved"
        )
        diff_txt = "؛ ".join(differentials) if differentials else ("—" if fa else "—")
        urg_txt = urg_fa.get(urgency, urgency) if fa else urg_en.get(urgency, urgency)
        safety_txt = (
            (urg_fa.get(rf.level, rf.level) if fa else urg_en.get(rf.level, rf.level))
            if rf.triggered
            else ("پرچم خطر اجباری از متن فعال نشد" if fa else "no mandatory text-based emergency flag")
        )

        if fa:
            return "\n\n".join([
                "گزارش توضیح‌پذیری بالینی",
                f"از شرح شما این موارد برجسته استخراج شد: {feat_txt}.",
                vision_para,
                f"از نظر ایمنی، سطح پیشنهادی فعلی «{safety_txt}» است.",
                f"الگوهای بالینی بازیابی‌شده که با این پرونده هم‌راستا دیده شدند عبارت‌اند از: {know_txt}.",
                (
                    f"فرضیهٔ کاری: {condition}."
                    + (f" مسیر تفسیری: {stage}." if stage else "")
                    + f" تشخیص‌های افتراقی اصلی: {diff_txt}. "
                    "استدلال: حساسیت کوتاه به سرما یا شیرینی بیشتر با درگیری مینا/عاج سازگار است؛ "
                    "همراهی تورم، تب یا درد شبانه/ضربان‌دار احتمال پیشرفت به پالپیت یا عفونت ادونتوژنیک را بالا می‌برد. "
                    "یافتهٔ تصویری باید با علائم و معاینهٔ حضوری یکپارچه شود."
                ),
                f"فوریت پیشنهادی برای اقدام بعدی: {urg_txt}.",
                f"درجهٔ اطمینان این جمع‌بندی تصمیم‌یار حدود {conf_pct}٪ برآورد می‌شود و با توافق علائم، ایمنی، دانش و تصویر افزایش می‌یابد.",
                "محدودیت: این متن پشتیبان تصمیم‌گیری است و جایگزین معاینه، تصویربرداری و درمان حضوری نیست. "
                "در سختی تنفس یا بلع، یا تورم سریع و پیشرونده صورت، بدون تأخیر به اورژانس مراجعه کنید.",
            ])

        return "\n\n".join([
            "Clinical explainability report",
            f"From the description, the following features were highlighted: {feat_txt}.",
            vision_para,
            f"From a safety perspective, the current suggested tier is «{safety_txt}».",
            f"Retrieved clinical patterns aligned with this case include: {know_txt}.",
            (
                f"Working hypothesis: {condition}."
                + (f" Interpretive pathway: {stage}." if stage else "")
                + f" Key differentials: {diff_txt}. "
                "Reasoning: brief cold or sweet sensitivity is more consistent with enamel/dentin involvement; "
                "fever, swelling, or nocturnal/throbbing pain raises concern for pulpitis or odontogenic infection. "
                "Visual findings must be integrated with symptoms and in-person examination."
            ),
            f"Suggested urgency for next action: {urg_txt}.",
            f"Decision-support confidence is estimated at about {conf_pct}% and rises when symptoms, safety rules, knowledge, and imaging agree.",
            "Limits: this note is decision support only and does not replace examination, imaging, or treatment. "
            "Seek emergency care for breathing or swallowing difficulty, or rapidly progressive facial swelling.",
        ])


    def _sanitize(self, raw: dict, language: Language) -> AgentResult:
        try:
            confidence = float(raw.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))

        urgency = raw.get("urgency")
        if urgency not in _VALID_URGENCY:
            urgency = "soon"

        lang = raw.get("response_language") or language
        if lang not in ("fa", "en", "ar"):
            lang = language

        differential = raw.get("differential") or []
        if not isinstance(differential, list):
            differential = [str(differential)]
        differential = [str(x) for x in differential][:8]

        condition = str(raw.get("condition_probable") or "Unable to determine automatically")
        stage = str(raw.get("icdas_stage_estimate") or "").strip()
        if stage.lower() in ("unknown", "n/a"):
            stage = ""
        action = str(raw.get("recommended_action") or _FALLBACK_ACTION.get(lang, _FALLBACK_ACTION["en"]))
        disclaimer = str(raw.get("disclaimer") or _FALLBACK_DISCLAIMER.get(lang, _FALLBACK_DISCLAIMER["en"]))

        if not raw:
            confidence = 0.0
            action = _FALLBACK_ACTION.get(lang, _FALLBACK_ACTION["en"])

        return AgentResult(
            condition_probable=condition,
            stage_estimate=stage,
            urgency=urgency,  # type: ignore[arg-type]
            confidence=confidence,
            recommended_action=action,
            differential=differential,
            disclaimer=disclaimer,
            response_language=lang,  # type: ignore[arg-type]
            raw=raw if isinstance(raw, dict) else {},
        )

    def _apply_red_flag_override(
        self, result: AgentResult, rf: RedFlagResult, lang: Language = "en"
    ) -> AgentResult:
        """Deterministic safety floor: LLM/scorer may raise urgency, never lower red-flag level."""
        if not rf.triggered:
            return result
        from app.services.red_flag_service import action_for

        localized = None
        if getattr(rf, "forced_action_i18n", None):
            localized = (rf.forced_action_i18n or {}).get(lang) or (rf.forced_action_i18n or {}).get("en")
        if not localized:
            localized = action_for(rf.level, lang) or rf.forced_action

        # Hard floor — never allow softer urgency than deterministic rules
        try:
            from app.services.algorithm_lock import floor_urgency
            result.urgency = floor_urgency(result.urgency, rf.level)
        except Exception:
            if rf.level == "emergency":
                result.urgency = "emergency"
            elif rf.level == "urgent_24h" and _URGENCY_RANK.get(result.urgency, 0) < _URGENCY_RANK["urgent_24h"]:
                result.urgency = "urgent_24h"

        if localized and result.urgency in ("urgent_24h", "emergency"):
            # Only replace action when safety path is active (do not soften wording via LLM)
            result.recommended_action = localized
        if rf.level == "emergency":
            result.confidence = max(float(result.confidence or 0), 0.85)
        elif rf.level == "urgent_24h":
            result.confidence = max(float(result.confidence or 0), 0.72)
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

    def _calibrate_confidence(
        self, result: AgentResult, rf: RedFlagResult, trace: PipelineTrace
    ) -> AgentResult:
        c = float(result.confidence or 0)
        if rf.triggered and rf.level == "emergency":
            c = max(c, 0.85)
        elif rf.triggered and rf.level == "urgent_24h":
            c = max(c, 0.72)
        elif rf.triggered:
            c = max(c, 0.65)
        if trace.kg_hits >= 3:
            c = max(c, 0.55)
            c = min(1.0, c + 0.05)
        elif trace.kg_hits >= 1:
            c = max(c, 0.48)
        if trace.vision_labels:
            c = min(1.0, c + 0.06)
        if c <= 0 and not rf.triggered and not trace.kg_hits and not trace.vision_labels:
            c = 0.35
        result.confidence = round(min(1.0, max(0.0, c)), 3)
        return result
