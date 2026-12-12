from __future__ import annotations
import argparse
import csv
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
from dsde.algorithm import DSDEConfig, run_dsde
from dsde.evaluation import EvalConfig
from dsde.instance import CATEGORIES, DATA_ROOT, category_of, load_instance, problem_names
from dsde.matrices import write_matrices
from dsde.problem import DSDEProblem

def _load_repo_hv():
    path = os.path.join(DATA_ROOT, "authors_hv.csv")
    out = {}
    if os.path.exists(path):
        with open(path, newline="") as fh:
            for r in csv.DictReader(fh):
                n, miss = int(r["runs"]), int(r["runs_without_feasible"])
                m, sd, k = float(r["hv_mean"]), float(r["hv_std"]), int(r["runs"]) - int(r["runs_without_feasible"])
                mean0 = m * k / n if k else 0.0
                std0 = math.sqrt(max((sd * sd + m * m) * k / n - mean0 * mean0, 0.0)) if k else 0.0
                out[r["instance"]] = (mean0, std0, miss, float(r["time_s"]))
    return out


REPO_HV = _load_repo_hv()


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


METHOD_LABEL = {"reloc": "DSDE", "sa": "DSDE+SA", "vns": "DSDE+VNS"}


def run_cost(o):
    c = [s["f1"] + s["f2"] for s in o["nondominated"]]
    return min(c) if c else np.nan


def load_runs(out_dir, names, methods):
    outs = []
    if not os.path.isdir(out_dir):
        return outs
    want = {(n, METHOD_LABEL[m].replace("+", "_")): (n, m) for n in names for m in methods}
    for f in sorted(os.listdir(out_dir)):
        if not f.endswith(".json") or "_run" not in f:
            continue
        stem = f[:-5]
        head, run = stem.rsplit("_run", 1)
        key = next((k for k in want if head == f"{k[0]}_{k[1]}"), None)
        if key is None or not run.isdigit():
            continue
        with open(os.path.join(out_dir, f)) as fh:
            o = json.load(fh)
        for x in ("hv_population", "hv_archive"):
            o[x] = np.nan if o.get(x) is None else o[x]
        outs.append(o)
    return outs


def one_run(job):
    name, run, method, args = job
    seed = args.seed + 1000 * run
    rng = np.random.default_rng(seed)
    ecfg = EvalConfig(theta=args.theta, repo_compat_truck_time=not args.fix_truck_time)
    prob = DSDEProblem(name, maxFE=args.maxFE, rng=rng, eval_cfg=ecfg, ls_method=method, ls_seed=seed + 7)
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
    tag = f"{name}_{METHOD_LABEL[method].replace('+', '_')}_run{run}"
    out = {"instance": name, "method": method, "run": run, "seed": seed,
           "ls_gain_pct": float(np.mean(prob.decoder.ls_gain)) if prob.decoder.ls_gain else 0.0,
           "hv_population": res.hv_population,
           "hv_archive": res.hv_archive, "runtime_s": res.runtime,
           "nondominated": sols, "history": _to_py(res.history)}
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, f"{tag}.json"), "w") as fh:
        json.dump(_to_py(out), fh, indent=1, allow_nan=False)
    if args.plot and sols:
        from dsde.plotting import plot_convergence, plot_front, plot_solution
        best = min(sols, key=lambda s: s["f1"] + s["f2"])
        plot_solution(prob.inst, best["routes_0based"], (best["f1"], best["f2"]),
                      os.path.join(args.out, f"{tag}_routes.png"), f"{METHOD_LABEL[method]} - {name}")
        plot_front([[s["f1"], s["f2"]] for s in sols],
                   os.path.join(args.out, f"{tag}_front.png"), f"Pareto solutions, {METHOD_LABEL[method]} - {name}")
        plot_convergence(res.history, os.path.join(args.out, f"{tag}_hv.png"), f"{METHOD_LABEL[method]} - {name}")
    print(f"{name:11s} {METHOD_LABEL[method]:9s} run {run}: HV {res.hv_population:.4f} (archive {res.hv_archive:.4f})  "
          f"ND {[(round(s['f1'], 2), round(s['f2'], 3)) for s in sols]}  {res.runtime:.1f}s",
          flush=True)
    return out


