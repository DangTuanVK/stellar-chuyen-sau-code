#!/usr/bin/env python3
"""Các ví dụ của Chương 7, tính bằng fba.py và qic.py. Kết quả: ket-qua/fba.json."""
import json
from itertools import combinations
from pathlib import Path

import fba
import qic
from fba import Q, UINT64_MAX

N4 = ["A", "B", "C", "D"]
VD = {
    "VD1": {n: Q(3, N4) for n in N4},
    "VD2": {"v1": Q(3, ["v1", "v2", "v3"]), **{n: Q(3, ["v2", "v3", "v4"]) for n in ("v2", "v3", "v4")}},
    "VD3": {n: Q(2, N4) for n in N4},
    "VD4": {**{n: Q(2, ["v1", "v2", "v3"]) for n in ("v1", "v2", "v3")},
            **{n: Q(2, ["v4", "v5", "v6"]) for n in ("v4", "v5", "v6")}},
}
GIA_TRI5 = [("x1", "x.org", "HIGH"), ("x2", "x.org", "HIGH"), ("x3", "x.org", "HIGH"),
            ("y1", "y.org", "HIGH"), ("y2", "y.org", "HIGH"), ("y3", "y.org", "HIGH"),
            ("z1", "z.org", "MEDIUM")]
Q5 = fba.generate_qset(GIA_TRI5)
VD["VD5"] = {v[0]: Q5 for v in GIA_TRI5}
GIA_TRI5B = [(f"{o}{k}", f"{o}.org", "HIGH") for o in "wxy" for k in (1, 2, 3)] + [("z1", "z.org", "MEDIUM")]
Q5B = fba.generate_qset(GIA_TRI5B)
VD["VD5b"] = {v[0]: Q5B for v in GIA_TRI5B}
N5 = ["A", "B", "C", "D", "E"]
VD["BT5_3"] = {n: Q(3, N5) for n in N5}
VD["BT5_2"] = {n: Q(2, N5) for n in N5}
VD7 = {n: Q(3, N4) for n in N4}
VD7["E"] = Q(2, ["A", "B", "E"])
VD7["F"] = None
VD["VD7"] = VD7
# VD8: A, B đều cần F trong lát, F không công bố quorum set: mạng không có quorum nào.
VD["VD8"] = {"A": Q(2, ["A", "F"]), "B": Q(2, ["B", "F"]), "F": None}


def ds(x):
    return [sorted(s) for s in x]


def phan_tich(ten, qmap):
    co = {n: q for n, q in qmap.items() if q is not None}
    qs = fba.enumerate_quorums(co)
    mins = fba.minimal(qs)
    roi = [(sorted(a), sorted(b)) for a, b in combinations(qs, 2) if not (a & b)]
    univ = sorted(co)
    r = {"qset": {n: repr(q) for n, q in qmap.items()},
         "so_quorum": len(qs), "quorum_toi_thieu": ds(mins),
         "giao_quorum": not roi, "cap_roi_dau_tien": roi[0] if roi else None,
         "v_blocking_toi_thieu": {n: [list(b) for b in fba.min_vblocking(co[n], univ)] for n in univ},
         "sane_chat": {n: fba.is_sane(q, True)[1] for n, q in co.items()},
         "sane_long": {n: fba.is_sane(q, False)[1] for n, q in co.items()}}
    c = qic.QIC(qmap)
    ok, sccs = c.enjoys()
    r["qic"] = {"giao_quorum": ok, "tach": c.split, "scc": ds(sccs), "thong_ke": c.stats, "vet": c.vet}
    if ok and ten in ("VD1", "VD5", "VD5b", "VD7", "BT5_3"):
        r["nhom_critical"] = qic.criticality(qmap)
    return r


