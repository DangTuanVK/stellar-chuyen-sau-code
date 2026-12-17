"""Mô phỏng chọn giao dịch và giá cơ sở khi quá tải, theo stellar-core v30 (commit 0e49751).

  chon(txs, gioi_han)        -- SurgePricingPriorityQueue::popTopTxs(allowGaps = true),
                                herder/SurgePricingUtils.cpp:285
  gia_co_so(...)             -- computeLaneBaseFee, herder/TxSetFrame.cpp:454; phí/thao tác
                                làm tròn xuống (computePerOpFee, TxSetFrame.cpp:231)
  phi_thu(fee, ops, base)    -- TransactionFrame::getFee khi áp dụng: min(fee, base * ops)
  phi_toi_thieu_thay_the     -- canReplaceByFee, herder/TransactionQueue.cpp:231
  phi_de_day_ra              -- computeBetterFee, herder/SurgePricingUtils.cpp:56

Mỗi giao dịch là (tên, phí bao gồm, số thao tác, có thao tác DEX). Làn 0 là làn chung, làn 1 là
làn DEX; giới hạn làn chung bao cả giao dịch DEX. Chỉ xét số thao tác, bỏ giới hạn byte.
Thứ tự bằng phí/thao tác được stellar-core phá ngẫu nhiên; các ví dụ ở đây tránh trường hợp đó.
"""

from fractions import Fraction


def chon(txs, gioi_han):
    con = list(gioi_han)
    khong_vua = [False] * len(gioi_han)
    da_chon, bo = [], []
    for t in sorted(txs, key=lambda t: Fraction(t[1], max(1, t[2])), reverse=True):
        lan = 1 if t[3] else 0
        if t[2] > con[lan] or t[2] > con[0]:
            khong_vua[lan if t[2] > con[lan] else 0] = True
            bo.append(t)
            continue
        con[0] -= t[2]
        if lan:
            con[lan] -= t[2]
        da_chon.append(t)
    return da_chon, bo, con, khong_vua


def gia_co_so(da_chon, khong_vua, base_fee, so_lan=2):
    thap = [None] * so_lan
    for t in da_chon:
        lan = 1 if t[3] else 0
        f = t[1] // max(1, t[2])
        thap[lan] = f if thap[lan] is None else min(thap[lan], f)
    thap = [x if x is not None else 2**63 - 1 for x in thap]
    base = [base_fee] * so_lan
    for lan in range(so_lan):
        if khong_vua[0]:
            base[lan] = min(thap)
        if lan and khong_vua[lan]:
            base[lan] = thap[lan]
    return thap, base


def phi_thu(fee, ops, base):
    return min(fee, base * max(1, ops))


def phi_toi_thieu_thay_the(phi_cu, ops_cu, ops_moi, k=10):
    return -(-(k * phi_cu * max(1, ops_moi)) // max(1, ops_cu))


def phi_de_day_ra(phi_ref, ops_ref, ops):
    return phi_ref * ops // ops_ref + 1


if __name__ == "__main__":
    import json
    from pathlib import Path
    T = [("T1", 1500, 3, False), ("T2", 800, 2, True), ("T3", 1200, 4, False),
         ("T4", 980, 2, True), ("T5", 310, 1, False), ("T6", 870, 3, True),
         ("T7", 250, 1, False), ("T8", 400, 2, False)]
    dc, bo, con, kv = chon(T, [10, 4])
    thap, base = gia_co_so(dc, kv, 100)
    kq = {"chon": [t[0] for t in dc], "bo": [t[0] for t in bo], "con_lai": con,
          "khong_vua": kv, "thap_nhat": thap, "gia_co_so": base,
          "phi_thu": {t[0]: phi_thu(t[1], t[2], base[1 if t[3] else 0]) for t in dc}}
    # Bài toán: thêm T9 (DEX, 1 thao tác, phí 450).
    dc9, bo9, con9, kv9 = chon(T + [("T9", 450, 1, True)], [10, 4])
    thap9, base9 = gia_co_so(dc9, kv9, 100)
    kq["them_T9"] = {"chon": [t[0] for t in dc9], "bo": [t[0] for t in bo9],
                     "khong_vua": kv9, "gia_co_so": base9,
                     "phi_thu": {t[0]: phi_thu(t[1], t[2], base9[1 if t[3] else 0]) for t in dc9}}
    kq["thay_the"] = {"1_thao_tac_phi_100": phi_toi_thieu_thay_the(100, 1, 2),
                      "3_thao_tac_phi_300": phi_toi_thieu_thay_the(300, 3, 4),
                      "2_thao_tac_phi_200": phi_toi_thieu_thay_the(200, 2, 3)}
    kq["day_ra_U1_3_thao_tac"] = phi_de_day_ra(1200, 4, 3)
    ra = Path(__file__).resolve().parent / "ket-qua"
    ra.mkdir(exist_ok=True)
    (ra / "qua-tai-mo-phong.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(kq, indent=1, ensure_ascii=False))
