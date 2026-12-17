#!/usr/bin/env python3
"""Chương 12: vòng đời của mục Soroban trên nút thật: gia hạn, hết hạn, trục xuất, khôi phục.

  STELLAR_CORE=... python ttl.py [THU_MUC_TAM] [--http 12700]

Nút độc lập với minPersistentTTL = 10 (TESTING_MINIMUM_PERSISTENT_ENTRY_LIFETIME) và quét trục
xuất từ tầng 1, để một mục đi hết vòng đời trong vài chục sổ cái. Mỗi bước ghi mã kết quả, phí
trong siêu dữ liệu, TTL trước và sau, và phí thuê tính lại bằng phi.py.
Kết quả: ket-qua/ttl.json.
"""
import argparse
import json
import tempfile

from nut12 import *  # noqa: F401,F403
from nut12 import GOC, PERS, S12, TEMP, WASM, bat, goi, khoa_du_lieu, meta, nut, phi, tat, u32


class Dien:
    def __init__(self, s):
        self.s, self.nk = s, []
        self.t, self.gh, self.p1 = s.cau_hinh()

    def buoc(self, ten, op, k=None, moi_dau=False, **kw):
        """Chạy một giao dịch; k: mục cần theo dõi. moi_dau: coi như mục mới (khôi phục)."""
        tr = self.s.muc(k) if k else None
        r = self.s.chay(ten, op, **kw)
        kq = {x: r.get(x) for x in ("ten", "so_cai", "ma", "thao_tac", "phi_thu", "tra_ve", "phi", "so_do", "loi_chan_doan")}
        if k:
            sau = self.s.muc(k)
            kq["truoc"], kq["sau"] = tr, sau
            if r["ma"] == "txSUCCESS" and r.get("phi") and sau["byte"]:
                moi = moi_dau or not tr["byte"] or tr["trang_thai"] != "live"
                # Kích thước tính thuê của mã hợp đồng gồm cả mô-đun trong bộ nhớ: không tính lại.
                if k.type == xdr.LedgerEntryType.CONTRACT_DATA and sau["ttl"]:
                    d = phi.ThayDoi(k.contract_data.durability == PERS, False, 0 if moi else tr["byte"],
                                    sau["byte"], 0 if moi else tr["ttl"], sau["ttl"])
                    kq["thue_tinh_lai"] = phi.phi_thue([d], self.t, self.p1, r["so_cai"])
        self.nk.append(kq)
        return r

    def toi(self, seq):
        """Đóng sổ cái rỗng tới khi sổ cái cuối là seq."""
        while nut.info(self.s.m.h)["ledger"]["num"] < seq:
            nut.dong_tay(self.s.m.h)

    def truc_xuat(self):
        """{khóa XDR: sổ cái} các khóa bị trục xuất theo siêu dữ liệu đóng sổ cái."""
        return {k.to_xdr(): lcm.v2.ledger_header.header.ledger_seq.uint32
                for lcm in meta.doc(self.s.m.d) if lcm.v == 2 for k in lcm.v2.evicted_keys}


from stellar_sdk import CreateAccount, xdr  # noqa: E402

