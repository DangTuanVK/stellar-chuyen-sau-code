#!/usr/bin/env python3
"""Chương 6: giá khi quá tải, đẩy ra khỏi hàng đợi và cấm giao dịch, trên nút độc lập.

  STELLAR_CORE=/đường/dẫn/stellar-core python chay.py [THU_MUC_TAM] [--http 12140]

Nút độc lập đóng sổ cái thủ công, bật làn DEX 120 thao tác (stellar-core chỉ nhận
MAX_DEX_TX_OPERATIONS_IN_TX_SET bằng 0 hoặc từ 102) và được nâng cấp maxTxSetSize = 300 thao
tác. Hàng đợi giao dịch cổ điển chứa tối đa 2 x 300 = 600 thao tác
(TRANSACTION_QUEUE_SIZE_MULTIPLIER = 2).
  A. Tám giao dịch T1--T8: ví dụ của qua_tai.py phóng 30 lần (làn 300/120, mỗi giao dịch 30 lần
     số thao tác, riêng T3 100 thao tác vì một giao dịch tối đa 100), cùng phí trên mỗi thao tác.
     Đọc tập giao dịch được chọn, giá cơ sở từng thành phần và phí thu, so với mô phỏng.
  B. Sáu giao dịch U1--U6 (100 thao tác mỗi giao dịch) lấp đầy hàng đợi; V1 phí thấp bị từ chối
     kèm phí cần có; V2 trả đúng mức đó và đẩy U1 ra; U1 gửi lại bị từ chối vì bị cấm; đếm số
     sổ cái tới khi U1 được nhận lại.
Kết quả: ket-qua/qua-tai.json.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang"), str(GOC / "ch06")]

from stellar_sdk import (Asset, ChangeTrust, CreateAccount, Keypair, ManageSellOffer,  # noqa: E402
                         Payment, xdr)

import meta  # noqa: E402
import nut  # noqa: E402
import qua_tai  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

KET_QUA = GOC / "ch06" / "ket-qua"
ROOT = nut.khoa_root()


def khoa(ten):
    return Keypair.from_raw_ed25519_seed(hashlib.sha256(("stellar-chuyen-sau/ch06-" + ten).encode()).digest())


def gui_tho(h, env):
    r = nut.http(h, "tx", {"blob": env.to_xdr()})
    ra = {"status": r.get("status")}
    if "error" in r:
        tr = xdr.TransactionResult.from_xdr(r["error"])
        ra.update(ma=tr.result.code.name, fee_charged=tr.fee_charged.int64)
    return ra


def tap_giao_dich(d, so_cai):
    """Các thành phần của pha cổ điển trong tập giao dịch của sổ cái: (giá cơ sở, số giao dịch)."""
    for lcm in meta.doc(d):
        m = {0: lcm.v0, 1: lcm.v1, 2: lcm.v2}[lcm.v]
        if m.ledger_header.header.ledger_seq.uint32 != so_cai:
            continue
        gts = m.tx_set.v1_tx_set
        ph = gts.phases[0]
        ra = []
        for c in ph.v0_components:
            tc = c.txs_maybe_discounted_fee
            ra.append({"gia_co_so": tc.base_fee.int64 if tc.base_fee is not None else None,
                       "so_giao_dich": len(tc.txs),
                       "so_thao_tac": sum(len(e.v1.tx.operations) for e in tc.txs)})
        return ra
    return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12140)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch06-")
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", d, "--http",
                    str(a.http), "--peer", str(a.http + 20), "--manual-close",
                    "--them", "MAX_DEX_TX_OPERATIONS_IN_TX_SET=120"], check=True)
    m = Mang(d, a.http)
    PH = mau.ANCHORVN
    VND = mau.VND
    ten_T = ["T%d" % i for i in range(1, 9)]
    ten_U = ["U%d" % i for i in range(1, 7)] + ["V1", "V2"]
    kq = {}
    try:
        m.gui("tạo tài khoản", ROOT, [CreateAccount(PH.public_key, "100")] +
              [CreateAccount(khoa(t).public_key, "1000") for t in ten_T + ten_U])
        dex = {"T2", "T4", "T6"}
        for t in sorted(dex):
            m.gui("tin cậy VND", khoa(t), [ChangeTrust(VND)])
        # Nâng cấp: tối đa 300 thao tác mỗi tập giao dịch.
        kq["nang_cap"] = nut.http(a.http, "upgrades", {"mode": "set", "upgradetime": "1970-01-01T00:00:00Z",
                                                       "maxtxsetsize": 300})
        nut.dong_tay(a.http)
        kq["max_tx_set_size"] = nut.info(a.http)["ledger"]["maxTxSetSize"]

        # --- A. Tám giao dịch -------------------------------------------------------------
        nho = [("T1", 500, 3, False), ("T2", 400, 2, True), ("T3", 300, 4, False),
               ("T4", 490, 2, True), ("T5", 310, 1, False), ("T6", 290, 3, True),
               ("T7", 250, 1, False), ("T8", 200, 2, False)]  # (tên, phí/thao tác, thao tác, DEX)
        T = [(t, f * (100 if t == "T3" else 30 * n), 100 if t == "T3" else 30 * n, x)
             for t, f, n, x in nho]
        bam, gui_A = {}, {}
        for ten, fee, ops, la_dex in T:
            k = khoa(ten)
            if la_dex:
                o = [ManageSellOffer(Asset.native(), VND, "0.0001", "1") for _ in range(ops)]
            else:
                o = [Payment(ROOT.public_key, Asset.native(), "0.0001") for _ in range(ops)]
            tx = m.dung(k, o, phi=fee // ops)
            assert tx.transaction.fee == fee
            tx.sign(k)
            bam[ten] = tx.hash_hex()
            gui_A[ten] = gui_tho(a.http, tx)
        so_cai_1 = nut.info(a.http)["ledger"]["num"] + 1
        nut.dong_tay(a.http)
        nut.dong_tay(a.http)
        A = {"gui": gui_A, "so_cai_dau": so_cai_1,
             "ket_qua": {t: {k: v for k, v in meta.ket_qua(d, bam[t]).items() if k != "thao_tac"}
                         for t in ten_T},
             "tap_giao_dich": {so_cai_1: tap_giao_dich(d, so_cai_1),
                               so_cai_1 + 1: tap_giao_dich(d, so_cai_1 + 1)}}
        dc, bo, _, kv = qua_tai.chon(T, [300, 120])
        _, base = qua_tai.gia_co_so(dc, kv, 100)
        A["mo_phong"] = {"chon": [t[0] for t in dc], "gia_co_so": base,
                         "phi_thu": {t[0]: qua_tai.phi_thu(t[1], t[2], base[1 if t[3] else 0]) for t in dc}}
        A["khop_mo_phong"] = all(
            A["ket_qua"][t]["so_cai"] == so_cai_1 and A["ket_qua"][t]["phi_thu"] == A["mo_phong"]["phi_thu"][t]
            for t in A["mo_phong"]["chon"]) and all(A["ket_qua"][t]["so_cai"] == so_cai_1 + 1 for t in
                                                    ("T3", "T6", "T8"))
        with open(Path(d) / "nut.log") as f:
            A["nhat_ky_surge"] = [re.sub(r"^.*?\[", "[", x.strip()) for x in f if "surge pricing" in x]
        kq["A"] = A

        # --- B. Đẩy ra và cấm --------------------------------------------------------------
        B = {"gui": {}}
        txU = {}
        for i, ten in enumerate(ten_U[:6]):
            k = khoa(ten)
            tx = m.dung(k, [Payment(ROOT.public_key, Asset.native(), "0.0001")] * 100, phi=300 + 10 * i)
            tx.sign(k)
            txU[ten] = tx
            B["gui"][ten] = gui_tho(a.http, tx)
        k = khoa("V1")
        v1 = m.dung(k, [Payment(ROOT.public_key, Asset.native(), "0.0001")] * 100, phi=250)
        v1.sign(k)
        B["gui"]["V1"] = gui_tho(a.http, v1)
        can = B["gui"]["V1"].get("fee_charged")
        k = khoa("V2")
        v2 = m.dung(k, [Payment(ROOT.public_key, Asset.native(), "0.0001")] * 100, phi=1)
        v2.transaction.fee = can
        v2.sign(k)
        B["gui"]["V2 (phí %d)" % can] = gui_tho(a.http, v2)
        B["gui"]["U1 gửi lại"] = gui_tho(a.http, txU["U1"])
        B["mo_phong_phi_de_day_ra"] = qua_tai.phi_de_day_ra(30000, 100, 100)
        # Đóng từng sổ cái và gửi lại U1 sau mỗi lần.
        lan = []
        so_cai_cam = nut.info(a.http)["ledger"]["num"]
        for n in range(1, 16):
            nut.dong_tay(a.http)
            r = gui_tho(a.http, txU["U1"])
            lan.append({"so_cai_da_dong": n, **r})
            if r["status"] == "PENDING":
                break
        B["so_cai_luc_cam"] = so_cai_cam
        B["gui_lai_U1_sau_moi_so_cai"] = lan
        nut.dong_tay(a.http)
        def gon(r):
            return {k: r[k] for k in ("so_cai", "ma", "phi_thu")} if r else None
        B["ket_qua"] = {t: gon(meta.ket_qua(d, txU[t].hash_hex())) for t in txU}
        B["ket_qua"]["V2"] = gon(meta.ket_qua(d, v2.hash_hex()))
        B["tap_giao_dich"] = {n: tap_giao_dich(d, n) for n in range(so_cai_cam + 1, so_cai_cam + 4)}
        kq["B"] = B

        KET_QUA.mkdir(parents=True, exist_ok=True)
        (KET_QUA / "qua-tai.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
        print(json.dumps(kq, indent=1, ensure_ascii=False))
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d])


if __name__ == "__main__":
    main()
