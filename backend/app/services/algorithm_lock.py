"""Algorithm lock — versioned, reproducible decision stack for audit / SaMD readiness."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# --- Locked release identifiers (bump on intentional clinical logic change) ---
RULES_VERSION = "rules_v3"
SCORER_VERSION = "scorer_v2"
PIPELINE_VERSION = "triage_pipeline_v4"
VISION_LABEL = "oral_diseases_mobilenet"
KG_LABEL = "dental_kg_v1"

# Intended use (locked language — decision support, not diagnosis)
INTENDED_USE_EN = (
    "Decision-support triage and next-step guidance only. "
    "Not a diagnosis, treatment prescription, or substitute for in-person dental examination."
)
INTENDED_USE_FA = (
    "فقط پشتیبانی تصمیم برای تریاژ و راهنمای اقدام بعدی. "
    "تشخیص پزشکی، نسخه درمان، یا جایگزین معاینه حضوری دندان‌پزشکی نیست."
)

DISCLAIMER_EN = INTENDED_USE_EN
DISCLAIMER_FA = INTENDED_USE_FA


def _file_sha256(path: Path) -> str | None:
    try:
        if not path.is_file():
            return None
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except Exception:
        logger.exception("hash failed for %s", path)
        return None


def _find_vision_weights() -> Path | None:
    candidates = [
        Path("/app/models/oral-diseases/model.pt"),
        Path("models/oral-diseases/model.pt"),
        Path(__file__).resolve().parents[3] / "models" / "oral-diseases" / "model.pt",
        Path(__file__).resolve().parents[2] / "models" / "oral-diseases" / "model.pt",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def _find_kg_paths() -> list[Path]:
    roots = [
        Path("/app/data"),
        Path("/app/repo_data"),
        Path("data"),
        Path(__file__).resolve().parents[3] / "data",
    ]
    found: list[Path] = []
    for root in roots:
        if not root.is_dir():
            continue
        for pattern in ("**/*kg*.json", "**/knowledge*.json", "**/dental*graph*.json"):
            found.extend(root.glob(pattern))
    # unique
    uniq: list[Path] = []
    seen = set()
    for p in found:
        s = str(p.resolve()) if p.exists() else str(p)
        if s not in seen and p.is_file():
            seen.add(s)
            uniq.append(p)
    return uniq[:5]


def vision_weights_hash() -> str | None:
    p = _find_vision_weights()
    if not p:
        return None
    return _file_sha256(p)


def knowledge_graph_hash() -> str | None:
    paths = _find_kg_paths()
    if not paths:
        return None
    h = hashlib.sha256()
    for p in sorted(paths, key=lambda x: str(x)):
        digest = _file_sha256(p)
        if digest:
            h.update(digest.encode("utf-8"))
            h.update(str(p.name).encode("utf-8"))
    return h.hexdigest()[:16]


def build_algorithm_lock(
    *,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Snapshot of the locked decision stack for per-case audit."""
    vw = vision_weights_hash()
    kg = knowledge_graph_hash()
    lock = {
        "rules_version": RULES_VERSION,
        "scorer_version": SCORER_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "vision_label": VISION_LABEL,
        "vision_weights_hash": vw,
        "vision_weights_loaded": bool(vw),
        "kg_label": KG_LABEL,
        "kg_hash": kg,
        "intended_use": INTENDED_USE_EN,
        "decision_support_only": True,
        "diagnosis_claim": False,
        "safety_path": "deterministic_red_flags_plus_scorer",
        "llm_may_lower_urgency": False,
    }
    if extra:
        lock.update(extra)
    # Composite release id for reproducibility
    parts = [
        RULES_VERSION,
        SCORER_VERSION,
        PIPELINE_VERSION,
        vw or "vision_none",
        kg or "kg_none",
    ]
    lock["release_id"] = "+".join(parts)
    return lock


def intended_use_text(lang: str) -> str:
    if (lang or "").startswith("fa"):
        return INTENDED_USE_FA
    return INTENDED_USE_EN


def urgency_rank(level: str | None) -> int:
    order = {"routine": 0, "soon": 1, "urgent_24h": 2, "emergency": 3, "none": -1}
    return order.get(str(level or "soon"), 1)


def floor_urgency(current: str | None, floor: str | None) -> str:
    """Never allow urgency below a deterministic safety floor."""
    if not floor or floor in ("none", ""):
        return current or "soon"
    if urgency_rank(current) < urgency_rank(floor):
        return floor
    return current or floor
