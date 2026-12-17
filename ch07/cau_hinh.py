#!/usr/bin/env python3
"""Các lỗi cấu hình quorum set mà stellar-core báo khi nạp tệp cấu hình.

  STELLAR_CORE=/đường/dẫn/stellar-core python cau_hinh.py [THU_MUC_TAM]

Với mỗi trường hợp, chương trình ghi một tệp cấu hình nhỏ cho nút A (khóa như code/mang/nut.py)
và chạy `stellar-core new-db --conf <tệp>` trong thư mục riêng; Config::processConfig và
Config::validateConfig chạy khi nạp cấu hình. Ghi mã thoát và các dòng ERROR/FATAL vào
ket-qua/cau-hinh.json.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from stellar_sdk import Keypair

DAY = Path(__file__).resolve().parent
CORE = os.environ.get("STELLAR_CORE", "stellar-core")


def khoa(ten):
    return Keypair.from_raw_ed25519_seed(hashlib.sha256(("stellar-chuyen-sau/nut-" + ten).encode()).digest())


DAU = """NETWORK_PASSPHRASE="Standalone Network ; February 2017"
NODE_SEED="{seed}"
NODE_IS_VALIDATOR=true
DATABASE="sqlite3://stellar.db"
BUCKET_DIR_PATH="buckets"
RUN_STANDALONE=false
{them}
"""


def qset(nguong, ten, long=""):
    v = ", ".join('"%s"' % khoa(t).public_key for t in ten)
    return "[QUORUM_SET%s]\nTHRESHOLD_PERCENT=%d\nVALIDATORS=[%s]\n" % (long, nguong, v)


def validators(ds, minh):
    """minh: tên nút cục bộ; Config::addSelfToValidators tự thêm nút này nên không liệt kê lại."""
    out = []
    for ten, dom, cl in ds:
        if ten == minh:
            continue
        # Chất lượng khai ở [[HOME_DOMAINS]]; HIGH/CRITICAL bắt buộc có kho lịch sử (HISTORY).
        out.append('[[VALIDATORS]]\nNAME="%s"\nHOME_DOMAIN="%s"\nPUBLIC_KEY="%s"\n'
                   'HISTORY="curl -sf http://%s/{0} -o {1}"\n'
                   % (ten, dom, khoa(ten).public_key, dom))
    doms = sorted({d for _, d, _ in ds})
    for d in doms:
        out.append('[[HOME_DOMAINS]]\nHOME_DOMAIN="%s"\nQUALITY="%s"\n' % (d, next(c for _, x, c in ds if x == d)))
    return "\n".join(out)


ABCD = ["A", "B", "C", "D"]
TRUONG_HOP = {
    "3/4 (67%)": ("", qset(67, ABCD)),
    "2/4 (50%)": ("", qset(50, ABCD)),
    "2/4 (50%), UNSAFE_QUORUM": ("UNSAFE_QUORUM=true", qset(50, ABCD)),
    "4/4 (100%)": ("", qset(100, ABCD)),
    "3/4, FAILURE_SAFETY=0": ("FAILURE_SAFETY=0", qset(67, ABCD)),
    "nút trùng": ("", qset(67, ABCD) + "\n" + qset(67, ["A", "E"], ".X")),
    "lồng 5 tầng": ("", qset(67, ["A", "B"]) + "".join(
        "\n" + qset(100, ["N%d" % i, "M%d" % i], "".join(".L%d" % j for j in range(1, i + 1)))
        for i in range(1, 6))),
    "HIGH chỉ 2 nút": ('NODE_HOME_DOMAIN="a.org"', validators([("A", "a.org", "HIGH"), ("B", "a.org", "HIGH"),
                                         ("C", "c.org", "HIGH"), ("D", "c.org", "HIGH"),
                                         ("E", "c.org", "HIGH")], "A")),
    "sinh tự động VD5": ('NODE_HOME_DOMAIN="x.org"', validators([("x1", "x.org", "HIGH"), ("x2", "x.org", "HIGH"),
                                          ("x3", "x.org", "HIGH"), ("y1", "y.org", "HIGH"),
                                          ("y2", "y.org", "HIGH"), ("y3", "y.org", "HIGH"),
                                          ("z1", "z.org", "MEDIUM")], "x1")),
    "sinh tự động VD5b": ('NODE_HOME_DOMAIN="x.org"', validators(
        [("%s%d" % (o, k), "%s.org" % o, "HIGH") for o in "wxy" for k in (1, 2, 3)]
        + [("z1", "z.org", "MEDIUM")], "x1")),
}


def main():
    goc = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="ch07-cfg-"))
    kq = {}
    ten_khoa = {}
    for t in ABCD + ["E", "x1", "x2", "x3", "y1", "y2", "y3", "w1", "w2", "w3", "z1"] + \
            ["N%d" % i for i in range(1, 6)] + ["M%d" % i for i in range(1, 6)]:
        ten_khoa[khoa(t).public_key] = t
    for i, (ten, (them, phan)) in enumerate(TRUONG_HOP.items()):
        d = goc / ("th%d" % i)
        d.mkdir(parents=True, exist_ok=True)
        seed = khoa("x1" if "VD5" in ten else "A").secret
        (d / "stellar-core.cfg").write_text(DAU.format(seed=seed, them=them) + "\n" + phan)
        r = subprocess.run([CORE, "new-db", "--conf", "stellar-core.cfg"], cwd=d,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        dong = []
        for x in r.stdout.splitlines():
            if re.search(r"ERROR|FATAL|FAILURE_SAFETY|Current QUORUM_SET|generated|Quorum", x):
                x = re.sub(r"^\S+ \[", "[", x)
                for k, v in ten_khoa.items():
                    x = x.replace(k, v)
                dong.append(x)
        kq[ten] = {"ma_thoat": r.returncode, "nhat_ky": dong[:8]}
        print(ten, r.returncode, dong[:3])
    (DAY / "ket-qua").mkdir(exist_ok=True)
    (DAY / "ket-qua" / "cau-hinh.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
