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
    t_truck = 60.0 * dist / inst.v_truck
    t_drone = 60.0 * dist / inst.V
    layered = np.full(dist.shape, np.nan)
    for i, a in enumerate(kind):
        for j, b in enumerate(kind):
            if (a == "depot" and b in ("depot", "cust")) or (a == "cust" and b == "depot"):
                continue
            layered[i, j] = t_drone[i, j] if "cust" in (a, b) else t_truck[i, j]
    return kind, {"Mesafe_km": dist, "Sure_Kamyon_dk": t_truck, "Sure_Drone_dk": t_drone,
                  "Sure_Kademeli_dk": layered}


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
    ws.title = "Parametreler"
    for r in [["Parametre", "Değer", "Birim"], ["Koordinat ölçeği (bölen)", 10, "koordinat / 10 = km"],
              ["Kamyon hızı", inst.v_truck, "km/sa"], ["Drone hızı", inst.V, "km/sa"],
              ["Saat → dakika çarpanı", 60, "dk/sa"], ["Örnek", inst.name, inst.case_name]]:
        ws.append(r)
    ws2 = wb.create_sheet("Dugumler")
    ws2.append(["ID", "Tip", "x", "y", "TW başlangıç (dk)", "TW bitiş (dk)", "Talep", "Servis süresi (dk)",
                "Müşteri tipi"])
    for r in nodes:
        ws2.append([float(v) if isinstance(v, np.floating) else v for v in r])
    for name, M in mats.items():
        wm = wb.create_sheet(name)
        wm.append(["ID", "Tip"] + ids)
        wm.append(["", "tip →"] + kind)
        for i, row in enumerate(M):
            wm.append([ids[i], kind[i]] + ["–" if not np.isfinite(v) else round(float(v), 4) for v in row])
        wm.freeze_panes = "C3"
    for w in wb.worksheets:
        for c in w[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = head
        w.column_dimensions["A"].width = 26 if w.title == "Parametreler" else 12
    wb.save(path)
