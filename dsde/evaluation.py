"""Route evaluation for the 2E-VRPLDTW.

Ports of the repo files (Algorithms/2E-VRPLDTW):

* ``instert_cus.m`` -> :meth:`Evaluator.eval_subroute` / payload profile
* ``insert_sat.m``  -> :meth:`Evaluator.insert_sat`   (1st echelon construction)
* ``mfirst.m``      -> :meth:`Evaluator.mfirst`       (truck cost + capacity)
* ``msecond.m``     -> :meth:`Evaluator.msecond`      (drone cost + energy)
* ``time_violate.m``-> :meth:`Evaluator.time_violate` (time-window lateness)

A 2nd-echelon solution ``route2`` is a flat list like the MATLAB code:
``[s, c, c, s, c, ...]`` where values ``< num_sat`` are satellite markers
(drone launch satellite) and values ``>= num_sat`` are customers.  Each drone
trip returns to the satellite nearest to its last customer (not encoded).

A 1st-echelon solution ``seq_sat`` is ``[d, nd+s, nd+s, d, nd+s, ...]`` with
depots ``< num_dep`` (no closing depot, like the MATLAB output).
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np

from .instance import Instance

# P = (W + y)^(3/2) * sqrt(g^3 / (2 rho zeta n)),  W=5kg, g=9.81, rho=1.225,
# zeta = pi*10^2 (as in the code), n = 4 rotors.
CC = (9.81 ** 3) / math.sqrt(2 * 1.225 * (math.pi * 10.0 ** 2) * 4)
DRONE_SELF_WEIGHT = 5.0
TRUCK_FIXED = 12.5        # h(1)
DRONE_FIXED = 3.36        # h(2)
TRUCK_UNIT = 0.1286       # as coded in mfirst.m (distance unit = km/10)
DRONE_UNIT = 0.001        # as coded in msecond.m


@dataclass
class EvalConfig:
    # Parcel preparation time theta [min per delivery parcel]. The paper uses
    # theta = 0 for the benchmark (repo file hard-codes 5, a sensitivity-run
    # leftover); theta > 0 activates the loading-queue model of time_violate.m.
    theta: float = 0.0
    # True  -> reproduce time_violate.m/msecond.m exactly: the truck arrival
    #          times fall back to 0 as soon as seq_sat has more than one truck
    #          trip (an indexing error caught by try/catch in MATLAB) and the
    #          satellite->satellite travel time uses the wrong T1 row.
    # False -> corrected truck timing (each trip starts at its depot at t=0).
    repo_compat_truck_time: bool = True


class Evaluator:
    def __init__(self, inst: Instance, cfg: EvalConfig | None = None):
        self.inst = inst
        self.cfg = cfg or EvalConfig()
        self.windows = inst.windows0.copy()   # current (possibly relaxed) windows
        self._sat_cache: dict = {}
        self._depot_cache: dict = {}
        ns = inst.num_sat
        self.ns = ns
        self.nd = inst.num_dep
        self.drone_cap = inst.fleet[1, 0]
        self.truck_cap = inst.fleet[0, 0]
        # python lists are much faster than numpy scalars in tight loops
        self.T2 = inst.T2.tolist()
        self.dis_sc = inst.dis_sc.tolist()
        self.service = inst.service.tolist()
        self.demand = inst.demand.tolist()
        self.is_del = [True] * ns + inst.is_delivery.tolist()  # by global node
        self.near = inst.nearest_sat.tolist()
        self.set_windows(inst.windows0)

    # ------------------------------------------------------------------ utils
    def set_windows(self, w):
        self.windows = np.asarray(w, dtype=float)
        self.e = self.windows[:, 0].tolist()
        self.l = self.windows[:, 1].tolist()

    def subroutes(self, route2):
        ns = self.ns
        pos = [i for i, n in enumerate(route2) if n < ns]
        out = []
        for k, s in enumerate(pos):
            e = pos[k + 1] if k + 1 < len(pos) else len(route2)
            out.append((s, e))
        return out

    def payload_profile(self, cus):
        """Load carried on each leg: before c1, ..., after the last customer."""
        dem = [self.demand[c] for c in cus]
        dl = [self.is_del[c] for c in cus]
        load = sum(d for d, f in zip(dem, dl) if f)
        prof = [load]
        mx = load
        for d, f in zip(dem, dl):
            load = load - d if f else load + d
            mx = max(mx, load)
            prof.append(max(load, 0.0))
        return prof, mx

    @staticmethod
    def seg_energy(load, fly_h, hover_h):
        return (DRONE_SELF_WEIGHT + load) ** 1.5 * CC * (fly_h + hover_h)

    # ------------------------------------------------- instert_cus.m helpers
    def eval_subroute(self, sub):
        """Feasibility + energy of one drone trip [sat, c1, c2, ...].

        Returns (ok, energy_Wh, remaining_battery_ratio)."""
        ns = self.ns
        Emax = self.inst.E
        if not sub or sub[0] >= ns:
            return False, math.inf, 0.0
        sat = sub[0]
        cus = [n for n in sub if n >= ns]
        if not cus:
            return True, 0.0, 1.0
        prof, mx = self.payload_profile(cus)
        if mx > self.drone_cap + 1e-9:
            return False, math.inf, 0.0
        T2, e, l, srv = self.T2, self.e, self.l, self.service

        c1 = cus[0]
        fly1 = T2[sat][c1 - ns]
        e1, l1 = e[c1 - ns], l[c1 - ns]
        t_dep = max(0.0, e1 - fly1)          # delayed take-off, sat_ready = 0
        t_arr = t_dep + fly1
        if t_arr > l1 + 1e-9:
            return False, math.inf, 0.0
        t_prev = max(t_arr, e1) + srv[c1]
        E = self.seg_energy(prof[0], fly1 / 60.0, 0.0)
        if E > Emax + 1e-9:
            return False, math.inf, 0.0
        prev = c1
        for k in range(1, len(cus)):
            cur = cus[k]
            fly = T2[prev][cur - ns]
            t_arr = t_prev + fly
            ec, lc = e[cur - ns], l[cur - ns]
            if t_arr > lc + 1e-9:
                return False, math.inf, 0.0
            wait = max(0.0, ec - t_arr)
            t_prev = t_arr + wait + srv[cur]
            E += self.seg_energy(prof[k], fly / 60.0, wait / 60.0)
            if E > Emax + 1e-9:
                return False, math.inf, 0.0
            prev = cur
        s_end = self.near[prev]
        fly_back = self.dis_sc[prev][s_end] / self.inst.V * 60.0
        E += self.seg_energy(prof[-1], fly_back / 60.0, 0.0)
        if E > Emax + 1e-9:
            return False, math.inf, 0.0
        return True, E, max(0.0, 1.0 - E / Emax)

    # ------------------------------------------------------------ insert_sat
    def insert_sat(self, route2):
        """Exact small-scale 1st-echelon construction (min #trips, then distance)."""
        ns, nd = self.ns, self.nd
        load_sat = [0.0] * ns
        used = [False] * ns
        cur = -1
        for n in route2:
            if n < ns:
                cur = n
            else:
                used[cur] = True
                if self.is_del[n]:
                    load_sat[cur] += self.demand[n]
        key = tuple(round(load_sat[s], 9) if used[s] else 0.0 for s in range(ns))
        hit = self._sat_cache.get(key)
        if hit is not None:
            return hit
        res = self._insert_sat_uncached(key)
        self._sat_cache[key] = res
        return res

    def _insert_sat_uncached(self, load_sat):
        ns, nd, cap = self.ns, self.nd, self.truck_cap
        used_sats = [s for s in range(ns) if load_sat[s] > 0]
        if not used_sats:
            return [], []
        task_sat, task_load = [], []
        for s in used_sats:
            q = load_sat[s]
            while q > cap + 1e-12:
                task_sat.append(s)
                task_load.append(cap)
                q -= cap
            if q > 1e-12:
                task_sat.append(s)
                task_load.append(q)
        T = len(task_sat)
        dis = self.inst.dis_ds

        def nearest_assign():
            return [int(np.argmin(dis[:nd, nd + s])) for s in task_sat]

        if nd ** T > 50000:
            best = nearest_assign()
        else:
            best, best_trips, best_dist = None, math.inf, math.inf
            # MATLAB next_assignment increments the FIRST digit fastest
            for digits in itertools.product(range(nd), repeat=T):
                assign = digits[::-1]
                ok, trips, dist = True, 0, 0.0
                for d in range(nd):
                    idx = [t for t in range(T) if assign[t] == d]
                    if not idx:
                        continue
                    okd, routes, caps, dd = self._solve_depot(
                        d, tuple(task_sat[t] for t in idx), tuple(task_load[t] for t in idx))
                    if not okd:
                        ok = False
                        break
                    trips += len(routes)
                    dist += dd
                if ok and (trips < best_trips or (trips == best_trips and dist < best_dist - 1e-12)):
                    best, best_trips, best_dist = list(assign), trips, dist
            if best is None:
                best = nearest_assign()
        seq_sat, cap_sat = [], []
        for d in range(nd):
            idx = [t for t in range(T) if best[t] == d]
            if not idx:
                continue
            _, routes, caps, _ = self._solve_depot(
                d, tuple(task_sat[t] for t in idx), tuple(task_load[t] for t in idx))
            for r, c in zip(routes, caps):
                if r:
                    seq_sat += [d] + [nd + s for s in r]
                    cap_sat += [0.0] + list(c)
        return seq_sat, cap_sat

    def _solve_depot(self, dep, sats, loads):
        key = (dep, sats, loads)
        hit = self._depot_cache.get(key)
        if hit is None:
            hit = self._solve_depot_uncached(dep, sats, loads)
            self._depot_cache[key] = hit
        return hit

    def _tsp_open_path(self, dep, sat_list):
        nd, dis = self.nd, self.inst.dis_ds
        k = len(sat_list)
        if k == 1:
            return [sat_list[0]], dis[dep, nd + sat_list[0]]
        best_cost, best_order = math.inf, list(sat_list)
        # MATLAB perms(v) order == itertools.permutations(v[::-1])
        for p in itertools.permutations(sat_list[::-1]):
            cost = dis[dep, nd + p[0]]
            for j in range(1, k):
                cost += dis[nd + p[j - 1], nd + p[j]]
                if cost >= best_cost:
                    break
            if cost < best_cost:
                best_cost, best_order = cost, list(p)
        return best_order, best_cost

    def _solve_depot_uncached(self, dep, sats, loads):
        m = len(sats)
        if m == 0:
            return True, [], [], 0.0
        cap = self.truck_cap
        nmask = 1 << m
        full = nmask - 1
        feas = [False] * nmask
        sub_dist = [math.inf] * nmask
        sub_order = [None] * nmask
        sub_caps = [None] * nmask
        for mask in range(1, nmask):
            idx = [i for i in range(m) if mask >> i & 1]
            if sum(loads[i] for i in idx) > cap + 1e-12:
                continue
            sat_list = [sats[i] for i in idx]
            ordr, dval = self._tsp_open_path(dep, sat_list)
            feas[mask] = True
            sub_dist[mask] = dval
            sub_order[mask] = ordr
            sub_caps[mask] = [loads[idx[sat_list.index(s)]] for s in ordr]
        INF = 1e18
        dp_t = [INF] * nmask
        dp_d = [INF] * nmask
        pre_mask = [0] * nmask
        pre_sub = [0] * nmask
        dp_t[0] = 0
        dp_d[0] = 0.0
        for mask in range(nmask):
            if dp_t[mask] >= INF / 2:
                continue
            rem = (mask ^ full) & (nmask - 1)
            sub = rem
            while sub > 0:
                if feas[sub]:
                    nm = mask | sub
                    tn = dp_t[mask] + 1
                    dn = dp_d[mask] + sub_dist[sub]
                    if tn < dp_t[nm] or (tn == dp_t[nm] and dn < dp_d[nm] - 1e-12):
                        dp_t[nm], dp_d[nm] = tn, dn
                        pre_mask[nm], pre_sub[nm] = mask, sub
                sub = (sub - 1) & rem
        if dp_t[full] >= INF / 2:
            return False, [], [], math.inf
        routes, caps = [], []
        mask = full
        while mask:
            sub = pre_sub[mask]
            routes.append(sub_order[sub])
            caps.append(sub_caps[sub])
            mask = pre_mask[mask]
        return True, routes[::-1], caps[::-1], dp_d[full]

    # ---------------------------------------------------------------- mfirst
    def mfirst(self, seq_sat, cap_sat):
        nd = self.nd
        if not seq_sat:
            return 0.0, 0.0, 0.0
        route, capv = [], []
        for k in range(len(seq_sat)):   # drop a node equal to its successor
            if k + 1 < len(seq_sat) and seq_sat[k + 1] == seq_sat[k]:
                continue
            route.append(seq_sat[k])
            capv.append(cap_sat[k])
        fvlt = 0.0
        trips = []
        for n, c in zip(route, capv):
            if n < nd:
                trips.append([n, 0.0, []])
            trips[-1][1] += c
            trips[-1][2].append(n)
        for t in trips:
            fvlt += max(t[1] - self.truck_cap, 0.0)
        fvlt += max(len(trips) - self.inst.fleet[0, 1], 0.0)
        dis = self.inst.dis_ds
        dist = 0.0
        for t in trips:
            nodes = t[2] + [t[0]]                 # close the tour
            dist += sum(dis[nodes[i], nodes[i + 1]] for i in range(len(nodes) - 1))
        return len(trips) * TRUCK_FIXED, dist * TRUCK_UNIT, fvlt

    # ------------------------------------------------------- truck timeline
    def sat_ready(self, seq_sat):
        """sat_ready(s) = truck arrival at s + service(s) (0 if not visited)."""
        nd, ns = self.nd, self.ns
        T1 = self.inst.T1
        srv = self.service
        tf = [0.0] * len(seq_sat)
        if self.cfg.repo_compat_truck_time:
            try:
                for i in range(1, len(seq_sat)):
                    prev, cur = seq_sat[i - 1], seq_sat[i]
                    if cur < nd:
                        raise IndexError  # MATLAB: T1(.., 0 or negative) -> catch
                    if prev < nd:
                        tf[i] = tf[i - 1] + T1[prev, cur - nd]
                    else:
                        sp = prev - nd                       # wrong row on purpose
                        tf[i] = tf[i - 1] + srv[sp] + T1[sp, cur - nd]
            except IndexError:
                tf = [0.0] * len(seq_sat)
        else:
            for i in range(1, len(seq_sat)):
                prev, cur = seq_sat[i - 1], seq_sat[i]
                if cur < nd:
                    tf[i] = 0.0
                elif prev < nd:
                    tf[i] = T1[prev, cur - nd]
                else:
                    tf[i] = tf[i - 1] + srv[prev - nd] + T1[prev, cur - nd]
        ready = [0.0] * ns
        for s in range(ns):
            try:
                pos = seq_sat.index(nd + s)
                ready[s] = tf[pos] + srv[s]
            except ValueError:
                pass
        return ready

    # --------------------------------------------------------------- msecond
    def msecond(self, route2, seq_sat):
        ns = self.ns
        Emax = self.inst.E
        T2, e, srv = self.T2, self.e, self.service
        ready = self.sat_ready(seq_sat) if seq_sat else [0.0] * ns
        subs = self.subroutes(route2)
        total_E = 0.0
        c_energy = 0.0
        for s0, s1 in subs:
            sat = route2[s0]
            cus = [n for n in route2[s0:s1] if n >= ns]
            if not cus:
                continue
            prof, _ = self.payload_profile(cus)
            c1 = cus[0]
            fly1 = T2[sat][c1 - ns]
            e1 = e[c1 - ns]
            t_dep = max(ready[sat], e1 - fly1)
            t_arr = t_dep + fly1
            t_prev = max(t_arr, e1) + srv[c1]
            E = self.seg_energy(prof[0], fly1 / 60.0, 0.0)
            prev = c1
            for k in range(1, len(cus)):
                cur = cus[k]
                fly = T2[prev][cur - ns]
                t_arr = t_prev + fly
                wait = max(0.0, e[cur - ns] - t_arr)
                t_prev = t_arr + wait + srv[cur]
                E += self.seg_energy(prof[k], fly / 60.0, wait / 60.0)
                prev = cur
            s_end = self.near[prev]
            E += self.seg_energy(prof[-1], self.dis_sc[prev][s_end] / self.inst.V, 0.0)
            total_E += E
            if E > Emax + 1e-9:
                c_energy += E - Emax
        equip = len(subs) * DRONE_FIXED
        return equip, total_E * DRONE_UNIT, 0.0, c_energy

    # ---------------------------------------------------------- time_violate
    def time_violate(self, seq_sat, route2):
        ns = self.ns
        ready = self.sat_ready(seq_sat)
        subs = self.subroutes(route2)
        if not subs:
            return 0.0
        T2, e, l, srv = self.T2, self.e, self.l, self.service
        theta = self.cfg.theta
        viol = 0.0

        def run(cus, depart_floor, sat, queue_mode):
            nonlocal viol
            c1 = cus[0]
            fly1 = T2[sat][c1 - ns]
            e1, l1 = e[c1 - ns], l[c1 - ns]
            if queue_mode:
                t_arr = max(depart_floor, e1 - fly1) + fly1
            else:
                t_arr = max(depart_floor + fly1, e1)
            if t_arr > l1:
                viol += t_arr - l1
            t_prev = t_arr + srv[c1]
            for k in range(1, len(cus)):
                cur = cus[k]
                t_arr = t_prev + T2[cus[k - 1]][cur - ns]
                if t_arr > l[cur - ns]:
                    viol += t_arr - l[cur - ns]
                t_prev = max(t_arr, e[cur - ns]) + srv[cur]

        if theta <= 1e-12:
            for s0, s1 in subs:
                sat = route2[s0]
                cus = [n for n in route2[s0:s1] if n >= ns]
                if cus:
                    run(cus, ready[sat], sat, False)
            return viol

        # loading queue at each satellite (theta > 0)
        info = []
        for r, (s0, s1) in enumerate(subs):
            sat = route2[s0]
            cus = [n for n in route2[s0:s1] if n >= ns]
            fe = e[cus[0] - ns] if cus else math.inf
            info.append((sat, fe, r, cus))
        q_end = list(ready)
        for s in range(ns):
            rs = sorted([x for x in info if x[0] == s], key=lambda x: (x[1], x[2]))
            for _, _, _, cus in rs:
                if not cus:
                    continue
                units = sum(1 for c in cus if self.is_del[c])
                if units > 0:
                    load_end = max(ready[s], q_end[s]) + theta * units
                    q_end[s] = load_end
                else:
                    load_end = ready[s]
                run(cus, load_end, s, True)
        return viol

    # ------------------------------------------------------- full evaluation
    def full_eval(self, route2):
        """objectives + constraints of a complete 2nd-echelon route."""
        seq_sat, cap_sat = self.insert_sat(route2)
        eq2, en2, c_w, c_e = self.msecond(route2, seq_sat)
        eq1, en1, fv1 = self.mfirst(seq_sat, cap_sat)
        c4 = self.time_violate(seq_sat, route2)
        obj1 = eq1 + eq2
        obj2 = en1 + en2
        c5 = c_w + c_e + fv1 + c4
        return seq_sat, obj1, obj2, (c_w, c_e, fv1, c4, c5)
