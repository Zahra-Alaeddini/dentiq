"""Consent, clinics, referrals, admin stats — Sprint 1."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.models import AuditLog, Case, CaseResult, CaseStatus, User, UserRole
from app.services.email_service import send_email

router = APIRouter(tags=["platform"])

_CLINIC_PATHS = [
    Path(__file__).resolve().parents[4] / "data" / "clinics.json",
    Path("/app/data/clinics.json"),
    Path("data/clinics.json"),
]
_REFERRAL_LOG = Path(__file__).resolve().parents[4] / "data" / "referrals.jsonl"
if not _REFERRAL_LOG.parent.exists():
    _REFERRAL_LOG = Path("/tmp/dental_referrals.jsonl")


_FALLBACK_CLINICS = json.loads(r"""[{"id": "clinic-raya-tehran", "name_en": "Raya Dental Clinic", "name_fa": "کلینیک دندانپزشکی رایا", "area": "Valiasr", "city": "Tehran", "phone": "+98 21 8820 3045", "whatsapp": "", "email": "", "address_en": "No. 62, Esfandiar Blvd, Valiasr St, Tehran", "address_fa": "تهران، خیابان ولیعصر، بلوار اسفندیار، پلاک ۶۲", "hours_en": "Confirm by phone", "hours_fa": "هماهنگی تلفنی", "accepts_urgent": true, "maps_url": "https://www.google.com/maps/search/?api=1&query=Raya+Dental+Clinic+Tehran+Esfandiar"}, {"id": "clinic-modern-tehran", "name_en": "Modern Dental Clinic", "name_fa": "کلینیک دندانپزشکی مدرن", "area": "Narmak", "city": "Tehran", "phone": "+98 21 7791 1111", "whatsapp": "", "email": "", "address_en": "Aghaei St, below Nabovat Sq, Narmak, Tehran", "address_fa": "تهران، نارمک، پایین‌تر از میدان نبوت، خیابان آقایی", "hours_en": "Also +98 21 7790 8080", "hours_fa": "خط دیگر: ۰۲۱-۷۷۹۰۸۰۸۰", "accepts_urgent": true, "maps_url": "https://www.google.com/maps/search/?api=1&query=Modern+Dental+Clinic+Narmak+Tehran"}, {"id": "clinic-atiyeh-isfahan", "name_en": "Atiyeh Iranian Dental Clinic", "name_fa": "کلینیک دندانپزشکی آتیه ایرانیان", "area": "5 Azar", "city": "Isfahan", "phone": "+98 31 3436 6663", "whatsapp": "", "email": "", "address_en": "5 Azar St, opposite alley 25, Isfahan", "address_fa": "اصفهان، خیابان پنج آذر، روبه‌روی فرعی ۲۵", "hours_en": "Confirm by phone", "hours_fa": "هماهنگی تلفنی", "accepts_urgent": true, "maps_url": "https://www.google.com/maps/search/?api=1&query=Atiyeh+Iranian+Dental+Clinic+Isfahan"}, {"id": "clinic-azadegan-isfahan", "name_en": "Azadegan Dental Clinic", "name_fa": "کلینیک دندانپزشکی آزادگان", "area": "Mardavij", "city": "Isfahan", "phone": "+98 31 3670 0796", "whatsapp": "", "email": "", "address_en": "Freiburg St, corner of alley 12, Mardavij, Isfahan", "address_fa": "اصفهان، مرداویج، خیابان فرایبورگ، نبش کوچه دوازدهم", "hours_en": "Also +98 31 3670 0791", "hours_fa": "خط دیگر: ۰۳۱-۳۶۷۰۰۷۹۱", "accepts_urgent": true, "maps_url": "https://www.google.com/maps/search/?api=1&query=Azadegan+Dental+Clinic+Mardavij+Isfahan"}, {"id": "clinic-soroush-isfahan", "name_en": "Soroush Dental Clinic", "name_fa": "کلینیک دندانپزشکی سروش", "area": "Soroush", "city": "Isfahan", "phone": "+98 31 3228 5822", "whatsapp": "", "email": "", "address_en": "Soroush St, next to electricity office, Isfahan", "address_fa": "اصفهان، خیابان سروش، حدفاصل آل‌خجند و حکیم شفایی، جنب اداره برق", "hours_en": "Also +98 31 3229 8102", "hours_fa": "خطوط دیگر: ۰۳۱-۳۲۲۹۸۱۰۲", "accepts_urgent": true, "maps_url": "https://www.google.com/maps/search/?api=1&query=Soroush+Dental+Clinic+Isfahan"}, {"id": "clinic-sheikhsadoogh-isfahan", "name_en": "Sheikh Sadoogh Dental Clinic", "name_fa": "کلینیک دندانپزشکی شیخ صدوق", "area": "Sheikh Sadoogh", "city": "Isfahan", "phone": "+98 31 3660 0700", "whatsapp": "", "email": "", "address_en": "Sheikh Sadoogh North, alley 41, Isfahan", "address_fa": "اصفهان، شیخ صدوق شمالی، بین مفید و نیکبخت، کوچه ۴۱", "hours_en": "Confirm by phone", "hours_fa": "هماهنگی تلفنی", "accepts_urgent": true, "maps_url": "https://www.google.com/maps/search/?api=1&query=Sheikh+Sadoogh+Dental+Clinic+Isfahan"}]""")



def _normalize_clinic_city(c: dict) -> dict:
    """Force city field to Tehran or Isfahan when detectable."""
    out = dict(c)
    blob = " ".join(
        str(out.get(k) or "")
        for k in ("city", "area", "name_en", "name_fa", "address_en", "address_fa", "id")
    ).lower()
    if any(x in blob for x in ("isfahan", "esfahan", "esfehan", "اصفهان")):
        out["city"] = "Isfahan"
    elif any(x in blob for x in ("tehran", "teheran", "تهران")):
        out["city"] = "Tehran"
    elif any(x in blob for x in ("atiyeh", "azadegan", "soroush", "sheikh", "sadoogh", "mardavij", "مرداویج")):
        out["city"] = "Isfahan"
    return out


def _load_clinics() -> list[dict]:
    """Load clinics and always ensure Tehran + Isfahan entries exist."""
    loaded: list[dict] = []
    for p in _CLINIC_PATHS:
        try:
            if p.is_file():
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, list) and data:
                    loaded = [_normalize_clinic_city(x) for x in data]
                    break
        except Exception:
            continue
    if not loaded:
        loaded = [_normalize_clinic_city(x) for x in _FALLBACK_CLINICS]

    cities = {(c.get("city") or "") for c in loaded}
    if "Isfahan" not in cities:
        for fb in _FALLBACK_CLINICS:
            n = _normalize_clinic_city(fb)
            if n.get("city") == "Isfahan":
                loaded.append(n)
    if "Tehran" not in cities:
        for fb in _FALLBACK_CLINICS:
            n = _normalize_clinic_city(fb)
            if n.get("city") == "Tehran":
                loaded.append(n)
    return loaded



class ConsentIn(BaseModel):
    consent_type: str = "ai_analysis_v1"
    granted: bool = True


class ConsentStatusOut(BaseModel):
    granted: bool
    consent_type: str
    granted_at: str | None = None


class ReferralIn(BaseModel):
    clinic_id: str
    case_id: str | None = None
    patient_note: str | None = Field(default=None, max_length=500)
    preferred_contact: str | None = None  # phone | whatsapp | call_back


class AdminStatsOut(BaseModel):
    users: int
    cases: int
    completed_cases: int
    by_urgency: dict[str, int]
    referrals_logged: int


@router.get("/clinics")
async def list_clinics():
    """Public list of partner clinics (editable via data/clinics.json)."""
    return {"clinics": _load_clinics()}


@router.get("/consent/status", response_model=ConsentStatusOut)
async def consent_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = await db.execute(
        select(AuditLog)
        .where(
            AuditLog.actor_user_id == current_user.id,
            AuditLog.action == "consent_granted",
        )
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    )
    row = q.scalar_one_or_none()
    if not row:
        return ConsentStatusOut(granted=False, consent_type="ai_analysis_v1")
    meta = row.metadata_json or {}
    return ConsentStatusOut(
        granted=True,
        consent_type=str(meta.get("consent_type") or "ai_analysis_v1"),
        granted_at=row.created_at.isoformat() if row.created_at else None,
    )


@router.post("/consent", response_model=ConsentStatusOut)
async def grant_consent(
    payload: ConsentIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not payload.granted:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Consent must be granted to continue")
    log = AuditLog(
        id=uuid.uuid4(),
        actor_user_id=current_user.id,
        action="consent_granted",
        entity_type="user",
        entity_id=current_user.id,
        metadata_json={
            "consent_type": payload.consent_type,
            "at": datetime.now(timezone.utc).isoformat(),
        },
    )
    db.add(log)
    await db.commit()
    return ConsentStatusOut(
        granted=True,
        consent_type=payload.consent_type,
        granted_at=datetime.now(timezone.utc).isoformat(),
    )


def _case_report_text(
    *,
    patient_email: str,
    patient_name: str | None,
    clinic_name: str,
    case_id: str | None,
    patient_note: str | None,
    condition: str | None,
    action: str | None,
    urgency: str | None,
    explanation: str | None,
    lang: str = "en",
) -> str:
    """Structured case brief for clinic staff (email / WhatsApp)."""
    headers = {
        "en": (
            "New patient referral from Dentiq",
            "Patient",
            "Case ID",
            "Probable condition",
            "Urgency",
            "Recommended action",
            "Explanation",
            "Patient note",
            "Please contact the patient to schedule care. This is decision-support only, not a diagnosis.",
        ),
        "fa": (
            "ارجاع بیمار جدید از Dentiq",
            "بیمار",
            "شناسه پرونده",
            "تشخیص محتمل",
            "فوریت",
            "اقدام پیشنهادی",
            "توضیح",
            "یادداشت بیمار",
            "لطفاً برای هماهنگی نوبت با بیمار تماس بگیرید. این فقط پشتیبانی تصمیم است، نه تشخیص قطعی.",
        ),
        "ar": (
            "إحالة مريض جديد من Dentiq",
            "المريض",
            "رقم الحالة",
            "التشخيص المحتمل",
            "الاستعجال",
            "الإجراء الموصى به",
            "الشرح",
            "ملاحظة المريض",
            "يرجى التواصل مع المريض لجدولة الرعاية. هذا لدعم القرار فقط وليس تشخيصاً.",
        ),
    }
    h = headers.get(lang, headers["en"])
    lines = [
        h[0],
        f"{h[1]}: {patient_name or patient_email} <{patient_email}>",
        f"{h[2]}: {case_id or '—'}",
        f"Clinic: {clinic_name}",
        f"{h[3]}: {condition or '—'}",
        f"{h[4]}: {urgency or '—'}",
        f"{h[5]}: {action or '—'}",
    ]
    if explanation:
        lines.append(f"{h[6]}: {explanation[:800]}")
    if patient_note:
        lines.append(f"{h[7]}: {patient_note}")
    lines.append(h[8])
    return "\n".join(lines)


def _whatsapp_link(phone: str | None, text: str) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not digits:
        return None
    from urllib.parse import quote
    return f"https://wa.me/{digits}?text={quote(text[:1500])}"


@router.post("/referrals", status_code=status.HTTP_201_CREATED)
async def create_referral(
    payload: ReferralIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Log referral, email clinic (if configured), return WhatsApp deep-link with case report."""
    clinics = {c["id"]: c for c in _load_clinics()}
    clinic = clinics.get(payload.clinic_id)
    if not clinic:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Clinic not found")

    condition = action = urgency = explanation = None
    if payload.case_id:
        try:
            cid = uuid.UUID(payload.case_id)
            row = await db.execute(select(CaseResult).where(CaseResult.case_id == cid))
            cr = row.scalar_one_or_none()
            if cr:
                condition = cr.condition_probable
                action = cr.recommended_action
                urgency = str(cr.urgency) if cr.urgency is not None else None
                raw = cr.raw_model_output or {}
                if isinstance(raw, dict):
                    explanation = raw.get("explanation")
        except Exception:
            pass

    lang = getattr(current_user, "preferred_language", None) or "en"
    report = _case_report_text(
        patient_email=current_user.email,
        patient_name=getattr(current_user, "full_name", None),
        clinic_name=str(clinic.get("name_en") or clinic.get("id")),
        case_id=payload.case_id,
        patient_note=payload.patient_note,
        condition=condition,
        action=action,
        urgency=urgency,
        explanation=explanation,
        lang=lang if lang in ("en", "fa", "ar") else "en",
    )

    # Notify clinic by email (clinic.email or operator inbox)
    clinic_email = clinic.get("email") or getattr(settings, "REFERRAL_NOTIFY_EMAIL", None) or settings.EMAIL_FROM
    email_ok = False
    try:
        email_ok = bool(
            send_email(
                str(clinic_email),
                f"[Dentiq Referral] {clinic.get('name_en')} — {condition or 'case'}",
                f"<pre style='font-family:sans-serif;white-space:pre-wrap'>{report}</pre>",
            )
        )
    except Exception:
        email_ok = False

    # Also copy patient
    try:
        send_email(
            current_user.email,
            "Your Dentiq clinic referral was sent",
            f"<p>Your case was referred to <strong>{clinic.get('name_en')}</strong>.</p>"
            f"<pre style='white-space:pre-wrap'>{report}</pre>",
        )
    except Exception:
        pass

    wa = _whatsapp_link(clinic.get("whatsapp") or clinic.get("phone"), report)

    record = {
        "id": str(uuid.uuid4()),
        "user_id": str(current_user.id),
        "user_email": current_user.email,
        "clinic_id": payload.clinic_id,
        "clinic_name": clinic.get("name_en"),
        "case_id": payload.case_id,
        "patient_note": payload.patient_note,
        "preferred_contact": payload.preferred_contact,
        "condition": condition,
        "urgency": urgency,
        "email_notified": email_ok,
        "clinic_email": clinic_email,
        "whatsapp_url": wa,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _REFERRAL_LOG.parent.mkdir(parents=True, exist_ok=True)
        with _REFERRAL_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass

    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_user_id=current_user.id,
            action="clinic_referral",
            entity_type="clinic",
            metadata_json=record,
        )
    )
    await db.commit()
    return {
        "ok": True,
        "referral": record,
        "clinic": clinic,
        "email_notified": email_ok,
        "whatsapp_url": wa,
        "message_preview": report[:500],
    }


