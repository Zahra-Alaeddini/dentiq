"""Dentalk — professional in-app dental guidance assistant for Dentiq."""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.models import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

ASSISTANT_NAME_EN = "Dentalk"
ASSISTANT_NAME_FA = "دنتاک"


class ChatMessage(BaseModel):
    role: str = Field(description="user | assistant")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: str = "en"
    history: list[ChatMessage] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: str
    suggestions: list[str] = Field(default_factory=list)


def _is_fa(lang: str, text: str) -> bool:
    if (lang or "").startswith("fa"):
        return True
    return bool(re.search(r"[\u0600-\u06FF]", text or ""))


def _rules_reply(message: str, fa: bool) -> tuple[str, list[str]]:
    m = (message or "").lower()
    raw = message or ""
    name = ASSISTANT_NAME_FA if fa else ASSISTANT_NAME_EN

    def hit(*keys: str) -> bool:
        return any(k in m or k in raw for k in keys)

    disclaimer_fa = (
        f"\n\n— {name}، دستیار حرفه‌ای دنتیک. راهنمایی پشتیبان تصمیم است و جایگزین معاینه حضوری دندان‌پزشک نیست."
    )
    disclaimer_en = (
        f"\n\n— {name}, Dentiq’s professional assistant. Decision-support only; not a substitute for an in-person dental examination."
    )
    disc = disclaimer_fa if fa else disclaimer_en

    if hit(
        "start an assessment",
        "new assessment",
        "ارزیابی شروع",
        "چطور ارزیابی",
        "شروع کنم",
        "ارزیابی جدید",
        "how do i start",
        "run a new",
        "تحلیل",
    ):
        if fa:
            return (
                f"با احترام؛ برای یک تریاژ ساخت‌یافته در دنتیک این مسیر را پیشنهاد می‌کنم:\n\n"
                f"۱) تب «ارزیابی جدید» را باز کنید.\n"
                f"۲) محل درد، شدت (۰ تا ۱۰)، مدت علائم و نشانه‌های همراه (تب، تورم، خونریزی، ضربه و …) را مشخص کنید.\n"
                f"۳) شرح بالینی را با متن یا گفتار تکمیل کنید — هرچه دقیق‌تر باشد، برآورد فوریت قابل‌اعتمادتر است.\n"
                f"۴) در صورت امکان تا چهار زاویهٔ استاندارد عکس اضافه کنید (جلو، چپ، راست، سطح جوندگی) با نور کافی و فوکوس ثابت.\n"
                f"۵) «تحلیل» را اجرا کنید تا فوریت، تشخیص محتمل، اقدام پیشنهادی و توضیح «چرا این نتیجه» نمایش داده شود.\n\n"
                f"اگر علائم سیستمیک شدید (سختی تنفس یا تورم پیشرونده صورت) دارید، قبل از ادامه در اپ، فوراً به مرکز درمانی مراجعه کنید."
                + disc,
                ["علائم هشدار عفونت چیست؟", "پروتکل عکس استاندارد چیست؟", "چطور نتیجه را با دندان‌پزشک به اشتراک بگذارم؟"],
            )
        return (
            f"Certainly. For structured triage in Dentiq, I recommend the following pathway:\n\n"
            f"1) Open the New assessment tab.\n"
            f"2) Record pain location, severity (0–10), duration, and associated signs (fever, swelling, bleeding, trauma, etc.).\n"
            f"3) Add a clear clinical description by text or voice — precision improves urgency estimation.\n"
            f"4) When possible, attach up to four standard photo angles (front, left, right, occlusal) in good light with a steady focus.\n"
            f"5) Run Analyze to review urgency, a working condition, recommended action, and “Why this result”.\n\n"
            f"If you have severe systemic warning signs (breathing difficulty or rapidly progressive facial swelling), seek urgent clinical care before relying on the app."
            + disc,
            ["What are infection warning signs?", "What is the photo protocol?", "How do I share results with a dentist?"],
        )

    if hit(
        "infection",
        "abscess",
        "عفونت",
        "آبسه",
        "fever",
        "تب",
        "swelling",
        "تورم",
        "infection signs",
        "علائم عفونت",
        "هشدار",
    ):
        if fa:
            return (
                f"از دیدگاه تریاژ، نشانه‌های هشداردهندهٔ عفونت دندانی ممکن است شامل موارد زیر باشد:\n\n"
                f"• درد شدید یا ضربان‌دار\n"
                f"• تورم لثه یا صورت\n"
                f"• تب یا احساس بیماری عمومی\n"
                f"• درد شبانه که از خواب بیدار می‌کند\n"
                f"• طعم یا بوی نامطبوع پایدار\n\n"
                f"در صورت تب یا تورم صورت، مراجعه حضوری ترجیحاً ظرف حدود ۲۴ ساعت منطقی است. "
                f"اگر تنفس یا بلع دشوار شد، یا تورم به‌سرعت گسترش یافت، این وضعیت اورژانسی تلقی می‌شود و باید فوراً به مرکز درمانی مراجعه کنید. "
                f"آنتی‌بیوتیک به‌تنهایی جایگزین معاینه و مدیریت موضعی نیست. "
                f"ثبت یک ارزیابی جدید در دنتیک به برآورد فوریت کمک می‌کند."
                + disc,
                ["چطور ارزیابی شروع کنم؟", "اورژانس دندان چیست؟", "پروتکل عکس استاندارد چیست؟"],
            )
        return (
            f"From a triage perspective, warning features of a possible dental infection may include:\n\n"
            f"• Severe or throbbing pain\n"
            f"• Gum or facial swelling\n"
            f"• Fever or systemic unwellness\n"
            f"• Pain that wakes you from sleep\n"
            f"• Persistent foul taste or odor\n\n"
            f"With fever or facial swelling, an in-person review within about 24 hours is appropriate. "
            f"Difficulty breathing or swallowing, or rapidly spreading swelling, should be treated as an emergency. "
            f"Antibiotics alone do not replace examination and local management. "
            f"Completing a New assessment in Dentiq helps estimate urgency."
            + disc,
            ["How do I start an assessment?", "What is a dental emergency?", "What is the photo protocol?"],
        )

    if hit("photo", "عکس", "تصویر", "upload", "angle", "زاویه", "پروتکل"):
        if fa:
            return (
                f"برای کیفیت بالاتر در تریاژ تصویری، این پروتکل را رعایت کنید:\n\n"
                f"• نور یکنواخت و کافی؛ از سایهٔ شدید روی دندان اجتناب کنید\n"
                f"• دهان باز، زبان کنار، و ناحیهٔ مورد نظر در مرکز کادر\n"
                f"• گوشی ثابت و فوکوس واضح روی دندان/لثه\n"
                f"• تا چهار زاویه: جلو، سمت چپ، سمت راست، سطح جوندگی (اکلوژال)\n\n"
                f"تصاویر تار، بسیار تاریک یا با دهان بسته ارزش بالینی محدودی دارند. "
                f"تحلیل تصویر در دنتیک نقش پشتیبان دارد و تشخیص قطعی محسوب نمی‌شود."
                + disc,
                ["چطور ارزیابی شروع کنم؟", "حساسیت به سرما چه مفهومی دارد؟"],
            )
        return (
            f"For higher-quality visual triage, follow this photo protocol:\n\n"
            f"• Even, adequate lighting; avoid heavy shadows on the teeth\n"
            f"• Mouth open, tongue aside, region of interest centered\n"
            f"• Steady phone with clear focus on the tooth/gum\n"
            f"• Up to four angles: front, left buccal, right buccal, occlusal\n\n"
            f"Blurry, very dark, or closed-mouth images have limited clinical value. "
            f"Image analysis in Dentiq is assistive and is not a definitive diagnosis."
            + disc,
            ["How do I start an assessment?", "What does cold sensitivity mean?"],
        )

    if hit("sensitive", "sensitivity", "cold", "sweet", "حساس", "حساسیت", "سرد", "شیرین"):
        if fa:
            return (
                f"حساسیت کوتاه و تحریک‌پذیر به سرما یا شیرینی اغلب با پوسیدگی اولیه، تحلیل لثه یا عاج در معرض هم‌خوانی دارد. "
                f"در غیاب درد خودبه‌خودی شبانه، تب یا تورم، معمولاً فوریت پایین‌تری نسبت به عفونت حاد دارد.\n\n"
                f"تا زمان معاینه: از محرک‌های خیلی سرد و شیرین پرهیز کنید؛ مسواک نرم و خمیردندان مخصوص حساسیت می‌تواند علامت را کاهش دهد. "
                f"نوبت غیر اورژانسی طی حدود ۱ تا ۲ هفته و ثبت ارزیابی در دنتیک توصیه می‌شود. "
                f"اگر درد شبانه، تورم یا تب اضافه شد، سطح فوریت را بالاتر در نظر بگیرید."
                + disc,
                ["چطور ارزیابی شروع کنم؟", "درد شبانه چه معنایی دارد؟"],
            )
        return (
            f"Brief, stimulus-related sensitivity to cold or sweets is often consistent with early caries, "
            f"gum recession, or exposed dentin. Without spontaneous night pain, fever, or swelling, urgency is usually lower than for acute infection.\n\n"
            f"Until examination: avoid strong cold/sweet triggers; a soft brush and desensitizing toothpaste may help. "
            f"A routine visit within about 1–2 weeks and an in-app assessment are appropriate. "
            f"If night pain, swelling, or fever develops, treat urgency as higher."
            + disc,
            ["How do I start an assessment?", "What does night pain mean?"],
        )

    if hit("share", "dentist", "clinician", "لینک", "اشتراک", "دندان‌پزشک", "دندانپزشک"):
        if fa:
            return (
                f"پس از مشاهدهٔ نتیجه ارزیابی می‌توانید:\n\n"
                f"• لینک امن فقط‌خواندنی برای مرور دندان‌پزشک تولید کنید\n"
                f"• نسخهٔ چاپ/PDF همان خلاصه را برای نوبت یا ارسال تهیه کنید\n"
                f"• از بخش ارجاع، کلینیک‌های فهرست‌شده در تهران یا اصفهان را ببینید\n\n"
                f"این خروجی‌ها برای هماهنگی مراقبت طراحی شده‌اند و حکم تشخیص رسمی ندارند."
                + disc,
                ["کلینیک‌ها چگونه انتخاب می‌شوند؟", "تاریخچه ارزیابی کجاست؟"],
            )
        return (
            f"After reviewing an assessment result you can:\n\n"
            f"• Generate a secure read-only link for clinician review\n"
            f"• Export the same summary via Print/PDF for appointments or messaging\n"
            f"• Use clinic referral to view listed clinics in Tehran or Isfahan\n\n"
            f"These outputs support care coordination and are not a formal diagnosis."
            + disc,
            ["How do clinics work?", "Where is assessment history?"],
        )

    if hit("clinic", "کلینیک", "تهران", "اصفهان", "ارجاع"):
        if fa:
            return (
                f"در صفحهٔ نتیجه، بخش ارجاع کلینیک را باز کنید و شهر را روی تهران یا اصفهان تنظیم نمایید. "
                f"نام مرکز، شماره تماس و ساعات کاری نمایش داده می‌شود. "
                f"زمان‌بندی نوبت را مستقیماً با کلینیک هماهنگ کنید؛ دنتیک واسط رزرو آنلاین قطعی نیست."
                + disc,
                ["چطور نتیجه را به اشتراک بگذارم؟", "چطور ارزیابی شروع کنم؟"],
            )
        return (
            f"On the result screen, open clinic referral and set the city to Tehran or Isfahan. "
            f"You will see the centre name, phone number, and hours. "
            f"Schedule directly with the clinic; Dentiq does not act as a confirmed online booking system."
            + disc,
            ["How do I share my result?", "How do I start an assessment?"],
        )

    if hit("history", "سابقه", "تاریخچه"):
        if fa:
            return (
                f"تب «سابقه» پروندهٔ ارزیابی‌های قبلی شما را نگه می‌دارد. می‌توانید نتیجه را بازبینی کنید یا در صورت نیاز مورد را حذف نمایید. "
                f"اطلاعات زمینه‌ای سلامت در تب «پروفایل» جداگانه ذخیره می‌شود."
                + disc,
                ["پروفایل چه کمکی می‌کند؟", "چطور ارزیابی شروع کنم؟"],
            )
        return (
            f"The History tab stores your prior assessments. You may reopen a result or delete an entry if needed. "
            f"Health background is maintained separately under Profile."
            + disc,
            ["How does Profile help?", "How do I start an assessment?"],
        )

    if hit("profile", "پروفایل"):
        if fa:
            return (
                f"پروفایل برای ثبت زمینهٔ بالینی شماست: سال تولد، جنسیت و سوابق مرتبط "
                f"(مانند دیابت، بارداری، فشار خون، داروهای مهم و …). "
                f"این اطلاعات در ارزیابی بعدی لحاظ می‌شود تا توصیه‌ها متناسب‌تر باشند."
                + disc,
                ["چطور ارزیابی شروع کنم؟"],
            )
        return (
            f"Profile captures clinical context: birth year, sex, and relevant history "
            f"(such as diabetes, pregnancy, blood pressure, important medicines). "
            f"These details are considered in subsequent assessments for more appropriate guidance."
            + disc,
            ["How do I start an assessment?"],
        )

    if hit(
        "emergency",
        "اورژانس",
        "breath",
        "نفس",
        "خفگ",
        "can't breathe",
        "difficulty breathing",
        "سختی تنفس",
    ):
        if fa:
            return (
                f"علائم سازگار با اورژانس می‌تواند شامل سختی تنفس یا بلع، تورم سریع صورت یا گردن، "
                f"خونریزی شدید کنترل‌نشده، یا ترومای وسیع صورت باشد. "
                f"در این شرایط بدون تأخیر به اورژانس پزشکی/دندان‌پزشکی مراجعه کنید. "
                f"{name} و دنتیک جایگزین خدمات اورژانس نیستند."
                + disc,
                ["علائم هشدار عفونت چیست؟", "چطور ارزیابی شروع کنم؟"],
            )
        return (
            f"Features consistent with emergency care include difficulty breathing or swallowing, "
            f"rapidly progressive face or neck swelling, uncontrolled severe bleeding, or major facial trauma. "
            f"Seek emergency medical/dental services without delay. "
            f"{name} and Dentiq are not substitutes for emergency care."
            + disc,
            ["What are infection warning signs?", "How do I start an assessment?"],
        )

    if hit("night", "شبانه", "nocturnal", "wakes", "بیدار"):
        if fa:
            return (
                f"دردی که شب از خواب بیدار می‌کند معمولاً نگران‌کننده‌تر از حساسیت کوتاه به سرما است و ممکن است با التهاب پالپ یا روند عفونی مرتبط باشد. "
                f"ارزیابی در دنتیک را تکمیل کنید و در صورت تب یا تورم، مراجعه زودتر حضوری را در اولویت قرار دهید."
                + disc,
                ["علائم هشدار عفونت چیست؟", "چطور ارزیابی شروع کنم؟"],
            )
        return (
            f"Pain that wakes you from sleep is typically more concerning than brief cold sensitivity and may relate to pulp inflammation or an infectious process. "
            f"Complete a Dentiq assessment and prioritise earlier in-person care if fever or swelling is also present."
            + disc,
            ["What are infection warning signs?", "How do I start an assessment?"],
        )

    if hit("who are you", "اسم", "کی هستی", "dentalk", "دنتاک", "دستیار"):
        if fa:
            return (
                f"من {name} هستم؛ دستیار حرفه‌ای پلتفرم دنتیک. "
                f"کمکتان می‌کنم مسیر ارزیابی، علائم هشدار، عکس استاندارد، اشتراک با دندان‌پزشک و کار با اپ را شفاف طی کنید. "
                f"تشخیص نهایی و درمان فقط با معاینه حضوری دندان‌پزشک انجام می‌شود."
                + disc,
                ["چطور ارزیابی شروع کنم؟", "علائم هشدار عفونت چیست؟"],
            )
        return (
            f"I am {name}, the professional assistant for the Dentiq platform. "
            f"I help you navigate assessment, warning signs, photo standards, clinician sharing, and app workflows. "
            f"Final diagnosis and treatment remain with an in-person dentist."
            + disc,
            ["How do I start an assessment?", "What are infection warning signs?"],
        )

    if hit("hello", "hi", "سلام", "درود", "help", "کمک", "راهنما"):
        if fa:
            return (
                f"سلام، من {name}، دستیار حرفه‌ای دنتیک هستم.\n\n"
                f"می‌توانم در این زمینه‌ها راهنمایی کنم:\n"
                f"• تفسیر علائم رایج و سطح فوریت\n"
                f"• نحوهٔ انجام ارزیابی و ارسال عکس استاندارد\n"
                f"• اشتراک امن نتیجه با دندان‌پزشک و ارجاع کلینیک\n"
                f"• استفاده از سابقه و پروفایل سلامت\n\n"
                f"برای تریاژ ساخت‌یافته، از «ارزیابی جدید» استفاده کنید."
                + disc,
                ["چطور ارزیابی شروع کنم؟", "علائم هشدار عفونت چیست؟", "پروتکل عکس استاندارد چیست؟"],
            )
        return (
            f"Hello — I am {name}, Dentiq’s professional assistant.\n\n"
            f"I can guide you on:\n"
            f"• Common symptoms and urgency framing\n"
            f"• Running an assessment and standard photos\n"
            f"• Secure clinician sharing and clinic referral\n"
            f"• History and health profile\n\n"
            f"For structured triage, use New assessment."
            + disc,
            ["How do I start an assessment?", "What are infection warning signs?", "What is the photo protocol?"],
        )


    # --- Voice / STT how-to (app feature) ---
    if hit(
        "voice", "speak", "mic", "microphone", "record", "speech", "dictat",
        "صدا", "گفتار", "ضبط", "میکروفون", "شروع گفتار",
        "چطور صدا", "چگونه صدا", "چطوری صدا", "صدا ضبط", "ضبط صدا", "با صدا",
        "voice input", "hold to speak",
    ):
        if fa:
            return (
                f"برای ثبت شرح علائم با صدا در دنتیک:\n\n"
                f"۱) وارد حساب شوید و تب «ارزیابی جدید» را باز کنید.\n"
                f"۲) مراحل محل درد، شدت، مدت و نشانه‌های همراه را پر کنید و به مرحلهٔ شرح علائم بروید.\n"
                f"۳) دکمهٔ «شروع گفتار» را بزنید و اجازهٔ دسترسی میکروفون را بدهید (ترجیحاً Chrome یا Edge).\n"
                f"۴) علائم را واضح بگویید؛ متن به‌صورت زنده ثبت می‌شود. در پایان «توقف» را بزنید تا جمله کامل ذخیره شود.\n"
                f"۵) در صورت نیاز متن را ویرایش کنید، عکس اضافه کنید و «تحلیل» را بزنید.\n\n"
                f"نکته: تشخیص گفتار مرورگر گاهی به اینترنت وابسته است. اگر قطع شد، دوباره شروع کنید یا همان متن را تایپ کنید. "
                f"پخش صوتی نتایج در نسخهٔ فارسی فعلاً غیرفعال است؛ ضبط گفتار برای ورود علائم فعال است."
                + disc,
                ["چطور ارزیابی شروع کنم؟", "پروتکل عکس استاندارد چیست؟", "نتیجه را چطور ببینم؟"],
            )
        return (
            f"To record symptom description by voice in Dentiq:\n\n"
            f"1) Sign in and open New assessment.\n"
            f"2) Complete pain location, severity, duration, and associated signs, then reach the symptom description step.\n"
            f"3) Tap Start speech and allow microphone access (Chrome or Edge recommended).\n"
            f"4) Speak clearly; text is captured live. Press Stop when finished so the full sentence is saved.\n"
            f"5) Edit the text if needed, add photos, then Analyze.\n\n"
            f"Note: Browser speech recognition may need internet. If it cuts off, start again or type the text. "
            f"Result text-to-speech is available in English UI; voice input for symptoms works in both languages."
            + disc,
            ["How do I start an assessment?", "What is the photo protocol?", "How do I view my result?"],
        )

    if hit(
        "login", "sign in", "sign up", "register",
        "ورود", "ثبت نام", "اکانت", "حساب", "password", "رمز",
    ):
        if fa:
            return (
                f"برای ساخت یا ورود به حساب:\n\n"
                f"• از صفحهٔ معرفی، «ساخت حساب رایگان» یا «ورود به حساب» را بزنید.\n"
                f"• ایمیل و رمز را وارد کنید. پس از ورود موفق به بخش ارزیابی و پروفایل دسترسی دارید.\n"
                f"• اگر پیام خطا دیدید، اتصال به سرور و درست بودن ایمیل/رمز را بررسی کنید."
                + disc,
                ["چطور ارزیابی شروع کنم؟", "پروفایل چه کمکی می‌کند؟"],
            )
        return (
            f"To create an account or sign in:\n\n"
            f"• From the introduction page, choose Create free account or Sign in.\n"
            f"• Enter email and password. After login you can use assessment and profile.\n"
            f"• If you see an error, check that the backend is running and credentials are correct."
            + disc,
            ["How do I start an assessment?", "How does Profile help?"],
        )

    if hit(
        "result", "why this", "چرا این", "نتیجه", "تحلیل", "confidence", "اطمینان", "فوریت",
        "نتیجه را چطور", "how do i view",
    ):
        if fa:
            return (
                f"بعد از زدن «تحلیل»، کارت نتیجه شامل این بخش‌هاست:\n\n"
                f"• سطح فوریت (معمولی / به‌زودی / ظرف ۲۴ ساعت / اورژانس)\n"
                f"• شرایط محتمل و در صورت نیاز مرحلهٔ تقریبی\n"
                f"• اقدام پیشنهادی و تشخیص‌های افتراقی\n"
                f"• «چرا این نتیجه؟» با یافته‌های متنی، منطق بالینی و در صورت وجود شواهد تصویری\n"
                f"• مسیر مراقبت و مقالات مرتبط (در صورت در دسترس بودن)\n"
                f"• چاپ/PDF، لینک امن برای دندان‌پزشک، و ارجاع کلینیک\n\n"
                f"این خروجی پشتیبان تصمیم است و جایگزین معاینه حضوری نیست."
                + disc,
                ["چطور نتیجه را با دندان‌پزشک به اشتراک بگذارم؟", "چطور ارزیابی شروع کنم؟"],
            )
        return (
            f"After Analyze, the result card includes urgency, working condition, recommended action, "
            f"Why this result, optional papers, Print/PDF, secure clinician link, and clinic referral. "
            f"Decision support only — not a substitute for an in-person exam."
            + disc,
            ["How do I share results with a dentist?", "How do I start an assessment?"],
        )

    if hit("consent", "موافقت", "رضایت", "توافق"):
        if fa:
            return (
                f"در ورود به اپ، موافقت‌نامهٔ استفادهٔ بالینی نمایش داده می‌شود. "
                f"باید آن را بپذیرید تا ارزیابی فعال شود. دنتیک تشخیص قطعی نمی‌دهد و جایگزین دندان‌پزشک نیست."
                + disc,
                ["چطور ارزیابی شروع کنم؟"],
            )
        return (
            f"On entering the app, clinical consent is shown. Accept it to use assessment. "
            f"Dentiq is not a definitive diagnosis and does not replace a dentist."
            + disc,
            ["How do I start an assessment?"],
        )

    if fa:
        return (
            f"برای پاسخ دقیق‌تر، لطفاً موضوع را مشخص‌تر بفرمایید: نوع و الگوی درد، وجود تب یا تورم، "
            f"یا اینکه درباره عکس، اشتراک نتیجه، کلینیک یا کار با اپ می‌پرسید.\n\n"
            f"برای برآورد ساخت‌یافته فوریت، «ارزیابی جدید» را اجرا کنید. "
            f"در سختی تنفس یا تورم سریع صورت، بدون تأخیر به اورژانس مراجعه نمایید."
            + disc,
            ["چطور ارزیابی شروع کنم؟", "علائم هشدار عفونت چیست؟", "پروتکل عکس استاندارد چیست؟"],
        )
    return (
        f"To answer more precisely, please specify the topic: pain pattern, fever or swelling, "
        f"or whether you need help with photos, sharing, clinics, or the app.\n\n"
        f"For structured urgency estimation, run New assessment. "
        f"If breathing is difficult or facial swelling progresses rapidly, seek emergency care without delay."
        + disc,
        ["How do I start an assessment?", "What are infection warning signs?", "What is the photo protocol?"],
    )


@router.post("/assistant", response_model=ChatResponse)
async def chat_assistant(
    payload: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ = db
    _ = current_user
    fa = _is_fa(payload.language, payload.message)
    reply, suggestions = _rules_reply(payload.message, fa)
    return ChatResponse(reply=reply, suggestions=suggestions)
