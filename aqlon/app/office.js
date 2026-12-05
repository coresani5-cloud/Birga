/* MUDIR ofisi — izometrik sahna: 11 ta AI-xodim savolga qarab o'z joyidan turib kompyuter, arxiv, kitob javoni,
   statistika doskasi, ombor, server shkafi, kassa, studiya yoki davomat terminalidan javob qidiradi.
   Bir nechta xodim ishlasa — majlis stoliga yig'iladi. Kun/tun derazada, bo'sh vaqtda choy va suhbat,
   savdo rejasi bajarilsa konfetti, kechikkan vazifalar ko'paysa vazifalar doskasi qizaradi. Xodimni bossangiz — kartasi.
   Foydalanish:
     const of = MudirOffice(canvas, { reserve: (w,h) => ({ right: .3, top: 0 }) });
     of.start('savol', { files: 1 });  await of.finish(r.tools);  of.setMetrics({ planPct, overdue, pcOnline, alerts, lowStock });
*/
(function () {
'use strict';
const RX = 16, RY = 12, TW = 64, TH = 32, WALL = 112;
const rnd = (a, b) => a + Math.random() * (b - a);
const pick = a => a[(Math.random() * a.length) | 0];
const lerp = (a, b, t) => a + (b - a) * t;
const mix = (c1, c2, t) => { const p = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)); const a = p(c1), b = p(c2);
  return '#' + a.map((v, i) => Math.round(lerp(v, b[i], t)).toString(16).padStart(2, '0')).join(''); };

/* ---------------- Xodimlar ---------------- */
const AGENTS = () => ({
  bux: { name: 'Buxgalter', role: 'Buxgalteriya va qarzlar', col: '#38bdf8', hair: '#2a1d14', skin: '#e9c39f', desk: [2, 3.6],
    spots: { arxiv: [1.0, 2.0] }, skills: ['1C buxgalteriya xatolarini tekshirish', "Qarzdorlar va to'lovlar", '1C bilan solishtirish', "SQL va 1C so'rovlari"] },
  mas: { name: 'Maslahatchi', role: 'Katalog va bilimlar', col: '#fbbf24', hair: '#3b2a1a', skin: '#efc9a6', desk: [4.7, 2.6],
    spots: { kitob: [3.8, 1.15] }, skills: ['Mahsulot katalogidan qidirish', 'Qoidalar va bilimlar kitobi', 'Umumiy maslahat'] },
  bosh: { name: 'Boshqaruvchi', role: 'Vazifalar va buyruqlar', col: '#c084fc', hair: '#222', skin: '#e2b48d', desk: [7.4, 2.6],
    spots: { kanban: [6.3, 1.0] }, skills: ['Vazifa berish va nazorat', 'Buyruqlar va ularning ijrosi', 'Muddatlarni kuzatish'] },
  it: { name: 'IT mutaxassis', role: 'Kompyuter, 1C, zaxira', col: '#2dd4bf', hair: '#1c1917', skin: '#d6a77f', desk: [10.1, 2.6],
    spots: { server: [10.4, 1.15] }, skills: ['Ofis kompyuterini boshqarish', '1C bilan sinxronlash', 'Zaxira nusxalar', 'AI xarajatlari'] },
  kad: { name: 'Kadrlar', role: 'Davomat va KPI', col: '#34d399', hair: '#111', skin: '#d8a982', desk: [12.6, 2.6],
    spots: { terminal: [12.75, 1.15] }, skills: ['Davomat (Hodim terminali)', 'Xodimlar KPI reytingi', "Xodimlar ro'yxati"] },
  anl: { name: 'Analitik', role: 'Prognoz va reja', col: '#818cf8', hair: '#3f2a1d', skin: '#f0caa6', desk: [2.2, 7.0],
    spots: { doska: [1.0, 6.2] }, skills: ['Savdo prognozi (7/30 kun)', 'Kunlik savdo rejasi', 'Trend va hafta kunlari tahlili'] },
  kot: { name: 'Kotiba', role: 'Eslatma, xabar, hujjat', col: '#e2e8f0', hair: '#4a2c1a', skin: '#f1cfae', desk: [13.6, 5.6],
    spots: {}, skills: ['Eslatmalar', 'Boshliqqa va xodimlarga xabarlar', "Yuborilgan hujjatlarni o'qish"] },
  omb: { name: 'Omborchi', role: 'Qoldiq va buyurtma', col: '#fb923c', hair: '#27272a', skin: '#cf9e76', desk: [2.6, 10.0],
    spots: { ombor: [1.2, 10.3] }, skills: ['Ombor qoldiqlari', 'Tugayotgan tovarlar', 'Buyurtma tavsiyasi'] },
  smm: { name: 'SMM menejer', role: 'Instagram va Telegram', col: '#f472b6', hair: '#1f1300', skin: '#eec39c', desk: [6.4, 9.6],
    spots: { studio: [8.3, 10.9] }, skills: ['Instagram va Telegram statistikasi', 'Post tayyorlash', 'Guruh yozishmalari tahlili'] },
  kas: { name: 'Kassir', role: 'Tushum va cheklar', col: '#a3e635', hair: '#2b1b10', skin: '#e5b991', desk: [10.0, 9.6],
    spots: {}, skills: ['Kunlik tushum va cheklar', 'Savdo hisobotlari (kun/hafta/oy)', 'Valyuta kurslari'] },
  naz: { name: 'Nazoratchi', role: 'Ogohlantirishlar', col: '#f87171', hair: '#111827', skin: '#d2a27a', desk: [13.4, 9.4],
    spots: {}, skills: ['Ogohlantirishlar: zararli sotuv, tungi hujjat', 'Qarz limiti va katta chegirmalar', 'Kompyuter uzilishi'] },
});
const MEET = { x: 8.1, y: 6.4, rx: 1.35, ry: .9 };          // majlis stoli (markaz va radius, katakda)
const LEISURE = { kuler: [15.35, 1.25], choy: [14.45, 1.25] };

