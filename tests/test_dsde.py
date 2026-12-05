"""Quick checks: python -m pytest -q  (or python tests/test_dsde.py)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dsde.algorithm import DSDEConfig, run_dsde  # noqa: E402
from dsde.instance import load_instance, problem_names  # noqa: E402
from dsde.problem import Ca1Problem  # noqa: E402


def test_all_ca1_instances_load():
    for name in problem_names():
        inst = load_instance(name)
        n_cus = int(name.split("_")[2])
        assert inst.num_cus == n_cus
        assert (inst.num_dep, inst.num_sat) == tuple(int(c) for c in name.split("_")[1])


def test_decoder_strict_windows_matches_paper_table6():
    # Table 6 of the paper: DSDE/Gurobi on Ca1_23_15 -> f1 = 25.9 (1 truck + 4 drones)
    p = Ca1Problem("Ca1_23_15", rng=np.random.default_rng(1))
    p.ev.set_windows(p.inst.windows0)
    o1, o2, cons, routes = p.decoder.decode(np.full(10, 0.5))
    assert abs(o1 - 25.94) < 1e-6 and sum(cons) == 0
    served = sorted(n for n in routes["route2"] if n >= p.inst.num_sat)
    assert served == list(range(p.inst.num_sat, p.inst.num_sat + p.inst.num_cus))


def test_short_dsde_run():
    p = Ca1Problem("Ca1_23_15", rng=np.random.default_rng(0))
    res = run_dsde(p, DSDEConfig(N=20, maxFE=2000))
    assert len(res.archive) > 0
    assert np.all(res.archive.tcons <= 0)
    # authors' repo result for this instance: HV = 0.1358 +- 0.0002
    assert abs(res.hv_population - 0.1358) < 0.01


if __name__ == "__main__":
    for f in [test_all_ca1_instances_load, test_decoder_strict_windows_matches_paper_table6, test_short_dsde_run]:
        f()
        print("ok", f.__name__)
