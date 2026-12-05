from __future__ import annotations
import argparse
import csv
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
from dsde.algorithm import DSDEConfig, run_dsde
from dsde.evaluation import EvalConfig
from dsde.instance import problem_names
from dsde.problem import Ca1Problem

REPO_HV = {
    "Ca1_23_15": (0.1358, 0.0002, 0, 38.2), "Ca1_35_15": (0.0728, 0.0001, 0, 29.4),
    "Ca1_64_15": (0.1374, 0.0015, 0, 36.9), "Ca1_23_30": (0.2420, 0.0144, 0, 113.9),
    "Ca1_35_30": (0.1850, 0.0153, 0, 96.5), "Ca1_64_30": (0.2161, 0.0094, 0, 131.5),
    "Ca1_23_50": (0.1525, 0.0093, 0, 240.6), "Ca1_35_50": (0.2055, 0.0105, 0, 261.5),
    "Ca1_64_50": (0.1581, 0.0318, 1, 298.0), "Ca1_23_100": (0.0357, 0.0095, 4, 1222.8),
    "Ca1_35_100": (0.2584, 0.0148, 0, 1040.9), "Ca1_64_100": (0.0977, 0.0082, 0, 1481.2),
}


def _to_py(o):
    if isinstance(o, dict):
        return {k: _to_py(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_to_py(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    return o


def human_routes(inst, r):
    nd, ns = inst.num_dep, inst.num_sat
    trucks, cur = [], None
    for n in r["seq_sat"]:
        if n < nd:
            cur = [f"D{n + 1}"]
            trucks.append(cur)
        else:
            cur.append(f"S{n - nd + 1}")
    trucks = [" -> ".join(t + [t[0]]) for t in trucks]
    route2 = r["route2"]
    pos = [i for i, n in enumerate(route2) if n < ns] + [len(route2)]
    drones = []
    for k in range(len(pos) - 1):
        seg = route2[pos[k]:pos[k + 1]]
        txt = [f"S{seg[0] + 1}"] + [f"C{n - ns + 1}" for n in seg[1:]] + [f"S{r['end_sat'][k] + 1}"]
        drones.append(" -> ".join(txt))
    return {"trucks": trucks, "drones": drones}


def one_run(job):
    name, run, args = job
    seed = args.seed + 1000 * run
    rng = np.random.default_rng(seed)
    ecfg = EvalConfig(theta=args.theta, repo_compat_truck_time=not args.fix_truck_time)
    prob = Ca1Problem(name, maxFE=args.maxFE, rng=rng, eval_cfg=ecfg)
    res = run_dsde(prob, DSDEConfig(N=args.N, maxFE=args.maxFE, de_params=args.de_params,
                                    verbose=args.verbose), rng)
    arch = res.archive
    order = np.lexsort((arch.tobjs[:, 1], arch.tobjs[:, 0])) if len(arch) else []
    sols, seen = [], set()
    for i in order:
        key = tuple(np.round(arch.tobjs[i], 6))
        if key in seen:
            continue
        seen.add(key)
        sols.append({"f1": float(arch.tobjs[i, 0]), "f2": float(arch.tobjs[i, 1]),
                     "routes_0based": _to_py(arch.routes[i]),
                     "routes": human_routes(prob.inst, arch.routes[i])})
    out = {"instance": name, "run": run, "seed": seed, "hv_population": res.hv_population,
           "hv_archive": res.hv_archive, "runtime_s": res.runtime,
           "nondominated": sols, "history": _to_py(res.history)}
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, f"{name}_run{run}.json"), "w") as fh:
        json.dump(_to_py(out), fh, indent=1, allow_nan=False)
    if args.plot and sols:
        from dsde.plotting import plot_convergence, plot_front, plot_solution
        best = min(sols, key=lambda s: s["f1"] + s["f2"])
        plot_solution(prob.inst, best["routes_0based"], (best["f1"], best["f2"]),
                      os.path.join(args.out, f"{name}_run{run}_routes.png"), f"DSDE on {name}")
        plot_front([[s["f1"], s["f2"]] for s in sols],
                   os.path.join(args.out, f"{name}_run{run}_front.png"), f"Non-dominated set, {name}")
        plot_convergence(res.history, os.path.join(args.out, f"{name}_run{run}_hv.png"), name)
    print(f"{name:11s} run {run}: HV {res.hv_population:.4f} (archive {res.hv_archive:.4f})  "
          f"ND {[(round(s['f1'], 2), round(s['f2'], 3)) for s in sols]}  {res.runtime:.1f}s",
          flush=True)
    return out


EXCEL_HEADERS = {
    "instance": "Örnek", "customers": "Müşteri", "depots": "Depo", "satellites": "Uydu",
    "runs": "Koşu", "hv_mean": "HV ort.", "hv_std": "HV std", "hv_best": "HV en iyi",
    "runs_without_feasible": "Uygun çözümsüz koşu", "best_f1": "En iyi f1", "best_f2": "En iyi f2",
    "trucks": "Kamyon", "drones": "Dron", "pareto_solutions": "Pareto çözümleri (f1, f2)",
    "time_mean_s": "Süre ort. (s)", "repo_hv_mean": "Yazarlar HV ort.", "repo_hv_std": "Yazarlar HV std",
    "hv_diff_pct": "HV farkı (%)", "repo_time_s": "Yazarlar süre (s)",
}


def write_excel(rows, path):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("summary.xlsx için: pip install openpyxl")
        return
    wb = Workbook()
    ws = wb.active
    ws.title = "Özet"
    keys = list(rows[0])
    ws.append([EXCEL_HEADERS.get(k, k) for k in keys])
    for r in rows:
        ws.append([None if isinstance(r[k], float) and not np.isfinite(r[k]) else
                   (round(float(r[k]), 4) if isinstance(r[k], (float, np.floating)) else r[k]) for k in keys])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3B73")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, k in enumerate(keys, 1):
        width = max(len(str(ws.cell(row=j, column=i).value or "")) for j in range(1, ws.max_row + 1))
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 45)
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "B2"
    wb.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-i", "--instances", nargs="+", default=["all"],
                    help=f"instance names or 'all' ({', '.join(problem_names())})")
    ap.add_argument("-r", "--runs", type=int, default=1, help="independent runs per instance (paper: 8)")
    ap.add_argument("-w", "--workers", type=int, default=os.cpu_count() or 1, help="parallel processes")
    ap.add_argument("--N", type=int, default=20, help="population size")
    ap.add_argument("--maxFE", type=int, default=2000, help="function evaluations")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--de-params", choices=["repo", "paper"], default="repo")
    ap.add_argument("--theta", type=float, default=0.0, help="parcel preparation time [min]")
    ap.add_argument("--fix-truck-time", action="store_true",
                    help="use corrected truck arrival times instead of the repo behaviour")
    ap.add_argument("--plot", action="store_true", default=True)
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("-o", "--out", default="results")
    args = ap.parse_args()

    names = problem_names() if args.instances == ["all"] else args.instances
    jobs = [(n, r, args) for n in names for r in range(1, args.runs + 1)]
    jobs.sort(key=lambda j: -int(j[0].split("_")[2]))
    print(f"{len(names)} örnek x {args.runs} koşu = {len(jobs)} koşu, {args.workers} paralel iş", flush=True)
    t_start = time.time()
    outs = []

    def done(o):
        outs.append(o)
        print(f"[{len(outs)}/{len(jobs)}] {o['instance']} koşu {o['run']} bitti  "
              f"HV={o['hv_population']:.4f}  ({(time.time() - t_start) / 60:.1f} dk)", flush=True)

    if args.workers > 1:
        with ProcessPoolExecutor(args.workers) as ex:
            for f in as_completed([ex.submit(one_run, j) for j in jobs]):
                done(f.result())
    else:
        for j in jobs:
            done(one_run(j))

    rows = []
    for n in names:
        o = [x for x in outs if x["instance"] == n]
        hv = np.array([x["hv_population"] for x in o], dtype=float)
        ref = REPO_HV.get(n, (np.nan,) * 4)
        _, ds, nc = n.split("_")
        sols = [s for x in o for s in x["nondominated"]]
        best = min(sols, key=lambda s: s["f1"] + s["f2"]) if sols else None
        pareto = sorted({(round(s["f1"], 2), round(s["f2"], 3)) for s in sols
                         if not any(t["f1"] <= s["f1"] and t["f2"] <= s["f2"]
                                    and (t["f1"] < s["f1"] or t["f2"] < s["f2"]) for t in sols)})
        hv_mean = np.nanmean(hv) if np.isfinite(hv).any() else np.nan
        rows.append({"instance": n, "customers": int(nc), "depots": int(ds[0]), "satellites": int(ds[1]),
                     "runs": len(o),
                     "hv_mean": hv_mean,
                     "hv_std": np.nanstd(hv) if np.isfinite(hv).any() else np.nan,
                     "hv_best": np.nanmax(hv) if np.isfinite(hv).any() else np.nan,
                     "runs_without_feasible": int(np.isnan(hv).sum()),
                     "best_f1": best["f1"] if best else np.nan,
                     "best_f2": best["f2"] if best else np.nan,
                     "trucks": len(best["routes"]["trucks"]) if best else "",
                     "drones": len(best["routes"]["drones"]) if best else "",
                     "pareto_solutions": " ; ".join(f"({a}, {b})" for a, b in pareto),
                     "time_mean_s": np.mean([x["runtime_s"] for x in o]),
                     "repo_hv_mean": ref[0], "repo_hv_std": ref[1],
                     "hv_diff_pct": (hv_mean - ref[0]) / ref[0] * 100 if np.isfinite(hv_mean) and ref[0] else np.nan,
                     "repo_time_s": ref[3]})
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})
    write_excel(rows, os.path.join(args.out, "summary.xlsx"))
    if args.plot:
        from dsde.plotting import plot_hv_comparison
        plot_hv_comparison(rows, os.path.join(args.out, "hv_comparison.png"))
    print("\ninstance     runs  HV mean (std)      repo HV mean (std)   best (f1, f2)      trucks drones  time[s]")
    for r in rows:
        print(f"{r['instance']:11s} {r['runs']:4d}  {r['hv_mean']:.4f} ({r['hv_std']:.4f})    "
              f"{r['repo_hv_mean']:.4f} ({r['repo_hv_std']:.4f})      "
              f"({r['best_f1']:.2f}, {r['best_f2']:.3f})   {r['trucks']!s:>6} {r['drones']!s:>6}  {r['time_mean_s']:.1f}")

if __name__ == "__main__":
    main()