/* ---------------- Server asbobi -> [xodim, joy, yozuvlar] ---------------- */
const L = {
  sql: ['💻 1C bazasiga ulanyapman…', "📑 Hujjatlarni saralayapman…", "🧮 Summalarni qo'shyapman…"],
  arxiv: ['🗄 Arxiv shkafini ochdim…', '🔍 Nakladnoylarni varaqlayapman…', '📎 Kerakli hujjatni topdim, tekshiryapman…'],
  qarz: ['📂 «Debitorlar» jildini topdim…', "🧾 To'lovlarni taqqoslayapman…", '📅 Muddatlarni tekshiryapman…'],
  kassa: ['🧾 Bugungi cheklarni sanayapman…', "💵 Naqd va plastikni ajratyapman…", "🧮 Tushumni jamlayapman…"],
  term: ["🪪 Hodim terminalidan yozuvlarni o'qiyapman…", '⏰ Kelish vaqtlarini solishtiryapman…', "📋 Ro'yxat tuzyapman…"],
  kpi: ['🏆 Xodim kartalarini ochyapman…', "📈 Ko'rsatkichlarni baholayapman…", '🥇 Reytingni tartiblayapman…'],
  doska: ['📈 Doskaga grafik chizyapman…', '🗓 Hafta kunlari ritmini topyapman…', '🔮 Keyingi kunlarni hisoblayapman…'],
  reja: ['🎯 Kunlik rejani doskaga yozyapman…', '📊 Bugungi natija bilan solishtiryapman…'],
  ombor: ['📦 Javonlarni skaner qilyapman…', '🔎 Tugayotganlarni ajratyapman…', '📝 Buyurtma ro\'yxatini yozyapman…'],
  kitob: ['📚 Katalog kitobini varaqlayapman…', '🔖 Kerakli sahifani topdim…'],
  bilim: ['📚 Qoidalar kitobini ochdim…', "✍️ Yozib qo'yyapman…"],
  kanban: ["📋 Vazifalar doskasini ko'rib chiqyapman…", '📌 Kartochkalarni surayapman…', '⏳ Muddatlarni tekshiryapman…'],
  smm: ['📱 Instagram statistikasini ochdim…', "💬 Telegram kanalini ko'ryapman…", '❤️ Layk va izohlarni sanayapman…'],
  post: ['📸 Postni tayyorlayapman…', "✈️ Kanalga yuborishga qo'yyapman…"],
  it: ['🖥 Server shkafini tekshiryapman…', "🔌 Ofis kompyuteriga ulanyapman…", '🔄 Ma\'lumotlarni sinxronlayapman…'],
  naz: ['🚨 Ogohlantirishlar pultini ko\'ryapman…', '🔍 Shubhali hujjatlarni tekshiryapman…'],
  kot: ['✉️ Xabarni tayyorlayapman…', '🔖 Muhr bosyapman…', "📤 Yuborishga qo'yyapman…"],
  esl: ['⏰ Eslatmani kalendarga yozyapman…', "📅 Vaqtini belgilayapman…"],
  doc: ["📄 Yuborilgan hujjatni o'qiyapman…", '🔍 Muhim joylarini belgilayapman…'],
};
const TOOLMAP = {
  savdo_hisoboti: ['kas', 'pc', L.kassa], valyuta_kurslari: ['kas', 'pc', ['💱 Valyuta kurslarini olyapman…']],
  qarzdorlar: ['bux', 'arxiv', L.qarz], buxgalteriya_tekshiruvi: ['bux', 'arxiv', L.arxiv], solishtirish_1c: ['bux', 'arxiv', L.arxiv],
  sql_tahlil: ['bux', 'pc', L.sql], onec_sorov: ['bux', 'pc', L.sql],
  davomat: ['kad', 'terminal', L.term], xodimlar_kpi: ['kad', 'pc', L.kpi], xodimlar_royxati: ['kad', 'pc', ["🗂 Xodimlar kartotekasini ochdim…"]],
  xodim_qoshish: ['kad', 'pc', ['🆕 Yangi xodim kartasini yozyapman…']],
  ombor_holati: ['omb', 'ombor', L.ombor], buyurtma_tavsiyasi: ['omb', 'ombor', L.ombor],
  savdo_prognozi: ['anl', 'doska', L.doska], savdo_rejasi: ['anl', 'doska', L.reja],
  mahsulot_qidirish: ['mas', 'kitob', L.kitob], eslab_qol: ['mas', 'kitob', L.bilim], unut: ['mas', 'kitob', L.bilim],
  ijtimoiy_tarmoqlar: ['smm', 'studio', L.smm], instagram_postlar: ['smm', 'studio', L.smm], telegram_post: ['smm', 'pc', L.post],
  guruh_tahlili: ['smm', 'pc', ['💬 Guruh yozishmalarini tahlil qilyapman…']],
  kompyuter: ['it', 'pc', ['🖥 Ofis kompyuterini boshqaryapman…']], sinxronlash: ['it', 'server', L.it], ai_xarajat: ['it', 'pc', ['🧾 AI xarajatlarini hisoblayapman…']],
  ogohlantirishlar: ['naz', 'pc', L.naz],
  vazifa_berish: ['bosh', 'kanban', ['🗂 Yangi vazifa kartochkasini yozyapman…', '📌 Doskaga ilyapman…']], vazifalar: ['bosh', 'kanban', L.kanban],
  vazifani_yangilash: ['bosh', 'kanban', L.kanban], buyruq_elon_qilish: ['bosh', 'kanban', ['📜 Buyruq matnini tayyorlayapman…']],
  buyruqlar_ijrosi: ['bosh', 'kanban', ['📜 Buyruqlar jurnalini ochdim…', "✍️ Kim tanishmaganini tekshiryapman…"]],
  eslatma_qoy: ['kot', 'pc', L.esl], eslatmalar: ['kot', 'pc', L.esl], eslatmani_ochir: ['kot', 'pc', L.esl],
  boshliqqa_yuborish: ['kot', 'pc', L.kot], xodimga_xabar: ['kot', 'pc', L.kot],
};
const toolInfo = n => TOOLMAP[n] || (/^hodim_/.test(n) ? ['kad', 'terminal', L.term] : ['bux', 'pc', L.sql]);
const GUESS = [
  [/kel(ma|di|gan)|davomat|kechik(di|kan)|ishga|hodim/i, 'davomat'], [/kpi|reyting|ball/i, 'xodimlar_kpi'], [/xodim|ishchi/i, 'xodimlar_royxati'],
  [/reja/i, 'savdo_rejasi'], [/prognoz|keyingi (hafta|oy)|bashorat|trend/i, 'savdo_prognozi'], [/buyurtma|tugay|qoldiq|ombor/i, 'buyurtma_tavsiyasi'],
  [/katalog|mahsulot|tovar|narx/i, 'mahsulot_qidirish'], [/instagram|telegram|kanal|post|obunachi|layk/i, 'ijtimoiy_tarmoqlar'],
  [/eslat/i, 'eslatmalar'], [/xabar (yubor|ber)|yubor/i, 'boshliqqa_yuborish'], [/vazifa|topshiriq/i, 'vazifalar'], [/buyruq/i, 'buyruqlar_ijrosi'],
  [/qoida|yodda|esla/i, 'eslab_qol'], [/ogohlantir|xavf|zarar|shubhali/i, 'ogohlantirishlar'], [/kompyuter|ekran|sinx|server/i, 'kompyuter'],
  [/qarz|debitor/i, 'qarzdorlar'], [/xato|audit|tekshir/i, 'buxgalteriya_tekshiruvi'], [/kassa|chek|naqd|plastik|tushum|savdo|sotuv|foyda|hisobot/i, 'savdo_hisoboti']];
const CHAT = [['Bugun savdo yaxshi ketyapti!', "Ha, kassada navbat bo'ldi 🙂"], ['Choy ichamizmi?', 'Albatta ☕'], ['Yangi kranlar keldimi?', 'Ertaga keladi 📦'],
  ['Hisobot tayyormi?', 'Deyarli tayyor ✅'], ["Instagramda post zo'r chiqdi", 'Layklar ko\'p ❤️'], ['Server joyidami?', 'Hammasi yashil 🟢']];

/* Ofis kartasi uslubi (bir marta) */
function injectCss() {
  if (document.getElementById('mo-css')) return;
  const st = document.createElement('style'); st.id = 'mo-css';
  st.textContent = `.mo-card{position:absolute;left:12px;bottom:52px;z-index:5;width:min(300px,calc(100% - 24px));padding:14px 16px;border-radius:16px;
  background:rgba(8,13,40,.94);border:1px solid rgba(147,197,253,.25);box-shadow:0 18px 40px rgba(0,0,0,.45);color:#e8eeff;font:13px/1.45 Sora,system-ui,sans-serif;
  backdrop-filter:blur(8px)}.mo-card h4{margin:0;font-size:15px;display:flex;align-items:center;gap:8px}.mo-card h4 i{width:14px;height:14px;border-radius:50%}
  .mo-card .r{color:#8ea0c8;font-size:12px;margin:2px 0 8px}.mo-card .n{display:flex;gap:10px;margin-bottom:8px}.mo-card .n div{flex:1;background:rgba(147,197,253,.07);
  border-radius:10px;padding:6px 8px}.mo-card .n b{display:block;font-size:17px}.mo-card ul{margin:0;padding-left:18px}.mo-card .x{position:absolute;right:8px;top:6px;
  border:0;background:none;color:#8ea0c8;font-size:18px;cursor:pointer;min-width:32px;min-height:32px}`;
  document.head.appendChild(st);
}

