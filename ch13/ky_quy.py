#!/usr/bin/env python3
"""Chương 13: hợp đồng tài sản (SAC) của VND:AnchorVN và hợp đồng ký quỹ trên nút độc lập.

  STELLAR_CORE=... python ky_quy.py [THU_MUC_TAM] [--http 12800]

Các bước: AnchorVN phát hành VND bằng thao tác cổ điển; tạo SAC; đọc số dư, chuyển, mở đường tin
cậy qua SAC; ký quỹ tạo, giải ngân, hoàn lại; chuyển XLM tới một tài khoản chưa tồn tại. Mỗi bước ghi mã
kết quả, sự kiện hợp đồng, số dư ở cả hai thế giới (TrustLineEntry và ContractData), phí.
Kết quả: ket-qua/ky-quy.json.
"""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ch12"))
from nut12 import (GOC, S12, TEMP, WASM, bat, goi, khoa_du_lieu, khoa_instance,  # noqa: E402,F401
                   khoa_tai_khoan, meta, nut, scval, tat, xdr)
from stellar_sdk import (Asset, ChangeTrust, CreateAccount, Keypair, MuxedAccount, Payment, StrKey)  # noqa: E402
from thuvien import mau  # noqa: E402
from uy_quyen import nguon_tu_ky, nut_cay  # noqa: E402

dc, i128 = scval.to_address, scval.to_int128
DV = 10 ** 7  # một đơn vị tài sản


def sv(v):
    """SCVal sang dạng đọc được."""
    if v.type == xdr.SCValType.SCV_ADDRESS:
        a = v.address
        if a.type == xdr.SCAddressType.SC_ADDRESS_TYPE_ACCOUNT:
            return Keypair.from_raw_ed25519_public_key(a.account_id.account_id.ed25519.uint256).public_key
        return scval.from_address(v).address
    if v.type == xdr.SCValType.SCV_VEC:
        return [sv(x) for x in v.vec.sc_vec]
    if v.type == xdr.SCValType.SCV_MAP:
        return {sv(e.key): sv(e.val) for e in v.map.sc_map}
    if v.type == xdr.SCValType.SCV_BYTES:
        return v.bytes.sc_bytes.hex()
    r = scval.to_native(v)
    return r.decode().rstrip("\0") if isinstance(r, bytes) else r


