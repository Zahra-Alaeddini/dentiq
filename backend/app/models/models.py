"""
SQLAlchemy ORM models. These mirror database/schema.sql — kept as plain,
explicit models (no magic) so a new engineer can read them top to bottom.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import ARRAY, JSON, Boolean, DateTime, Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class UserRole(str, enum.Enum):
    patient = "patient"
    clinician = "clinician"
    clinic_admin = "clinic_admin"
    platform_admin = "platform_admin"


class Lang(str, enum.Enum):
    fa = "fa"
    en = "en"
    ar = "ar"


class CaseStatus(str, enum.Enum):
    draft = "draft"
    processing = "processing"
    completed = "completed"
    failed = "failed"
    under_review = "under_review"
    reviewed = "reviewed"


class Urgency(str, enum.Enum):
    routine = "routine"
    soon = "soon"
    urgent_24h = "urgent_24h"
    emergency = "emergency"


class InputKind(str, enum.Enum):
    text = "text"
    image = "image"
    audio = "audio"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), default=UserRole.patient)
    preferred_language: Mapped[Lang] = mapped_column(Enum(Lang, name="preferred_lang"), default=Lang.en)
    full_name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    birth_year: Mapped[int | None]
    gender: Mapped[str | None] = mapped_column(String(16))
    country: Mapped[str] = mapped_column(String(64), default="OM")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    cases: Mapped[list["Case"]] = relationship(back_populates="patient")


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[uuid.UUID] = uuid_pk()
    specialty_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    display_name_en: Mapped[str] = mapped_column(String(128), nullable=False)
    display_name_fa: Mapped[str | None] = mapped_column(String(128))
    display_name_ar: Mapped[str | None] = mapped_column(String(128))
    supported_inputs: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[str] = mapped_column(String(32), default="0.1.0")


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[uuid.UUID] = uuid_pk()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"))
    status: Mapped[CaseStatus] = mapped_column(Enum(CaseStatus, name="case_status"), default=CaseStatus.draft)
    input_language: Mapped[Lang] = mapped_column(Enum(Lang, name="preferred_lang"), default=Lang.en)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    patient: Mapped["Patient"] = relationship(back_populates="cases")
    inputs: Mapped[list["CaseInput"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    results: Mapped[list["CaseResult"]] = relationship(back_populates="case", cascade="all, delete-orphan")


class CaseInput(Base):
    __tablename__ = "case_inputs"

    id: Mapped[uuid.UUID] = uuid_pk()
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    kind: Mapped[InputKind] = mapped_column(Enum(InputKind, name="input_kind"))
    text_content: Mapped[str | None] = mapped_column(Text)
    storage_path: Mapped[str | None] = mapped_column(String(512))
    mime_type: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    case: Mapped["Case"] = relationship(back_populates="inputs")


class CaseResult(Base):
    __tablename__ = "case_results"

    id: Mapped[uuid.UUID] = uuid_pk()
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    condition_probable: Mapped[str | None] = mapped_column(String(255))
    stage_estimate: Mapped[str | None] = mapped_column(String(255))
    urgency: Mapped[Urgency] = mapped_column(Enum(Urgency, name="urgency_level"), default=Urgency.routine)
    confidence: Mapped[float | None] = mapped_column(Numeric(4, 3))
    recommended_action: Mapped[str | None] = mapped_column(Text)
    differential: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    raw_model_output: Mapped[dict | None] = mapped_column(JSON)
    response_language: Mapped[Lang] = mapped_column(Enum(Lang, name="preferred_lang"), default=Lang.en)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    case: Mapped["Case"] = relationship(back_populates="results")


class Reminder(Base):
    __tablename__ = "reminders"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.id", ondelete="SET NULL"))
    channel: Mapped[str] = mapped_column(String(16), default="email")
    template_key: Mapped[str] = mapped_column(String(64))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = uuid_pk()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(128))
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
