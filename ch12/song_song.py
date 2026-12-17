#!/usr/bin/env python3
"""Chương 12: dựng pha Soroban song song, cài lại bằng Python và đối chiếu với nút thật.

  python song_song.py                                      chỉ phần Python (10 giao dịch mẫu)
  STELLAR_CORE=... python song_song.py nut [THU_MUC_TAM]   thêm đối chiếu với stellar-core

Phần Python cài lại herder/ParallelTxSetBuilder.cpp (Stage::tryAdd, first-fit tại chỗ, xếp lại
first-fit-decreasing, chọn số giai đoạn). Phần nút: nâng cấp cấu hình mạng (3 cụm mỗi giai đoạn,
60 triệu lệnh tuần tự mỗi sổ cái) bằng một ConfigUpgradeSet đặt trong mục tạm thời của hợp đồng
luu-tru, gửi 10 giao dịch từ 10 tài khoản, đóng một sổ cái và đọc tập giao dịch mà nút dựng; sau đó
lặp lại với 40 giao dịch sinh giả ngẫu nhiên. Kết quả: ket-qua/song-song.json.
"""
import hashlib
import json
import random
import re
import sys
import tempfile
from pathlib import Path

TRIEU = 1_000_000


class GiaoDich:
    def __init__(self, ten, lenh, phi, doc=(), ghi=()):
        self.ten, self.lenh, self.phi = ten, lenh, phi
        self.doc, self.ghi = frozenset(doc), frozenset(ghi)

    def xung_dot(self, k):
        return bool(self.ghi & (k.doc | k.ghi) or k.ghi & (self.doc | self.ghi))


class Cum:
    def __init__(self, ds):
        self.gd, self.lenh, self.thung = list(ds), sum(t.lenh for t in ds), None


class GiaiDoan:
    """class Stage: các cụm phụ thuộc thật, và cách xếp chúng vào C thùng."""
    def __init__(self, C, tran):
        self.C, self.tran, self.cum, self.thung, self.da_nen = C, tran, [], [0] * C, False

    def thu_them(self, t):
        if sum(c.lenh for c in self.cum) + t.lenh > self.tran * self.C:
            return False
        xd = [c for c in self.cum if any(t.xung_dot(k) for k in c.gd)]
        moi = Cum([t] + [k for c in xd for k in c.gd])
        if moi.lenh > self.tran:
            return False
        con = [c for c in self.cum if c not in xd]
        thung = list(self.thung)
        for c in xd:
            thung[c.thung] -= c.lenh
        for i in range(self.C):  # first-fit, giữ nguyên chỗ các cụm khác
            if thung[i] + moi.lenh <= self.tran:
                thung[i] += moi.lenh
                moi.thung = i
                self.cum, self.thung = con + [moi], thung
                return True
        if not xd:
            if self.da_nen:
                return False
            self.da_nen = True
        kq = self.xep_lai(con + [moi])
        if kq is None:
            return False
        self.cum, self.thung = kq
        return True

    def xep_lai(self, cum):
        """first-fit-decreasing: xếp lại từ đầu, cụm lớn trước."""
        cum, thung, cho = sorted(cum, key=lambda c: -c.lenh), [0] * self.C, []
        for c in cum:
            i = next((i for i in range(self.C) if thung[i] + c.lenh <= self.tran), None)
            if i is None:
                return None
            thung[i] += c.lenh
            cho.append(i)
        for c, i in zip(cum, cho):
            c.thung = i
        return cum, thung

    def ket_qua(self):
        """[[tên giao dịch] mỗi thùng không rỗng]."""
        r = [sorted(t.ten for c in self.cum if c.thung == i for t in c.gd) for i in range(self.C)]
        return [x for x in r if x]


