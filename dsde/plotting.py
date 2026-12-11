from __future__ import annotations
import matplotlib
import matplotlib.pyplot as plt  
import numpy as np  

matplotlib.use("Agg")


def plot_solution(inst, routes, objs, path, title=""):
    nd, ns = inst.num_dep, inst.num_sat
    P1 = np.vstack([inst.coord_dep, inst.coord_sat])          
    P2 = np.vstack([inst.coord_sat, inst.coord_cus])          
    fig, ax = plt.subplots(figsize=(7, 7))

    seq = routes["seq_sat"]
    trips, cur = [], None
    for n in seq:
        if n < nd:
            cur = [n]
            trips.append(cur)
        else:
            cur.append(n)
    for t in trips:
        pts = P1[t + [t[0]]]
        ax.plot(pts[:, 0], pts[:, 1], "--", color="#1f3b73", lw=1.8, zorder=2)

    route2, end_sat = routes["route2"], routes["end_sat"]
    pos = [i for i, n in enumerate(route2) if n < ns] + [len(route2)]
    cmap = plt.get_cmap("tab10")
    for k in range(len(pos) - 1):
        nodes = route2[pos[k]:pos[k + 1]] + [end_sat[k]]
        pts = P2[nodes]
        ax.plot(pts[:, 0], pts[:, 1], "-", color=cmap(k % 10), lw=1.3, zorder=3,
                label=f"drone {k + 1}")

    cus = inst.coord_cus
    dl = inst.is_delivery
    ax.scatter(cus[dl, 0], cus[dl, 1], c="#2a9d8f", s=36, zorder=4, label="delivery")
    ax.scatter(cus[~dl, 0], cus[~dl, 1], facecolors="white", edgecolors="#e76f51", s=36,
               zorder=4, label="pickup")
    ax.scatter(inst.coord_sat[:, 0], inst.coord_sat[:, 1], marker="h", c="#555", s=150,
               zorder=5, label="satellite")
    ax.scatter(inst.coord_dep[:, 0], inst.coord_dep[:, 1], marker="s", c="#1f3b73", s=110,
               zorder=5, label="depot")
    for i, (x, y) in enumerate(cus):
        ax.annotate(str(i + 1), (x, y), fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax.set_title(f"{title}\nf1 = {objs[0]:.2f}   f2 = {objs[1]:.3f}")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(fontsize=7, loc="best")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_front(objs, path, title=""):
    fig, ax = plt.subplots(figsize=(5, 4))
    o = np.asarray(objs)
    ax.scatter(o[:, 0], o[:, 1], c="#d1495b", s=30)
    ax.set_xlabel("f1  dispatch / activation cost")
    ax.set_ylabel("f2  operational cost")
    ax.set_title(title)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_convergence(history, path, title=""):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.plot(history["gen"], history["hv"], color="#1f3b73")
    ax.set_xlabel("generation")
    ax.set_ylabel("HV (population, hard TW)")
    ax.set_title(title)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_hv_comparison(rows, path, title="HV comparison"):
    names = list(dict.fromkeys(r["instance"] for r in rows))
    labels = list(dict.fromkeys(r.get("method", "DSDE") for r in rows))
    colors = ["#1f3b73", "#3a8fb7", "#7bb662", "#b5546b"]

    def get(n, l, key):
        for r in rows:
            if r["instance"] == n and r.get("method", "DSDE") == l:
                return float(r[key])
        return np.nan

    series = [(l, [get(n, l, "hv_mean") for n in names], [get(n, l, "hv_std") for n in names], colors[k % 4])
              for k, l in enumerate(labels)]
    series.append(("Authors (repo)", [get(n, labels[0], "repo_hv_mean") for n in names],
                   [get(n, labels[0], "repo_hv_std") for n in names], "#e9a23b"))
    x = np.arange(len(names))
    w = 0.8 / len(series)
    fig, ax = plt.subplots(figsize=(max(6, (0.5 + 0.35 * len(series)) * len(names) + 2), 4.6))
    top = np.nanmax([v for _, m, _, _ in series for v in m] + [0.01])
    for k, (lab, m, sd, col) in enumerate(series):
        m, sd = np.array(m), np.nan_to_num(np.array(sd))
        pos = x - 0.4 + w * (k + 0.5)
        ax.bar(pos, np.nan_to_num(m), w, yerr=sd, capsize=2, color=col, label=lab)
        for i in np.where(~np.isfinite(m))[0]:
            ax.text(pos[i], top * 0.02, "no feasible\nsolution", rotation=90,
                    ha="center", va="bottom", fontsize=6, color=col)
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=45, ha="right")
    ax.set_ylabel("HV (mean ± std)")
    ax.set_title(title)
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_cost_comparison(rows, path, title="Total cost comparison"):
    names = list(dict.fromkeys(r["instance"] for r in rows))
    labels = list(dict.fromkeys(r.get("method", "DSDE") for r in rows))
    colors = ["#1f3b73", "#3a8fb7", "#7bb662", "#b5546b"]

    def get(n, l, key):
        for r in rows:
            if r["instance"] == n and r.get("method", "DSDE") == l:
                try:
                    return float(r[key])
                except (TypeError, ValueError):
                    return np.nan
        return np.nan

    x = np.arange(len(names))
    w = 0.8 / len(labels)
    fig, ax = plt.subplots(figsize=(max(6, (0.5 + 0.35 * len(labels)) * len(names) + 2), 4.6))
    vals = [[get(n, l, "cost_mean") for n in names] for l in labels]
    top = np.nanmax([v for m in vals for v in m] + [0.01])
    for k, l in enumerate(labels):
        m = np.array(vals[k])
        sd = np.nan_to_num(np.array([get(n, l, "cost_std") for n in names]))
        pos = x - 0.4 + w * (k + 0.5)
        ax.bar(pos, np.nan_to_num(m), w, yerr=sd, capsize=2, color=colors[k % 4], label=l)
        for i in np.where(~np.isfinite(m))[0]:
            ax.text(pos[i], top * 0.02, "no feasible\nsolution", rotation=90,
                    ha="center", va="bottom", fontsize=6, color=colors[k % 4])
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=45, ha="right")
    ax.set_ylabel("Total cost f1 + f2 ($, mean ± std, lower is better)")
    ax.set_title(title)
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
