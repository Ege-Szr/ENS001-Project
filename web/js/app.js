const METHODS = ["reloc", "sa", "vns"];
const LABEL = { reloc: "DSDE", sa: "DSDE+SA", vns: "DSDE+VNS" };
const COLOR = { reloc: "#1f3b73", sa: "#0e7490", vns: "#15803d", repo: "#d97706" };
const INSTANCES = [
  ["Ca1_23_15", 2, 3, 15], ["Ca1_35_15", 3, 5, 15], ["Ca1_64_15", 6, 4, 15],
  ["Ca1_23_30", 2, 3, 30], ["Ca1_35_30", 3, 5, 30], ["Ca1_64_30", 6, 4, 30],
  ["Ca1_23_50", 2, 3, 50], ["Ca1_35_50", 3, 5, 50], ["Ca1_64_50", 6, 4, 50],
  ["Ca1_23_100", 2, 3, 100], ["Ca1_35_100", 3, 5, 100], ["Ca1_64_100", 6, 4, 100],
];
const HINT = {
  15: "Tarayıcıda yöntem başına yaklaşık yarım dakika sürer; canlı gösterim için uygundur.",
  30: "Tarayıcıda yöntem başına birkaç dakika sürebilir.",
  50: "Tarayıcıda uzun sürer (yöntem başına 5–10 dakika). Hazır sonuçlar için Deney sonuçları sekmesine bakın.",
  100: "Tarayıcıda çok uzun sürer (yöntem başına 20 dakikadan fazla). Değerlendirme sayısını düşürün ya da Deney sonuçları sekmesine bakın.",
};

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const state = { inst: null, results: {}, selected: {}, running: {}, workers: {}, ready: {}, msgId: 0, pending: {}, bench: null, anim: {} };

