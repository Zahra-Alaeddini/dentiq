"""
Vision analysis for dental photos.

Modes:
  1) Local classifier — if models/oral-diseases/model.pt exists
     (train with scripts/train_vision_oral_diseases.py on Kaggle Oral Diseases)
  2) Heuristic stub — returns quality flag without diagnosis when no weights

Never outputs a definitive diagnosis — only visual class probabilities + summary
for the DentalAgent text pipeline.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

_MODEL_CANDIDATES = [
    Path("/app/models/oral-diseases/model.pt"),
    Path("/app/models/oral-diseases/best.pt"),
    Path("/app/models/oral_mobilenet.pth"),
    Path("/app/models/oral-diseases/mobilenet_v3_small.pt"),
    Path("/app/repo_data/models/oral-diseases/model.pt"),
    Path(__file__).resolve().parents[3] / "models" / "oral-diseases" / "model.pt",
    Path(__file__).resolve().parents[3] / "models" / "oral-diseases" / "best.pt",
    Path(__file__).resolve().parents[2] / "models" / "oral-diseases" / "model.pt",
    Path("models/oral-diseases/model.pt"),
    Path("models/oral-diseases/best.pt"),
    Path("models/oral_mobilenet.pth"),
]

# Map classifier labels → KG condition ids / clinical phrasing
_LABEL_TO_SUMMARY = {
    "Calculus": "Visible hard deposits consistent with calculus/tartar near soft tissue margins.",
    "Caries": "Visual patterns that may be consistent with carious change on tooth surface.",
    "Gingivitis": "Soft-tissue appearance that may suggest gingival inflammation.",
    "Ulcers": "Mucosal lesion appearance that may be consistent with an oral ulcer.",
    "Tooth_Discoloration": "Tooth surface discoloration / staining is visible.",
    "Tooth Discoloration": "Tooth surface discoloration / staining is visible.",
    "Hypodontia": "Missing tooth space / hypodontia-like presentation may be present.",
}

_LABEL_TO_SUMMARY_FA = {
    "Calculus": "نشانه‌های بصری سازگار با جرم دندانی در حاشیه بافت نرم.",
    "Caries": "الگوی بصری سازگار با تغییر پوسیدگی روی سطح دندان.",
    "Gingivitis": "ظاهر بافت نرم سازگار با التهاب لثه.",
    "Ulcers": "ظاهر ضایعه مخاطی سازگار با زخم یا آفت دهانی.",
    "Tooth_Discoloration": "تغییر رنگ یا لکه روی سطح دندان دیده می‌شود.",
    "Tooth Discoloration": "تغییر رنگ یا لکه روی سطح دندان دیده می‌شود.",
    "Hypodontia": "فضای دندان غایب یا الگوی کم‌دندانی ممکن است دیده شود.",
}


@dataclass
class VisionFinding:
    visual_summary: str
    detected_regions: list[str] = field(default_factory=list)
    quality_ok: bool = True
    top_label: str | None = None
    top_confidence: float | None = None
    all_scores: dict[str, float] = field(default_factory=dict)
    model_loaded: bool = False


def _find_weights() -> Path | None:
    """Search env path, known paths, then recursively under models/ for *.pt / *.pth."""
    import os
    checked: list[str] = []
    env_p = os.environ.get("VISION_MODEL_PATH") or os.environ.get("ORAL_MODEL_PATH")
    if env_p:
        ep = Path(env_p)
        checked.append(str(ep))
        if ep.is_file():
            logger.info("Vision weights found (env): %s", ep)
            return ep
    for p in _MODEL_CANDIDATES:
        checked.append(str(p))
        try:
            if p.is_file():
                logger.info("Vision weights found: %s", p)
                return p
        except Exception:
            continue

    search_roots = [
        Path("/app/models"),
        Path("/app/repo_data/models"),
        Path("models"),
        Path(__file__).resolve().parents[3] / "models",
        Path(__file__).resolve().parents[2] / "models",
    ]
    # Also walk parents of this file up to repo-ish depth
    try:
        here = Path(__file__).resolve().parent
        for up in range(1, 6):
            if len(here.parents) >= up:
                search_roots.append(here.parents[up - 1] / "models")
    except Exception:
        pass

    seen: set[str] = set()
    for root in search_roots:
        try:
            root = root.resolve()
        except Exception:
            continue
        key = str(root)
        if key in seen or not root.is_dir():
            continue
        seen.add(key)
        for pattern in ("**/model.pt", "**/*.pt", "**/*.pth"):
            try:
                for p in sorted(root.glob(pattern)):
                    checked.append(str(p))
                    if p.is_file() and p.stat().st_size > 10_000:
                        # Prefer oral/disease related names
                        name = p.name.lower()
                        parent = p.parent.name.lower()
                        if any(x in name or x in parent for x in ("oral", "dental", "caries", "disease", "mobilenet", "model")):
                            logger.info("Vision weights found (scan): %s", p)
                            return p
            except Exception:
                continue

    # Last resort: any large .pt under /app/models
    for root in search_roots:
        if not root.is_dir():
            continue
        try:
            pts = sorted(root.rglob("*.pt"), key=lambda x: -x.stat().st_size)
            for p in pts[:5]:
                if p.stat().st_size > 50_000:
                    logger.info("Vision weights found (largest .pt fallback): %s", p)
                    return p
        except Exception:
            continue

    logger.warning("Vision weights NOT found. Checked sample: %s", checked[:25])
    return None


_MODEL_BUNDLE = None
_MODEL_LOAD_ATTEMPTED = False


def _load_torch_model():
    """Load once per process; re-scan paths if previous attempt found nothing."""
    global _MODEL_BUNDLE, _MODEL_LOAD_ATTEMPTED
    if _MODEL_BUNDLE is not None:
        return _MODEL_BUNDLE
    # If we already failed, still re-try once in case volume mounted late
    path = _find_weights()
    if path is None:
        _MODEL_LOAD_ATTEMPTED = True
        return None
    try:
        import torch
        from torchvision.models import mobilenet_v3_small
        import torch.nn as nn
    except ImportError:
        logger.warning("torch/torchvision not installed; vision classifier disabled")
        return None

    try:
        try:
            ckpt = torch.load(path, map_location="cpu", weights_only=False)
        except TypeError:
            ckpt = torch.load(path, map_location="cpu")

        # Flexible checkpoint layouts from train_vision_oral_diseases.py variants
        if isinstance(ckpt, dict):
            labels = ckpt.get("labels") or ckpt.get("class_names") or ckpt.get("classes") or []
            img_size = int(ckpt.get("img_size") or ckpt.get("image_size") or 224)
            state = ckpt.get("model") or ckpt.get("state_dict") or ckpt.get("model_state") or ckpt
            if isinstance(state, dict) and any(k.startswith("module.") for k in state.keys()):
                state = {k.replace("module.", "", 1): v for k, v in state.items()}
        else:
            labels = []
            img_size = 224
            state = ckpt

        # Labels sidecar
        if not labels:
            side = path.parent / "labels.json"
            if side.is_file():
                labels = json.loads(side.read_text(encoding="utf-8"))
                if isinstance(labels, dict):
                    labels = labels.get("labels") or labels.get("classes") or list(labels.values())

        if not labels:
            labels = ["Calculus", "Caries", "Gingivitis", "Hypodontia", "Tooth_Discoloration", "Ulcers"]
            logger.warning("No labels in checkpoint; using default 6-class oral set")

        model = mobilenet_v3_small(weights=None)
        in_f = model.classifier[3].in_features
        model.classifier[3] = nn.Linear(in_f, len(labels))
        # Allow partial load if heads differ slightly
        try:
            model.load_state_dict(state, strict=True)
        except Exception:
            logger.warning("Strict load failed; trying non-strict state_dict load")
            model.load_state_dict(state, strict=False)
        model.eval()
        logger.info("Loaded oral-disease vision model from %s (%s classes)", path, len(labels))
        _MODEL_BUNDLE = {"model": model, "labels": labels, "img_size": img_size, "torch": torch}
        return _MODEL_BUNDLE
    except Exception:
        logger.exception("Failed to load vision weights from %s", path)
        return None


def _decode_image_bytes(image_path: str | None = None, data_url: str | None = None) -> bytes | None:
    if data_url:
        m = re.match(r"data:image/[^;]+;base64,(.+)", data_url, re.DOTALL)
        if not m:
            return None
        try:
            return base64.b64decode(m.group(1))
        except Exception:
            return None
    if image_path and Path(image_path).is_file():
        return Path(image_path).read_bytes()
    return None



@dataclass
class ImageQualityReport:
    ok: bool
    width: int = 0
    height: int = 0
    blur_score: float = 0.0
    brightness: float = 0.0
    contrast: float = 0.0
    edge_density: float = 0.0
    reasons: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _decode_bgr(raw: bytes):
    """Decode image bytes to OpenCV BGR array. Falls back to None."""
    try:
        import numpy as np
        import cv2

        arr = np.frombuffer(raw, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        return bgr
    except Exception as exc:
        logger.warning("OpenCV decode failed: %s", exc)
        return None


def _quality_report(raw: bytes) -> ImageQualityReport:
    """
    Advanced OpenCV quality gate for clinical dental photos:
      - resolution floor
      - Laplacian variance (blur)
      - mean brightness / contrast
      - Canny edge density (structure present)
    """
    if not raw or len(raw) < 1500:
        return ImageQualityReport(ok=False, reasons=["file_too_small"])

    bgr = _decode_bgr(raw)
    if bgr is None:
        # Soft fallback without OpenCV
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            w, h = img.size
            if w < 96 or h < 96:
                return ImageQualityReport(ok=False, width=w, height=h, reasons=["too_small"])
            return ImageQualityReport(ok=True, width=w, height=h, notes=["opencv_unavailable_pil_ok"])
        except Exception:
            return ImageQualityReport(ok=False, reasons=["decode_failed"])

    import cv2
    import numpy as np

    h, w = bgr.shape[:2]
    reasons: list[str] = []
    notes: list[str] = []

    if w < 96 or h < 96:
        reasons.append("too_small")

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    # Blur: higher Laplacian variance => sharper
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))

    edges = cv2.Canny(gray, 60, 150)
    edge_density = float(np.mean(edges > 0))

    if blur_score < 35:
        reasons.append("blurry")
    elif blur_score < 70:
        notes.append("slightly_soft_focus")

    if brightness < 35:
        reasons.append("too_dark")
    elif brightness > 245:
        reasons.append("overexposed")
    elif brightness < 55:
        notes.append("dim_lighting")

    if contrast < 18:
        reasons.append("low_contrast")

    if edge_density < 0.008 and blur_score < 80:
        notes.append("low_structure_maybe_out_of_frame")

    ok = len(reasons) == 0
    return ImageQualityReport(
        ok=ok,
        width=w,
        height=h,
        blur_score=round(blur_score, 2),
        brightness=round(brightness, 2),
        contrast=round(contrast, 2),
        edge_density=round(edge_density, 5),
        reasons=reasons,
        notes=notes,
    )


def _quality_check(raw: bytes) -> bool:
    return _quality_report(raw).ok


def _opencv_preprocess_for_model(raw: bytes, img_size: int = 224):
    """
    Advanced OpenCV pipeline before classifier:
      1) decode
      2) bilateral denoise (keep edges)
      3) CLAHE on L channel (local contrast for enamel/gingiva)
      4) mild unsharp mask
      5) resize to model input (RGB)
    Returns HxWx3 RGB uint8 numpy array or None.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None

    bgr = _decode_bgr(raw)
    if bgr is None:
        return None

    # Denoise while preserving tooth edges
    den = cv2.bilateralFilter(bgr, d=5, sigmaColor=50, sigmaSpace=50)

    # CLAHE in LAB for lighting-robust oral photos
    lab = cv2.cvtColor(den, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    l2 = clahe.apply(l)
    lab2 = cv2.merge([l2, a, b])
    enhanced = cv2.cvtColor(lab2, cv2.COLOR_LAB2BGR)

    # Unsharp mask
    blur = cv2.GaussianBlur(enhanced, (0, 0), sigmaX=1.1)
    sharp = cv2.addWeighted(enhanced, 1.25, blur, -0.25, 0)

    rgb = cv2.cvtColor(sharp, cv2.COLOR_BGR2RGB)
    resized = cv2.resize(rgb, (img_size, img_size), interpolation=cv2.INTER_AREA)
    return resized


def _quality_summary(q: ImageQualityReport, lang: str = "en") -> str:
    """Patient-facing quality line — no raw resolution/sharpness numbers."""
    fa = (lang or "").startswith("fa")
    if q.ok:
        return "کیفیت عکس برای تریاژ قابل قبول است." if fa else "Photo quality is acceptable for triage."
    why_map = {
        "file_too_small": ("فایل خیلی کوچک است", "file too small"),
        "too_small": ("ابعاد خیلی کم است", "too small"),
        "blurry": ("عکس تار است", "blurry"),
        "too_dark": ("عکس خیلی تاریک است", "too dark"),
        "overexposed": ("عکس بیش از حد روشن است", "overexposed"),
        "low_contrast": ("کنتراست کم است", "low contrast"),
        "decode_failed": ("خواندن تصویر ممکن نشد", "decode failed"),
    }
    reasons = []
    for r in (q.reasons or []):
        pair = why_map.get(r)
        if pair:
            reasons.append(pair[0] if fa else pair[1])
        else:
            reasons.append(r)
    why = "، ".join(reasons) if reasons else ("نامشخص" if fa else "unknown")
    if fa:
        return f"کیفیت عکس کافی نیست ({why}). لطفاً با نور کافی، بدون لرزش و با دندان‌های داخل کادر دوباره بگیرید."
    return (
        f"Image quality insufficient ({why}). "
        "Please retake in good light, hold steady, and keep the teeth in frame."
    )



def _heuristic_oral_findings(raw: bytes) -> VisionFinding:
    """
    When trained weights are missing, still produce a useful visual signal
    with OpenCV (dark lesion / redness / soft-tissue cues). Assistive only.
    """
    bgr = _decode_bgr(raw)
    q = _quality_report(raw)
    if bgr is None:
        return VisionFinding(
            visual_summary=_quality_summary(q),
            quality_ok=q.ok,
            model_loaded=False,
            all_scores={},
        )
    try:
        import cv2
        import numpy as np
    except ImportError:
        return VisionFinding(
            visual_summary=_quality_summary(q) + " OpenCV unavailable for heuristic vision.",
            quality_ok=q.ok,
            model_loaded=False,
        )

    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # Dark lesions (possible caries / discoloration): low V and low S relative
    # Focus on central 70% to avoid lips frame
    y0, y1 = int(h * 0.15), int(h * 0.85)
    x0, x1 = int(w * 0.15), int(w * 0.85)
    roi = bgr[y0:y1, x0:x1]
    roi_g = gray[y0:y1, x0:x1]
    roi_hsv = hsv[y0:y1, x0:x1]

    dark = (roi_g < 55).mean()
    very_dark = (roi_g < 35).mean()
    # Red/pink soft tissue (gingiva inflammation cue)
    lower_red1 = np.array([0, 40, 40])
    upper_red1 = np.array([12, 255, 255])
    lower_red2 = np.array([165, 40, 40])
    upper_red2 = np.array([180, 255, 255])
    mask_r = cv2.inRange(roi_hsv, lower_red1, upper_red1) | cv2.inRange(roi_hsv, lower_red2, upper_red2)
    red_frac = float((mask_r > 0).mean())

    # Yellowish plaque-ish
    lower_y = np.array([15, 30, 80])
    upper_y = np.array([40, 200, 255])
    mask_y = cv2.inRange(roi_hsv, lower_y, upper_y)
    yellow_frac = float((mask_y > 0).mean())

    scores: dict[str, float] = {
        "Caries": float(min(0.92, very_dark * 4.5 + dark * 1.8)),
        "Tooth_Discoloration": float(min(0.85, dark * 2.2 + yellow_frac * 1.5)),
        "Gingivitis": float(min(0.88, red_frac * 3.5)),
        "Calculus": float(min(0.75, yellow_frac * 2.0 + dark * 0.4)),
        "Ulcers": float(min(0.55, red_frac * 0.8)),
        "Hypodontia": 0.05,
    }
    # Softmax-ish normalize for display
    total = sum(max(0.01, v) for v in scores.values())
    scores = {k: round(max(0.01, v) / total, 4) for k, v in scores.items()}
    top_label = max(scores, key=scores.get)
    top_p = scores[top_label]

    # Only claim a class if signal is strong enough
    if top_p < 0.22 and dark < 0.02 and red_frac < 0.05:
        summary = (
            _quality_summary(q)
            + " Heuristic vision found no strong lesion/redness pattern; clinical text remains primary."
        )
        return VisionFinding(
            visual_summary=summary,
            quality_ok=q.ok,
            model_loaded=False,
            top_label=None,
            top_confidence=None,
            all_scores=scores,
            detected_regions=["heuristic_weak"],
        )

    summary = (
        f"Heuristic visual pattern suggests {top_label} "
        f"(approximate confidence {top_p:.0%}). "
        "This is OpenCV assistive analysis without neural weights — not a diagnosis. "
        + _quality_summary(q)
    )
    return VisionFinding(
        visual_summary=summary,
        quality_ok=q.ok,
        model_loaded=False,
        top_label=top_label,
        top_confidence=top_p,
        all_scores=scores,
        detected_regions=[top_label, "opencv_heuristic"],
    )



def _ollama_vision_finding(raw: bytes) -> VisionFinding | None:
    """Use a locally hosted Ollama vision model; no cloud account or API key.

    Returns None when Ollama is unavailable so the bundled dental classifier
    can remain the offline fallback.
    """
    import os
    import httpx

    base = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
    model = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:3b")
    prompt = (
        "You are a cautious dental image observation assistant. Inspect only visible features. "
        "Do not diagnose, infer symptoms, or recommend treatment. Return ONLY valid JSON with keys "
        "visual_summary (one concise paragraph), observations (array of short strings), "
        "possible_categories (object mapping only these labels: Calculus, Caries, Gingivitis, "
        "Ulcers, Tooth_Discoloration, Hypodontia, Other to confidence values from 0 to 1). "
        "If the image is not clearly an intraoral/dental photograph, say so and use Other. "
        "Mention uncertainty and image limitations."
    )
    try:
        response = httpx.post(
            f"{base}/api/generate",
            json={"model": model, "prompt": prompt, "images": [base64.b64encode(raw).decode("ascii")], "stream": False, "format": "json", "options": {"temperature": 0.1}},
            timeout=httpx.Timeout(120.0, connect=5.0),
        )
        response.raise_for_status()
        payload = response.json()
        text = payload.get("response", "")
        data = json.loads(text)
        scores = data.get("possible_categories") or {}
        scores = {str(k): max(0.0, min(1.0, float(v))) for k, v in scores.items() if isinstance(v, (int, float))}
        top_label = max(scores, key=scores.get) if scores else None
        top_score = scores.get(top_label) if top_label else None
        observations = data.get("observations") or []
        summary = str(data.get("visual_summary") or "The image was reviewed by a local vision model.")
        if observations:
            summary += " Observations: " + "; ".join(str(x) for x in observations[:5])
        summary += " This is an AI-generated visual observation, not a diagnosis."
        return VisionFinding(
            visual_summary=summary, detected_regions=[str(x) for x in observations[:8]],
            quality_ok=True, top_label=top_label, top_confidence=top_score,
            all_scores=scores, model_loaded=True,
        )
    except Exception as exc:
        logger.info("Local Ollama vision unavailable (%s); trying bundled classifier", exc)
        return None

def analyze_dental_image(
    image_path: str | None = None,
    data_url: str | None = None,
) -> VisionFinding:
    raw = _decode_image_bytes(image_path, data_url)
    if raw is None:
        return VisionFinding(
            visual_summary="No usable image provided.",
            quality_ok=False,
            model_loaded=False,
        )

    q = _quality_report(raw)
    if not q.ok:
        return VisionFinding(
            visual_summary=_quality_summary(q),
            quality_ok=False,
            model_loaded=_find_weights() is not None,
            all_scores={},
        )

    # Prefer the general-purpose local VLM. It requires no API key and keeps
    # patient images on the user's own machine/network.
    if __import__("os").getenv("VISION_PROVIDER", "ollama").lower() == "ollama":
        vlm_finding = _ollama_vision_finding(raw)
        if vlm_finding is not None:
            return vlm_finding

    bundle = _load_torch_model()
    if bundle is None:
        # Retry with the exact project path the user trains to:
        # dental-ai-platform/models/oral-diseases/model.pt
        # Docker: ./models -> /app/models
        global _MODEL_BUNDLE, _MODEL_LOAD_ATTEMPTED
        _MODEL_BUNDLE = None
        _MODEL_LOAD_ATTEMPTED = False
        import os
        for force in (
            Path("/app/models/oral-diseases/model.pt"),
            Path("models/oral-diseases/model.pt"),
            Path(__file__).resolve().parents[3] / "models" / "oral-diseases" / "model.pt",
            Path(__file__).resolve().parents[2] / "models" / "oral-diseases" / "model.pt",
        ):
            if force.is_file() and force.stat().st_size > 10_000:
                os.environ["VISION_MODEL_PATH"] = str(force.resolve())
                logger.info("Retry vision load with VISION_MODEL_PATH=%s", force)
                break
        bundle = _load_torch_model()
    if bundle is None:
        # Diagnose paths for the operator
        checked = []
        for p in (
            Path("/app/models/oral-diseases/model.pt"),
            Path("models/oral-diseases/model.pt"),
            Path(__file__).resolve().parents[3] / "models" / "oral-diseases" / "model.pt",
            Path(__file__).resolve().parents[2] / "models" / "oral-diseases" / "model.pt",
        ):
            try:
                checked.append(f"{p} exists={p.is_file()} size={p.stat().st_size if p.is_file() else 0}")
            except Exception as e:
                checked.append(f"{p} err={e}")
        try:
            import torch as _t
            torch_ok = f"torch={_t.__version__}"
        except Exception as e:
            torch_ok = f"torch_MISSING:{e}"
        logger.error("مدل تصویر not loaded. %s | %s", torch_ok, " ; ".join(checked))
        return VisionFinding(
            visual_summary=(
                "مدل مدل تصویر بارگذاری نشد. "
                f"وضعیت: {torch_ok}. "
                "مسیر مورد انتظار داخل کانتینر: /app/models/oral-diseases/model.pt "
                "(روی میزبان: dental-ai-platform/models/oral-diseases/model.pt و volume ./models:/app/models:ro)."
            ),
            quality_ok=True,
            model_loaded=False,
            top_label=None,
            top_confidence=None,
            all_scores={},
            detected_regions=[],
        )

    torch = bundle["torch"]
    model = bundle["model"]
    labels = bundle["labels"]
    img_size = bundle["img_size"]

    try:
        from PIL import Image
        from torchvision import transforms
        import numpy as np

        # مدل تصویر path only — PIL resize (no OpenCV required for classification)
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        img = img.resize((img_size, img_size))

        tf = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])
        x = tf(img).unsqueeze(0)
        with torch.no_grad():
            logits = model(x)
            probs = torch.softmax(logits, dim=1)[0]
        scores = {labels[i]: float(probs[i]) for i in range(len(labels))}
        top_i = int(probs.argmax())
        top_label = labels[top_i]
        top_p = float(probs[top_i])
        # Bilingual short summary; triage XAI formats the patient-facing text
        fa_sum = _LABEL_TO_SUMMARY_FA.get(top_label) or _LABEL_TO_SUMMARY.get(top_label, top_label)
        summary = (
            f"{fa_sum} "
            f"(اطمینان تقریبی {top_p:.0%}). "
            "فقط پشتیبان تصمیم است و تشخیص قطعی نیست."
        )
        secondary = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[1:3]
        if secondary and secondary[0][1] > 0.15:
            bits = []
            for k, v in secondary:
                bits.append(f"{_LABEL_TO_SUMMARY_FA.get(k, k)} {v:.0%}")
            summary += " سایر سیگنال‌ها: " + "، ".join(bits) + "."

        return VisionFinding(
            visual_summary=summary,
            detected_regions=[top_label],
            quality_ok=True,
            top_label=top_label,
            top_confidence=top_p,
            all_scores=scores,
            model_loaded=True,
        )
    except Exception as exc:
        logger.exception("Vision inference failed")
        return VisionFinding(
            visual_summary=f"Vision inference error: {exc}",
            quality_ok=False,
            model_loaded=True,
        )


