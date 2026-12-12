const METHODS = ["reloc", "sa", "vns"];
const LABEL = { reloc: "DSDE", sa: "DSDE+SA", vns: "DSDE+VNS" };
const COLOR = { reloc: "#6366f1", sa: "#0d9488", vns: "#65a30d", repo: "#ea580c" };
const CATS = ["Ca", "Cb", "Cc", "Cd"].flatMap((g) => [1, 2, 3, 4, 5].map((k) => g + k));
const INSTANCES = CATS.flatMap((c) => [15, 30, 50, 100].flatMap((n) => [[2, 3], [3, 5], [6, 4]].map(([d, s]) => [`${c}_${d}${s}_${n}`, d, s, n])));
const HINT = {
  15: "About half a minute per method in the browser; good for a live demo.",
  30: "May take a few minutes per method in the browser.",
  50: "Slow in the browser (5–10 minutes per method). See the Experiment results tab for precomputed results.",
  100: "Very slow in the browser (over 20 minutes per method). Lower the number of evaluations or see the Experiment results tab.",
};

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const state = { inst: null, results: {}, selected: {}, running: {}, workers: {}, ready: {}, msgId: 0, pending: {}, bench: null, anim: {} };

function fmt(v, d = 4) {
  if (v === null || v === undefined || !isFinite(v)) return "–";
  return Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
}

function setStatus(text, cls = "") {
  const el = $("#status");
  el.textContent = text;
  el.className = "status " + cls;
}

function makeWorker(m) {
  const w = new Worker("web/js/worker.js");
  w.onmessage = (ev) => {
    const msg = ev.data;
    const cb = state.pending[msg.id];
    if (msg.type === "progress") {
      if (cb && cb.onProgress) cb.onProgress(msg);
      return;
    }
    if (!cb) return;
    delete state.pending[msg.id];
    if (msg.type === "error") cb.reject(new Error(msg.error));
    else cb.resolve(msg);
  };
  w.onerror = (e) => setStatus("Could not load the Python environment: " + (e.message || e), "err");
  state.workers[m] = w;
  state.ready[m] = call(m, { type: "init" });
  return w;
}

function call(m, payload, onProgress) {
  const id = ++state.msgId;
  return new Promise((resolve, reject) => {
    state.pending[id] = { resolve, reject, onProgress, m };
    state.workers[m].postMessage({ ...payload, id });
  });
}

function params() {
  return {
    name: $("#inst-select").value,
    N: Math.max(4, parseInt($("#p-N").value, 10) || 20),
    maxFE: Math.max(40, parseInt($("#p-maxFE").value, 10) || 2000),
    seed: parseInt($("#p-seed").value, 10) || 0,
    theta: parseFloat($("#p-theta").value) || 0,
    de_params: $("#p-de").value,
  };
}

function setProgress(m, frac, text) {
  $("#bar-" + m).style.width = Math.round(frac * 100) + "%";
  $("#txt-" + m).textContent = text;
}

function updateRunButtons() {
  const busy = METHODS.some((m) => state.running[m]);
  $("#btn-run-all").disabled = busy;
  $$("[data-run]").forEach((b) => (b.disabled = busy));
  $("#btn-stop").disabled = !busy;
  $("#inst-select").disabled = busy;
}

async function runMethods(list) {
  const p = params();
  if (!state.inst || state.inst.name !== p.name) await loadInstance(p.name);
  for (const m of list) {
    delete state.results[m];
    state.selected[m] = null;
    renderMethod(m);
    setProgress(m, 0, "0%");
  }
  renderCompare();
  const t0 = performance.now();
  setStatus(`${list.map((m) => LABEL[m]).join(", ")} running… (${p.name}, N = ${p.N}, ${p.maxFE} evaluations)`, "busy");
  const jobs = list.map(async (m) => {
    state.running[m] = true;
    updateRunButtons();
    try {
      await state.ready[m];
      const res = await call(m, { type: "run", params: { ...p, method: m } }, (pr) => {
        setProgress(m, pr.fe / pr.maxFE, Math.round((pr.fe / pr.maxFE) * 100) + "%");
      });
      if (!state.inst || res.data.instance !== state.inst.name) return;
      state.results[m] = res.data;
      state.selected[m] = bestIndex(res.data);
      setProgress(m, 1, res.data.runtime.toFixed(0) + " s");
      renderMethod(m);
      renderCompare();
      markTab(m);
    } catch (e) {
      if (state.running[m] !== "stopped") {
        setStatus(LABEL[m] + " hata verdi: " + e.message, "err");
        setProgress(m, 0, "–");
      }
    } finally {
      state.running[m] = false;
      updateRunButtons();
    }
  });
  await Promise.all(jobs);
  const done = list.filter((m) => state.results[m]);
  if (done.length === list.length) {
    setStatus(`Done (${((performance.now() - t0) / 1000).toFixed(0)} s). ${done.map((m) => LABEL[m] + " HV " + fmt(state.results[m].hv)).join(" · ")}`, "ok");
  }
}

