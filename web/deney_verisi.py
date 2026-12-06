import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUM = ["customers", "depots", "satellites", "runs", "hv_mean", "hv_std", "hv_best", "runs_without_feasible",
       "best_f1", "best_f2", "trucks", "drones", "time_mean_s", "repo_hv_mean", "repo_hv_std", "hv_diff_pct",
       "repo_time_s", "ls_gain_pct"]


def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "results")
    with open(os.path.join(src, "summary.csv"), encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out_rows = []
    for r in rows:
        o = {k: (num(v) if k in NUM else v) for k, v in r.items()}
        o["method"] = o.get("method") or "DSDE"
        out_rows.append(o)
    instances = list(dict.fromkeys(r["instance"] for r in out_rows))
    methods = list(dict.fromkeys(r["method"] for r in out_rows))
    runs = int(max(r["runs"] or 0 for r in out_rows))
    note = (f"{len(instances)} örnek × {len(methods)} yöntem × {runs} koşu, N = 20, 2000 değerlendirme. "
            + ("Koşu sayısı 1 olduğu için standart sapma ve istatistik testi yoktur; makaledeki gibi 8 koşu için "
               "python run_dsde.py -r 8 çalıştırılır." if runs == 1 else "Testler Wilcoxon sıra toplamı, %5 düzeyinde."))
    data = {"instances": instances, "methods": methods, "runs": runs, "note": note, "rows": out_rows}
    dst = os.path.join(ROOT, "web", "data", "deney.json")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print(f"{dst} yazıldı: {len(out_rows)} satır")


if __name__ == "__main__":
    main()
