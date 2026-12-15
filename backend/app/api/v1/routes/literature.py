"""On-demand literature agent (Europe PMC + care pathway + paper evidence)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.models.models import User
from app.services.literature_service import (
    evidence_summary,
    extract_keywords,
    search_dental_literature,
    treatment_guidance,
)

router = APIRouter(prefix="/literature", tags=["literature"])


class PaperOut(BaseModel):
    title: str
    year: str | None = None
    journal: str | None = None
    doi: str | None = None
    source_url: str | None = None
    abstract_snippet: str | None = None


class LiteratureSearchResponse(BaseModel):
    query: str
    keywords: list[str]
    papers: list[PaperOut]
    treatment_hint: str
    care_pathway: str = ""
    evidence_note: str = ""
    search_ok: bool = True


@router.get("/search", response_model=LiteratureSearchResponse)
async def literature_search(
    q: str = Query(..., min_length=3, max_length=500),
    lang: str = Query("en"),
    current_user: User = Depends(get_current_user),
):
    lang = (lang or "en").lower()
    if lang not in ("fa", "en", "ar"):
        lang = "en"

    kws = extract_keywords(q)
    hits = await search_dental_literature(q, max_results=5)
    papers = [
        PaperOut(
            title=h.title,
            year=h.year,
            journal=h.journal,
            doi=h.doi,
            source_url=h.source_url,
            abstract_snippet=h.abstract_snippet or None,
        )
        for h in hits
    ]
    care = treatment_guidance(q, lang=lang)
    evidence = evidence_summary(hits, lang=lang)
    # treatment_hint: care pathway + evidence note (papers listed separately in UI)
    hint = f"{care}\n\n{evidence}"

    return LiteratureSearchResponse(
        query=q,
        keywords=kws,
        papers=papers,
        treatment_hint=hint,
        care_pathway=care,
        evidence_note=evidence,
        search_ok=bool(papers),
    )