window.MudirOffice = function (cv, opts = {}) {
  injectCss();
  const cx = cv.getContext('2d');
  let W = 0, H = 0, dpr = 1, S = 1, OX = 0, OY = 0, OX0 = 0, AW = 0, alive = true, raf = 0;
  let pan = 0, panT = 0, dragUntil = 0;                       // telefonda: ofis kattaroq, chapga-o'ngga suriladi
  const reserve = opts.reserve || (() => ({ right: 0, top: 0 }));
  const hourFn = opts.hour || (() => { const d = new Date(); return d.getHours() + d.getMinutes() / 60; });
  function resize() {
    dpr = Math.min(2, devicePixelRatio || 1); W = cv.clientWidth; H = cv.clientHeight;
    cv.width = Math.max(1, W * dpr); cv.height = Math.max(1, H * dpr);
    const rs = reserve(W, H), aw = W * (1 - (rs.right || 0)), top = rs.top || 0, ah = H - top;
    const needW = (RX + RY) * TW / 2, needH = (RX + RY) * TH / 2 + WALL + 20;
    S = Math.max(.15, Math.min(aw / needW * (aw < 700 ? 1.65 : 1), ah / needH) * .97);
    AW = aw; OX0 = aw / 2 + (RY - RX) * TW / 4 * S; OX = OX0 + pan;
    OY = top + (ah - needH * S) / 2 + (WALL + 10) * S;
  }
  const ro = new ResizeObserver(resize); ro.observe(cv); resize();
  function clampPan(p) { const half = (RX + RY) * TW / 4 * S, room = half * 2; if (room <= AW) return 0;
    const lim = (room - AW) / 2 + 10; return Math.max(-lim, Math.min(lim, p)); }
  const iso = (x, y, z = 0) => [OX + (x - y) * TW / 2 * S, OY + (x + y) * TH / 2 * S - z * S];
  function poly(pts, fill, stroke, lw = 1) {
    cx.beginPath(); pts.forEach(([x, y], i) => i ? cx.lineTo(x, y) : cx.moveTo(x, y)); cx.closePath();
    if (fill) { cx.fillStyle = fill; cx.fill(); } if (stroke) { cx.strokeStyle = stroke; cx.lineWidth = lw; cx.stroke(); }
  }
  function box(x, y, z, w, d, h, top, left, right, edge) {
    poly([iso(x, y + d, z), iso(x + w, y + d, z), iso(x + w, y + d, z + h), iso(x, y + d, z + h)], left, edge);
    poly([iso(x + w, y, z), iso(x + w, y + d, z), iso(x + w, y + d, z + h), iso(x + w, y, z + h)], right, edge);
    poly([iso(x, y, z + h), iso(x + w, y, z + h), iso(x + w, y + d, z + h), iso(x, y + d, z + h)], top, edge);
  }
  const wallQuad = (x0, x1, z0, z1) => [iso(x0, 0, z0), iso(x1, 0, z0), iso(x1, 0, z1), iso(x0, 0, z1)];
  const lwallQuad = (y0, y1, z0, z1) => [iso(0, y0, z0), iso(0, y1, z0), iso(0, y1, z1), iso(0, y0, z1)];
  function rr(x, y, w, h, r) { cx.beginPath(); cx.moveTo(x + r, y); cx.arcTo(x + w, y, x + w, y + h, r); cx.arcTo(x + w, y + h, x, y + h, r); cx.arcTo(x, y + h, x, y, r); cx.arcTo(x, y, x + w, y, r); cx.closePath(); }

  /* ---------------- holat ---------------- */
  const AG = AGENTS();
  for (const k in AG) { const a = AG[k]; a.seat = [a.desk[0] + .6, a.desk[1] + 1.45]; a.spots.pc = a.seat;
    Object.assign(a, { id: k, x: a.seat[0], y: a.seat[1], tx: null, ty: null, act: 'idle', target: null, bubble: '', full: '', bt: 0,
      lines: [], li: 0, lt: 0, face: 1, step: 0, sx: 0, sy: 0, idleAt: performance.now() + rnd(12000, 45000), leisureEnd: 0, note: '' }); }
  const FX = { papers: [], arxiv: 0, doska: 1, kanban: 0, holo: 0, kitob: 0, confetti: [], banner: 0, meet: false };
  const M = { planPct: null, overdue: 0, pcOnline: true, alerts: 0, lowStock: 0, lastWarn: 0 };
  const dayKey = () => 'mudir-ofis-' + new Date().toISOString().slice(0, 10);
  let counts = {}; try { counts = JSON.parse(localStorage.getItem(dayKey()) || '{}'); } catch (e) {}
  const saveCounts = () => { try { localStorage.setItem(dayKey(), JSON.stringify(counts)); } catch (e) {} };
  let onTeam = opts.onTeam || (() => {});
  const team = () => onTeam(Object.values(AG).map(a => ({ id: a.id, name: a.name, col: a.col, act: a.act })));
  let working = new Set(), t0 = 0;

  function goTo(a, spot, act, lines) {
    const p = Array.isArray(spot) ? spot : (a.spots[spot] || a.seat);
    a.tx = p[0]; a.ty = p[1]; a.target = Array.isArray(spot) ? 'custom' : spot; a.act = act;
    a.lines = lines || []; a.li = 0; a.lt = 0; a.full = a.lines[0] || ''; a.bt = 0; a.bubble = ''; team();
  }
  function sit(a) { goTo(a, 'pc', 'idle', []); a.idleAt = performance.now() + rnd(12000, 30000); }
  function home(a) {
    goTo(a, 'pc', 'return', ["✅ Topdim! MUDIR'ga uzatyapman"]);
    setTimeout(() => { if (a.act === 'return') { a.act = 'idle'; a.lines = []; a.bubble = ''; a.idleAt = performance.now() + rnd(12000, 30000); team(); } }, 2400);
  }

  /* ---------------- kun va tun ---------------- */
  function daylight(h) { if (h >= 7.5 && h < 17.5) return 1; if (h >= 5.5 && h < 7.5) return (h - 5.5) / 2; if (h >= 17.5 && h < 20) return 1 - (h - 17.5) / 2.5; return 0; }
  function sky(h) {
    if (h >= 5.5 && h < 8) return ['#1e3a8a', '#fb923c'];
    if (h >= 8 && h < 17) return ['#38bdf8', '#bae6fd'];
    if (h >= 17 && h < 20) return ['#6d28d9', '#f97316'];
    return ['#050a1c', '#0b1638'];
  }

  /* ---------------- chizish ---------------- */
  function drawRoom(t, h, day) {
    const f1 = mix('#0f1838', '#22325f', day), f2 = mix('#121d42', '#273a6c', day);
    for (let i = 0; i < RX; i++) for (let j = 0; j < RY; j++)
      poly([iso(i, j), iso(i + 1, j), iso(i + 1, j + 1), iso(i, j + 1)], (i + j) % 2 ? f1 : f2, 'rgba(120,160,255,.06)');
    poly(wallQuad(0, RX, 0, WALL), mix('#16224f', '#2b3f7a', day), 'rgba(147,197,253,.12)');
    poly(lwallQuad(0, RY, 0, WALL), mix('#111a40', '#22346a', day), 'rgba(147,197,253,.12)');
    // derazalar: osmon vaqtga qarab
    const [s1, s2] = sky(h), lightsOn = h >= 18 || h < 6.5;
    for (const wx of [.9, 8.1]) {
      const q = wallQuad(wx, wx + 1.6, 34, 94), g = cx.createLinearGradient(0, q[3][1], 0, q[0][1]); g.addColorStop(0, s1); g.addColorStop(1, s2);
      poly(q, g, 'rgba(203,213,225,.55)', 1.5);
      if (day < .3) for (let k = 0; k < 8; k++) { const p = iso(wx + .12 + (k * .19) % 1.4, 0, 70 + (k * 13) % 22); cx.fillStyle = `rgba(255,255,255,${.4 + .4 * Math.sin(t * 2 + k)})`; cx.fillRect(p[0], p[1], 1.4 * S, 1.4 * S); }
      if (day > .6) { const c = iso(wx + .5 + ((t * .03) % 1.2), 0, 80); cx.fillStyle = 'rgba(255,255,255,.85)'; cx.beginPath(); cx.ellipse(c[0], c[1], 9 * S, 4 * S, -.45, 0, 7); cx.fill(); }
      for (let b = 0; b < 5; b++) { const bx = wx + .05 + b * .31, bh = 10 + ((b * 17) % 18);
        poly(wallQuad(bx, bx + .26, 34, 34 + bh), mix('#0b1430', '#475569', day * .6), null);
        if (lightsOn) for (let k = 0; k < 3; k++) { const p = iso(bx + .06 + (k % 2) * .1, 0, 37 + k * 4); cx.fillStyle = `rgba(253,224,71,${.5 + .3 * Math.sin(t + b + k)})`; cx.fillRect(p[0], p[1], 1.6 * S, 1.6 * S); } }
      poly([iso(wx + .8, 0, 34), iso(wx + .82, 0, 34), iso(wx + .82, 0, 94), iso(wx + .8, 0, 94)], 'rgba(203,213,225,.55)');
      if (day > .4) { cx.save(); cx.globalAlpha = .1 * day; poly([iso(wx, .1), iso(wx + 1.6, .1), iso(wx + 2.6, 2.4), iso(wx + 1, 2.4)], '#fde68a'); cx.restore(); }
    }
    // MUDIR yozuvi (neon)
    const lg = iso(3.9, 0, 98); cx.save(); cx.font = `700 ${15 * S}px Sora, sans-serif`; cx.fillStyle = '#071233'; cx.strokeStyle = '#7dd3fc';
    cx.shadowColor = '#38bdf8'; cx.shadowBlur = 12 * S; cx.lineWidth = 1.4 * S; cx.textAlign = 'center';
    cx.setTransform(dpr, .5 * dpr, 0, dpr, lg[0] * dpr, lg[1] * dpr); cx.strokeText('MUDIR', 0, 0); cx.fillText('MUDIR', 0, 0); cx.restore();
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    // vazifalar doskasi (kanban) — kechikkanlar ko'paysa qizaradi
    { const x0 = 5.2, w = 2.2, red = M.overdue >= 3, pulse = red ? .5 + .5 * Math.sin(t * 4) : 0;
      poly(wallQuad(x0, x0 + w, 30, 86), red ? mix('#e8eefc', '#fecaca', .5 + pulse * .5) : '#e8eefc', red ? `rgba(239,68,68,${.6 + pulse * .4})` : '#94a3b8', red ? 3 : 1);
      const cols = ['#fca5a5', '#fde68a', '#86efac'];
      for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) { const u = x0 + .15 + c * .7, v = 76 - r * 14;
        const uu = FX.kanban > 0 && c === 1 && r === 0 ? u + .7 * Math.min(1, FX.kanban) : u;
        poly(wallQuad(uu, uu + .45, v - 9, v), red && c === 0 ? '#ef4444' : cols[c], null); }
      if (red) { const p = iso(x0 + w / 2, 0, 92); cx.fillStyle = '#ef4444'; cx.font = `700 ${Math.max(10, 13 * S)}px Sora,sans-serif`; cx.textAlign = 'center'; cx.fillText(`⚠ ${M.overdue} ta kechikkan`, p[0], p[1]); cx.textAlign = 'start'; } }
    // davomat terminali — kadrlar
    { const x0 = 12.2, w = 1.1; poly(wallQuad(x0, x0 + w, 40, 88), '#0b1220', '#34d399');
      for (let r = 0; r < 5; r++) { const on = FX.term && ((t * 3) | 0) % 5 === r, v = 82 - r * 8.5;
        poly(wallQuad(x0 + .1, x0 + w - .1, v - 5, v), on ? '#34d399' : 'rgba(52,211,153,.25)', null); } }
    // statistika doskasi — analitik (chap devor)
    { const y0 = 5.4, d = 1.9; poly(lwallQuad(y0, y0 + d, 30, 86), '#f1f5ff', '#94a3b8');
      const pts = [8, 14, 11, 22, 19, 30, 36], k = Math.max(.15, FX.doska); cx.beginPath();
      for (let i = 0; i < pts.length * k; i++) { const q = iso(0, y0 + .15 + i * (d - .3) / 6, 42 + pts[i]); i ? cx.lineTo(q[0], q[1]) : cx.moveTo(q[0], q[1]); }
      cx.strokeStyle = '#2563eb'; cx.lineWidth = 2.2 * S; cx.stroke();
      for (let i = 0; i < 4; i++) { const b = iso(0, y0 + .3 + i * .4, 34), hh = (6 + i * 4) * S; cx.fillStyle = '#93c5fd'; cx.fillRect(b[0] - 2 * S, b[1] - hh, 4 * S, hh); }
      if (M.planPct != null) { const p = iso(0, y0 + d / 2, 90); cx.fillStyle = M.planPct >= 100 ? '#4ade80' : '#e8eeff'; cx.font = `700 ${Math.max(10, 13 * S)}px Sora,sans-serif`; cx.textAlign = 'center';
        cx.fillText(`Reja: ${Math.round(M.planPct)}%`, p[0], p[1]); cx.textAlign = 'start'; } }
    // tungi chiroq dog'lari
    if (day < .7) { cx.save(); cx.globalCompositeOperation = 'lighter';
      for (const a of Object.values(AG)) { const c = iso(a.desk[0] + .7, a.desk[1] + .4), r = 70 * S, g = cx.createRadialGradient(c[0], c[1], 0, c[0], c[1], r);
        g.addColorStop(0, `rgba(253,224,141,${.16 * (1 - day)})`); g.addColorStop(1, 'rgba(253,224,141,0)'); cx.fillStyle = g; cx.beginPath(); cx.ellipse(c[0], c[1], r, r / 2, 0, 0, 7); cx.fill(); }
      cx.restore(); }
  }

  /* Pol ustidagi buyumlar: har biri chuqurlik bo'yicha tartiblanadi */
  function props(t, items) {
    const add = (d, f) => items.push({ d, f });
    // arxiv shkaflari — buxgalter
    add(1.5, () => { for (let i = 0; i < 3; i++) box(.15, .8 + i * .75, 0, .55, .7, 62, '#64748b', '#475569', '#334155', 'rgba(0,0,0,.3)');
      if (FX.arxiv > .02) { const o = FX.arxiv * .35; box(.7, 1.65, 30, o, .55, 12, '#94a3b8', '#64748b', '#475569', null);
        for (let k = 0; k < 4; k++) { const q = iso(.7 + o * .6, 1.75 + k * .12, 42); cx.fillStyle = '#f8fafc'; cx.fillRect(q[0] - 3 * S, q[1] - 6 * S, 6 * S, 7 * S); } } });
    // kitob javoni — maslahatchi
    add(3.2, () => { const x0 = 2.8, w = 2.0; box(x0, .1, 0, w, .45, 72, '#5b4029', '#4a3321', '#3b2a1a', 'rgba(0,0,0,.3)');
      const sp = ['#ef4444', '#3b82f6', '#22c55e', '#eab308', '#a855f7', '#f97316', '#14b8a6', '#e11d48'];
      for (let sh = 0; sh < 3; sh++) for (let b = 0; b < 8; b++) { const u = x0 + .1 + b * .23, z = 8 + sh * 22, out = FX.kitob > 0 && sh === 1 && b === 3 ? .25 * FX.kitob : 0, hh = 15 + ((b * 7 + sh * 3) % 5);
        poly([iso(u, .55 + out, z), iso(u + .17, .55 + out, z), iso(u + .17, .55 + out, z + hh), iso(u, .55 + out, z + hh)], sp[(b + sh * 3) % 8], 'rgba(0,0,0,.25)'); } });
    // server shkafi — IT
    add(11, () => { const bad = !M.pcOnline, x0 = 9.9; box(x0, .1, 0, 1.0, .6, 84, '#1f2937', '#111827', '#0b1220', 'rgba(56,189,248,.25)');
      for (let r = 0; r < 7; r++) for (let k = 0; k < 4; k++) { const on = Math.sin(t * (3 + k) + r * 1.7 + k) > (AG.it.target === 'server' && AG.it.act === 'work' ? -.6 : .2);
        const p = iso(x0 + .15 + k * .2, .7, 12 + r * 10); cx.fillStyle = bad ? (on ? '#ef4444' : '#450a0a') : (on ? '#22c55e' : '#064e3b'); cx.fillRect(p[0], p[1], 2.4 * S, 2.4 * S); }
      if (bad) { const p = iso(x0 + .5, .4, 96); cx.fillStyle = '#ef4444'; cx.font = `700 ${Math.max(10, 12 * S)}px Sora,sans-serif`; cx.textAlign = 'center'; cx.fillText('⚠ PC uzilgan', p[0], p[1]); cx.textAlign = 'start'; } });
    // choy stoli va kuler
    add(14.9, () => { box(14.0, .1, 0, 1.0, .6, 26, '#e5e7eb', '#9ca3af', '#6b7280', 'rgba(0,0,0,.2)');
      const k = iso(14.3, .4, 26); cx.fillStyle = '#f97316'; cx.beginPath(); cx.arc(k[0], k[1] - 5 * S, 5 * S, 0, 7); cx.fill();
      for (let i = 0; i < 3; i++) { const c = iso(14.6 + i * .12, .45, 26); cx.fillStyle = '#fff'; cx.fillRect(c[0] - 1.6 * S, c[1] - 4 * S, 3.2 * S, 4 * S); }
      if (Object.values(AG).some(a => a.note === 'choy' && a.tx === null)) for (let i = 0; i < 3; i++) { const s = iso(14.3, .4, 40 + ((t * 20 + i * 8) % 22)); cx.fillStyle = 'rgba(255,255,255,.35)'; cx.beginPath(); cx.arc(s[0] + Math.sin(t * 3 + i) * 3 * S, s[1], 2.5 * S, 0, 7); cx.fill(); } });
    add(15.9, () => { box(15.2, .15, 0, .5, .5, 32, '#f1f5f9', '#cbd5e1', '#94a3b8', null);
      const b = iso(15.45, .4, 32); cx.fillStyle = 'rgba(125,211,252,.75)'; cx.beginPath(); cx.ellipse(b[0], b[1] - 9 * S, 6 * S, 10 * S, 0, 0, 7); cx.fill(); });
    // ombor javonlari — omborchi (chap devor bo'yida)
    add(10.6, () => { for (let i = 0; i < 3; i++) { const y = 9.0 + i * .9; box(.15, y, 0, .8, .8, 64, null, '#475569', '#334155', 'rgba(0,0,0,.35)');
        for (let sh = 0; sh < 3; sh++) for (let b = 0; b < 2; b++) { const low = M.lowStock > 0 && i === 1 && sh === 1 && b === 0;
          const lit = AG.omb.target === 'ombor' && AG.omb.act === 'work' && ((t * 2 | 0) % 6) === sh * 2 + b;
          box(.25 + b * .35, y + .15, 4 + sh * 20, .3, .5, 14, low ? '#ef4444' : lit ? '#fde68a' : '#d6a86b', low ? '#b91c1c' : '#b4874f', low ? '#991b1b' : '#9a713f', null); } }
      if (AG.omb.target === 'ombor' && AG.omb.act === 'work' && AG.omb.tx === null) { const a = iso(AG.omb.x - .2, AG.omb.y, 28), b = iso(.9, 9.9 + Math.sin(t * 3) * .8, 30 + Math.sin(t * 5) * 10);
        cx.strokeStyle = 'rgba(239,68,68,.85)'; cx.lineWidth = 1.3 * S; cx.beginPath(); cx.moveTo(a[0], a[1]); cx.lineTo(b[0], b[1]); cx.stroke(); } });
    // SMM studiyasi: halqali chiroq va shtativ
    add(19.6, () => { const on = AG.smm.act === 'work', b = iso(8.9, 10.3, 0), top = iso(8.9, 10.3, 58);
      cx.strokeStyle = '#334155'; cx.lineWidth = 2 * S; cx.beginPath(); cx.moveTo(b[0], b[1]); cx.lineTo(top[0], top[1]); cx.stroke();
      cx.lineWidth = 4 * S; cx.strokeStyle = on ? '#fbcfe8' : '#64748b'; if (on) { cx.shadowColor = '#f472b6'; cx.shadowBlur = 18 * S; }
      cx.beginPath(); cx.ellipse(top[0], top[1] - 10 * S, 11 * S, 13 * S, 0, 0, 7); cx.stroke(); cx.shadowBlur = 0;
      cx.fillStyle = '#0f172a'; rr(top[0] - 3 * S, top[1] - 16 * S, 6 * S, 11 * S, 1.5 * S); cx.fill();
      if (on) for (let i = 0; i < 3; i++) { const p = iso(8.9, 10.3, 70 + ((t * 25 + i * 9) % 30)); cx.fillStyle = `rgba(244,114,182,${1 - ((t * 25 + i * 9) % 30) / 30})`; cx.font = `${10 * S}px sans-serif`; cx.fillText('❤', p[0] + 6 * S + i * 4 * S, p[1]); } });
    // majlis stoli + MUDIR gologrammasi
    add(MEET.x + MEET.y + .2, () => { const c = iso(MEET.x, MEET.y, 22), rx = MEET.rx * TW / 2 * S * 1.4, ry = rx / 2;
      cx.fillStyle = '#3b2a1a'; cx.beginPath(); cx.ellipse(c[0], c[1] + 6 * S, rx, ry, 0, 0, 7); cx.fill();
      const leg = iso(MEET.x, MEET.y, 0); cx.fillStyle = '#2a1d12'; cx.fillRect(leg[0] - 3 * S, c[1], 6 * S, leg[1] - c[1]);
      cx.fillStyle = '#7c5a3c'; cx.beginPath(); cx.ellipse(c[0], c[1], rx, ry, 0, 0, 7); cx.fill(); cx.strokeStyle = 'rgba(0,0,0,.3)'; cx.stroke();
      const r = 18 * S; cx.strokeStyle = `rgba(56,189,248,${.4 + .3 * Math.sin(t * 2) + FX.holo * .3})`; cx.lineWidth = 2 * S; cx.beginPath(); cx.ellipse(c[0], c[1], r, r / 2, 0, 0, 7); cx.stroke();
      const g = cx.createLinearGradient(0, c[1] - 70 * S, 0, c[1]); g.addColorStop(0, 'rgba(56,189,248,0)'); g.addColorStop(1, `rgba(56,189,248,${.12 + FX.holo * .3})`);
      cx.fillStyle = g; cx.beginPath(); cx.moveTo(c[0] - r, c[1]); cx.lineTo(c[0] - r * .5, c[1] - 70 * S); cx.lineTo(c[0] + r * .5, c[1] - 70 * S); cx.lineTo(c[0] + r, c[1]); cx.fill(); });
    // o'simliklar
    for (const [x, y] of [[15.4, 3.2], [.6, 12 - .6], [15.4, 11.4], [5.2, 6.2]]) add(x + y, () => { box(x - .2, y - .2, 0, .4, .4, 12, '#334155', '#1e293b', '#0f172a', null);
      const q = iso(x, y, 30); cx.fillStyle = '#16a34a'; cx.beginPath(); cx.ellipse(q[0], q[1], 14 * S, 18 * S, 0, 0, 7); cx.fill();
      cx.fillStyle = '#22c55e'; cx.beginPath(); cx.ellipse(q[0] - 5 * S, q[1] - 6 * S, 8 * S, 10 * S, 0, 0, 7); cx.fill(); });
  }
  function drawDesk(a, t) {
    const [x, y] = a.desk, onPc = a.act === 'work' && a.target === 'pc' && a.tx === null;
    box(x, y, 0, 1.4, .8, 24, '#7c5a3c', '#5b4029', '#4a3321', 'rgba(0,0,0,.25)');
    const screens = a.id === 'naz' ? [-.42, 0, .42] : [0];
    for (const off of screens) {
      const sx = x + .5 + off; box(sx, y + .12, 24, .46, .08, 18, '#1f2937', '#111827', '#0b1220', null);
      const p = [iso(sx + .02, y + .2, 26), iso(sx + .44, y + .2, 26), iso(sx + .44, y + .2, 41), iso(sx + .02, y + .2, 41)];
      const alarm = a.id === 'naz' && (M.alerts > 0 || a.act === 'work');
      poly(p, onPc || (a.id === 'naz' && a.act === 'work') ? '#0c4a6e' : alarm && off === 0 ? '#450a0a' : '#0b1b3a', null);
      if (onPc || (a.id === 'naz' && a.act === 'work')) { cx.save(); cx.beginPath(); p.forEach(([u, v], i) => i ? cx.lineTo(u, v) : cx.moveTo(u, v)); cx.clip();
        for (let r = 0; r < 6; r++) { const v = 26 + ((r * 2.6 + t * 9) % 15), q1 = iso(sx + .05, y + .2, v), q2 = iso(sx + .05 + rnd(.12, .36), y + .2, v);
          cx.strokeStyle = 'rgba(125,211,252,.9)'; cx.lineWidth = 1.2 * S; cx.beginPath(); cx.moveTo(q1[0], q1[1]); cx.lineTo(q2[0], q2[1]); cx.stroke(); }
        cx.restore(); }
    }
    if (a.id === 'naz' && (M.alerts > 0 || a.act === 'work')) { const b = iso(x + 1.2, y + .3, 30); box(x + 1.1, y + .2, 24, .2, .2, 4, '#7f1d1d', '#7f1d1d', '#7f1d1d', null);
      cx.fillStyle = `rgba(239,68,68,${.5 + .5 * Math.sin(t * 8)})`; cx.beginPath(); cx.arc(b[0], b[1] - 3 * S, 4 * S, 0, 7); cx.fill();
      cx.fillStyle = `rgba(239,68,68,${.12 + .1 * Math.sin(t * 8)})`; cx.beginPath(); cx.arc(b[0], b[1] - 3 * S, 22 * S, 0, 7); cx.fill(); }
    if (a.id === 'kas') { box(x + 1.0, y + .25, 24, .32, .35, 10, '#334155', '#1e293b', '#0f172a', null);
      const p = iso(x + 1.16, y + .3, 36); cx.fillStyle = '#22c55e'; cx.fillRect(p[0] - 4 * S, p[1] - 3 * S, 8 * S, 4 * S);
      if (a.act === 'work') { const len = 6 + ((t * 10) % 14); const q = iso(x + 1.16, y + .6, 30); cx.fillStyle = '#f8fafc'; cx.fillRect(q[0] - 3 * S, q[1], 6 * S, len * S);
        for (let i = 0; i < 3; i++) { const c = iso(x + .2 + i * .15, y + .5, 24 + Math.abs(Math.sin(t * 6 + i)) * 8); cx.fillStyle = '#facc15'; cx.beginPath(); cx.ellipse(c[0], c[1], 3 * S, 1.6 * S, 0, 0, 7); cx.fill(); } } }
    if (a.id === 'kot') { const st = iso(x + 1.05, y + .45, 24 + (a.act === 'work' ? Math.abs(Math.sin(t * 7)) * 10 : 0));
      cx.fillStyle = '#7c2d12'; cx.fillRect(st[0] - 2.5 * S, st[1] - 9 * S, 5 * S, 7 * S); cx.fillStyle = '#dc2626'; cx.fillRect(st[0] - 4 * S, st[1] - 2 * S, 8 * S, 2 * S);
      box(x + .1, y + .1, 24, .3, .1, 12, '#fff', '#e5e7eb', '#d1d5db', null); const c = iso(x + .25, y + .18, 33); cx.fillStyle = '#ef4444'; cx.fillRect(c[0] - 4 * S, c[1] - 2 * S, 8 * S, 2.5 * S); }
    box(x + .15, y + .45, 24, .4, .2, 1.5, '#cbd5e1', '#94a3b8', '#64748b', null);
    box(a.seat[0] - .25, a.seat[1] - .1, 0, .5, .5, 12, '#1e293b', '#0f172a', '#0b1220', null);
  }
  function drawPerson(a, t) {
    const [px, py] = iso(a.x, a.y, 0), s = S, walk = a.tx !== null, busy = a.act === 'work' || a.act === 'meet';
    const bob = walk ? Math.abs(Math.sin(a.step * 9)) * 2.5 * s : 0;
    cx.fillStyle = 'rgba(0,0,0,.35)'; cx.beginPath(); cx.ellipse(px, py, 11 * s, 5 * s, 0, 0, 7); cx.fill();
    const sw = walk ? Math.sin(a.step * 9) * 5 * s : 0; cx.strokeStyle = '#1e293b'; cx.lineWidth = 4 * s; cx.lineCap = 'round';
    cx.beginPath(); cx.moveTo(px - 3 * s, py - 16 * s - bob); cx.lineTo(px - 3 * s + sw, py - 2 * s); cx.moveTo(px + 3 * s, py - 16 * s - bob); cx.lineTo(px + 3 * s - sw, py - 2 * s); cx.stroke();
    const by = py - 36 * s - bob; cx.fillStyle = a.col; rr(px - 9 * s, by, 18 * s, 22 * s, 7 * s); cx.fill();
    cx.fillStyle = 'rgba(255,255,255,.18)'; rr(px - 9 * s, by, 18 * s, 6 * s, 5 * s); cx.fill();
    const arm = busy && !walk ? Math.sin(t * 14) * 3 * s : 0; cx.strokeStyle = a.col; cx.lineWidth = 4 * s;
    const drink = a.note && a.tx === null;                 // choy yoki suv ichyapti
    cx.beginPath(); cx.moveTo(px - 8 * s, by + 5 * s); cx.lineTo(px - 11 * s * a.face, by + 16 * s + arm);
    cx.moveTo(px + 8 * s, by + 5 * s); cx.lineTo(px + (drink ? 5 : 12) * s * a.face, by + (drink ? -2 : 14) * s - arm); cx.stroke();
    if (drink && a.note !== 'suhbat') { cx.fillStyle = a.note === 'choy' ? '#fff' : '#7dd3fc'; cx.fillRect(px + 4 * s * a.face - 2.5 * s, by - 7 * s, 5 * s, 6 * s); }
    const hy = by - 9 * s; cx.fillStyle = a.skin; cx.beginPath(); cx.arc(px, hy, 8.5 * s, 0, 7); cx.fill();
    cx.fillStyle = a.hair; cx.beginPath(); cx.arc(px, hy - 2 * s, 8.8 * s, Math.PI * 1.05, Math.PI * 1.95); cx.fill();
    cx.fillStyle = '#0f172a'; cx.fillRect(px + 2.5 * s * a.face - s, hy - s, 2 * s, 2 * s);
    if (busy) { cx.strokeStyle = a.col; cx.globalAlpha = .5 + .4 * Math.sin(t * 5); cx.lineWidth = 2 * s; cx.beginPath(); cx.ellipse(px, hy - 13 * s, 9 * s, 3 * s, 0, 0, 7); cx.stroke(); cx.globalAlpha = 1; }
    if (hover === a) { cx.strokeStyle = 'rgba(255,255,255,.7)'; cx.lineWidth = 1.5; cx.beginPath(); cx.ellipse(px, py, 14 * s, 6.5 * s, 0, 0, 7); cx.stroke(); }
    a.sx = px; a.sy = hy - 20 * s; a.hit = [px - 13 * s, hy - 12 * s, 26 * s, py - hy + 14 * s];
  }
  function drawBubble(a) {
    if (!a.bubble) return;
    const fs = Math.max(10.5, Math.min(13.5, 12.5 * S * 1.1)); cx.font = `600 ${fs}px Sora, sans-serif`;
    const aw = W * (1 - (reserve(W, H).right || 0));
    const w = Math.min(cx.measureText(a.full).width + 22, aw * .9), h = fs + 14;
    const x = Math.max(6, Math.min(aw - w - 6, a.sx - w / 2)), y = Math.max(4, a.sy - h - 8);
    cx.fillStyle = 'rgba(8,14,40,.92)'; rr(x, y, w, h, 12); cx.fill(); cx.strokeStyle = a.col; cx.lineWidth = 1.2; cx.stroke();
    cx.beginPath(); cx.moveTo(a.sx - 5, y + h); cx.lineTo(a.sx, y + h + 7); cx.lineTo(a.sx + 5, y + h); cx.fillStyle = 'rgba(8,14,40,.92)'; cx.fill();
    cx.fillStyle = '#e8eeff'; cx.textBaseline = 'middle'; cx.save(); cx.beginPath(); cx.rect(x + 8, y, w - 16, h); cx.clip(); cx.fillText(a.bubble, x + 11, y + h / 2 + 1); cx.restore();
    cx.textBaseline = 'alphabetic';
  }
  function drawPapers(dt) {
    for (const p of FX.papers) { p.vz -= 60 * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; p.r += p.vr * dt; p.life -= dt;
      const q = iso(p.x, p.y, Math.max(0, p.z)); cx.save(); cx.translate(q[0], q[1]); cx.rotate(p.r);
      cx.fillStyle = `rgba(248,250,252,${Math.min(1, p.life)})`; cx.fillRect(-4 * S, -5 * S, 8 * S, 10 * S);
      cx.fillStyle = `rgba(100,116,139,${Math.min(1, p.life)})`; for (let k = 0; k < 3; k++) cx.fillRect(-2.5 * S, (-3 + k * 2.5) * S, 5 * S, .8 * S); cx.restore(); }
    FX.papers = FX.papers.filter(p => p.life > 0);
  }
  function drawConfetti(dt, t) {
    for (const c of FX.confetti) { c.vy += 260 * dt; c.x += c.vx * dt; c.y += c.vy * dt; c.r += c.vr * dt; c.life -= dt;
      cx.save(); cx.translate(c.x, c.y); cx.rotate(c.r); cx.fillStyle = c.col; cx.globalAlpha = Math.min(1, c.life); cx.fillRect(-3, -5, 6, 10); cx.restore(); }
    FX.confetti = FX.confetti.filter(c => c.life > 0 && c.y < H + 20);
    if (FX.banner > 0) { FX.banner -= dt; const c = iso(MEET.x, MEET.y, 120), txt = '🎉 Kunlik savdo rejasi bajarildi!';
      cx.font = `700 ${Math.max(13, 15 * S * 1.2)}px Sora,sans-serif`; const w = cx.measureText(txt).width + 28;
      cx.globalAlpha = Math.min(1, FX.banner); cx.fillStyle = 'rgba(21,128,61,.92)'; rr(c[0] - w / 2, c[1] - 18, w, 34, 17); cx.fill();
      cx.fillStyle = '#fff'; cx.textAlign = 'center'; cx.textBaseline = 'middle'; cx.fillText(txt, c[0], c[1] - 1); cx.textAlign = 'start'; cx.textBaseline = 'alphabetic'; cx.globalAlpha = 1; }
  }
  function confetti() {
    const cols = ['#f43f5e', '#facc15', '#22c55e', '#38bdf8', '#a855f7', '#fb923c'], aw = W * (1 - (reserve(W, H).right || 0));
    for (let i = 0; i < 160; i++) FX.confetti.push({ x: rnd(0, aw), y: rnd(-H * .4, 0), vx: rnd(-60, 60), vy: rnd(40, 160), r: rnd(0, 6), vr: rnd(-8, 8), col: pick(cols), life: rnd(3, 5) });
    FX.banner = 6;
  }

  /* ---------------- bo'sh vaqt: choy, suv, suhbat ---------------- */
  function leisureTick(now) {
    if (working.size || FX.meet) return;
    const free = Object.values(AG).filter(a => a.act === 'idle' && a.tx === null);
    const resting = Object.values(AG).filter(a => a.act === 'leisure').length;
    for (const a of resting >= 3 ? [] : free) {
      if (now < a.idleAt) continue;
      a.idleAt = now + rnd(40000, 90000);
      const near = p => [p[0] + rnd(-.5, .3), p[1] + rnd(0, .7)];
      const mode = Math.random();
      if (mode < .35) { a.note = 'choy'; goTo(a, near(LEISURE.choy), 'leisure', ['☕ Choy damlayapman']); a.leisureEnd = now + rnd(5000, 8000); }
      else if (mode < .65) { a.note = 'kuler'; goTo(a, near(LEISURE.kuler), 'leisure', ['💧 Suv ichib olay']); a.leisureEnd = now + rnd(4000, 6000); }
      else { const b = free.find(o => o !== a && o.act === 'idle' && o.tx === null); if (!b) continue;
        const mx = (a.seat[0] + b.seat[0]) / 2, my = (a.seat[1] + b.seat[1]) / 2, [q1, q2] = pick(CHAT);
        a.note = b.note = 'suhbat'; goTo(a, [mx - .45, my], 'leisure', [q1]); goTo(b, [mx + .45, my], 'leisure', ['…', q2]);
        a.leisureEnd = b.leisureEnd = now + 6500; b.idleAt = now + rnd(25000, 60000); }
      break;                                                  // bir vaqtda bitta yangi dam olish
    }
    for (const a of Object.values(AG)) if (a.act === 'leisure' && a.leisureEnd && now > a.leisureEnd) { a.leisureEnd = 0; a.note = ''; sit(a); }
    if (M.overdue >= 3 && now - M.lastWarn > 40000 && AG.bosh.act === 'idle' && AG.bosh.tx === null) {
      M.lastWarn = now; AG.bosh.lines = [`⚠️ ${M.overdue} ta vazifa kechikdi!`]; AG.bosh.full = AG.bosh.lines[0]; AG.bosh.bt = 0;
      setTimeout(() => { if (AG.bosh.act === 'idle') { AG.bosh.lines = []; AG.bosh.bubble = ''; } }, 4000);
    }
  }

  /* ---------------- kadr ---------------- */
  let last = performance.now(), hover = null;
  function frame(now) {
    if (!alive) return;
    raf = requestAnimationFrame(frame);
    if (!W || document.hidden || !cv.offsetParent) return;
    const dt = Math.min(.05, (now - last) / 1000); last = now; const t = now / 1000;
    const h = hourFn(), day = daylight(h);
    if (now > dragUntil) { const act = Object.values(AG).filter(a => a.act === 'work' || a.act === 'meet' || a.act === 'return');
      if (act.length) { const mx = act.reduce((s, a) => s + (a.x - a.y), 0) / act.length; panT = clampPan(-(mx * TW / 2 * S + OX0 - AW / 2)); } }
    pan += (panT - pan) * Math.min(1, dt * 3); OX = OX0 + pan;
    cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.clearRect(0, 0, W, H);
    const at = sp => Object.values(AG).some(a => a.target === sp && a.tx === null && a.act === 'work');
    FX.arxiv += ((at('arxiv') ? 1 : 0) - FX.arxiv) * .12; FX.term = at('terminal');
    FX.doska = at('doska') ? (FX.doska >= 1 ? .15 : Math.min(1, FX.doska + dt * .35)) : 1;
    FX.kanban = at('kanban') ? (FX.kanban + dt * .5) % 1.4 : 0; FX.kitob += ((at('kitob') ? 1 : 0) - FX.kitob) * .1;
    FX.holo += ((Object.values(AG).some(a => a.act === 'work' || a.act === 'meet') ? 1 : 0) - FX.holo) * .05;
    if (at('arxiv') && Math.random() < .25) FX.papers.push({ x: .9, y: 1.9, z: 40, vx: rnd(-.2, .9), vy: rnd(-.6, .6), vz: rnd(20, 70), r: 0, vr: rnd(-4, 4), life: 1.6 });
    leisureTick(now);
    drawRoom(t, h, day);
    const items = [];
    props(t, items);
    for (const k in AG) { const a = AG[k]; items.push({ d: a.desk[0] + a.desk[1] + .8, f: () => drawDesk(a, t) }); items.push({ d: a.x + a.y, f: () => drawPerson(a, t) }); }
    items.sort((p, q) => p.d - q.d).forEach(i => i.f());
    drawPapers(dt);
    for (const k in AG) { const a = AG[k];
      if (a.tx !== null) { const dx = a.tx - a.x, dy = a.ty - a.y, dist = Math.hypot(dx, dy), sp = 3.4 * dt;
        if (dist < sp) { a.x = a.tx; a.y = a.ty; a.tx = null; } else { a.x += dx / dist * sp; a.y += dy / dist * sp; a.step += dt; a.face = (dx - dy) >= 0 ? 1 : -1; } }
      if (a.lines.length) { a.bt += dt * 40; a.bubble = a.full.slice(0, a.bt | 0); a.lt += dt;
        if (a.lt > 1.5 && a.lines.length > 1) { a.li = (a.li + 1) % a.lines.length; a.lt = 0; a.full = a.lines[a.li]; a.bt = 0; } } }
    // pufakchalar: avval ishlayotganlar ustida
    Object.values(AG).sort((p, q) => (p.act === 'work') - (q.act === 'work')).forEach(drawBubble);
    drawConfetti(dt, t);
  }
  raf = requestAnimationFrame(frame);

  /* ---------------- xodim kartasi ---------------- */
  const card = document.createElement('div'); card.className = 'mo-card'; card.hidden = true; cv.parentElement.appendChild(card);
  function showCard(a) {
    const st = { idle: "Joyida", work: 'Ishlayapti', return: 'Javobni uzatyapti', meet: 'Majlisda', leisure: a.note === 'choy' ? 'Choy ichyapti' : a.note === 'kuler' ? 'Suv ichyapti' : 'Hamkasbi bilan gaplashyapti' }[a.act] || 'Joyida';
    card.innerHTML = `<button class="x" aria-label="Yopish">×</button><h4><i style="background:${a.col}"></i>${a.name}</h4><div class="r">${a.role} · ${st}</div>
      <div class="n"><div><b>${counts[a.id] || 0}</b>bugun javob topdi</div><div><b>${a.skills.length}</b>ko'nikma</div></div>
      <div class="r" style="margin:0 0 4px">Nimalarni biladi:</div><ul>${a.skills.map(s => `<li>${s}</li>`).join('')}</ul>`;
    card.hidden = false; card.querySelector('.x').onclick = () => { card.hidden = true; };
  }
  const hitAt = e => { const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    return Object.values(AG).filter(a => a.hit && x >= a.hit[0] && x <= a.hit[0] + a.hit[2] && y >= a.hit[1] && y <= a.hit[1] + a.hit[3]).sort((p, q) => (q.x + q.y) - (p.x + p.y))[0]; };
  const onClick = e => { const a = hitAt(e); if (a) showCard(a); else card.hidden = true; };
  const onMove = e => { hover = hitAt(e) || null; cv.style.cursor = hover ? 'pointer' : ''; };
  let drag = null, moved = 0;
  const onDown = e => { drag = e.clientX; moved = 0; };
  const onDrag = e => { if (drag == null) return onMove(e); const dx = e.clientX - drag; drag = e.clientX; moved += Math.abs(dx);
    if (moved > 6) { panT = pan = clampPan(pan + dx); dragUntil = performance.now() + 5000; } };
  const onUp = () => { drag = null; };
  const onClickG = e => { if (moved > 6) return; onClick(e); };
  cv.addEventListener('click', onClickG); cv.addEventListener('pointerdown', onDown); cv.addEventListener('pointermove', onDrag);
  addEventListener('pointerup', onUp); cv.style.touchAction = 'pan-y';

  function work(tool, force) {
    const [id, spot, lines] = toolInfo(tool), a = AG[id];
    if (working.has(id) && !force) return;
    a.note = ''; a.leisureEnd = 0; working.add(id); goTo(a, spot, 'work', lines);
  }
  function stopLeisure() { for (const a of Object.values(AG)) if (a.act === 'leisure') { a.note = ''; a.leisureEnd = 0; sit(a); } }

  return {
    agents: AG,
    start(text, info = {}) {
      t0 = performance.now(); working = new Set(); stopLeisure(); card.hidden = true; dragUntil = 0;
      if (info.files) { working.add('kot'); goTo(AG.kot, 'pc', 'work', L.doc); }
      const g = GUESS.find(([re]) => re.test(text || ''));
      if (g) work(g[1], true);
    },
    /* Server javobi: ishlatilgan asboblar bo'yicha xodimlar ishlaydi; 2 va undan ko'p bo'lsa majlis stoliga yig'iladi. */
    finish(tools = [], minMs = 2600) {
      const names = [...new Set((tools || []).map(x => x.tool || x))];
      const before = new Set(working); names.forEach(n => work(n));
      const fresh = [...working].some(id => !before.has(id));
      const wait = Math.max(fresh ? 1900 : 0, minMs - (performance.now() - t0));
      const ids = [...working], who = ids.map(id => AG[id].name);
      ids.forEach(id => { counts[id] = (counts[id] || 0) + 1; }); saveCounts();
      return new Promise(res => {
        if (!ids.length) return res(who);
        setTimeout(() => {
          if (ids.length < 2) { ids.forEach(id => home(AG[id])); working = new Set(); return setTimeout(() => res(who), 700); }
          FX.meet = true;                                                   // majlis
          ids.forEach((id, i) => { const ang = Math.PI * .15 + i * (Math.PI * 2 / ids.length);
            goTo(AG[id], [MEET.x + Math.cos(ang) * (MEET.rx + .35), MEET.y + Math.sin(ang) * (MEET.ry + .35)], 'meet',
              i === 0 ? ["🤝 Topganlarimizni jamlayapmiz…", "📊 MUDIR uchun xulosa tayyor"] : ['👍']); });
          setTimeout(() => { ids.forEach(id => home(AG[id])); working = new Set(); FX.meet = false; res(who); }, 3400);
        }, wait);
      });
    },
    cancel() { working.forEach(id => sit(AG[id])); working = new Set(); FX.meet = false; team(); },
    setMetrics(m = {}) {
      const prev = M.planPct; Object.assign(M, Object.fromEntries(Object.entries(m).filter(([, v]) => v !== undefined)));
      if (M.planPct >= 100 && (prev == null || prev < 100)) {
        let seen = null; try { seen = localStorage.getItem('mudir-konfetti'); } catch (e) {}
        const today = new Date().toISOString().slice(0, 10);
        if (seen !== today || (prev != null && prev < 100)) { confetti(); try { localStorage.setItem('mudir-konfetti', today); } catch (e) {} }
      }
    },
    confetti, showCard: id => AG[id] && showCard(AG[id]),
    onTeam(f) { onTeam = f; team(); },
    resize,
    destroy() { alive = false; cancelAnimationFrame(raf); ro.disconnect(); cv.removeEventListener('click', onClickG); cv.removeEventListener('pointerdown', onDown); cv.removeEventListener('pointermove', onDrag); removeEventListener('pointerup', onUp); card.remove(); },
  };
};
})();
