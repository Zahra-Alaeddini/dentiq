"""
In-process hybrid RAG index: BM25-lite + dense vectors (+ optional pgvector persist).

Indexing runs once (lru cache) from the dental knowledge graph.
"""
from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.pipeline.embeddings import cosine, embed_text, embed_text_sync

logger = logging.getLogger(__name__)

_KG_CANDIDATES = [
    Path(__file__).resolve().parents[2] / "data" / "knowledge" / "dental_knowledge_graph.json",
    Path(__file__).resolve().parents[3] / "data" / "knowledge" / "dental_knowledge_graph.json",
    Path("/app/data/knowledge/dental_knowledge_graph.json"),
    Path("data/knowledge/dental_knowledge_graph.json"),
]

_SYN_GROUPS: list[set[str]] = [
    {"abscess", "infection", "آبسه", "عفونت", "چرک"},
    {"swelling", "swollen", "تورم", "ورم"},
    {"fever", "تب"},
    {"throb", "throbbing", "ضربان", "تپش"},
    {"night", "nocturnal", "شب", "شبانه"},
    {"caries", "cavity", "پوسیدگی", "سوراخ"},
    {"sensitive", "sensitivity", "حساس", "حساسیت"},
    {"cold", "سرد"},
    {"sweet", "شیرین"},
    {"gingivitis", "gum", "لثه", "ژنژیویت"},
    {"bleeding", "خونریزی"},
    {"trauma", "ضربه", "شکستگی"},
    {"ulcer", "آفت", "زخم"},
    {"pulpitis", "پالپیت", "پالپ"},
]


def _norm(text: str) -> str:
    t = (text or "").lower().replace("ي", "ی").replace("ك", "ک")
    return re.sub(r"[\u200c\u200b]", " ", t)


def _tokenize(text: str) -> list[str]:
    t = _norm(text)
    return re.findall(r"[a-z]{3,}", t) + re.findall(r"[\u0600-\u06ff]{2,}", t)


def _expand(tokens: list[str]) -> set[str]:
    s = set(tokens)
    out = set(s)
    for tok in s:
        for g in _SYN_GROUPS:
            if tok in g or any(tok.startswith(x) or x.startswith(tok) for x in g if len(x) >= 3):
                out |= g
    return out


def _load_kg() -> dict | None:
    for p in _KG_CANDIDATES:
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                logger.exception("KG parse failed: %s", p)
    return None


def _chunks_from_kg(kg: dict | None) -> list[dict]:
    chunks: list[dict] = []
    if not kg:
        chunks.append(
            {
                "id": "fallback-infection",
                "source": "fallback",
                "content": "Facial swelling, fever, throbbing tooth pain → urgent infection pathway.",
                "tags": ["abscess", "fever", "swelling"],
            }
        )
        return chunks
    nodes = {n["id"]: n for n in kg.get("nodes", []) if isinstance(n, dict) and n.get("id")}
    for n in nodes.values():
        props = n.get("props") or {}
        content = f"{n.get('type')}: {n.get('label')}. {json.dumps(props, ensure_ascii=False)}"
        chunks.append(
            {
                "id": str(n["id"]),
                "source": f"KG:{n['id']}",
                "content": content,
                "node_id": n["id"],
                "node_type": n.get("type"),
                "tags": [],
            }
        )
    for e in kg.get("edges", []) or []:
        if not isinstance(e, dict):
            continue
        s, t = nodes.get(e.get("source") or ""), nodes.get(e.get("target") or "")
        if not s or not t:
            continue
        chunks.append(
            {
                "id": f"edge-{e.get('source')}-{e.get('target')}",
                "source": f"KG-edge:{e.get('source')}->{e.get('target')}",
                "content": f"Relation: {s.get('label')} → {t.get('label')} ({e.get('rel') or e.get('type')})",
                "node_id": e.get("source"),
                "node_type": "Edge",
                "tags": [],
            }
        )
    return chunks


@lru_cache(maxsize=1)
def build_index() -> list[dict]:
    """Lexical + dense index in memory."""
    kg = _load_kg()
    chunks = _chunks_from_kg(kg)
    N = max(1, len(chunks))
    df: Counter[str] = Counter()
    prepared: list[dict] = []
    for ch in chunks:
        tokens = _tokenize(ch["content"] + " " + " ".join(ch.get("tags") or []))
        tf = Counter(tokens)
        for tok in tf:
            df[tok] += 1
        vec, backend = embed_text_sync(ch["content"])
        prepared.append(
            {
                **ch,
                "_tf": dict(tf),
                "_tokens": set(tokens),
                "_len": max(1, len(tokens)),
                "_vec": vec,
                "_backend": backend,
            }
        )
    for ch in prepared:
        ch["_idf"] = {tok: math.log((N + 1) / (df[tok] + 0.5)) + 1.0 for tok in ch["_tf"]}
    logger.info("RAG index ready: %s chunks (embed=%s)", len(prepared), prepared[0].get("_backend") if prepared else None)
    return prepared