function fmt(v, d = 4) {
  if (v === null || v === undefined || !isFinite(v)) return "–";
  return Number(v).toLocaleString("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d });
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
  w.onerror = (e) => setStatus("Python ortamı yüklenemedi: " + (e.message || e), "err");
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
  setStatus(`${list.map((m) => LABEL[m]).join(", ")} çalışıyor… (${p.name}, N = ${p.N}, ${p.maxFE} değerlendirme)`, "busy");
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
    setStatus(`Bitti (${((performance.now() - t0) / 1000).toFixed(0)} s). ${done.map((m) => LABEL[m] + " HV " + fmt(state.results[m].hv)).join(" · ")}`, "ok");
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
  for (const cb of old) cb.reject(new Error("durduruldu"));
  for (const m of stopped) {
    makeWorker(m);
    setProgress(m, 0, "durdu");
  }
  setStatus("Durduruldu. Python ortamı yeniden yükleniyor…", "");
  Promise.all(METHODS.map((m) => state.ready[m])).then(() => setStatus("Hazır.", "ok"));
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

function clearMarks() { $$(".tabs .dot").forEach((d) => d.remove()); }

async function loadInstance(name) {
  setStatus(name + " yükleniyor…", "busy");
  await state.ready.reloc;
  const res = await call("reloc", { type: "instance", name });
  state.inst = res.data;
  state.results = {};
  state.selected = {};
  clearMarks();
  METHODS.forEach((m) => { setProgress(m, 0, "–"); renderMethod(m); });
  renderProblem();
  renderCompare();
  setStatus(`${name} yüklendi: ${state.inst.nd} depo, ${state.inst.ns} uydu, ${state.inst.nc} müşteri. ▶ ile çalıştırın.`, "ok");
}

function renderProblem() {
  const inst = state.inst;
  Viz.drawMap($("#map-problem"), inst, null, { labels: $("#opt-labels").checked, tw: $("#opt-tw").checked });
  if (!inst) return;
  const nDel = inst.delivery.filter(Boolean).length;
  const dem = inst.demand.reduce((a, b) => a + b, 0);
  $("#inst-info").innerHTML = `<table class="tbl">
    <tr><td>Örnek</td><td><b>${inst.name}</b> (${inst.case}.csv)</td></tr>
    <tr><td>Depo / uydu / müşteri</td><td>${inst.nd} / ${inst.ns} / ${inst.nc}</td></tr>
    <tr><td>Teslimat / toplama müşterisi</td><td>${nDel} / ${inst.nc - nDel}</td></tr>
    <tr><td>Toplam talep</td><td>${fmt(dem, 1)} kg</td></tr>
    <tr><td>Zaman pencereleri</td><td>${Math.min(...inst.windows.map((w) => w[0]))} – ${Math.max(...inst.windows.map((w) => w[1]))} dk</td></tr>
    <tr><td>HV referans noktası</td><td>(${inst.ref[0]}, ${inst.ref[1]})</td></tr>
  </table>`;
  renderMatrix();
}

function matrixData() {
  const inst = state.inst;
  const sel = $("#mat-select").value;
  const ids = inst.nodes.map((r) => r[0]);
  if (sel === "Dugumler") {
    const head = ["ID", "Tip", "x", "y", "TW başlangıç (dk)", "TW bitiş (dk)", "Talep", "Servis süresi (dk)", "Müşteri tipi"];
    return { head, rows: inst.nodes.map((r) => r.map((v) => (v === null ? "" : v))) };
  }
  const M = inst.matrices[sel];
  return { head: ["", ...ids], rows: M.map((row, i) => [ids[i], ...row.map((v) => (v === null ? "–" : v))]) };
}

function renderMatrix() {
  if (!state.inst) return;
  const { head, rows } = matrixData();
  const isM = $("#mat-select").value !== "Dugumler";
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
    return /[;"\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  };
  return "﻿" + [head, ...rows].map((r) => r.map(q).join(";")).join("\n");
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
    a.download = `${state.inst ? state.inst.name : "harita"}_${LABEL[m]}.png`;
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
    clock.textContent = `${done} / ${legs} yol parçası`;
  } else clock.textContent = "";
}

function stopAnim(m) {
  if (state.anim[m]) cancelAnimationFrame(state.anim[m].raf);
  state.anim[m] = null;
  const sec = methodSection(m);
  if (sec.dataset.built) $(".m-play", sec).textContent = "▶ Oynat";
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
    reloc: "Makaledeki DSDE: decoder planı kurar, ardından aynı rota içinde müşteri taşıyarak rötuşlar ve ilk iyileşmede durur.",
    sa: "DSDE+SA: rötuş adımını benzetimli tavlama yapar. 5 hamleden biri rastgele seçilir; daha kötü plan sıcaklığa bağlı olasılıkla kabul edilir, kısıt ihlalini artıran plan reddedilir.",
    vns: "DSDE+VNS: rötuş adımını değişken komşuluk araması yapar. Hamleler küçükten büyüğe denenir; iyileşme yoksa bir sonraki, daha büyük hamle türüne geçilir.",
  }[m];
  if (!r) {
    info.innerHTML = `<p>${desc}</p><p class="empty">${state.running[m] ? "Çalışıyor…" : "Henüz çalıştırılmadı. Soldan ▶ ile başlatın."}</p>`;
    $(".m-cards", sec).innerHTML = "";
    $(".m-pareto", sec).innerHTML = "";
    $(".m-trucks", sec).innerHTML = "";
    $(".m-drones", sec).innerHTML = "";
    Viz.empty($(".m-front", sec), "Sonuç yok");
    Viz.empty($(".m-hv", sec), "Sonuç yok");
    drawMethodMap(m);
    return;
  }
  info.innerHTML = `<p>${desc}</p>`;
  const sel = state.selected[m];
  const sol = sel !== null ? r.solutions[sel] : null;
  $(".m-cards", sec).innerHTML =
    card("HV", fmt(r.hv), "büyük = iyi") +
    card("f1 araç", sol ? fmt(sol.f1, 2) : "–", "$") +
    card("f2 yol/enerji", sol ? fmt(sol.f2, 3) : "–", "$") +
    card("Kamyon / dron", sol ? `${sol.trucks.length} / ${sol.drones.length}` : "–", "tur / sefer") +
    card("Pareto", r.solutions.length, "çözüm") +
    card("Süre", fmt(r.runtime, 1) + " s", "tarayıcıda") +
    card("Rötuş kazancı", fmt(r.ls_gain, 2) + " %", "ortalama");
  if (!r.solutions.length) {
    $(".m-pareto", sec).innerHTML = '<p class="empty">Zaman pencerelerine tam uyan çözüm bulunamadı (HV hesaplanamadı). Yazarlar da bazı koşularda bu örnekte uygun çözüm bulamamıştır.</p>';
  } else {
    let h = '<table><tr><th>#</th><th class="num">f1</th><th class="num">f2</th><th class="num">Kamyon</th><th class="num">Dron</th><th class="num">f1 + f2</th></tr>';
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
    $(".m-trucks", sec).innerHTML = "<table><tr><th>#</th><th>Rota</th></tr>" +
      t.trucks.map((x) => `<tr><td>${x.i}</td><td>${x.text}</td></tr>`).join("") + "</table>";
    $(".m-drones", sec).innerHTML = '<table><tr><th>#</th><th>Rota</th><th class="num">Müşteri</th><th class="num">Talep (kg)</th><th class="num">Enerji (Wh)</th></tr>' +
      t.drones.map((x) => `<tr><td><span style="color:${Viz.DRONE_COLORS[(x.i - 1) % Viz.DRONE_COLORS.length]}">●</span> ${x.i}</td><td>${x.text}</td><td class="num">${x.n}</td><td class="num">${fmt(x.load, 1)}</td><td class="num">${fmt(x.energy, 1)}</td></tr>`).join("") + "</table>";
  } else {
    $(".m-trucks", sec).innerHTML = "";
    $(".m-drones", sec).innerHTML = "";
  }
  const feas = r.population.filter((p) => p[2]).map((p) => [p[0], p[1]]);
  Viz.scatter($(".m-front", sec), [
    { name: "son popülasyon", pts: feas, color: "#94a3b8", hollow: true, size: 4 },
    { name: "Pareto çözümleri (arşiv)", pts: r.solutions.map((s) => [s.f1, s.f2]), color: COLOR[m], step: true },
  ], { xlabel: "f1 (araç maliyeti)", ylabel: "f2 (yol/enerji)", legend: true, highlight: sol ? [sol.f1, sol.f2] : null });
  Viz.lineChart($(".m-hv", sec), [{ name: LABEL[m], color: COLOR[m], xs: r.history.gen, ys: r.history.hv }],
    { xlabel: "nesil", ylabel: "HV" });
  const range = $(".m-range", sec);
  range.value = 1000;
  drawMethodMap(m, 1);
}

function renderCompare() {
  const have = METHODS.filter((m) => state.results[m]);
  const cards = $("#cmp-cards");
  if (!have.length) {
    cards.innerHTML = '<div class="panel empty" style="grid-column:1/-1">Karşılaştırma için soldan ▶ <b>Üç yöntemi çalıştır</b> düğmesine basın.</div>';
    $("#cmp-verdict").textContent = "";
    Viz.empty($("#cmp-front"), "Sonuç yok");
    Viz.empty($("#cmp-hv"), "Sonuç yok");
    METHODS.forEach((m) => Viz.drawMap($("#cmp-map-" + m), state.inst, null, { small: true }));
    return;
  }
  cards.innerHTML = METHODS.map((m) => {
    const r = state.results[m];
    if (!r) return `<div class="card method-card ${m}"><h5 class="c-${m}">${LABEL[m]}</h5><p class="muted">${state.running[m] ? "çalışıyor…" : "çalıştırılmadı"}</p></div>`;
    const b = state.selected[m] !== null ? r.solutions[state.selected[m]] : null;
    return `<div class="card method-card ${m}"><h5 class="c-${m}">${LABEL[m]}</h5><table>
      <tr><td>HV</td><td>${fmt(r.hv)}</td></tr>
      <tr><td>Pareto çözümü</td><td>${r.solutions.length}</td></tr>
      <tr><td>En dengeli f1 / f2</td><td>${b ? fmt(b.f1, 2) + " / " + fmt(b.f2, 3) : "–"}</td></tr>
      <tr><td>Kamyon / dron</td><td>${b ? b.trucks.length + " / " + b.drones.length : "–"}</td></tr>
      <tr><td>Rötuş kazancı</td><td>${fmt(r.ls_gain, 2)} %</td></tr>
      <tr><td>Süre</td><td>${fmt(r.runtime, 1)} s</td></tr></table></div>`;
  }).join("");
  const hvs = have.map((m) => [m, state.results[m].hv]).filter(([, h]) => h !== null && isFinite(h));
  let v = "";
  if (hvs.length) {
    const best = Math.max(...hvs.map((x) => x[1]));
    const winners = hvs.filter((x) => Math.abs(x[1] - best) < 1e-4).map((x) => LABEL[x[0]]);
    v = winners.length === hvs.length && hvs.length > 1
      ? `Bu koşuda yöntemler aynı HV'ye ulaştı (${fmt(best)}). Fark daha büyük örneklerde ve çok koşulu deneyde ortaya çıkar.`
      : `Bu koşuda en yüksek HV: <b>${winners.join(", ")}</b> (${fmt(best)}).`;
    v += " Tek koşu rastgeleliğe bağlıdır; makaledeki gibi kesin sonuç için 8 koşunun ortalaması gerekir (Deney sonuçları sekmesi).";
  } else v = "Hiçbir yöntem bu koşuda zaman pencerelerine tam uyan çözüm bulamadı.";
  $("#cmp-verdict").innerHTML = v;
  Viz.scatter($("#cmp-front"), have.map((m) => ({ name: LABEL[m], color: COLOR[m], step: true, pts: state.results[m].solutions.map((s) => [s.f1, s.f2]) })),
    { xlabel: "f1 (araç maliyeti)", ylabel: "f2 (yol/enerji)", legend: true });
  Viz.lineChart($("#cmp-hv"), have.map((m) => ({ name: LABEL[m], color: COLOR[m], xs: state.results[m].history.gen, ys: state.results[m].history.hv })),
    { xlabel: "nesil", ylabel: "HV" });
  METHODS.forEach((m) => {
    const r = state.results[m];
    const sol = r && state.selected[m] !== null ? r.solutions[state.selected[m]] : null;
    Viz.drawMap($("#cmp-map-" + m), state.inst, sol, { small: true });
  });
}

async function loadBench() {
  try {
    const r = await fetch("web/data/deney.json", { cache: "no-store" });
    if (!r.ok) throw new Error();
    state.bench = await r.json();
  } catch {
    state.bench = null;
  }
  renderBench();
}

function renderBench() {
  const B = state.bench;
  if (!B) {
    $("#bench-note").textContent = "Önceden hesaplanmış sonuç bulunamadı (web/data/deney.json). Oluşturmak için: python run_dsde.py, ardından python web/deney_verisi.py results";
    Viz.empty($("#bench-chart"), "Veri yok");
    $("#bench-table").innerHTML = "";
    return;
  }
  const methods = B.methods;
  $("#bench-note").innerHTML = `${B.note} Bilgisayarda (Python) çalıştırıldı; süreler bilgisayardaki sürelerdir.`;
  const names = B.instances;
  const get = (n, m) => B.rows.find((r) => r.instance === n && r.method === m);
  const series = methods.map((m) => ({ name: m, color: COLOR[{ "DSDE": "reloc", "DSDE+SA": "sa", "DSDE+VNS": "vns" }[m]] || "#64748b",
    values: names.map((n) => (get(n, m) ? get(n, m).hv_mean : null)), err: names.map((n) => (get(n, m) ? get(n, m).hv_std : 0)) }));
  series.push({ name: "Yazarlar (repo)", color: COLOR.repo, values: names.map((n) => (get(n, methods[0]) ? get(n, methods[0]).repo_hv_mean : null)),
    err: names.map((n) => (get(n, methods[0]) ? get(n, methods[0]).repo_hv_std : 0)) });
  Viz.barChart($("#bench-chart"), names, series, { ylabel: "HV (ortalama ± std)" });
  let h = "<table><tr><th>Örnek</th>" + methods.map((m) => `<th class="num">${m} HV</th>`).join("") + '<th class="num">Yazarlar HV</th>' +
    methods.map((m) => `<th class="num">${m} süre (s)</th>`).join("") +
    methods.slice(1).map((m) => `<th class="num">${m} vs DSDE</th>`).join("") + "<th>En iyi</th></tr>";
  const csvRows = [];
  for (const n of names) {
    const rows = methods.map((m) => get(n, m));
    const hv = rows.map((r) => (r && r.hv_mean !== null ? r.hv_mean : null));
    const fin = hv.filter((x) => x !== null);
    const best = fin.length ? Math.max(...fin) : null;
    const nb = best === null ? 0 : hv.filter((x) => x !== null && Math.abs(x - best) < 1e-4).length;
    const bestName = best === null ? "uygun çözüm yok" : nb > 1 ? "eşit" : methods[hv.indexOf(best)];
    const runs = rows[0] ? rows[0].runs : "";
    h += `<tr><td>${n}</td>` + hv.map((x) => `<td class="num ${best !== null && nb === 1 && x === best ? "best" : ""}">${x === null ? "–" : fmt(x)}${runs > 1 && x !== null ? ` <span class="muted">± ${fmt(rows[hv.indexOf(x)].hv_std, 4)}</span>` : ""}</td>`).join("") +
      `<td class="num">${rows[0] ? fmt(rows[0].repo_hv_mean) : "–"}</td>` +
      rows.map((r) => `<td class="num">${r ? fmt(r.time_mean_s, 1) : "–"}</td>`).join("") +
      rows.slice(1).map((r) => `<td class="num">${r && r.test_vs_dsde ? r.test_vs_dsde : "–"}</td>`).join("") +
      `<td>${bestName}</td></tr>`;
    csvRows.push([n, ...hv.map((x) => (x === null ? "" : x)), rows[0] ? rows[0].repo_hv_mean : "", ...rows.map((r) => (r ? r.time_mean_s : "")), bestName]);
  }
  $("#bench-table").innerHTML = h + "</table>";
  state.benchCSV = toCSV(["Örnek", ...methods.map((m) => m + " HV"), "Yazarlar HV", ...methods.map((m) => m + " süre (s)"), "En iyi"], csvRows);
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
  sel.innerHTML = INSTANCES.map(([n, d, s, c]) => `<option value="${n}">${n} — ${d} depo, ${s} uydu, ${c} müşteri</option>`).join("");
  const hint = () => { $("#inst-hint").textContent = HINT[INSTANCES.find((x) => x[0] === sel.value)[3]]; };
  hint();
  sel.addEventListener("change", () => { hint(); loadInstance(sel.value).catch((e) => setStatus(e.message, "err")); });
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
  $("#btn-bench-csv").addEventListener("click", () => { if (state.benchCSV) download("deney_sonuclari.csv", state.benchCSV, "text/csv"); });
  window.addEventListener("resize", () => {
    clearTimeout(state.rz);
    state.rz = setTimeout(() => switchTab($(".tabs button.active").dataset.tab), 150);
  });
  METHODS.forEach((m) => { ensureMethodDom(m); renderMethod(m); });
  renderCompare();
  Viz.drawMap($("#map-problem"), null, null);
  updateRunButtons();
  if (location.protocol === "file:") {
    setStatus("Bu sayfa doğrudan dosyadan açıldı; tarayıcı Python'u yükleyemez. Proje klasöründe 'python arayuz.py' çalıştırın.", "err");
    return;
  }
  METHODS.forEach(makeWorker);
  loadBench();
  setStatus("Python ortamı yükleniyor (ilk açılışta birkaç saniye)…", "busy");
  loadInstance(sel.value).catch((e) => setStatus("Yüklenemedi: " + e.message, "err"));
}

document.addEventListener("DOMContentLoaded", init);