function stopAll() {
  const stopped = METHODS.filter((m) => state.running[m]);
  if (!stopped.length) return;
  const old = [];
  for (const [id, cb] of Object.entries(state.pending)) {
    if (stopped.includes(cb.m)) { old.push(cb); delete state.pending[id]; }
  }
  for (const m of stopped) {
    state.running[m] = "stopped";
    state.workers[m].terminate();
  }
  for (const cb of old) cb.reject(new Error("stopped"));
  for (const m of stopped) {
    makeWorker(m);
    setProgress(m, 0, "durdu");
  }
  setStatus("Stopped. Reloading the Python environment…", "");
  Promise.all(METHODS.map((m) => state.ready[m])).then(() => setStatus("Ready.", "ok"));
}

function minCost(r) {
  return r && r.solutions.length ? Math.min(...r.solutions.map((s) => s.f1 + s.f2)) : null;
}

function bestIndex(r) {
  if (!r.solutions.length) return null;
  let b = 0;
  r.solutions.forEach((s, i) => { if (s.f1 + s.f2 < r.solutions[b].f1 + r.solutions[b].f2) b = i; });
  return b;
}

function markTab(m) {
  const b = $(`.tabs button[data-tab="${m}"]`);
  if (b && !b.querySelector(".dot")) b.insertAdjacentHTML("beforeend", '<span class="dot"></span>');
}

function hideBoot() {
  const b = $("#boot");
  if (b && !b.classList.contains("hide")) { b.classList.add("hide"); setTimeout(() => b.remove(), 600); }
}

function bootMsg(t, err) {
  const m = $("#boot-msg");
  if (m) { m.textContent = t; if (err) $("#boot").classList.add("err"); }
}

function clearMarks() { $$(".tabs .dot").forEach((d) => d.remove()); }

async function loadInstance(name) {
  setStatus("Loading " + name + "…", "busy");
  await state.ready.reloc;
  const res = await call("reloc", { type: "instance", name });
  state.inst = res.data;
  state.results = {};
  state.selected = {};
  clearMarks();
  METHODS.forEach((m) => { setProgress(m, 0, "–"); renderMethod(m); });
  renderProblem();
  renderCompare();
  hideBoot();
  setStatus(`${name} loaded: ${state.inst.nd} depots, ${state.inst.ns} satellites, ${state.inst.nc} customers. Press ▶ to run.`, "ok");
}

function renderProblem() {
  const inst = state.inst;
  Viz.drawMap($("#map-problem"), inst, null, { labels: $("#opt-labels").checked, tw: $("#opt-tw").checked });
  if (!inst) return;
  const nDel = inst.delivery.filter(Boolean).length;
  const dem = inst.demand.reduce((a, b) => a + b, 0);
  const kpi = (icon, v, k, s) => `<div class="kpi"><div class="kpi-ico">${icon}</div><div><div class="kpi-v">${v}</div><div class="kpi-k">${k}</div>${s ? `<div class="kpi-s">${s}</div>` : ""}</div></div>`;
  const tw = inst.windows;
  $("#kpis").innerHTML =
    kpi("■", inst.nd, "Depots", "truck bases") +
    kpi("◆", inst.ns, "Satellites", "transfer points") +
    kpi("●", inst.nc, "Customers", `${nDel} delivery · ${inst.nc - nDel} pickup`) +
    kpi("⚖", fmt(dem, 1) + " kg", "Total demand", "drone limit 10 kg") +
    kpi("⏱", `${Math.min(...tw.map((w) => w[0]))}–${Math.max(...tw.map((w) => w[1]))}`, "Time horizon (min)", "hard windows") +
    kpi("⚡", fmt(inst.E, 0) + " Wh", "Drone battery", "load-dependent power");
  $("#inst-info").innerHTML = `<table class="tbl">
    <tr><td>Instance</td><td><b>${inst.name}</b> (${inst.case}.csv)</td></tr>
    <tr><td>Depots / satellites / customers</td><td>${inst.nd} / ${inst.ns} / ${inst.nc}</td></tr>
    <tr><td>Delivery / pickup customers</td><td>${nDel} / ${inst.nc - nDel}</td></tr>
    <tr><td>Total demand</td><td>${fmt(dem, 1)} kg</td></tr>
    <tr><td>Time windows</td><td>${Math.min(...inst.windows.map((w) => w[0]))} – ${Math.max(...inst.windows.map((w) => w[1]))} min</td></tr>
    <tr><td>HV reference point</td><td>(${inst.ref[0]}, ${inst.ref[1]})</td></tr>
  </table>`;
  renderMatrix();
}

