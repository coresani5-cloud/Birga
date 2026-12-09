/* MUDIR — zarrachalardan iborat robot-odam yuzi (FACE ma'lumoti face_data.js dan).
   API: const f = FacePortrait(canvas); f.setState('idle'|'thinking'|'speaking'|'listening'); f.state; f.destroy()
   f.setGaze(x, y) — kameradagi odamga qarash (null — erkin); f.setMouth(fn) — og'iz ochiqligi (0..1) haqiqiy ovozdan; fn null qaytarsa tasodifiy bo'g'in harakati. */
function FacePortrait(canvas) {
  const ctx = canvas.getContext('2d');
  const raw = atob(FACE.pts), n = FACE.n, faceN = n - FACE.dust;
  const X = new Float32Array(n), Y = new Float32Array(n), Bt = new Float32Array(n), Z = new Float32Array(n), PH = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const v = ((raw.charCodeAt(i * 4) << 24) | (raw.charCodeAt(i * 4 + 1) << 16) | (raw.charCodeAt(i * 4 + 2) << 8) | raw.charCodeAt(i * 4 + 3)) >>> 0;
    X[i] = (v >>> 20) / 4095 * FACE.w; Y[i] = ((v >>> 8) & 4095) / 4095 * FACE.h; Bt[i] = (v & 255) / 255;
    const d = 1 - ((X[i] - 131) / 105) ** 2 - ((Y[i] - 175) / 155) ** 2; Z[i] = i < faceN ? Math.sqrt(Math.max(0, d)) * 55 : 0;
    PH[i] = Math.random() * 6.283;
  }
  const [[e1x, e1y], [e2x, e2y]] = FACE.eyes, [erx, ery] = FACE.eyeR, [mx, my, mw] = FACE.mouth;
  const rnd = (a, b) => a + Math.random() * (b - a);
  let W = 0, H = 0, dpr = 1, state = 'idle', open = 0, target = 0, nextSyl = 0, blink = 0, nextBlink = performance.now() + 1800;
  let mouthFn = null, yaw = 0, look = 0, lookT = 0, mouseX = 0, mouseY = 0, stopped = false, spread = 0;
  let gazeX = null, gazeY = null, gx = 0, gy = 0;      // kamerada ko'ringan odam tomon qarash (-0.5..0.5)
  const t0 = performance.now();
  const LOW = (navigator.deviceMemory || 4) <= 4 || Math.min(screen.width, screen.height) < 700;
  const resize = () => { dpr = Math.min(LOW ? 1.5 : 2, devicePixelRatio || 1); W = canvas.clientWidth; H = canvas.clientHeight; canvas.width = W * dpr; canvas.height = H * dpr; };
  const ro = new ResizeObserver(resize); ro.observe(canvas); resize();
  canvas.addEventListener('pointermove', e => { const r = canvas.getBoundingClientRect(); if (!(r.width > 0 && r.height > 0)) return;
    mouseX = Math.max(-.5, Math.min(.5, (e.clientX - r.left) / r.width - .5)); mouseY = Math.max(-.5, Math.min(.5, (e.clientY - r.top) / r.height - .5)); });
  canvas.addEventListener('pointerleave', () => { mouseX = mouseY = 0; });
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const BK = 7, paths = new Array(BK);

  let lastDraw = 0;
  // bitta xato (NaN yoki istisno) yuzni butunlay o'chirib qo'ymasin: qiymatlar tiklanadi, chizish davom etadi
  const fin = v => Number.isFinite(v) ? v : 0;
  function frame(now) {
    if (stopped) return;
    try { draw(now); } catch (e) { yaw = open = target = spread = mouseX = mouseY = 0; lastDraw = now; }
    requestAnimationFrame(frame);
  }
  function draw(now) {
    // telefon xotirasi tejaladi: sahifa yoki yuz ko'rinmasa chizilmaydi, kadrlar ~30/s
    if (document.hidden || !canvas.offsetParent || !W || !H || now - lastDraw < 32) return;
    lastDraw = now;
    const t = (now - t0) / 1000;
    if (now > nextBlink) { blink = 1; nextBlink = now + rnd(2400, 5600) * (Math.random() < .15 ? .25 : 1); }
    blink = Math.max(0, blink - 0.11); const lid = blink > 0 ? Math.sin(blink * Math.PI) : 0;
    const ext = state === 'speaking' && mouthFn ? mouthFn() : null;
    if (ext != null && Number.isFinite(ext)) target = Math.max(0, Math.min(1, ext));
    else if (state === 'speaking') { if (now > nextSyl) { target = Math.random() < .2 ? 0.05 : rnd(0.3, 1); nextSyl = now + rnd(75, 170); } }
    else target = 0;
    open = fin(open + (target - open) * 0.33);
    spread += ((state === 'thinking' ? 1 : 0) - spread) * 0.05;
    if (now > lookT) { look = rnd(-1, 1); lookT = now + rnd(2000, 4500); }
    const staring = gazeX != null;
    gx = fin(gx + ((staring ? gazeX : mouseX) - gx) * (staring ? 0.18 : 1)); gy = fin(gy + ((staring ? gazeY : mouseY) - gy) * (staring ? 0.18 : 1));
    yaw = fin(yaw); yaw += (((reduce || staring ? 0 : 0.10 * Math.sin(t * 0.4) + look * 0.05) + gx * (staring ? 0.55 : 0.35)) - yaw) * (staring ? 0.12 : 0.05);
    const sc = Math.min(W / FACE.w, H / FACE.h) * 0.98, ox = (W - FACE.w * sc) / 2, oy = (H - FACE.h * sc) / 2 + gy * (staring ? 10 : 6);
    const sz = Math.max(0.8, sc * 0.62), jit = 0.22 + spread * 1.8 + (state === 'speaking' ? 0.15 : 0);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    // tinglash to'lqinlari va orqa nur
    const cx = ox + 131 * sc, cy = oy + 180 * sc;
    const glow = ctx.createRadialGradient(cx, cy, 10, cx, cy, Math.max(W, H) * .55);
    glow.addColorStop(0, state === 'speaking' ? 'rgba(56,120,248,.16)' : 'rgba(37,80,200,.10)'); glow.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = glow; ctx.fillRect(0, 0, W, H);
    if (state === 'listening') for (let k = 0; k < 3; k++) { const ph = (t * .6 + k / 3) % 1;
      ctx.beginPath(); ctx.ellipse(cx, cy, 120 * sc * (1 + ph * .5), 165 * sc * (1 + ph * .5), 0, 0, 6.283);
      ctx.strokeStyle = `rgba(147,197,253,${.35 * (1 - ph)})`; ctx.lineWidth = 1.5; ctx.stroke(); }
    for (let k = 0; k < BK; k++) paths[k] = new Path2D();
    const sy = Math.sin(yaw);
    for (let i = 0; i < n; i++) {
      let x = X[i], y = Y[i], a = Bt[i];
      if (i < faceN) {
        // ko'z pirpirashi: qovoq nuqtalari markaz chizig'iga yig'iladi va xiralashadi
        for (const [ex, ey] of [[e1x, e1y], [e2x, e2y]]) {
          const dx = (x - ex) / erx, dy = (y - ey) / (ery * 1.7);
          if (dx * dx + dy * dy < 1 && lid > 0) { y = ey + (y - ey) * (1 - lid * .85); a *= 1 - lid * .55; }
        }
        // og'iz: pastki jag' tushadi, yuqori lab biroz ko'tariladi, orada qorong'i bo'shliq
        if (open > 0.01) {
          const dx = x - mx, fall = Math.max(0, 1 - (dx / (mw * 1.9)) ** 2), dy = y - my;
          if (dy > 1 && dy < 75 && fall > 0) y += open * 13 * fall * Math.min(1, (75 - dy) / 35);
          else if (dy <= 1 && dy > -9 && fall > 0) y -= open * 1.8 * fall;
          const gx = dx / (mw * 0.85), gy = (y - (my + open * 4.5)) / (open * 6.5 + .01);
          if (gx * gx + gy * gy < 1) a *= 0.06;
        }
        const j = jit * (1 + spread * (1 - Z[i] / 60));
        x += Math.sin(t * 1.9 + PH[i]) * j + Z[i] * sy * .6; y += Math.cos(t * 1.6 + PH[i] * 1.3) * j;
        a *= 0.92 + 0.08 * Math.sin(t * 3 + PH[i] * 2);          // yengil miltillash
      } else {
        // fon changi sekin suzadi
        y = ((Y[i] - t * (4 + Bt[i] * 10)) % FACE.h + FACE.h) % FACE.h; x += Math.sin(t * .5 + PH[i]) * 3;
      }
      const k = Math.min(BK - 1, (a * BK) | 0);
      paths[k].rect(ox + x * sc, oy + y * sc, sz, sz);
    }
    ctx.globalCompositeOperation = 'lighter';
    for (let k = 0; k < BK; k++) { ctx.fillStyle = `rgba(206,222,255,${((k + .6) / BK * .95).toFixed(3)})`; ctx.fill(paths[k]); }
    // ko'zlardagi nur (1-rasmdagidek yonib turadigan ko'zlar)
    const eg = (state === 'speaking' ? .75 : .55) + .15 * Math.sin(t * 2.2) + (staring ? .25 : 0);
    for (const [ex, ey] of [[e1x + 2, e1y + 1], [e2x - 2, e2y + 1]]) {
      // tikilib qarash: ko'z nuri (qorachiq) odam tomonga siljiydi
      const px = ox + (ex + 55 * .95 * sy * .6 + (staring ? gx * 9 : 0)) * sc, py = oy + (ey + (staring ? gy * 6 : 0)) * sc, rr = (staring ? 10.5 : 9) * sc;
      const gr = ctx.createRadialGradient(px, py, 0, px, py, rr);
      gr.addColorStop(0, `rgba(220,235,255,${(eg * (1 - lid)).toFixed(3)})`); gr.addColorStop(.35, `rgba(120,170,255,${(eg * .45 * (1 - lid)).toFixed(3)})`); gr.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = gr; ctx.fillRect(px - rr, py - rr, rr * 2, rr * 2);
    }
    ctx.globalCompositeOperation = 'source-over';
  }
  requestAnimationFrame(frame);
  return { setMouth(fn) { mouthFn = fn; }, setGaze(x, y) { gazeX = x == null ? null : Math.max(-.5, Math.min(.5, x)); gazeY = y == null ? null : Math.max(-.5, Math.min(.5, y)); }, setState(s) { state = s; if (s === 'speaking') nextSyl = 0; }, get state() { return state; },
           destroy() { stopped = true; ro.disconnect(); } };
}