EXCEL_HEADERS = {
    "instance": "Instance", "customers": "Customers", "depots": "Depots", "satellites": "Satellites",
    "runs": "Runs", "hv_mean": "HV mean (no feasible = 0)", "hv_std": "HV std", "hv_best": "HV best",
    "feasible_rate": "Feasible rate", "f1_mean": "Avg f1 fixed cost ($, mean over Pareto set)", "f2_mean": "Avg f2 operating cost ($, mean over Pareto set)",
    "f1_min": "Best f1 fixed cost ($)", "f2_min": "Best f2 operating cost ($)",
    "runs_without_feasible": "Runs without feasible solution", "best_f1": "f1 of cheapest solution ($)", "best_f2": "f2 of cheapest solution ($)",
    "trucks": "Trucks", "drones": "Drones", "pareto_solutions": "Pareto solutions (f1, f2)",
    "time_mean_s": "Mean time (s)", "repo_hv_mean": "Authors HV mean (no feasible = 0)", "repo_hv_std": "Authors HV std",
    "hv_diff_pct": "HV difference (%)", "repo_time_s": "Authors time (s)", "method": "Method",
    "ls_gain_pct": "Local search gain (%)",
    "cost_mean": "Total cost mean ($, secondary)", "cost_std": "Total cost std ($)", "cost_best": "Total cost best ($)",
}


def _style_header(ws, Alignment, Font, PatternFill, get_column_letter):
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3B73")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i in range(1, ws.max_column + 1):
        width = max(len(str(ws.cell(row=j, column=i).value or "")) for j in range(1, ws.max_row + 1))
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 45)
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "B2"


def _cell(v):
    if isinstance(v, (float, np.floating)):
        return round(float(v), 4) if np.isfinite(v) else None
    return v


