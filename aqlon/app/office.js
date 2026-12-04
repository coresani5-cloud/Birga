/* MUDIR ofisi — izometrik sahna: AI-xodimlar savolga qarab o'z joyidan turib
   kompyuter, arxiv, kitob javoni, statistika doskasi, ombor yoki davomat terminalidan javob qidiradi.
   Foydalanish:
     const of = MudirOffice(canvas, { reserve: () => ({ right: 0.3, top: 0 }) });
     of.start('savol matni', { files: 2 });     // savol yuborilganda
     await of.finish(r.tools);                   // server javobi kelganda (ishlatilgan asboblar ro'yxati)
     of.destroy();
*/
(function () {
'use strict';
const RX = 12, RY = 10, TW = 64, TH = 32, WALL = 110;
const rnd = (a, b) => a + Math.random() * (b - a);

/* Xodimlar va ularning ish joylari (katak koordinatalari) */
const AGENTS = () => ({
  bux: { name: 'Buxgalter', col: '#38bdf8', hair: '#2a1d14', skin: '#e9c39f', desk: [2, 4], seat: [2.6, 5.45],
    spots: { pc: [2.6, 5.45], arxiv: [1.0, 2.2] } },
  kad: { name: 'Kadrlar', col: '#34d399', hair: '#111', skin: '#d8a982', desk: [7.4, 2.6], seat: [8, 4.05],
    spots: { pc: [8, 4.05], terminal: [10.6, 1.2] } },
  mas: { name: 'Maslahatchi', col: '#fbbf24', hair: '#3b2a1a', skin: '#efc9a6', desk: [2.4, 7.6], seat: [3, 9.05],
    spots: { pc: [3, 9.05], doska: [1.0, 6.4], ombor: [1.0, 8.6], kitob: [3.7, 1.25] } },
  bosh: { name: 'Boshqaruvchi', col: '#c084fc', hair: '#222', skin: '#e2b48d', desk: [8, 7.4], seat: [8.6, 8.85],
    spots: { pc: [8.6, 8.85], kanban: [6.3, 1.0], kitob: [4.2, 1.25] } },
});

/* Server asbobi -> [xodim, joy, holat yozuvlari] */
const L = {
  pc1c: ['💻 1C bazasiga ulanyapman…', '📑 Hujjatlarni saralayapman…', '🧮 Summalarni qo\'shyapman…'],
  arxiv: ['🗄 Arxiv shkafini ochdim…', '🔍 Nakladnoylarni varaqlayapman…', '📎 Kerakli hujjatni topdim, tekshiryapman…'],
  term: ['🪪 Hodim terminalidan yozuvlarni o\'qiyapman…', '⏰ Kelish vaqtlarini solishtiryapman…', '📋 Ro\'yxat tuzyapman…'],
  kpi: ['🏆 Xodim kartalarini ochyapman…', '📈 Ko\'rsatkichlarni baholayapman…', '🥇 Reytingni tartiblayapman…'],
  doska: ['📈 Doskaga grafik chizyapman…', '🗓 Hafta kunlari ritmini topyapman…', '🔮 Keyingi kunlarni hisoblayapman…'],
  ombor: ['📦 Ombor qutilarini sanayapman…', '🔎 Tugayotganlarni ajratyapman…', '📝 Ro\'yxatni yozyapman…'],
  kitob: ['📚 Katalog kitobini varaqlayapman…', '🔖 Kerakli sahifani topdim…'],
  bilim: ['📚 Qoidalar kitobini ochdim…', '✍️ Yozib qo\'yyapman…'],
  kanban: ['📋 Vazifalar doskasini ko\'rib chiqyapman…', '📌 Kartochkalarni surayapman…', '⏳ Muddatlarni tekshiryapman…'],
  smm: ['📱 Instagram va Telegram statistikasini ochdim…', '💬 Postlarni ko\'rib chiqyapman…'],
  pc: ['💻 Kompyuterda tekshiryapman…', '🔎 Ma\'lumot qidiryapman…'],
  doc: ['📄 Yuborilgan hujjatni o\'qiyapman…', '🔍 Muhim joylarini belgilayapman…'],
  send: ['✉️ Xabarni tayyorlayapman…', '📤 Yuborishga qo\'yyapman…'],
};
const TOOLMAP = {
  savdo_hisoboti: ['bux', 'pc', L.pc1c], qarzdorlar: ['bux', 'arxiv', ['📂 «Debitorlar» jildini topdim…', '🧾 To\'lovlarni taqqoslayapman…']],
  buxgalteriya_tekshiruvi: ['bux', 'arxiv', L.arxiv], solishtirish_1c: ['bux', 'arxiv', L.arxiv], sql_tahlil: ['bux', 'pc', L.pc1c],
  onec_sorov: ['bux', 'pc', L.pc1c], sinxronlash: ['bux', 'pc', ['🔄 1C bilan sinxronlayapman…']], valyuta_kurslari: ['bux', 'pc', ['💱 Valyuta kurslarini olyapman…']],
  ai_xarajat: ['bux', 'pc', ['🧾 AI xarajatlarini hisoblayapman…']], ogohlantirishlar: ['bux', 'pc', ['🚨 Ogohlantirishlar lentasini o\'qiyapman…']],
  davomat: ['kad', 'terminal', L.term], xodimlar_kpi: ['kad', 'pc', L.kpi], xodimlar_royxati: ['kad', 'pc', ['🗂 Xodimlar kartotekasini ochdim…']],
  xodim_qoshish: ['kad', 'pc', ['🆕 Yangi xodim kartasini yozyapman…']], xodimga_xabar: ['kad', 'pc', L.send],
  ombor_holati: ['mas', 'ombor', L.ombor], buyurtma_tavsiyasi: ['mas', 'ombor', L.ombor], savdo_prognozi: ['mas', 'doska', L.doska],
  mahsulot_qidirish: ['mas', 'kitob', L.kitob], ijtimoiy_tarmoqlar: ['mas', 'pc', L.smm], instagram_postlar: ['mas', 'pc', L.smm],
  guruh_tahlili: ['mas', 'pc', ['💬 Guruh yozishmalarini tahlil qilyapman…']], telegram_post: ['mas', 'pc', L.send],
  vazifa_berish: ['bosh', 'kanban', ['🗂 Yangi vazifa kartochkasini yozyapman…', '📌 Doskaga ilyapman…']], vazifalar: ['bosh', 'kanban', L.kanban],
  vazifani_yangilash: ['bosh', 'kanban', L.kanban], buyruq_elon_qilish: ['bosh', 'kanban', ['📜 Buyruq matnini tayyorlayapman…']],
  buyruqlar_ijrosi: ['bosh', 'kanban', ['📜 Buyruqlar jurnalini ochdim…', '✍️ Kim tanishmaganini tekshiryapman…']],
  eslatma_qoy: ['bosh', 'kanban', ['⏰ Eslatmani doskaga ilyapman…']], eslatmalar: ['bosh', 'kanban', L.kanban], eslatmani_ochir: ['bosh', 'kanban', L.kanban],
  eslab_qol: ['bosh', 'kitob', L.bilim], unut: ['bosh', 'kitob', L.bilim], boshliqqa_yuborish: ['bosh', 'pc', L.send],
  kompyuter: ['bosh', 'pc', ['🖥 Ofis kompyuterini boshqaryapman…']], xodimga: ['kad', 'pc', L.send],
};
function toolInfo(name) {
  if (TOOLMAP[name]) return TOOLMAP[name];
  if (/^hodim_/.test(name)) return ['kad', 'terminal', L.term];
  return ['bux', 'pc', L.pc];
}
/* Savol matnidan dastlabki taxmin (server javobini kutmasdan xodim darhol ishga tushadi) */
const GUESS = [
  [/kel(ma|di|gan)|davomat|kechik|ishga|hodim/i, 'davomat'], [/kpi|reyting|ball/i, 'xodimlar_kpi'], [/xodim|ishchi/i, 'xodimlar_royxati'],
  [/prognoz|keyingi (hafta|oy)|bashorat/i, 'savdo_prognozi'], [/buyurtma|tugay|qoldiq|ombor/i, 'buyurtma_tavsiyasi'],
  [/mahsulot|tovar|katalog|narx/i, 'mahsulot_qidirish'], [/instagram|telegram|kanal|post|obunachi/i, 'ijtimoiy_tarmoqlar'],
  [/vazifa|topshiriq/i, 'vazifalar'], [/buyruq|qoida/i, 'buyruqlar_ijrosi'], [/eslat/i, 'eslatmalar'], [/esla|yodda/i, 'eslab_qol'],
  [/qarz|debitor/i, 'qarzdorlar'], [/xato|audit|tekshir/i, 'buxgalteriya_tekshiruvi'], [/savdo|tushum|foyda|hisobot|sotuv/i, 'savdo_hisoboti'],
  [/kompyuter|ekran/i, 'kompyuter']];

window.MudirOffice = function (cv, opts = {}) {
  const cx = cv.getContext('2d');
  let W = 0, H = 0, dpr = 1, S = 1, OX = 0, OY = 0, alive = true, raf = 0;
  const reserve = opts.reserve || (() => ({ right: 0, top: 0 }));
  function resize() {
    dpr = Math.min(2, devicePixelRatio || 1); W = cv.clientWidth; H = cv.clientHeight;
    cv.width = Math.max(1, W * dpr); cv.height = Math.max(1, H * dpr);
    const rs = reserve(W, H), aw = W * (1 - (rs.right || 0)), top = rs.top || 0, ah = H - top;
    const needW = (RX + RY) * TW / 2, needH = (RX + RY) * TH / 2 + WALL + 20;
    S = Math.max(.2, Math.min(aw / needW * (aw < 700 ? 1.2 : 1), ah / needH) * .96);   // telefonda biroz yaqinroq
    OX = aw / 2 + (RY - RX) * TW / 4 * S;                         // xona chap tomonda, o'ng tomon MUDIR uchun bo'sh
    OY = top + (ah - needH * S) / 2 + (WALL + 10) * S;
  }
  const ro = new ResizeObserver(resize); ro.observe(cv); resize();
  const iso = (x, y, z = 0) => [OX + (x - y) * TW / 2 * S, OY + (x + y) * TH / 2 * S - z * S];
  function poly(pts, fill, stroke) {
    cx.beginPath(); pts.forEach(([x, y], i) => i ? cx.lineTo(x, y) : cx.moveTo(x, y)); cx.closePath();
    if (fill) { cx.fillStyle = fill; cx.fill(); } if (stroke) { cx.strokeStyle = stroke; cx.lineWidth = 1; cx.stroke(); }
  }
  function box(x, y, z, w, d, h, top, left, right, edge) {
    poly([iso(x, y + d, z), iso(x + w, y + d, z), iso(x + w, y + d, z + h), iso(x, y + d, z + h)], left, edge);
    poly([iso(x + w, y, z), iso(x + w, y + d, z), iso(x + w, y + d, z + h), iso(x + w, y, z + h)], right, edge);
    poly([iso(x, y, z + h), iso(x + w, y, z + h), iso(x + w, y + d, z + h), iso(x, y + d, z + h)], top, edge);
  }
  function rr(x, y, w, h, r) { cx.beginPath(); cx.moveTo(x + r, y); cx.arcTo(x + w, y, x + w, y + h, r); cx.arcTo(x + w, y + h, x, y + h, r); cx.arcTo(x, y + h, x, y, r); cx.arcTo(x, y, x + w, y, r); cx.closePath(); }

  const AG = AGENTS();
  for (const k in AG) Object.assign(AG[k], { id: k, x: AG[k].seat[0], y: AG[k].seat[1], tx: null, ty: null, act: 'idle', target: null,
    bubble: '', full: '', bt: 0, lines: [], li: 0, lt: 0, face: 1, step: 0, sx: 0, sy: 0 });
  const FX = { papers: [], arxiv: 0, doska: 1, kanban: 0, holo: 0, kitob: 0 };
  let onTeam = opts.onTeam || (() => {});
  const team = () => onTeam(Object.values(AG).map(a => ({ id: a.id, name: a.name, col: a.col, act: a.act })));

  function goTo(a, spot, act, lines) {
    const [x, y] = a.spots[spot] || a.seat; a.tx = x; a.ty = y; a.target = spot; a.act = act;
    a.lines = lines || []; a.li = 0; a.lt = 0; a.full = a.lines[0] || ''; a.bt = 0; a.bubble = ''; team();
  }
  function home(a) {
    goTo(a, 'pc', 'return', ['✅ Topdim! MUDIR\'ga uzatyapman']);
    setTimeout(() => { if (a.act === 'return') { a.act = 'idle'; a.lines = []; a.bubble = ''; team(); } }, 2600);
  }

  /* ---------------- chizish ---------------- */
  function drawRoom(t) {
    for (let i = 0; i < RX; i++) for (let j = 0; j < RY; j++)
      poly([iso(i, j), iso(i + 1, j), iso(i + 1, j + 1), iso(i, j + 1)], (i + j) % 2 ? '#0f1838' : '#121d42', 'rgba(120,160,255,.06)');
    poly([iso(0, 0), iso(RX, 0), iso(RX, 0, WALL), iso(0, 0, WALL)], '#16224f', 'rgba(147,197,253,.12)');
    poly([iso(0, 0), iso(0, RY), iso(0, RY, WALL), iso(0, 0, WALL)], '#111a40', 'rgba(147,197,253,.12)');
    for (const wx of [.6, 8.1]) {                        // derazalar: tungi shahar
      poly([iso(wx, 0, 34), iso(wx + 1.7, 0, 34), iso(wx + 1.7, 0, 92), iso(wx, 0, 92)], '#0b1430', 'rgba(147,197,253,.35)');
      for (let k = 0; k < 9; k++) { const q = iso(wx + .15 + (k % 5) * .3, 0, 40 + ((k * 37) % 40));
        cx.fillStyle = `rgba(253,224,71,${.25 + .25 * Math.sin(t * .7 + k)})`; cx.fillRect(q[0], q[1], 2.2 * S, 2.2 * S); }
    }
    // MUDIR yozuvi (neon)
    const lg = iso(6.3, 0, 98); cx.save(); cx.font = `700 ${15 * S}px Sora, sans-serif`; cx.fillStyle = '#071233'; cx.strokeStyle = '#7dd3fc';
    cx.shadowColor = '#38bdf8'; cx.shadowBlur = 12 * S; cx.lineWidth = 1.4 * S; cx.textAlign = 'center';
    cx.setTransform(dpr, .5 * dpr, 0, dpr, lg[0] * dpr, lg[1] * dpr); cx.strokeText('MUDIR', 0, 0); cx.fillText('MUDIR', 0, 0); cx.restore();
    cx.setTransform(dpr, 0, 0, dpr, 0, 0);
    // Kanban doska — boshqaruvchi
    { const x0 = 5.2, w = 2.2; poly([iso(x0, 0, 30), iso(x0 + w, 0, 30), iso(x0 + w, 0, 84), iso(x0, 0, 84)], '#e8eefc', '#94a3b8');
      const cols = ['#fca5a5', '#fde68a', '#86efac'];
      for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) { const u = x0 + .15 + c * .7, v = 74 - r * 14;
        const uu = FX.kanban > 0 && c === 1 && r === 0 ? u + .7 * Math.min(1, FX.kanban) : u;
        poly([iso(uu, 0, v), iso(uu + .45, 0, v), iso(uu + .45, 0, v - 9), iso(uu, 0, v - 9)], cols[c], null); } }
    // Davomat terminali — kadrlar
    { const x0 = 10.3, w = 1.1; poly([iso(x0, 0, 40), iso(x0 + w, 0, 40), iso(x0 + w, 0, 88), iso(x0, 0, 88)], '#0b1220', '#34d399');
      for (let r = 0; r < 5; r++) { const on = FX.term && ((t * 3) | 0) % 5 === r, v = 82 - r * 8.5;
        poly([iso(x0 + .1, 0, v), iso(x0 + w - .1, 0, v), iso(x0 + w - .1, 0, v - 5), iso(x0 + .1, 0, v - 5)], on ? '#34d399' : 'rgba(52,211,153,.25)', null); } }
    // Statistika doskasi — maslahatchi
    { const y0 = 5.6, d = 1.8; poly([iso(0, y0, 30), iso(0, y0 + d, 30), iso(0, y0 + d, 84), iso(0, y0, 84)], '#f1f5ff', '#94a3b8');
      const pts = [8, 14, 11, 22, 19, 30, 36], k = Math.max(.15, FX.doska); cx.beginPath();
      for (let i = 0; i < pts.length * k; i++) { const q = iso(0, y0 + .15 + i * (d - .3) / 6, 40 + pts[i]); i ? cx.lineTo(q[0], q[1]) : cx.moveTo(q[0], q[1]); }
      cx.strokeStyle = '#2563eb'; cx.lineWidth = 2.2 * S; cx.stroke();
      for (let i = 0; i < 4; i++) { const b = iso(0, y0 + .3 + i * .38, 34), h = (6 + i * 4) * S; cx.fillStyle = '#93c5fd'; cx.fillRect(b[0] - 2 * S, b[1] - h, 4 * S, h); } }
  }
  function drawProps(t) {
    // arxiv shkaflari — buxgalter
    for (let i = 0; i < 3; i++) box(.15, 1 + i * .75, 0, .55, .7, 62, '#64748b', '#475569', '#334155', 'rgba(0,0,0,.3)');
    if (FX.arxiv > .02) { const o = FX.arxiv * .35; box(.7, 1.85, 30, o, .55, 12, '#94a3b8', '#64748b', '#475569', null);
      for (let k = 0; k < 4; k++) { const q = iso(.7 + o * .6, 1.95 + k * .12, 42); cx.fillStyle = '#f8fafc'; cx.fillRect(q[0] - 3 * S, q[1] - 6 * S, 6 * S, 7 * S); } }
    // kitob javoni (orqa devor)
    { const x0 = 2.8, w = 2.0; box(x0, .1, 0, w, .45, 72, '#5b4029', '#4a3321', '#3b2a1a', 'rgba(0,0,0,.3)');
      const sp = ['#ef4444', '#3b82f6', '#22c55e', '#eab308', '#a855f7', '#f97316', '#14b8a6', '#e11d48'];
      for (let sh = 0; sh < 3; sh++) for (let b = 0; b < 8; b++) { const u = x0 + .1 + b * .23, z = 8 + sh * 22, out = FX.kitob > 0 && sh === 1 && b === 3 ? .25 * FX.kitob : 0;
        const hh = 15 + ((b * 7 + sh * 3) % 5);
        poly([iso(u, .55 + out, z), iso(u + .17, .55 + out, z), iso(u + .17, .55 + out, z + hh), iso(u, .55 + out, z + hh)], sp[(b + sh * 3) % sp.length], 'rgba(0,0,0,.25)'); } }
    // ombor qutilari — maslahatchi
    for (let i = 0; i < 3; i++) box(.2 + (i % 2) * .4, 8.2 + i * .35, 0, .6, .6, 18 + i * 6, '#d6a86b', '#b4874f', '#9a713f', 'rgba(0,0,0,.2)');
    // o'simliklar
    for (const [x, y] of [[11.3, .8], [.6, 9.3], [11.2, 9.2]]) {
      box(x - .2, y - .2, 0, .4, .4, 12, '#334155', '#1e293b', '#0f172a', null);
      const q = iso(x, y, 30); cx.fillStyle = '#16a34a'; cx.beginPath(); cx.ellipse(q[0], q[1], 14 * S, 18 * S, 0, 0, 7); cx.fill();
      cx.fillStyle = '#22c55e'; cx.beginPath(); cx.ellipse(q[0] - 5 * S, q[1] - 6 * S, 8 * S, 10 * S, 0, 0, 7); cx.fill();
    }
    // MUDIR golografik postamenti
    const c = iso(6, 5.2, 0), r = 30 * S; cx.fillStyle = '#0b1b3a'; cx.beginPath(); cx.ellipse(c[0], c[1], r, r / 2, 0, 0, 7); cx.fill();
    cx.strokeStyle = `rgba(56,189,248,${.4 + .3 * Math.sin(t * 2) + FX.holo * .3})`; cx.lineWidth = 2 * S; cx.stroke();
    const g = cx.createLinearGradient(0, c[1] - 90 * S, 0, c[1]); g.addColorStop(0, 'rgba(56,189,248,0)'); g.addColorStop(1, `rgba(56,189,248,${.1 + FX.holo * .3})`);
    cx.fillStyle = g; cx.beginPath(); cx.moveTo(c[0] - r, c[1]); cx.lineTo(c[0] - r * .6, c[1] - 90 * S); cx.lineTo(c[0] + r * .6, c[1] - 90 * S); cx.lineTo(c[0] + r, c[1]); cx.fill();
  }
  function drawDesk(a, t) {
    const [x, y] = a.desk;
    box(x, y, 0, 1.4, .8, 24, '#7c5a3c', '#5b4029', '#4a3321', 'rgba(0,0,0,.25)');
    const on = a.act === 'work' && a.target === 'pc' && a.tx === null;
    box(x + .5, y + .12, 24, .5, .08, 18, '#1f2937', '#111827', '#0b1220', null);
    const p = [iso(x + .52, y + .2, 26), iso(x + .98, y + .2, 26), iso(x + .98, y + .2, 41), iso(x + .52, y + .2, 41)];
    poly(p, on ? '#0c4a6e' : '#0b1b3a', null);
    if (on) { cx.save(); cx.beginPath(); p.forEach(([u, v], i) => i ? cx.lineTo(u, v) : cx.moveTo(u, v)); cx.clip();
      for (let r = 0; r < 6; r++) { const v = 26 + ((r * 2.6 + t * 9) % 15), q1 = iso(x + .55, y + .2, v), q2 = iso(x + .55 + rnd(.15, .4), y + .2, v);
        cx.strokeStyle = 'rgba(125,211,252,.9)'; cx.lineWidth = 1.2 * S; cx.beginPath(); cx.moveTo(q1[0], q1[1]); cx.lineTo(q2[0], q2[1]); cx.stroke(); }
      cx.restore(); const gq = iso(x + .75, y + .3, 33); cx.fillStyle = 'rgba(56,189,248,.18)'; cx.beginPath(); cx.arc(gq[0], gq[1], 26 * S, 0, 7); cx.fill(); }
    box(x + .15, y + .45, 24, .4, .2, 1.5, '#cbd5e1', '#94a3b8', '#64748b', null);
    box(a.seat[0] - .25, a.seat[1] - .1, 0, .5, .5, 12, '#1e293b', '#0f172a', '#0b1220', null);
  }
  function drawPerson(a, t) {
    const [px, py] = iso(a.x, a.y, 0), s = S, walk = a.tx !== null, busy = a.act !== 'idle';
    const bob = walk ? Math.abs(Math.sin(a.step * 9)) * 2.5 * s : 0;
    cx.fillStyle = 'rgba(0,0,0,.35)'; cx.beginPath(); cx.ellipse(px, py, 11 * s, 5 * s, 0, 0, 7); cx.fill();
    const sw = walk ? Math.sin(a.step * 9) * 5 * s : 0; cx.strokeStyle = '#1e293b'; cx.lineWidth = 4 * s; cx.lineCap = 'round';
    cx.beginPath(); cx.moveTo(px - 3 * s, py - 16 * s - bob); cx.lineTo(px - 3 * s + sw, py - 2 * s); cx.moveTo(px + 3 * s, py - 16 * s - bob); cx.lineTo(px + 3 * s - sw, py - 2 * s); cx.stroke();
    const by = py - 36 * s - bob; cx.fillStyle = a.col; rr(px - 9 * s, by, 18 * s, 22 * s, 7 * s); cx.fill();
    cx.fillStyle = 'rgba(255,255,255,.18)'; rr(px - 9 * s, by, 18 * s, 6 * s, 5 * s); cx.fill();
    const arm = busy && !walk ? Math.sin(t * 14) * 3 * s : 0; cx.strokeStyle = a.col; cx.lineWidth = 4 * s;
    cx.beginPath(); cx.moveTo(px - 8 * s, by + 5 * s); cx.lineTo(px - 11 * s * a.face, by + 16 * s + arm); cx.moveTo(px + 8 * s, by + 5 * s); cx.lineTo(px + 12 * s * a.face, by + 14 * s - arm); cx.stroke();
    const hy = by - 9 * s; cx.fillStyle = a.skin; cx.beginPath(); cx.arc(px, hy, 8.5 * s, 0, 7); cx.fill();
    cx.fillStyle = a.hair; cx.beginPath(); cx.arc(px, hy - 2 * s, 8.8 * s, Math.PI * 1.05, Math.PI * 1.95); cx.fill();
    cx.fillStyle = '#0f172a'; cx.fillRect(px + 2.5 * s * a.face - s, hy - s, 2 * s, 2 * s);
    if (busy) { cx.strokeStyle = a.col; cx.globalAlpha = .5 + .4 * Math.sin(t * 5); cx.lineWidth = 2 * s; cx.beginPath(); cx.ellipse(px, hy - 13 * s, 9 * s, 3 * s, 0, 0, 7); cx.stroke(); cx.globalAlpha = 1; }
    a.sx = px; a.sy = hy - 20 * s;
  }
  function drawLabel(a) {                                     // agent nomi — boshi tepasida
    const fs = Math.max(9, Math.min(12, 10.5 * S)); cx.font = `700 ${fs}px Sora, sans-serif`;
    const w = cx.measureText(a.name).width + 12, h = fs + 7, x = a.sx - w / 2, y = a.sy - h + 2;
    cx.fillStyle = 'rgba(5,8,26,.82)'; rr(x, y, w, h, h / 2); cx.fill();
    cx.strokeStyle = a.col; cx.lineWidth = 1; cx.stroke();
    cx.fillStyle = a.col; cx.textBaseline = 'middle'; cx.textAlign = 'center'; cx.fillText(a.name, a.sx, y + h / 2 + .5); cx.textAlign = 'left';
    a.ly = y;
  }
  function drawBubble(a) {
    if (!a.bubble) return;
    const fs = Math.max(11, Math.min(14, 12.5 * S)); cx.font = `600 ${fs}px Sora, sans-serif`;
    const aw = W * (1 - ((reserve(W, H).right) || 0));
    const w = Math.min(cx.measureText(a.full).width + 22, aw * .9), h = fs + 15;
    const x = Math.max(6, Math.min(aw - w - 6, a.sx - w / 2)), y = Math.max(4, (a.ly ?? a.sy) - h - 8);
    cx.fillStyle = 'rgba(8,14,40,.92)'; rr(x, y, w, h, 12); cx.fill(); cx.strokeStyle = a.col; cx.lineWidth = 1.2; cx.stroke();
    cx.beginPath(); cx.moveTo(a.sx - 5, y + h); cx.lineTo(a.sx, y + h + 7); cx.lineTo(a.sx + 5, y + h); cx.fillStyle = 'rgba(8,14,40,.92)'; cx.fill();
    cx.fillStyle = '#e8eeff'; cx.textBaseline = 'middle'; cx.save(); cx.beginPath(); cx.rect(x + 8, y, w - 16, h); cx.clip(); cx.fillText(a.bubble, x + 11, y + h / 2 + 1); cx.restore();
  }
  function drawPapers(dt) {
    for (const p of FX.papers) { p.vz -= 60 * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; p.r += p.vr * dt; p.life -= dt;
      const q = iso(p.x, p.y, Math.max(0, p.z)); cx.save(); cx.translate(q[0], q[1]); cx.rotate(p.r);
      cx.fillStyle = `rgba(248,250,252,${Math.min(1, p.life)})`; cx.fillRect(-4 * S, -5 * S, 8 * S, 10 * S);
      cx.fillStyle = `rgba(100,116,139,${Math.min(1, p.life)})`; for (let k = 0; k < 3; k++) cx.fillRect(-2.5 * S, (-3 + k * 2.5) * S, 5 * S, .8 * S); cx.restore(); }
    FX.papers = FX.papers.filter(p => p.life > 0);
  }
  let last = performance.now();
  function frame(now) {
    if (!alive) return;
    raf = requestAnimationFrame(frame);
    if (!W || document.hidden || !cv.offsetParent) return;      // ko'rinmasa chizmaymiz (batareya)
    const dt = Math.min(.05, (now - last) / 1000); last = now; const t = now / 1000;
    cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.clearRect(0, 0, W, H);
    const at = sp => Object.values(AG).some(a => a.target === sp && a.tx === null && a.act === 'work');
    FX.arxiv += ((at('arxiv') ? 1 : 0) - FX.arxiv) * .12; FX.term = at('terminal');
    FX.doska = at('doska') ? (FX.doska >= 1 ? .15 : Math.min(1, FX.doska + dt * .35)) : 1;
    FX.kanban = at('kanban') ? (FX.kanban + dt * .5) % 1.4 : 0; FX.kitob += ((at('kitob') ? 1 : 0) - FX.kitob) * .1;
    FX.holo += ((Object.values(AG).some(a => a.act !== 'idle') ? 1 : 0) - FX.holo) * .05;
    if (at('arxiv') && Math.random() < .25) FX.papers.push({ x: .9, y: 2.1, z: 40, vx: rnd(-.2, .9), vy: rnd(-.6, .6), vz: rnd(20, 70), r: 0, vr: rnd(-4, 4), life: 1.6 });
    if (at('ombor') && Math.random() < .12) FX.papers.push({ x: .7, y: 8.6, z: 30, vx: rnd(0, .8), vy: rnd(-.4, .4), vz: rnd(15, 50), r: 0, vr: rnd(-4, 4), life: 1.2 });
    drawRoom(t); drawProps(t);
    const items = [];
    for (const k in AG) { const a = AG[k]; items.push({ d: a.desk[0] + a.desk[1] + .8, f: () => drawDesk(a, t) }); items.push({ d: a.x + a.y, f: () => drawPerson(a, t) }); }
    items.sort((p, q) => p.d - q.d).forEach(i => i.f());
    drawPapers(dt);
    for (const k in AG) { const a = AG[k];
      if (a.tx !== null) { const dx = a.tx - a.x, dy = a.ty - a.y, dist = Math.hypot(dx, dy), sp = 3 * dt;
        if (dist < sp) { a.x = a.tx; a.y = a.ty; a.tx = null; } else { a.x += dx / dist * sp; a.y += dy / dist * sp; a.step += dt; a.face = (dx - dy) >= 0 ? 1 : -1; } }
      if (a.lines.length) { a.bt += dt * 40; a.bubble = a.full.slice(0, a.bt | 0); a.lt += dt;
        if (a.lt > 1.5 && a.lines.length > 1) { a.li = (a.li + 1) % a.lines.length; a.lt = 0; a.full = a.lines[a.li]; a.bt = 0; } }
      drawLabel(a); drawBubble(a); }
  }
  raf = requestAnimationFrame(frame);

  let t0 = 0, working = new Set();
  function work(tool, first) {
    const [id, spot, lines] = toolInfo(tool), a = AG[id];
    if (working.has(id) && !first) return;   // bir xodim bir vaqtda bitta ishda
    working.add(id); goTo(a, spot, 'work', lines);
  }
  return {
    agents: AG,
    start(text, info = {}) {
      t0 = performance.now(); working = new Set();
      if (info.files) { working.add('bux'); goTo(AG.bux, 'pc', 'work', L.doc); }
      const g = GUESS.find(([re]) => re.test(text || ''));
      if (g) work(g[1], true);
    },
    /* Server javobi keldi: ishlatilgan asboblar bo'yicha xodimlarni ishlatamiz, keyin "topdim" deb qaytaramiz. */
    finish(tools = [], minMs = 2600) {
      const names = [...new Set((tools || []).map(x => x.tool || x))];
      const before = new Set(working);
      names.forEach(n => work(n));
      const fresh = [...working].some(id => !before.has(id));
      const wait = Math.max(fresh ? 1800 : 0, minMs - (performance.now() - t0));
      const who = [...working].map(id => AG[id].name);
      return new Promise(res => setTimeout(() => {
        working.forEach(id => home(AG[id])); working = new Set();
        setTimeout(() => res(who), who.length ? 700 : 0);
      }, who.length ? wait : 0));
    },
    cancel() { working.forEach(id => { AG[id].act = 'idle'; AG[id].lines = []; AG[id].bubble = ''; goTo(AG[id], 'pc', 'idle', []); }); working = new Set(); team(); },
    onTeam(f) { onTeam = f; team(); },
    resize,
    destroy() { alive = false; cancelAnimationFrame(raf); ro.disconnect(); },
  };
};
})();
