#!/usr/bin/env python3
"""Tiện ích dùng chung cho các kịch bản chạy trên nút độc lập (chương 3 trở đi).

Mang(thu_muc, http): gửi giao dịch (tự đóng sổ cái), đọc mã kết quả từ luồng siêu dữ liệu,
đọc tài khoản và đường tin cậy qua cổng truy vấn.
"""

from stellar_sdk import Account, TransactionBuilder, xdr

import meta
import nut


class Mang:
    def __init__(self, thu_muc, http):
        self.d, self.h, self.q = thu_muc, http, http + 1
        self.nhat_ky = []

    def dung(self, nguon, ops, phi=100, seq=None, cau_hinh=None):
        """Dựng giao dịch chưa ký. cau_hinh(builder) đặt thêm điều kiện trước."""
        if seq is None:
            seq, _ = nut.seq_tai_khoan(self.q, nguon.public_key)
        b = TransactionBuilder(Account(nguon.public_key, seq), nut.PASSPHRASE, base_fee=phi)
        for op in ops:
            b.append_operation(op)
        if cau_hinh is not None:
            cau_hinh(b)
        else:
            b.add_time_bounds(0, 0)
        return b.build()

    def gui_env(self, ten, env, dong=True):
        """Gửi một phong bì đã ký (TransactionEnvelope hoặc FeeBumpTransactionEnvelope)."""
        g = nut.gui_tx(self.h, self.q, env.to_xdr(), dong_thu_cong=dong)
        if "loi" in g:
            kq = {"buoc": ten, "ma": g["loi"], "vao_so_cai": False,
                  "fee_charged_bao_loi": g.get("fee_charged_bao_loi"),
                  "thao_tac_loi": g.get("thao_tac_loi")}
        else:
            kq = {"buoc": ten, "hash": env.hash_hex(), **(meta.ket_qua(self.d, env.hash_hex()) or {})}
        self.nhat_ky.append(kq)
        print(kq)
        return kq

    def gui(self, ten, nguon, ops, ky=(), phi=100, **kw):
        tx = self.dung(nguon, ops, phi, **kw)
        for k in (nguon,) + tuple(ky):
            tx.sign(k)
        return self.gui_env(ten, tx)

    def tai_khoan(self, kp):
        tk, so_cai = nut.tai_khoan(self.q, kp.public_key)
        v1 = tk.ext.v1 if tk.ext.v == 1 else None
        v2 = v1.ext.v2 if v1 is not None and v1.ext.v == 2 else None
        v3 = v2.ext.v3 if v2 is not None and v2.ext.v == 3 else None
        return {
            "so_du": tk.balance.int64,
            "seq": tk.seq_num.sequence_number.int64,
            "numSubEntries": tk.num_sub_entries.uint32,
            "nghia_vu_ban": v1.liabilities.selling.int64 if v1 else 0,
            "numSponsoring": v2.num_sponsoring.uint32 if v2 else 0,
            "numSponsored": v2.num_sponsored.uint32 if v2 else 0,
            "seqLedger": v3.seq_ledger.uint32 if v3 else None,
            "so_cai_doc": so_cai,
        }
