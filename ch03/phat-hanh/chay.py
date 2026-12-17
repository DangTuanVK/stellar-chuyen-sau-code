#!/usr/bin/env python3
"""Chương 3: phát hành VND:AnchorVN, dự trữ tối thiểu, tài trợ dự trữ, số dư chờ nhận.

  STELLAR_CORE=/đường/dẫn/stellar-core python chay.py [THU_MUC_TAM] [--http 11880]

Chạy trên nút độc lập đóng sổ cái thủ công (code/mang/nut.py), đọc mã kết quả của từng
giao dịch từ luồng siêu dữ liệu (code/mang/meta.py) và trạng thái mục sổ cái qua cổng
truy vấn. Kết quả: ../ket-qua/phat-hanh.json.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(GOC), str(GOC / "mang")]

from stellar_sdk import (Account, Asset, Claimant, ClaimPredicate, Keypair,  # noqa: E402
                         Signer, TransactionBuilder, TrustLineFlags, xdr)
from stellar_sdk.operation.set_options import AuthorizationFlag  # noqa: E402

import meta  # noqa: E402
import nut  # noqa: E402
from thuvien import mau  # noqa: E402

KET_QUA = GOC / "ch03" / "ket-qua"
DAVE = Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/dave").digest())
EVE = Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/eve").digest())


class Mang:
    def __init__(self, thu_muc, http):
        self.d, self.h, self.q = thu_muc, http, http + 1
        self.nhat_ky = []

    def gui(self, ten, nguon, ops, ky=(), phi=100):
        seq, _ = nut.seq_tai_khoan(self.q, nguon.public_key)
        b = TransactionBuilder(Account(nguon.public_key, seq), nut.PASSPHRASE, base_fee=phi)
        for op in ops:
            b.append_operation(op)
        tx = b.add_time_bounds(0, 0).build()
        for k in (nguon,) + tuple(ky):
            tx.sign(k)
        g = nut.gui_tx(self.h, self.q, tx.to_xdr(), dong_thu_cong=True)
        if "loi" in g:                     # bị từ chối khi vào hàng đợi
            kq = {"buoc": ten, "ma": g["loi"], "vao_so_cai": False}
        else:
            kq = {"buoc": ten, "hash": tx.hash_hex(), **meta.ket_qua(self.d, tx.hash_hex())}
        self.nhat_ky.append(kq)
        print(kq)
        return kq

    def gui_closetime(self, ten, nguon, ops, close_time):
        """Gửi giao dịch và đóng sổ cái với closeTime cho trước (giây)."""
        seq, _ = nut.seq_tai_khoan(self.q, nguon.public_key)
        b = TransactionBuilder(Account(nguon.public_key, seq), nut.PASSPHRASE, base_fee=100)
        for op in ops:
            b.append_operation(op)
        tx = b.add_time_bounds(0, 0).build()
        tx.sign(nguon)
        tl = nut.http(self.h, "tx", {"blob": tx.to_xdr()})
        dong = nut.http(self.h, "manualclose", {"closeTime": close_time}, timeout=60)
        kq = {"buoc": ten, "closeTime": close_time, "manualclose": str(dong)[:80],
              "tx": tl.get("status"), **(meta.ket_qua(self.d, tx.hash_hex()) or {})}
        self.nhat_ky.append(kq)
        print(kq)
        return kq

    def so_du_cho_nhan(self, ma_bam):
        """(closeTime của sổ cái, các balanceID) do giao dịch ma_bam tạo."""
        for lcm in meta.doc(self.d):
            m = {0: lcm.v0, 1: lcm.v1, 2: lcm.v2}[lcm.v]
            for t in m.tx_processing:
                if t.result.transaction_hash.hash.hex() == ma_bam:
                    ct = m.ledger_header.header.scp_value.close_time.time_point.uint64
                    ids = [o.tr.create_claimable_balance_result.balance_id
                           for o in t.result.result.result.results]
                    return ct, [i.to_xdr_bytes().hex() for i in ids]
        return None, []

    def tai_khoan(self, kp):
        tk, _ = nut.tai_khoan(self.q, kp.public_key)
        v1 = tk.ext.v1 if tk.ext.v == 1 else None
        v2 = v1.ext.v2 if v1 is not None and v1.ext.v == 2 else None
        return {
            "so_du": tk.balance.int64,
            "numSubEntries": tk.num_sub_entries.uint32,
            "nghia_vu_ban": v1.liabilities.selling.int64 if v1 else 0,
            "nghia_vu_mua": v1.liabilities.buying.int64 if v1 else 0,
            "numSponsoring": v2.num_sponsoring.uint32 if v2 else 0,
            "numSponsored": v2.num_sponsored.uint32 if v2 else 0,
            "co": tk.flags.uint32,
        }

    def duong_tin_cay(self, kp, tai_san):
        k = xdr.LedgerKey(xdr.LedgerEntryType.TRUSTLINE, trust_line=xdr.LedgerKeyTrustLine(
            account_id=kp.xdr_account_id(), asset=tai_san.to_trust_line_asset_xdr_object()))
        r = nut.http_post(self.q, "getledgerentryraw", {"key": [k.to_xdr()]})
        for e in r.get("entries", []):
            tl = xdr.LedgerEntry.from_xdr(e["entry"]).data.trust_line
            return {"so_du": tl.balance.int64, "co": tl.flags.uint32}
        return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=11880)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch03-")
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", d, "--http",
                    str(a.http), "--peer", str(a.http + 20), "--manual-close"], check=True)
    m = Mang(d, a.http)
    VND, USD, EUR = Asset("VND", mau.ANCHORVN.public_key), \
        Asset("USD", mau.ANCHORVN.public_key), Asset("EUR", mau.ANCHORVN.public_key)
    from stellar_sdk import (BeginSponsoringFutureReserves, ChangeTrust, Clawback,
                             CreateAccount, CreateClaimableBalance,
                             EndSponsoringFutureReserves, ManageData, ManageSellOffer,
                             Payment, SetOptions, SetTrustLineFlags)
    try:
        info = nut.info(a.http)["ledger"]
        kq = {"baseReserve": info["baseReserve"], "baseFee": info["baseFee"]}

        # 1. Tạo tài khoản.
        m.gui("tạo tài khoản", nut.khoa_root(), [
            CreateAccount(k.public_key, "1000") for k in
            (mau.ALICE, mau.BOB, mau.CAROL, mau.ANCHORVN)] + [CreateAccount(DAVE.public_key, "20"),
                                                     CreateAccount(EVE.public_key, "21")])

        # 2. Phát hành VND:AnchorVN.
        m.gui("AnchorVN đặt cờ", mau.ANCHORVN, [SetOptions(set_flags=(
            AuthorizationFlag.AUTHORIZATION_REQUIRED | AuthorizationFlag.AUTHORIZATION_REVOCABLE
            | AuthorizationFlag.AUTHORIZATION_CLAWBACK_ENABLED))])
        m.gui("Alice mở đường tin cậy VND", mau.ALICE, [ChangeTrust(VND)])
        kq["duong_tin_cay_moi"] = m.duong_tin_cay(mau.ALICE, VND)
        m.gui("AnchorVN trả 1000 VND (chưa cấp quyền)", mau.ANCHORVN,
              [Payment(mau.ALICE.public_key, VND, "1000")])
        m.gui("AnchorVN cấp quyền", mau.ANCHORVN, [SetTrustLineFlags(
            mau.ALICE.public_key, VND, set_flags=TrustLineFlags.AUTHORIZED_FLAG)])
        m.gui("AnchorVN trả 1000 VND", mau.ANCHORVN, [Payment(mau.ALICE.public_key, VND, "1000")])
        m.gui("AnchorVN thu hồi 300 VND", mau.ANCHORVN, [Clawback(VND, mau.ALICE.public_key, "300")])
        kq["duong_tin_cay_sau"] = m.duong_tin_cay(mau.ALICE, VND)
        kq["anchorvn_co_duong_tin_cay_voi_chinh_minh"] = m.duong_tin_cay(mau.ANCHORVN, VND)

        # 3. Dự trữ của Alice: thêm 2 đường tin cậy, 1 lệnh bán, 2 người ký.
        m.gui("Alice: 2 đường tin cậy, 1 lệnh, 2 người ký", mau.ALICE, [
            ChangeTrust(USD), ChangeTrust(EUR),
            ManageSellOffer(Asset.native(), VND, "50", "2"),
            SetOptions(signer=Signer.ed25519_public_key(mau.BOB.public_key, 1)),
            SetOptions(signer=Signer.ed25519_public_key(mau.CAROL.public_key, 1))])
        kq["alice"] = m.tai_khoan(mau.ALICE)
        A = kq["alice"]
        kq["alice_tinh"] = {
            "du_tru_toi_thieu": (2 + A["numSubEntries"] + A["numSponsoring"] - A["numSponsored"])
            * kq["baseReserve"]}
        kq["alice_tinh"]["kha_dung"] = (A["so_du"] - kq["alice_tinh"]["du_tru_toi_thieu"]
                                       - A["nghia_vu_ban"])

        # 4. Dave có 20 XLM, đúng dự trữ của tài khoản không mục con; thêm một mục dữ liệu.
        kq["dave_truoc"] = m.tai_khoan(DAVE)
        m.gui("Dave thêm mục dữ liệu", DAVE, [ManageData("ten", b"Dave")])
        kq["dave_sau"] = m.tai_khoan(DAVE)
        # Eve có 21 XLM: đủ trả phí, nhưng mục dữ liệu mới đòi dự trữ (2 + 1) x 10 XLM.
        kq["eve_truoc"] = m.tai_khoan(EVE)
        m.gui("Eve thêm mục dữ liệu", EVE, [ManageData("ten", b"Eve")])
        kq["eve_sau"] = m.tai_khoan(EVE)

        # 5. Tài trợ dự trữ: Carol trả dự trữ cho đường tin cậy VND của Bob.
        m.gui("Carol tài trợ đường tin cậy của Bob", mau.CAROL, [
            BeginSponsoringFutureReserves(mau.BOB.public_key),
            ChangeTrust(VND, source=mau.BOB.public_key),
            EndSponsoringFutureReserves(source=mau.BOB.public_key)], ky=(mau.BOB,))
        m.gui("quên END_SPONSORING", mau.CAROL, [
            BeginSponsoringFutureReserves(mau.BOB.public_key),
            ChangeTrust(USD, source=mau.BOB.public_key)], ky=(mau.BOB,))
        kq["carol_sau_tai_tro"] = m.tai_khoan(mau.CAROL)
        kq["bob_sau_tai_tro"] = m.tai_khoan(mau.BOB)

        # 6. Số dư chờ nhận: Alice khóa 10 XLM cho Bob (vô điều kiện) và Carol (trong 1 giờ).
        truoc = m.tai_khoan(mau.ALICE)
        m.gui("Alice tạo số dư chờ nhận", mau.ALICE, [CreateClaimableBalance(
            Asset.native(), "10", [
                Claimant(mau.BOB.public_key),
                Claimant(mau.CAROL.public_key,
                         ClaimPredicate.predicate_before_relative_time(3600))])])
        sau = m.tai_khoan(mau.ALICE)
        kq["alice_so_du_cho_nhan"] = {"truoc": truoc, "sau": sau}
        # 7. Bob nhận số dư vô điều kiện: numSponsoring của Alice trở về 0.
        from stellar_sdk import ClaimClaimableBalance
        cb = m.nhat_ky[-1]
        _, ids = m.so_du_cho_nhan(cb["hash"])
        m.gui("Bob nhận số dư chờ nhận", mau.BOB, [ClaimClaimableBalance(ids[0])])
        kq["alice_sau_khi_bob_nhan"] = m.tai_khoan(mau.ALICE)

        # 8. Phép so sánh nghiêm ngặt của vị từ. Đồng hồ ảo của nút tua rất nhanh sau mỗi sổ
        # cái, nên thử tại mốc absBefore của số dư thứ nhất trước, sau đó thử tại
        # absBefore - 1 của số dư thứ hai (mốc xa hơn 5 x 10^7 giây).
        REL1, REL2 = 10_000_000, 60_000_000
        tao = m.gui("Alice tạo hai số dư cho Carol (trước 10^7 và 6 x 10^7 giây)", mau.ALICE, [
            CreateClaimableBalance(Asset.native(), "1", [Claimant(
                mau.CAROL.public_key, ClaimPredicate.predicate_before_relative_time(r))])
            for r in (REL1, REL2)])
        ct0, ids2 = m.so_du_cho_nhan(tao["hash"])
        kq["vi_tu"] = {"closeTime_tao": ct0, "absBefore_1": ct0 + REL1, "absBefore_2": ct0 + REL2}
        kq["vi_tu"]["nhan_tai_absBefore_1"] = m.gui_closetime(
            "Carol nhận số dư 1 tại absBefore", mau.CAROL, [ClaimClaimableBalance(ids2[0])],
            ct0 + REL1)
        kq["vi_tu"]["nhan_tai_absBefore_2_tru_1"] = m.gui_closetime(
            "Carol nhận số dư 2 tại absBefore - 1", mau.CAROL, [ClaimClaimableBalance(ids2[1])],
            ct0 + REL2 - 1)

        kq["nhat_ky"] = m.nhat_ky
        KET_QUA.mkdir(parents=True, exist_ok=True)
        (KET_QUA / "phat-hanh.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d])


if __name__ == "__main__":
    main()
