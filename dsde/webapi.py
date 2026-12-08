from __future__ import annotations
import json
import math
import numpy as np
from .algorithm import DSDEConfig, run_dsde
from .evaluation import EvalConfig
from .instance import load_instance
from .matrices import matrices, node_table
from .problem import DSDEProblem


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(o) else None
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    return o


def instance_json(name):
    inst = load_instance(name)
    kind, mats = matrices(inst)
    out = {
        "name": name, "case": inst.case_name, "nd": inst.num_dep, "ns": inst.num_sat, "nc": inst.num_cus,
        "dep": inst.coord_dep, "sat": inst.coord_sat, "cus": inst.coord_cus,
        "demand": inst.demand[inst.num_sat:], "delivery": [bool(v) for v in inst.is_delivery],
        "windows": inst.windows0, "nodes": node_table(inst), "kind": kind,
        "ref": list(inst.ref_point), "E": inst.E, "fleet": inst.fleet,
        "matrices": {k: np.round(v, 3) for k, v in mats.items()},
    }
    return json.dumps(_clean(out))


def _details(prob, r):
    ev, ns, nd = prob.ev, prob.inst.num_sat, prob.inst.num_dep
    ev.set_windows(prob.inst.windows0)
    drones = []
    for k, (s0, s1) in enumerate(ev.subroutes(r["route2"])):
        seg = r["route2"][s0:s1]
        ok, E, _ = ev.eval_subroute(seg)
        cus = [n - ns for n in seg[1:]]
        drones.append({"sat": seg[0], "cus": cus, "end": r["end_sat"][k],
                       "load": float(sum(prob.inst.demand[ns + c] for c in cus)),
                       "energy": E if ok else None})
    trucks, cur = [], None
    for n in r["seq_sat"]:
        if n < nd:
            cur = {"dep": n, "sats": []}
            trucks.append(cur)
        else:
            cur["sats"].append(n - nd)
    return {"trucks": trucks, "drones": drones}


def run_json(name, method="reloc", N=20, maxFE=2000, seed=1000, de_params="repo", theta=0.0, progress=None):
    rng = np.random.default_rng(int(seed))
    prob = DSDEProblem(name, maxFE=int(maxFE), rng=rng, eval_cfg=EvalConfig(theta=float(theta)),
                      ls_method=method, ls_seed=int(seed) + 7)
    res = run_dsde(prob, DSDEConfig(N=int(N), maxFE=int(maxFE), de_params=de_params), rng,
                   on_gen=(lambda g, fe, mx, hv: progress(fe, mx, hv)) if progress else None)
    arch = res.archive
    sols, seen = [], set()
    order = np.lexsort((arch.tobjs[:, 1], arch.tobjs[:, 0])) if len(arch) else []
    for i in order:
        key = tuple(np.round(arch.tobjs[i], 6))
        if key in seen:
            continue
        seen.add(key)
        sols.append({"f1": arch.tobjs[i, 0], "f2": arch.tobjs[i, 1], **_details(prob, arch.routes[i])})
    pop = res.population.true_view()
    cloud = [[float(a), float(b), bool(np.all(c <= 0))] for (a, b), c in zip(pop.objs, pop.cons)]
    out = {"instance": name, "method": method, "seed": seed, "N": N, "maxFE": maxFE,
           "hv": res.hv_population, "hv_archive": res.hv_archive, "runtime": res.runtime,
           "ls_gain": float(np.mean(prob.decoder.ls_gain)) if prob.decoder.ls_gain else 0.0,
           "solutions": sols, "population": cloud,
           "history": {"gen": res.history["gen"], "hv": res.history["hv"], "cv": res.history["cv"],
                       "eps": res.history["eps"], "n_archive": res.history["n_archive"]}}
    return json.dumps(_clean(out))
