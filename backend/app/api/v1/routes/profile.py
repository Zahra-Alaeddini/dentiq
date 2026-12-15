"""Patient clinical profile (no insurance fields)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.models import AuditLog, Patient, User

router = APIRouter(prefix="/profile", tags=["profile"])

# Known clinical history flags (must match frontend ProfileForm)
HISTORY_FLAG_KEYS = (
    "diabetes",
    "pregnancy",
    "smoker",
    "hypertension",
    "heart_disease",
    "bleeding_disorder",
    "anticoagulant",
    "bisphosphonate",
    "osteoporosis",
    "asthma",
    "kidney_disease",
    "liver_disease",
    "immunosuppression",
    "chemotherapy_radiation",
    "epilepsy",
    "thyroid",
    "prosthetic_joint",
    "hepatitis",
)


def _extras_paths() -> list[Path]:
    """Try several locations so Docker volume / local /tmp all work."""
    here = Path(__file__).resolve()
    candidates = [
        here.parents[4] / "data" / "profile_extras.json",  # repo root/data
        here.parents[3] / "data" / "profile_extras.json",
        Path("/app/data/profile_extras.json"),
        Path("/app/repo_data/profile_extras.json"),
        Path("/tmp/dental_profile_extras.json"),
    ]
    return candidates


def _load_extras() -> dict:
    for p in _extras_paths():
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
    return {}


def _save_extras(data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    last_err: Exception | None = None
    for p in _extras_paths():
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(payload, encoding="utf-8")
            return
        except Exception as e:
            last_err = e
            continue
    if last_err:
        raise last_err


class ProfileOut(BaseModel):
    birth_year: int | None = None
    gender: str | None = None
    country: str = "IR"
    diabetes: bool = False
    pregnancy: bool = False
    smoker: bool = False
    allergies_note: str | None = None
    meds_note: str | None = None
    history_flags: dict[str, bool] | None = None


class ProfileUpdate(BaseModel):
    birth_year: int | None = Field(default=None, ge=1200, le=2100)
    gender: str | None = None
    country: str | None = None
    diabetes: bool = False
    pregnancy: bool = False
    smoker: bool = False
    allergies_note: str | None = Field(default=None, max_length=500)
    meds_note: str | None = Field(default=None, max_length=500)
    history_flags: dict[str, bool] | None = None


def _normalize_flags(payload: ProfileUpdate) -> dict[str, bool]:
    flags: dict[str, bool] = {k: False for k in HISTORY_FLAG_KEYS}
    if payload.history_flags:
        for k, v in payload.history_flags.items():
            if k in flags:
                flags[k] = bool(v)
    # top-level convenience fields
    flags["diabetes"] = bool(payload.diabetes) or flags.get("diabetes", False)
    flags["pregnancy"] = bool(payload.pregnancy) or flags.get("pregnancy", False)
    flags["smoker"] = bool(payload.smoker) or flags.get("smoker", False)
    return flags


def _to_out(patient: Patient, extras: dict) -> ProfileOut:
    flags = extras.get("history_flags") if isinstance(extras.get("history_flags"), dict) else {}
    # merge top-level
    for k in HISTORY_FLAG_KEYS:
        if k in extras and extras[k]:
            flags[k] = True
    return ProfileOut(
        birth_year=patient.birth_year,
        gender=patient.gender,
        country=patient.country or "IR",
        diabetes=bool(flags.get("diabetes") or extras.get("diabetes")),
        pregnancy=bool(flags.get("pregnancy") or extras.get("pregnancy")),
        smoker=bool(flags.get("smoker") or extras.get("smoker")),
        allergies_note=extras.get("allergies_note"),
        meds_note=extras.get("meds_note"),
        history_flags=flags or None,
    )


@router.get("", response_model=ProfileOut)
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = await db.execute(select(Patient).where(Patient.user_id == current_user.id))
    patient = q.scalar_one_or_none()
    if not patient:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No patient profile")
    extras = _load_extras().get(str(current_user.id), {}) or {}
    return _to_out(patient, extras)


@router.put("", response_model=ProfileOut)
async def update_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = await db.execute(select(Patient).where(Patient.user_id == current_user.id))
    patient = q.scalar_one_or_none()
    if not patient:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No patient profile")
    if payload.birth_year is not None:
        patient.birth_year = payload.birth_year
    if payload.gender is not None:
        patient.gender = payload.gender
    if payload.country is not None:
        patient.country = payload.country

    flags = _normalize_flags(payload)
    extras_all = _load_extras()
    extras_all[str(current_user.id)] = {
        "diabetes": flags.get("diabetes", False),
        "pregnancy": flags.get("pregnancy", False),
        "smoker": flags.get("smoker", False),
        "allergies_note": payload.allergies_note,
        "meds_note": payload.meds_note,
        "history_flags": flags,
        "gender": payload.gender,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_extras(extras_all)
    db.add(
        AuditLog(
            id=uuid.uuid4(),
            actor_user_id=current_user.id,
            action="profile_update",
            entity_type="patient",
            entity_id=patient.id,
            metadata_json=extras_all[str(current_user.id)],
        )
    )
    await db.commit()
    return _to_out(patient, extras_all[str(current_user.id)])
