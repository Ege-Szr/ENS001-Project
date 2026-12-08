from __future__ import annotations
import csv
import math
import os
from dataclasses import dataclass, field
import numpy as np

DATA_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
CATEGORIES = [f"{g}{k}" for g in ("Ca", "Cb", "Cc", "Cd") for k in range(1, 6)]
_LAYOUTS = [("2,3", "23"), ("3,5", "35"), ("6,4", "64")]
_SIZES = ["15", "30", "50", "100"]


_REF_BY_NCUS = {15: (30.0, 4.0), 30: (50.0, 6.0), 50: (70.0, 8.0), 100: (90.0, 10.0)}


def problem_names(categories=None):
    cats = categories or CATEGORIES
    return [f"{c}_{ds}_{n}" for c in cats for _, ds in _LAYOUTS for n in _SIZES]


def category_of(name: str) -> str:
    return name.split("_")[0]


def case_of(name: str) -> str:
    cat, ds, n = name.split("_")[:3]
    return f"{cat}-{ds[0]},{ds[1]},{n}"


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
    demand: np.ndarray          
    is_delivery: np.ndarray     
    windows0: np.ndarray        
    service: np.ndarray         
    dis_ds: np.ndarray         
    dis_sc: np.ndarray          
    fleet: np.ndarray           
    ref_point: tuple
    E: float = 550.0            
    V: float = 10.0             
    v_truck: float = 30.0       
    T1: np.ndarray = field(default=None)   
    T2: np.ndarray = field(default=None)   
    nearest_sat: np.ndarray = field(default=None)  

    def __post_init__(self):
        dis_first = self.dis_ds[:, self.num_dep:]
        dis_second = self.dis_sc[:, self.num_sat:]
        self.T1 = 60.0 * dis_first / self.v_truck
        self.T2 = 60.0 * dis_second / self.V
        self.nearest_sat = np.argmin(self.dis_sc[:, : self.num_sat], axis=1)


def _f(x: str) -> float:
    return float(x) if x.strip() != "" else float("nan")


def load_instance(name: str = "Ca1_23_15", data_dir: str | None = None) -> Instance:
    case = case_of(name)
    path = os.path.join(data_dir or os.path.join(DATA_ROOT, category_of(name)), case + ".csv")
    with open(path, newline="") as fh:
        rows = list(csv.reader(fh))[1:]  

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
