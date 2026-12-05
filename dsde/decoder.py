"""Genotype-to-route mapping (port of ``aimFcn6.m`` + ``instert_cus.m``).

The genotype is a real vector x in [0,1]^D (D = 10):

* x[0:6] : weights (softmax) of six customer features -> priority score
* x[6:8] : phase parameters of a small sinusoidal dither on the score
* x[8]   : local-search intensity (3 / 5 / 10 relocate passes)
* x[9]   : unused by the decoder (kept for D = 10 as in the repo)

Decoding = greedy cheapest insertion of customers (in priority order) into
drone trips, a route-elimination step, a 1-0 intra-route relocate local
search and the exact 1st-echelon construction (``insert_sat``).
"""
from __future__ import annotations

import math

import numpy as np

from .evaluation import Evaluator

EPS = np.finfo(float).eps
MAX_TRY_PER_STEP = 20
MAX_REMOVE_TRY = 3


class Decoder:
    def __init__(self, ev: Evaluator):
        self.ev = ev
        inst = ev.inst
        self.inst = inst
        ns, nc = inst.num_sat, inst.num_cus
        self.pen_new_route = max(0.0, inst.fleet[1, 1]) or 1.0
        self.pen_new_sat = 0.5 * max(0.0, inst.fleet[0, 1]) or 3 * self.pen_new_route
        dis_sat_cus = inst.dis_sc[:ns, ns:]
        self.min_dis = dis_sat_cus.min(axis=0)
        near = dis_sat_cus.argmin(axis=0)
        self.travel_time = inst.T2[near, np.arange(nc)]
        dem = inst.demand[ns:]
        self.dem = dem
        self.load_sens = (5 + dem) ** 1.5 * self.min_dis

    # ------------------------------------------------------------ features
    def priority(self, x):
        nc = self.inst.num_cus
        w = self.ev.windows               # relaxed windows (as in data.Windows)

        def norm1(v):
            return (v - v.min()) / (v.max() - v.min() + EPS)

        tw_center = w.mean(axis=1)
        tw_width = w[:, 1] - w[:, 0]
        slack = w[:, 1] - (w[:, 0] + self.travel_time)
        f = np.vstack([
            norm1(tw_center),
            tw_width / tw_width.max(),
            norm1(self.min_dis),
            self.dem / self.dem.max(),
            norm1(slack),
            norm1(self.load_sens),
        ])
        theta = np.full(6, 1 / 6)
        k = min(6, len(x))
        theta[:k] = x[:k]
        wgt = np.exp(theta)
        wgt /= wgt.sum()
        score = wgt @ f
        if len(x) >= 8:
            phi1, phi2 = x[6], x[7]
        else:
            phi1, phi2 = 0.37, 0.61
        idx = np.arange(1, nc + 1)
        score = score + 0.1 * np.sin(2 * np.pi * (idx / nc * phi1 + phi2))
        return score

    # --------------------------------------------------------- instert_cus
    def insert_customer(self, route, c, used_sats):
        """Returns (route_new, cost, remain, need_new_route)."""
        ev = self.ev
        if not route:
            r, cost, rem = self.open_new_subroute(c, used_sats)
            return r, cost, rem, False
        ok0, E0, _ = ev.eval_subroute(route)
        if not ok0:
            E0 = 0.0
        best, best_inc, best_rem = None, math.inf, -1.0
        for pos in range(1, len(route) + 1):
            cand = route[:pos] + [c] + route[pos:]
            ok, En, rem = ev.eval_subroute(cand)
            if not ok:
                continue
            inc = En - E0 - 1e-6 * rem
            if inc < best_inc:
                best, best_inc, best_rem = cand, inc, rem
        if best is None:
            return route, math.inf, -1.0, True
        return best, best_inc, best_rem, False

    def open_new_subroute(self, c, used_sats):
        ev = self.ev
        ns = self.inst.num_sat
        Emax = self.inst.E
        used = sorted(set(used_sats))
        # data.remain_cus is never set by aimFcn6 (it sets remain_customers),
        # so the centrality term is 0 and the coverage list is just [c].
        beta_cov = 0.12 if not used else 0.05
        best_score, best_s, best_rem = math.inf, 0, -1.0
        for phase, cand in enumerate((used, list(range(ns)))):
            if not cand:
                continue
            for s in cand:
                ok, Es, rem = ev.eval_subroute([s, c])
                if not ok or not math.isfinite(Es) or Es > Emax + 1e-9:
                    continue
                is_new = (not used) or (s not in used)
                cov_cnt = 1  # [s, c] is feasible (checked just above)
                score = (Es + self.pen_new_route + self.pen_new_sat * is_new
                         - beta_cov * cov_cnt - 1e-6 * rem)
                if score < best_score:
                    best_score, best_s, best_rem = score, s, rem
            if phase == 0 and math.isfinite(best_score):
                break
        return [best_s, c], best_score, best_rem

    # ------------------------------------------------------------- decode
    def decode(self, x):
        ev, inst = self.ev, self.inst
        ns, nc = inst.num_sat, inst.num_cus
        x = np.asarray(x, dtype=float).ravel()
        base = self.priority(x)

        hold = list(range(nc))
        routes = []
        used_sats = []
        while hold:
            order = sorted(hold, key=lambda i: base[i])  # stable like MATLAB sort
            inserted = False
            for cus_id in order[: min(MAX_TRY_PER_STEP, len(order))]:
                c = cus_id + ns
                mode, best_cost, best_r, best_route = 0, math.inf, -1, None
                for r, route in enumerate(routes):
                    cand, inc, _, need = self.insert_customer(route, c, used_sats)
                    if need:
                        continue
                    if inc < best_cost:
                        mode, best_cost, best_r, best_route = 1, inc, r, cand
                new_route, new_cost, _, _ = self.insert_customer([], c, used_sats)
                if new_cost < best_cost:
                    mode, best_cost, best_route = 2, new_cost, new_route
                if mode == 1:
                    routes[best_r] = best_route
                    inserted = True
                elif mode == 2:
                    routes.append(best_route)
                    used_sats = sorted(set(used_sats + [best_route[0]]))
                    inserted = True
                if inserted:
                    hold.remove(cus_id)
                    break
            if not inserted:  # forced: open a (possibly infeasible) trip
                cus_id = hold[0]
                new_route, _, _, _ = self.insert_customer([], cus_id + ns, used_sats)
                routes.append(new_route)
                used_sats = sorted(set(used_sats + [new_route[0]]))
                hold.remove(cus_id)

        routes = self._remove_routes(routes, used_sats)
        route2 = [n for r in routes for n in r]   # All_routes2 = [routes2_cell{:}]
        return self._local_search(route2, x)

    def _remove_routes(self, routes, used_sats):
        ns = self.inst.num_sat
        cnt = 0
        while len(routes) >= 2 and cnt < MAX_REMOVE_TRY:
            lens = [sum(1 for n in r if n >= ns) for r in routes]
            order = sorted(range(len(routes)), key=lambda i: lens[i])
            removed = False
            for rr in order:
                cus_r = [n for n in routes[rr] if n >= ns]
                if not cus_r:
                    continue
                backup = [list(r) for r in routes]
                trial = [r for i, r in enumerate(routes) if i != rr]
                used_tmp = sorted({r[0] for r in trial})
                ok_all = True
                for c in cus_r:
                    best_cost, best_r, best_route = math.inf, -1, None
                    for r, route in enumerate(trial):
                        cand, inc, _, need = self.insert_customer(route, c, used_tmp)
                        if need:
                            continue
                        if inc < best_cost:
                            best_cost, best_r, best_route = inc, r, cand
                    if best_r < 0:
                        ok_all = False
                        break
                    trial[best_r] = best_route
                    used_tmp = sorted({r[0] for r in trial})
                if ok_all:
                    routes = trial
                    cnt += 1
                    removed = True
                    break
                routes = backup
            if not removed:
                break
        return routes

    def _local_search(self, route2, x):
        ev = self.ev
        ns = self.inst.num_sat
        lvl = x[8] if len(x) >= 9 else 0.5
        n_iter = 3 if lvl < 1 / 3 else (5 if lvl < 2 / 3 else 10)

        if not route2:
            return 0.0, 0.0, (0.0,) * 5, {"seq_sat": [], "route2": [], "end_sat": []}

        seq_sat, o1, o2, cons = ev.full_eval(route2)
        best = (route2, seq_sat, o1, o2, cons)
        for _ in range(n_iter):
            improved = False
            cur = best[0]
            for s0, s1 in ev.subroutes(cur):
                for i in [p for p in range(s0 + 1, s1) if cur[p] >= ns]:
                    node = cur[i]
                    for new_pos in range(s0 + 1, s1):
                        if new_pos == i:
                            continue
                        cand = cur[:i] + cur[i + 1:]
                        ins = new_pos if new_pos < i else new_pos - 1
                        cand = cand[:ins] + [node] + cand[ins:]
                        if cand == cur:          # identical -> can never be better
                            continue
                        ss, a1, a2, cc = ev.full_eval(cand)
                        c5b = best[4][4]
                        if cc[4] < c5b - 1e-9 or (abs(cc[4] - c5b) <= 1e-9 and a1 + a2 < best[2] + best[3] - 1e-9):
                            best = (cand, ss, a1, a2, cc)
                            improved = True
                            break
                    if improved:
                        break
                if improved:
                    break
            if not improved:
                break
        route2, seq_sat, o1, o2, cons = best
        end_sat = []
        for s0, s1 in ev.subroutes(route2):
            last = route2[s1 - 1]
            end_sat.append(ev.near[last] if last >= ns else route2[s0])
        return o1, o2, cons, {"seq_sat": seq_sat, "route2": route2, "end_sat": end_sat}
