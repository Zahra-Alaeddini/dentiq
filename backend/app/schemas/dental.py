"""
Pydantic schemas for the dental case API.
"""
from typing import Literal
from datetime import datetime

from pydantic import BaseModel, Field

Language = Literal["fa", "en", "ar"]
Urgency = Literal["routine", "soon", "urgent_24h", "emergency"]


class StructuredIntake(BaseModel):
    """Guided questionnaire fields used by competitors (Smyl, OraQ, TeleDent)."""
    pain_region: str | None = Field(default=None, description="e.g. upper-right, lower-left, gums, jaw")
    tooth_hint: str | None = Field(default=None, description="FDI number or free text")
    severity: int | None = Field(default=None, ge=0, le=10)
    duration_days: int | None = Field(default=None, ge=0)
    swelling: bool | None = None
    fever: bool | None = None
    bleeding: bool | None = None
    trauma: bool | None = None
    triggers: list[str] = Field(default_factory=list)  # cold, sweet, chewing, spontaneous


class CaseCreateRequest(BaseModel):
    text_description: str | None = Field(default=None)
    language: Language = "en"
    image_upload_id: str | None = None
    audio_upload_id: str | None = None
    structured: StructuredIntake | None = None
    # Optional client-side photo as data URL (persist to object storage when enabled)
    photo_data_url: str | None = None
    # Multi-angle protocol: front | left | right | occlusal
    photos_data_url: list[str] | None = None


class DentalAnalysisResult(BaseModel):
    condition_probable: str
    icdas_stage_estimate: str
    urgency: Urgency
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_action: str
    differential: list[str] = Field(default_factory=list)
    disclaimer: str
    response_language: Language
    explanation: str | None = None
    pipeline_stages: list[str] | None = None


class CaseResponse(BaseModel):
    case_id: str
    status: str
    result: DentalAnalysisResult | None = None
    created_at: str | None = None
    input_preview: str | None = None


class CaseListItem(BaseModel):
    case_id: str
    status: str
    created_at: str
    urgency: Urgency | None = None
    condition_probable: str | None = None
    input_preview: str | None = None


class CaseListResponse(BaseModel):
    items: list[CaseListItem]


class FollowUpRequest(BaseModel):
    status: Literal["better", "same", "worse"]
    note: str | None = Field(default=None, max_length=500)


class FollowUpResponse(BaseModel):
    ok: bool
    case_id: str
    status: str


class ShareCreateResponse(BaseModel):
    token: str
    url_path: str
    expires_at: str


class ShareViewResponse(BaseModel):
    case_id: str
    created_at: str | None
    result: DentalAnalysisResult | None
    input_preview: str | None = None
    disclaimer: str
    photos: list[str] | None = None
