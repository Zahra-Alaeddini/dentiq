import re
import logging
import uuid
from datetime import datetime, timedelta

from fastapi import Request, APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentInput
from app.services.red_flag_service import evaluate_red_flags
from app.agents.registry import get_agent
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.models import Agent as AgentModel
from app.models.models import AuditLog, Case, CaseInput, CaseResult, InputKind, Patient, User
from app.schemas.dental import (
    CaseResponse, DentalAnalysisResult, CaseCreateRequest, CaseListResponse, CaseListItem,
    FollowUpRequest, FollowUpResponse, ShareCreateResponse, ShareViewResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/dental", tags=["dental"])


def _to_fa_digits(value) -> str:
    s = str(value)
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def _display_birth_year(year, fa: bool) -> str:
    """Show Shamsi if FA and stored year looks Gregorian (converted on save)."""
    if year is None:
        return ""
    try:
        y = int(year)
    except Exception:
        return str(year)
    if fa and y >= 1900:
        # reverse of form save: shamsi + 621 → gregorian
        y = y - 621
    return _to_fa_digits(y) if fa else str(y)


_PROFILE_FLAG_FA = {
    "diabetes": "دیابت",
    "pregnancy": "بارداری",
    "smoker": "مصرف دخانیات",
    "hypertension": "فشار خون بالا",
    "heart_disease": "بیماری قلبی / دریچه‌ای",
    "bleeding_disorder": "اختلال انعقاد / خونریزی",
    "anticoagulant": "مصرف رقیق‌کننده خون",
    "bisphosphonate": "بیس‌فسفونات (پوکی استخوان)",
    "osteoporosis": "پوکی استخوان",
    "asthma": "آسم / بیماری تنفسی",
    "kidney_disease": "بیماری کلیه",
    "liver_disease": "بیماری کبد",
    "immunosuppression": "ضعف ایمنی / پیوند",
    "chemotherapy_radiation": "شیمی‌درمانی یا پرتودرمانی (سر و گردن)",
    "epilepsy": "صرع",
    "thyroid": "بیماری تیروئید",
    "prosthetic_joint": "مفصل مصنوعی / پروتز",
    "hepatitis": "هپاتیت (B یا C)",
}
_PROFILE_FLAG_EN = {
    "diabetes": "diabetes",
    "pregnancy": "pregnancy",
    "smoker": "tobacco use",
    "hypertension": "high blood pressure",
    "heart_disease": "heart / valve disease",
    "bleeding_disorder": "bleeding disorder",
    "anticoagulant": "blood thinners",
    "bisphosphonate": "bisphosphonates",
    "osteoporosis": "osteoporosis",
    "asthma": "asthma / respiratory disease",
    "kidney_disease": "kidney disease",
    "liver_disease": "liver disease",
    "immunosuppression": "immunosuppression / transplant",
    "chemotherapy_radiation": "chemo or head/neck radiation",
    "epilepsy": "epilepsy",
    "thyroid": "thyroid disease",
    "prosthetic_joint": "prosthetic joint",
    "hepatitis": "hepatitis B or C",
}



async def _get_owned_case(db: AsyncSession, case_id: uuid.UUID, user: User):
    """Return (case, patient) if the case belongs to the current user."""
    patient_result = await db.execute(select(Patient).where(Patient.user_id == user.id))
    patient = patient_result.scalar_one_or_none()
    if patient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient profile not found")
    case_result = await db.execute(select(Case).where(Case.id == case_id))
    case = case_result.scalar_one_or_none()
    if case is None or case.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    return case, patient


def _collect_photos(payload: CaseCreateRequest) -> list[str]:
    """Deduped data-URL photos from single + multi-angle fields."""
    photos = list(payload.photos_data_url or [])
    if payload.photo_data_url:
        photos = [payload.photo_data_url] + photos
    seen: set[str] = set()
    out: list[str] = []
    for p in photos:
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return out

def _compose_intake_text(payload: CaseCreateRequest) -> str:
    """Merge free text + structured questionnaire into one agent input (FA/EN)."""
    fa = (getattr(payload, "language", None) or "en") == "fa"
    parts: list[str] = []
    if payload.text_description and payload.text_description.strip():
        parts.append(payload.text_description.strip())
    s = payload.structured
    if s:
        if s.pain_region:
            _region_map = {
                "front": "جلو", "back": "عقب", "left": "چپ", "right": "راست",
                "upper": "بالا", "lower": "پایین", "upper-right": "بالا-راست",
                "upper-left": "بالا-چپ", "lower-right": "پایین-راست", "lower-left": "پایین-چپ",
            }
            _pr = str(s.pain_region)
            if fa:
                _pr = _region_map.get(_pr.lower(), _region_map.get(_pr, _pr))
            parts.append(f"محل درد: {_pr}" if fa else f"Pain region: {s.pain_region}")
        if s.tooth_hint:
            parts.append(f"دندان/ناحیه: {s.tooth_hint}" if fa else f"Tooth/area: {s.tooth_hint}")
        if s.severity is not None:
            parts.append(
                f"شدت درد (۰–۱۰): {_to_fa_digits(s.severity)}" if fa else f"Pain severity (0-10): {s.severity}"
            )
        if s.duration_days is not None:
            parts.append(
                f"مدت (روز): {_to_fa_digits(s.duration_days)}" if fa else f"Duration (days): {s.duration_days}"
            )
        flags = []
        if s.swelling:
            flags.append("تورم" if fa else "swelling")
        if s.fever:
            flags.append("تب" if fa else "fever")
        if s.bleeding:
            flags.append("خونریزی" if fa else "bleeding")
        if s.trauma:
            flags.append("ضربهٔ اخیر" if fa else "recent trauma")
        if flags:
            parts.append(
                ("علائم همراه: " if fa else "Associated signs: ")
                + (", ".join(flags) if not fa else "، ".join(flags))
            )
        if s.triggers:
            tr_map = {
                "cold": "سرما",
                "sweet": "شیرینی",
                "chewing": "جویدن",
                "spontaneous": "خودبه‌خودی",
                "hot": "گرما",
            }
            tr = list(s.triggers or [])
            if fa:
                tr = [tr_map.get(str(x).lower(), str(x)) for x in tr]
            parts.append(
                ("محرک‌ها: " if fa else "Triggers: ")
                + (( "، ".join(str(x) for x in tr)) if fa else ", ".join(str(x) for x in tr))
            )
    photos = list(payload.photos_data_url or [])
    if payload.photo_data_url:
        photos = [payload.photo_data_url] + photos
    seen: set[str] = set()
    photos_unique: list[str] = []
    for p in photos:
        if p and p not in seen:
            seen.add(p)
            photos_unique.append(p)
    if photos_unique:
        parts.append(
            f"[بیمار {_to_fa_digits(len(photos_unique))} عکس بالینی برای تریاژ تصویری پیوست کرده است]"
            if fa
            else f"[Patient attached {len(photos_unique)} clinical photo(s) for visual triage]"
        )
    return "\n".join(parts).strip()
def _localize_preview_text(text: str | None, lang: str) -> str | None:
    """Translate common English intake labels/values to FA for share/history."""
    if not text:
        return None
    if not (lang or "").startswith("fa"):
        return text
    s = str(text)
    pairs = [
        ("Pain region:", "محل درد:"),
        ("Tooth/area:", "دندان/ناحیه:"),
        ("Pain severity (0-10):", "شدت درد (۰–۱۰):"),
        ("Duration (days):", "مدت (روز):"),
        ("Associated signs:", "علائم همراه:"),
        ("Triggers:", "محرک‌ها:"),
        ("Patient background:", "سوابق بیمار:"),
        ("Patient description:", "شرح بیمار:"),
        ("clinical photo(s) for visual triage]", "عکس بالینی برای تریاژ تصویری]"),
        ("[Patient attached", "[بیمار پیوست کرده"),
        ("recent trauma", "ضربهٔ اخیر"),
        ("upper-right", "بالا-راست"),
        ("upper-left", "بالا-چپ"),
        ("lower-right", "پایین-راست"),
        ("lower-left", "پایین-چپ"),
        ("upper right", "بالا راست"),
        ("upper left", "بالا چپ"),
        ("lower right", "پایین راست"),
        ("lower left", "پایین چپ"),
        ("birth_year:", "سال تولد:"),
        ("gender:", "جنسیت:"),
        ("male", "مرد"),
        ("female", "زن"),
        ("other", "سایر"),
        (", swelling", "، تورم"),
        (", fever", "، تب"),
        (", bleeding", "، خونریزی"),
        ("swelling", "تورم"),
        ("fever", "تب"),
        ("bleeding", "خونریزی"),
        ("cold", "سرما"),
        ("sweet", "شیرینی"),
        ("chewing", "جویدن"),
        ("spontaneous", "خودبه‌خودی"),
        ("pressure", "فشار"),
        ("hot", "گرما"),
        ("front", "جلو"),
        ("back", "عقب"),
        ("left", "چپ"),
        ("right", "راست"),
        ("upper", "بالا"),
        ("lower", "پایین"),
    ]
    for en, fa in pairs:
        s = re.sub(re.escape(en), fa, s, flags=re.IGNORECASE)
    # Convert remaining Western digits to Persian
    s = _to_fa_digits(s)
    # If birth year looks Gregorian after label, convert to Shamsi for FA display
    def _rev_year(m):
        try:
            y = int(m.group(1))
            if y >= 1900:
                y = y - 621
            return m.group(0).split(":")[0] + ": " + _to_fa_digits(y)
        except Exception:
            return m.group(0)
    s = re.sub(r"(سال تولد:\s*)(\d{4})", lambda m: m.group(1) + _to_fa_digits(int(m.group(2)) - 621 if int(m.group(2)) >= 1900 else int(m.group(2))), s)
    s = re.sub(r"(birth_year:\s*)(\d{4})", lambda m: "سال تولد: " + _to_fa_digits(int(m.group(2)) - 621 if int(m.group(2)) >= 1900 else int(m.group(2))), s)
    return s




async def _get_or_404_agent():
    agent = get_agent("dental")
    if agent is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Dental agent is not registered")
    return agent


@router.post("/cases", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
async def create_dental_case(
    payload: CaseCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Phase 2 endpoint: accepts a text description (image/audio ids accepted
    in the schema already, wired up once Phase 3/4 land), runs the Dental
    Agent, and persists both the input and the structured result.
    """
    composed = _compose_intake_text(payload)
    if not composed and not payload.image_upload_id and not payload.audio_upload_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "At least one of text/image/audio/structured is required")

    patient_result = await db.execute(select(Patient).where(Patient.user_id == current_user.id))
    patient = patient_result.scalar_one_or_none()
    if patient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient profile not found for this user")

    agent = await _get_or_404_agent()
    agent_row_result = await db.execute(select(AgentModel).where(AgentModel.specialty_key == "dental"))
    agent_row = agent_row_result.scalar_one_or_none()
    if agent_row is None:
        # Should self-heal via the app startup hook (see app/main.py), but
        # guard here too in case this runs before that hook completes.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Dental agent is initializing, please retry shortly")

    # --- Run the agent BEFORE opening any DB writes. DentalAgent.analyze()
    # never raises (it always returns a safe fallback on failure — see
    # agents/dental/agent.py), so this call is safe to await directly. ---

    # Clinical profile context (FA/EN, Shamsi birth display, full history flags)
    try:
        from app.api.v1.routes.profile import _load_extras
        pe = _load_extras().get(str(current_user.id), {}) or {}
        fa_lang = (getattr(payload, "language", None) or "en") == "fa"
        bits: list[str] = []
        by = getattr(patient, "birth_year", None)
        if by is not None:
            bits.append(
                f"سال تولد: {_display_birth_year(by, True)}"
                if fa_lang
                else f"birth_year: {by}"
            )
        gender = getattr(patient, "gender", None) or pe.get("gender")
        if gender:
            g = str(gender).lower()
            if fa_lang:
                g_fa = {"male": "مرد", "female": "زن", "m": "مرد", "f": "زن"}.get(g, str(gender))
                bits.append(f"جنسیت: {g_fa}")
            else:
                bits.append(f"gender: {gender}")
        flag_labels: list[str] = []
        flag_map = _PROFILE_FLAG_FA if fa_lang else _PROFILE_FLAG_EN
        hx = pe.get("history_flags") if isinstance(pe.get("history_flags"), dict) else {}
        for key, lab in flag_map.items():
            on = bool(pe.get(key)) or bool(hx.get(key))
            if key in ("diabetes", "pregnancy", "smoker"):
                on = on or bool(getattr(patient, key, False))
            if on:
                flag_labels.append(lab)
        if flag_labels:
            bits.append(
                ("سوابق پزشکی: " + "، ".join(flag_labels))
                if fa_lang
                else ("medical history: " + ", ".join(flag_labels))
            )
        for note_key, lab_fa, lab_en in (
            ("allergies_note", "آلرژی", "allergies"),
            ("meds_note", "داروها", "medications"),
        ):
            note = pe.get(note_key) or getattr(patient, note_key, None)
            if note:
                bits.append(f"{lab_fa}: {note}" if fa_lang else f"{lab_en}: {note}")
        if bits:
            if fa_lang:
                composed = (composed or "") + "\n" + "سوابق بیمار: " + "؛ ".join(bits)
            else:
                composed = (composed or "") + "\n" + "Patient background: " + "; ".join(bits)
    except Exception:
        logger.exception("profile context skip")

    photos_unique = _collect_photos(payload)
    s = payload.structured
    rf = evaluate_red_flags(
        composed or payload.text_description or "",
        fever=s.fever if s else None,
        swelling=s.swelling if s else None,
        trauma=s.trauma if s else None,
    )
    meta = {}
    if len(photos_unique) > 1:
        meta["extra_photos"] = photos_unique[1:6]
    if rf.triggered:
        meta["red_flags"] = {"level": rf.level, "flags": rf.flags, "forced_action": rf.forced_action}
    agent_input = AgentInput(
        language=payload.language,
        text=composed or payload.text_description,
        image_data_url=photos_unique[0] if photos_unique else None,
        metadata=meta,
    )
    result = await agent.analyze(agent_input)

    # Route-level scorer if agent still weak
    try:
        from app.pipeline.clinical_scorer import score_case, hit_to_raw
        _cond = str(result.condition_probable or "")
        _weak_c = (not _cond.strip()) or any(
            w in _cond.lower()
            for w in (
                "unable to determine",
                "علائم دندانی نیاز",
                "تریاژ بدون الگوی",
                "require clinical",
            )
        )
        if _weak_c or float(result.confidence or 0) < 0.55:
            _vision = []
            if isinstance(result.raw, dict):
                _vision = list(result.raw.get("vision_labels") or [])
            st = {}
            if payload.structured:
                st = payload.structured.model_dump() if hasattr(payload.structured, "model_dump") else {}
            hit = score_case(
                text=composed or (payload.text_description or ""),
                structured=st,
                vision_labels=_vision,
                language=("fa" if (getattr(payload, "language", None) or "").startswith("fa") else "en"),
            )
            if hit is not None:
                raw = hit_to_raw(hit, language=("fa" if (getattr(payload, "language", None) or "").startswith("fa") else "en"))
                result.condition_probable = raw.get("condition_probable") or result.condition_probable
                result.stage_estimate = raw.get("icdas_stage_estimate") or result.stage_estimate
                result.urgency = raw.get("urgency") or result.urgency
                result.confidence = max(float(result.confidence or 0), float(raw.get("confidence") or 0))
                result.recommended_action = raw.get("recommended_action") or result.recommended_action
                result.differential = raw.get("differential") or result.differential
                result.response_language = raw.get("response_language") or result.response_language
                if not isinstance(result.raw, dict):
                    result.raw = {}
                result.raw["_route_scorer"] = True
                result.raw["explanation"] = raw.get("explanation") or result.raw.get("explanation")
    except Exception:
        logger.exception("route scorer skip")


    # Localize recommended_action if still English while FA requested
    try:
        lang = (getattr(payload, "language", None) or result.response_language or "en")
        if str(lang).startswith("fa"):
            result.response_language = "fa"
            act = str(result.recommended_action or "")
            en_markers = (
                "Contact a dentist",
                "Please book",
                "See a dentist",
                "within 24 hours",
                "urgent dental",
            )
            if any(m in act for m in en_markers) or not act.strip():
                urg = str(result.urgency or "")
                if urg == "emergency":
                    result.recommended_action = (
                        "همین حالا به اورژانس دندان‌پزشکی یا پزشکی مراجعه کنید. "
                        "اگر تنفس یا بلع سخت است به بخش اورژانس بروید."
                    )
                elif urg == "urgent_24h":
                    result.recommended_action = (
                        "ظرف ۲۴ ساعت با دندان‌پزشک یا خدمات اورژانس دندان‌پزشکی تماس بگیرید."
                    )
                elif urg == "soon":
                    result.recommended_action = (
                        "طی چند روز آینده برای معاینه دندان‌پزشکی نوبت بگیرید."
                    )
                else:
                    result.recommended_action = (
                        "طی ۱ تا ۲ هفته برای معاینه معمولی دندان‌پزشکی نوبت بگیرید."
                    )
            # Stage empty / English-ish
            st = str(result.stage_estimate or "")
            if (not st.strip()) or st.lower() in ("unknown", "n/a", "none"):
                result.stage_estimate = "نیاز به ارزیابی بالینی"
    except Exception:
        logger.exception("fa action localize skip")


    # Force urgency from red flags — safety net over probabilistic LLM
    if rf.triggered:
        if rf.level == "emergency":
            result.urgency = "emergency"
            if rf.forced_action:
                result.recommended_action = rf.forced_action
            result.confidence = max(float(result.confidence or 0), 0.85)
        elif rf.level == "urgent_24h" and result.urgency in ("routine", "soon"):
            result.urgency = "urgent_24h"
            if rf.forced_action:
                result.recommended_action = rf.forced_action

    try:
        case = Case(id=uuid.uuid4(), patient_id=patient.id, agent_id=agent_row.id, input_language=payload.language)
        db.add(case)
        await db.flush()

        if composed:
            db.add(CaseInput(id=uuid.uuid4(), case_id=case.id, kind=InputKind.text, text_content=composed))

        case_result = CaseResult(
            id=uuid.uuid4(),
            case_id=case.id,
            condition_probable=result.condition_probable,
            stage_estimate=result.stage_estimate,
            urgency=result.urgency,
            confidence=result.confidence,
            recommended_action=result.recommended_action,
            differential=result.differential,
            raw_model_output=result.raw,
            response_language=result.response_language,
        )
        db.add(case_result)

        case.status = "under_review" if result.confidence < 0.5 or result.urgency in ("urgent_24h", "emergency") else "completed"

        db.add(AuditLog(
            id=uuid.uuid4(),
            actor_user_id=current_user.id,
            action="case.create",
            entity_type="case",
            entity_id=case.id,
        ))

        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Failed to persist dental case for user %s", current_user.id)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Your analysis was generated but could not be saved. Please try again.",
        )

    return CaseResponse(
        case_id=str(case.id),
        status=case.status,
        result=DentalAnalysisResult(
            condition_probable=result.condition_probable,
            icdas_stage_estimate=result.stage_estimate,
            urgency=result.urgency,
            confidence=result.confidence,
            recommended_action=result.recommended_action,
            differential=result.differential,
            disclaimer=result.disclaimer,
            response_language=result.response_language,
            explanation=(result.raw or {}).get("explanation") if isinstance(result.raw, dict) else None,
            pipeline_stages=((result.raw or {}).get("pipeline") or {}).get("stages") if isinstance(result.raw, dict) else None,
        ),
    )


@router.get("/cases/{case_id}", response_model=CaseResponse)
async def get_dental_case(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return one case + stored analysis for history «view result»."""
    try:
        cid = uuid.UUID(str(case_id))
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid case id")

    case, _patient = await _get_owned_case(db, cid, current_user)

    result_row = await db.execute(
        select(CaseResult)
        .where(CaseResult.case_id == case.id)
        .order_by(CaseResult.created_at.desc())
        .limit(1)
    )
    result = result_row.scalar_one_or_none()

    analysis = None
    if result is not None:
        urgency = str(getattr(result.urgency, "value", result.urgency) or "soon")
        if urgency not in ("routine", "soon", "urgent_24h", "emergency"):
            urgency = "soon"
        lang = str(getattr(result.response_language, "value", result.response_language) or "en")
        if lang not in ("fa", "en", "ar"):
            lang = "en"
        raw = result.raw_model_output if isinstance(result.raw_model_output, dict) else {}
        explanation = None
        if isinstance(raw, dict):
            explanation = raw.get("explanation")
            if not explanation and isinstance(raw.get("clinical_scorer"), dict):
                explanation = (raw.get("clinical_scorer") or {}).get("explanation")
        diffs = result.differential or []
        if not isinstance(diffs, list):
            diffs = [str(diffs)]
        try:
            conf = float(result.confidence or 0)
        except (TypeError, ValueError):
            conf = 0.0
        conf = max(0.0, min(1.0, conf))
        stage = result.stage_estimate
        if stage is None or str(stage).lower() in ("none", "null"):
            stage = ""
        disclaimer = {
            "fa": "این تحلیل جایگزین معاینه حضوری دندان‌پزشک نیست.",
            "en": "This analysis does not replace an in-person dental examination.",
            "ar": "هذا التحليل لا يغني عن الفحص الحضوري لدى طبيب الأسنان.",
        }.get(lang, "This analysis does not replace an in-person dental examination.")
        if isinstance(raw, dict) and raw.get("disclaimer"):
            disclaimer = str(raw.get("disclaimer"))
        analysis = DentalAnalysisResult(
            condition_probable=str(result.condition_probable or ("علائم دندانی" if lang == "fa" else "Dental findings")),
            icdas_stage_estimate=str(stage),
            urgency=urgency,  # type: ignore[arg-type]
            confidence=conf,
            recommended_action=str(
                result.recommended_action
                or (
                    "لطفاً معاینه حضوری بگیرید."
                    if lang == "fa"
                    else "Please book an in-person examination."
                )
            ),
            differential=[str(x) for x in diffs],
            disclaimer=disclaimer,
            response_language=lang,  # type: ignore[arg-type]
            explanation=str(explanation) if explanation else None,
            pipeline_stages=(raw.get("pipeline") or {}).get("stages")
            if isinstance(raw.get("pipeline"), dict)
            else None,
        )

    created = None
    try:
        created = case.created_at.isoformat() if getattr(case, "created_at", None) else None
    except Exception:
        created = None

    return CaseResponse(
        case_id=str(case.id),
        status=str(getattr(case.status, "value", case.status) or "completed"),
        result=analysis,
        created_at=created,
    )




@router.delete("/cases/{case_id}")
async def delete_dental_case(
    case_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        cid = uuid.UUID(str(case_id))
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid case id")
    case, _patient = await _get_owned_case(db, cid, current_user)
    # delete results then case
    await db.execute(CaseResult.__table__.delete().where(CaseResult.case_id == case.id))
    try:
        await db.execute(CaseInput.__table__.delete().where(CaseInput.case_id == case.id))
    except Exception:
        pass
    await db.delete(case)
    await db.commit()
    return {"ok": True, "case_id": str(cid)}


@router.get("/cases", response_model=CaseListResponse)
async def list_dental_cases(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    limit: int = 20,
):
    """Patient case history — parity with TeleDent / MouthWatch case lists."""
    patient_result = await db.execute(select(Patient).where(Patient.user_id == current_user.id))
    patient = patient_result.scalar_one_or_none()
    if patient is None:
        return CaseListResponse(items=[])

    cases_result = await db.execute(
        select(Case)
        .where(Case.patient_id == patient.id)
        .order_by(Case.created_at.desc())
        .limit(min(limit, 50))
    )
    cases = cases_result.scalars().all()
    items: list[CaseListItem] = []
    for case in cases:
        result_row = await db.execute(select(CaseResult).where(CaseResult.case_id == case.id))
        result = result_row.scalar_one_or_none()
        input_row = await db.execute(
            select(CaseInput).where(CaseInput.case_id == case.id).limit(1)
        )
        cin = input_row.scalar_one_or_none()
        preview = (cin.text_content or "")[:120] if cin else None
        items.append(
            CaseListItem(
                case_id=str(case.id),
                status=str(case.status.value if hasattr(case.status, "value") else case.status),
                created_at=case.created_at.isoformat() if case.created_at else "",
                urgency=result.urgency.value if result and hasattr(result.urgency, "value") else (result.urgency if result else None),
                condition_probable=result.condition_probable if result else None,
                input_preview=preview,
            )
        )
    return CaseListResponse(items=items)




# ----- Sprint 2: follow-up + secure share -----

import hashlib
import secrets


def _share_token() -> str:
    return secrets.token_urlsafe(24)


@router.post("/cases/{case_id}/follow-up", response_model=FollowUpResponse)
async def submit_follow_up(
    case_id: uuid.UUID,
    payload: FollowUpRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case, _ = await _get_owned_case(db, case_id, current_user)
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_user_id=current_user.id,
            action="case_follow_up",
            entity_type="case",
            entity_id=case.id,
            metadata_json={
                "status": payload.status,
                "note": payload.note,
                "at": datetime.utcnow().isoformat() + "Z",
            },
        )
    )
    await db.commit()
    return FollowUpResponse(ok=True, case_id=str(case.id), status=payload.status)


@router.post("/cases/{case_id}/share", response_model=ShareCreateResponse)
async def create_share_link(
    case_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a 7-day read-only clinician share link."""
    try:
        cid = uuid.UUID(str(case_id))
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid case id")
    case, _ = await _get_owned_case(db, cid, current_user)
    token = secrets.token_urlsafe(24)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    photos: list[str] = []
    try:
        body = await request.json()
        if isinstance(body, dict):
            raw_photos = body.get("photos") or body.get("images") or []
            if isinstance(raw_photos, list):
                for p in raw_photos[:4]:
                    if isinstance(p, str) and p.startswith("data:image") and len(p) < 2_500_000:
                        photos.append(p)
    except Exception:
        photos = []
    expires = datetime.utcnow() + timedelta(days=7)
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_user_id=current_user.id,
            action="case_share_token",
            entity_type="case",
            entity_id=case.id,
            metadata_json={
                "token_hash": token_hash,
                "token": token,
                "token_prefix": token[:8],
                "expires_at": expires.isoformat() + "Z",
                "case_id": str(case.id),
                "photos": photos,
            },
        )
    )
    await db.commit()
    return ShareCreateResponse(
        token=token,
        url_path=f"/share/{token}",
        expires_at=expires.isoformat() + "Z",
    )


@router.get("/share/{token}", response_model=ShareViewResponse)
async def view_shared_case(token: str, db: AsyncSession = Depends(get_db)):
    """Public read-only clinician view — no auth required."""
    token = (token or "").strip()
    # Next.js may pass encoded token; keep as-is after strip
    if len(token) < 16:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invalid link")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    q = await db.execute(
        select(AuditLog)
        .where(AuditLog.action == "case_share_token")
        .order_by(AuditLog.created_at.desc())
        .limit(500)
    )
    rows = list(q.scalars().all())
    match = None
    for row in rows:
        meta = row.metadata_json or {}
        if not isinstance(meta, dict):
            continue
        if meta.get("token_hash") == token_hash or meta.get("token") == token:
            match = row
            break
    if match is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found or expired")

    meta = match.metadata_json or {}
    exp = meta.get("expires_at")
    if exp:
        try:
            exp_dt = datetime.fromisoformat(str(exp).replace("Z", ""))
            if datetime.utcnow() > exp_dt:
                raise HTTPException(status.HTTP_410_GONE, "Link expired")
        except HTTPException:
            raise
        except Exception:
            pass

    case_id = match.entity_id
    if case_id is None and meta.get("case_id"):
        try:
            case_id = uuid.UUID(str(meta["case_id"]))
        except Exception:
            case_id = None
    if not case_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case missing")

    case_q = await db.execute(select(Case).where(Case.id == case_id))
    case = case_q.scalar_one_or_none()
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case missing")

    res_q = await db.execute(
        select(CaseResult)
        .where(CaseResult.case_id == case.id)
        .order_by(CaseResult.created_at.desc())
        .limit(1)
    )
    result_row = res_q.scalar_one_or_none()

    preview = None
    try:
        in_q = await db.execute(
            select(CaseInput)
            .where(CaseInput.case_id == case.id)
            .order_by(CaseInput.created_at.desc())
            .limit(1)
        )
        inp = in_q.scalar_one_or_none()
        if inp is not None and getattr(inp, "text_content", None):
            preview = str(inp.text_content)[:400]
    except Exception:
        preview = None

    result = None
    if result_row is not None:
        urgency = str(getattr(result_row.urgency, "value", result_row.urgency) or "soon")
        if urgency not in ("routine", "soon", "urgent_24h", "emergency"):
            urgency = "soon"
        lang = str(
            getattr(result_row.response_language, "value", result_row.response_language) or "en"
        )
        if lang not in ("fa", "en", "ar"):
            lang = "en"
        raw = result_row.raw_model_output if isinstance(result_row.raw_model_output, dict) else {}
        explanation = raw.get("explanation") if isinstance(raw, dict) else None
        diffs = result_row.differential or []
        if not isinstance(diffs, list):
            diffs = [str(diffs)]
        try:
            conf = float(result_row.confidence or 0)
        except (TypeError, ValueError):
            conf = 0.0
        conf = max(0.0, min(1.0, conf))
        stage = result_row.stage_estimate or ""
        if str(stage).lower() in ("unknown", "none", "null"):
            stage = ""
        disclaimer = {
            "fa": "این خلاصه فقط برای مرور دندان‌پزشک است و جایگزین معاینه و تشخیص حضوری نیست.",
            "en": "Shared triage summary for licensed clinician review only. Not a diagnosis.",
        }.get(lang, "Shared triage summary for licensed clinician review only. Not a diagnosis.")
        if isinstance(raw, dict) and raw.get("disclaimer"):
            disclaimer = str(raw.get("disclaimer"))
        try:
            result = DentalAnalysisResult(
                condition_probable=str(result_row.condition_probable or ""),
                icdas_stage_estimate=str(stage),
                urgency=urgency,  # type: ignore[arg-type]
                confidence=conf,
                recommended_action=str(result_row.recommended_action or ""),
                differential=[str(x) for x in diffs],
                disclaimer=disclaimer,
                response_language=lang,  # type: ignore[arg-type]
                explanation=str(explanation) if explanation else None,
            )
        except Exception:
            # last-resort minimal payload so link never 500s on schema quirks
            result = DentalAnalysisResult(
                condition_probable=str(result_row.condition_probable or "See notes"),
                icdas_stage_estimate="",
                urgency="soon",  # type: ignore[arg-type]
                confidence=conf,
                recommended_action=str(result_row.recommended_action or "In-person dental review"),
                differential=[],
                disclaimer=disclaimer,
                response_language="en",  # type: ignore[arg-type]
                explanation=None,
            )

    created = None
    try:
        created = case.created_at.isoformat() if getattr(case, "created_at", None) else None
    except Exception:
        created = None

    share_lang = "en"
    if result is not None:
        share_lang = str(getattr(result, "response_language", None) or "en")
    elif result_row is not None:
        share_lang = str(
            getattr(result_row.response_language, "value", result_row.response_language) or "en"
        )
    preview = _localize_preview_text(preview, share_lang)

    # Enrich clinician preview with full saved health profile
    try:
        patient_row = None
        if getattr(case, "patient_id", None):
            pq = await db.execute(select(Patient).where(Patient.id == case.patient_id))
            patient_row = pq.scalar_one_or_none()
        if patient_row is not None:
            from app.api.v1.routes.profile import _load_extras
            uid = str(getattr(patient_row, "user_id", "") or "")
            pe = (_load_extras().get(uid, {}) or {}) if uid else {}
            fa_lang = bool(share_lang and str(share_lang).startswith("fa"))
            bits = []
            by = getattr(patient_row, "birth_year", None)
            if by is not None:
                bits.append(
                    ("سال تولد: " + _display_birth_year(by, True))
                    if fa_lang
                    else ("birth_year: " + str(by))
                )
            gender = getattr(patient_row, "gender", None) or pe.get("gender")
            if gender:
                g = str(gender).lower()
                if fa_lang:
                    g_fa = {"male": "مرد", "female": "زن", "m": "مرد", "f": "زن"}.get(g, str(gender))
                    bits.append("جنسیت: " + g_fa)
                else:
                    bits.append("gender: " + str(gender))
            flag_labels = []
            flag_map = _PROFILE_FLAG_FA if fa_lang else _PROFILE_FLAG_EN
            hx = pe.get("history_flags") if isinstance(pe.get("history_flags"), dict) else {}
            for key, lab in flag_map.items():
                on = bool(pe.get(key)) or bool(hx.get(key))
                if key in ("diabetes", "pregnancy", "smoker"):
                    on = on or bool(getattr(patient_row, key, False))
                if on:
                    flag_labels.append(lab)
            if flag_labels:
                bits.append(
                    ("سوابق پزشکی: " + "، ".join(flag_labels))
                    if fa_lang
                    else ("medical history: " + ", ".join(flag_labels))
                )
            for note_key, lab_fa, lab_en in (
                ("allergies_note", "آلرژی", "allergies"),
                ("meds_note", "داروها", "medications"),
            ):
                note = pe.get(note_key)
                if note:
                    bits.append((lab_fa + ": " + str(note)) if fa_lang else (lab_en + ": " + str(note)))
            if bits:
                block = (
                    ("سوابق بیمار: " + "؛ ".join(bits))
                    if fa_lang
                    else ("Patient background: " + "; ".join(bits))
                )
                prev = preview or ""
                if "سوابق بیمار:" in prev or "Patient background:" in prev:
                    prev = re.sub(
                        r"(سوابق بیمار:|Patient background:).*",
                        block,
                        prev,
                        count=1,
                    )
                else:
                    prev = (prev.rstrip() + "\n" + block).strip()
                preview = prev
    except Exception:
        logger.exception("share profile enrich skip")

    share_photos: list[str] = []
    try:
        raw_ph = (match.metadata_json or {}).get("photos") or []
        if isinstance(raw_ph, list):
            share_photos = [str(x) for x in raw_ph if isinstance(x, str)][:4]
    except Exception:
        share_photos = []

    return ShareViewResponse(
        case_id=str(case.id),
        created_at=created,
        result=result,
        input_preview=preview,
        photos=share_photos or None,
        disclaimer=(
            result.disclaimer
            if result is not None
            else {
                "fa": "این خلاصه فقط برای مرور دندان‌پزشک است و جایگزین معاینه و تشخیص حضوری نیست.",
                "en": "Shared triage summary for licensed clinician review only. Not a diagnosis.",
            }.get(
                str(getattr(result_row, "response_language", None) or "en")
                if result_row is not None
                else "en",
                "Shared triage summary for licensed clinician review only. Not a diagnosis.",
            )
        ),
    )


