"""Environmental selection, archive and variation operators of DSDE.

Ports of ``EnvironmentalSelection_M.m``, ``ArchiveUpdate.m`` and the PlatEMO
utilities ``OperatorDE``, ``TournamentSelection``, ``UniformPoint``.
"""
from __future__ import annotations

import numpy as np

from .ndsort import nd_sort, nd_sort_mod


# --------------------------------------------------------------- utilities
def uniform_point(N, M):
    """PlatEMO UniformPoint (Das-Dennis) - returns (W, N)."""
    from math import comb
    from itertools import combinations
    H1 = 1
    while comb(H1 + M, M - 1) <= N:
        H1 += 1
    C = np.array(list(combinations(range(1, H1 + M), M - 1))) - np.arange(M - 1) - 1
    W = (np.hstack([C, np.full((len(C), 1), H1)]) - np.hstack([np.zeros((len(C), 1)), C])) / H1
    W = np.maximum(W, 1e-6)
    return W, len(W)


def tournament_selection(rng, K, N, fitness):
    fitness = np.asarray(fitness, dtype=float).reshape(-1)
    parents = rng.integers(0, len(fitness), size=(K, N))
    best = np.argmin(fitness[parents], axis=0)       # first on ties
    return parents[best, np.arange(N)]


def operator_de(rng, lower, upper, P1, P2, P3, CR=1.0, F=0.5, proM=1.0, disM=20.0):
    """DE/rand/1 (x1 + F (x2 - x3)) + polynomial mutation, PlatEMO OperatorDE."""
    P1, P2, P3 = (np.asarray(p, dtype=float) for p in (P1, P2, P3))
    N, D = P1.shape
    site = rng.random((N, D)) < CR
    off = P1.copy()
    off[site] = off[site] + F * (P2[site] - P3[site])
    Lo = np.tile(lower, (N, 1))
    Up = np.tile(upper, (N, 1))
    site = rng.random((N, D)) < proM / D
    mu = rng.random((N, D))
    off = np.minimum(np.maximum(off, Lo), Up)
    t = site & (mu <= 0.5)
    off[t] = off[t] + (Up[t] - Lo[t]) * ((2 * mu[t] + (1 - 2 * mu[t]) *
               (1 - (off[t] - Lo[t]) / (Up[t] - Lo[t])) ** (disM + 1)) ** (1 / (disM + 1)) - 1)
    t = site & (mu > 0.5)
    off[t] = off[t] + (Up[t] - Lo[t]) * (1 - (2 * (1 - mu[t]) + 2 * (mu[t] - 0.5) *
               (1 - (Up[t] - off[t]) / (Up[t] - Lo[t])) ** (disM + 1)) ** (1 / (disM + 1)))
    return off


def neighbor_sort(rng, objs, zmin, T=10):
    """Pick two neighbours (by objective-direction cosine) for every parent."""
    v = objs - zmin
    with np.errstate(invalid="ignore", divide="ignore"):
        v = v / np.sqrt((v ** 2).sum(axis=1, keepdims=True))
    v = np.nan_to_num(v)
    cos = v @ v.T - 3 * np.eye(len(v))
    T = min(T, len(v))
    nb = np.argsort(-cos, axis=1, kind="stable")[:, :T]
    pick = np.array([rng.choice(T, size=2, replace=False) for _ in range(len(v))])
    return nb[np.arange(len(v)), pick[:, 0]], nb[np.arange(len(v)), pick[:, 1]]


# ------------------------------------------------- environmental selection
def environmental_selection(pop, N, W, zmin, R, epsilon, FE, maxFE, D, rng):
    objs, cons, decs = pop.objs, pop.cons, pop.decs
    if FE > 0.8 * maxFE:
        front, maxf = nd_sort(objs, cons, N)                    # strict CDP
    elif R > D ** (1 / 3) / 2:
        front, maxf = nd_sort(objs, None, N)                    # unconstrained
    else:
        # dynamic constraint tolerance: CV(x) <= eps is treated as feasible
        # (on a copy, the stored constraint values are not modified)
        c = cons.copy()
        cv = np.maximum(0, c).sum(axis=1)
        c[cv <= epsilon] = 0
        front, maxf = nd_sort_mod(objs, c, N, decs, R)          # DSDN-CDP
    front = _move(objs, front)
    for f in range(1, int(maxf) + 2):
        if (front <= f).sum() >= N:
            maxf = f
            break
    nxt = front < maxf
    last = np.flatnonzero(front == maxf)
    choose = _last_selection(objs[nxt], objs[last], N - nxt.sum(), W, zmin, rng)
    nxt[last[choose]] = True
    return pop[nxt], front[nxt]


