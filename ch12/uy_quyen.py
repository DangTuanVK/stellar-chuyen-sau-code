#!/usr/bin/env python3
"""Chương 12: ủy quyền thật trên nút độc lập với hợp đồng uy-quyen (X, Y: ví; D: hoán đổi;
H: tài khoản tùy biến có hạn mức).

  STELLAR_CORE=... python uy_quyen.py [THU_MUC_TAM] [--http 12720]

Nguồn giao dịch là tài khoản gốc (người chuyển hộ, trả phí); Alice và Bob chỉ ký phần ủy quyền.
Chạy trường hợp đúng, sau đó từng cách làm hỏng: ký thiếu nút con, dùng lại nonce, chữ ký hết hạn,
hạn quá xa, vết truy cập thiếu nonce, sai khóa; sau cùng là Alice tự làm nguồn giao dịch và H.
Kết quả: ket-qua/uy-quyen.json.
"""
import argparse
import hashlib
import json
import tempfile

from stellar_sdk import CreateAccount, auth

from nut12 import (GOC, S12, TEMP, WASM, bat, goi, khoa_du_lieu, khoa_tai_khoan, nut, scval, tat, xdr)
from stellar_sdk import Address
from thuvien import mau

i128, dc = scval.to_int128, scval.to_address
V1, V2 = xdr.SorobanCredentialsType.SOROBAN_CREDENTIALS_ADDRESS, xdr.SorobanCredentialsType.SOROBAN_CREDENTIALS_ADDRESS_V2


def nut_cay(cid, f, ds, con=()):
    return xdr.SorobanAuthorizedInvocation(
        function=xdr.SorobanAuthorizedFunction(
            xdr.SorobanAuthorizedFunctionType.SOROBAN_AUTHORIZED_FUNCTION_TYPE_CONTRACT_FN,
            contract_fn=xdr.InvokeContractArgs(Address(cid).to_xdr_sc_address(), scval.to_symbol(f).sym, list(ds))),
        sub_invocations=list(con))


def ky(ai, nonce, han, cay, khoa, loai=V1):
    """SorobanAuthorizationEntry do `khoa` ký; ai là tài khoản G (Keypair) hoặc hợp đồng C (hàm ký)."""
    c = xdr.SorobanAddressCredentials(Address(ai).to_xdr_sc_address(), xdr.Int64(nonce), xdr.Uint32(han),
                                      xdr.SCVal(xdr.SCValType.SCV_VOID))
    cr = xdr.SorobanCredentials(loai, **{"address" if loai == V1 else "address_v2": c})
    return auth.authorize_entry(xdr.SorobanAuthorizationEntry(cr, cay), khoa, han, nut.PASSPHRASE)


def nguon_tu_ky(cay):
    return xdr.SorobanAuthorizationEntry(
        xdr.SorobanCredentials(xdr.SorobanCredentialsType.SOROBAN_CREDENTIALS_SOURCE_ACCOUNT), cay)


def khoa_nonce(ai, n):
    return khoa_du_lieu(ai, xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_NONCE,
                                      nonce_key=xdr.SCNonceKey(nonce=xdr.Int64(n))), TEMP)


