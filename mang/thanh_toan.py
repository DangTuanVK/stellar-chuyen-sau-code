#!/usr/bin/env python3
"""Gửi một giao dịch mẫu từ tài khoản root của mạng độc lập tới nút qua HTTP /tx.

  thanh_toan.py [--http 11700] [--query 11701] [--dich G...] [--so-luong 100]

Nếu tài khoản đích chưa có trên sổ cái, giao dịch là CreateAccount; nếu đã có, là
Payment XLM. Mặc định đích là khóa nút "nhan-tien" (sinh tất định như khóa nút trong
nut.py), để chạy lại cho cùng kết quả.
"""

import argparse
import json

from stellar_sdk import Account, Asset, TransactionBuilder

from nut import PASSPHRASE, gui_tx, khoa_nut, khoa_root, seq_tai_khoan, so_du_tai_khoan


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--http", type=int, default=11700)
    p.add_argument("--query", type=int, default=11701)
    p.add_argument("--dich", default=khoa_nut("nhan-tien").public_key)
    p.add_argument("--so-luong", default="100")
    p.add_argument("--dong-tay", action="store_true",
                   help="nút chạy MANUAL_CLOSE: tự đóng sổ cái sau khi gửi")
    a = p.parse_args()

    root = khoa_root()
    seq, so_cai = seq_tai_khoan(a.query, root.public_key)
    da_co, _ = seq_tai_khoan(a.query, a.dich)
    b = TransactionBuilder(Account(root.public_key, seq), PASSPHRASE, base_fee=100)
    if da_co is None:
        b.append_create_account_op(a.dich, a.so_luong)
        loai = "CreateAccount"
    else:
        b.append_payment_op(a.dich, Asset.native(), a.so_luong)
        loai = "Payment"
    # Không đặt maxTime: ở chế độ MANUAL_CLOSE, closeTime theo đồng hồ ảo của nút,
    # có thể vượt xa giờ thật, khiến giao dịch có hạn bị loại (txTOO_LATE).
    tx = b.add_time_bounds(0, 0).build()
    tx.sign(root)
    print("root %s seq %d (sổ cái %s); %s %s XLM -> %s" % (
        root.public_key, seq, so_cai, loai, a.so_luong, a.dich))
    kq = gui_tx(a.http, a.query, tx.to_xdr_object().to_xdr(), dong_thu_cong=a.dong_tay)
    so_du, _ = so_du_tai_khoan(a.query, a.dich)
    kq["so_du_dich_stroop"] = so_du
    print(json.dumps(kq, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
