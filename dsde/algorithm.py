"""DSDE main loop (port of ``Algorithms/.../DSDE/DSDE.m``, paper Algorithm 1).

Per generation:

1. dynamic constraint tolerance eps (Eq. 51),
2. binary tournament on total constraint violation -> mating pool,
3. two neighbours per parent (objective-direction cosine) and DE/rand/1 +
   polynomial mutation; offspring are evaluated by the problem, which applies
   the elite-guided hybrid mutation (Eq. 52-53) and the time-window relaxation,
4. niche radius N_R (Eq. 50) and environmental selection with DSDN-CDP
   (Eq. 49) / unconstrained sorting / strict CDP depending on the phase,
5. archive of feasible non-dominated solutions,
6. stagnation detection (PND > 0.9 and relative change of the mean objective
   < 1e-3) which switches on the adaptive sigma of N_R.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np

from .metrics import hv_platemo
from .problem import Ca1Problem
from .ndsort import nd_sort
from .selection import (archive_update, environmental_selection, neighbor_sort,
                        operator_de, tournament_selection, uniform_point)


@dataclass
class DSDEConfig:
    N: int = 20                 # population size (paper: 20)
    maxFE: int = 2000           # evaluation budget (paper: 2000)
    # "repo": CR, F, proM, disM drawn with rand() every generation (DSDE.m)
    # "paper": CR = 1, F = 0.5, proM = 1, disM = 20 (Section 5.2.2)
    de_params: str = "repo"
    lambda_eps: float = 0.8     # eps -> 0 after lambda_eps * Tmax (Eq. 51)
    verbose: bool = False


@dataclass
class DSDEResult:
    archive: object
    population: object
    hv_population: float
    hv_archive: float
    runtime: float
    history: dict = field(default_factory=dict)


def _overall_cv(cons):
    return np.maximum(0, cons).sum(axis=1)


def run_dsde(problem: Ca1Problem, cfg: DSDEConfig | None = None, rng=None) -> DSDEResult:
    cfg = cfg or DSDEConfig()
    rng = rng or problem.rng
    problem.maxFE = cfg.maxFE
    t0 = time.time()
    N, D = cfg.N, problem.D

    pop = problem.initialization(N)
    archive = archive_update(pop.true_view(), N, rng)
    maxgen = cfg.maxFE / N
    mu = maxgen / 2
    sigma = 0.0
    is_cov = False
    P_pre, ROC_P = 1.0, 1.0
    W, _ = uniform_point(N, problem.M)
    zmin = pop.objs.min(axis=0)
    eps0 = _overall_cv(pop.cons).max()
    hist = {"gen": [], "hv": [], "cv": [], "eps": [], "R": [], "n_archive": []}

    while problem.FE < cfg.maxFE:
        gen = math.ceil(problem.FE / N)
        # Eq. (51). (DSDE.m tests "maxFE <= Tc", which is never true, so eps
        # stayed 0 there; the paper's generation-based rule is used here.)
        eps = eps0 * (1 - gen / maxgen) ** 2 if gen < cfg.lambda_eps * maxgen else 0.0

        pool = tournament_selection(rng, 2, N, _overall_cv(pop.cons))
        parents = pop[pool]
        m1, m2 = neighbor_sort(rng, parents.objs, zmin)
        if cfg.de_params == "repo":
            CR, F, proM, disM = rng.random(4)
        else:
            CR, F, proM, disM = 1.0, 0.5, 1.0, 20.0
        off_dec = operator_de(rng, problem.lower, problem.upper, parents.decs,
                              parents.decs[m1], parents.decs[m2], CR, F, proM, disM)
        off = problem.evaluate(off_dec)
        zmin = np.minimum(zmin, off.objs.min(axis=0))

        # niche radius N_R, Eq. (50); with sigma = 0 it equals D^(1/3)
        t = problem.FE / N
        if sigma > 0:
            R = D ** (1 / 3) * (1 - math.exp(-((t - mu) ** 2) / (2 * sigma ** 2)))
        else:
            R = D ** (1 / 3) if t != mu else float("nan")

        merged = pop + off
        if problem.FE > 0.8 * cfg.maxFE:
            # last 20 %: strict feasibility w.r.t. the ORIGINAL windows, so the
            # survivors' values from relaxed generations are replaced
            merged = merged.true_view()
        pop, _ = environmental_selection(merged, N, W, zmin, R, eps,
                                         problem.FE, cfg.maxFE, D, rng)
        # archive keeps solutions feasible under the original constraints
        archive = archive_update(archive + pop.true_view() + off.true_view(), N, rng)

        # stagnation detection -> adaptive sigma (Algorithm 1, lines 11-14)
        mean_P = pop.objs.sum() / N
        if (problem.FE / N) % 2 == 0:
            ROC_P = abs((mean_P - P_pre) / P_pre)
            P_pre = mean_P
        front, _ = nd_sort(pop.objs, None, np.inf)
        PND = (front == 1).sum() / len(pop)
        if PND > 0.9 and ROC_P < 1e-3 and not is_cov:
            sigma = max(1.0, abs(mu - problem.FE / N) / 3)
            is_cov = True

        hv = hv_platemo(pop.true_view(), problem.optimum)
        hist["gen"].append(gen)
        hist["hv"].append(hv)
        hist["cv"].append(float(_overall_cv(pop.cons).sum()))
        hist["eps"].append(float(eps))
        hist["R"].append(float(R))
        hist["n_archive"].append(len(archive))
        if cfg.verbose and gen % 10 == 0:
            print(f"  gen {gen:3d}  FE {problem.FE:5d}  HV {hv:.4f}  eps {eps:.3f}  "
                  f"R {R:.3f}  |archive| {len(archive)}")

    return DSDEResult(archive=archive, population=pop,
                      hv_population=hv_platemo(pop.true_view(), problem.optimum),
                      hv_archive=hv_platemo(archive, problem.optimum),
                      runtime=time.time() - t0, history=hist)
