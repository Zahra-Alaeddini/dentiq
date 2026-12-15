"""Quick offline check: KG loads and retrieval returns chunks for sample queries."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.dental.knowledge_base import get_kg_stats, retrieve_relevant_chunks

print("KG stats:", get_kg_stats())
for q in [
    "cold sensitivity dark spot molar no swelling",
    "face swollen fever throbbing pain",
    "bleeding gums when brushing",
]:
    chunks = retrieve_relevant_chunks(q, top_k=3)
    print("\nQ:", q)
    for c in chunks:
        print(" -", c.get("source"), ":", c.get("content", "")[:120], "...")
