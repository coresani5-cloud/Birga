/* HAMROH (MUDIR dan olingan) ofis personajlari: 10 xil uslub. Har bir uslub bir xil joyni egallaydi (balandligi ~56 birlik).
   MudirChars.draw(ctx, uslub, xodim, px, py, s, holat) -> boshning tepa nuqtasi (y)
   xodim: {col, skin, hair, fem, animal}; holat: {walk, step, busy, face: 1|-1, t, drink: 'choy'|'kuler'|''} */
(function () {
'use strict';
const STYLES = [
  ['klassik', 'Klassik ofis'], ['chibi', 'Chibi (katta boshli)'], ['kubik', "Kubik o'yinchoq"], ['robot', 'Robotlar'], ['voksel', 'Voksel (kubiklar)'],
  ['gologramma', 'Neon gologramma'], ['hayvon', 'Hayvon-xodimlar'], ['milliy', 'Milliy kiyimda'], ['minimal', 'Minimal (yassi)'], ['astronavt', 'Astronavtlar']];

const shade = (hex, k) => { const n = parseInt(hex.slice(1), 16), f = v => Math.max(0, Math.min(255, Math.round(v * k)));
  return '#' + [f(n >> 16), f((n >> 8) & 255), f(n & 255)].map(v => v.toString(16).padStart(2, '0')).join(''); };

function draw(c, style, a, px, py, s, o) {
  const t = o.t || 0, f = o.face || 1, walk = !!o.walk, busy = !!o.busy;
  const bob = walk ? Math.abs(Math.sin(o.step * 9)) * 2.5 * s : 0, sw = walk ? Math.sin(o.step * 9) * 5 * s : 0;
  const armA = busy && !walk ? Math.sin(t * 14) * 3 * s : 0;
  const R = (x, y, w, h, r, fill) => { c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath(); c.fillStyle = fill; c.fill(); };
  const C = (x, y, r, fill) => { c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = fill; c.fill(); };
  const E = (x, y, rx, ry, fill, rot = 0) => { c.beginPath(); c.ellipse(x, y, rx, ry, rot, 0, 7); c.fillStyle = fill; c.fill(); };
  const line = (pts, col, w) => { c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); c.strokeStyle = col; c.lineWidth = w; c.lineCap = 'round'; c.lineJoin = 'round'; c.stroke(); };
  const legs = (col, w = 4, hip = 16, gap = 3) => line([[px - gap * s, py - hip * s - bob], [px - gap * s + sw, py - 2 * s]], col, w * s) || line([[px + gap * s, py - hip * s - bob], [px + gap * s - sw, py - 2 * s]], col, w * s);
  const arms = (col, w, shY, len = 11) => {                    // chap qo'l pastda, o'ng qo'l choy ichganda ko'tariladi
    line([[px - 8 * s, shY], [px - 10 * s * f, shY + len * s + armA]], col, w * s);
    if (o.drink) line([[px + 8 * s, shY], [px + 5 * s * f, shY - 7 * s]], col, w * s); else line([[px + 8 * s, shY], [px + 11 * s * f, shY + (len - 2) * s - armA]], col, w * s);
  };
  const cup = y => { if (o.drink && o.drink !== 'suhbat') R(px + 4 * s * f - 2.5 * s, y, 5 * s, 6 * s, 1 * s, o.drink === 'choy' ? '#fff' : '#7dd3fc'); };
  const eyes = (hx, hy, gap = 3.2, r = 1.1, col = '#0f172a') => { C(hx + (f > 0 ? .8 : -.8) * s - gap / 2 * s, hy, r * s, col); C(hx + (f > 0 ? .8 : -.8) * s + gap / 2 * s, hy, r * s, col); };
  E(px, py, 11 * s, 5 * s, 'rgba(0,0,0,.35)');
  let top;
  switch (style) {

  case 'chibi': {
    legs('#334155', 3.5, 9, 2.5);
    const by = py - 22 * s - bob; R(px - 8 * s, by, 16 * s, 14 * s, 6 * s, a.col); arms(a.col, 3.5, by + 4 * s, 7);
    const hy = by - 11 * s; C(px, hy, 13 * s, a.skin);
    c.beginPath(); c.arc(px, hy - 2 * s, 13.4 * s, Math.PI * 1.02, Math.PI * 1.98); c.fillStyle = a.hair; c.fill();
    if (a.fem) { R(px - 14 * s, hy - 4 * s, 5 * s, 16 * s, 2.5 * s, a.hair); R(px + 9 * s, hy - 4 * s, 5 * s, 16 * s, 2.5 * s, a.hair); }
    for (const dx of [-4.5, 4.5]) { E(px + dx * s + f * s, hy + 2 * s, 2.6 * s, 3.2 * s, '#fff'); C(px + dx * s + f * 1.6 * s, hy + 2.6 * s, 1.7 * s, '#1e1b4b'); C(px + dx * s + f * 1.1 * s, hy + 1.6 * s, .6 * s, '#fff'); }
    E(px - 8 * s, hy + 6 * s, 2.2 * s, 1.2 * s, 'rgba(244,114,182,.55)'); E(px + 8 * s, hy + 6 * s, 2.2 * s, 1.2 * s, 'rgba(244,114,182,.55)');
    line([[px - 1.5 * s + f * s, hy + 8 * s], [px + f * s, hy + 9 * s], [px + 1.5 * s + f * s, hy + 8 * s]], '#7f1d1d', 1 * s);
    cup(by - 5 * s); top = hy - 14 * s; break; }

  case 'kubik': {
    const dark = shade(a.col, .6), skin = '#facc15';
    R(px - 6 * s, py - 14 * s - bob, 5.5 * s, 13 * s + bob - sw * .3, 1 * s, dark); R(px + .5 * s, py - 14 * s - bob, 5.5 * s, 13 * s + bob + sw * .3, 1 * s, dark);
    R(px - 6.5 * s, py - 17 * s - bob, 13 * s, 4 * s, 1 * s, shade(dark, .8));
    const by = py - 33 * s - bob; c.beginPath(); c.moveTo(px - 7 * s, by + 16 * s); c.lineTo(px + 7 * s, by + 16 * s); c.lineTo(px + 6 * s, by); c.lineTo(px - 6 * s, by); c.closePath(); c.fillStyle = a.col; c.fill();
    R(px - 2 * s, by + 3 * s, 4 * s, 6 * s, 1 * s, 'rgba(255,255,255,.35)');
    arms(a.col, 3.6, by + 3 * s, 9);
    const hx1 = px - 10 * s * f, hy1 = by + 13 * s + armA; c.beginPath(); c.arc(hx1, hy1, 2.2 * s, 0, 7); c.strokeStyle = skin; c.lineWidth = 1.6 * s; c.stroke();
    const hy = by - 10 * s; R(px - 2 * s, hy + 6 * s, 4 * s, 4 * s, .5 * s, skin);
    R(px - 6 * s, hy - 4 * s, 12 * s, 11 * s, 2.5 * s, skin); R(px - 2.5 * s, hy - 7 * s, 5 * s, 3.5 * s, 1 * s, skin);
    if (a.fem) { c.beginPath(); c.arc(px, hy - 1 * s, 7.2 * s, Math.PI, 0); c.fillStyle = a.hair; c.fill(); R(px - 7.2 * s, hy - 1 * s, 3 * s, 9 * s, 1.5 * s, a.hair); }
    eyes(px, hy + 1 * s, 4, 1); line([[px - 2.2 * s + f * s, hy + 4 * s], [px + f * s, hy + 5.2 * s], [px + 2.2 * s + f * s, hy + 4 * s]], '#0f172a', .9 * s);
    cup(by - 4 * s); top = hy - 7 * s; break; }

  case 'robot': {
    legs('#64748b', 3.5, 15, 3.2); C(px - 3.2 * s + sw, py - 2 * s, 2.2 * s, '#475569'); C(px + 3.2 * s - sw, py - 2 * s, 2.2 * s, '#475569');
    const by = py - 35 * s - bob, g = c.createLinearGradient(px - 9 * s, 0, px + 9 * s, 0); g.addColorStop(0, '#cbd5e1'); g.addColorStop(1, '#64748b');
    R(px - 9 * s, by, 18 * s, 20 * s, 3 * s, g); C(px, by + 8 * s, 3 * s, a.col);
    c.save(); c.globalAlpha = .4 + .4 * Math.sin(t * 4); C(px, by + 8 * s, 5.5 * s, a.col); c.restore();
    arms('#94a3b8', 3.2, by + 4 * s, 10);
    const hy = by - 9 * s; R(px - 2 * s, hy + 5 * s, 4 * s, 4 * s, .5 * s, '#475569'); R(px - 8 * s, hy - 7 * s, 16 * s, 13 * s, 3 * s, '#e2e8f0');
    R(px - 6.5 * s, hy - 3 * s, 13 * s, 5.5 * s, 2.5 * s, '#0f172a');
    for (const dx of [-3, 3]) { c.save(); c.shadowColor = a.col; c.shadowBlur = 6 * s; C(px + (dx + f) * s, hy - .3 * s, 1.5 * s, a.col); c.restore(); }
    line([[px, hy - 7 * s], [px, hy - 12 * s]], '#94a3b8', 1.2 * s); C(px, hy - 13 * s, 1.8 * s, Math.sin(t * 5) > 0 ? a.col : '#334155');
    cup(by - 3 * s); top = hy - 15 * s; break; }

  case 'voksel': {
    const pants = '#1d4ed8';
    R(px - 6 * s, py - 15 * s - bob, 5.5 * s, 14 * s + bob, 0, pants); R(px + .5 * s, py - 15 * s - bob, 5.5 * s, 14 * s + bob, 0, shade(pants, .8));
    R(px - 6 * s + sw * .4, py - 3 * s, 5.5 * s, 3 * s, 0, '#334155'); R(px + .5 * s - sw * .4, py - 3 * s, 5.5 * s, 3 * s, 0, '#334155');
    const by = py - 33 * s - bob; R(px - 6 * s, by, 12 * s, 18 * s, 0, a.col); R(px + 2 * s, by, 4 * s, 18 * s, 0, shade(a.col, .8));
    R(px - 10 * s, by + armA * .3, 4 * s, 15 * s, 0, a.col); R(px - 10 * s, by + 12 * s + armA * .3, 4 * s, 3.5 * s, 0, a.skin);
    if (o.drink) { R(px + 6 * s, by - 6 * s, 4 * s, 10 * s, 0, a.col); } else { R(px + 6 * s, by - armA * .3, 4 * s, 15 * s, 0, shade(a.col, .8)); R(px + 6 * s, by + 12 * s - armA * .3, 4 * s, 3.5 * s, 0, a.skin); }
    const hy = by - 16 * s; R(px - 8 * s, hy, 16 * s, 16 * s, 0, a.skin); R(px - 8 * s, hy, 16 * s, 5 * s, 0, a.hair); R(px + (f > 0 ? -8 : 5) * s, hy, 3 * s, 10 * s, 0, a.hair);
    if (a.fem) { R(px - 9 * s, hy, 3 * s, 18 * s, 0, a.hair); R(px + 6 * s, hy, 3 * s, 18 * s, 0, a.hair); }
    for (const dx of [-4, 2]) { R(px + (dx + f) * s, hy + 7 * s, 2.5 * s, 2.5 * s, 0, '#fff'); R(px + (dx + f + (f > 0 ? 1 : 0)) * s, hy + 7 * s, 1.4 * s, 2.5 * s, 0, '#1e3a8a'); }
    R(px - 2 * s + f * s, hy + 12 * s, 4 * s, 1.4 * s, 0, '#7c2d12');
    cup(by - 8 * s); top = hy - 1 * s; break; }

  case 'gologramma': {
    c.save(); c.shadowColor = a.col; c.shadowBlur = 10 * s; c.globalAlpha = .55 + .2 * Math.sin(t * 9 + px);
    line([[px - 3 * s, py - 16 * s - bob], [px - 3 * s + sw, py - 2 * s]], a.col, 1.6 * s); line([[px + 3 * s, py - 16 * s - bob], [px + 3 * s - sw, py - 2 * s]], a.col, 1.6 * s);
    const by = py - 36 * s - bob; c.beginPath(); c.moveTo(px - 8 * s, by + 3 * s); c.lineTo(px + 8 * s, by + 3 * s); c.lineTo(px + 5 * s, by + 21 * s); c.lineTo(px - 5 * s, by + 21 * s); c.closePath();
    c.fillStyle = a.col + '33'; c.fill(); c.strokeStyle = a.col; c.lineWidth = 1.4 * s; c.stroke();
    for (let i = 0; i < 4; i++) line([[px - 7 * s, by + (6 + i * 4) * s], [px + 7 * s, by + (6 + i * 4) * s]], a.col + '66', .6 * s);
    arms(a.col, 1.5, by + 4 * s, 10);
    const hy = by - 7 * s; c.beginPath(); c.arc(px, hy, 8 * s, 0, 7); c.fillStyle = a.col + '33'; c.fill(); c.stroke();
    line([[px - 8 * s, hy], [px + 8 * s, hy]], a.col + '88', .6 * s); c.beginPath(); c.ellipse(px, hy, 3.5 * s, 8 * s, 0, 0, 7); c.lineWidth = .6 * s; c.stroke();
    C(px + (f * 2.5 - 2) * s, hy - 1 * s, 1.3 * s, '#fff'); C(px + (f * 2.5 + 2) * s, hy - 1 * s, 1.3 * s, '#fff');
    c.restore();
    c.save(); c.globalAlpha = .25; const g = c.createLinearGradient(0, py - 50 * s, 0, py); g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, a.col);
    c.fillStyle = g; c.beginPath(); c.moveTo(px - 10 * s, py); c.lineTo(px - 6 * s, py - 50 * s); c.lineTo(px + 6 * s, py - 50 * s); c.lineTo(px + 10 * s, py); c.fill(); c.restore();
    cup(by - 4 * s); top = hy - 9 * s; break; }

  case 'hayvon': {
    const fur = { owl: '#a16207', fox: '#ea580c', wolf: '#6b7280', bear: '#92400e', panda: '#f8fafc', bunny: '#f5f5f4', cat: '#fbbf24', lion: '#eab308', raccoon: '#9ca3af' }[a.animal] || '#a16207';
    legs(shade(fur, .7), 4, 15);
    const by = py - 35 * s - bob; R(px - 9 * s, by, 18 * s, 21 * s, 7 * s, a.col); R(px - 4 * s, by + 8 * s, 8 * s, 5 * s, 2 * s, shade(a.col, .8));
    arms(a.col, 4, by + 5 * s, 10); C(px - 10 * s * f, by + 15 * s + armA, 2.2 * s, fur);
    const hy = by - 9 * s, an = a.animal;
    if (an === 'lion') C(px, hy, 13 * s, '#b45309');
    if (an === 'bunny') { E(px - 4 * s, hy - 13 * s, 2.6 * s, 8 * s, fur, -.15); E(px + 4 * s, hy - 13 * s, 2.6 * s, 8 * s, fur, .15); E(px - 4 * s, hy - 13 * s, 1.2 * s, 6 * s, '#fda4af', -.15); E(px + 4 * s, hy - 13 * s, 1.2 * s, 6 * s, '#fda4af', .15); }
    if (['cat', 'fox', 'wolf'].includes(an)) for (const d of [-1, 1]) { c.beginPath(); c.moveTo(px + d * 8.5 * s, hy - 2 * s); c.lineTo(px + d * 7 * s, hy - 13 * s); c.lineTo(px + d * 1.5 * s, hy - 7 * s); c.closePath(); c.fillStyle = an === 'fox' ? '#c2410c' : fur; c.fill(); }
    if (['bear', 'panda', 'raccoon', 'lion'].includes(an)) for (const d of [-1, 1]) C(px + d * 7 * s, hy - 7 * s, 3.4 * s, an === 'panda' ? '#111827' : shade(fur, .8));
    if (an === 'owl') for (const d of [-1, 1]) { c.beginPath(); c.moveTo(px + d * 7.5 * s, hy - 4 * s); c.lineTo(px + d * 8 * s, hy - 12 * s); c.lineTo(px + d * 2.5 * s, hy - 7 * s); c.fillStyle = shade(fur, .7); c.fill(); }
    C(px, hy, 9 * s, fur);
    if (an === 'panda') { E(px - 3.5 * s + f * s, hy, 2.8 * s, 3.4 * s, '#111827', .4); E(px + 3.5 * s + f * s, hy, 2.8 * s, 3.4 * s, '#111827', -.4); }
    if (an === 'raccoon') R(px - 8 * s, hy - 2.5 * s, 16 * s, 5 * s, 2.5 * s, '#374151');
    if (an === 'fox' || an === 'wolf' || an === 'cat') E(px + f * s, hy + 4 * s, 5 * s, 3.6 * s, '#fff7ed');
    if (an === 'owl') { C(px - 3.5 * s, hy - .5 * s, 3.6 * s, '#fef3c7'); C(px + 3.5 * s, hy - .5 * s, 3.6 * s, '#fef3c7'); c.beginPath(); c.moveTo(px - 1.2 * s, hy + 2.5 * s); c.lineTo(px + 1.2 * s, hy + 2.5 * s); c.lineTo(px, hy + 5 * s); c.fillStyle = '#f59e0b'; c.fill(); }
    if (an === 'bear' || an === 'panda' || an === 'lion' || an === 'raccoon') E(px + f * s, hy + 3.5 * s, 4 * s, 3 * s, an === 'panda' ? '#e5e7eb' : '#fde68a');
    eyes(px, hy - .5 * s, 7, 1.4, an === 'panda' || an === 'raccoon' ? '#fff' : '#111827'); C(px + f * s, hy + 2.6 * s, 1.2 * s, '#1f2937');
    if (a.fem) { c.beginPath(); c.moveTo(px + 5 * s, hy - 8 * s); c.lineTo(px + 9 * s, hy - 11 * s); c.lineTo(px + 9 * s, hy - 5 * s); c.closePath(); c.fillStyle = '#ec4899'; c.fill(); c.beginPath(); c.moveTo(px + 5 * s, hy - 8 * s); c.lineTo(px + 1 * s, hy - 11 * s); c.lineTo(px + 1 * s, hy - 5 * s); c.closePath(); c.fill(); }
    cup(by - 6 * s); top = hy - (an === 'bunny' ? 21 : 13) * s; break; }

  case 'milliy': {
    const by = py - 36 * s - bob;
    if (a.fem) {                                               // atlas ko'ylak + ro'mol
      line([[px - 3 * s, py - 10 * s], [px - 3 * s + sw, py - 2 * s]], '#7c2d12', 3.5 * s); line([[px + 3 * s, py - 10 * s], [px + 3 * s - sw, py - 2 * s]], '#7c2d12', 3.5 * s);
      c.beginPath(); c.moveTo(px - 8 * s, by + 2 * s); c.lineTo(px + 8 * s, by + 2 * s); c.lineTo(px + 11 * s, py - 9 * s); c.lineTo(px - 11 * s, py - 9 * s); c.closePath();
      const g = c.createLinearGradient(px - 11 * s, 0, px + 11 * s, 0); ['#db2777', '#facc15', a.col, '#7c3aed', '#facc15', '#db2777'].forEach((col, i, arr) => g.addColorStop(i / (arr.length - 1), col));
      c.fillStyle = g; c.fill(); for (let i = 0; i < 4; i++) line([[px - 9 * s, by + (8 + i * 6) * s], [px - 4 * s, by + (5 + i * 6) * s], [px + 1 * s, by + (8 + i * 6) * s], [px + 6 * s, by + (5 + i * 6) * s], [px + 9 * s, by + (8 + i * 6) * s]], 'rgba(255,255,255,.55)', .8 * s);
      arms('#db2777', 3.6, by + 4 * s, 10);
      const hy = by - 9 * s; C(px, hy, 8.5 * s, a.skin);
      c.beginPath(); c.arc(px, hy - 1 * s, 9.6 * s, Math.PI * .92, Math.PI * 2.08); c.lineTo(px + 7 * s, hy + 10 * s); c.lineTo(px - 7 * s, hy + 10 * s); c.closePath(); c.fillStyle = a.col; c.fill();
      C(px, hy + 1 * s, 6.6 * s, a.skin); for (let i = 0; i < 5; i++) C(px - 6 * s + i * 3 * s, hy - 6.5 * s, .8 * s, '#fff');
      eyes(px, hy + 1 * s, 3.4, 1); top = hy - 11 * s;
    } else {                                                   // chopon + do'ppi
      legs('#1e293b', 4, 14);
      c.beginPath(); c.moveTo(px - 9 * s, by + 2 * s); c.lineTo(px + 9 * s, by + 2 * s); c.lineTo(px + 10.5 * s, py - 11 * s); c.lineTo(px - 10.5 * s, py - 11 * s); c.closePath(); c.fillStyle = '#14532d'; c.fill();
      c.save(); c.clip(); for (let i = -10; i <= 10; i += 3) line([[px + i * s, by], [px + i * s, py]], i % 2 ? a.col : '#facc15', 1.1 * s); c.restore();
      R(px - 1.5 * s, by + 2 * s, 3 * s, 26 * s, 0, '#f8fafc'); R(px - 9 * s, by + 15 * s, 18 * s, 2.5 * s, 1 * s, '#7c2d12');
      arms('#14532d', 4.2, by + 4 * s, 10);
      const hy = by - 9 * s; C(px, hy, 8.5 * s, a.skin);
      c.beginPath(); c.moveTo(px - 9 * s, hy - 3 * s); c.lineTo(px - 7.5 * s, hy - 10.5 * s); c.lineTo(px + 7.5 * s, hy - 10.5 * s); c.lineTo(px + 9 * s, hy - 3 * s); c.closePath(); c.fillStyle = '#111827'; c.fill();
      for (const dx of [-5, 0, 5]) { c.beginPath(); c.ellipse(px + dx * s, hy - 6.6 * s, 1.3 * s, 2.4 * s, dx ? dx * .08 : 0, 0, 7); c.fillStyle = '#f8fafc'; c.fill(); }
      line([[px - 9 * s, hy - 3 * s], [px + 9 * s, hy - 3 * s]], '#f8fafc', .7 * s);
      eyes(px, hy + 1 * s, 3.4, 1); line([[px - 3 * s + f * s, hy + 4.8 * s], [px + 3 * s + f * s, hy + 4.8 * s]], a.hair, 1.4 * s); top = hy - 12 * s;
    }
    cup(by - 6 * s); break; }

  case 'minimal': {
    line([[px - 2.5 * s, py - 12 * s - bob], [px - 2.5 * s + sw, py - 1 * s]], shade(a.col, .55), 3 * s); line([[px + 2.5 * s, py - 12 * s - bob], [px + 2.5 * s - sw, py - 1 * s]], shade(a.col, .55), 3 * s);
    const by = py - 34 * s - bob; c.beginPath(); c.moveTo(px, by); c.quadraticCurveTo(px + 12 * s, by + 22 * s, px + 9 * s, by + 23 * s); c.lineTo(px - 9 * s, by + 23 * s); c.quadraticCurveTo(px - 12 * s, by + 22 * s, px, by); c.fillStyle = a.col; c.fill();
    c.beginPath(); c.moveTo(px, by); c.quadraticCurveTo(px + 12 * s, by + 22 * s, px + 9 * s, by + 23 * s); c.lineTo(px, by + 23 * s); c.closePath(); c.fillStyle = 'rgba(0,0,0,.12)'; c.fill();
    const hy = by - 7 * s; C(px, hy, 7.5 * s, shade(a.col, 1.25)); C(px + 2.5 * s * f, hy - 2 * s, 2 * s, 'rgba(255,255,255,.35)');
    if (o.drink && o.drink !== 'suhbat') R(px + 8 * s * f - 2.5 * s, by + 4 * s, 5 * s, 6 * s, 1 * s, '#fff');
    top = hy - 8 * s; break; }

  case 'astronavt': {
    legs('#e2e8f0', 5, 15, 3.2); R(px - 6 * s + sw, py - 4 * s, 5 * s, 3.5 * s, 1.5 * s, '#64748b'); R(px + 1 * s - sw, py - 4 * s, 5 * s, 3.5 * s, 1.5 * s, '#64748b');
    const by = py - 36 * s - bob; R(f > 0 ? px - 12 * s : px + 7 * s, by + 2 * s, 5 * s, 15 * s, 1.5 * s, '#94a3b8');
    R(px - 9.5 * s, by, 19 * s, 22 * s, 7 * s, '#f8fafc'); R(px - 4 * s, by + 6 * s, 8 * s, 6 * s, 1.5 * s, '#cbd5e1');
    C(px - 1.8 * s, by + 9 * s, 1 * s, a.col); C(px + 1.8 * s, by + 9 * s, 1 * s, '#ef4444');
    arms('#f1f5f9', 5, by + 5 * s, 10); line([[px - 9 * s, by + 9 * s], [px - 9.6 * s * f, by + 11 * s]], a.col, 2 * s);
    const hy = by - 9 * s; C(px, hy, 10.5 * s, '#f8fafc');
    const g = c.createLinearGradient(px - 7 * s, hy - 6 * s, px + 7 * s, hy + 6 * s); g.addColorStop(0, shade(a.col, .5)); g.addColorStop(.6, '#0f172a'); g.addColorStop(1, a.col);
    E(px + 1.5 * s * f, hy + .5 * s, 7.5 * s, 6 * s, g); E(px + (1.5 * f - 3) * s, hy - 2.2 * s, 2.2 * s, 1.2 * s, 'rgba(255,255,255,.7)', -.4);
    R(px - 2 * s, hy - 13 * s, 4 * s, 3 * s, 1 * s, a.col);
    cup(by - 6 * s); top = hy - 13 * s; break; }

  default: {                                                   // klassik: kostyum, galstuk xodim rangida
    legs('#1e293b', 4, 16);
    const by = py - 36 * s - bob, suit = a.fem ? shade(a.col, .55) : '#334155';
    if (a.fem) { c.beginPath(); c.moveTo(px - 8 * s, by + 14 * s); c.lineTo(px + 8 * s, by + 14 * s); c.lineTo(px + 10 * s, py - 12 * s - bob); c.lineTo(px - 10 * s, py - 12 * s - bob); c.closePath(); c.fillStyle = shade(a.col, .45); c.fill(); }
    R(px - 9 * s, by, 18 * s, 21 * s, 6 * s, suit);
    c.beginPath(); c.moveTo(px - 4 * s, by); c.lineTo(px + 4 * s, by); c.lineTo(px, by + 9 * s); c.closePath(); c.fillStyle = '#f8fafc'; c.fill();
    if (a.fem) C(px, by + 3 * s, 1.6 * s, a.col); else { c.beginPath(); c.moveTo(px - 1.4 * s, by + 1.5 * s); c.lineTo(px + 1.4 * s, by + 1.5 * s); c.lineTo(px + 1.8 * s, by + 12 * s); c.lineTo(px, by + 14 * s); c.lineTo(px - 1.8 * s, by + 12 * s); c.closePath(); c.fillStyle = a.col; c.fill(); }
    arms(suit, 4, by + 5 * s, 10); C(px - 10 * s * f, by + 15.5 * s + armA, 1.9 * s, a.skin);
    const hy = by - 9 * s; C(px, hy, 8.5 * s, a.skin);
    c.beginPath(); c.arc(px, hy - 2 * s, 8.9 * s, Math.PI * 1.05, Math.PI * 1.95); c.fillStyle = a.hair; c.fill();
    if (a.fem) { R(px - 9.5 * s, hy - 4 * s, 4 * s, 15 * s, 2 * s, a.hair); R(px + 5.5 * s, hy - 4 * s, 4 * s, 15 * s, 2 * s, a.hair); }
    eyes(px, hy + .5 * s, 3.6, 1); line([[px - 1.6 * s + f * 1.2 * s, hy + 4.3 * s], [px + 1.6 * s + f * 1.2 * s, hy + 4.3 * s]], '#9f1239', 1 * s);
    cup(by - 7 * s); top = hy - 11 * s; }
  }
  if (busy) { c.save(); c.strokeStyle = a.col; c.globalAlpha = .5 + .4 * Math.sin(t * 5); c.lineWidth = 2 * s; c.beginPath(); c.ellipse(px, top - 3 * s, 9 * s, 3 * s, 0, 0, 7); c.stroke(); c.restore(); top -= 6 * s; }
  return top;
}

/* Xodim ustidagi mutaxassislik yozuvi */
function label(c, text, col, px, y, s, fsFixed) {
  const fs = fsFixed || Math.max(9, Math.min(12, 10.5 * s * 1.15)); c.font = `700 ${fs}px Sora, system-ui, sans-serif`;
  const w = c.measureText(text).width + 12, h = fs + 7, x = px - w / 2, yy = y - h;
  c.beginPath(); const r = h / 2; c.moveTo(x + r, yy); c.arcTo(x + w, yy, x + w, yy + h, r); c.arcTo(x + w, yy + h, x, yy + h, r); c.arcTo(x, yy + h, x, yy, r); c.arcTo(x, yy, x + w, yy, r); c.closePath();
  c.fillStyle = 'rgba(6,10,30,.82)'; c.fill(); c.strokeStyle = col; c.lineWidth = 1.2; c.stroke();
  c.fillStyle = '#f1f5ff'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(text, px, yy + h / 2 + .5); c.textAlign = 'start'; c.textBaseline = 'alphabetic';
  return yy;
}
window.MudirChars = { STYLES, draw, label };
})();
