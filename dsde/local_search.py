from __future__ import annotations
import math
import numpy as np

TOL = 1e-9


def _split(route, ns):
    pos = [i for i, n in enumerate(route) if n < ns]
    out = []
    for k, s in enumerate(pos):
        e = pos[k + 1] if k + 1 < len(pos) else len(route)
        out.append(list(route[s:e]))
    return out


def _join(R):
    return [n for r in R if len(r) > 1 for n in r]


def neighbor(route, ns, k, rng):
    R = _split(route, ns)
    nR = len(R)
    lens = [len(r) - 1 for r in R]
    if k in (1, 2, 3):
        cand = [i for i, L in enumerate(lens) if L >= 2]
        if not cand:
            return route, False
        r = cand[rng.integers(len(cand))]
        cus = R[r][1:]
        n = len(cus)
        if k == 1:
            node = cus.pop(rng.integers(n))
            cus.insert(rng.integers(n), node)
        elif k == 2:
            i, j = rng.choice(n, 2, replace=False)
            cus[i], cus[j] = cus[j], cus[i]
        else:
            i, j = sorted(rng.choice(n, 2, replace=False))
            cus[i:j + 1] = cus[i:j + 1][::-1]
        R[r] = [R[r][0]] + cus
    elif k == 4:
        if nR < 2:
            return route, False
        a, b = rng.choice(nR, 2, replace=False)
        ca = R[a][1:]
        node = ca.pop(rng.integers(len(ca)))
        cb = R[b][1:]
        cb.insert(rng.integers(len(cb) + 1), node)
        R[a] = [R[a][0]] + ca
        R[b] = [R[b][0]] + cb
    elif k == 5:
        if nR < 2:
            return route, False
        a, b = rng.choice(nR, 2, replace=False)
        i = 1 + rng.integers(lens[a])
        j = 1 + rng.integers(lens[b])
        R[a][i], R[b][j] = R[b][j], R[a][i]
    else:
        raise ValueError(f"unknown neighbourhood k={k}")
    new = _join(R)
    return new, new != list(route)


def evaluate(ev, route):
    seq_sat, o1, o2, cons = ev.full_eval(route)
    return {"route": route, "seq_sat": seq_sat, "o1": o1, "o2": o2, "cons": cons}


def is_better(A, B):
    ca, cb = A["cons"][4], B["cons"][4]
    return ca < cb - TOL or (abs(ca - cb) <= TOL and A["o1"] + A["o2"] < B["o1"] + B["o2"] - TOL)


def ls_sa(S0, ev, ns, max_eval, rng, p_worse=0.05, t_ratio=1e-3):
    K = 5
    F0 = max(S0["o1"] + S0["o2"], np.finfo(float).eps)
    T = -(p_worse * F0) / math.log(0.5)
    alpha = t_ratio ** (1 / max(max_eval, 1))
    cur = best = S0
    n_eval = guard = 0
    while n_eval < max_eval and guard < 20 * max_eval:
        guard += 1
        cand, ok = neighbor(cur["route"], ns, int(rng.integers(1, K + 1)), rng)
        if not ok:
            continue
        S = evaluate(ev, cand)
        n_eval += 1
        if is_better(S, cur):
            cur = S
        elif S["cons"][4] <= cur["cons"][4] + TOL:
            delta = (S["o1"] + S["o2"]) - (cur["o1"] + cur["o2"])
            if rng.random() < math.exp(-delta / T):
                cur = S
        if is_better(cur, best):
            best = cur
        T *= alpha
    return best


def ls_vns(S0, ev, ns, max_eval, rng, l_max=5):
    K = 5
    best = S0
    n_eval = guard = 0
    while n_eval < max_eval and guard < 20 * max_eval:
        k = 1
        while k <= K and n_eval < max_eval and guard < 20 * max_eval:
            guard += 1
            ok = False
            for _ in range(10):
                cand, ok = neighbor(best["route"], ns, k, rng)
                if ok:
                    break
            if not ok:
                k += 1
                continue
            S1 = evaluate(ev, cand)
            n_eval += 1
            fails = 0
            while fails < l_max and n_eval < max_eval:
                c2, ok2 = neighbor(S1["route"], ns, int(rng.integers(1, 4)), rng)
                if not ok2:
                    fails += 1
                    continue
                S2 = evaluate(ev, c2)
                n_eval += 1
                if is_better(S2, S1):
                    S1, fails = S2, 0
                else:
                    fails += 1
            if is_better(S1, best):
                best, k = S1, 1
            else:
                k += 1
    return best
