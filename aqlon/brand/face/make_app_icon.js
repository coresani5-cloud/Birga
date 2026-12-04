// Ilova ikonkalari (ko'k fonda zarrachali bosh): cd brand/face && node make_app_icon.js -> PNG lar shu papkaga, keyin app/icons/ ga ko'chiring.
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://' + __dirname + '/make_app_icon.html');
  const out = { 'icon-512.png': [512, .1, false], 'icon-192.png': [192, .1, false], 'apple-touch-icon.png': [180, .08, false], 'favicon-32.png': [32, -.12, true] };
  for (const [f, [s, pad, r]] of Object.entries(out)) {
    const d = await p.evaluate(([s, pad, r]) => render(s, pad, r), [s, pad, r]);
    fs.writeFileSync(__dirname + '/' + f, Buffer.from(d.split(',')[1], 'base64'));
  }
  await b.close(); console.log('ok');
})();