def write_excel(rows, path, names=None, methods=None):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("summary.xlsx needs: pip install openpyxl")
        return
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    keys = list(rows[0])
    ws.append([EXCEL_HEADERS.get(k, k) for k in keys])
    for r in rows:
        ws.append([_cell(r[k]) for k in keys])
    _style_header(ws, Alignment, Font, PatternFill, get_column_letter)
    if names and methods and len(methods) > 1:
        ws2 = wb.create_sheet("Comparison")
        labels = [METHOD_LABEL[m] for m in methods]
        ws2.append(["Instance"] + [f"{l} HV" for l in labels] + ["Authors HV"]
                   + [f"{l} feasible rate" for l in labels] + [f"{l} avg f1 ($)" for l in labels]
                   + [f"{l} avg f2 ($)" for l in labels] + [f"{l} best f1 ($)" for l in labels]
                   + [f"{l} best f2 ($)" for l in labels] + [f"{l} total cost ($, secondary)" for l in labels]
                   + [f"{l} time (s)" for l in labels] + ["Highest HV"])
        green = PatternFill("solid", fgColor="C6EFCE")
        for n in names:
            rr = {r["method"]: r for r in rows if r["instance"] == n}
            hvs = [rr[l]["hv_mean"] for l in labels]
            top = max(hvs)
            win = [i for i, h in enumerate(hvs) if abs(h - top) < 1e-6]
            best = "no feasible solution" if top <= 0 else ("tie" if len(win) > 1 else labels[win[0]])
            ws2.append([n] + [_cell(h) for h in hvs] + [_cell(rr[labels[0]]["repo_hv_mean"])]
                       + [_cell(rr[l]["feasible_rate"]) for l in labels] + [_cell(rr[l]["f1_mean"]) for l in labels]
                       + [_cell(rr[l]["f2_mean"]) for l in labels] + [_cell(rr[l]["f1_min"]) for l in labels]
                       + [_cell(rr[l]["f2_min"]) for l in labels] + [_cell(rr[l]["cost_mean"]) for l in labels]
                       + [_cell(rr[l]["time_mean_s"]) for l in labels] + [best])
            if top > 0 and len(win) == 1:
                ws2.cell(row=ws2.max_row, column=2 + win[0]).fill = green
        _style_header(ws2, Alignment, Font, PatternFill, get_column_letter)
        try:
            from dsde.stats import hv_tests
            tests = hv_tests(rows)
        except ImportError:
            tests = []
        if tests:
            ws3 = wb.create_sheet("HV test")
            ws3.append(["Scope", "Method", "vs", "Instances", "Better", "Worse", "Tie", "p-value", "Result (+ / - / =)"])
            for t in tests:
                ws3.append([t["scope"], t["method"], t["vs"], t["instances"], t["better"], t["worse"], t["tie"],
                            round(t["p_value"], 4), t["result"]])
            _style_header(ws3, Alignment, Font, PatternFill, get_column_letter)
    wb.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-i", "--instances", nargs="+", default=["all"],
                    help=f"'all' (240 instances), a set ({', '.join(CATEGORIES)}) or instance names like Ca2_35_50")
    ap.add_argument("-r", "--runs", type=int, default=2, help="independent runs per instance (paper: 8)")
    ap.add_argument("--start-run", type=int, default=1, help="number of the first run, e.g. 2 to add a second run")
    ap.add_argument("--resume", action="store_true", help="skip runs whose result file already exists")
    ap.add_argument("--summary-only", action="store_true", help="only rebuild the summary from the run files in --out")
    ap.add_argument("-w", "--workers", type=int, default=os.cpu_count() or 1, help="parallel processes")
    ap.add_argument("--N", type=int, default=20, help="population size")
    ap.add_argument("--maxFE", type=int, default=2000, help="function evaluations")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--de-params", choices=["repo", "paper"], default="repo")
    ap.add_argument("--theta", type=float, default=0.0, help="parcel preparation time [min]")
    ap.add_argument("--fix-truck-time", action="store_true",
                    help="use corrected truck arrival times instead of the repo behaviour")
    ap.add_argument("--ls", choices=["reloc", "sa", "vns", "all"], default="all",
                    help="local search: reloc (original DSDE), sa, vns or all (the three)")
    ap.add_argument("--plot", action="store_true", default=True)
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("-o", "--out", default="results")
    args = ap.parse_args()

    names = []
    for x in args.instances:
        if x == "all":
            names += problem_names()
        elif x in CATEGORIES:
            names += problem_names([x])
        elif x in problem_names():
            names.append(x)
        else:
            ap.error(f"unknown instance or set: {x}")
    names = list(dict.fromkeys(names))
    methods = ["reloc", "sa", "vns"] if args.ls == "all" else [args.ls]
    os.makedirs(os.path.join(args.out, "matrices"), exist_ok=True)
    for n in [] if args.summary_only else names:
        write_matrices(load_instance(n), os.path.join(args.out, "matrices", f"{n}_matrices.xlsx"))
    runs = range(args.start_run, args.start_run + args.runs)
    jobs = [] if args.summary_only else [(n, r, m, args) for n in names for m in methods for r in runs]
    if args.resume:
        jobs = [j for j in jobs if not os.path.exists(os.path.join(
            args.out, f"{j[0]}_{METHOD_LABEL[j[2]].replace('+', '_')}_run{j[1]}.json"))]
    jobs.sort(key=lambda j: -int(j[0].split("_")[2]))
    print(f"{len(names)} instances x {len(methods)} methods, runs {runs.start}-{runs.stop - 1}: {len(jobs)} runs to do, "
          f"{args.workers} parallel workers", flush=True)
    t_start = time.time()
    outs = []

    def done(o):
        outs.append(o)
        print(f"[{len(outs)}/{len(jobs)}] {o['instance']} {METHOD_LABEL[o['method']]} run {o['run']} done  "
              f"HV={o['hv_population']:.4f}  ({(time.time() - t_start) / 60:.1f} min)", flush=True)

    if args.workers > 1:
        with ProcessPoolExecutor(args.workers) as ex:
            for f in as_completed([ex.submit(one_run, j) for j in jobs]):
                done(f.result())
    else:
        for j in jobs:
            done(one_run(j))

    outs = load_runs(args.out, names, methods)
    if not outs:
        print("no run files found in", args.out)
        return
    rows = []
    for n, m in [(n, m) for n in names for m in methods]:
        o = sorted([x for x in outs if x["instance"] == n and x["method"] == m], key=lambda x: x["run"])
        if not o:
            continue
        hv_raw = np.array([x["hv_population"] for x in o], dtype=float)
        feasible = np.isfinite(hv_raw)
        hv = np.where(feasible, hv_raw, 0.0)
        cost = np.array([run_cost(x) for x in o], dtype=float)
        f1 = np.array([np.mean([s["f1"] for s in x["nondominated"]]) if x["nondominated"] else np.nan for x in o])
        f2 = np.array([np.mean([s["f2"] for s in x["nondominated"]]) if x["nondominated"] else np.nan for x in o])
        f1b = np.array([min(s["f1"] for s in x["nondominated"]) if x["nondominated"] else np.nan for x in o])
        f2b = np.array([min(s["f2"] for s in x["nondominated"]) if x["nondominated"] else np.nan for x in o])
        ref = REPO_HV.get(n, (np.nan,) * 4)
        _, ds, nc = n.split("_")
        sols = [s for x in o for s in x["nondominated"]]
        best = min(sols, key=lambda s: s["f1"] + s["f2"]) if sols else None
        pareto = sorted({(round(s["f1"], 2), round(s["f2"], 3)) for s in sols
                         if not any(t["f1"] <= s["f1"] and t["f2"] <= s["f2"]
                                    and (t["f1"] < s["f1"] or t["f2"] < s["f2"]) for t in sols)})
        hv_mean = float(np.mean(hv))
        rows.append({"instance": n, "method": METHOD_LABEL[m],
                     "customers": int(nc), "depots": int(ds[0]), "satellites": int(ds[1]),
                     "runs": len(o),
                     "hv_mean": hv_mean,
                     "hv_std": float(np.std(hv)),
                     "hv_best": float(np.max(hv)),
                     "feasible_rate": float(feasible.mean()),
                     "runs_without_feasible": int((~feasible).sum()),
                     "f1_mean": np.nanmean(f1) if np.isfinite(f1).any() else np.nan,
                     "f2_mean": np.nanmean(f2) if np.isfinite(f2).any() else np.nan,
                     "f1_min": np.nanmean(f1b) if np.isfinite(f1b).any() else np.nan,
                     "f2_min": np.nanmean(f2b) if np.isfinite(f2b).any() else np.nan,
                     "cost_mean": np.nanmean(cost) if np.isfinite(cost).any() else np.nan,
                     "cost_std": np.nanstd(cost) if np.isfinite(cost).any() else np.nan,
                     "cost_best": np.nanmin(cost) if np.isfinite(cost).any() else np.nan,
                     "best_f1": best["f1"] if best else np.nan,
                     "best_f2": best["f2"] if best else np.nan,
                     "trucks": len(best["routes"]["trucks"]) if best else "",
                     "drones": len(best["routes"]["drones"]) if best else "",
                     "pareto_solutions": " ; ".join(f"({a}, {b})" for a, b in pareto),
                     "time_mean_s": np.mean([x["runtime_s"] for x in o]),
                     "ls_gain_pct": np.mean([x["ls_gain_pct"] for x in o]),
                     "repo_hv_mean": ref[0], "repo_hv_std": ref[1],
                     "hv_diff_pct": (hv_mean - ref[0]) / ref[0] * 100 if np.isfinite(ref[0]) and ref[0] else np.nan,
                     "repo_time_s": ref[3]})
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})
    names = list(dict.fromkeys(r["instance"] for r in rows))
    methods = [m for m in methods if any(r["method"] == METHOD_LABEL[m] for r in rows)]
    write_excel(rows, os.path.join(args.out, "summary.xlsx"), names, methods)
    if args.plot:
        from dsde.plotting import plot_cost_comparison, plot_hv_comparison
        for cat in dict.fromkeys(category_of(n) for n in names):
            plot_cost_comparison([r for r in rows if category_of(r["instance"]) == cat],
                                 os.path.join(args.out, f"cost_comparison_{cat}.png"),
                                 f"Total cost comparison on the {cat} instances")
            plot_hv_comparison([r for r in rows if category_of(r["instance"]) == cat],
                               os.path.join(args.out, f"hv_comparison_{cat}.png"), f"HV comparison on the {cat} instances")
    print("\ninstance    method     runs  HV mean (std)      feasible  total cost   best (f1, f2)      trucks drones  time[s]")
    for r in rows:
        print(f"{r['instance']:11s} {r['method']:9s} {r['runs']:4d}  {r['hv_mean']:.4f} ({r['hv_std']:.4f})    "
              f"{r['feasible_rate']:.2f}      {r['cost_mean']:.3f}    "
              f"({r['best_f1']:.2f}, {r['best_f2']:.3f})   {r['trucks']!s:>6} {r['drones']!s:>6}  {r['time_mean_s']:.1f}")

if __name__ == "__main__":
    main()