def dung_voi(S, ds, C, L):
    gd = [GiaiDoan(C, L // S) for _ in range(S)]
    phi, bo = 0, []
    for t in sorted(ds, key=lambda t: -t.phi):
        if any(g.thu_them(t) for g in gd):
            phi += t.phi
        else:
            bo.append(t.ten)
    r = [g.ket_qua() for g in gd]
    return {"S": S, "giai_doan": [g for g in r if g], "phi": phi, "bo": bo}


def dung(ds, C, L, Smin=1, Smax=4):
    kq = [dung_voi(S, ds, C, L) for S in range(Smin, Smax + 1)]
    nguong = int(max(k["phi"] for k in kq) * 0.999)
    return min((k for k in kq if k["phi"] >= nguong), key=lambda k: len(k["giai_doan"])), kq


def mau_10():
    """t1 ghi mục nóng h; t2--t7 chỉ đọc h; t8--t10 độc lập."""
    r = [GiaoDich("t1", 20 * TRIEU, 1000, ghi=["h"])]
    r += [GiaoDich("t%d" % i, 10 * TRIEU, 1100 - 100 * i, ["h"], ["k%d" % i]) for i in range(2, 8)]
    return r + [GiaoDich("t%d" % i, 20 * TRIEU, 1100 - 100 * i, [], ["k%d" % i]) for i in range(8, 11)]


def mau_6():
    """Bài toán có lời giải của chương (C = 2, L = 40 triệu)."""
    return [GiaoDich("a", 20 * TRIEU, 600, [], ["p"]), GiaoDich("b", 10 * TRIEU, 500, ["p"], ["b"]),
            GiaoDich("c", 15 * TRIEU, 400, [], ["q"]), GiaoDich("d", 20 * TRIEU, 300, ["q"], ["d"]),
            GiaoDich("e", 10 * TRIEU, 200, ["p", "q"], ["e"]), GiaoDich("f", 5 * TRIEU, 100, [], ["f"])]


def mau_ngau_nhien(n, hat):
    g = random.Random(hat)
    lenh, phi = g.sample(range(3000, 25000), n), g.sample(range(200, 5000), n)
    r = []
    for i in range(n):
        ghi = {"k%d" % i} | ({"n%d" % g.randrange(6)} if g.random() < 0.35 else set())
        doc = {"n%d" % g.randrange(6) for _ in range(g.randrange(3))} - ghi
        r.append(GiaoDich("r%d" % i, lenh[i] * 1000, phi[i], doc, ghi))
    return r


def in_kq(ten, chon, kq):
    print(ten)
    for k in kq:
        print("  S=%d: %d giai đoạn, phí %d, bỏ %s%s" % (k["S"], len(k["giai_doan"]), k["phi"], k["bo"],
                                                         "   <- chọn" if k is chon else ""))
        for g in k["giai_doan"]:
            print("      ", g)


# ---------------------------------------------------------------- nút thật

def chay_nut(d, http, cac_mau, C, L):
    from stellar_sdk import CreateAccount, Keypair, StrKey, TransactionEnvelope, scval, xdr

    from nut12 import S12, WASM, bat, goi, khoa_du_lieu, meta, nut, phi, tat, u32
    bat(d, http, "SOROBAN_TRANSACTION_QUEUE_SIZE_MULTIPLIER_FOR_TESTING=8")
    kq = {}
    try:
        s = S12(d, http)
        cid, km, ki = s.trien_khai((WASM / "luu_tru.wasm").read_bytes(), b"ch12-ss")
        tk = [Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/ss-%d" % i).digest())
              for i in range(max(len(m) for m in cac_mau.values()))]
        s.m.gui("tạo tài khoản", s.goc, [CreateAccount(k.public_key, "1000") for k in tk], phi=100 * len(tk))

        # Nâng cấp cấu hình: đọc mục hiện có, sửa, ghi ConfigUpgradeSet vào mục tạm thời.
        I = xdr.ConfigSettingID
        doc = lambda i: xdr.LedgerEntry.from_xdr(nut.http_post(s.m.q, "getledgerentryraw", {"key": [  # noqa: E731
            phi.khoa_cau_hinh(i).to_xdr()]})["entries"][0]["entry"]).data.config_setting
        tt, pr = doc(I.CONFIG_SETTING_CONTRACT_COMPUTE_V0), doc(I.CONFIG_SETTING_CONTRACT_PARALLEL_COMPUTE_V0)
        tt.contract_compute.ledger_max_instructions = xdr.Int64(L)
        tt.contract_compute.tx_max_instructions = xdr.Int64(L)
        pr.contract_parallel_compute.ledger_max_dependent_tx_clusters = xdr.Uint32(C)
        b = xdr.ConfigUpgradeSet([tt, pr]).to_xdr_bytes()
        bam = hashlib.sha256(b).digest()
        s.chay("đặt ConfigUpgradeSet", goi(cid, "nang_cap", scval.to_bytes(b)), ro=[km, ki],
               rw=[khoa_du_lieu(cid, scval.to_bytes(bam), xdr.ContractDataDurability.TEMPORARY)])
        khoa = xdr.ConfigUpgradeSetKey(xdr.ContractID(xdr.Hash(StrKey.decode_contract(cid))), xdr.Hash(bam))
        print("upgrades:", nut.http(http, "upgrades", {"mode": "set", "upgradetime": "1970-01-01T00:00:00Z",
                                                       "configupgradesetkey": khoa.to_xdr()}))
        nut.dong_tay(http)
        gh = s.cau_hinh()[1]
        kq["sau_nang_cap"] = {k: gh[k] for k in ("ledgerMaxInstructions", "txMaxInstructions", "ledgerMaxDependentTxClusters")}
        print(kq["sau_nang_cap"])
        assert gh["ledgerMaxDependentTxClusters"] == C
        nut.http(http, "ll", {"level": "debug", "partition": "Herder"})
        for ten, ds in cac_mau.items():
            chi_so = {k: i for i, k in enumerate(sorted({x for t in ds for x in t.doc | t.ghi}))}
            kh = lambda x: khoa_du_lieu(cid, u32(1000 * (1 + list(cac_mau).index(ten)) + chi_so[x]))  # noqa: E731
            bam_ten = {}
            for t, k in zip(ds, tk):
                rieng = next(iter(sorted(t.ghi)))
                tx = s.gd(goi(cid, "ghi", u32(1), kh(rieng).contract_data.key, u32(8)), ro=[km, ki] + [kh(x) for x in sorted(t.doc)],
                          rw=[kh(x) for x in sorted(t.ghi)], nguon=k, lenh=t.lenh, phi_bh=t.phi)
                g = nut.http(http, "tx", {"blob": tx.to_xdr()})
                assert g.get("status") == "PENDING", (t.ten, g)
                bam_ten[tx.hash_hex()] = t.ten
            nut.dong_tay(http)
            lcm = list(meta.doc(d))[-1].v2
            tong = lcm.tx_set.v1_tx_set
            ss = tong.phases[1].parallel_txs_component
            giai = [sorted(sorted(bam_ten[TransactionEnvelope(
                TransactionEnvelope.from_xdr(e.to_xdr(), nut.PASSPHRASE).transaction, nut.PASSPHRASE).hash().hex()]
                for e in c.dependent_tx_cluster) for c in g.parallel_tx_execution_stage) for g in ss.execution_stages]
            ap = [bam_ten.get(t.result.transaction_hash.hash.hex()) for t in lcm.tx_processing]
            kq[ten] = {"giai_doan": giai, "phi_co_so": ss.base_fee.int64 if ss.base_fee else None,
                       "thu_tu_ap_dung": ap,
                       "ma": sorted({t.result.result.result.code.name for t in lcm.tx_processing}),
                       "so_cai": lcm.ledger_header.header.ledger_seq.uint32}
            # Dọn hàng đợi: đóng thêm cho tới khi mọi giao dịch bị hoãn được áp dụng.
            for _ in range(6):
                nut.dong_tay(http)
    finally:
        tat(d)  # nút dừng thì nhật ký được ghi hết ra tệp
    nk = re.findall(r"nomination: (\d+) stages => (\d+) total", (Path(d) / "nut.log").read_text(errors="replace"))
    kq["nhat_ky"] = [[[int(a), int(b)] for a, b in nk[i:i + 4]] for i in range(0, len(nk), 4) if nk[i:i + 4] != [("0", "0")] * 4]
    return kq


def main():
    C, L = 3, 60 * TRIEU
    cac_mau = {"mau_10": mau_10(), **{"ngau_nhien_%d" % h: mau_ngau_nhien(40, h) for h in (1, 2, 3)}}
    kq = {"C": C, "L": L}
    for ten, ds in cac_mau.items():
        chon, tat_ca = dung(ds, C, L)
        in_kq(ten, chon, tat_ca)
        kq[ten] = {"giao_dich": [[t.ten, t.lenh, t.phi, sorted(t.doc), sorted(t.ghi)] for t in ds],
                   "chon_S": chon["S"], "python": tat_ca}
    chon, kq["mau_6"] = dung(mau_6(), 2, 40 * TRIEU)
    in_kq("mau_6 (C = 2, L = 40 triệu)", chon, kq["mau_6"])
    if len(sys.argv) > 1 and sys.argv[1] == "nut":
        goc = Path(__file__).resolve().parent
        sys.path.insert(0, str(goc))
        d = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="ch12-")
        r = chay_nut(d, 12740, cac_mau, C, L)
        kq["sau_nang_cap"], kq["nhat_ky"] = r.pop("sau_nang_cap"), r.pop("nhat_ky")
        chuan = lambda g: sorted(sorted(sorted(c) for c in x) for x in g)  # noqa: E731
        for ten, v in r.items():
            chon = next(k for k in kq[ten]["python"] if k["S"] == kq[ten]["chon_S"])
            v["khop_tap"] = chuan(v["giai_doan"]) == chuan(chon["giai_doan"])
            v["khop_phi"] = [[len(k["giai_doan"]), k["phi"]] for k in kq[ten]["python"]] in kq["nhat_ky"]
            kq[ten]["nut"] = v
            print(ten, "khớp tập:", v["khop_tap"], "khớp phí từng S:", v["khop_phi"], "phí cơ sở:", v["phi_co_so"], v["ma"])
            print("   ", v["giai_doan"], "\n    áp dụng:", v["thu_tu_ap_dung"])
        (goc / "ket-qua" / "song-song.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")


if __name__ == "__main__":
    main()