function matrixData() {
  const inst = state.inst;
  const sel = $("#mat-select").value;
  const ids = inst.nodes.map((r) => r[0]);
  if (sel === "Nodes") {
    const head = ["ID", "Type", "x", "y", "TW start (min)", "TW end (min)", "Demand", "Service time (min)", "Customer type"];
    return { head, rows: inst.nodes.map((r) => r.map((v) => (v === null ? "" : v))) };
  }
  const M = inst.matrices[sel];
  return { head: ["", ...ids], rows: M.map((row, i) => [ids[i], ...row.map((v) => (v === null ? "–" : v))]) };
}

function renderMatrix() {
  if (!state.inst) return;
  const { head, rows } = matrixData();
  const isM = $("#mat-select").value !== "Nodes";
  let h = "<table><tr>" + head.map((c, i) => `<th class="${i === 0 && isM ? "rowh" : "num"}">${c}</th>`).join("") + "</tr>";
  for (const r of rows) {
    h += "<tr>" + r.map((c, i) => {
      if (i === 0) return `<td class="${isM ? "rowh" : ""}">${c}</td>`;
      if (c === "–") return '<td class="dash">–</td>';
      return `<td class="num">${typeof c === "number" ? fmt(c, isM ? 2 : (Number.isInteger(c) ? 0 : 1)) : c}</td>`;
    }).join("") + "</tr>";
  }
  $("#mat-table").innerHTML = h + "</table>";
}

