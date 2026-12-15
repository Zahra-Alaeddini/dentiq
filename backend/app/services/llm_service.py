"""
Thin wrapper around the LLM provider so agents never call a provider SDK
directly. This keeps provider swaps (or adding a fallback provider) to
one file — agents/dental/agent.py only ever calls generate_structured_json().

Providers:
  - "ollama":    local models via Ollama (recommended for private deploy).
  - "rules":     deterministic clinical rules engine (no external model).
  - "mock":      legacy alias of "rules".
  - "gemini":    Google Generative Language API.
  - "anthropic": Anthropic Claude API.
"""
import json
import logging
import re

import httpx
from anthropic import AsyncAnthropic

from app.core.config import settings

logger = logging.getLogger(__name__)

# Matches the first top-level {...} block in a string, even if the model
# wrapped it in prose or markdown code fences despite being told not to.
_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)

_anthropic_client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY) if settings.ANTHROPIC_API_KEY else None


async def generate_structured_json(system_prompt: str, user_message: str) -> dict:
    """
    Calls the configured LLM provider; on failure falls back to rules engine
    so the API always returns a structured assessment.
    """
    provider = (settings.LLM_PROVIDER or "ollama").strip().lower()
    if provider in ("mock", "rules"):
        return _rules_engine_result(user_message)

    um = user_message or ""
    if len(um) > 14000:
        um = um[:14000] + "\n\n[Context truncated for model context window]"

    try:
        if provider == "ollama":
            text_output = await _call_ollama(system_prompt, um)
        elif provider == "gemini":
            text_output = await _call_gemini(system_prompt, um)
        elif provider == "anthropic":
            text_output = await _call_anthropic(system_prompt, um)
        else:
            raise RuntimeError(f"Unknown LLM_PROVIDER: {settings.LLM_PROVIDER!r}")
        parsed = _parse_json(text_output)
        if not isinstance(parsed, dict) or not parsed:
            raise ValueError("Empty JSON from LLM")
        return parsed
    except Exception as exc:
        logger.exception(
            "LLM provider %s failed; using rules engine fallback: %s", provider, exc
        )
        raw = _rules_engine_result(user_message)
        raw["_fallback_from"] = provider
        raw["_fallback_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
        return raw





def _detect_lang(user_message: str) -> str:
    msg = user_message or ""
    t = msg.lower()
    if "response language: fa" in t or "language\": \"fa" in t or "language: fa" in t:
        return "fa"
    if "response language: ar" in t or "language\": \"ar" in t or "language: ar" in t:
        return "ar"
    # Arabic / Persian script
    arabic_chars = sum(1 for ch in msg if "\u0600" <= ch <= "\u06ff")
    if arabic_chars >= 8:
        # Heuristic: Persian-specific letters
        if any(ch in msg for ch in "پچژگکھی"):
            return "fa"
        return "ar"
    return "en"


def _rules_engine_result(user_message: str) -> dict:
    """Deterministic triage when neural LLM is unavailable. Fully localized."""
    t = (user_message or "").lower()
    lang = _detect_lang(user_message)

    urgent = any(
        k in t
        for k in (
            "swell", "fever", "throb", "abscess", "wakes", "night",
            "ورم", "تب", "ضربان", "تورم", "حمى", "خفقان",
        )
    )
    emergency = any(
        k in t
        for k in (
            "breath", "swallow", "floor of mouth", "trismus",
            "تنفس", "بلع", "کف دهان", "التنفس",
        )
    )

    table = {
        "emergency": {
            "en": dict(
                condition_probable="Possible severe odontogenic infection — emergency features present",
                icdas_stage_estimate="",
                urgency="emergency",
                confidence=0.86,
                recommended_action="Seek emergency dental or medical care now. If breathing or swallowing is difficult, go to the emergency department.",
                differential=["Spreading odontogenic infection", "Abscess with systemic signs", "Airway risk"],
                disclaimer="Decision-support only. Not a substitute for an in-person dental examination.",
            ),
            "fa": dict(
                condition_probable="احتمال عفونت دندانی شدید با نشانه‌های اورژانسی",
                icdas_stage_estimate="",
                urgency="emergency",
                confidence=0.86,
                recommended_action="همین حالا به اورژانس دندان‌پزشکی یا پزشکی مراجعه کنید. اگر تنفس یا بلع سخت است به بخش اورژانس بروید.",
                differential=["عفونت دندانی منتشر", "آبسه با علائم سیستمیک", "خطر راه هوایی"],
                disclaimer="فقط پشتیبانی تصمیم‌گیری است و جایگزین معاینه حضوری دندان‌پزشک نیست.",
            ),
            "ar": dict(
                condition_probable="احتمال عدوى سنية شديدة مع علامات طارئة",
                icdas_stage_estimate="",
                urgency="emergency",
                confidence=0.86,
                recommended_action="اطلب الرعاية الطارئة فوراً. إذا صعب التنفس أو البلع، توجه إلى قسم الطوارئ.",
                differential=["عدوى سنية منتشرة", "خراج مع أعراض جهازية", "خطر على المجرى التنفسي"],
                disclaimer="لدعم القرار فقط وليس بديلاً عن الفحص الحضوري لدى طبيب الأسنان.",
            ),
        },
        "urgent": {
            "en": dict(
                condition_probable="Possible acute dental infection / abscess",
                icdas_stage_estimate="",
                urgency="urgent_24h",
                confidence=0.75,
                recommended_action="See a dentist or urgent dental service within 24 hours. Do not rely on antibiotics alone.",
                differential=["Dental abscess", "Periodontal abscess", "Irreversible pulpitis"],
                disclaimer="Decision-support only. Not a substitute for an in-person dental examination.",
            ),
            "fa": dict(
                condition_probable="احتمال عفونت حاد دندانی / آبسه",
                icdas_stage_estimate="",
                urgency="urgent_24h",
                confidence=0.75,
                recommended_action="ظرف ۲۴ ساعت به دندان‌پزشک یا خدمات اورژانس دندان‌پزشکی مراجعه کنید. فقط به آنتی‌بیوتیک اکتفا نکنید.",
                differential=["آبسه دندانی", "آبسه لثه‌ای", "پالپیت غیرقابل‌برگشت"],
                disclaimer="فقط پشتیبانی تصمیم‌گیری است و جایگزین معاینه حضوری دندان‌پزشک نیست.",
            ),
            "ar": dict(
                condition_probable="احتمال عدوى سنية حادة / خراج",
                icdas_stage_estimate="",
                urgency="urgent_24h",
                confidence=0.75,
                recommended_action="راجع طبيب أسنان أو خدمة أسنان عاجلة خلال 24 ساعة. لا تعتمد على المضادات الحيوية وحدها.",
                differential=["خراج سني", "خراج لثوي", "التهاب لب السن غير العكوس"],
                disclaimer="لدعم القرار فقط وليس بديلاً عن الفحص الحضوري لدى طبيب الأسنان.",
            ),
        },
        "routine": {
            "en": dict(
                condition_probable="Likely early enamel caries or dentin hypersensitivity",
                icdas_stage_estimate="ICDAS 1–2 (estimated)",
                urgency="soon",
                confidence=0.68,
                recommended_action="Book a routine dental visit within 1–2 weeks. Avoid very cold or sweet triggers until then.",
                differential=["Early caries", "Exposed dentin", "Cracked tooth syndrome"],
                disclaimer="Decision-support only. Not a substitute for an in-person dental examination.",
            ),
            "fa": dict(
                condition_probable="احتمال پوسیدگی اولیه مینا یا حساسیت عاج",
                icdas_stage_estimate="ICDAS ۱–۲ (تخمینی)",
                urgency="soon",
                confidence=0.68,
                recommended_action="طی ۱ تا ۲ هفته نوبت معاینه دندان‌پزشکی بگیرید. تا آن زمان از محرک‌های خیلی سرد یا شیرین پرهیز کنید.",
                differential=["پوسیدگی اولیه", "عاج در معرض", "سندرم دندان ترک‌خورده"],
                disclaimer="فقط پشتیبانی تصمیم‌گیری است و جایگزین معاینه حضوری دندان‌پزشک نیست.",
            ),
            "ar": dict(
                condition_probable="احتمال تسوس مبكر في الميناء أو حساسية العاج",
                icdas_stage_estimate="ICDAS 1–2 (تقديري)",
                urgency="soon",
                confidence=0.68,
                recommended_action="احجز زيارة روتينية خلال أسبوع إلى أسبوعين. تجنب المثيرات شديدة البرودة أو الحلاوة حتى ذلك الحين.",
                differential=["تسوس مبكر", "عاج مكشوف", "متلازمة السن المتشقق"],
                disclaimer="لدعم القرار فقط وليس بديلاً عن الفحص الحضوري لدى طبيب الأسنان.",
            ),
        },
    }

    if emergency:
        pack = table["emergency"][lang]
    elif urgent:
        pack = table["urgent"][lang]
    else:
        pack = table["routine"][lang]

    return {**pack, "response_language": lang}



async def _call_ollama(system_prompt: str, user_message: str) -> str:
    """Call local Ollama HTTP API (no cloud key). Recommended models for 16GB RAM: qwen2.5:3b, llama3.2:3b, phi3:mini."""
    base = (settings.OLLAMA_BASE_URL or "http://127.0.0.1:11434").rstrip("/")
    model = settings.OLLAMA_MODEL or "qwen2.5:3b"
    url = f"{base}/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.2, "num_predict": min(int(getattr(settings, "LLM_MAX_TOKENS", 800) or 800), 800)},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(url, json=payload)
        if response.status_code >= 400:
            logger.error("Ollama HTTP %s: %s", response.status_code, response.text[:500])
            raise RuntimeError(
                f"Ollama error HTTP {response.status_code}. "
                f"Is Ollama running? Try: ollama pull {model}"
            )
        data = response.json()
        content = (data.get("message") or {}).get("content") or data.get("response") or ""
        if not content.strip():
            raise RuntimeError("Ollama returned empty content")
        return content
    except httpx.ConnectError as exc:
        raise RuntimeError(
            f"Cannot connect to Ollama at {base}. "
            "Install from https://ollama.com and run: ollama pull qwen2.5:3b"
        ) from exc
    except RuntimeError:
        raise
    except Exception as exc:
        logger.exception("Ollama call failed")
        raise RuntimeError(f"Ollama call failed: {exc}") from exc


async def _call_anthropic(system_prompt: str, user_message: str) -> str:
    if _anthropic_client is None:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not configured. Set it in the environment "
            "before using LLM_PROVIDER=anthropic."
        )
    try:
        response = await _anthropic_client.with_options(timeout=60.0).messages.create(
            model=settings.LLM_MODEL,
            max_tokens=settings.LLM_MAX_TOKENS,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
    except Exception as exc:
        logger.exception("Anthropic call failed")
        raise RuntimeError(f"LLM call failed: {exc}") from exc

    return "".join(
        block.text for block in response.content if getattr(block, "type", None) == "text"
    )


async def _call_gemini(system_prompt: str, user_message: str) -> str:
    if not settings.GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Get a free key (no credit "
            "card needed) at https://aistudio.google.com/apikey and set it "
            "in backend/.env."
        )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_message}]}],
        # responseMimeType=application/json makes Gemini itself guarantee
        # valid JSON output — more reliable than prompting alone.
        "generationConfig": {
            "responseMimeType": "application/json",
            "maxOutputTokens": settings.LLM_MAX_TOKENS,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Auth keys (AQ. prefix) require the x-goog-api-key header;
            # query-string ?key= is less reliable for the newer key format.
            response = await client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": settings.GEMINI_API_KEY.strip(),
                },
                json=payload,
            )
            if response.status_code >= 400:
                logger.error(
                    "Gemini HTTP %s body: %s",
                    response.status_code,
                    response.text[:2000],
                )
            response.raise_for_status()
            data = response.json()
    except Exception as exc:
        logger.exception("Gemini call failed")
        raise RuntimeError(f"LLM call failed: {exc}") from exc

    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as exc:
        logger.error("Unexpected Gemini response shape: %s", data)
        raise RuntimeError("Unexpected Gemini response shape") from exc


def _parse_json(text_output: str) -> dict:
    try:
        return json.loads(text_output)
    except json.JSONDecodeError:
        pass

    # Defensive: strip markdown code fences the model might add
    cleaned = text_output.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Last resort: the model may have added prose before/after the JSON
    # despite instructions not to. Extract the first {...} block.
    match = _JSON_BLOCK_RE.search(text_output)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    logger.error("LLM did not return valid JSON: %s", text_output[:1000])
    raise ValueError("LLM response was not valid JSON")
