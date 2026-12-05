"""Non-dominated sorting.

* :func:`nd_sort`     - PlatEMO ``NDSort`` (ENS-SS), optional constrained
                        dominance principle (CDP).
* :func:`nd_sort_mod` - repo ``NDSort_Mod``: DSDN-CDP, i.e. CDP where a
                        solution can only be dominated by solutions whose
                        decision vectors lie within the niche radius R
                        (paper Eq. 49).
"""
from __future__ import annotations

import numpy as np


def _cdp_objs(objs, cons):
    objs = np.array(objs, dtype=float, copy=True)
    if cons is None:
        return objs
    cons = np.asarray(cons, dtype=float)
    inf = np.any(cons > 0, axis=1)
    if inf.any():
        objs[inf] = objs.max(axis=0) + np.maximum(0, cons[inf]).sum(axis=1, keepdims=True)
    return objs


def nd_sort(objs, cons=None, n_sort=np.inf):
    """Return (FrontNo, MaxFNo); unsorted solutions get np.inf."""
    F = _cdp_objs(objs, cons)
    if len(F) == 0:
        return np.zeros(0), 0
    uniq, loc = np.unique(F, axis=0, return_inverse=True)   # lexicographic order
    loc = np.asarray(loc).reshape(-1)
    table = np.bincount(loc, minlength=len(uniq))
    N, M = uniq.shape
    front = np.full(N, np.inf)
    maxf = 0
    target = min(n_sort, len(loc))
    while table[front < np.inf].sum() < target:
        maxf += 1
        for i in range(N):
            if front[i] != np.inf:
                continue
            dominated = False
            for j in range(i - 1, -1, -1):
                if front[j] == maxf:
                    m = 1
                    while m < M and uniq[i, m] >= uniq[j, m]:
                        m += 1
                    dominated = m >= M
                    if dominated or M == 2:
                        break
            if not dominated:
                front[i] = maxf
    return front[loc], maxf


def nd_sort_mod(objs, cons, n_sort, decs, R):
    """DSDN-CDP sorting (ENS-SS with a decision-space niche radius R)."""
    F = _cdp_objs(objs, cons)
    N, M = F.shape
    index = np.lexsort(F.T[::-1])          # MATLAB sortrows (stable)
    F = F[index]
    X = np.asarray(decs, dtype=float)[index]
    dist = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(-1))
    front = np.full(N, np.inf)
    maxf = 0
    while (front < np.inf).sum() < n_sort:
        maxf += 1
        for i in range(N):
            if front[i] != np.inf:
                continue
            dominated = False
            for j in range(i - 1, -1, -1):
                if front[j] == maxf:
                    # outside the niche (NaN R never skips, as in MATLAB) or identical
                    if dist[i, j] > R or np.all(F[i] == F[j]):
                        continue
                    m = 1
                    while m < M and F[i, m] >= F[j, m]:
                        m += 1
                    dominated = m >= M
                    if dominated or M == 2:
                        break
            if not dominated:
                front[i] = maxf
    out = np.empty(N)
    out[index] = front
    return out, maxf
