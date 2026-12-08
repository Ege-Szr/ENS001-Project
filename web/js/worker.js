const ROOT = new URL("../../", self.location.href).href;
const PY_FILES = ["__init__.py", "algorithm.py", "decoder.py", "evaluation.py", "instance.py", "local_search.py",
  "matrices.py", "metrics.py", "ndsort.py", "problem.py", "selection.py", "webapi.py"];
let pyReady = null;

async function boot() {
  importScripts(ROOT + "web/pyodide/pyodide.js");
  const py = await loadPyodide({ indexURL: ROOT + "web/pyodide/" });
  await py.loadPackage(ROOT + "web/pyodide/numpy-2.0.2-cp312-cp312-pyodide_2024_0_wasm32.whl");
  py.FS.mkdirTree("/app/dsde");
  for (const f of PY_FILES) {
    const r = await fetch(ROOT + "dsde/" + f, { cache: "no-store" });
    if (!r.ok) throw new Error("could not read dsde/" + f);
    py.FS.writeFile("/app/dsde/" + f, await r.text());
  }
  py.runPython("import sys\nsys.path.insert(0, '/app')\nfrom dsde.webapi import run_json, instance_json");
  return py;
}

async function ensureCsv(py, name) {
  const [cat, ds, n] = name.split("_");
  const c = `${cat}-${ds[0]},${ds[1]},${n}`;
  const path = `/app/data/${cat}/${c}.csv`;
  if (py.FS.analyzePath(path).exists) return;
  const r = await fetch(ROOT + `data/${cat}/` + encodeURIComponent(c) + ".csv");
  if (!r.ok) throw new Error("could not read " + c + ".csv");
  py.FS.mkdirTree(`/app/data/${cat}`);
  py.FS.writeFile(path, await r.text());
}

self.onmessage = async (ev) => {
  const msg = ev.data;
  try {
    if (!pyReady) pyReady = boot();
    const py = await pyReady;
    if (msg.type === "init") {
      self.postMessage({ type: "ready", id: msg.id });
    } else if (msg.type === "instance") {
      await ensureCsv(py, msg.name);
      const fn = py.globals.get("instance_json");
      const out = fn(msg.name);
      fn.destroy();
      self.postMessage({ type: "instance", id: msg.id, data: JSON.parse(out) });
    } else if (msg.type === "run") {
      await ensureCsv(py, msg.params.name);
      const fn = py.globals.get("run_json");
      let last = 0;
      const progress = (fe, mx, hv) => {
        const now = Date.now();
        if (now - last > 150 || fe >= mx) {
          last = now;
          self.postMessage({ type: "progress", id: msg.id, fe, maxFE: mx, hv });
        }
      };
      const p = msg.params;
      const out = fn.callKwargs(p.name, { method: p.method, N: p.N, maxFE: p.maxFE, seed: p.seed,
        de_params: p.de_params, theta: p.theta, progress });
      fn.destroy();
      self.postMessage({ type: "result", id: msg.id, data: JSON.parse(out) });
    }
  } catch (e) {
    self.postMessage({ type: "error", id: msg.id, error: String(e && e.message ? e.message : e) });
  }
};
