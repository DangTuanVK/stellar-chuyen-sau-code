#!/usr/bin/env python3
"""Chương 9: thời điểm đóng mili giây (CAP-88) và đường ống đóng sổ cái trên mạng 4 nút thật.

  STELLAR_CORE=/đường/dẫn/stellar-core python thoi_diem_dong.py [THU_MUC_TAM] [--http 12460] [--so 8]

Dựng mạng 4 nút A--D của Chương 6 (đồng hồ thật, không phải đồng hồ ảo của nút độc lập),
chờ mạng đóng thêm --so sổ cái, sau đó đọc nhật ký của nút A. Với mỗi sổ cái N:
  - "Got consensus: [seq=N, ..., ct: <giây>.<mili giây>]"  thời điểm đóng đồng thuận;
  - dấu thời gian (giờ thật của nút) hai dòng "Got consensus" và "Ledger close complete: N"
    (dòng "applying ledger N" chỉ có khi sổ cái có giao dịch).
--chi-doc: không dựng mạng, chỉ đọc lại nhật ký trong THU_MUC_TAM.
Kết quả: ket-qua/thoi-diem-dong.json.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
KET_QUA = GOC / "ch09" / "ket-qua"

RE_GOT = re.compile(r"^(\S+) .*Got consensus: \[seq=(\d+), .*txs=(\d+).* sv: \[ (\S+)@(\S+) txH: \w+, ct: ([\d.]+)")
RE_APP = re.compile(r"^(\S+) .*applying ledger (\d+) ")
RE_XONG = re.compile(r"^(\S+) .*Ledger close complete: (\d+)\b")


def giay(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f").timestamp()


def doc_nhat_ky(tep):
    sc = {}
    with open(tep, encoding="utf8", errors="replace") as f:
        for dong in f:
            m = RE_GOT.search(dong)
            if m:
                sc.setdefault(int(m.group(2)), {}).update(
                    got=m.group(1), txs=int(m.group(3)), loai=m.group(4), de_xuat=m.group(5),
                    ct=m.group(6))
                continue
            m = RE_APP.search(dong)
            if m:
                sc.setdefault(int(m.group(2)), {}).setdefault("apply", m.group(1))
                continue
            m = RE_XONG.search(dong)
            if m:
                sc.setdefault(int(m.group(2)), {}).setdefault("xong", m.group(1))
    return sc


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12460)
    p.add_argument("--so", type=int, default=8)
    p.add_argument("--chi-doc", action="store_true")
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch09-mang4-")
    nut = [sys.executable, str(GOC / "mang" / "nut.py")]
    if a.chi_doc:
        pass
    else:
      try:
        subprocess.run(nut + ["mang4", d, "--http", str(a.http), "--peer", str(a.http + 20),
                              "--so-ledger", str(a.so)], check=True)
      finally:
        subprocess.run(nut + ["dung", d])
    sc = doc_nhat_ky(Path(d) / "A" / "nut.log")
    kq = []
    truoc = None
    for n in sorted(sc):
        x = sc[n]
        if not all(k in x for k in ("got", "xong", "ct")):
            continue
        ct_ms = round(float(x["ct"]) * 1000)
        r = {"so_cai": n, "loai_gia_tri": x["loai"], "nut_de_xuat": x["de_xuat"],
             "closeTimeMs": ct_ms, "closeTime": ct_ms // 1000,
             "so_giao_dich": x["txs"],
             "got_den_xong_ms": round((giay(x["xong"]) - giay(x["got"])) * 1000),
             "got_luc": x["got"]}
        if truoc is not None:
            r["cach_truoc_ms"] = ct_ms - truoc
        truoc = ct_ms
        kq.append(r)
    KET_QUA.mkdir(exist_ok=True)
    (KET_QUA / "thoi-diem-dong.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False),
                                                 encoding="utf8")
    for r in kq:
        print(r)


if __name__ == "__main__":
    main()
