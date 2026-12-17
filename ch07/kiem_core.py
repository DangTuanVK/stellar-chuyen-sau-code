#!/usr/bin/env python3
"""Đối chiếu qic.py với bộ kiểm giao quorum của chính stellar-core.

  STELLAR_CORE=/đường/dẫn/stellar-core python kiem_core.py [THU_MUC_TAM]

Với mỗi cấu hình của vi_du.py, chương trình ghi bản đồ quorum ra JSON theo định dạng mà
parseQuorumMapFromJson (herder/HerderUtils.cpp:126) đọc: {"nodes": [{"node": strkey,
"qset": {"t": ngưỡng, "v": [strkey | qset con]}}]}; nút thiếu quorum set có "qset": {}.
Khóa của nút tên N là khóa Ed25519 có hạt giống SHA-256("stellar-chuyen-sau/nut-N"), như
code/mang/nut.py. Sau đó chạy:
  stellar-core check-quorum-intersection F --v2 false            (v1, Lachowski, C++)
  stellar-core check-quorum-intersection F --result-json R        (v2, bộ giải SAT, Rust)
  stellar-core check-quorum-intersection F --analyze-critical-groups --result-json R
Ở dòng lệnh, v2 là mặc định (CommandLine.cpp, bool v2 = true) và bắt buộc --result-json;
mã thoát của v2 là QuorumCheckerStatus: 0 UNSAT (có giao quorum), 101 SAT (có cặp quorum rời
nhau), 102 UNKNOWN, 103 NO_QUORUM (rust/src/bridge.rs). v1 thoát 0 nếu có giao quorum, 1 nếu không.
Chương trình ghi mã thoát, dòng kết luận trong nhật ký và cặp quorum rời nhau (nếu có) vào
ket-qua/kiem-core.json.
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

import vi_du

DAY = Path(__file__).resolve().parent
CORE = os.environ.get("STELLAR_CORE", "stellar-core")


def khoa(ten):
    return Keypair.from_raw_ed25519_seed(hashlib.sha256(("stellar-chuyen-sau/nut-" + ten).encode()).digest())


def qset_json(q):
    t, vs, ins = q
    return {"t": t, "v": [khoa(v).public_key for v in vs] + [qset_json(i) for i in ins]}


def ghi_json(qmap, tep):
    nodes = [{"node": khoa(n).public_key, "qset": qset_json(q) if q is not None else {}}
             for n, q in sorted(qmap.items())]
    tep.write_text(json.dumps({"nodes": nodes}, indent=1))


TEN = {}


def doi_ten(s):
    for k, v in TEN.items():
        s = s.replace(k, v)
    return s


def chay(tham_so, cwd):
    r = subprocess.run([CORE, "check-quorum-intersection"] + tham_so + ["--ll", "info"], cwd=cwd,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    dong = [doi_ten(re.sub(r"^\S+ \[", "[", x)) for x in r.stdout.splitlines()
            if re.search(r"enjoy|quorum|split|critical|UNSAT|SAT|disjoint|Found|intersection", x, re.I)]
    return {"ma_thoat": r.returncode, "nhat_ky": dong[-12:]}


def main():
    d = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="ch07-"))
    d.mkdir(parents=True, exist_ok=True)
    kq = {}
    phan_tich = {ten: vi_du.phan_tich(ten, qm) for ten, qm in vi_du.VD.items()}
    for ten, qmap in vi_du.VD.items():
        for n in qmap:
            TEN[khoa(n).public_key] = n
            TEN[khoa(n).public_key[:5]] = n  # nhật ký có thể in dạng rút gọn
        f = d / (ten + ".json")
        ghi_json(qmap, f)
        r = d / (ten + "-ket-qua.json")
        r2 = d / (ten + "-critical.json")
        kq[ten] = {
            "v1": chay([str(f), "--v2", "false"], d),
            "v2": chay([str(f), "--result-json", str(r)], d),
            "v2_nhom_critical": chay([str(f), "--analyze-critical-groups", "--result-json", str(r2)], d),
            "mo_phong_giao_quorum": phan_tich[ten]["qic"]["giao_quorum"],
        }
        for k, tep in (("result_json", r), ("critical_json", r2)):
            if tep.exists():
                kq[ten][k] = json.loads(doi_ten(tep.read_text()))
        print(ten, "v1:", kq[ten]["v1"]["ma_thoat"], "v2:", kq[ten]["v2"]["ma_thoat"],
              "mô phỏng:", kq[ten]["mo_phong_giao_quorum"])
    (DAY / "ket-qua").mkdir(exist_ok=True)
    (DAY / "ket-qua" / "kiem-core.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
