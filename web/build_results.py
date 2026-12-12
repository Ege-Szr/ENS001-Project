import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from dsde.instance import problem_names
from dsde.stats import hv_tests
NUM = ["customers", "depots", "satellites", "runs", "hv_mean", "hv_std", "hv_best", "runs_without_feasible",
       "feasible_rate", "f1_mean", "f2_mean", "f1_min", "f2_min", "cost_mean", "cost_std", "cost_best", "best_f1", "best_f2", "trucks", "drones", "time_mean_s", "repo_hv_mean", "repo_hv_std", "hv_diff_pct",
       "repo_time_s", "ls_gain_pct"]


def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def main():
    args = sys.argv[1:]
    append = "--append" in args
    srcs = [a for a in args if a != "--append"] or [os.path.join(ROOT, "results")]
    files = []
    for src in srcs:
        if os.path.isfile(os.path.join(src, "summary.csv")):
            files.append(os.path.join(src, "summary.csv"))
        elif os.path.isdir(src):
            files += sorted(os.path.join(src, d, "summary.csv") for d in os.listdir(src)
                            if os.path.isfile(os.path.join(src, d, "summary.csv")))
    if not files:
        sys.exit("no summary.csv found in " + ", ".join(srcs))
    rows = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            rows += list(csv.DictReader(fh))
    dst = os.path.join(ROOT, "web", "data", "results.json")
    if append and os.path.exists(dst):
        with open(dst, encoding="utf-8") as fh:
            old = json.load(fh)
        new_inst = {r["instance"] for r in rows}
        rows = [{k: ("" if v is None else v) for k, v in r.items()} for r in old["rows"]
                if r["instance"] not in new_inst] + rows
    order = {n: i for i, n in enumerate(problem_names())}
    rows.sort(key=lambda r: order.get(r["instance"], len(order)))
    out_rows = []
    for r in rows:
        o = {k: (num(v) if k in NUM else v) for k, v in r.items()}
        o["method"] = o.get("method") or "DSDE"
        out_rows.append(o)
    instances = list(dict.fromkeys(r["instance"] for r in out_rows))
    methods = list(dict.fromkeys(r["method"] for r in out_rows))
    runs = int(max(r["runs"] or 0 for r in out_rows))
    note = (f"{len(instances)} instances × {len(methods)} methods × {runs} run(s), N = 20, 2000 evaluations. "
            "Primary metric: HV of the non-dominated set in the (f1, f2) cost space, higher is better; runs without "
            "a feasible solution count as HV = 0. Test: paired Wilcoxon signed-rank vs DSDE over instances "
            f"(mean HV of {runs} runs per instance), 5% level. Total cost f1 + f2 is a secondary indicator.")
    tests = hv_tests(out_rows)
    data = {"instances": instances, "methods": methods, "runs": runs, "note": note, "tests": tests, "rows": out_rows}
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print(f"{dst} written: {len(out_rows)} rows")


if __name__ == "__main__":
    main()
