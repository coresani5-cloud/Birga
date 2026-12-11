"""Testlar alohida vaqtinchalik bazada, demo ma'lumotlar bilan ishlaydi (haqiqiy kalitlar kerak emas)."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="aqlon_test_")
os.environ.update({"HAMROH_TASDIQSIZ": "false", 
    "AQLON_DB_PATH": str(Path(_tmp) / "test.db"), "AQLON_BOSS_TOKEN": "test-token", "AQLON_PC_SECRET": "pc",
    "AQLON_DEMO_MODE": "true", "AQLON_PILOT_MODE": "true", "ANTHROPIC_API_KEY": "", "TELEGRAM_BOT_TOKEN": "",
    "AQLON_BACKUP_DIR": str(Path(_tmp) / "backups"), "AQLON_DAILY_BUDGET_USD": "5",
    "HODIM_API_URL": "", "AQLON_VAULT_URL": "", "AQLON_GEMINI_LITE": "0", "HODIM_AGENT_KEY": "", "HODIM_API_TOKEN": "",
})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from aqlon import db, demo_data  # noqa: E402
from aqlon.config import settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def seeded():
    demo_data.seed(force=True)
    yield


@pytest.fixture
def pilot_off():
    settings.pilot_mode = False
    yield
    settings.pilot_mode = True
