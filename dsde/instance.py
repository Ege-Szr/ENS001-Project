"""Ca1 instance loading (port of ``extractdata.m`` + ``CaX_YY_ZZ_TW.Setting``).

Node numbering follows the MATLAB code but 0-based:

* depots      : 0 .. num_dep-1
* satellites  : 0 .. num_sat-1            (in the 2nd-echelon index space)
* customers   : num_sat .. num_sat+num_cus-1  ("global" 2nd-echelon index)

In the 1st-echelon index space (``dis_ds``) satellites are shifted by
``num_dep``: satellite ``s`` is node ``num_dep + s``.
"""
from __future__ import annotations

import csv
import math
import os
from dataclasses import dataclass, field

import numpy as np

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "Ca1")

# Same order as Set1 in extractdata.m (only the Ca1 part is used here).
CA1_CASES = [
    "Ca1-2,3,15", "Ca1-2,3,30", "Ca1-2,3,50", "Ca1-2,3,100",
    "Ca1-3,5,15", "Ca1-3,5,30", "Ca1-3,5,50", "Ca1-3,5,100",
    "Ca1-6,4,15", "Ca1-6,4,30", "Ca1-6,4,50", "Ca1-6,4,100",
]

# Problem class name in the repo (Ca1_23_15_TW, ...) -> CSV case + HV reference
# point (``GetOptimum`` in each problem file).
_REF_BY_NCUS = {15: (30.0, 4.0), 30: (50.0, 6.0), 50: (70.0, 8.0), 100: (90.0, 10.0)}


def problem_names():
    out = []
    for c in CA1_CASES:
        dep_sat, n = c.split("-")[1].rsplit(",", 1)
        d, s = dep_sat.split(",")
        out.append(f"Ca1_{d}{s}_{n}")
    return out


def case_of(name: str) -> str:
    """'Ca1_23_15' -> 'Ca1-2,3,15'."""
    _, ds, n = name.split("_")[:3]
    return f"Ca1-{ds[0]},{ds[1]},{n}"


@dataclass
class Instance:
    name: str
    case_name: str
    num_dep: int
    num_sat: int
    num_cus: int
    coord_dep: np.ndarray
    coord_sat: np.ndarray
    coord_cus: np.ndarray
    demand: np.ndarray          # length num_sat+num_cus, zeros for satellites
    is_delivery: np.ndarray     # length num_cus, bool
    windows0: np.ndarray        # (num_cus, 2) original hard time windows [min]
    service: np.ndarray         # length num_sat+num_cus  service time [min]
    dis_ds: np.ndarray          # (dep+sat) x (dep+sat)
    dis_sc: np.ndarray          # (sat+cus) x (sat+cus)
    fleet: np.ndarray           # [[truck cap, max trucks], [drone cap, max drones]]
    ref_point: tuple
    E: float = 550.0            # max battery [Wh]
    V: float = 10.0             # drone speed [km/h]
    v_truck: float = 30.0       # truck speed [km/h]
    T1: np.ndarray = field(default=None)   # (dep+sat) x sat, minutes
    T2: np.ndarray = field(default=None)   # (sat+cus) x cus, minutes
    nearest_sat: np.ndarray = field(default=None)  # for every 2nd-echelon node

    def __post_init__(self):
        dis_first = self.dis_ds[:, self.num_dep:]
        dis_second = self.dis_sc[:, self.num_sat:]
        self.T1 = 60.0 * dis_first / self.v_truck
        self.T2 = 60.0 * dis_second / self.V
        # MATLAB min() returns the first index on ties -> np.argmin does too.
        self.nearest_sat = np.argmin(self.dis_sc[:, : self.num_sat], axis=1)


def _f(x: str) -> float:
    return float(x) if x.strip() != "" else float("nan")


def load_instance(name: str = "Ca1_23_15", data_dir: str = DATA_DIR) -> Instance:
    case = case_of(name)
    path = os.path.join(data_dir, case + ".csv")
    with open(path, newline="") as fh:
        rows = list(csv.reader(fh))[1:]  # readtable(..., 'HeaderLines', 1)

    coords = np.array([[_f(r[0]), _f(r[1])] for r in rows])
    kind = [r[6].strip() for r in rows]
    dep_idx = [i for i, k in enumerate(kind) if k == "depot"]
    sat_idx = [i for i, k in enumerate(kind) if k == "sat"]
    cus_idx = [i for i, k in enumerate(kind) if k == "cust"]

    coord_dep, coord_sat, coord_cus = coords[dep_idx], coords[sat_idx], coords[cus_idx]
    num_dep, num_sat, num_cus = len(dep_idx), len(sat_idx), len(cus_idx)

    demand_c = np.array([_f(rows[i][4]) for i in cus_idx]) / 10.0
    is_del = np.array([rows[i][9].strip() == "delivery" for i in cus_idx])
    windows = np.array([[_f(rows[i][2]), _f(rows[i][3])] for i in cus_idx])
    # timeservice = service(sat_indices | cust_indices) -> file order (sats first)
    service = np.array([_f(rows[i][5]) for i in sorted(sat_idx + cus_idx)])

    fleet = np.zeros((2, 2))
    fleet[0, 0] = 100
    fleet[0, 1] = 3 * math.ceil(demand_c.sum() / fleet[0, 0])
    fleet[1, 0] = 10
    fleet[1, 1] = 3 * math.ceil(demand_c.sum() / fleet[1, 0])

    demand = np.concatenate([np.zeros(num_sat), demand_c])

    def pdist(a):
        return np.sqrt(((a[:, None, :] - a[None, :, :]) ** 2).sum(-1))

    dis_sc = pdist(np.vstack([coord_sat, coord_cus])) / 10.0
    dis_ds = pdist(np.vstack([coord_dep, coord_sat])) / 10.0

    n = int(name.split("_")[2])
    return Instance(
        name=name, case_name=case, num_dep=num_dep, num_sat=num_sat, num_cus=num_cus,
        coord_dep=coord_dep, coord_sat=coord_sat, coord_cus=coord_cus,
        demand=demand, is_delivery=is_del, windows0=windows, service=service,
        dis_ds=dis_ds, dis_sc=dis_sc, fleet=fleet, ref_point=_REF_BY_NCUS[n],
    )