from thuvien import mau  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12700)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch12-")
    bat(d, a.http, "TESTING_MINIMUM_PERSISTENT_ENTRY_LIFETIME=10", "OVERRIDE_EVICTION_PARAMS_FOR_TESTING=true",
        "TESTING_STARTING_EVICTION_SCAN_LEVEL=1", "TESTING_EVICTION_SCAN_SIZE=100000",
        "TESTING_MAX_ENTRIES_TO_ARCHIVE=100")
    try:
        s = S12(d, a.http)
        D = Dien(s)
        cid, km, ki = s.trien_khai((WASM / "luu_tru.wasm").read_bytes(), b"ch12-ttl")
        ro = [ki, km]
        P = [khoa_du_lieu(cid, u32(i)) for i in range(4)]
        T = [khoa_du_lieu(cid, u32(i), TEMP) for i in range(4)]
        gh = lambda n: (lambda b: b.append_extend_footprint_ttl_op(n))  # noqa: E731
        D.buoc("ExtendFootprintTTL instance, 3000", gh(3000), ki, ro=[ki])
        D.buoc("ExtendFootprintTTL mã, 3000", gh(3000), km, ro=[km])
        D.buoc("ghi P1 100 byte", goi(cid, "ghi", u32(1), u32(1), u32(100)), P[1], ro=ro, rw=[P[1]])
        D.buoc("ghi T1 100 byte", goi(cid, "ghi", u32(0), u32(1), u32(100)), T[1], ro=ro, rw=[T[1]])
        D.buoc("ghi P2 100 byte", goi(cid, "ghi", u32(1), u32(2), u32(100)), P[2], ro=ro, rw=[P[2]])
        D.buoc("P2 extend_ttl(5, 30)", goi(cid, "gia_han", u32(1), u32(2), u32(5), u32(30)), P[2], ro=ro + [P[2]])
        D.buoc("P2 extend_ttl(20, 30)", goi(cid, "gia_han", u32(1), u32(2), u32(20), u32(30)), P[2], ro=ro + [P[2]])
        D.buoc("P2 lớn lên 400 byte", goi(cid, "ghi", u32(1), u32(2), u32(400)), P[2], ro=ro, rw=[P[2]])
        mx = D.gh["maxEntryTTL"]
        D.buoc("P2 extend_ttl vượt trần", goi(cid, "gia_han", u32(1), u32(2), u32(100), u32(mx)), P[2], ro=ro + [P[2]])
        D.buoc("ghi T2 100 byte", goi(cid, "ghi", u32(0), u32(2), u32(100)), T[2], ro=ro, rw=[T[2]])
        D.buoc("T2 extend_ttl vượt trần", goi(cid, "gia_han", u32(0), u32(2), u32(100), u32(mx)), T[2], ro=ro + [T[2]])

        het = s.muc(P[1])["ttl"]
        D.toi(het)
        D.buoc("đọc P1 ngay sau khi hết hạn", goi(cid, "doc", u32(1), u32(1)), P[1], ro=ro + [P[1]])
        D.toi(max(het, s.muc(T[1])["ttl"] or 0))
        D.buoc("đọc T1 sau khi hết hạn", goi(cid, "doc", u32(0), u32(1)), T[1], ro=ro + [T[1]])
        D.toi(het + 40)
        tx = D.truc_xuat()
        ten = {k.to_xdr(): t for ks, c in ((P, "P"), (T, "T")) for i, k in enumerate(ks) for t in [c + str(i)]}
        kq_tx = {ten[k]: v for k, v in tx.items() if k in ten}
        D.buoc("đọc P1 sau khi trục xuất", goi(cid, "doc", u32(1), u32(1)), P[1], ro=ro, rw=[P[1]])
        D.buoc("RestoreFootprint P1", lambda b: b.append_restore_footprint_op(), P[1], rw=[P[1]])
        D.buoc("đọc P1 đã khôi phục", goi(cid, "doc", u32(1), u32(1)), P[1], ro=ro + [P[1]])
        D.buoc("ghi lại T1", goi(cid, "ghi", u32(0), u32(1), u32(50)), T[1], ro=ro, rw=[T[1]])
        D.toi(s.muc(P[1])["ttl"] + 40)
        tx2 = {ten[k]: v for k, v in D.truc_xuat().items() if k in ten}
        D.buoc("gọi kèm tự khôi phục P1", goi(cid, "doc", u32(1), u32(1)), P[1], ro=ro, rw=[P[1]], da_luu=[0])
        D.buoc("đánh dấu thừa: P1 đang sống", goi(cid, "doc", u32(1), u32(1)), P[1], ro=ro, rw=[P[1]], da_luu=[0])
        D.buoc("như trên, không đánh dấu", goi(cid, "doc", u32(1), u32(1)), P[1], ro=ro, rw=[P[1]])
        D.buoc("xóa P1", goi(cid, "xoa", u32(1), u32(1)), P[1], ro=ro, rw=[P[1]])
        # Hai giao dịch trong cùng sổ cái cùng kéo TTL của P3 (chỉ đọc): A tới 50, B tới 150.
        A = mau.khoa("Alice")
        s.m.gui("tạo Alice", s.goc, [CreateAccount(A.public_key, "1000")])
        D.buoc("ghi P3 100 byte", goi(cid, "ghi", u32(1), u32(3), u32(100)), P[3], ro=ro, rw=[P[3]])
        truoc = s.muc(P[3])
        ds = [s.gd(goi(cid, "gia_han", u32(1), u32(3), u32(n), u32(n)), ro=ro + [P[3]], nguon=k)
              for n, k in ((50, A), (150, s.goc))]
        for tx in ds:
            assert nut.http(a.http, "tx", {"blob": tx.to_xdr()})["status"] == "PENDING"
        nut.dong_tay(a.http)
        sau, seq = s.muc(P[3]), nut.info(a.http)["ledger"]["num"]
        cung = {"truoc": truoc, "sau": sau, "so_cai": seq, "thue": [
            s.sieu_du_lieu(tx.hash_hex()).tx_apply_processing.v4.soroban_meta.ext.v1.rent_fee_charged.int64 for tx in ds],
            "tinh_lai": [phi.phi_thue([phi.ThayDoi(True, False, truoc["byte"], truoc["byte"], truoc["ttl"], seq + n)],
                                      D.t, D.p1, seq) for n in (50, 150)]}
        print(cung)
        kq = {"hai_gia_han_cung_so_cai": cung, "gioi_han": D.gh, "phi_thue_1kb": D.p1, "truc_xuat_lan_1": kq_tx, "truc_xuat_lan_2": tx2, "buoc": D.nk}
    finally:
        tat(d)
    (GOC / "ch12" / "ket-qua" / "ttl.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    print("\ntrục xuất:", kq_tx, tx2)
    for b in D.nk:
        p = b["phi"] or {}
        print("%-34s %s %-38s %s->%s thuê %s tính lại %s | không hoàn %s/%s | %s" % (
            b["ten"], b["so_cai"], (b["thao_tac"] or [""])[0], (b.get("truoc") or {}).get("ttl"),
            (b.get("sau") or {}).get("ttl"), p.get("thue"), b.get("thue_tinh_lai"),
            p.get("khong_hoan"), p.get("tinh_lai_khong_hoan"), b["tra_ve"]))


if __name__ == "__main__":
    main()
