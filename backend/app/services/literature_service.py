"""
Literature agent — free Europe PMC (no API key).

Improvements:
- Clinical EN query terms from FA/EN symptom text
- Relevance ranking + prefer recent years
- Care pathway (CDS rules) kept separate from paper evidence
- Short evidence notes from abstracts when available
- Graceful PMC outage messaging
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
CURRENT_YEAR = datetime.utcnow().year


@dataclass
class PaperHit:
    title: str
    year: str | None
    journal: str | None
    doi: str | None
    abstract_snippet: str
    source_url: str
    score: float = 0.0


# patient / clinical language → English search terms
_KEYWORD_BUCKETS: list[tuple[tuple[str, ...], list[str]]] = [
    (
        (
            "abscess", "swelling", "swollen", "fever", "throbbing", "pus",
            "infection", "cellulitis",
            "ورم", "تورم", "تب", "ضربان", "خراج", "عفونت", "آبسه", "ابسه",
        ),
        ["odontogenic infection", "dental abscess", "drainage", "antibiotic stewardship"],
    ),
    (
        (
            "caries", "cavity", "decay", "dark spot", "enamel", "dentin",
            "پوسیدگی", "پوسيدگي", "سیاهی", "حفره",
        ),
        ["dental caries", "carious lesion", "operative dentistry", "restoration"],
    ),
    (
        (
            "gum", "gingivitis", "periodont", "bleeding gum", "plaque",
            "لثه", "التهاب لثه", "پریودنتال",
        ),
        ["periodontitis", "gingivitis", "non-surgical periodontal therapy", "scaling root planing"],
    ),
    (
        (
            "pulpitis", "night pain", "nocturnal", "wakes", "spontaneous",
            "root canal", "endodontic",
            "بیدار", "شبانه", "پالپیت", "عصب",
        ),
        ["irreversible pulpitis", "endodontic treatment", "root canal therapy", "symptomatic pulpitis"],
    ),
    (
        (
            "trauma", "avulsed", "avulsion", "knocked", "fracture", "luxation",
            "ضربه", "شکستگی", "شکست", "جابجایی",
        ),
        ["dental trauma", "tooth avulsion", "luxation injury", "emergency dental care"],
    ),
    (
        ("ulcer", "aphthous", "sore", "زخم", "آفت"),
        ["oral ulcer", "aphthous stomatitis", "oral mucosal disease"],
    ),
    (
        ("wisdom", "pericoronitis", "third molar", "عقل", "نهفته"),
        ["pericoronitis", "third molar", "impacted wisdom tooth"],
    ),
    (
        ("sensitivity", "cold", "sweet", "hypersensitivity", "حساسیت", "سرما", "شیرینی"),
        ["dentine hypersensitivity", "enamel caries", "desensitizing agents"],
    ),
]


def extract_keywords(text: str) -> list[str]:
    t = (text or "").lower()
    found: list[str] = []
    for needles, terms in _KEYWORD_BUCKETS:
        if any(n in t for n in needles):
            for term in terms:
                if term not in found:
                    found.append(term)
    if not found:
        tokens = re.findall(r"[a-zA-Z]{4,}", text or "")
        found = list(dict.fromkeys(tokens))[:6] or ["toothache", "odontogenic", "management"]
    return found[:10]


def _build_queries(symptom_text: str) -> list[str]:
    """English clinical queries for Europe PMC (avoid dumping Persian prose into PMC)."""
    kws = extract_keywords(symptom_text)
    core = kws[:4]
    or_core = " OR ".join(f'"{k}"' if " " in k else k for k in core)
    and_core = " AND ".join(f'"{k}"' if " " in k else k for k in core[:3])
    queries = [
        f"({or_core}) AND (dental OR odontogenic OR oral) AND (management OR treatment OR therapy)",
        f"({and_core}) AND (guideline OR review OR clinical)",
        f'{core[0]} AND (dental OR endodontic OR periodontal)' if core else "dental pain management",
        '("odontogenic infection" OR "dental abscess" OR pulpitis OR "dental caries") AND (management OR treatment)',
    ]
    out: list[str] = []
    seen: set[str] = set()
    for q in queries:
        if q not in seen:
            seen.add(q)
            out.append(q)
    return out


def _relevance_score(hit: PaperHit, kws: list[str]) -> float:
    blob = f"{hit.title} {hit.abstract_snippet} {hit.journal or ''}".lower()
    score = 0.0
    for k in kws:
        kl = k.lower()
        if kl in blob:
            score += 2.0
        else:
            for part in kl.split():
                if len(part) > 3 and part in blob:
                    score += 0.5
    # dental domain boost
    for w in ("dental", "odontogenic", "endodontic", "periodont", "oral", "caries", "pulp"):
        if w in blob:
            score += 0.8
    # recency
    try:
        y = int(hit.year) if hit.year else 0
        if y >= CURRENT_YEAR - 5:
            score += 2.0
        elif y >= CURRENT_YEAR - 12:
            score += 1.0
        elif y and y < 2005:
            score -= 1.0
    except ValueError:
        pass
    if hit.doi:
        score += 0.3
    return score


async def _pmc_search(client: httpx.AsyncClient, query: str, limit: int) -> list[PaperHit]:
    params = {
        "query": query,
        "format": "json",
        "pageSize": max(limit * 2, 8),
        "resultType": "core",
        "sort": "RELEVANCE",
    }
    r = await client.get(EUROPE_PMC, params=params)
    if r.status_code >= 400:
        logger.warning("Europe PMC HTTP %s for q=%s", r.status_code, query[:80])
        return []
    data = r.json()
    results = (data.get("resultList") or {}).get("result") or []
    hits: list[PaperHit] = []
    for item in results:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        abstract = (item.get("abstractText") or "").strip()
        doi = item.get("doi")
        year = str(item.get("pubYear") or "") or None
        journal = item.get("journalTitle")
        src = item.get("source") or "MED"
        pid = item.get("id") or ""
        url = f"https://doi.org/{doi}" if doi else f"https://europepmc.org/article/{src}/{pid}"
        hits.append(
            PaperHit(
                title=re.sub(r"\s+", " ", title)[:320],
                year=year,
                journal=(journal or None),
                doi=doi,
                abstract_snippet=abstract[:480],
                source_url=url,
            )
        )
        if len(hits) >= limit * 2:
            break
    return hits


async def search_dental_literature(symptom_text: str, max_results: int | None = None) -> list[PaperHit]:
    if not getattr(settings, "LITERATURE_ENABLED", True):
        return []
    limit = max_results or int(getattr(settings, "LITERATURE_MAX_RESULTS", 5) or 5)
    limit = max(3, min(limit, 8))
    kws = extract_keywords(symptom_text)
    queries = _build_queries(symptom_text)
    collected: list[PaperHit] = []
    seen_titles: set[str] = set()

    try:
        async with httpx.AsyncClient(timeout=28.0) as client:
            for q in queries:
                if len(collected) >= limit * 2:
                    break
                try:
                    batch = await _pmc_search(client, q, limit)
                except Exception:
                    logger.exception("PMC query failed: %s", q[:100])
                    continue
                for h in batch:
                    key = h.title.lower()[:90]
                    if key in seen_titles:
                        continue
                    seen_titles.add(key)
                    h.score = _relevance_score(h, kws)
                    # drop clearly off-topic if we already have candidates
                    if h.score < 1.2 and collected:
                        continue
                    collected.append(h)
    except Exception:
        logger.exception("Literature agent failed")
        return []

    collected.sort(key=lambda h: h.score, reverse=True)
    return collected[:limit]


def treatment_guidance(symptom_text: str, lang: str = "en") -> str:
    """
    Deterministic care-pathway framing (decision support, not a prescription).
    Written in clinical plain language.
    """
    t = (symptom_text or "").lower()
    infection = any(
        k in t
        for k in (
            "fever", "swelling", "swollen", "abscess", "throbbing", "pus", "infection",
            "تب", "ورم", "تورم", "ضربان", "عفونت", "آبسه", "ابسه",
        )
    )
    trauma = any(k in t for k in ("trauma", "avulsed", "avulsion", "knocked", "fracture", "ضربه", "شکست", "شکستگی"))
    caries = any(k in t for k in ("caries", "cavity", "decay", "پوسیدگی", "حفره"))
    perio = any(k in t for k in ("gum", "gingivitis", "periodont", "لثه", "پریودنتال"))
    pulp = any(k in t for k in ("pulpitis", "night", "nocturnal", "wakes", "root canal", "پالپیت", "بیدار", "شبانه"))

    if lang == "fa":
        lead = "مسیر مراقبت پیشنهادی (پشتیبان تصمیم، نه نسخه): "
        if trauma:
            return (
                lead
                + "در ترومای دندانی، اولویت با معاینه فوری است. اگر قطعه یا دندان خارج‌شده در دسترس است، "
                "آن را مرطوب (شیر یا سرم) نگه دارید و از دستکاری مکرر خودداری کنید. "
                "آنتی‌بیوتیک به‌تنهایی جایگزین ارزیابی و درمان حضوری نیست."
            )
        if infection:
            return (
                lead
                + "در الگوی عفونت ادونتوژنیک یا آبسه، کنترل منبع عفونت و معاینه حضوری اصل درمان است. "
                "آنتی‌بیوتیک مکمل است نه جایگزین تخلیه یا درمان دندان. "
                "تب، تورم پیشرونده صورت، یا سختی بلع و تنفس نیازمند مراجعه اورژانسی است."
            )
        if pulp:
            return (
                lead
                + "درد خودبه‌خودی یا شبانه می‌تواند با درگیری پالپ سازگار باشد. "
                "مسکن کوتاه‌مدت فقط علامت را کم می‌کند؛ تشخیص قطعی و تصمیم بین حفظ دندان، درمان ریشه یا اقدام دیگر "
                "پس از معاینه و در صورت نیاز تصویربرداری انجام می‌شود."
            )
        if perio:
            return (
                lead
                + "برای درگیری لثه یا پریودنتال، بهداشت دقیق و ارزیابی حرفه‌ای (جرم‌گیری و درمان لثه در صورت اندیکاسیون) توصیه می‌شود. "
                "در صورت دیابت، کنترل قند خون اهمیت دارد."
            )
        if caries:
            return (
                lead
                + "در پوسیدگی، درمان قطعی معمولاً ترمیم یا در صورت درگیری عمیق، ارزیابی پالپ و در صورت نیاز درمان ریشه است. "
                "مسکن یا خوددرمانی نباید معاینه را به تأخیر بیندازد."
            )
        return (
            lead
            + "قدم بعدی بر اساس سطح فوریت تریاژ و یافته‌های معاینه حضوری تعیین می‌شود. "
            "این بخش راهنمای مراقبت است و تجویز دارو یا طرح درمان نهایی محسوب نمی‌شود."
        )

    lead = "Suggested care pathway (decision support, not a prescription): "
    if trauma:
        return (
            lead
            + "For dental trauma, urgent clinical assessment is the priority. "
            "If a fragment or avulsed tooth is available, keep it moist (milk or saline) and avoid repeated handling. "
            "Antibiotics alone do not replace examination and definitive dental care."
        )
    if infection:
        return (
            lead
            + "When the pattern suggests odontogenic infection or abscess, source control and in-person assessment come first. "
            "Antibiotics may support care but do not replace drainage or dental treatment. "
            "Fever, progressive facial swelling, or difficulty swallowing or breathing warrants emergency care."
        )
    if pulp:
        return (
            lead
            + "Spontaneous or nocturnal pain can fit a pulpal pathway. "
            "Short-term analgesics ease symptoms only; definitive choices (pulp therapy, root canal, or other) "
            "follow examination and imaging when indicated."
        )
    if perio:
        return (
            lead
            + "For gingival or periodontal involvement, reinforce hygiene and arrange professional evaluation "
            "(scaling and periodontal therapy as indicated). Glycemic control matters when diabetes is present."
        )
    if caries:
        return (
            lead
            + "For caries, definitive care is typically restoration, or pulp assessment and possible endodontic treatment when deep. "
            "Analgesics should not delay clinical assessment."
        )
    return (
        lead
        + "Next steps follow triage urgency and in-person findings. "
        "This text is care guidance only and is not a drug prescription or final treatment plan."
    )


def evidence_summary(hits: list[PaperHit], lang: str = "en") -> str:
    """Short scientific framing of retrieved papers (not a systematic review)."""
    if not hits:
        if lang == "fa":
            return (
                "شواهد منتشرشده: در این نوبت مقاله‌ای از Europe PMC بازیابی نشد "
                "(اختلال موقت سرویس یا نبود نتیجهٔ مرتبط). مسیر مراقبت بالا همچنان بر قواعد ایمنی استوار است."
            )
        return (
            "Published evidence: no Europe PMC articles were retrieved this time "
            "(temporary service issue or no close match). The care pathway above still follows safety rules."
        )
    years = [h.year for h in hits if h.year]
    yspan = ""
    if years:
        try:
            ys = sorted(int(y) for y in years if str(y).isdigit())
            if ys:
                yspan = f" ({ys[0]}–{ys[-1]})" if ys[0] != ys[-1] else f" ({ys[0]})"
        except Exception:
            yspan = ""
    if lang == "fa":
        return (
            f"شواهد منتشرشده (Europe PMC؛ جستجوی هدفمند، نه مرور نظام‌مند){yspan}: "
            "عنوان‌ها و چکیده‌های زیر برای زمینهٔ علمی آمده‌اند. "
            "استنادها نباید جعل شوند و جایگزین گایدلاین یا قضاوت بالینی حضوری نیستند."
        )
    return (
        f"Published evidence (Europe PMC; targeted search, not a systematic review){yspan}: "
        "Titles and abstracts below provide scientific context only. "
        "Do not invent citations; they do not replace guidelines or in-person clinical judgment."
    )


def format_literature_block(hits: list[PaperHit]) -> str:
    if not hits:
        return ""
    lines = ["Literature context (Europe PMC; CDS only):"]
    for i, h in enumerate(hits, 1):
        bit = f"{i}. {h.title}"
        if h.year:
            bit += f" ({h.year})"
        if h.journal:
            bit += f" — {h.journal}"
        lines.append(bit)
        if h.abstract_snippet:
            lines.append(f"   Abstract: {h.abstract_snippet[:220]}…")
        if h.source_url:
            lines.append(f"   Link: {h.source_url}")
    return "\n".join(lines)