def _bm25(query_tokens: set[str], ch: dict, avgdl: float, k1: float = 1.2, b: float = 0.75) -> float:
    score = 0.0
    dl = ch["_len"]
    for tok in query_tokens:
        tf = ch["_tf"].get(tok, 0)
        if not tf:
            continue
        idf = ch["_idf"].get(tok, 1.0)
        score += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / max(avgdl, 1.0)))
    return score


def _mmr(scored: list[tuple[float, dict]], top_k: int, lam: float = 0.7) -> list[dict]:
    selected: list[dict] = []
    selected_toks: list[set[str]] = []
    pool = scored[:]
    while pool and len(selected) < top_k:
        best_i, best_v = -1, -1e9
        for i, (rel, ch) in enumerate(pool):
            toks = ch.get("_tokens") or set()
            if not selected_toks:
                div = 0.0
            else:
                div = max((len(toks & st) / (len(toks | st) or 1) for st in selected_toks), default=0.0)
            val = lam * rel - (1 - lam) * div
            if val > best_v:
                best_v, best_i = val, i
        _, ch = pool.pop(best_i)
        selected.append(ch)
        selected_toks.append(ch.get("_tokens") or set())
    return selected


async def hybrid_retrieve(
    query: str,
    top_k: int = 8,
    vision_labels: list[str] | None = None,
    alpha: float | None = None,
) -> list[dict]:
    """
    Hybrid score = alpha * dense_cosine + (1-alpha) * normalized_bm25
    """
    if alpha is None:
        try:
            from app.core.config import settings
            alpha = float(getattr(settings, "RAG_DENSE_WEIGHT", 0.55) or 0.55)
        except Exception:
            alpha = 0.55
    index = build_index()
    if not index:
        return []

    q = query or ""
    if vision_labels:
        q = q + " " + " ".join(map(str, vision_labels))

    q_tokens = _expand(_tokenize(q))
    q_vec, q_backend = await embed_text(q)

    avgdl = sum(ch["_len"] for ch in index) / len(index)
    bm25_raw: list[float] = []
    dense_raw: list[float] = []
    for ch in index:
        bm25_raw.append(_bm25(q_tokens, ch, avgdl) if q_tokens else 0.0)
        dense_raw.append(cosine(q_vec, ch["_vec"]))

    def norm(vals: list[float]) -> list[float]:
        mx = max(vals) if vals else 0.0
        mn = min(vals) if vals else 0.0
        if mx - mn < 1e-9:
            return [0.0 for _ in vals]
        return [(v - mn) / (mx - mn) for v in vals]

    bm25_n = norm(bm25_raw)
    dense_n = norm(dense_raw)

    scored: list[tuple[float, dict]] = []
    for i, ch in enumerate(index):
        hybrid = alpha * dense_n[i] + (1 - alpha) * bm25_n[i]
        # infection lexical boost
        if q_tokens & {"fever", "تب", "swelling", "تورم", "abscess", "آبسه"}:
            if any(w in _norm(ch["content"]) for w in ("infection", "abscess", "swelling", "fever", "عفونت", "آبسه")):
                hybrid += 0.15
        if hybrid <= 0 and bm25_raw[i] <= 0 and dense_raw[i] < 0.05:
            continue
        ch2 = dict(ch)
        ch2["_score"] = hybrid
        ch2["_bm25"] = bm25_raw[i]
        ch2["_dense"] = dense_raw[i]
        ch2["_q_backend"] = q_backend
        scored.append((hybrid, ch2))

    scored.sort(key=lambda x: x[0], reverse=True)
    selected = _mmr(scored, top_k=top_k)

    out = []
    for ch in selected:
        out.append(
            {
                "source": ch.get("source"),
                "content": ch.get("content"),
                "node_id": ch.get("node_id"),
                "node_type": ch.get("node_type"),
                "tags": ch.get("tags") or [],
                "score": round(float(ch.get("_score") or 0), 4),
                "bm25": round(float(ch.get("_bm25") or 0), 4),
                "dense": round(float(ch.get("_dense") or 0), 4),
                "embed_backend": ch.get("_q_backend"),
            }
        )
    return out
