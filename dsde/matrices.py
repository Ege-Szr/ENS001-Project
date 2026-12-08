from __future__ import annotations
import numpy as np


def node_table(inst):
    nd, ns, nc = inst.num_dep, inst.num_sat, inst.num_cus
    rows = []
    for i in range(nd):
        rows.append([f"depot_{i}", "depot", *inst.coord_dep[i], None, None, None, 0.0, None])
    for i in range(ns):
        rows.append([f"sat_{i}", "sat", *inst.coord_sat[i], None, None, None, float(inst.service[i]), None])
    for i in range(nc):
        rows.append([f"cust_{i}", "cust", *inst.coord_cus[i], *inst.windows0[i], float(inst.demand[ns + i] * 10),
                     float(inst.service[ns + i]), "delivery" if inst.is_delivery[i] else "pickup"])
    return rows


def matrices(inst, scale=10.0):
    xy = np.vstack([inst.coord_dep, inst.coord_sat, inst.coord_cus])
    kind = ["depot"] * inst.num_dep + ["sat"] * inst.num_sat + ["cust"] * inst.num_cus
    dist = np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(-1)) / scale
    truck_arc = np.array([[{a, b} <= {"depot", "sat"} and (a, b) != ("depot", "depot") for b in kind] for a in kind])
    drone_arc = np.array([[{a, b} <= {"sat", "cust"} and (a, b) != ("sat", "sat") for b in kind] for a in kind])
    t_truck = np.where(truck_arc, 60.0 * dist / inst.v_truck, np.nan)
    t_drone = np.where(drone_arc, 60.0 * dist / inst.V, np.nan)
    layered = np.where(truck_arc, t_truck, np.where(drone_arc, t_drone, np.nan))
    return kind, {"Distance_km": dist, "Time_Truck_min": t_truck, "Time_Drone_min": t_drone,
                  "Time_Layered_min": layered}


def write_matrices(inst, path):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        return
    nodes = node_table(inst)
    kind, mats = matrices(inst)
    ids = [r[0] for r in nodes]
    head = PatternFill("solid", fgColor="1F3B73")
    wb = Workbook()
    ws = wb.active
    ws.title = "Parameters"
    for r in [["Parameter", "Value", "Unit"], ["Coordinate scale (divisor)", 10, "coordinate / 10 = km"],
              ["Truck speed", inst.v_truck, "km/h"], ["Drone speed", inst.V, "km/h"],
              ["Hour → minute factor", 60, "min/h"], ["Instance", inst.name, inst.case_name]]:
        ws.append(r)
    ws2 = wb.create_sheet("Nodes")
    ws2.append(["ID", "Type", "x", "y", "TW start (min)", "TW end (min)", "Demand", "Service time (min)",
                "Customer type"])
    for r in nodes:
        ws2.append([float(v) if isinstance(v, np.floating) else v for v in r])
    for name, M in mats.items():
        wm = wb.create_sheet(name)
        wm.append(["ID", "Type"] + ids)
        wm.append(["", "type →"] + kind)
        for i, row in enumerate(M):
            wm.append([ids[i], kind[i]] + ["–" if not np.isfinite(v) else round(float(v), 4) for v in row])
        wm.freeze_panes = "C3"
    for w in wb.worksheets:
        for c in w[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = head
        w.column_dimensions["A"].width = 26 if w.title == "Parameters" else 12
    wb.save(path)