def debug_vision_status() -> dict:
    """Call from shell: python -c "from app.services.vision_service import debug_vision_status; print(debug_vision_status())" """
    path = _find_weights()
    import os
    vision_provider = os.getenv("VISION_PROVIDER", "ollama").lower()
    vision_model = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:3b")
    info = {
        "weights_path": str(path) if path else None,
        "weights_exists": bool(path and path.is_file()),
        "weights_size": path.stat().st_size if path and path.is_file() else 0,
        "vision_provider": vision_provider,
        "ollama_vision_model": vision_model,
        "ollama_available": False,
    }
    if vision_provider == "ollama":
        try:
            import httpx
            base = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
            response = httpx.get(f"{base}/api/tags", timeout=3.0)
            response.raise_for_status()
            info["ollama_available"] = True
            info["ollama_models"] = [m.get("name") for m in response.json().get("models", [])]
            info["vision_model_present"] = any(str(m).startswith(vision_model) for m in info["ollama_models"])
        except Exception as exc:
            info["ollama_error"] = str(exc)
    try:
        import torch
        info["torch"] = torch.__version__
    except Exception as e:
        info["torch"] = f"ERROR: {e}"
        return info
    try:
        bundle = _load_torch_model()
        info["model_loaded"] = bundle is not None or bool(info.get("vision_model_present"))
        if bundle:
            info["labels"] = list(bundle.get("labels") or [])
            info["img_size"] = bundle.get("img_size")
    except Exception as e:
        info["model_loaded"] = False
        info["load_error"] = str(e)
    return info