class San:
    """Đưa hợp đồng lên nút, tạo Alice và Bob, nạp 100 vào X cho Alice và 500 vào Y cho Bob."""
    def __init__(self, d, http):
        self.s = s = S12(d, http)
        self.A, self.B = mau.khoa("Alice"), mau.khoa("Bob")
        self.a, self.b = self.A.public_key, self.B.public_key
        s.m.gui("tạo Alice, Bob", s.goc, [CreateAccount(self.a, "1000"), CreateAccount(self.b, "1000")], phi=200)
        w = (WASM / "uy_quyen.wasm").read_bytes()
        (self.x, self.km, self.kx), (self.y, _, self.ky), (self.d, _, self.kd), (self.h, _, self.kh) = [
            s.trien_khai(w, b"ch12-uq-" + t) for t in (b"X", b"Y", b"D", b"H")]
        self.sd = lambda vi, ai: khoa_du_lieu(vi, dc(ai))
        self.nap(self.x, self.kx, self.a, 100)
        self.nap(self.y, self.ky, self.b, 500)

    def nap(self, vi, ki, ai, n):
        self.s.chay("nạp", goi(vi, "nap", dc(ai), i128(n)), ro=[ki, self.km], rw=[self.sd(vi, ai)])

    def so_du(self):
        r = []
        for vi in (self.x, self.y):
            for ai in (self.a, self.b):
                e = nut.http_post(self.s.m.q, "getledgerentryraw", {"key": [self.sd(vi, ai).to_xdr()]})["entries"]
                r.append(scval.from_int128(xdr.LedgerEntry.from_xdr(e[0]["entry"]).data.contract_data.val) if e else 0)
        return r

    def cay(self, ai, con=True):
        """Cây Alice (hoặc Bob) ký: D.doi(...) -> ví.chuyen(...)."""
        a, b = dc(self.a), dc(self.b)
        c = (nut_cay(self.x, "chuyen", [a, b, i128(10)]) if ai == self.a
             else nut_cay(self.y, "chuyen", [b, a, i128(50)]))
        return nut_cay(self.d, "doi", self.doi_so(), [c] if con else [])

    def doi_so(self):
        return [dc(self.a), dc(self.b), dc(self.x), dc(self.y), i128(10), i128(50)]

    def doi(self, ten, ds, nonce, bo_nonce=False, nguon=None):
        ro = [self.km, self.kx, self.ky, self.kd] + [khoa_tai_khoan(g) for g in (self.a, self.b)
                                                     if not (nguon and g == nguon.public_key)]
        rw = [self.sd(v, g) for v in (self.x, self.y) for g in (self.a, self.b)]
        rw += [] if bo_nonce else [khoa_nonce(*n) for n in nonce]
        r = self.s.chay(ten, goi(self.d, "doi", *self.doi_so(), auth=ds), ro=ro, rw=rw, nguon=nguon)
        r["so_du"] = self.so_du()
        return r

    def lcl(self):
        return nut.info(self.s.m.h)["ledger"]["num"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12720)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch12-")
    bat(d, a.http)
    kq = {}
    try:
        S = San(d, a.http)
        s, nk = S.s, []
        mx = s.cau_hinh()[1]["maxEntryTTL"]

        def thu(ten, n, *, con=True, han=None, khoa_a=None, loai=V1, **kw):
            han = S.lcl() + 1 + 100 if han is None else han
            ds = [ky(S.a, n, han, S.cay(S.a, con), khoa_a or S.A, loai), ky(S.b, n, han, S.cay(S.b), S.B, loai)]
            r = S.doi(ten, ds, [(S.a, n), (S.b, n)], **kw)
            r["han_ky"] = han
            nk.append(r)
            return ds

        cu = thu("đủ chữ ký, nonce 1", 1)
        kq["nonce_sau"] = {"Alice": s.muc(khoa_nonce(S.a, 1)), "Bob": s.muc(khoa_nonce(S.b, 1))}
        nk.append(S.doi("gửi lại đúng hai chữ ký cũ", cu, [(S.a, 1), (S.b, 1)]))
        thu("Alice ký thiếu nút con", 2, con=False)
        kq["nonce_2_sau_that_bai"] = s.muc(khoa_nonce(S.a, 2))["trang_thai"]
        thu("chữ ký đã hết hạn", 3, han=S.lcl())
        thu("hạn chữ ký quá xa", 4, han=S.lcl() + 1 + mx)
        thu("vết truy cập thiếu nonce", 5, bo_nonce=True)
        thu("sai khóa của Alice", 6, khoa_a=lambda p: ky_gia(p, S.B, S.A))
        thu("chứng thực ADDRESS_V2", 7, loai=V2)
        han = S.lcl() + 101
        nk.append(S.doi("Alice là nguồn giao dịch", [nguon_tu_ky(S.cay(S.a)), ky(S.b, 8, han, S.cay(S.b), S.B)],
                        [(S.b, 8)], nguon=S.A))
        kq["buoc"] = nk

        # Tài khoản tùy biến H: khóa của Alice, hạn mức 20 mỗi lần chuyển.
        s.chay("khởi tạo H", goi(S.h, "khoi_tao", scval.to_bytes(S.A.raw_public_key()), i128(20)), ro=[S.km], rw=[S.kh])
        S.nap(S.x, S.kx, S.h, 100)
        hm = []
        for n, (ten, so) in enumerate((("H chuyển 20", 20), ("H chuyển 21", 21)), 1):
            ts = [dc(S.h), dc(S.b), i128(so)]
            c = ky(S.h, n, S.lcl() + 101, nut_cay(S.x, "chuyen", ts), lambda p: scval.to_bytes(
                S.A.sign(hashlib.sha256(p.to_xdr_bytes()).digest())))
            hm.append(s.chay(ten, goi(S.x, "chuyen", *ts, auth=[c]), ro=[S.km, S.kx, S.kh],
                             rw=[S.sd(S.x, S.h), S.sd(S.x, S.b), khoa_nonce(S.h, n)]))
        kq["tai_khoan_tuy_bien"] = hm
    finally:
        tat(d)
    (GOC / "ch12" / "ket-qua" / "uy-quyen.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    print("\nnonce:", kq["nonce_sau"], kq["nonce_2_sau_that_bai"])
    for r in kq["buoc"] + kq["tai_khoan_tuy_bien"]:
        print("%-28s %s %s lệnh=%s %s\n      %s" % (r["ten"], r["so_cai"], r["thao_tac"], r["so_do"].get("cpu_insn"),
                                                   r.get("so_du"), r["loi_chan_doan"][:3]))


def ky_gia(p, khoa, xung):
    """Chữ ký của `khoa` nhưng ghi khóa công khai của `xung`."""
    c = khoa.sign(hashlib.sha256(p.to_xdr_bytes()).digest())
    return scval.to_vec([scval.to_map({scval.to_symbol("public_key"): scval.to_bytes(xung.raw_public_key()),
                                       scval.to_symbol("signature"): scval.to_bytes(c)})])


if __name__ == "__main__":
    main()