kq = {ten: phan_tich(ten, qm) for ten, qm in VD.items()}
kq["VD1"]["tat_ca_quorum"] = ds(fba.enumerate_quorums(VD["VD1"]))
kq["VD1"]["isQuorum_A_nghe_ABC"] = fba.is_quorum_local(Q(3, N4), VD["VD1"], ["A", "B", "C"])
kq["VD1"]["isQuorum_A_nghe_AB"] = fba.is_quorum_local(Q(3, N4), VD["VD1"], ["A", "B"])
kq["VD2"]["tat_ca_quorum"] = ds(fba.enumerate_quorums(VD["VD2"]))

# Trọng số kiểu cũ (SCPDriver::getNodeWeight) tại A sau normalizeQSet(q, bỏ A).
qA = fba.normalize(Q(3, N4), remove="A")
kq["trong_so_VD1"] = {"qset_bo_A": repr(qA),
                      "B": fba.get_node_weight("B", qA), "B_ti_le": fba.get_node_weight("B", qA) / UINT64_MAX,
                      "A_cuc_bo": fba.get_node_weight("A", qA, True)}
kq["trong_so_VD5"] = {n: fba.get_node_weight(n, Q5) / UINT64_MAX for n in ("x1", "y1", "z1")}
kq["trong_so_VD5b_cu"] = {n: fba.get_node_weight(n, Q5B) / UINT64_MAX for n in ("w1", "x1", "z1")}
# Trọng số theo chất lượng (Config::setValidatorWeightConfig) cho VD5b: 3 tổ chức HIGH + 1 MEDIUM.
w_high = UINT64_MAX
w_med = w_high // ((3 + 1) * 10)
kq["trong_so_VD5b_chat_luong"] = {"HIGH": w_high, "MEDIUM": w_med, "MEDIUM_ti_le": w_med / UINT64_MAX,
                                  "x1": (w_high // 3) / UINT64_MAX, "z1": (w_med // 1) / UINT64_MAX}
# Ngưỡng mặc định.
kq["nguong_mac_dinh"] = {n: {"SIMPLE_MAJORITY": fba.default_threshold(Q(0, list(range(n))), "SIMPLE_MAJORITY"),
                             "BFT": fba.default_threshold(Q(0, list(range(n))), "BFT"),
                             "ALL_REQUIRED": fba.default_threshold(Q(0, list(range(n))), "ALL_REQUIRED"),
                             "THRESHOLD_PERCENT_67": fba.percent_threshold(n)}
                         for n in range(1, 8)}
# Bài toán 2: VD5b chịu được bao nhiêu nút ngừng (vét cạn: phần còn lại có chứa quorum không).
def con_song(qmap, hong):
    U = set(qmap) - set(hong)
    while True:
        f = {n for n in U if fba.is_slice(qmap[n], U)}
        if f == U:
            return bool(U)
        U = f


kq["VD5b_chiu_loi"] = {f: {"luon_song": all(con_song(VD["VD5b"], B) for B in combinations(sorted(VD["VD5b"]), f)),
                           "co_cach_song": any(con_song(VD["VD5b"], B) for B in combinations(sorted(VD["VD5b"]), f))}
                       for f in range(1, 7)}
qx1 = fba.normalize(Q5B, remove="x1")
kq["trong_so_VD5b_tai_x1"] = {"qset": repr(qx1), "x2": fba.get_node_weight("x2", qx1) / UINT64_MAX,
                              "w1": fba.get_node_weight("w1", qx1) / UINT64_MAX}
kq["Q5"] = repr(Q5)
kq["Q5B"] = repr(Q5B)

if __name__ == "__main__":
    ra = Path(__file__).resolve().parent / "ket-qua"
    ra.mkdir(exist_ok=True)
    (ra / "fba.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
    for ten in VD:
        r = kq[ten]
        print(ten, "quorum:", r["so_quorum"], "tối thiểu:", len(r["quorum_toi_thieu"]), "giao:", r["giao_quorum"],
              "qic:", r["qic"]["giao_quorum"], r["qic"]["thong_ke"], r.get("nhom_critical"))
    print(kq["Q5"], kq["Q5B"])
    print(json.dumps(kq["nguong_mac_dinh"]))
