#!/usr/bin/env python3
"""Chương 1: một khoản thanh toán trên nút độc lập, và một lần bỏ phiếu nâng cấp.

  STELLAR_CORE=/đường/dẫn/stellar-core python chay.py [THU_MUC_TAM] [--http 11800]

1. Dựng nút độc lập đóng sổ cái thủ công (RUN_STANDALONE + MANUAL_CLOSE), nâng lên
   giao thức 30 (code/mang/nut.py).
2. Tài khoản gốc tạo tài khoản Alice và Bob, mỗi tài khoản 1000 XLM.
3. Alice gửi T_pay (10 XLM cho Bob, phí 100 stroop, memo "hi"; code/thuvien/mau.py).
   Ghi info của nút, số dư hai bên trước và sau, phí thực thu.
4. Hẹn nâng cấp basefee=200, đóng một sổ cái, đọc lại info.ledger.baseFee.

Kết quả: ../ket-qua/thanh-toan.json, ../ket-qua/nang-cap.json.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]          # thư mục code/
sys.path[:0] = [str(GOC), str(GOC / "mang")]

from stellar_sdk import Account, TransactionBuilder  # noqa: E402

import nut  # noqa: E402
from thuvien import mau  # noqa: E402

KET_QUA = GOC / "ch01" / "ket-qua"


def gon_info(i):
    """Các trường của /info dùng trong sách."""
    return {
        "build": i["build"],
        "protocol_version": i["protocol_version"],
        "state": i["state"],
        "ledger": {k: i["ledger"][k] for k in ("num", "version", "baseFee", "baseReserve",
                                              "maxTxSetSize", "closeTime", "hash")},
    }


def so_du(cong_q, dia_chi):
    return nut.so_du_tai_khoan(cong_q, dia_chi)[0]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=11800)
    a = p.parse_args()
    thu_muc = a.thu_muc or tempfile.mkdtemp(prefix="ch01-")
    h, q = a.http, a.http + 1

    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", thu_muc,
                    "--http", str(h), "--peer", str(h + 20), "--manual-close"], check=True)
    try:
        # (2) Gốc tạo tài khoản Alice và Bob trong một giao dịch hai thao tác.
        goc = nut.khoa_root()
        seq_goc, _ = nut.seq_tai_khoan(q, goc.public_key)
        tx = (TransactionBuilder(Account(goc.public_key, seq_goc), nut.PASSPHRASE, base_fee=100)
              .append_create_account_op(mau.ALICE.public_key, "1000")
              .append_create_account_op(mau.BOB.public_key, "1000")
              .add_time_bounds(0, 0).build())
        tx.sign(goc)
        tao = nut.gui_tx(h, q, tx.to_xdr(), dong_thu_cong=True)

        # (3) T_pay.
        seq_alice, _ = nut.seq_tai_khoan(q, mau.ALICE.public_key)
        truoc = {"info": gon_info(nut.info(h)),
                 "alice": so_du(q, mau.ALICE.public_key), "bob": so_du(q, mau.BOB.public_key),
                 "seq_alice": seq_alice}
        t_pay = mau.giao_dich_t_pay(seq_alice, nut.PASSPHRASE)
        gui = nut.gui_tx(h, q, t_pay.to_xdr(), dong_thu_cong=True)
        seq_sau, _ = nut.seq_tai_khoan(q, mau.ALICE.public_key)
        sau = {"info": gon_info(nut.info(h)),
               "alice": so_du(q, mau.ALICE.public_key), "bob": so_du(q, mau.BOB.public_key),
               "seq_alice": seq_sau}
        phi = truoc["alice"] - sau["alice"] - 10 * 10**7
        ket_qua = {
            "tao_tai_khoan": {"hash": tao["hash"], "so_cai": tao["so_cai"]},
            "t_pay": {"hash": t_pay.hash_hex(), "bytes_phong_bi": len(t_pay.to_xdr_object().to_xdr_bytes()),
                      "seq": t_pay.transaction.sequence, "phan_hoi_tx": gui["tx"],
                      "so_cai": gui["so_cai"], "manualclose": gui["manualclose"]},
            "truoc": truoc, "sau": sau,
            "bob_nhan_stroop": sau["bob"] - truoc["bob"],
            "phi_thu_stroop": phi,
        }
        KET_QUA.mkdir(parents=True, exist_ok=True)
        (KET_QUA / "thanh-toan.json").write_text(json.dumps(ket_qua, indent=1, ensure_ascii=False) + "\n")
        print(json.dumps(ket_qua, indent=1, ensure_ascii=False))

        # (4) Bỏ phiếu nâng phí cơ sở lên 200 stroop.
        hen = nut.http(h, "upgrades", {"mode": "set", "upgradetime": "1970-01-01T00:00:00Z",
                                       "basefee": 200})
        hen_doc = nut.http(h, "upgrades", {"mode": "get"})
        truoc_nc = gon_info(nut.info(h))["ledger"]
        dong = nut.dong_tay(h)[0]
        sau_nc = gon_info(nut.info(h))["ledger"]
        nc = {"lenh_hen": hen, "upgrades_get": hen_doc, "manualclose": dong,
              "truoc": {k: truoc_nc[k] for k in ("num", "baseFee")},
              "sau": {k: sau_nc[k] for k in ("num", "baseFee")}}
        (KET_QUA / "nang-cap.json").write_text(json.dumps(nc, indent=1, ensure_ascii=False) + "\n")
        print(json.dumps(nc, indent=1, ensure_ascii=False))
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", thu_muc])


if __name__ == "__main__":
    main()
