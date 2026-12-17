#!/usr/bin/env python3
"""Chương 4: giao dịch nhiều thao tác, phí, số thứ tự, phí nâng, điều kiện trước.

  STELLAR_CORE=/đường/dẫn/stellar-core python chay.py [THU_MUC_TAM] [--http 11940]

Chạy trên nút độc lập đóng sổ cái thủ công; mã kết quả đọc từ luồng siêu dữ liệu, giao dịch
bị loại ở hàng đợi đọc từ phản hồi của lệnh HTTP tx. Kết quả: ket-qua/giao-dich.json.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]

from stellar_sdk import (Asset, CreateAccount, FeeBumpTransaction,  # noqa: E402
                         FeeBumpTransactionEnvelope, Inflation, Payment, xdr)

import meta  # noqa: E402
import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

KET_QUA = GOC / "ch04" / "ket-qua"


def tra(dich, so_luong):
    return Payment(dich.public_key, Asset.native(), so_luong)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=11940)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch04-")
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", d, "--http",
                    str(a.http), "--peer", str(a.http + 20), "--manual-close"], check=True)
    m = Mang(d, a.http)
    A, B, C = mau.ALICE, mau.BOB, mau.CAROL
    kq = {}
    try:
        m.gui("tạo tài khoản", nut.khoa_root(), [CreateAccount(k.public_key, "1000")
                                                for k in (A, B, C)])

        # 1. Ba thao tác, thao tác thứ hai thiếu số dư.
        truoc = {"alice": m.tai_khoan(A), "bob": m.tai_khoan(B)}
        r = m.gui("ba thao tác, thao tác 2 thiếu số dư", A,
                  [tra(B, "10"), tra(B, "2000"), tra(B, "10")])
        sau = {"alice": m.tai_khoan(A), "bob": m.tai_khoan(B)}
        kq["ba_thao_tac"] = {"ket_qua": r, "truoc": truoc, "sau": sau}

        # 2. Phí là giá thầu: khai fee = 1000 cho 3 thao tác.
        tx = m.dung(A, [tra(B, "1"), tra(B, "1"), tra(B, "1")])
        tx.transaction.fee = 1000
        tx.sign(A)
        truoc = m.tai_khoan(A)
        r = m.gui_env("fee = 1000, ba thao tác", tx)
        kq["gia_thau"] = {"ket_qua": r, "so_du_giam": truoc["so_du"] - m.tai_khoan(A)["so_du"]}

        # 3. Bị loại ở hàng đợi.
        seq = m.tai_khoan(A)["seq"]
        loai = {}
        t = m.dung(A, [tra(B, "1")], seq=seq + 4); t.sign(A)
        loai["seq_nhay_5"] = m.gui_env("số thứ tự nhảy 5", t, dong=False)
        t = m.dung(A, [tra(B, "1")], cau_hinh=lambda b: b.add_time_bounds(0, 1)); t.sign(A)
        loai["maxTime_1"] = m.gui_env("maxTime = 1", t, dong=False)
        t = m.dung(A, [tra(B, "1")], phi=50); t.sign(A)
        loai["phi_50"] = m.gui_env("phí 50 cho một thao tác", t, dong=False)
        t = m.dung(A, [tra(B, "1")]); t.sign(A); t.sign(B)
        loai["chu_ky_thua"] = m.gui_env("thêm chữ ký của Bob", t, dong=False)
        t = m.dung(A, [tra(B, "1")]); t.sign(B)
        loai["sai_nguoi_ky"] = m.gui_env("chỉ Bob ký", t, dong=False)
        loai["seq_sau"] = m.tai_khoan(A)["seq"]
        loai["seq_truoc"] = seq
        kq["bi_loai"] = loai

        # 4. Phí nâng: giao dịch trong 3 thao tác, fee = 1000; Carol bọc với 1333 và 1334.
        trong = m.dung(A, [tra(B, "1"), tra(B, "1"), tra(B, "1")])
        trong.transaction.fee = 1000
        trong.sign(A)
        nang = {}
        for phi in (1333, 1334):
            fb = FeeBumpTransactionEnvelope(
                FeeBumpTransaction(C.public_key, phi, trong), nut.PASSPHRASE)
            fb.sign(C)
            nang["phi_%d" % phi] = m.gui_env("phí nâng %d" % phi, fb)
        # Giao dịch trong một thao tác, phí 0; Carol bọc với 199 rồi với 200. Mỗi lần dựng
        # giao dịch trong mới (số thứ tự hiện tại của Alice), vì giao dịch đã áp dụng không
        # dùng lại được.
        for phi in (199, 200):
            trong0 = m.dung(A, [tra(B, "1")])
            trong0.transaction.fee = 0
            trong0.sign(A)
            fb = FeeBumpTransactionEnvelope(
                FeeBumpTransaction(C.public_key, phi, trong0), nut.PASSPHRASE)
            fb.sign(C)
            nang["trong_0_ngoai_%d" % phi] = m.gui_env("trong phí 0, ngoài %d" % phi, fb)
        kq["phi_nang"] = nang

        # 5. Lạm phát.
        kq["inflation"] = m.gui("INFLATION", A, [Inflation()])

        # 6. minSeqLedgerGap = 3 ngay sau một giao dịch, sau đó sau 3 sổ cái trống.
        m.gui("giao dịch thường", A, [tra(B, "1")])
        tk = m.tai_khoan(A)
        g = {"seqLedger": tk["seqLedger"], "so_cai_hien_tai": tk["so_cai_doc"]}
        t = m.dung(A, [tra(B, "1")], cau_hinh=lambda b: (b.add_time_bounds(0, 0),
                                                         b.set_min_sequence_ledger_gap(3)))
        t.sign(A)
        g["ngay_sau"] = m.gui_env("minSeqLedgerGap = 3, ngay sau", t, dong=False)
        for _ in range(3):
            nut.dong_tay(a.http)
        g["so_cai_khi_gui_lai"] = m.tai_khoan(A)["so_cai_doc"]
        t = m.dung(A, [tra(B, "1")], cau_hinh=lambda b: (b.add_time_bounds(0, 0),
                                                         b.set_min_sequence_ledger_gap(3)))
        t.sign(A)
        g["sau_3_so_cai"] = m.gui_env("minSeqLedgerGap = 3, sau 3 sổ cái", t)
        kq["min_seq_ledger_gap"] = g

        # 7. minSeqNum: nhảy số thứ tự khi đặt minSeqNum.
        s0 = m.tai_khoan(A)["seq"]
        t = m.dung(A, [tra(B, "1")], seq=s0 + 4, cau_hinh=lambda b: (
            b.add_time_bounds(0, 0), b.set_min_sequence_number(s0)))
        t.sign(A)
        kq["min_seq_num"] = {"seq_tai_khoan": s0, "seq_giao_dich": s0 + 5,
                             "ket_qua": m.gui_env("minSeqNum = seq hiện tại, nhảy 5", t),
                             "seq_sau": m.tai_khoan(A)["seq"]}

        # 8. Hàng đợi: một giao dịch chờ cho mỗi tài khoản; phí nâng thay thế giao dịch đang
        #    chờ phải trả gấp FEE_MULTIPLIER = 10 lần phí trên mỗi thao tác.
        def gui_tho(env):
            r = nut.http(a.http, "tx", {"blob": env.to_xdr()})
            ra = {"status": r.get("status")}
            if "error" in r:
                tr = xdr.TransactionResult.from_xdr(r["error"])
                ra.update(ma=tr.result.code.name, fee_charged_bao_loi=tr.fee_charged.int64)
            return ra

        hd = {}
        s0 = m.tai_khoan(A)["seq"]
        t1 = m.dung(A, [tra(B, "1")]); t1.sign(A)
        hd["giao_dich_goc"] = gui_tho(t1)
        t2 = m.dung(A, [tra(B, "1")], seq=s0 + 1); t2.sign(A)
        hd["giao_dich_thu_hai"] = gui_tho(t2)
        for phi in (1999, 2000):
            fb = FeeBumpTransactionEnvelope(FeeBumpTransaction(C.public_key, phi, t1),
                                            nut.PASSPHRASE)
            fb.sign(C)
            hd["phi_nang_%d" % phi] = gui_tho(fb)
        carol = m.tai_khoan(C)["so_du"]
        nut.dong_tay(a.http)
        hd["goc_trong_so_cai"] = meta.ket_qua(d, t1.hash_hex())
        hd["phi_nang_trong_so_cai"] = meta.ket_qua(d, fb.hash_hex())
        hd["carol_tra"] = carol - m.tai_khoan(C)["so_du"]
        hd["seq_alice_sau"] = m.tai_khoan(A)["seq"]
        hd["seq_alice_truoc"] = s0
        kq["hang_doi"] = hd
        print(hd)

        kq["nhat_ky"] = m.nhat_ky
        KET_QUA.mkdir(parents=True, exist_ok=True)
        (KET_QUA / "giao-dich.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d])


if __name__ == "__main__":
    main()
