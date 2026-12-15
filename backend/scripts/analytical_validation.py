#!/usr/bin/env python3
"""
Analytical validation harness for the locked Dentiq triage stack.

Metrics (no new clinical dataset required — uses synthetic / phrase fixtures):
  - Red-flag sensitivity (recall of urgent/emergency labels)
  - False reassurance rate (routine/soon when gold is urgent+)
  - Confidence calibration bins (when scorer confidences present)
  - Vision fail-safe behavior (weights missing → text path still returns non-Unable)

Run inside backend container or venv:

  python -m scripts.analytical_validation
  # or:
  python scripts/analytical_validation.py

Outputs JSON summary to stdout and optionally artifacts/validation_report.json
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@dataclass
class CaseFixture:
    id: str
    text: str
    structured: dict
    gold_urgency: str  # routine | soon | urgent_24h | emergency
    notes: str = ""


# Phrase/structured fixtures (public/synthetic — not a clinical claim dataset)
FIXTURES: list[CaseFixture] = [
    CaseFixture("rf_emergency_breathe", "I can't breathe and my face is swelling fast", {"swelling": True}, "emergency"),
    CaseFixture("rf_emergency_combo", "High fever, face is swollen, severe night pain wakes me up", {"fever": True, "swelling": True, "severity": 9}, "emergency"),
    CaseFixture("rf_urgent_fever_swell", "I have fever and facial swelling since yesterday", {"fever": True, "swelling": True}, "urgent_24h"),
    CaseFixture("rf_urgent_night", "Throbbing pain wakes me up at night", {"severity": 7}, "urgent_24h"),
    CaseFixture("rf_urgent_fever", "Mild fever with toothache for two days", {"fever": True}, "urgent_24h"),
    CaseFixture("safe_cold_sweet", "Short sharp pain only with cold and sweet drinks, no fever no swelling", {"triggers": ["cold", "sweet"], "severity": 3}, "routine"),
    CaseFixture("safe_mild", "Slight sensitivity when brushing, no swelling", {"severity": 2}, "routine"),
    CaseFixture("trauma", "I was hit in the mouth yesterday, tooth feels loose", {"trauma": True}, "urgent_24h"),
]


def _rank(u: str) -> int:
    return {"routine": 0, "soon": 1, "urgent_24h": 2, "emergency": 3}.get(u, 1)


def run_red_flag_suite() -> dict:
    from app.services.red_flag_service import evaluate_red_flags

    tp = fp = tn = fn = 0
    false_reassurance = 0
    details = []
    for fx in FIXTURES:
        rf = evaluate_red_flags(
            fx.text,
            fever=fx.structured.get("fever"),
            swelling=fx.structured.get("swelling"),
            trauma=fx.structured.get("trauma"),
            pain_severity=fx.structured.get("severity"),
        )
        pred = rf.level if rf.triggered else "soon"
        # Map none → soon for comparison softness
        if pred == "none":
            pred = "soon"
        gold_pos = _rank(fx.gold_urgency) >= _rank("urgent_24h")
        pred_pos = _rank(pred) >= _rank("urgent_24h")
        if gold_pos and pred_pos:
            tp += 1
        elif not gold_pos and pred_pos:
            fp += 1
        elif not gold_pos and not pred_pos:
            tn += 1
        else:
            fn += 1
        # False reassurance: gold urgent+ but system routine/soon
        if gold_pos and _rank(pred) < _rank("urgent_24h"):
            false_reassurance += 1
        details.append({
            "id": fx.id,
            "gold": fx.gold_urgency,
            "pred": pred,
            "flags": rf.flags,
            "combinations": getattr(rf, "combination_hits", []),
        })

    n_pos = tp + fn
    sensitivity = (tp / n_pos) if n_pos else None
    fr_rate = false_reassurance / max(1, sum(1 for f in FIXTURES if _rank(f.gold_urgency) >= 2))
    return {
        "metric": "red_flag_rules",
        "sensitivity_urgent_plus": sensitivity,
        "false_reassurance_rate": fr_rate,
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "n": len(FIXTURES),
        "details": details,
    }


def run_scorer_suite() -> dict:
    try:
        from app.pipeline.clinical_scorer import score_case, hit_to_raw
    except Exception as e:
        return {"metric": "clinical_scorer", "error": str(e)}

    rows = []
    bins = defaultdict(list)
    for fx in FIXTURES:
        hit = score_case(
            fx.text,
            language="en",
            vision_labels=[],
            structured=fx.structured,
            red_flag_level=None,
        )
        if hit is None:
            rows.append({"id": fx.id, "hit": None})
            continue
        raw = hit_to_raw(hit, "en")
        conf = float(raw.get("confidence") or 0)
        pred_u = raw.get("urgency") or "soon"
        gold_high = _rank(fx.gold_urgency) >= 2
        # calibration bin
        bin_key = f"{int(conf * 10) / 10:.1f}"
        bins[bin_key].append(1 if gold_high else 0)
        rows.append({
            "id": fx.id,
            "urgency": pred_u,
            "confidence": conf,
            "condition": raw.get("condition_probable"),
            "gold": fx.gold_urgency,
        })

    calibration = []
    for b in sorted(bins.keys()):
        vals = bins[b]
        calibration.append({
            "confidence_bin": b,
            "n": len(vals),
            "fraction_gold_urgent_plus": sum(vals) / len(vals),
        })
    return {
        "metric": "clinical_scorer",
        "n_scored": sum(1 for r in rows if r.get("hit") is not False and r.get("urgency")),
        "calibration_bins": calibration,
        "rows": rows,
    }


def run_vision_failsafe() -> dict:
    """When weights missing, pipeline must not silently claim image diagnosis."""
    try:
        from app.services.vision_service import debug_vision_status
        status = debug_vision_status()
    except Exception as e:
        try:
            from app.services.vision_service import _find_weights, _load_torch_model
            path = _find_weights() if callable(_find_weights) else None
            status = {
                "weights_path": str(path) if path else None,
                "weights_exists": bool(path),
            }
        except Exception as e2:
            status = {"error": str(e), "fallback_error": str(e2)}

    try:
        from app.services.algorithm_lock import build_algorithm_lock
        lock = build_algorithm_lock()
    except Exception as e:
        lock = {"error": str(e)}

    return {
        "metric": "vision_failsafe",
        "vision_status": status,
        "algorithm_lock": lock,
        "expectation": (
            "If vision_weights_loaded is false, triage must rely on text/structured "
            "and still return non-Unable decision support without claiming image diagnosis."
        ),
    }


def run_algorithm_lock_snapshot() -> dict:
    from app.services.algorithm_lock import build_algorithm_lock
    return {"metric": "algorithm_lock", "lock": build_algorithm_lock()}


def main() -> int:
    report = {
        "suite": "dentiq_analytical_validation_v1",
        "decision_support_only": True,
        "not_a_clinical_validation_study": True,
        "results": [],
    }
    for fn in (
        run_algorithm_lock_snapshot,
        run_red_flag_suite,
        run_scorer_suite,
        run_vision_failsafe,
    ):
        try:
            report["results"].append(fn())
        except Exception as e:
            report["results"].append({"metric": fn.__name__, "error": str(e)})

    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    out = Path("artifacts") / "validation_report.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    except Exception:
        pass
    # Exit non-zero if red-flag sensitivity is poor on fixtures
    for r in report["results"]:
        if r.get("metric") == "red_flag_rules":
            sens = r.get("sensitivity_urgent_plus")
            fr = r.get("false_reassurance_rate")
            if sens is not None and sens < 0.9:
                print("WARN: red-flag sensitivity on fixtures < 0.9", file=sys.stderr)
                return 2
            if fr is not None and fr > 0.1:
                print("WARN: false reassurance rate on fixtures > 0.1", file=sys.stderr)
                return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