class San:
    def __init__(self, d, http):
        self.s = s = S12(d, http)
        self.K = {t: mau.khoa(t) for t in ("Alice", "Bob", "Carol", "AnchorVN")}
        for t in ("Dung", "Moi"):
            self.K[t] = Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/" + t.encode()).digest())
        self.ten = {k.public_key: t for t, k in self.K.items()}
        self.vnd, self.nk = mau.VND, []
        K = self.K
        s.m.gui("tạo tài khoản", s.goc, [CreateAccount(K[t].public_key, "1000") for t in (
            "Alice", "Bob", "Carol", "AnchorVN", "Dung")], phi=500)
        s.m.gui("Alice tin cậy VND", K["Alice"], [ChangeTrust(self.vnd)])
        self.kt(s.m.gui("AnchorVN trả Alice 1000 VND", K["AnchorVN"], [Payment(K["Alice"].public_key, self.vnd, "1000")]))
        self.sac = self.vnd.contract_id(nut.PASSPHRASE)
        self.ten[self.sac] = "SAC-VND"
        self.ks = khoa_instance(self.sac)

    def tl(self, t):
        return xdr.LedgerKey(xdr.LedgerEntryType.TRUSTLINE, trust_line=xdr.LedgerKeyTrustLine(
            self.K[t].xdr_account_id(), self.vnd.to_trust_line_asset_xdr_object()))

    def tk(self, t):
        return khoa_tai_khoan(self.K[t].public_key)

    def so_du_hd(self, cid, sac=None):
        return khoa_du_lieu(sac or self.sac, scval.to_vec([scval.to_symbol("Balance"), dc(cid)]))

    def doc(self, k):
        r = nut.http_post(self.s.m.q, "getledgerentryraw", {"key": [k.to_xdr()]})
        e = r.get("entries")  # cổng truy vấn bỏ trường này khi không có mục nào
        return xdr.LedgerEntry.from_xdr(e[0]["entry"]).data if e else None

    def so_du(self):
        r = {}
        for t in ("Alice", "Bob", "Dung"):
            x = self.doc(self.tl(t))
            r[t] = None if x is None else x.trust_line.balance.int64 / DV
        if hasattr(self, "e"):
            x = self.doc(self.so_du_hd(self.e))
            r["E (ContractData)"] = None if x is None else sv(x.contract_data.val)["amount"] / DV
        return r

    def dat_ten(self, x):
        if isinstance(x, dict):
            return {k: self.dat_ten(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self.dat_ten(v) for v in x]
        if isinstance(x, str):
            for k, t in self.ten.items():
                x = x.replace(k, t)
        return x

    def kt(self, r):
        """Thêm sự kiện hợp đồng và số dư vào kết quả một giao dịch."""
        h = r.get("hash") or r.get("ma_bam")
        t = self.s.sieu_du_lieu(h) if h else None
        r["su_kien"] = []
        if t is not None:
            for o in t.tx_apply_processing.v4.operations:
                for e in o.events:
                    cid = StrKey.encode_contract(e.contract_id.contract_id.hash)
                    b = e.body.v0
                    r["su_kien"].append(self.dat_ten([cid, [sv(x) for x in b.topics], sv(b.data)]))
        self.nk.append(r)
        return r

    def chay(self, ten, op, nguon=None, **kw):
        tx = self.s.gd(op, nguon=self.K.get(nguon), **kw)
        kq = self.s.gui(ten, tx)
        kq["ma_bam"] = tx.hash_hex()
        kq["nguon"] = nguon or "gốc"
        kq["byte_giao_dich"] = len(tx.to_xdr_object().to_xdr_bytes())
        self.kt(kq)
        kq["so_du"] = self.so_du()
        kq["tra_ve"] = self.dat_ten(kq.get("tra_ve"))
        return kq


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12800)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch13-")
    bat(d, a.http, "EMIT_CLASSIC_EVENTS=true")
    try:
        S = San(d, a.http)
        s, K = S.s, S.K
        pk = {t: k.public_key for t, k in K.items()}
        iss = S.tk("AnchorVN")
        S.chay("tạo SAC cho VND", lambda b: b.append_create_stellar_asset_contract_from_asset_op(S.vnd), rw=[S.ks])
        ma = S.doc(S.ks).contract_data.val.instance
        sac = {"dia_chi": S.sac, "executable": ma.executable.type.name,
               "luu_tru": S.dat_ten({str(sv(e.key)): sv(e.val) for e in ma.storage.sc_map})}
        S.chay("SAC.balance(Alice)", goi(S.sac, "balance", dc(pk["Alice"])), ro=[S.ks, S.tl("Alice")])
        ct = lambda tu, den, n, sac=S.sac: goi(sac, "transfer", dc(tu) if isinstance(tu, str) else tu, den, i128(n),  # noqa: E731
                                               auth=[nguon_tu_ky(nut_cay(sac, "transfer", [dc(tu), den, i128(n)]))])
        S.chay("Alice chuyển Bob 10, Bob chưa có đường tin cậy", ct(pk["Alice"], dc(pk["Bob"]), 10 * DV),
               "Alice", ro=[S.ks, iss], rw=[S.tl("Alice"), S.tl("Bob")])
        S.chay("SAC.trust(Bob)", goi(S.sac, "trust", dc(pk["Bob"]), auth=[nguon_tu_ky(nut_cay(S.sac, "trust", [dc(pk["Bob"])]))]),
               "Bob", ro=[S.ks, iss], rw=[S.tl("Bob"), S.tk("Bob")])
        S.chay("Alice chuyển Bob 10", ct(pk["Alice"], dc(pk["Bob"]), 10 * DV), "Alice",
               ro=[S.ks, iss], rw=[S.tl("Alice"), S.tl("Bob")])
        S.kt(s.m.gui("Alice trả Bob 10 bằng Payment", K["Alice"], [Payment(pk["Bob"], S.vnd, "10")]))
        mux = dc(MuxedAccount(pk["Bob"], 7).account_muxed)
        S.chay("Alice chuyển Bob 10, định danh mux 7", ct(pk["Alice"], mux, 10 * DV), "Alice",
               ro=[S.ks, iss], rw=[S.tl("Alice"), S.tl("Bob")])
        S.chay("AnchorVN chuyển Bob 5", ct(pk["AnchorVN"], dc(pk["Bob"]), 5 * DV), "AnchorVN",
               ro=[S.ks, iss], rw=[S.tl("Bob")])

        w = (WASM / "escrow.wasm").read_bytes()
        S.e, km, ki = s.trien_khai(w, b"ch13-escrow")
        S.ten[S.e] = "E"
        muc = lambda n: khoa_du_lieu(S.e, scval.to_vec([scval.to_symbol("Escrow"), scval.to_uint64(n)]))  # noqa: E731
        gio = lambda: nut.info(a.http)["ledger"]["closeTime"]  # noqa: E731

        def tao(n, ban, so, han):
            ds = [dc(pk["Alice"]), dc(pk[ban]), dc(pk["Carol"]), dc(S.sac), i128(so), scval.to_uint64(han)]
            cay = nut_cay(S.e, "create", ds, [nut_cay(S.sac, "transfer", [ds[0], dc(S.e), i128(so)])])
            return S.chay("create #%d: Alice ký quỹ %d cho %s" % (n, so // DV, ban), goi(S.e, "create", *ds, auth=[nguon_tu_ky(cay)]),
                          "Alice", ro=[km, S.ks, iss], rw=[ki, muc(n), S.so_du_hd(S.e), S.tl("Alice")])

        def giai(n, ban):
            ds = [scval.to_uint64(n), dc(pk["Carol"])]
            return S.chay("release #%d: Carol giải ngân cho %s" % (n, ban), goi(
                S.e, "release", *ds, auth=[nguon_tu_ky(nut_cay(S.e, "release", ds))]),
                "Carol", ro=[km, ki, S.ks, iss], rw=[muc(n), S.so_du_hd(S.e), S.tl(ban)])
        hoan = lambda n, t: S.chay(t, goi(S.e, "refund", scval.to_uint64(n)), ro=[km, ki, S.ks, iss],  # noqa: E731
                                   rw=[muc(n), S.so_du_hd(S.e), S.tl("Alice")])
        tao(0, "Bob", 400 * DV, gio() + 1_000_000)
        S.chay("số dư của E: SAC.balance(E)", goi(S.sac, "balance", dc(S.e)), ro=[S.ks, S.so_du_hd(S.e)])
        giai(0, "Bob")
        han = gio() + 100_000
        tao(1, "Dung", 100 * DV, han)
        giai(1, "Dung")
        hoan(1, "refund #1 trước hạn")
        while gio() < han:
            nut.dong_tay(a.http, bien=40_000)
        hoan(1, "refund #1 sau hạn, người lạ gọi")
        ttl = {t: s.muc(k) for t, k in (("E instance", ki), ("E mã", km), ("Escrow(0)", muc(0)),
                                        ("Balance(E)", S.so_du_hd(S.e)), ("SAC instance", S.ks))}

        # XLM: SAC tạo tài khoản G khi nhận đủ số dư tối thiểu (CAP-73).
        xlm = Asset.native()
        sx = xlm.contract_id(nut.PASSPHRASE)
        S.ten[sx] = "SAC-XLM"
        kx = khoa_instance(sx)
        S.chay("tạo SAC cho XLM", lambda b: b.append_create_stellar_asset_contract_from_asset_op(xlm), rw=[kx])
        tam = nut.http(a.http, "info")["info"]["ledger"]["baseReserve"] * 2
        for so, t in ((tam - 1, "chuyển XLM tới tài khoản mới, thiếu 1 stroop"), (tam, "chuyển XLM tới tài khoản mới, đủ dự trữ")):
            S.chay(t, ct(pk["Alice"], dc(pk["Moi"]), so, sx), "Alice", ro=[kx], rw=[S.tk("Alice"), S.tk("Moi")])
        m = S.doc(S.tk("Moi"))
        moi = {"so_du": m.account.balance.int64, "seq": m.account.seq_num.sequence_number.int64,
               "seq_so_cai": m.account.seq_num.sequence_number.int64 >> 32}
        S.chay("SAC-XLM.trust(Bob)", goi(sx, "trust", dc(pk["Bob"])), ro=[kx], rw=[S.tk("Bob")])
        kq = {"sac": sac, "wasm_byte": len(w), "buoc": S.nk, "ttl_cuoi": ttl, "du_tru_2": tam, "tai_khoan_moi": moi}
    finally:
        tat(d)
    (GOC / "ch13" / "ket-qua" / "ky-quy.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    print("\n", sac, "\n", ttl, "\n", moi)
    for b in S.nk:
        print("%-58s %s %s phí=%s %s" % (b.get("ten") or b.get("buoc"), b.get("so_cai"), (b.get("thao_tac") or [b["ma"]])[0], b.get("phi_thu"), b.get("so_do")))
        print("     ", b.get("so_du"), b.get("tra_ve"), b["su_kien"], (b.get("loi_chan_doan") or [])[:2])


if __name__ == "__main__":
    main()
