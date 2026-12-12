"""HAMROH — Windows ilovasi (HAMROH.exe). Python, cmd va buyruq yozish shart emas: yuklab oling va ishga tushiring.

* Birinchi ochilganda o'zini %LOCALAPPDATA%\\HAMROH ga ko'chiradi va kompyuter yoqilganda o'zi ishga tushadigan qiladi
* Oynada ulash kodi va holat ko'rinadi; yopilsa — soat yonidagi (tray) belgida ishlashda davom etadi
* Eski (Python) HAMROH agenti bo'lsa — uni o'chiradi va ulanish kalitini o'ziga oladi (qayta ulash shart emas)
"""
import asyncio
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import hamroh_agent as ag

STATE = {"status": "Ishga tushmoqda…", "code": "", "online": False}
HIDDEN = "--yashirin" in sys.argv


# ------------------------------------------------------------------ o'rnatish
def _single_instance() -> bool:
    if ag.OS != "Windows":
        return True
    import ctypes
    ctypes.windll.kernel32.CreateMutexW(None, False, "HAMROH_APP_YAGONA")
    return ctypes.windll.kernel32.GetLastError() != 183          # ERROR_ALREADY_EXISTS


def _install_self():
    """exe ni doimiy joyga ko'chirish, avtomatik ishga tushirish va eski Python agentni to'xtatish."""
    if not ag.FROZEN or ag.OS != "Windows":
        return
    target = ag.BASE / "HAMROH.exe"
    me = Path(sys.executable).resolve()
    if me != target.resolve():
        try:
            shutil.copy2(me, target)
        except Exception as e:  # noqa — eski nusxa ishlab turgan bo'lishi mumkin
            logging.getLogger("hamroh-app").warning("Nusxalanmadi: %s", e)
    exe = target if target.exists() else me
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                            winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "HAMROH", 0, winreg.REG_SZ, f'"{exe}" --yashirin')
    except Exception as e:  # noqa
        logging.getLogger("hamroh-app").warning("Avtomatik ishga tushirish yoqilmadi: %s", e)
    # eski Python agenti (setup.bat / setup.ps1) — ikki nusxa bir vaqtda ishlamasin
    startup = Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "HAMROH.vbs"
    if startup.exists():
        try:
            startup.unlink()
        except Exception:  # noqa
            pass
        ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*hamroh_agent.py*' -or "
              "$_.CommandLine -like '*HAMROH.vbs*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
        try:
            subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:  # noqa
            pass


# ------------------------------------------------------------------ agent bilan bog'lash
class _ToGui(logging.Handler):
    def emit(self, record):
        msg = record.getMessage()
        if "Serverga ulandi" in msg or "Akkauntga ulandi" in msg:
            STATE.update(status="✅ Ulangan — buyruqlarni kutyapman", code="", online=True)
        elif "Ulanish uzildi" in msg or "ulanib bo'lmadi" in msg:
            STATE.update(status="Internet yoki server bilan aloqa yo'q — qayta ulanmoqda…", online=False)
        elif "kalitini qabul qilmadi" in msg:
            STATE.update(status="Qayta ulash kerak — yangi kod chiqadi", online=False)
        elif "Ovoz rejimi yoqildi" in msg:
            STATE["ovoz"] = "🎙 «HAMROH, …» deb buyruq bering"
        elif "Ovoz rejimi o'chiq" in msg or "Mikrofon topilmadi" in msg:
            STATE["ovoz"] = "🎙 Ovoz ishlamayapti: Windows Sozlamalar → Maxfiylik → Mikrofon → «Ish stoli ilovalariga ruxsat»"


def _show_code(code: str, link: str = ""):
    STATE.update(code=code, link=link or "",
                 status="Ulash: quyidagi havolani brauzerda oching (HAMROH'ga kirgan bo'lsangiz o'zi ulanadi) "
                        "yoki kodni HAMROH saytiga kiriting: Telefon va noutbuk → «Qurilma ulash».", online=False)
    STATE["need_show"] = True


def _run_agent():
    ag._show = _show_code
    logging.getLogger().addHandler(_ToGui())
    while True:
        try:
            asyncio.run(ag.main())
        except Exception as e:  # noqa
            logging.getLogger("hamroh-app").warning("Agent qayta ishga tushirilmoqda: %s", e)
            time.sleep(5)