def _move(objs, front):
    """First-front solutions whose f1+f2 exceeds 4x the best sum go to front 2."""
    front = front.copy()
    first = np.flatnonzero(front <= 1)
    if len(first) == 0:
        return front
    s = objs[first].sum(axis=1)
    small = s.min()
    with np.errstate(divide="ignore", invalid="ignore"):
        bad = s / small > 4
    front[first[bad]] = 2
    return front


def _last_selection(P1, P2, K, Z, zmin, rng):
    K = int(K)
    N2 = len(P2)
    if K <= 0:
        return np.zeros(N2, dtype=bool)
    P = np.vstack([P1, P2]) - zmin
    N, M = P.shape
    N1 = len(P1)
    NZ = len(Z)
    w = np.zeros((M, M)) + 1e-6 + np.eye(M)
    extreme = np.array([np.argmin(np.max(P / w[i], axis=1)) for i in range(M)])
    try:
        hyper = np.linalg.solve(P[extreme], np.ones(M))
        with np.errstate(divide="ignore", invalid="ignore"):
            a = 1.0 / hyper
        if np.any(~np.isfinite(a)) or np.any(a <= 0):
            raise np.linalg.LinAlgError
    except np.linalg.LinAlgError:
        a = P.max(axis=0)
    a = np.where(a == 0, 1.0, a)
    P = P / a
    nP = np.linalg.norm(P, axis=1, keepdims=True)
    nZ = np.linalg.norm(Z, axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        cosine = np.nan_to_num((P @ Z.T) / (nP * nZ.T))
    dist = nP * np.sqrt(np.maximum(0, 1 - cosine ** 2))
    d = dist.min(axis=1)
    pi = dist.argmin(axis=1)
    rho = np.bincount(pi[:N1], minlength=NZ).astype(float)
    choose = np.zeros(N2, dtype=bool)
    zchoose = np.ones(NZ, dtype=bool)
    while choose.sum() < K:
        temp = np.flatnonzero(zchoose)
        jmin = temp[rho[temp] == rho[temp].min()]
        j = jmin[rng.integers(len(jmin))]
        I = np.flatnonzero((~choose) & (pi[N1:] == j))
        if len(I):
            s = I[np.argmin(d[N1 + I])] if rho[j] == 0 else I[rng.integers(len(I))]
            choose[s] = True
            rho[j] += 1
        else:
            zchoose[j] = False
    return choose


# ----------------------------------------------------------------- archive
def archive_update(pop, N, rng):
    """Keep feasible non-dominated solutions, truncate by niche crowding."""
    pop = pop[pop.feasible_mask()]
    if len(pop) == 0:
        return pop
    front, _ = nd_sort(pop.objs, None, 1)
    pop = pop[front == 1]
    pop = pop[rng.permutation(len(pop))]
    if len(pop) > N:
        F = pop.objs
        fmin, fmax = F.min(axis=0), F.max(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            F = np.nan_to_num((F - fmin) / (fmax - fmin))
        d = np.sqrt(((F[:, None] - F[None]) ** 2).sum(-1))
        np.fill_diagonal(d, np.inf)
        sd = np.sort(d, axis=1)
        r = sd[:, min(3, sd.shape[1]) - 1].mean()
        Rm = np.minimum(d / r, 1) if r > 0 else np.zeros_like(d)
        keep = list(range(len(pop)))
        while len(keep) > N:
            sub = Rm[np.ix_(keep, keep)]
            worst = int(np.argmax(1 - np.prod(sub, axis=1)))
            keep.pop(worst)
        pop = pop[keep]
    return pop