function download(name, text, type = "text/plain") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function toCSV(head, rows) {
  const q = (v) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[,"\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  };
  return "﻿" + [head, ...rows].map((r) => r.map(q).join(",")).join("\n");
}

function routeTexts(sol) {
  const trucks = sol.trucks.map((t, i) => ({
    i: i + 1, text: ["D" + (t.dep + 1), ...t.sats.map((s) => "S" + (s + 1)), "D" + (t.dep + 1)].join(" → "),
  }));
  const drones = sol.drones.map((d, i) => ({
    i: i + 1, text: ["S" + (d.sat + 1), ...d.cus.map((c) => "C" + (c + 1)), "S" + (d.end + 1)].join(" → "),
    n: d.cus.length, load: d.load, energy: d.energy,
  }));
  return { trucks, drones };
}

function methodSection(m) { return $("#tab-" + m); }

function ensureMethodDom(m) {
  const sec = methodSection(m);
  if (sec.dataset.built) return sec;
  sec.appendChild($("#method-template").content.cloneNode(true));
  sec.dataset.built = "1";
  $(".m-range", sec).addEventListener("input", (e) => {
    stopAnim(m);
    drawMethodMap(m, e.target.value / 1000);
  });
  $(".m-play", sec).addEventListener("click", () => toggleAnim(m));
  $(".m-png", sec).addEventListener("click", () => {
    const c = $(".m-map", sec);
    const a = document.createElement("a");
    a.href = c.toDataURL("image/png");
    a.download = `${state.inst ? state.inst.name : "map"}_${LABEL[m]}.png`;
    a.click();
  });
  $(".m-json", sec).addEventListener("click", () => {
    const r = state.results[m];
    if (r) download(`${r.instance}_${LABEL[m]}.json`, JSON.stringify(r, null, 1), "application/json");
  });
  return sec;
}

function drawMethodMap(m, progress = 1) {
  const sec = methodSection(m);
  const r = state.results[m];
  const sol = r && state.selected[m] !== null ? r.solutions[state.selected[m]] : null;
  const legs = Viz.drawMap($(".m-map", sec), state.inst, sol, { labels: true, progress });
  const clock = $(".m-clock", sec);
  if (sol && legs) {
    const done = Math.min(legs, Math.floor(progress * legs + 1e-9));
    clock.textContent = `${done} / ${legs} legs`;
  } else clock.textContent = "";
}

function stopAnim(m) {
  if (state.anim[m]) cancelAnimationFrame(state.anim[m].raf);
  state.anim[m] = null;
  const sec = methodSection(m);
  if (sec.dataset.built) $(".m-play", sec).textContent = "▶ Play";
}

function toggleAnim(m) {
  const sec = methodSection(m);
  if (state.anim[m]) return stopAnim(m);
  const r = state.results[m];
  if (!r || state.selected[m] === null) return;
  const range = $(".m-range", sec);
  let p = range.value >= 1000 ? 0 : range.value / 1000;
  const legs = Viz.legsOf(state.inst, r.solutions[state.selected[m]]).length || 1;
  let last = performance.now();
  $(".m-play", sec).textContent = "⏸ Duraklat";
  const tick = (now) => {
    const speed = parseFloat($(".m-speed", sec).value);
    p = Math.min(1, p + ((now - last) / 1000) * speed * 4 / legs);
    last = now;
    range.value = Math.round(p * 1000);
    drawMethodMap(m, p);
    if (p >= 1) return stopAnim(m);
    state.anim[m].raf = requestAnimationFrame(tick);
  };
  state.anim[m] = { raf: requestAnimationFrame(tick) };
}

function card(k, v, s = "") {
  return `<div class="card"><div class="k">${k}</div><div class="v">${v}</div>${s ? `<div class="s">${s}</div>` : ""}</div>`;
}

function renderMethod(m) {
  const sec = ensureMethodDom(m);
  stopAnim(m);
  const r = state.results[m];
  const info = $(".m-info", sec);
  const desc = {
    reloc: "DSDE from the paper: the decoder builds the plan, then improves it by relocating customers within the same route and stops at the first local optimum.",
    sa: "DSDE+SA: the local search step is simulated annealing. One of 5 moves is chosen at random; a worse plan is accepted with a temperature-dependent probability, a plan with a larger constraint violation is rejected.",
    vns: "DSDE+VNS: the local search step is variable neighbourhood search. Moves are tried from small to large; without improvement it switches to the next, larger move type.",
  }[m];
  if (!r) {
    info.innerHTML = `<p>${desc}</p><p class="empty">${state.running[m] ? "Running…" : "Not run yet. Start it with ▶ in the control panel."}</p>`;
    $(".m-cards", sec).innerHTML = "";
    $(".m-pareto", sec).innerHTML = "";
    $(".m-trucks", sec).innerHTML = "";
    $(".m-drones", sec).innerHTML = "";
    Viz.empty($(".m-front", sec), "No result");
    Viz.empty($(".m-hv", sec), "No result");
    drawMethodMap(m);
    return;
  }
  info.innerHTML = `<p>${desc}</p>`;
  const sel = state.selected[m];
  const sol = sel !== null ? r.solutions[sel] : null;
  $(".m-cards", sec).innerHTML =
    card("HV", fmt(r.hv), "higher = better") +
    card("f1 fixed cost", sol ? "$" + fmt(sol.f1, 2) : "–", "trucks + drones") +
    card("f2 operating cost", sol ? "$" + fmt(sol.f2, 3) : "–", "km + Wh") +
    card("Total cost", sol ? "$" + fmt(sol.f1 + sol.f2, 3) : "–", "f1 + f2, secondary") +
    card("Trucks / drones", sol ? `${sol.trucks.length} / ${sol.drones.length}` : "–", "routes / trips") +
    card("Pareto", r.solutions.length, "solutions") +
    card("Time", fmt(r.runtime, 1) + " s", "in browser") +
    card("Local search gain", fmt(r.ls_gain, 2) + " %", "average");
  if (!r.solutions.length) {
    $(".m-pareto", sec).innerHTML = '<p class="empty">No solution fully meets the time windows, so HV = 0 for this run. The authors also found no feasible solution on this instance in some runs.</p>';
  } else {
    let h = '<table><tr><th>#</th><th class="num">f1 fixed ($)</th><th class="num">f2 operating ($)</th><th class="num">Trucks</th><th class="num">Drones</th><th class="num">Total cost ($)</th></tr>';
    r.solutions.forEach((s, i) => {
      h += `<tr class="click ${i === sel ? "sel" : ""}" data-i="${i}"><td>${i + 1}</td><td class="num">${fmt(s.f1, 2)}</td><td class="num">${fmt(s.f2, 3)}</td><td class="num">${s.trucks.length}</td><td class="num">${s.drones.length}</td><td class="num">${fmt(s.f1 + s.f2, 3)}</td></tr>`;
    });
    $(".m-pareto", sec).innerHTML = h + "</table>";
    $$(".m-pareto tr.click", sec).forEach((tr) => tr.addEventListener("click", () => {
      state.selected[m] = Number(tr.dataset.i);
      renderMethod(m);
      if (m === "reloc" || m === "sa" || m === "vns") renderCompare();
    }));
  }
  if (sol) {
    const t = routeTexts(sol);
    $(".m-trucks", sec).innerHTML = "<table><tr><th>#</th><th>Route</th></tr>" +
      t.trucks.map((x) => `<tr><td>${x.i}</td><td>${x.text}</td></tr>`).join("") + "</table>";
    $(".m-drones", sec).innerHTML = '<table><tr><th>#</th><th>Route</th><th class="num">Customers</th><th class="num">Load (kg)</th><th class="num">Energy (Wh)</th></tr>' +
      t.drones.map((x) => `<tr><td><span style="color:${Viz.DRONE_COLORS[(x.i - 1) % Viz.DRONE_COLORS.length]}">●</span> ${x.i}</td><td>${x.text}</td><td class="num">${x.n}</td><td class="num">${fmt(x.load, 1)}</td><td class="num">${fmt(x.energy, 1)}</td></tr>`).join("") + "</table>";
  } else {
    $(".m-trucks", sec).innerHTML = "";
    $(".m-drones", sec).innerHTML = "";
  }
  const feas = r.population.filter((p) => p[2]).map((p) => [p[0], p[1]]);
  Viz.scatter($(".m-front", sec), [
    { name: "final population", pts: feas, color: "#94a3b8", hollow: true, size: 4 },
    { name: "Pareto solutions (archive)", pts: r.solutions.map((s) => [s.f1, s.f2]), color: COLOR[m], step: true },
  ], { xlabel: "f1 fixed cost ($)", ylabel: "f2 operating cost ($)", legend: true, highlight: sol ? [sol.f1, sol.f2] : null });
  Viz.lineChart($(".m-hv", sec), [{ name: LABEL[m], color: COLOR[m], xs: r.history.gen, ys: r.history.hv }],
    { xlabel: "generation", ylabel: "HV" });
  const range = $(".m-range", sec);
  range.value = 1000;
  drawMethodMap(m, 1);
}

function renderCompare() {
  const have = METHODS.filter((m) => state.results[m]);
  const cards = $("#cmp-cards");
  if (!have.length) {
    cards.innerHTML = '<div class="panel empty" style="grid-column:1/-1">To compare, press ▶ <b>Run all three methods</b> in the control panel.</div>';
    $("#cmp-verdict").textContent = "";
    Viz.empty($("#cmp-front"), "No result");
    Viz.empty($("#cmp-hv"), "No result");
    METHODS.forEach((m) => Viz.drawMap($("#cmp-map-" + m), state.inst, null, { small: true }));
    return;
  }
  const hvVal = (r) => (r && r.hv !== null && isFinite(r.hv) ? r.hv : 0);
  const okHv = have.map((m) => hvVal(state.results[m]));
  const topHv = okHv.length ? Math.max(...okHv) : null;
  const nTop = topHv === null || topHv <= 0 ? 0 : okHv.filter((h) => Math.abs(h - topHv) < 1e-6).length;
  cards.innerHTML = METHODS.map((m) => {
    const r = state.results[m];
    const c = minCost(r);
    const win = r && nTop > 0 && nTop < okHv.length && Math.abs(hvVal(r) - topHv) < 1e-6;
    if (!r) return `<div class="card method-card ${m}"><h5 class="c-${m}">${LABEL[m]}</h5><p class="muted">${state.running[m] ? "running…" : "not run"}</p></div>`;
    const b = state.selected[m] !== null ? r.solutions[state.selected[m]] : null;
    return `<div class="card method-card ${m} ${win ? "winner" : ""}"><h5 class="c-${m}">${LABEL[m]}${win ? '<span class="badge">🏆 highest HV</span>' : ""}</h5><div class="big-hv">${fmt(hvVal(r))}<span>HV</span></div><table>
      <tr><td>f1 fixed cost</td><td>${b ? "$" + fmt(b.f1, 2) : "–"}</td></tr>
      <tr><td>f2 operating cost</td><td>${b ? "$" + fmt(b.f2, 3) : "–"}</td></tr>
      <tr><td>Total cost (secondary)</td><td>${c === null ? "–" : "$" + fmt(c, 3)}</td></tr>
      <tr><td>Pareto solutions</td><td>${r.solutions.length}</td></tr>
      <tr><td>Trucks / drones</td><td>${b ? b.trucks.length + " / " + b.drones.length : "–"}</td></tr>
      <tr><td>Local search gain</td><td>${fmt(r.ls_gain, 2)} %</td></tr>
      <tr><td>Time</td><td>${fmt(r.runtime, 1)} s</td></tr></table></div>`;
  }).join("");
  let v = "";
  if (topHv !== null && topHv > 0) {
    const winners = have.filter((m) => Math.abs(hvVal(state.results[m]) - topHv) < 1e-6).map((m) => LABEL[m]);
    v = winners.length === have.length && have.length > 1
      ? `In this run the methods reached the same HV (${fmt(topHv)}).`
      : `Highest HV in this run: <b>${winners.join(", ")}</b> (${fmt(topHv)}).`;
    v += " This is a single run, so no statistical test; see Experiment results.";
  } else v = "No method found a solution that fully meets the time windows in this run.";
  $("#cmp-verdict").innerHTML = v;
  Viz.scatter($("#cmp-front"), have.map((m) => ({ name: LABEL[m], color: COLOR[m], step: true, pts: state.results[m].solutions.map((s) => [s.f1, s.f2]) })),
    { xlabel: "f1 fixed cost ($)", ylabel: "f2 operating cost ($)", legend: true });
  Viz.lineChart($("#cmp-hv"), have.map((m) => ({ name: LABEL[m], color: COLOR[m], xs: state.results[m].history.gen, ys: state.results[m].history.hv })),
    { xlabel: "generation", ylabel: "HV" });
  METHODS.forEach((m) => {
    const r = state.results[m];
    const sol = r && state.selected[m] !== null ? r.solutions[state.selected[m]] : null;
    Viz.drawMap($("#cmp-map-" + m), state.inst, sol, { small: true });
  });
}

async function loadBench() {
  try {
    const r = await fetch("web/data/results.json", { cache: "no-store" });
    if (!r.ok) throw new Error();
    state.bench = await r.json();
  } catch {
    state.bench = null;
  }
  renderBench();
}

function hvOf(r) {
  return r && r.hv_mean !== null && r.hv_mean !== undefined ? r.hv_mean : null;
}

function mean(v) {
  const x = v.filter((a) => a !== null && a !== undefined);
  return x.length ? x.reduce((a, b) => a + b, 0) / x.length : null;
}

function bestOf(B, get, n) {
  const hv = B.methods.map((m) => hvOf(get(n, m)));
  const fin = hv.filter((x) => x !== null);
  if (!fin.length) return null;
  const best = Math.max(...fin);
  if (best <= 0) return null;
  const idx = hv.map((x, i) => (x !== null && Math.abs(x - best) < 1e-6 ? i : -1)).filter((i) => i >= 0);
  return idx.length > 1 ? "tie" : B.methods[idx[0]];
}

const pct = (x) => (x === null || x === undefined ? "–" : Math.round(x * 100) + " %");

function renderBenchSummary(B, get, group) {
  const cats = CATS.filter((c) => c.startsWith(group) && B.instances.some((n) => n.startsWith(c + "_")));
  if (!cats.length) {
    $("#bench-summary").innerHTML = `<p class="empty">No results for group ${group} yet.</p>`;
    $("#bench-tests").innerHTML = "";
    return;
  }
  const all = B.instances.filter((n) => n.startsWith(group));
  const cols = [...B.methods, "tie", "none"];
  const count = (list) => cols.map((k) => list.filter((n) => (bestOf(B, get, n) ?? "none") === k).length);
  const avg = (list, m, key) => mean(list.map((n) => (get(n, m) ? get(n, m)[key] : null)));
  let h = '<table><tr><th>Set</th><th class="num">Instances</th>' + B.methods.map((m) => `<th class="num">${m} highest HV</th>`).join("") +
    '<th class="num">Tie</th><th class="num">No feasible</th>' +
    B.methods.map((m) => `<th class="num">${m} mean HV</th>`).join("") +
    B.methods.map((m) => `<th class="num">${m} feasible rate</th>`).join("") + "</tr>";
  const rows = [...cats.map((c) => [c, B.instances.filter((n) => n.startsWith(c + "_"))]), [`${group} total`, all]];
  for (const [lab, list] of rows) {
    const k = count(list);
    const top = Math.max(...k.slice(0, B.methods.length));
    const hvs = B.methods.map((m) => avg(list, m, "hv_mean"));
    const topHv = Math.max(...hvs.filter((x) => x !== null));
    h += `<tr class="${lab.endsWith("total") ? "total" : ""}"><td><b>${lab}</b></td><td class="num">${list.length}</td>` +
      k.map((v, i) => `<td class="num ${i < B.methods.length && v === top && v > 0 ? "best" : ""}">${v}</td>`).join("") +
      hvs.map((x) => `<td class="num ${x !== null && Math.abs(x - topHv) < 1e-9 ? "best" : ""}">${x === null ? "–" : fmt(x)}</td>`).join("") +
      B.methods.map((m) => `<td class="num">${pct(avg(list, m, "feasible_rate"))}</td>`).join("") + "</tr>";
  }
  $("#bench-summary").innerHTML = h + "</table>";
  const tests = (B.tests || []).filter((t) => t.scope === group || t.scope === "All");
  if (!tests.length) {
    $("#bench-tests").innerHTML = '<p class="empty">No test results.</p>';
    return;
  }
  let t = '<table><tr><th>Instances used</th><th>Method</th><th class="num">Instances</th><th class="num">Better</th><th class="num">Worse</th><th class="num">Tie</th><th class="num">p-value</th><th class="num">Result</th></tr>';
  for (const x of tests) {
    const res = x.result === "-" ? "−" : x.result;
    t += `<tr class="${x.scope === "All" ? "total" : ""}"><td><b>${x.scope === "All" ? "All groups" : "Group " + x.scope}</b></td><td>${x.method} vs ${x.vs}</td><td class="num">${x.instances}</td><td class="num">${x.better}</td><td class="num">${x.worse}</td><td class="num">${x.tie}</td><td class="num">${x.p_value < 0.0001 ? "< 0.0001" : fmt(x.p_value, 4)}</td><td class="num ${x.result === "+" ? "best" : ""}"><b>${res}</b></td></tr>`;
  }
  $("#bench-tests").innerHTML = t + "</table>";
}

function renderBench() {
  const B = state.bench;
  if (!B) {
    $("#bench-note").textContent = "No precomputed results found (web/data/results.json). To create them: python run_dsde.py, then python web/build_results.py results";
    Viz.empty($("#bench-chart"), "No data");
    $("#bench-summary").innerHTML = "";
    $("#bench-tests").innerHTML = "";
    $("#bench-table").innerHTML = "";
    return;
  }
  const methods = B.methods;
  const cat = $("#bench-cat").value;
  const get = (n, m) => B.rows.find((r) => r.instance === n && r.method === m);
  const group = cat.slice(0, 2);
  renderBenchSummary(B, get, group);
  const inGroup = B.instances.filter((n) => n.startsWith(group)).length;
  $("#bench-note").innerHTML = `Group <b>${group}</b>: ${inGroup} instances × ${B.note.replace(/^\d+ instances × /, "")} Run on the desktop (Python); times are desktop times.`;
  const names = B.instances.filter((n) => n.startsWith(cat + "_"));
  if (!names.length) {
    Viz.empty($("#bench-chart"), `No results for set ${cat} yet`);
    $("#bench-table").innerHTML = "";
    state.benchCSV = null;
    return;
  }
  const series = methods.map((m) => ({ name: m, color: COLOR[{ "DSDE": "reloc", "DSDE+SA": "sa", "DSDE+VNS": "vns" }[m]] || "#64748b",
    values: names.map((n) => hvOf(get(n, m))), err: names.map((n) => (get(n, m) && get(n, m).hv_std !== null ? get(n, m).hv_std : 0)) }));
  const repoVals = names.map((n) => (get(n, methods[0]) ? get(n, methods[0]).repo_hv_mean : null));
  if (repoVals.some((v) => v !== null)) series.push({ name: "Authors (repo)", color: COLOR.repo, values: repoVals,
    err: names.map((n) => (get(n, methods[0]) ? get(n, methods[0]).repo_hv_std : 0)) });
  Viz.barChart($("#bench-chart"), names, series, { ylabel: "HV (higher = better)" });
  let h = "<table><tr><th>Instance</th>" + methods.map((m) => `<th class="num">${m} HV</th>`).join("") + '<th class="num">Authors HV</th>' +
    methods.map((m) => `<th class="num">${m} feasible rate</th>`).join("") +
    methods.map((m) => `<th class="num">${m} avg f1 ($)</th>`).join("") +
    methods.map((m) => `<th class="num">${m} avg f2 ($)</th>`).join("") +
    methods.map((m) => `<th class="num">${m} best f1 ($)</th>`).join("") +
    methods.map((m) => `<th class="num">${m} best f2 ($)</th>`).join("") +
    methods.map((m) => `<th class="num">${m} total cost ($, secondary)</th>`).join("") +
    methods.map((m) => `<th class="num">${m} time (s)</th>`).join("") + "<th>Highest HV</th></tr>";
  const csvRows = [];
  const val = (r, k) => (r && r[k] !== null && r[k] !== undefined ? r[k] : null);
  for (const n of names) {
    const rows = methods.map((m) => get(n, m));
    const hv = rows.map(hvOf);
    const fin = hv.filter((x) => x !== null);
    const best = fin.length ? Math.max(...fin) : null;
    const nb = best === null ? 0 : hv.filter((x) => x !== null && Math.abs(x - best) < 1e-6).length;
    const bestName = bestOf(B, get, n) ?? "no feasible solution";
    const runs = rows[0] ? rows[0].runs : "";
    const cell = (x, d) => `<td class="num">${x === null ? "–" : fmt(x, d)}</td>`;
    h += `<tr><td>${n}</td>` + hv.map((x, i) => `<td class="num ${best > 0 && nb === 1 && x === best ? "best" : ""}">${x === null ? "–" : fmt(x)}${runs > 1 && x !== null ? ` <span class="muted">± ${fmt(rows[i].hv_std, 4)}</span>` : ""}</td>`).join("") +
      `<td class="num">${rows[0] && rows[0].repo_hv_mean !== null ? fmt(rows[0].repo_hv_mean) : "–"}</td>` +
      rows.map((r) => `<td class="num">${pct(val(r, "feasible_rate"))}</td>`).join("") +
      rows.map((r) => cell(val(r, "f1_mean"), 2)).join("") +
      rows.map((r) => cell(val(r, "f2_mean"), 3)).join("") +
      rows.map((r) => cell(val(r, "f1_min"), 2)).join("") +
      rows.map((r) => cell(val(r, "f2_min"), 3)).join("") +
      rows.map((r) => cell(val(r, "cost_mean"), 3)).join("") +
      rows.map((r) => cell(val(r, "time_mean_s"), 1)).join("") +
      `<td>${bestName}</td></tr>`;
    const v = (k) => rows.map((r) => (val(r, k) === null ? "" : val(r, k)));
    csvRows.push([n, ...v("hv_mean"), ...v("hv_std"), rows[0] && rows[0].repo_hv_mean !== null ? rows[0].repo_hv_mean : "",
      ...v("feasible_rate"), ...v("f1_mean"), ...v("f2_mean"), ...v("f1_min"), ...v("f2_min"), ...v("cost_mean"), ...v("time_mean_s"), bestName]);
  }
  $("#bench-table").innerHTML = h + "</table>";
  state.benchCSV = toCSV(["Instance", ...methods.map((m) => m + " HV mean"), ...methods.map((m) => m + " HV std"), "Authors HV",
    ...methods.map((m) => m + " feasible rate"), ...methods.map((m) => m + " avg f1 ($)"), ...methods.map((m) => m + " avg f2 ($)"),
    ...methods.map((m) => m + " best f1 ($)"), ...methods.map((m) => m + " best f2 ($)"),
    ...methods.map((m) => m + " total cost ($, secondary)"), ...methods.map((m) => m + " time (s)"), "Highest HV"], csvRows);
}

function switchTab(name) {
  $$(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$("main > section").forEach((s) => s.classList.toggle("active", s.id === "tab-" + name));
  requestAnimationFrame(() => {
    if (name === "problem") renderProblem();
    else if (METHODS.includes(name)) renderMethod(name);
    else if (name === "compare") renderCompare();
    else if (name === "bench") renderBench();
  });
}

function init() {
  const sel = $("#inst-select");
  const setSel = $("#set-select");
  setSel.innerHTML = ["Ca", "Cb", "Cc", "Cd"].map((g) => `<optgroup label="Group ${g}">` +
    CATS.filter((c) => c.startsWith(g)).map((c) => `<option value="${c}">${c}</option>`).join("") + "</optgroup>").join("");
  const fillInst = () => {
    sel.innerHTML = INSTANCES.filter((x) => x[0].startsWith(setSel.value + "_"))
      .map(([n, d, s, c]) => `<option value="${n}">${c} cust · ${d}D ${s}S</option>`).join("");
  };
  fillInst();
  $("#bench-cat").innerHTML = ["Ca", "Cb", "Cc", "Cd"].map((g) => `<optgroup label="Group ${g}">` +
    CATS.filter((c) => c.startsWith(g)).map((c) => `<option value="${c}">Set ${c}</option>`).join("") + "</optgroup>").join("");
  $("#bench-cat").addEventListener("change", renderBench);
  const hint = () => { $("#inst-hint").textContent = HINT[INSTANCES.find((x) => x[0] === sel.value)[3]]; };
  hint();
  sel.addEventListener("change", () => { hint(); loadInstance(sel.value).catch((e) => setStatus(e.message, "err")); });
  setSel.addEventListener("change", () => {
    fillInst(); hint();
    $("#bench-cat").value = setSel.value;
    renderBench();
    loadInstance(sel.value).catch((e) => setStatus(e.message, "err"));
  });
  $$(".tabs button").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
  $("#btn-run-all").addEventListener("click", () => runMethods(METHODS));
  $$("[data-run]").forEach((b) => b.addEventListener("click", () => runMethods([b.dataset.run])));
  $("#btn-stop").addEventListener("click", stopAll);
  $("#opt-labels").addEventListener("change", renderProblem);
  $("#opt-tw").addEventListener("change", renderProblem);
  $("#mat-select").addEventListener("change", renderMatrix);
  $("#btn-mat-csv").addEventListener("click", () => {
    if (!state.inst) return;
    const { head, rows } = matrixData();
    download(`${state.inst.name}_${$("#mat-select").value}.csv`, toCSV(head, rows), "text/csv");
  });
  $("#btn-bench-csv").addEventListener("click", () => { if (state.benchCSV) download("experiment_results.csv", state.benchCSV, "text/csv"); });
  window.addEventListener("resize", () => {
    clearTimeout(state.rz);
    state.rz = setTimeout(() => switchTab($(".tabs button.active").dataset.tab), 150);
  });
  METHODS.forEach((m) => { ensureMethodDom(m); renderMethod(m); });
  renderCompare();
  Viz.drawMap($("#map-problem"), null, null);
  updateRunButtons();
  if (location.protocol === "file:") {
    setStatus("This page was opened directly from a file, so the browser cannot load Python. Run 'python app.py' in the project folder.", "err");
    bootMsg("Opened as a file: the browser cannot start Python here. Run 'python app.py' in the project folder.", true);
    return;
  }
  METHODS.forEach(makeWorker);
  loadBench();
  setStatus("Loading the Python environment (a few seconds the first time)…", "busy");
  loadInstance(sel.value).catch((e) => { setStatus("Could not load: " + e.message, "err"); bootMsg("Could not load: " + e.message, true); });
}

document.addEventListener("DOMContentLoaded", init);