# ------------------------------------------------------------------ oyna
def _gui():
    import tkinter as tk
    from tkinter import messagebox, simpledialog

    bg, card, accent, fg, dim = "#0B1220", "#141D2E", "#5EEAD4", "#E6EDF7", "#93A1B5"
    root = tk.Tk()
    root.title("HAMROH")
    root.geometry("460x430")
    root.configure(bg=bg)
    root.resizable(False, False)
    try:
        ico = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "icon.ico"
        root.iconbitmap(default=str(ico))
    except Exception:  # noqa
        pass

    tk.Label(root, text="HAMROH", font=("Segoe UI", 26, "bold"), fg=accent, bg=bg).pack(anchor="w", padx=20, pady=(16, 0))
    tk.Label(root, text="Shaxsiy AI yordamchingiz — kompyuterni siz uchun boshqaradi", font=("Segoe UI", 10),
             fg=dim, bg=bg).pack(anchor="w", padx=20)
    box = tk.Frame(root, bg=card, padx=16, pady=14)
    box.pack(fill="x", padx=16, pady=14)
    st = tk.Label(box, text="", font=("Segoe UI", 11), fg=fg, bg=card, wraplength=400, justify="left")
    st.pack(anchor="w")
    code = tk.Label(box, text="", font=("Consolas", 34, "bold"), fg=accent, bg=card)
    code.pack(pady=(8, 0))
    hint = tk.Label(box, text="", font=("Segoe UI", 9), fg=dim, bg=card, wraplength=400, justify="left")
    hint.pack(anchor="w")
    ovoz = tk.Label(root, text="", font=("Segoe UI", 10), fg=dim, bg=bg, wraplength=420, justify="left")
    ovoz.pack(anchor="w", padx=20)
    tk.Label(root, text=f"Server: {ag.CFG.get('server_url', '')}", font=("Segoe UI", 9), fg=dim, bg=bg).pack(anchor="w", padx=20, pady=(8, 0))

    row = tk.Frame(root, bg=bg)
    row.pack(fill="x", padx=16, pady=12)

    def hide():
        root.withdraw()

    def quit_all():
        if messagebox.askyesno("HAMROH", "HAMROH to'liq o'chirilsinmi? Shundan keyin kompyuterni boshqara olmaydi "
                                         "(kompyuter qayta yoqilganda yana ishga tushadi)."):
            os._exit(0)

    def server():
        v = simpledialog.askstring("HAMROH", "HAMROH sayt manzili:", initialvalue=ag.CFG.get("server_url", ""))
        if v and v.strip():
            ag.CFG["server_url"] = v.strip()
            ag.CFG["secret"] = ""
            ag._save_cfg()
            messagebox.showinfo("HAMROH", "Saqlandi. HAMROH qayta ishga tushadi.")
            subprocess.Popen([sys.executable] + ([] if ag.FROZEN else [__file__]))
            os._exit(0)

    for t, f in (("Yashirish", hide), ("Server manzili", server), ("Chiqish", quit_all)):
        tk.Button(row, text=t, command=f, font=("Segoe UI", 10), bg=card, fg=fg, activebackground=accent,
                  relief="flat", padx=12, pady=6).pack(side="left", padx=4)
    root.protocol("WM_DELETE_WINDOW", hide)

    # tray belgisi (soat yonida): bosilsa oyna qayta ochiladi
    try:
        import pystray
        from PIL import Image
        img = Image.open(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "icon.ico")
        icon = pystray.Icon("HAMROH", img, "HAMROH", menu=pystray.Menu(
            pystray.MenuItem("Ochish", lambda *_: root.after(0, root.deiconify), default=True),
            pystray.MenuItem("Chiqish", lambda *_: root.after(0, quit_all))))
        icon.run_detached()
    except Exception:  # noqa
        root.protocol("WM_DELETE_WINDOW", root.iconify)

    def tick():
        st.config(text=STATE["status"])
        code.config(text=STATE["code"])
        if STATE["code"]:
            code.pack(pady=(8, 0))
            lk = STATE.get("link", "")
            hint.config(text=(("🔗 Bir bosishda ulash havolasi (brauzerda oching):\n" + lk + "\n\n") if lk else "") +
                             "Yoki kod bilan: HAMROH sayti → Telefon va noutbuk → «Qurilma ulash» → kodni yozing "
                             "(yoki «Ulanishni kutayotgan qurilmalar» dagi «Ulash» tugmasini bosing). "
                             "Kod siz ulamaguningizcha o'zgarmaydi.")
        else:
            code.pack_forget()
            hint.config(text="Oynani yopsangiz ham HAMROH ishlashda davom etadi (soat yonidagi belgi). "
                             "Chatda yoki ovoz bilan ayting: «Noutbukda YouTube'ni och», «Instagramda 10 ta reels ko'rsat».")
        ovoz.config(text=STATE.get("ovoz", ""))
        if STATE.pop("need_show", False):
            root.deiconify()
            root.lift()
        root.after(500, tick)

    if HIDDEN and ag.CFG.get("secret"):
        root.withdraw()
    tick()
    root.mainloop()


def main():
    if not _single_instance():
        sys.exit(0)
    _install_self()
    threading.Thread(target=_run_agent, daemon=True).start()
    _gui()


if __name__ == "__main__":
    main()
