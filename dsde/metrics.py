"""Hypervolume as computed by PlatEMO's ``HV.m`` (used for the repo results).

Objectives are scaled by ``1.1 * ref`` (ref = ``GetOptimum``, e.g. [30, 4]
for 15 customers) with lower bound min(min(F), 0); points outside [0,1]^2 are
dropped and the area dominated w.r.t. (1, 1) is returned.  Only feasible
non-dominated solutions count (``Population.best``); NaN if there is none.
"""
from __future__ import annotations

import numpy as np

from .ndsort import nd_sort


def best(pop):
    feas = pop[pop.feasible_mask()]
    if len(feas) == 0:
        return feas
    front, _ = nd_sort(feas.objs, None, 1)
    return feas[front == 1]


def hv2d(points, ref=(1.0, 1.0)):
    pts = np.asarray(points, dtype=float)
    if len(pts) == 0:
        return 0.0
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]
    area, prev_y = 0.0, ref[1]
    for x, y in pts:
        if y < prev_y:
            area += (ref[0] - x) * (prev_y - y)
            prev_y = y
    return area


def hv_platemo(pop, optimum):
    b = best(pop)
    if len(b) == 0:
        return float("nan")
    F = b.objs
    fmin = np.minimum(F.min(axis=0), 0)
    fmax = np.asarray(optimum, dtype=float)
    F = (F - fmin) / ((fmax - fmin) * 1.1)
    F = F[~np.any(F > 1, axis=1)]
    return hv2d(F)
