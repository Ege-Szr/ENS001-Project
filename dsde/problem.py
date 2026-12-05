"""Ca1 problem wrapper (port of ``Ca1_XX_YY_TW.m``, DSDE branch).

``evaluate`` reproduces the problem-side part of DSDE that the repo keeps in
``Evaluation``:

1. dynamic time-window relaxation (hard windows widened by +-y, y -> 0 at
   80 % of the budget, strict afterwards),
2. the elite-guided hybrid mutation (Eq. 52 elite-incentivized for a share
   eta of the rows, Eq. 53 elite-attracted for the rest),
3. row-wise min-max normalisation of the genotype,
4. decoding with :class:`Decoder` (aimFcn6),
5. elite update = row with the minimum f1 + f2.
"""
from __future__ import annotations

import math

import numpy as np

from .decoder import Decoder
from .evaluation import EvalConfig, Evaluator
from .instance import Instance, load_instance


class Population:
    """Minimal SOLUTION-array replacement."""

    """``objs``/``cons`` are the working values used for selection (computed
    under the relaxed time windows of the generation that created the
    solution); ``tobjs``/``tcons`` are the values under the ORIGINAL hard time
    windows and are used for the archive and for reporting."""

    def __init__(self, decs, objs, cons, routes, tobjs=None, tcons=None):
        self.decs = np.asarray(decs, dtype=float)
        self.objs = np.asarray(objs, dtype=float)
        self.cons = np.asarray(cons, dtype=float)
        self.routes = list(routes)
        self.tobjs = self.objs.copy() if tobjs is None else np.asarray(tobjs, dtype=float)
        self.tcons = self.cons.copy() if tcons is None else np.asarray(tcons, dtype=float)

    def __len__(self):
        return len(self.routes)

    def __getitem__(self, idx):
        idx = np.atleast_1d(np.asarray(idx))
        if idx.dtype == bool:
            idx = np.flatnonzero(idx)
        return Population(self.decs[idx], self.objs[idx], self.cons[idx], [self.routes[i] for i in idx],
                          self.tobjs[idx], self.tcons[idx])

    def __add__(self, other):
        cat = lambda a, b: np.vstack([a, b])
        return Population(cat(self.decs, other.decs), cat(self.objs, other.objs),
                          cat(self.cons, other.cons), self.routes + other.routes,
                          cat(self.tobjs, other.tobjs), cat(self.tcons, other.tcons))

    def true_view(self):
        """Same solutions, with the hard-time-window values as working values."""
        return Population(self.decs, self.tobjs, self.tcons, self.routes, self.tobjs, self.tcons)

    @staticmethod
    def empty(D, M=2, C=5):
        return Population(np.zeros((0, D)), np.zeros((0, M)), np.zeros((0, C)), [])

    def feasible_mask(self):
        return np.all(self.cons <= 0, axis=1)

    def true_feasible_mask(self):
        return np.all(self.tcons <= 0, axis=1)


class Ca1Problem:
    M = 2
    D = 10

    def __init__(self, name="Ca1_23_15", maxFE=2000, rng=None, eval_cfg: EvalConfig | None = None,
                 inst: Instance | None = None):
        self.inst = inst or load_instance(name)
        self.name = name
        self.maxFE = maxFE
        self.FE = 0
        self.rng = rng or np.random.default_rng()
        self.lower = np.zeros(self.D)
        self.upper = np.ones(self.D)
        self.ev = Evaluator(self.inst, eval_cfg)
        self.decoder = Decoder(self.ev)
        self.elite = 0.5 * np.ones(self.D)
        self.start_time = self.inst.windows0[:, 0].copy()
        self.end_time = self.inst.windows0[:, 1].copy()
        self.optimum = np.array(self.inst.ref_point)

    def initialization(self, N):
        dec = self.rng.uniform(self.lower, self.upper, size=(N, self.D))
        return self.evaluate(dec)

    def evaluate(self, PopDec):
        PopDec = np.array(PopDec, dtype=float, copy=True)
        N = PopDec.shape[0]
        ratio = 1 + math.exp(-15 * ((self.FE / (0.8 * self.maxFE)) - 0.5))
        y = 0.5 - 0.5 / ratio
        beta = 1 - y
        eta = 1 - 1 / ratio
        if self.FE > 0.8 * self.maxFE:
            y = 0.0

        # dynamic constraint relaxation of the hard time windows
        w = np.column_stack([self.start_time * (1 - y), self.end_time * (1 + y)])
        self.ev.set_windows(w)

        # elite-guided hybrid mutation (Eq. 52 / Eq. 53)
        n1 = int(math.floor(N * eta + 0.5))          # MATLAB round()
        perm = self.rng.permutation(N)
        i1, i2 = perm[:n1], perm[n1:]
        if len(i1):
            r = self.rng.random((len(i1), self.D)) - 0.5
            PopDec[i1] = PopDec[i1] + eta * r * (self.elite - 0.5)
        if len(i2):
            diff = self.elite - PopDec[i2]
            PopDec[i2] = PopDec[i2] + beta * np.abs(diff) * diff

        mn = PopDec.min(axis=1, keepdims=True)
        rg = PopDec.max(axis=1, keepdims=True) - mn
        rg[rg == 0] = 1
        PopDec = (PopDec - mn) / rg
        PopDec[np.isnan(PopDec)] = 0

        objs = np.zeros((N, 2))
        cons = np.zeros((N, 5))
        routes = []
        for i in range(N):
            o1, o2, c, r = self.decoder.decode(PopDec[i])
            objs[i] = (o1, o2)
            cons[i] = c
            routes.append(r)
        self.elite = PopDec[int(np.argmin(objs.sum(axis=1)))].copy()
        self.FE += N

        # values under the original hard windows (archive / reporting)
        if y > 0:
            self.ev.set_windows(self.inst.windows0)
            tobjs, tcons = np.zeros_like(objs), np.zeros_like(cons)
            for i, r in enumerate(routes):
                if r["route2"]:
                    _, a1, a2, c = self.ev.full_eval(r["route2"])
                    tobjs[i], tcons[i] = (a1, a2), c
            self.ev.set_windows(w)
        else:
            tobjs, tcons = objs.copy(), cons.copy()
        return Population(PopDec, objs, cons, routes, tobjs, tcons)
