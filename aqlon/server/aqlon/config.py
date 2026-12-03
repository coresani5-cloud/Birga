"""AQLon sozlamalari: .env fayli va muhit o'zgaruvchilaridan o'qiladi."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = SERVER_DIR.parent


def _load_dotenv() -> None:
    """Oddiy .env o'quvchi (tashqi kutubxonasiz). Mavjud muhit o'zgaruvchilari ustun turadi."""
    for p in (SERVER_DIR / ".env", ROOT_DIR / ".env"):
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            os.environ.setdefault(k, v)


_load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _bool(name: str, default: bool) -> bool:
    v = _env(name, "1" if default else "0").lower()
    return v in ("1", "true", "ha", "yes", "on")


@dataclass
class Settings:
    token: str = field(default_factory=lambda: _env("AQLON_TOKEN", "demo"))
    db_path: str = field(default_factory=lambda: _env("AQLON_DB", str(SERVER_DIR / "data" / "aqlon.db")))
    demo: bool = field(default_factory=lambda: _bool("AQLON_DEMO", True))
    host: str = field(default_factory=lambda: _env("AQLON_HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(_env("AQLON_PORT", "8000") or 8000))
    app_dir: str = field(default_factory=lambda: _env("AQLON_APP_DIR", str(ROOT_DIR / "app")))
    backup_dir: str = field(default_factory=lambda: _env("AQLON_BACKUP_DIR", ""))
    backup_keep: int = field(default_factory=lambda: int(_env("AQLON_BACKUP_KEEP", "14") or 14))

    anthropic_key: str = field(default_factory=lambda: _env("ANTHROPIC_API_KEY"))
    model: str = field(default_factory=lambda: _env("AQLON_MODEL", "claude-opus-5-5"))
    use_fallbacks: bool = field(default_factory=lambda: _bool("AQLON_FALLBACKS", True))

    eleven_key: str = field(default_factory=lambda: _env("ELEVENLABS_API_KEY"))
    eleven_voice: str = field(default_factory=lambda: _env("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb"))

    tg_token: str = field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN"))
    tg_boss: str = field(default_factory=lambda: _env("TELEGRAM_BOSS_CHAT_ID"))
    tg_group: str = field(default_factory=lambda: _env("TELEGRAM_GROUP_ID"))
    tg_channels: dict = field(default_factory=lambda: {
        "KOER Namangan": _env("TELEGRAM_CHANNEL_KOER"),
        "SaniCore": _env("TELEGRAM_CHANNEL_SANICORE"),
    })

    pc_token: str = field(default_factory=lambda: _env("PC_AGENT_TOKEN", "demo-pc"))

    onec_url: str = field(default_factory=lambda: _env("ONEC_ODATA_URL"))
    onec_user: str = field(default_factory=lambda: _env("ONEC_USER"))
    onec_password: str = field(default_factory=lambda: _env("ONEC_PASSWORD"))
    ksb_dir: str = field(default_factory=lambda: _env("KSB_EXPORT_DIR"))
    hodim_url: str = field(default_factory=lambda: _env("HODIM_API_URL"))
    hodim_token: str = field(default_factory=lambda: _env("HODIM_API_TOKEN"))
    ig_token: str = field(default_factory=lambda: _env("INSTAGRAM_TOKEN"))
    ig_user: str = field(default_factory=lambda: _env("INSTAGRAM_USER_ID"))

    # Xavfsizlik
    rate_limit_per_min: int = field(default_factory=lambda: int(_env("AQLON_RATE_LIMIT", "240") or 240))
    login_max_attempts: int = field(default_factory=lambda: int(_env("AQLON_LOGIN_MAX", "5") or 5))
    login_window_sec: int = field(default_factory=lambda: int(_env("AQLON_LOGIN_WINDOW", "900") or 900))
    session_days: int = field(default_factory=lambda: int(_env("AQLON_SESSION_DAYS", "30") or 30))
    scheduler: bool = field(default_factory=lambda: _bool("AQLON_SCHEDULER", True))


settings = Settings()

BRENDLAR = ("KOER Namangan", "SaniCore")
