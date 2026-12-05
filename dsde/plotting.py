"""Route and convergence plots (matplotlib)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def plot_solution(inst, routes, objs, path, title=""):
    nd, ns = inst.num_dep, inst.num_sat
    P1 = np.vstack([inst.coord_dep, inst.coord_sat])          # 1st-echelon nodes
    P2 = np.vstack([inst.coord_sat, inst.coord_cus])          # 2nd-echelon nodes
    fig, ax = plt.subplots(figsize=(7, 7))

    # 1st echelon (trucks): closed tours depot -> sats -> depot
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

    # 2nd echelon (drones): sat -> customers -> nearest sat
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
