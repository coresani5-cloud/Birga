import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="aqlon-test-")
os.environ.update({
    "AQLON_DB": os.path.join(_TMP, "test.db"), "AQLON_TOKEN": "test-parol", "AQLON_DEMO": "1",
    "AQLON_SCHEDULER": "0", "PC_AGENT_TOKEN": "pc-test", "ANTHROPIC_API_KEY": "", "TELEGRAM_BOT_TOKEN": "",
    "ELEVENLABS_API_KEY": "", "AQLON_BACKUP_DIR": os.path.join(_TMP, "backups"),
})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aqlon import db, demo_data  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _baza():
    db.configure(os.environ["AQLON_DB"])
    demo_data.seed(force=True)
    yield


@pytest.fixture
def toza_baza():
    """Har test uchun qayta yuklangan demo baza (yozadigan testlar uchun)."""
    demo_data.seed(force=True)
    yield


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from aqlon.api import app
    from aqlon.security import api_limiter, login_himoya
    api_limiter.tozala()
    login_himoya.tozala()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth(client):
    r = client.post("/api/login", json={"parol": "test-parol"})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}