def _is_admin(user: User) -> bool:
    if user.role in (UserRole.platform_admin, UserRole.clinic_admin):
        return True
    admin_emails = getattr(settings, "ADMIN_EMAILS", None) or []
    if isinstance(admin_emails, str):
        admin_emails = [e.strip() for e in admin_emails.split(",") if e.strip()]
    return user.email.lower() in {e.lower() for e in admin_emails}


@router.get("/admin/stats", response_model=AdminStatsOut)
async def admin_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not _is_admin(current_user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")

    users = (await db.execute(select(func.count()).select_from(User))).scalar() or 0
    cases = (await db.execute(select(func.count()).select_from(Case))).scalar() or 0
    completed = (
        await db.execute(select(func.count()).select_from(Case).where(Case.status == CaseStatus.completed))
    ).scalar() or 0

    by_urgency: dict[str, int] = {
        "routine": 0,
        "soon": 0,
        "urgent_24h": 0,
        "emergency": 0,
    }
    rows = await db.execute(
        select(CaseResult.urgency, func.count()).group_by(CaseResult.urgency)
    )
    for urg, cnt in rows.all():
        key = urg.value if hasattr(urg, "value") else str(urg)
        by_urgency[key] = int(cnt)

    ref_count = 0
    try:
        if _REFERRAL_LOG.is_file():
            ref_count = sum(1 for _ in _REFERRAL_LOG.open("r", encoding="utf-8"))
    except OSError:
        pass

    return AdminStatsOut(
        users=int(users),
        cases=int(cases),
        completed_cases=int(completed),
        by_urgency=by_urgency,
        referrals_logged=ref_count,
    )


@router.get("/admin/referrals")
async def admin_referrals(current_user: User = Depends(get_current_user)):
    if not _is_admin(current_user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    items = []
    try:
        if _REFERRAL_LOG.is_file():
            for line in _REFERRAL_LOG.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    items.append(json.loads(line))
    except OSError:
        pass
    items.reverse()
    return {"referrals": items[:100]}



class PartnerWaitlistIn(BaseModel):
    email: str
    clinic_name: str
    city: str = "Muscat"


_WAITLIST = Path(__file__).resolve().parents[4] / "data" / "partner_waitlist.jsonl"
if not _WAITLIST.parent.exists():
    _WAITLIST = Path("/tmp/dental_partner_waitlist.jsonl")


@router.post("/partners/waitlist", status_code=status.HTTP_201_CREATED)
async def partner_waitlist(payload: PartnerWaitlistIn):
    """Public clinic partner interest form — Silicon Valley growth loop."""
    if "@" not in payload.email or len(payload.clinic_name.strip()) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid payload")
    row = {
        "email": payload.email.strip().lower(),
        "clinic_name": payload.clinic_name.strip(),
        "city": payload.city.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _WAITLIST.parent.mkdir(parents=True, exist_ok=True)
        with _WAITLIST.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return {"ok": True, "message": "You're on the list."}
