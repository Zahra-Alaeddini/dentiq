"""
Dental knowledge base for RAG grounding.

Loads:
  1) data/knowledge/dental_knowledge_graph.json  (structured KG)
  2) Inline fallback chunks if the file is missing

Retrieval is keyword + graph-neighbour expansion (keyword retrieval; swap for embeddings when scaling).
Replace with pgvector similarity in production.
"""
from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

# Resolve path relative to repo: backend/app/agents/dental → ../../../../data/knowledge
_KG_CANDIDATES = [
    # Docker: backend mounted at /app → data lives at /app/data/...
    Path(__file__).resolve().parents[3] / "data" / "knowledge" / "dental_knowledge_graph.json",
    Path("/app/data/knowledge/dental_knowledge_graph.json"),
    Path("data/knowledge/dental_knowledge_graph.json"),
    # Monorepo root when running outside Docker
    Path(__file__).resolve().parents[4] / "data" / "knowledge" / "dental_knowledge_graph.json",
]

# Fallback if KG file missing (keeps agent bootable)
_FALLBACK_CHUNKS: list[dict] = [
    {
        "source": "ICDAS staging framework",
        "lang": "en",
        "content": (
            "ICDAS 0 sound; 1 first enamel change after drying; 2 distinct enamel change; "
            "3 localized enamel breakdown; 4 dentin shadow; 5 distinct cavity with dentin; "
            "6 extensive cavity with dentin."
        ),
    },
    {
        "source": "Infection triage",
        "lang": "en",
        "content": (
            "Facial swelling, severe throbbing pain, fever, difficulty swallowing or breathing "
            "with a tooth problem → urgent_24h or emergency, not routine."
        ),
    },
]


@lru_cache(maxsize=1)
def _load_kg() -> dict | None:
    for p in _KG_CANDIDATES:
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                logger.info("Loaded dental KG from %s (%s nodes)", p, len(data.get("nodes", [])))
                return data
            except Exception:
                logger.exception("Failed to parse KG at %s", p)
    logger.warning("Dental KG file not found; using fallback chunks only")
    return None


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-zA-Z\u0600-\u06FF\u0750-\u077F]{3,}", (text or "").lower()))


def _node_text(n: dict) -> str:
    props = n.get("props") or {}
    return f"{n.get('label', '')} {json.dumps(props, ensure_ascii=False)}"


def kg_to_chunks(kg: dict) -> list[dict]:
    """Flatten graph into retrievable text chunks for the LLM context."""
    nodes = {n["id"]: n for n in kg.get("nodes", [])}
    chunks: list[dict] = []

    # Condition-centric chunks with symptoms + urgency + action
    by_src: dict[str, list] = {}
    for e in kg.get("edges", []):
        by_src.setdefault(e["source"], []).append(e)

    for nid, node in nodes.items():
        if node.get("type") != "Condition":
            continue
        lines = [f"Condition: {node.get('label')}"]
        if node.get("props", {}).get("icdas"):
            lines.append(f"Related ICDAS codes: {node['props']['icdas']}")
        for e in by_src.get(nid, []):
            tgt = nodes.get(e["target"], {})
            rel = e["relation"]
            if rel == "presents_with":
                lines.append(f"Common symptom/sign: {tgt.get('label')}")
            elif rel == "default_urgency":
                lines.append(f"Typical urgency: {tgt.get('label')} ({tgt.get('props', {}).get('code')})")
            elif rel == "recommends":
                lines.append(f"Recommended action: {tgt.get('label')}")
            elif rel == "differential_of":
                lines.append(f"Differential consideration: {tgt.get('label')}")
            elif rel == "staged_as":
                lines.append(f"Staging: {tgt.get('label')}")
            elif rel == "recommends_tx":
                lines.append(f"Treatment consideration: {tgt.get('label')}")
            elif rel == "increases_risk_of":
                lines.append(f"Risk linkage: {tgt.get('label')}")
            elif rel == "affects":
                lines.append(f"Anatomical region: {tgt.get('label')}")
        chunks.append({
            "source": f"KG:{nid}",
            "lang": "en",
            "content": " | ".join(lines),
            "node_id": nid,
        })

    # Urgency / red-flag chunks
    for e in kg.get("edges", []):
        if e["relation"] == "escalates_to":
            src = nodes.get(e["source"], {})
            tgt = nodes.get(e["target"], {})
            chunks.append({
                "source": f"KG:escalation:{e['source']}",
                "lang": "en",
                "content": (
                    f"Red flag: {src.get('label')} escalates urgency toward "
                    f"{tgt.get('label')} ({tgt.get('props', {}).get('code')})."
                ),
                "node_id": e["source"],
            })

    # ICDAS reference chunk
    icdas_lines = [
        _node_text(n) for n in nodes.values() if n.get("type") == "Stage"
    ]
    if icdas_lines:
        chunks.append({
            "source": "KG:ICDAS",
            "lang": "en",
            "content": "ICDAS reference: " + " || ".join(icdas_lines),
            "node_id": "icdas",
        })

    # Guidelines, literature anchors, regional context
    for n in nodes.values():
        if n.get("type") in ("Guideline", "LiteratureAnchor", "ContextFact"):
            chunks.append({
                "source": f"KG:{n['id']}",
                "lang": "en",
                "content": f"{n.get('type')}: {n.get('label')}",
                "node_id": n["id"],
            })

    return chunks


def retrieve_relevant_chunks(query_text: str, top_k: int = 5) -> list[dict]:
    """
    Retrieve top_k knowledge snippets for the patient query.
    """
    kg = _load_kg()
    if kg:
        chunks = kg_to_chunks(kg)
    else:
        chunks = list(_FALLBACK_CHUNKS)

    q_tokens = _tokenize(query_text)
    if not q_tokens:
        return chunks[:top_k]

    scored: list[tuple[int, dict]] = []
    for ch in chunks:
        c_tokens = _tokenize(ch.get("content", ""))
        overlap = len(q_tokens & c_tokens)
        # Boost infection keywords
        content_l = ch.get("content", "").lower()
        if any(w in query_text.lower() for w in ("swell", "fever", "throb", "abscess", "ورم", "تب")):
            if "abscess" in content_l or "urgent" in content_l or "infection" in content_l or "swelling" in content_l:
                overlap += 3
        scored.append((overlap, ch))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = [c for s, c in scored if s > 0][:top_k]
    if not top:
        top = [c for _, c in scored[:top_k]]
    return top


def get_kg_stats() -> dict:
    kg = _load_kg()
    if not kg:
        return {"loaded": False}
    return {
        "loaded": True,
        "nodes": len(kg.get("nodes", [])),
        "edges": len(kg.get("edges", [])),
        "version": (kg.get("meta") or {}).get("version"),
    }
