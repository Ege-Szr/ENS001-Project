const Viz = (() => {
  const DRONE_COLORS = ["#e11d48", "#7c3aed", "#0891b2", "#ea580c", "#16a34a", "#c026d3", "#0d9488", "#ca8a04",
    "#2563eb", "#be123c", "#4f46e5", "#65a30d"];

  function setup(canvas) {
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth || canvas.parentElement.clientWidth || 600;
    const h = canvas.clientHeight || Number(canvas.getAttribute("height")) || 300;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    return { ctx, w, h };
  }

  function empty(canvas, text) {
    const { ctx, w, h } = setup(canvas);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "13px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(text, w / 2, h / 2);
  }

  function legsOf(inst, sol) {
    const legs = [];
    if (!sol) return legs;
    for (const t of sol.trucks) {
      const pts = [inst.dep[t.dep], ...t.sats.map((s) => inst.sat[s]), inst.dep[t.dep]];
      for (let i = 0; i + 1 < pts.length; i++) legs.push({ a: pts[i], b: pts[i + 1], kind: "truck" });
    }
    sol.drones.forEach((d, k) => {
      const pts = [inst.sat[d.sat], ...d.cus.map((c) => inst.cus[c]), inst.sat[d.end]];
      for (let i = 0; i + 1 < pts.length; i++) legs.push({ a: pts[i], b: pts[i + 1], kind: "drone", k });
    });
    return legs;
  }

  function arrow(ctx, x1, y1, x2, y2, color, size) {
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    const ang = Math.atan2(y2 - y1, x2 - x1);
    ctx.save();
    ctx.fillStyle = color;
    ctx.translate(mx, my);
    ctx.rotate(ang);
    ctx.beginPath();
    ctx.moveTo(size, 0);
    ctx.lineTo(-size * 0.8, size * 0.6);
    ctx.lineTo(-size * 0.8, -size * 0.6);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  function drawMap(canvas, inst, sol, opts = {}) {
    if (!inst) return empty(canvas, "Loading instance…");
    const { ctx, w, h } = setup(canvas);
    const all = [...inst.dep, ...inst.sat, ...inst.cus];
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const [x, y] of all) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    const pad = 28;
    const sc = Math.min((w - 2 * pad) / Math.max(x1 - x0, 1), (h - 2 * pad) / Math.max(y1 - y0, 1));
    const ox = (w - sc * (x1 - x0)) / 2, oy = (h - sc * (y1 - y0)) / 2;
    const P = ([x, y]) => [ox + (x - x0) * sc, h - (oy + (y - y0) * sc)];
    const small = opts.small;

    ctx.strokeStyle = "#eef2f7";
    ctx.lineWidth = 1;
    const step = Math.pow(10, Math.floor(Math.log10(Math.max(x1 - x0, y1 - y0) / 4)));
    for (let gx = Math.ceil(x0 / step) * step; gx <= x1; gx += step) {
      const [px] = P([gx, y0]);
      ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, h); ctx.stroke();
    }
    for (let gy = Math.ceil(y0 / step) * step; gy <= y1; gy += step) {
      const [, py] = P([x0, gy]);
      ctx.beginPath(); ctx.moveTo(0, py); ctx.lineTo(w, py); ctx.stroke();
    }

    const legs = legsOf(inst, sol);
    const p = opts.progress === undefined ? 1 : opts.progress;
    const total = legs.length * p;
    let mover = null;
    legs.forEach((L, i) => {
      if (i >= total) return;
      const frac = Math.min(1, total - i);
      const [ax, ay] = P(L.a), [bx0, by0] = P(L.b);
      const bx = ax + (bx0 - ax) * frac, by = ay + (by0 - ay) * frac;
      ctx.save();
      if (L.kind === "truck") {
        ctx.strokeStyle = "#1e293b";
        ctx.lineWidth = small ? 2.2 : 3;
        ctx.setLineDash([]);
      } else {
        ctx.strokeStyle = DRONE_COLORS[L.k % DRONE_COLORS.length];
        ctx.lineWidth = small ? 1.4 : 1.8;
        ctx.setLineDash([6, 4]);
      }
      ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(bx, by); ctx.stroke();
      ctx.restore();
      if (frac >= 1 && !small) arrow(ctx, ax, ay, bx0, by0, L.kind === "truck" ? "#1e293b" : DRONE_COLORS[L.k % DRONE_COLORS.length], 5);
      if (frac < 1) mover = { x: bx, y: by, kind: L.kind, k: L.k };
    });

    const r = small ? 3.5 : 5;
    inst.cus.forEach((c, i) => {
      const [x, y] = P(c);
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      if (inst.delivery[i]) { ctx.fillStyle = "#2563eb"; ctx.fill(); }
      else { ctx.fillStyle = "#fff"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = "#db2777"; ctx.stroke(); }
    });
    inst.sat.forEach((s) => {
      const [x, y] = P(s);
      const q = small ? 6 : 8;
      ctx.save(); ctx.translate(x, y); ctx.rotate(Math.PI / 4);
      ctx.fillStyle = "#f59e0b"; ctx.strokeStyle = "#92400e"; ctx.lineWidth = 1.2;
      ctx.fillRect(-q / 2, -q / 2, q, q); ctx.strokeRect(-q / 2, -q / 2, q, q);
      ctx.restore();
    });
    inst.dep.forEach((d) => {
      const [x, y] = P(d);
      const q = small ? 9 : 12;
      ctx.fillStyle = "#0f172a";
      ctx.fillRect(x - q / 2, y - q / 2, q, q);
    });

    if (opts.labels && !small) {
      ctx.font = "11px Segoe UI, sans-serif";
      ctx.textAlign = "left";
      inst.cus.forEach((c, i) => {
        const [x, y] = P(c);
        ctx.fillStyle = "#334155";
        let t = "C" + (i + 1);
        if (opts.tw) t += " [" + inst.windows[i][0] + "–" + inst.windows[i][1] + "]";
        ctx.fillText(t, x + 7, y - 6);
      });
      ctx.font = "bold 11px Segoe UI, sans-serif";
      inst.sat.forEach((s, i) => { const [x, y] = P(s); ctx.fillStyle = "#92400e"; ctx.fillText("S" + (i + 1), x + 8, y + 13); });
      inst.dep.forEach((d, i) => { const [x, y] = P(d); ctx.fillStyle = "#0f172a"; ctx.fillText("D" + (i + 1), x + 9, y + 13); });
    }

    if (mover) {
      ctx.save();
      if (mover.kind === "truck") {
        ctx.fillStyle = "#1e293b"; ctx.strokeStyle = "#fff"; ctx.lineWidth = 2;
        ctx.fillRect(mover.x - 8, mover.y - 5, 16, 10); ctx.strokeRect(mover.x - 8, mover.y - 5, 16, 10);
      } else {
        ctx.fillStyle = DRONE_COLORS[mover.k % DRONE_COLORS.length]; ctx.strokeStyle = "#fff"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(mover.x, mover.y, 7, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(mover.x - 10, mover.y); ctx.lineTo(mover.x + 10, mover.y);
        ctx.moveTo(mover.x, mover.y - 10); ctx.lineTo(mover.x, mover.y + 10); ctx.stroke();
      }
      ctx.restore();
    }
    return legs.length;
  }

  function niceTicks(lo, hi, n) {
    if (!isFinite(lo) || !isFinite(hi)) return [];
    if (hi - lo < 1e-12) { hi = lo + 1; }
    const raw = (hi - lo) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const st = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
    const out = [];
    for (let v = Math.ceil(lo / st) * st; v <= hi + st * 1e-6; v += st) out.push(+v.toFixed(10));
    return out;
  }

  function fmt(v) {
    const a = Math.abs(v);
    if (a >= 100) return v.toFixed(0);
    if (a >= 10) return v.toFixed(1);
    if (a >= 1) return v.toFixed(2);
    return v.toFixed(3);
  }

  function frame(canvas, xr, yr, opts) {
    const { ctx, w, h } = setup(canvas);
    const m = { l: 52, r: 12, t: opts.legend ? 26 : 12, b: 36 };
    let [xa, xb] = xr, [ya, yb] = yr;
    if (xb - xa < 1e-12) { xa -= 1; xb += 1; }
    if (yb - ya < 1e-12) { const d = Math.abs(ya) * 0.05 || 1; ya -= d; yb += d; }
    const px = (xb - xa) * 0.04, py = (yb - ya) * 0.08;
    xa -= px; xb += px; ya -= py; yb += py;
    if (opts.yZero) ya = Math.min(0, ya);
    const X = (x) => m.l + (x - xa) / (xb - xa) * (w - m.l - m.r);
    const Y = (y) => h - m.b - (y - ya) / (yb - ya) * (h - m.t - m.b);
    ctx.font = "11px Segoe UI, sans-serif";
    ctx.strokeStyle = "#e2e8f0"; ctx.fillStyle = "#64748b"; ctx.lineWidth = 1;
    ctx.textAlign = "right";
    for (const t of niceTicks(ya, yb, 5)) {
      ctx.beginPath(); ctx.moveTo(m.l, Y(t)); ctx.lineTo(w - m.r, Y(t)); ctx.stroke();
      ctx.fillText(fmt(t), m.l - 6, Y(t) + 4);
    }
    ctx.textAlign = "center";
    if (!opts.noXTicks) for (const t of niceTicks(xa, xb, 6)) ctx.fillText(fmt(t), X(t), h - m.b + 15);
    ctx.strokeStyle = "#94a3b8";
    ctx.beginPath(); ctx.moveTo(m.l, m.t); ctx.lineTo(m.l, h - m.b); ctx.lineTo(w - m.r, h - m.b); ctx.stroke();
    ctx.fillStyle = "#334155";
    if (opts.xlabel) ctx.fillText(opts.xlabel, (m.l + w - m.r) / 2, h - 5);
    if (opts.ylabel) { ctx.save(); ctx.translate(13, (m.t + h - m.b) / 2); ctx.rotate(-Math.PI / 2); ctx.fillText(opts.ylabel, 0, 0); ctx.restore(); }
    if (opts.legend) {
      let lx = m.l + 4;
      ctx.textAlign = "left";
      for (const s of opts.legend) {
        ctx.fillStyle = s.color; ctx.fillRect(lx, 8, 12, 10);
        ctx.fillStyle = "#334155"; ctx.fillText(s.name, lx + 16, 17);
        lx += 24 + ctx.measureText(s.name).width;
      }
    }
    return { ctx, w, h, X, Y, m };
  }

  function lineChart(canvas, series, opts = {}) {
    const pts = series.flatMap((s) => s.xs.map((x, i) => [x, s.ys[i]])).filter(([, y]) => y !== null && isFinite(y));
    if (!pts.length) return empty(canvas, opts.emptyText || "No feasible solution yet (HV not available)");
    const xs = series.flatMap((s) => s.xs);
    const f = frame(canvas, [Math.min(...xs), Math.max(...xs)], [Math.min(...pts.map((p) => p[1])), Math.max(...pts.map((p) => p[1]))],
      { ...opts, legend: series.length > 1 ? series : null });
    for (const s of series) {
      f.ctx.strokeStyle = s.color; f.ctx.lineWidth = 2; f.ctx.beginPath();
      let pen = false;
      s.xs.forEach((x, i) => {
        const y = s.ys[i];
        if (y === null || !isFinite(y)) { pen = false; return; }
        if (!pen) { f.ctx.moveTo(f.X(x), f.Y(y)); pen = true; } else f.ctx.lineTo(f.X(x), f.Y(y));
      });
      f.ctx.stroke();
    }
  }

  function scatter(canvas, series, opts = {}) {
    const pts = series.flatMap((s) => s.pts);
    if (!pts.length) return empty(canvas, opts.emptyText || "No feasible solution yet");
    const f = frame(canvas, [Math.min(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[0]))],
      [Math.min(...pts.map((p) => p[1])), Math.max(...pts.map((p) => p[1]))], { ...opts, legend: opts.legend ? series.filter((s) => s.name) : null });
    for (const s of series) {
      const sorted = [...s.pts].sort((a, b) => a[0] - b[0]);
      if (s.step && sorted.length > 1) {
        f.ctx.strokeStyle = s.color; f.ctx.lineWidth = 1.5; f.ctx.beginPath();
        sorted.forEach(([x, y], i) => {
          if (i === 0) f.ctx.moveTo(f.X(x), f.Y(y));
          else { f.ctx.lineTo(f.X(x), f.Y(sorted[i - 1][1])); f.ctx.lineTo(f.X(x), f.Y(y)); }
        });
        f.ctx.stroke();
      }
      for (const [x, y] of s.pts) {
        f.ctx.beginPath(); f.ctx.arc(f.X(x), f.Y(y), s.size || 4.5, 0, Math.PI * 2);
        if (s.hollow) { f.ctx.strokeStyle = s.color; f.ctx.lineWidth = 1.2; f.ctx.stroke(); }
        else { f.ctx.fillStyle = s.color; f.ctx.fill(); }
      }
    }
    if (opts.highlight) {
      const [x, y] = opts.highlight;
      f.ctx.strokeStyle = "#0f172a"; f.ctx.lineWidth = 2;
      f.ctx.beginPath(); f.ctx.arc(f.X(x), f.Y(y), 8, 0, Math.PI * 2); f.ctx.stroke();
    }
  }

  function barChart(canvas, cats, series, opts = {}) {
    const vals = series.flatMap((s) => s.values.map((v, i) => (v === null ? 0 : v + (s.err && s.err[i] ? s.err[i] : 0))));
    if (!cats.length) return empty(canvas, "No data");
    const { ctx, w, h } = setup(canvas);
    const m = { l: 52, r: 12, t: 28, b: 70 };
    const top = Math.max(...vals, 1e-9) * 1.08;
    const Y = (v) => h - m.b - v / top * (h - m.t - m.b);
    ctx.font = "11px Segoe UI, sans-serif";
    ctx.strokeStyle = "#e2e8f0"; ctx.fillStyle = "#64748b"; ctx.textAlign = "right";
    for (const t of niceTicks(0, top, 5)) {
      ctx.beginPath(); ctx.moveTo(m.l, Y(t)); ctx.lineTo(w - m.r, Y(t)); ctx.stroke();
      ctx.fillText(fmt(t), m.l - 6, Y(t) + 4);
    }
    const gw = (w - m.l - m.r) / cats.length;
    const bw = gw * 0.8 / series.length;
    cats.forEach((c, i) => {
      series.forEach((s, k) => {
        const x = m.l + gw * i + gw * 0.1 + bw * k;
        const v = s.values[i];
        if (v === null || !isFinite(v)) {
          ctx.save(); ctx.translate(x + bw / 2 + 3, h - m.b - 4); ctx.rotate(-Math.PI / 2);
          ctx.fillStyle = s.color; ctx.textAlign = "left"; ctx.font = "9px Segoe UI, sans-serif";
          ctx.fillText(opts.nanText || "no feasible solution", 0, 0); ctx.restore();
          return;
        }
        ctx.fillStyle = s.color;
        ctx.fillRect(x, Y(v), bw - 1, h - m.b - Y(v));
        const e = s.err && s.err[i];
        if (e) {
          ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 1;
          const cx = x + bw / 2;
          ctx.beginPath(); ctx.moveTo(cx, Y(v + e)); ctx.lineTo(cx, Y(Math.max(0, v - e)));
          ctx.moveTo(cx - 3, Y(v + e)); ctx.lineTo(cx + 3, Y(v + e)); ctx.stroke();
        }
      });
      ctx.save();
      ctx.translate(m.l + gw * (i + 0.5), h - m.b + 8);
      ctx.rotate(-Math.PI / 5);
      ctx.fillStyle = "#334155"; ctx.textAlign = "right"; ctx.font = "11px Segoe UI, sans-serif";
      ctx.fillText(c, 0, 8);
      ctx.restore();
    });
    ctx.strokeStyle = "#94a3b8";
    ctx.beginPath(); ctx.moveTo(m.l, m.t); ctx.lineTo(m.l, h - m.b); ctx.lineTo(w - m.r, h - m.b); ctx.stroke();
    let lx = m.l + 4;
    ctx.textAlign = "left";
    for (const s of series) {
      ctx.fillStyle = s.color; ctx.fillRect(lx, 8, 12, 10);
      ctx.fillStyle = "#334155"; ctx.fillText(s.name, lx + 16, 17);
      lx += 24 + ctx.measureText(s.name).width;
    }
    if (opts.ylabel) { ctx.save(); ctx.translate(13, (m.t + h - m.b) / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = "center"; ctx.fillText(opts.ylabel, 0, 0); ctx.restore(); }
  }

  return { drawMap, lineChart, scatter, barChart, empty, legsOf, DRONE_COLORS };
})();
