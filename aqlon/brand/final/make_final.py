"""AQLon YAKUNIY logotipi (tasdiqlangan: 8-uslub, 5-variant "Bir oila").
Bosh + piksel belgisi; 'AQL' va 'on' bir xil ko'k gradientda, yoqish belgisining tayoqchasi oq yonadi."""
import sys
sys.path[:0] = ["../v3", "../v2"]
import make_logo_v3 as L
from v8_variants import build

BG_DARK, BG_LIGHT = "#05081a", "#f3f6fd"


def word(x, base, cap, uid):
    t, w, _ = build(5, x, base, cap, uid)
    return t, w


def save(name, w, h, body, bg):
    open(name, "w").write(L.svg(int(w), int(h), body, bg))


if __name__ == "__main__":
    for th, bg in (("dark", BG_DARK), ("light", BG_LIGHT), ("transparent", None)):
        # Vertikal (asosiy)
        W = 820
        m, mw = L.mark(0, 0, 450); m, _ = L.mark((W - mw) / 2, 60, 450)
        _, tw = word(0, 0, 130, "x"); t, _ = word((W - tw) / 2, 680, 130, f"v{th}")
        save(f"aqlon_logo_{th}.svg", W, 750, m + t, bg)
        # Gorizontal
        m, mw = L.mark(30, 30, 230)
        t, tw = word(30 + mw + 40, 205, 130, f"h{th}")
        save(f"aqlon_logo_horizontal_{th}.svg", 30 + mw + 40 + tw + 50, 290, m + t, bg)
        # Faqat yozuv
        _, tw = word(0, 0, 140, "x"); t, _ = word(50, 190, 140, f"w{th}")
        save(f"aqlon_wordmark_{th}.svg", tw + 100, 260, t, bg)
    # Ilova ikonkasi (faqat belgi)
    m, mw = L.mark(0, 0, 380); m, _ = L.mark((512 - mw) / 2, 66, 380)
    save("aqlon_icon.svg", 512, 512, '<rect width="512" height="512" rx="112" fill="#070b24"/>' + m, None)
    # Telegram avatari (dumaloq kesiladi — belgi markazda)
    m, mw = L.mark(0, 0, 430); m, _ = L.mark((640 - mw) / 2, 105, 430)
    save("telegram_avatar.svg", 640, 640, f'<rect width="640" height="640" fill="{BG_DARK}"/>' + m, None)
    # Ijtimoiy tarmoq banneri (Telegram kanal / Instagram uchun 1080x1080)
    m, mw = L.mark(0, 0, 520); m, _ = L.mark((1080 - mw) / 2, 150, 520)
    _, tw = word(0, 0, 170, "x"); t, _ = word((1080 - tw) / 2, 930, 170, "post")
    save("aqlon_post_1080.svg", 1080, 1080, m + t, BG_DARK)
    print("ok")
