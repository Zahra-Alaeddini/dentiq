"""
Embedding backend for semantic RAG.

Priority:
  1) Ollama /api/embeddings (OLLAMA_EMBED_MODEL, default nomic-embed-text)
  2) Deterministic hashed n-gram vectors (no extra download; always available)
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Iterable

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_HASH_DIM = 256


def _norm(text: str) -> str:
    t = (text or "").lower()
    t = t.replace("ي", "ی").replace("ك", "ک")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _hash_embed(text: str, dim: int = _HASH_DIM) -> list[float]:
    """Feature-hashed character n-grams — offline semantic-ish baseline."""
    t = _norm(text)
    if not t:
        return [0.0] * dim
    vec = [0.0] * dim
    # char n-grams 3..5 + word tokens
    grams: list[str] = []
    for n in (3, 4, 5):
        if len(t) >= n:
            grams.extend(t[i : i + n] for i in range(len(t) - n + 1))
    grams.extend(re.findall(r"[a-z\u0600-\u06ff]{2,}", t))
    for g in grams:
        h = int(hashlib.md5(g.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if (h // dim) % 2 == 0 else -1.0
        vec[idx] += sign
    # L2 normalize
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


async def _ollama_embed(text: str) -> list[float] | None:
    base = (getattr(settings, "OLLAMA_BASE_URL", None) or "http://host.docker.internal:11434").rstrip("/")
    model = getattr(settings, "OLLAMA_EMBED_MODEL", None) or "nomic-embed-text"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                f"{base}/api/embeddings",
                json={"model": model, "prompt": text[:4000]},
            )
            if r.status_code != 200:
                logger.warning("Ollama embeddings HTTP %s: %s", r.status_code, r.text[:200])
                return None
            data = r.json()
            emb = data.get("embedding")
            if not isinstance(emb, list) or not emb:
                return None
            # normalize
            norm = math.sqrt(sum(float(x) * float(x) for x in emb)) or 1.0
            return [float(x) / norm for x in emb]
    except Exception as exc:
        logger.info("Ollama embeddings unavailable (%s); using hash embed", type(exc).__name__)
        return None


async def embed_text(text: str) -> tuple[list[float], str]:
    """
    Returns (vector, backend_name).
    """
    emb = await _ollama_embed(text)
    if emb:
        return emb, "ollama"
    return _hash_embed(text), "hash"


def embed_text_sync(text: str) -> tuple[list[float], str]:
    """Sync path used at index build time without event loop complexity."""
    return _hash_embed(text), "hash"


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    if len(a) != len(b):
        # pad/truncate
        a = a[:n]
        b = b[:n]
    return sum(a[i] * b[i] for i in range(n))
