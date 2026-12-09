---
name: "video-montaj-setup"
description: "Yangi sessiyada video montaj vositalarini (Remotion, HyperFrames, FFmpeg, yt-dlp, OpenMontage) bulut muhitiga tez o'rnatish va ishlatish retsepti."
---

# Video montaj vositalarini o'rnatish (bulut sessiya)

Bulut konteyner har sessiyada yangidan boshlanadi, shuning uchun vositalarni qayta o'rnatish kerak. Quyidagi buyruqlar sinovdan o'tgan.

## 1. Asosiy vositalar
- FFmpeg allaqachon o'rnatilgan (`ffmpeg`).
- yt-dlp: `pip install -q yt-dlp --break-system-packages`

## 2. Remotion (React kod bilan video)
```bash
npm i remotion @remotion/cli react@19 react-dom@19
CH=$(node -e "console.log(require('playwright').chromium.executablePath())")
npx remotion render src/index.jsx <CompositionId> out.mp4 --browser-executable="$CH"
```
Remotion o'z brauzerini remotion.media dan yuklay olmaydi — doim `--browser-executable` bilan oldindan o'rnatilgan Chromium'ni bering.
Remotion skillari: `git clone --depth 1 https://github.com/remotion-dev/skills` va kerakli `skills/*/SKILL.md` ni o'qing (remotion-best-practices, remotion-markup, remotion-captions, remotion-render).

## 3. HyperFrames (HTML -> video, motion grafika)
```bash
npm i -g hyperframes
hyperframes init <nomi>        # skillarni ham o'rnatadi (hyperframes, hyperframes-cli, registry, media-use)
export HYPERFRAMES_BROWSER_PATH=$(node -e "console.log(require('playwright').chromium.executablePath())")
```
cdn.jsdelivr.net bloklangan bo'lishi mumkin: GSAP ni lokal qiling:
```bash
npm i gsap@3.15.0 && cp node_modules/gsap/dist/gsap.min.js .
sed -i 's#https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js#gsap.min.js#g' *.html
hyperframes render -o out.mp4 --no-browser-gpu
```
HeyGen'da bulutli loyiha kerak bo'lsa — ulangan HyperFrames MCP konnektoridan foydalaning.

## 4. OpenMontage (agentli montaj studiyasi)
`git clone --depth 1 https://github.com/calesthio/OpenMontage` — AGENT_GUIDE.md va CLAUDE.md ni o'qing; ichida remotion-composer bor.

## 5. Cheklovlar
- huggingface.co va download.pytorch.org bulutda bloklangan bo'lishi mumkin: Whisper/faster-whisper modellari, NavaiSTT (o'zbekcha subtitr) va earshot (torch + HF modellar) ishlamaydi. Agar foydalanuvchi bu domenlarni Settings > Capabilities da ruxsat bergan bo'lsa — `pip install faster-whisper` va earshot (`pip install -e earshot[mcp]`, torch CPU) o'rnatiladi.
- O'zbekcha subtitr uchun NavaiSTT: huggingface.co/abduaziz/navaistt.
- Yakuniy videoni /mnt/user-data/outputs/ ga saqlang.