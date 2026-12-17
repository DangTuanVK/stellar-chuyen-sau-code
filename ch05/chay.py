#!/usr/bin/env python3
"""Chương 5: khớp lệnh, lệnh bị động, lệnh mua, nhóm thanh khoản, chọn sổ lệnh hay nhóm.

  STELLAR_CORE=/đường/dẫn/stellar-core python chay.py [THU_MUC_TAM] [--http 11980]

Chạy trên nút độc lập đóng sổ cái thủ công. Mọi lượng tính bằng stroop. Kết quả thao tác
(ClaimAtom, lệnh được tạo, lượng nhận) đọc từ luồng siêu dữ liệu; mục OFFER, TRUSTLINE,
LIQUIDITY_POOL đọc qua cổng truy vấn. Kết quả: ket-qua/san.json.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]

from stellar_sdk import (Asset, ChangeTrust, CreateAccount, CreatePassiveSellOffer,  # noqa: E402
                         LiquidityPoolAsset, LiquidityPoolDeposit, LiquidityPoolId, LiquidityPoolWithdraw,
                         ManageBuyOffer, ManageSellOffer, PathPaymentStrictReceive,
                         PathPaymentStrictSend, Payment, Price, xdr)

import meta  # noqa: E402
import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

KET_QUA = GOC / "ch05" / "ket-qua"
A, B, C, PH = mau.ALICE, mau.BOB, mau.CAROL, mau.ANCHORVN
TS = {t: Asset(t, PH.public_key) for t in ("X", "Y", "VND", "USD", "EUR", "JPY")}
XLM = Asset.native()
TEN = {A.public_key: "Alice", B.public_key: "Bob", C.public_key: "Carol"}


def st(n):
    """Stroop -> chuỗi lượng của SDK."""
    return format(Decimal(n).scaleb(-7), "f")


def ten_ts(a):
    if a.type == xdr.AssetType.ASSET_TYPE_NATIVE:
        return "XLM"
    c = a.alpha_num4 or a.alpha_num12
    return c.asset_code.asset_code4.decode().rstrip("\0") if a.alpha_num4 else \
        c.asset_code.asset_code12.decode().rstrip("\0")


def nguyen_tu(at):
    """ClaimAtom -> dict."""
    if at.type == xdr.ClaimAtomType.CLAIM_ATOM_TYPE_LIQUIDITY_POOL:
        lp = at.liquidity_pool
        return {"loai": "nhóm", "nhom_ban": ten_ts(lp.asset_sold), "nhom_ban_luong": lp.amount_sold.int64,
                "nhom_nhan": ten_ts(lp.asset_bought), "nhom_nhan_luong": lp.amount_bought.int64}
    ob = at.order_book
    from stellar_sdk import Keypair
    nb = Keypair.from_raw_ed25519_public_key(ob.seller_id.account_id.ed25519.uint256).public_key
    return {"loai": "lệnh", "nguoi_ban": TEN.get(nb, nb[:6]), "offerID": ob.offer_id.int64,
            "ban": ten_ts(ob.asset_sold), "ban_luong": ob.amount_sold.int64,
            "nhan": ten_ts(ob.asset_bought), "nhan_luong": ob.amount_bought.int64}


def ket_qua_thao_tac(d, ma_bam):
    seq, tr = meta.ket_qua_tho(d, ma_bam)
    kq = {"so_cai": seq, "ma": tr.result.code.name}
    o = tr.result.results[0]
    if o.code != xdr.OperationResultCode.opINNER:
        kq["thao_tac"] = o.code.name
        return kq
    con = next(getattr(o.tr, k) for k in vars(o.tr) if k != "type" and getattr(o.tr, k) is not None)
    kq["thao_tac"] = con.code.name
    ok = getattr(con, "success", None)
    if ok is None:
        return kq
    if hasattr(ok, "offers_claimed"):  # lệnh
        kq["nguyen_tu"] = [nguyen_tu(a) for a in ok.offers_claimed]
        kq["hieu_ung"] = ok.offer.effect.name
        if ok.offer.offer is not None:
            oe = ok.offer.offer
            kq["lenh_tao"] = {"offerID": oe.offer_id.int64, "ban": ten_ts(oe.selling),
                              "mua": ten_ts(oe.buying), "amount": oe.amount.int64,
                              "gia": [oe.price.n.int32, oe.price.d.int32], "co": oe.flags.uint32}
    elif hasattr(ok, "offers"):  # thanh toán theo đường
        kq["nguyen_tu"] = [nguyen_tu(a) for a in ok.offers]
        kq["dich_nhan"] = ok.last.amount.int64
    return kq


class San(Mang):
    def gui_op(self, ten, nguon, op):
        r = self.gui(ten, nguon, [op])
        if not r.get("hash"):
            return r
        kq = {"buoc": ten, **ket_qua_thao_tac(self.d, r["hash"])}
        print(kq)
        return kq

    def _doc(self, k):
        r = nut.http_post(self.q, "getledgerentryraw", {"key": [k.to_xdr()]})
        for e in r.get("entries", []):
            return xdr.LedgerEntry.from_xdr(e["entry"]).data
        return None

    def lenh(self, kp, offer_id):
        k = xdr.LedgerKey(xdr.LedgerEntryType.OFFER, offer=xdr.LedgerKeyOffer(
            seller_id=kp.xdr_account_id(), offer_id=xdr.Int64(offer_id)))
        e = self._doc(k)
        if e is None:
            return None
        o = e.offer
        return {"amount": o.amount.int64, "gia": [o.price.n.int32, o.price.d.int32],
                "co": o.flags.uint32}

    def duong_tin_cay(self, kp, ts):
        k = xdr.LedgerKey(xdr.LedgerEntryType.TRUSTLINE, trust_line=xdr.LedgerKeyTrustLine(
            account_id=kp.xdr_account_id(),
            asset=(LiquidityPoolId(ts.liquidity_pool_id) if isinstance(ts, LiquidityPoolAsset)
                   else ts).to_trust_line_asset_xdr_object()))
        e = self._doc(k)
        if e is None:
            return None
        tl = e.trust_line
        v1 = tl.ext.v1 if tl.ext.v == 1 else None
        return {"so_du": tl.balance.int64,
                "nghia_vu_ban": v1.liabilities.selling.int64 if v1 else 0,
                "nghia_vu_mua": v1.liabilities.buying.int64 if v1 else 0}

    def nhom(self, lpa):
        k = xdr.LedgerKey(xdr.LedgerEntryType.LIQUIDITY_POOL, liquidity_pool=xdr.LedgerKeyLiquidityPool(
            liquidity_pool_id=xdr.PoolID(xdr.Hash(bytes.fromhex(lpa.liquidity_pool_id)))))
        e = self._doc(k)
        cp = e.liquidity_pool.body.constant_product
        return {"du_tru_A": cp.reserve_a.int64, "du_tru_B": cp.reserve_b.int64,
                "tong_co_phan": cp.total_pool_shares.int64}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=11980)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch05-")
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", d, "--http",
                    str(a.http), "--peer", str(a.http + 20), "--manual-close"], check=True)
    m = San(d, a.http)
    kq = {}
    X, Y = TS["X"], TS["Y"]
    try:
        # Chuẩn bị: tài khoản, đường tin cậy, phát hành 1 000 000 stroop mỗi tài sản cho mỗi người.
        m.gui("tạo tài khoản", nut.khoa_root(),
              [CreateAccount(PH.public_key, "100")] +
              [CreateAccount(k.public_key, "10000") for k in (A, B, C)])
        for k in (A, B, C):
            m.gui("đường tin cậy", k, [ChangeTrust(t) for t in TS.values()])
        m.gui("phát hành", PH, [Payment(k.public_key, t, st(1_000_000))
                                for k in (A, B, C) for t in TS.values()])

        # --- Sổ lệnh X/Y ---------------------------------------------------------------
        so = {}
        so["bob_ban_100_X"] = m.gui_op("Bob bán 100 X giá 3/2", B,
                                       ManageSellOffer(X, Y, st(100), Price(3, 2)))
        bob_id = so["bob_ban_100_X"]["lenh_tao"]["offerID"]
        truoc = {t: m.duong_tin_cay(A, TS[t])["so_du"] for t in ("X", "Y")}
        so["alice_ban_10_Y"] = m.gui_op("Alice bán 10 Y giá 1/2", A,
                                        ManageSellOffer(Y, X, st(10), Price(1, 2)))
        so["alice_ban_10_Y"]["alice_doi"] = {t: m.duong_tin_cay(A, TS[t])["so_du"] - truoc[t]
                                             for t in ("X", "Y")}
        so["lenh_bob_sau_10"] = m.lenh(B, bob_id)
        so["alice_ban_11_Y"] = m.gui_op("Alice bán 11 Y giá 1/2", A,
                                        ManageSellOffer(Y, X, st(11), Price(1, 2)))
        so["lenh_bob_sau_11"] = m.lenh(B, bob_id)
        so["carol_ban_1_X"] = m.gui_op("Carol bán 1 X giá 1/50000", C,
                                       ManageSellOffer(X, Y, st(1), Price(1, 50000)))
        so["alice_ban_100_Y"] = m.gui_op("Alice bán 100 Y giá 1/2", A,
                                         ManageSellOffer(Y, X, st(100), Price(1, 2)))
        so["lenh_bob_sau_100"] = m.lenh(B, bob_id)
        # Lệnh bị động cùng giá với lệnh của Bob (2/3 X cho 1 Y = nghịch đảo của 3/2).
        so["carol_bi_dong"] = m.gui_op("Carol đặt lệnh bị động bán 100 Y giá 2/3", C,
                                       CreatePassiveSellOffer(Y, X, st(100), Price(2, 3)))
        so["lenh_bob_sau_bi_dong"] = m.lenh(B, bob_id)
        so["alice_thuong_cung_gia"] = m.gui_op("Alice bán 30 Y giá 2/3 (lệnh thường)", A,
                                               ManageSellOffer(Y, X, st(30), Price(2, 3)))
        so["lenh_bob_sau_thuong"] = m.lenh(B, bob_id)
        kq["so_lenh"] = so

        # --- Lượng lưu và lệnh mua -----------------------------------------------------------
        luu = {}
        luu["alice_ban_100_Y_gia_1_3"] = m.gui_op("Alice bán 100 Y lấy XLM giá 1/3", A,
                                                  ManageSellOffer(Y, XLM, st(100), Price(1, 3)))
        luu["duong_tin_cay_Y_alice"] = m.duong_tin_cay(A, Y)
        luu["carol_mua_100_X"] = m.gui_op("Carol mua 100 X trả XLM giá 3/2", C,
                                          ManageBuyOffer(XLM, X, st(100), Price(3, 2)))
        luu["duong_tin_cay_X_carol"] = m.duong_tin_cay(C, X)
        kq["luong_luu"] = luu

        # --- Nhóm thanh khoản ----------------------------------------------------------------
        lp = {t: LiquidityPoolAsset(XLM, TS[t]) for t in ("VND", "USD", "EUR", "JPY")}
        m.gui("đường tin cậy cổ phần", C, [ChangeTrust(v) for v in lp.values()])
        for t, v in lp.items():
            m.gui_op(f"Carol nạp 10000/20000 vào XLM/{t}", C,
                     LiquidityPoolDeposit(v.liquidity_pool_id, st(10000), st(20000), "0.01", "100"))
        nh = {"ma_nhom_XLM_VND": lp["VND"].liquidity_pool_id}
        nh["truoc"] = m.nhom(lp["VND"])
        nh["strict_send_1000"] = m.gui_op("Alice gửi đúng 1000 XLM lấy VND", A, PathPaymentStrictSend(
            A.public_key, XLM, st(1000), TS["VND"], st(1), []))
        nh["sau_strict_send"] = m.nhom(lp["VND"])
        nh["strict_receive_1000"] = m.gui_op("Alice nhận đúng 1000 USD trả XLM", A,
                                             PathPaymentStrictReceive(A.public_key, XLM, st(1000),
                                                                      TS["USD"], st(1000), []))
        nh["sau_strict_receive"] = m.nhom(lp["USD"])
        # Nạp thêm, rút ở nhóm XLM/EUR.
        cp0 = m.duong_tin_cay(C, lp["EUR"])
        nh["co_phan_carol_dau"] = cp0
        nh["nap_them"] = m.gui_op("Carol nạp thêm tối đa 1000/3000 vào XLM/EUR", C,
                                  LiquidityPoolDeposit(lp["EUR"].liquidity_pool_id, st(1000), st(3000),
                                                       "0.01", "100"))
        nh["sau_nap_them"] = m.nhom(lp["EUR"])
        nh["co_phan_carol_sau_nap"] = m.duong_tin_cay(C, lp["EUR"])
        eur0 = m.duong_tin_cay(C, TS["EUR"])["so_du"]
        nh["rut"] = m.gui_op("Carol rút 1414 cổ phần", C, LiquidityPoolWithdraw(
            lp["EUR"].liquidity_pool_id, st(1414), "0", "0"))
        nh["sau_rut"] = m.nhom(lp["EUR"])
        nh["carol_nhan_EUR"] = m.duong_tin_cay(C, TS["EUR"])["so_du"] - eur0
        kq["nhom"] = nh

        # --- Chọn sổ lệnh hay nhóm (XLM/JPY) --------------------------------------------------
        ch = []
        r = m.gui_op("Bob bán 5000 JPY giá 1/2", B, ManageSellOffer(TS["JPY"], XLM, st(5000), Price(1, 2)))
        jpy_id = r["lenh_tao"]["offerID"]
        for n_, d_ in ((1, 2), (11, 20), (5, 9)):
            if (n_, d_) != (1, 2):
                m.gui_op(f"Bob đổi lệnh: 5000 JPY giá {n_}/{d_}", B,
                         ManageSellOffer(TS["JPY"], XLM, st(5000), Price(n_, d_), offer_id=jpy_id))
            r = m.gui_op(f"Alice gửi đúng 1000 XLM lấy JPY (lệnh giá {n_}/{d_})", A,
                         PathPaymentStrictSend(A.public_key, XLM, st(1000), TS["JPY"], st(1), []))
            ch.append({"gia": [n_, d_], "ket_qua": r, "nhom_sau": m.nhom(lp["JPY"])})
        kq["chon_san"] = ch

        kq["nhat_ky"] = m.nhat_ky
        KET_QUA.mkdir(parents=True, exist_ok=True)
        (KET_QUA / "san.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d])


if __name__ == "__main__":
    main()
