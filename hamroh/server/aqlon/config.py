"""Barcha sozlamalar .env fayldan o'qiladi."""
import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # dotenv bo'lmasa ham ishlaydi
    pass


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip().strip('"')


def _ids(name: str) -> list[int]:
    out = []
    for p in _env(name).split(","):
        p = p.strip()
        if p.lstrip("-").isdigit():
            out.append(int(p))
    return out


@dataclass
class Settings:
    company: str = field(default_factory=lambda: _env("AQLON_COMPANY", "HAMROH"))
    # yordamchi egasining ismi (murojaat uchun: "Sanjar aka"); bo'sh bo'lsa — "siz"
    owner: str = field(default_factory=lambda: _env("HAMROH_OWNER", ""))
    timezone: str = field(default_factory=lambda: _env("AQLON_TIMEZONE", "Asia/Tashkent"))
    db_path: str = field(default_factory=lambda: _env("AQLON_DB_PATH", "./hamroh.db"))
    boss_token: str = field(default_factory=lambda: _env("AQLON_BOSS_TOKEN", "change-me"))
    # ulanish kalitlarining shifrlangan doimiy ombori (Cloudflare worker); bo'sh = o'chiq
    vault_url: str = field(default_factory=lambda: _env("AQLON_VAULT_URL", ""))
    vault_sync: bool = False
    auto_send_files: bool = False  # Sozlamalar: rasm/fayl/audio guruh, kanal, xodimga tasdiqsiz   # testlarda True: fon oqimisiz
    pc_secret: str = field(default_factory=lambda: _env("AQLON_PC_SECRET", "change-me-pc"))
    demo_mode: bool = field(default_factory=lambda: _env("AQLON_DEMO_MODE", "false").lower() == "true")

    anthropic_key: str = field(default_factory=lambda: _env("ANTHROPIC_API_KEY"))
    model: str = field(default_factory=lambda: _env("AQLON_MODEL", "claude-sonnet-5-5"))
    # tekin "miya" muqobillari (Anthropic krediti bo'lmasa yoki AQLON_LLM=gemini)
    llm: str = field(default_factory=lambda: _env("AQLON_LLM", "auto"))
    gemini_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    # bepul rasm: Cloudflare Workers AI orqali (hamroh-rasm worker, Bearer token)
    rasm_url: str = field(default_factory=lambda: _env("HAMROH_RASM_URL"))
    rasm_token: str = field(default_factory=lambda: _env("HAMROH_RASM_TOKEN"))
    gemini_model: str = field(default_factory=lambda: _env("GEMINI_MODEL", "gemini-flash-latest"))
    groq_key: str = field(default_factory=lambda: _env("GROQ_API_KEY"))
    groq_model: str = field(default_factory=lambda: _env("GROQ_MODEL", "openai/gpt-oss-120b"))
    openrouter_key: str = field(default_factory=lambda: _env("OPENROUTER_API_KEY"))
    openrouter_model: str = field(default_factory=lambda: _env("OPENROUTER_MODEL", "openrouter/free"))
    gemini_key2: str = field(default_factory=lambda: _env("GEMINI_API_KEY_2"))
    cerebras_key: str = field(default_factory=lambda: _env("CEREBRAS_API_KEY"))
    cerebras_model: str = field(default_factory=lambda: _env("CEREBRAS_MODEL", "gpt-oss-120b"))
    github_models_key: str = field(default_factory=lambda: _env("GITHUB_MODELS_TOKEN"))
    github_model: str = field(default_factory=lambda: _env("GITHUB_MODEL", "openai/gpt-4.1-mini"))
    mistral_key: str = field(default_factory=lambda: _env("MISTRAL_API_KEY"))
    mistral_model: str = field(default_factory=lambda: _env("MISTRAL_MODEL", "mistral-small-latest"))
    deepseek_key: str = field(default_factory=lambda: _env("DEEPSEEK_API_KEY"))
    deepseek_model: str = field(default_factory=lambda: _env("DEEPSEEK_MODEL", "deepseek-chat"))
    # yana bepul miyalar (OpenAI-mos, haqiqiy bepul limit — Gemini tugaganda zaxira bo'ladi)
    sambanova_key: str = field(default_factory=lambda: _env("SAMBANOVA_API_KEY"))
    sambanova_model: str = field(default_factory=lambda: _env("SAMBANOVA_MODEL", "Meta-Llama-3.3-70B-Instruct"))
    nvidia_key: str = field(default_factory=lambda: _env("NVIDIA_API_KEY"))
    nvidia_model: str = field(default_factory=lambda: _env("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct"))
    chutes_key: str = field(default_factory=lambda: _env("CHUTES_API_KEY"))
    chutes_model: str = field(default_factory=lambda: _env("CHUTES_MODEL", "deepseek-ai/DeepSeek-V3-0324"))

    eleven_key: str = field(default_factory=lambda: _env("ELEVENLABS_API_KEY"))
    eleven_voice: str = field(default_factory=lambda: _env("ELEVENLABS_VOICE_ID"))
    eleven_tts_model: str = field(default_factory=lambda: _env("ELEVENLABS_TTS_MODEL", "eleven_v3"))
    muxlisa_key: str = field(default_factory=lambda: _env("MUXLISA_API_KEY"))
    # Kalitsiz zaxira o'zbek ovozi (Microsoft Edge neyron ovozi): uz-UZ-SardorNeural (erkak) / uz-UZ-MadinaNeural (ayol)
    edge_tts: bool = field(default_factory=lambda: _env("AQLON_EDGE_TTS", "true").lower() == "true")
    edge_voice: str = field(default_factory=lambda: _env("EDGE_TTS_VOICE", "uz-UZ-SardorNeural"))
    edge_rate: str = field(default_factory=lambda: _env("EDGE_TTS_RATE", "-6%"))     # yumshoq, shoshilmasdan
    edge_pitch: str = field(default_factory=lambda: _env("EDGE_TTS_PITCH", "-2Hz"))

    tg_token: str = field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN"))
    tg_boss_ids: list = field(default_factory=lambda: _ids("TELEGRAM_BOSS_IDS"))
    tg_group_id: str = field(default_factory=lambda: _env("TELEGRAM_WORK_GROUP_ID"))
    tg_channel_id: str = field(default_factory=lambda: _env("TELEGRAM_CHANNEL_ID"))
    tg_api_id: str = field(default_factory=lambda: _env("TELEGRAM_API_ID"))
    tg_api_hash: str = field(default_factory=lambda: _env("TELEGRAM_API_HASH"))

    onec_odata_url: str = field(default_factory=lambda: _env("ONEC_ODATA_URL"))
    onec_user: str = field(default_factory=lambda: _env("ONEC_USER"))
    onec_password: str = field(default_factory=lambda: _env("ONEC_PASSWORD"))

    hodim_url: str = field(default_factory=lambda: _env("HODIM_API_URL"))
    hodim_token: str = field(default_factory=lambda: _env("HODIM_AGENT_KEY") or _env("HODIM_API_TOKEN"))

    ig_user_id: str = field(default_factory=lambda: _env("INSTAGRAM_USER_ID"))
    ig_token: str = field(default_factory=lambda: _env("INSTAGRAM_ACCESS_TOKEN"))
    ig_version: str = field(default_factory=lambda: _env("INSTAGRAM_API_VERSION", "v25.0"))
    windsor_key: str = field(default_factory=lambda: _env("WINDSOR_API_KEY"))   # Instagram Windsor.ai orqali

    report_daily_time: str = field(default_factory=lambda: _env("REPORT_DAILY_TIME", "19:00"))
    report_weekly_day: str = field(default_factory=lambda: _env("REPORT_WEEKLY_DAY", "mon"))
    attendance_check_time: str = field(default_factory=lambda: _env("ATTENDANCE_CHECK_TIME", "09:15"))
    hodim_morning_time: str = field(default_factory=lambda: _env("HODIM_MORNING_TIME", "09:30"))
    morning_brief_time: str = field(default_factory=lambda: _env("MORNING_BRIEF_TIME", "08:00"))

    # Pilot rejimi: true bo'lsa HAMROH Telegramga hech narsa yubormaydi (faqat ko'rsatadi). Shaxsiy yordamchida standart — o'chiq.
    # Tasdiqsiz rejim: egasi bir marta buyursa — HAMROH "Yuboraymi?" demasdan darhol bajaradi (standart — yoqilgan).
    no_confirm: bool = field(default_factory=lambda: _env("HAMROH_TASDIQSIZ", "true").lower() != "false")
    pilot_mode: bool = field(default_factory=lambda: _env("AQLON_PILOT_MODE", "false").lower() == "true")

    # AI xarajati nazorati (USD). 1M token narxi — Anthropic narxlar sahifasidan tekshirib to'g'rilang.
    daily_budget_usd: float = field(default_factory=lambda: float(_env("AQLON_DAILY_BUDGET_USD", "0") or 0))  # 0 — cheksiz
    price_in_per_mtok: float = field(default_factory=lambda: float(_env("AQLON_PRICE_IN_PER_MTOK", "3") or 3))
    price_out_per_mtok: float = field(default_factory=lambda: float(_env("AQLON_PRICE_OUT_PER_MTOK", "15") or 15))

    # Ish vaqti (ogohlantirishlar faqat shu vaqtda; tungi hujjatlar shundan tashqarida aniqlanadi)
    work_start: str = field(default_factory=lambda: _env("WORK_START", "08:30"))
    work_end: str = field(default_factory=lambda: _env("WORK_END", "19:00"))
    alert_drop_pct: float = field(default_factory=lambda: float(_env("ALERT_DROP_PCT", "30") or 30))
    alert_discount_pct: float = field(default_factory=lambda: float(_env("ALERT_DISCOUNT_PCT", "15") or 15))

    # Qarzdorlar bo'yicha menejerlarga har dushanba avtomatik qo'ng'iroq vazifasi
    auto_debt_tasks: bool = field(default_factory=lambda: _env("AUTO_DEBT_TASKS", "true").lower() == "true")
    backup_dir: str = field(default_factory=lambda: _env("AQLON_BACKUP_DIR", "./backups"))
    # Tashqi zaxira (S3-mos: Cloudflare R2, AWS S3, Backblaze B2). Bo'sh bo'lsa — o'chirilgan.
    s3_endpoint: str = field(default_factory=lambda: _env("BACKUP_S3_ENDPOINT"))
    s3_bucket: str = field(default_factory=lambda: _env("BACKUP_S3_BUCKET"))
    s3_key_id: str = field(default_factory=lambda: _env("BACKUP_S3_KEY_ID"))
    s3_secret: str = field(default_factory=lambda: _env("BACKUP_S3_SECRET"))
    s3_region: str = field(default_factory=lambda: _env("BACKUP_S3_REGION", "auto"))
    s3_prefix: str = field(default_factory=lambda: _env("BACKUP_S3_PREFIX", "hamroh"))


settings = Settings()
