import numpy as np

GROUPS = ["Ca", "Cb", "Cc", "Cd"]


def paired_wilcoxon(x, y, alpha=0.05, tol=1e-9):
    from scipy.stats import wilcoxon
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    d = x - y
    better = int((d > tol).sum())
    worse = int((d < -tol).sum())
    tie = int(len(d) - better - worse)
    if better + worse == 0:
        p = 1.0
    else:
        p = float(wilcoxon(np.where(np.abs(d) > tol, d, 0.0), zero_method="wilcox").pvalue)
    if p < alpha:
        from scipy.stats import rankdata
        nz = d[np.abs(d) > tol]
        r = rankdata(np.abs(nz))
        res = "+" if r[nz > 0].sum() > r[nz < 0].sum() else "-"
    else:
        res = "="
    return {"instances": int(len(d)), "better": better, "worse": worse, "tie": tie, "p_value": p, "result": res}


def hv_tests(rows, base="DSDE", alpha=0.05):
    hv = {(r["instance"], r["method"]): r["hv_mean"] for r in rows}
    instances = list(dict.fromkeys(r["instance"] for r in rows))
    methods = [m for m in dict.fromkeys(r["method"] for r in rows) if m != base]
    scopes = [("All", instances)] + [(g, [n for n in instances if n.startswith(g)]) for g in GROUPS]
    out = []
    for scope, names in scopes:
        for m in methods:
            pairs = [(hv.get((n, m)), hv.get((n, base))) for n in names]
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            if not pairs:
                continue
            t = paired_wilcoxon([a for a, _ in pairs], [b for _, b in pairs], alpha)
            out.append({"scope": scope, "method": m, "vs": base, **t})
    return out
