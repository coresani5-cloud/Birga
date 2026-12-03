"""Kross-platforma yig'ish skripti: python build_exe.py  (Windows'da AQLonAgent.exe beradi)."""
import shutil
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
subprocess.check_call([sys.executable, "-m", "PyInstaller", "--onefile", "--noconsole", "--name", "AQLonAgent",
                       "--hidden-import", "win32timezone", str(here / "agent.py")], cwd=here)
cfg = here / "dist" / "config.json"
if not cfg.exists():
    shutil.copy(here / "config.example.json", cfg)
print("Tayyor:", here / "dist")
