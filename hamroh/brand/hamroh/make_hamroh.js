// HAMROH brendini yasash: cd brand/hamroh && node make_hamroh.js  (Playwright + Chromium kerak)
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
const ICONS = path.join(__dirname, '../../app/icons');
const save = (f, d) => fs.writeFileSync(f, Buffer.from(d.split(',')[1], 'base64'));
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://' + __dirname + '/make_hamroh.html');
  await p.evaluate(() => document.fonts.load('800 100px Sora').then(() => document.fonts.load('600 40px Sora')));
  const icon = (out, pad, mode) => p.evaluate(([o, pd, m]) => renderIcon(o, pd, m), [out, pad, mode]);
  const app = { 'hamroh-512.png': [512, .1, 'round'], 'hamroh-192.png': [192, .1, 'round'], 'hamroh-apple-180.png': [180, .1, 'full'],
    'hamroh-32.png': [32, -.08, 'round'], 'hamroh-maskable-512.png': [512, .2, 'full'], 'hamroh-head.png': [512, .04, 'head'] };
  for (const [f, a] of Object.entries(app)) save(path.join(ICONS, f), await icon(...a));
  save(path.join(__dirname, 'hamroh_icon_1024.png'), await icon(1024, .1, 'round'));
  save(path.join(__dirname, 'telegram_avatar.png'), await icon(640, .14, 'full'));
  save(path.join(__dirname, 'hamroh_head_transparent.png'), await icon(1024, .04, 'head'));
  for (const t of ['dark', 'light', 'transparent']) {
    save(path.join(__dirname, `hamroh_logo_horizontal_${t}.png`), await p.evaluate(t => renderLogo(t, false), t));
    save(path.join(__dirname, `hamroh_logo_${t}.png`), await p.evaluate(t => renderLogo(t, true), t));
  }
  // ilova sarlavhasi uchun yengil variantlar
  const small = async (src, dst, w) => { const d = await p.evaluate(([s, w]) => new Promise(r => { const im = new Image(); im.onload = () => {
      const c = document.createElement('canvas'); c.width = w; c.height = Math.round(im.height * w / im.width);
      const g = c.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(im, 0, 0, c.width, c.height); r(c.toDataURL('image/png')); }; im.src = s; }),
      ['data:image/png;base64,' + fs.readFileSync(src).toString('base64'), w]); save(dst, d); };
  await small(path.join(__dirname, 'hamroh_logo_horizontal_transparent.png'), path.join(ICONS, 'logo-horizontal.png'), 640);
  await small(path.join(__dirname, 'hamroh_logo_transparent.png'), path.join(ICONS, 'logo.png'), 520);
  await b.close(); console.log('ok');
})();
