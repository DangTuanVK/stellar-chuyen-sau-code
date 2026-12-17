#!/usr/bin/env python3
"""Các ví dụ tính tay của Chương 5, tính bằng dex.py. Kết quả: ket-qua/vi-du.json."""

import json
from pathlib import Path

import dex
from dex import INT64_MAX as M, NORMAL, SEND, RECV

kq = {}

# Lệnh của Bob trong sổ: bán 100 X, giá {3,2} (Y cho 1 X). Alice bán Y lấy X.
for y in (10, 11):
    wr, ss, ws = dex.exchange_v10_tho(3, 2, 100, M, y, M)
    kq[f"alice_ban_{y}_Y"] = {
        "truoc_nguong": [wr, ss], "wheatStays": ws,
        "lhs": 100 * 3 * wr, "rhs": 100 * 2 * ss, "cap": 3 * wr,
        "sau_nguong": list(dex.exchange_v10(3, 2, 100, M, y, M)[:2])}
# Lượng Y nhỏ nhất (1..200) bị ngưỡng chặn, và mọi lượng bị chặn trong khoảng đó.
bi_chan = [y for y in range(1, 201) if dex.exchange_v10(3, 2, 100, M, y, M)[0] == 0]
kq["bi_chan_1_200"] = bi_chan

# Lệnh 1 stroop X giá {1,50000} gặp người bán 100 Y.
kq["lenh_1_stroop"] = list(dex.exchange_v10(1, 50000, 1, M, 100, M))

# Lệnh bán 100 Y giá {1,3} không khớp ai: lượng lưu.
kq["adjust_100_gia_1_3"] = dex.adjust_offer(1, 3, 100, M)

# Ba chế độ làm tròn, giá {2,3}, maxWheatSend 150, maxWheatReceive 101.
kq["ba_che_do"] = {
    NORMAL: list(dex.exchange_v10(2, 3, 150, 101, M, M, NORMAL)[:2]),
    RECV: list(dex.exchange_v10(2, 3, 150, 101, M, M, RECV)[:2]),
    SEND + " (maxSheepSend 70)": list(dex.exchange_v10(2, 3, 150, M, 70, M, SEND)[:2])}

# Lệnh mua 100 X trả bằng Y, giá 3/2 Y cho 1 X: giá lưu {2,3}, lượng bán Y lưu.
kq["lenh_mua"] = {"gia_luu": [2, 3], "luong_luu": dex.adjust_offer(2, 3, M, 100)}

# Nhóm thanh khoản 10000/20000, phí 30 bps.
ok, x, y = dex.doi_voi_nhom(10000, 1000, 20000, M, 30, SEND)
ok0, _, y0 = dex.doi_voi_nhom(10000, 1000, 20000, M, 0, SEND)
ok2, x2, y2 = dex.doi_voi_nhom(10000, M, 20000, 1000, 30, RECV)
_, x20, _ = dex.doi_voi_nhom(10000, M, 20000, 1000, 0, RECV)
kq["nhom"] = {
    "strict_send_1000": y, "strict_send_1000_khong_phi": y0,
    "bat_bien_co_phi": (10000 * 10000 + 9970 * 1000) * (20000 - y),  # nhân 10000 cho nguyên
    "XY_nhan_10000": 10000 * 10000 * 20000,
    "tich_moi": (10000 + 1000) * (20000 - y),
    "strict_receive_1000": x2, "strict_receive_1000_khong_phi": x20}

# Nạp, rút.
T0 = dex.nap_nhom_rong(10000, 20000)
s, a, b = dex.nap_nhom(10000, 20000, T0, 1000, 3000)
rA, rB, T = 10000 + a, 20000 + b, T0 + s
kq["nap_rut"] = {"co_phan_dau": T0, "nap_them": [s, a, b], "du_tru": [rA, rB], "tong_co_phan": T,
                 "rut": [dex.rut_nhom(s, T, rA), dex.rut_nhom(s, T, rB)]}

# Chọn sổ lệnh hay nhóm: strict send 1000 A; sổ lệnh có một lệnh bán 5000 B giá n/d (A cho 1 B).
chon = []
for n, d in ((1, 2), (11, 20), (5, 9), (3, 5)):
    so = dex.exchange_v10(n, d, 5000, M, 1000, M, SEND)
    chon.append({"gia": [n, d], "so_lenh": so[0], "nhom": y,
                 "chon": "sổ lệnh" if 1000 * so[0] > y * so[1] else "nhóm"})
kq["chon_san"] = chon

ra = Path(__file__).resolve().parent / "ket-qua"
ra.mkdir(exist_ok=True)
(ra / "vi-du.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
print(json.dumps(kq, indent=1, ensure_ascii=False))
