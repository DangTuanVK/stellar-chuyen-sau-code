#!/usr/bin/env python3
"""Chương 10: kho lịch sử của một nút độc lập, Bucket List thật so với mô phỏng, và bắt kịp.

  STELLAR_CORE=/đường/dẫn/stellar-core python kho_lich_su.py [THU_MUC_TAM] [--http 12500]

1. Nút độc lập đóng sổ cái thủ công, có kho lịch sử tệp cục bộ; các tài khoản thử:
     Alice: tạo ở sổ cái 4, không đụng tới nữa;
     Bob:   tạo ở 4, gửi thanh toán ở 5 và 70 (sửa);
     Carol: tạo ở 6, gộp vào gốc (xóa) ở 9, tạo lại ở 12.
   Đóng tới sổ cái 200 (ba điểm kiểm: 63, 127, 191).
2. Với mỗi điểm kiểm: đọc HAS; SHA-256 của mỗi tệp bucket phải bằng tên tệp; tính lại
   bucketListHash từ HAS và so với tiêu đề sổ cái; tìm các tài khoản trong từng bucket và so
   vị trí, loại mục với BucketListNho (bucket_list.py).
3. Nút mới bắt kịp từ kho với năm phạm vi, so với công thức calculateCatchupRange (bat_kip.py):
   dải tiêu đề được kiểm, số tệp tải theo loại, sổ cái đầu và cuối chạy lại lấy từ nhật ký.
4. Bắt kịp từ bản sao kho bị sửa (một bucket; một tiêu đề sổ cái) và với băm tin cậy sai.
--chi-bat-kip: dùng lại kho đã có trong THU_MUC_TAM, chỉ làm bước 2--4.
Kết quả: ket-qua/kho-lich-su.json.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang"), str(GOC / "ch10")]

from stellar_sdk import AccountMerge, Asset, CreateAccount, Payment, xdr  # noqa: E402

import meta  # noqa: E402
import nut  # noqa: E402
from bat_kip import pham_vi  # noqa: E402
from bucket_list import DEAD, INIT, LIVE, BucketListNho  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

KET_QUA = GOC / "ch10" / "ket-qua"
CUOI = 200
RONG = "0" * 64


def lich_su(doc, ghi=True):
    """Các dòng cấu hình [HISTORY.local]; doc: thư mục kho (tương đối hoặc tuyệt đối)."""
    d = ["", "[HISTORY.local]", 'get="cp %s/{0} {1}"' % doc]
    if ghi:
        d += ['put="cp {0} %s/{1}"' % doc, 'mkdir="mkdir -p %s/{0}"' % doc]
    return d


def ban_ghi(tep):
    with gzip.open(tep) as f:
        du = f.read()
    i = 0
    while i < len(du):
        n = struct.unpack(">I", du[i:i + 4])[0] & 0x7FFFFFFF
        yield xdr.BucketEntry.from_xdr_bytes(du[i + 4:i + 4 + n])
        i += 4 + n


def duong_bucket(kho, h):
    return kho / "bucket" / h[:2] / h[2:4] / h[4:6] / ("bucket-%s.xdr.gz" % h)


def bam_tang(ds):
    """SHA256(SHA256(curr0||snap0) || ... || SHA256(curr10||snap10))."""
    t = hashlib.sha256()
    for m in ds:
        t.update(hashlib.sha256(bytes.fromhex(m["curr"]) + bytes.fromhex(m["snap"])).digest())
    return t.digest()


def doc_diem_kiem(kho, seq, ten_khoa, header_hash, bl):
    has = json.loads((kho / ("history/%02x/%02x/%02x/history-%08x.json" % (
        seq >> 24, (seq >> 16) & 255, (seq >> 8) & 255, seq))).read_text())
    live, nong = has["currentBuckets"], has["hotArchiveBuckets"]
    r = {"diem_kiem": seq, "version": has["version"], "currentLedger": has["currentLedger"],
         "bucketListHash_tu_HAS": hashlib.sha256(bam_tang(live) + bam_tang(nong)).hexdigest(),
         "bucketListHash_tieu_de": header_hash, "hot_archive": sorted({m[o][:8] for m in nong for o in ("curr", "snap")}), "tang": [], "bam_tep_dung": True}
    thay = {t: [] for t in ten_khoa.values()}
    for i, m in enumerate(live):
        for o in ("curr", "snap"):
            h = m[o]
            if h == RONG:
                continue
            tep = duong_bucket(kho, h)
            r["bam_tep_dung"] &= hashlib.sha256(gzip.open(tep).read()).hexdigest() == h
            dem = {}
            for e in ban_ghi(tep):
                loai = e.type.name
                dem[loai] = dem.get(loai, 0) + 1
                if loai == "METAENTRY":
                    continue
                if loai == "DEADENTRY":
                    k = e.dead_entry
                    tk = k.account.account_id if k.type == xdr.LedgerEntryType.ACCOUNT else None
                else:
                    k = e.live_entry.data
                    tk = k.account.account_id if k.type == xdr.LedgerEntryType.ACCOUNT else None
                if tk is not None:
                    t = ten_khoa.get(tk.account_id.ed25519.uint256.hex())
                    if t:
                        sc = None if loai == "DEADENTRY" else e.live_entry.last_modified_ledger_seq.uint32
                        thay[t].append([i, o, loai.replace("ENTRY", ""), sc])
            r["tang"].append({"tang": i, "o": o, "bucket": h[:8], "muc": dem})
        if m["next"]["state"]:
            r.setdefault("next", []).append({"tang": i, **{k: (v[:8] if isinstance(v, str) else v)
                                                          for k, v in m["next"].items() if k != "shadow"}})
    r["tai_khoan"] = thay
    mp = {t: [[i, o, loai, None if loai == DEAD else l] for i, o, loai, l in bl.tim(t)] for t in thay}
    r["mo_phong"] = mp
    r["khop_mo_phong"] = mp == thay
    return r


def cay(kho):
    kq = {}
    for goc, _, tep in os.walk(kho):
        for t in tep:
            loai = Path(goc).relative_to(kho).parts[0]
            a = kq.setdefault(loai, {"so_tep": 0, "byte": 0})
            a["so_tep"] += 1
            a["byte"] += (Path(goc) / t).stat().st_size
    return kq


def nut_moi(x, kho, http):
    shutil.rmtree(x, ignore_errors=True)
    x.mkdir()
    (x / "stellar-core.cfg").write_text(nut.cfg_nut(
        "doc-lap", http, http + 20, http + 1, True, True, them=lich_su(kho, ghi=False)
    ).replace('METADATA_OUTPUT_STREAM="meta.xdr"\n', ""))
    nut.chay_core(str(x), "new-db")


def doc_nhat_ky(x):
    t = (x / "nut.log").read_text(errors="replace")
    v = re.search(r"Verifying ledgers \[(\d+),(\d+)\)", t)
    dong = [int(n) for n in re.findall(r"Ledger close complete: (\d+)", t)]
    tai = {}
    for loai in re.findall(r"to download (bucket|ledger|transactions|history)-", t):
        tai[loai] = tai.get(loai, 0) + 1
    return {"kiem_tieu_de": [int(v.group(1)), int(v.group(2)) - 1] if v else None,
            "chay_lai": [dong[0], dong[-1]] if dong else None, "tep_tai": tai,
            "bo_qua_kiem_bam_SCP": "Skipping verification for ledger" in t}


def bat_kip(x, kho, http, tham_so):
    """Chạy catchup trên nút mới; trả về (mã thoát, các dòng lỗi đầu tiên)."""
    nut_moi(x, kho, http)
    r = subprocess.run([nut.CORE, "catchup"] + tham_so + ["--conf", "stellar-core.cfg"], cwd=str(x),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    loi = [re.sub(r"^\S+ \S+ ", "", dong)[:200] for dong in (x / "nut.log").read_text(errors="replace").split("\n")
           if re.search(r" (ERROR|FATAL)\]|FAILED verifying hash|(expected|computed) hash", dong)]
    loi = [re.sub(r"buckets/tmp/catchup-[0-9a-f]+/", "", x) for x in loi]
    return r.returncode, [[x, loi.count(x)] for x in dict.fromkeys(loi)][:4]


def gia_mao(d, kho, http, tieu_de):
    """Ba thí nghiệm giả mạo; mỗi thí nghiệm trên một bản sao của kho."""
    kq = []
    # (a) đổi một byte trong bucket lớn nhất của điểm kiểm 127.
    k = d / "kho-a"
    shutil.rmtree(k, ignore_errors=True)
    shutil.copytree(kho, k)
    has = json.loads((k / "history/00/00/00/history-0000007f.json").read_text())
    tep = duong_bucket(k, has["currentBuckets"][3]["curr"])
    du = bytearray(gzip.open(tep).read())
    du[len(du) // 2] ^= 1
    tep.write_bytes(gzip.compress(bytes(du)))
    ma, loi = bat_kip(d / "gm-a", k, http, ["127/0"])
    kq.append({"gia_mao": "một bit trong bucket %s" % has["currentBuckets"][3]["curr"][:8], "ma_thoat": ma, "loi": loi})
    # (b) sửa feePool của tiêu đề sổ cái 100, ghi lại trường hash cho khớp nội dung.
    k = d / "kho-b"
    shutil.rmtree(k, ignore_errors=True)
    shutil.copytree(kho, k)
    tep = k / "ledger/00/00/00/ledger-0000007f.xdr.gz"
    du, ra, i = gzip.open(tep).read(), b"", 0
    while i < len(du):
        n = struct.unpack(">I", du[i:i + 4])[0] & 0x7FFFFFFF
        e = xdr.LedgerHeaderHistoryEntry.from_xdr_bytes(du[i + 4:i + 4 + n])
        if e.header.ledger_seq.uint32 == 100:
            e.header.fee_pool.int64 += 1
            e.hash.hash = hashlib.sha256(e.header.to_xdr_bytes()).digest()
        b = e.to_xdr_bytes()
        ra += struct.pack(">I", len(b) | 0x80000000) + b
        i += 4 + n
    tep.write_bytes(gzip.compress(ra))
    ma, loi = bat_kip(d / "gm-b", k, http, ["191/100"])
    kq.append({"gia_mao": "feePool của sổ cái 100, trường hash tính lại", "ma_thoat": ma, "loi": loi})
    # (c) kho thật, băm tin cậy đúng rồi sai.
    dung = tieu_de[191][1]
    ma, loi = bat_kip(d / "gm-c1", kho, http, ["191/0", "--trusted-hash", dung])
    kq.append({"gia_mao": "không; --trusted-hash đúng", "ma_thoat": ma, "loi": loi,
               "bo_qua_kiem_bam_SCP": doc_nhat_ky(d / "gm-c1")["bo_qua_kiem_bam_SCP"]})
    ma, loi = bat_kip(d / "gm-c2", kho, http, ["191/0", "--trusted-hash", "00" * 32])
    kq.append({"gia_mao": "không; --trusted-hash sai", "ma_thoat": ma, "loi": loi})
    return kq


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12500)
    p.add_argument("--chi-bat-kip", action="store_true")
    a = p.parse_args()
    d = Path(a.thu_muc or tempfile.mkdtemp(prefix="ch10-"))
    n = d / "nut"
    n.mkdir(parents=True, exist_ok=True)
    if not a.chi_bat_kip:
        (n / "stellar-core.cfg").write_text(nut.cfg_nut(
            "doc-lap", a.http, a.http + 20, a.http + 1, True, True, them=lich_su("lich-su")))
        nut.chay_core(str(n), "new-db")
        nut.chay_core(str(n), "new-hist", "local")
        nut.chay_core(str(n), "run", nen=True)
    goc = nut.khoa_root()
    A, B, C = mau.ALICE, mau.BOB, mau.CAROL
    ten_khoa = {k.raw_public_key().hex(): t for k, t in ((A, "Alice"), (B, "Bob"), (C, "Carol"))}

    def tao(*ks):
        return [CreateAccount(k.public_key, "1000") for k in ks]
    # sổ cái -> (nguồn, thao tác, thay đổi ròng trên các tài khoản theo dõi)
    su_kien = {
        4: (goc, tao(A, B), {"Alice": INIT, "Bob": INIT}),
        5: (B, [Payment(goc.public_key, Asset.native(), "1")], {"Bob": LIVE}),
        6: (goc, tao(C), {"Carol": INIT}),
        9: (C, [AccountMerge(goc.public_key)], {"Carol": DEAD}),
        12: (goc, tao(C), {"Carol": INIT}),
        70: (B, [Payment(goc.public_key, Asset.native(), "1")], {"Bob": LIVE}),
    }
    kq = {"su_kien": {str(l): v for l, (_, _, v) in su_kien.items()}}
    if not a.chi_bat_kip:
        try:
            nut.cho(lambda: nut.info(a.http), "cổng HTTP mở")
            nut.nang_cap(a.http)
            m = Mang(str(n), a.http)
            while True:
                so = nut.info(a.http)["ledger"]["num"]
                if so >= CUOI:
                    break
                if so + 1 in su_kien:
                    nguon, ops, _ = su_kien[so + 1]
                    # Không dùng m.gui: sau khi gộp, tài khoản nguồn không còn để chờ số thứ tự.
                    tx = m.dung(nguon, ops)
                    tx.sign(nguon)
                    assert nut.http(a.http, "tx", {"blob": tx.to_xdr()})["status"] == "PENDING"
                    nut.dong_tay(a.http)
                    r = meta.ket_qua(str(n), tx.hash_hex())
                    assert r["so_cai"] == so + 1 and r["ma"] == "txSUCCESS", r
                else:
                    nut.dong_tay(a.http)
            nut.cho(lambda: (n / "lich-su/history/00/00/00/history-000000bf.json").exists(),
                    "điểm kiểm 191 được công bố")
        finally:
            nut.lenh_dung(argparse.Namespace(thu_muc=str(n)))

    tieu_de = {}
    for lcm in meta.doc(str(n)):
        h = (lcm.v2 or lcm.v1 or lcm.v0).ledger_header
        tieu_de[h.header.ledger_seq.uint32] = (h.header.bucket_list_hash.hash.hex(), h.hash.hash.hex())
    kho = n / "lich-su"
    kq["kho"] = cay(kho)
    bl, kq["diem_kiem"] = BucketListNho(), []
    for l in range(1, 192):
        bl.them_lo(l, su_kien[l][2] if l in su_kien else {})
        if l in (63, 127, 191):
            kq["diem_kiem"].append(doc_diem_kiem(kho, l, ten_khoa, tieu_de[l][0], bl))

    # Bắt kịp từ kho bằng nút mới (cơ sở dữ liệu rỗng).
    kq["bat_kip"] = []
    for i, (dich, dem) in enumerate(((127, 0), (150, 0), (191, 100), (50, 10), (191, 1000))):
        x = d / ("bat-kip-%d" % i)
        nut_moi(x, kho, a.http + 5)
        nut.chay_core(str(x), "catchup", "%d/%d" % (dich, dem))
        o = subprocess.run([nut.CORE, "offline-info", "--conf", "stellar-core.cfg"], cwd=str(x),
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout
        so = json.loads(o[o.index("{"):])["info"]["ledger"]
        kq["bat_kip"].append({"lenh": "catchup %d/%d" % (dich, dem), "cong_thuc": pham_vi(1, dich, dem),
                              "lcl_sau": so["num"], "bam_khop": so["hash"] == tieu_de[so["num"]][1],
                              **doc_nhat_ky(x)})
    kq["gia_mao"] = gia_mao(d, kho, a.http + 5, tieu_de)
    KET_QUA.mkdir(exist_ok=True)
    (KET_QUA / "kho-lich-su.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    for r in kq["diem_kiem"]:
        print(r["diem_kiem"], "bucketListHash khớp:", r["bucketListHash_tu_HAS"] == r["bucketListHash_tieu_de"],
              "| tệp đúng băm:", r["bam_tep_dung"], "| khớp mô phỏng:", r["khop_mo_phong"], r["tai_khoan"])
    print(json.dumps(kq["kho"]))
    for r in kq["bat_kip"] + kq["gia_mao"]:
        print(r)


if __name__ == "__main__":
    main()
