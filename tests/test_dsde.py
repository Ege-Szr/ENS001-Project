import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dsde.algorithm import DSDEConfig, run_dsde
from dsde.instance import load_instance, problem_names
from dsde.problem import DSDEProblem


def test_all_instances_load():
    for name in problem_names():
        inst = load_instance(name)
        n_cus = int(name.split("_")[2])
        assert inst.num_cus == n_cus
        assert (inst.num_dep, inst.num_sat) == tuple(int(c) for c in name.split("_")[1])


def test_decoder_strict_windows_matches_paper_table6():
    p = DSDEProblem("Ca1_23_15", rng=np.random.default_rng(1))
    p.ev.set_windows(p.inst.windows0)
    o1, o2, cons, routes = p.decoder.decode(np.full(10, 0.5))
    assert abs(o1 - 25.94) < 1e-6 and sum(cons) == 0
    served = sorted(n for n in routes["route2"] if n >= p.inst.num_sat)
    assert served == list(range(p.inst.num_sat, p.inst.num_sat + p.inst.num_cus))


def test_short_dsde_run():
    p = DSDEProblem("Ca1_23_15", rng=np.random.default_rng(0))
    res = run_dsde(p, DSDEConfig(N=20, maxFE=2000))
    assert len(res.archive) > 0
    assert np.all(res.archive.tcons <= 0)
    assert abs(res.hv_population - 0.1358) < 0.01


def test_time_matrices_use_allowed_arcs():
    from dsde.matrices import matrices
    kind, M = matrices(load_instance("Ca1_35_30"))
    k = np.array(kind)
    def sub(name, a, b):
        return M[name][np.ix_(k == a, k == b)]
    assert np.isfinite(sub("Time_Truck_min", "depot", "sat")).all() and np.isfinite(sub("Time_Truck_min", "sat", "sat")).all()
    assert np.isnan(sub("Time_Truck_min", "sat", "cust")).all() and np.isnan(sub("Time_Truck_min", "cust", "cust")).all()
    assert np.isfinite(sub("Time_Drone_min", "sat", "cust")).all() and np.isfinite(sub("Time_Drone_min", "cust", "cust")).all()
    assert np.isnan(sub("Time_Drone_min", "depot", "sat")).all() and np.isnan(sub("Time_Drone_min", "sat", "sat")).all()
    assert np.isfinite(M["Distance_km"]).all()


if __name__ == "__main__":
    for f in [test_all_instances_load, test_decoder_strict_windows_matches_paper_table6, test_short_dsde_run,
              test_time_matrices_use_allowed_arcs]:
        f()
        print("ok", f.__name__)


def test_ls_neighbors_keep_customers():
    import numpy as np
    from dsde.local_search import neighbor
    rng = np.random.default_rng(0)
    route = [0, 3, 4, 5, 1, 6, 7, 2, 8]
    for k in range(1, 6):
        for _ in range(50):
            new, ok = neighbor(route, 3, k, rng)
            assert sorted(n for n in new if n >= 3) == [3, 4, 5, 6, 7, 8]
            assert new[0] < 3
