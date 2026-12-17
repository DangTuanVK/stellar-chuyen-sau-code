#!/usr/bin/env python3
"""Đếm số dòng mã C++ (.cpp, .h) và Rust (.rs) theo thư mục con của stellar-core/src,
không tính thư mục test/ và các tệp *Tests.cpp. Ghi ../ket-qua/dem-dong.csv.

  STELLAR_NGUON=<thư mục chứa stellar-core> python dem.py

Mặc định STELLAR_NGUON = <gốc sách>/code-stellar (kho mã của sách nằm ở <gốc sách>/code).
"""

import csv
import os
from collections import defaultdict
from pathlib import Path

GOC_CODE = Path(__file__).resolve().parents[2]
NGUON = Path(os.environ.get("STELLAR_NGUON", GOC_CODE.parent / "code-stellar"))
SRC = NGUON / "stellar-core" / "src"
DUOI = {".cpp", ".h", ".rs"}


def bo_qua(p: Path) -> bool:
    phan = p.relative_to(SRC).parts
    return ("test" in phan or p.name.endswith("Tests.cpp")
            or phan[0] == "protocol-curr" or phan[:2] == ("rust", "soroban"))


dem = defaultdict(lambda: [0, 0])          # thư mục -> [số tệp, số dòng]
for p in SRC.rglob("*"):
    if p.is_file() and p.suffix in DUOI and not bo_qua(p):
        thu_muc = p.relative_to(SRC).parts[0] if len(p.relative_to(SRC).parts) > 1 else "."
        with open(p, "rb") as f:
            dem[thu_muc][0] += 1
            dem[thu_muc][1] += sum(1 for _ in f)

# Định nghĩa XDR (submodule stellar-xdr) đếm riêng.
xdr = sorted((SRC / "protocol-curr" / "xdr").glob("*.x"))
dem["protocol-curr/xdr (*.x)"] = [len(xdr), sum(sum(1 for _ in open(x, "rb")) for x in xdr)]

hang = sorted(dem.items(), key=lambda kv: -kv[1][1])
ra = GOC_CODE / "ch01" / "ket-qua" / "dem-dong.csv"
ra.parent.mkdir(parents=True, exist_ok=True)
with open(ra, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["thu_muc", "so_tep", "so_dong"])
    for k, (t, d) in hang:
        w.writerow([k, t, d])
tong = sum(d for k, (t, d) in hang if not k.startswith("protocol-curr"))
for k, (t, d) in hang:
    print("%-26s %5d tệp %8d dòng" % (k, t, d))
print("Tổng C++/Rust (không kể XDR): %d dòng" % tong)
