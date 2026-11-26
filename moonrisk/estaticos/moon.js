// Luna en semitono de la pantalla de acceso. Archivo estático por la CSP.
(function () {
  const caja = document.getElementById('moonBox');
  const cv = document.getElementById('moon');
  if (!caja || !cv) return;
  const cx = cv.getContext('2d');
  const trail = [];
  let raf = 0;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const hash = (a, b) => { const n = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return n - Math.floor(n); };
  const sm = t => t * t * (3 - 2 * t);
  function noise(x, y) {
    const x0 = Math.floor(x), y0 = Math.floor(y), fx = sm(x - x0), fy = sm(y - y0);
    const a = hash(x0, y0), b = hash(x0 + 1, y0), c = hash(x0, y0 + 1), d = hash(x0 + 1, y0 + 1);
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
  }
  function dibujar() {
    const w = caja.clientWidth, h = caja.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    }
    cx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.clearRect(0, 0, w, h);
    const s = 7, R = Math.min(w, h) * 0.37, mx = w * 0.5, my = h * 0.52, now = performance.now();
    const L = [-0.55, -0.45, 0.7], ln = Math.hypot(L[0], L[1], L[2]);
    L[0] /= ln; L[1] /= ln; L[2] /= ln;
    const sky = '#bcd0f7', moon = '#f7e9a0', RT = 70;
    const live = trail.filter(t => now - t.t < 900);
    for (let j = 0; j * s < h + s; j++) {
      for (let i = 0; i * s < w + s; i++) {
        const x = i * s + (j % 2 ? s / 2 : 0) + s / 2, y = j * s + s / 2;
        let r = 0;
        const dx = (x - mx) / R, dy = (y - my) / R, q = dx * dx + dy * dy;
        if (q <= 1) {
          const dz = Math.sqrt(1 - q), lam = Math.max(0, dx * L[0] + dy * L[1] + dz * L[2]);
          const n = noise(dx * 5 + 3, dy * 5 + 7) * 0.6 + noise(dx * 11, dy * 11) * 0.4;
          r = s * 0.54 * Math.pow((0.14 + 0.86 * lam) * (0.7 + 0.3 * n), 0.9);
        } else if (hash(i, j) > 0.993) r = 1;
        let inf = 0;
        for (const t of live) {
          const age = (now - t.t) / 900, d = Math.hypot(x - t.x, y - t.y);
          inf = Math.max(inf, Math.max(0, 1 - d / RT) * (1 - age));
        }
        if (inf > 0.1) {
          cx.fillStyle = moon; cx.beginPath();
          cx.arc(x, y, Math.max(r * 0.8, s * 0.5 * inf), 0, 6.283); cx.fill();
        } else if (r > 0.45) {
          cx.fillStyle = sky; cx.beginPath(); cx.arc(x, y, r, 0, 6.283); cx.fill();
        }
      }
    }
  }
  function tick() {
    dibujar();
    const now = performance.now();
    while (trail.length && now - trail[0].t > 900) trail.shift();
    raf = trail.length ? requestAnimationFrame(tick) : 0;
  }
  caja.addEventListener('pointermove', e => {
    if (reduce.matches) return;
    const b = caja.getBoundingClientRect();
    trail.push({ x: e.clientX - b.left, y: e.clientY - b.top, t: performance.now() });
    if (trail.length > 40) trail.shift();
    if (!raf) raf = requestAnimationFrame(tick);
  });
  new ResizeObserver(dibujar).observe(caja);
  dibujar();
})();
