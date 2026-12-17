#!/usr/bin/env python3
"""Sinh hai bảng của phụ lục D: 95 loại chi phí của Soroban và các nhãn của Val.

    python3 code/phuluc/bangchiphi.py chiphi > chapters/phuluc-d/chiphi.tex
    python3 code/phuluc/bangchiphi.py nhan   > chapters/phuluc-d/nhan.tex

Số và tên đọc từ Stellar-contract-config-setting.x; tham số mặc định đọc từ budget.rs bằng
ch11/chi_phi.py; tham số của nút ở giao thức 30 đọc từ ch11/ket-qua/goi-hop-dong.json."""
import json, os, re, sys

sys.dont_write_bytecode = True
DAY = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [DAY, os.path.join(DAY, "..", "ch11")]
from pathlib import Path
from chi_phi import tham_so
from kho import root

XDR = "Stellar-contract-config-setting.x"
NHOM = [(0, "Việc chung của máy chủ"), (23, "Phân tích mô-đun Wasm, theo từng phần"), (33, "Dựng mô-đun Wasm, theo từng phần"),
        (43, "Chữ ký trên secp256r1"), (45, "Đường cong BLS12-381"), (70, "Đường cong BN254"), (86, "Chữ ký hậu lượng tử ML-DSA")]


def so(n):
    s = "%d" % n
    return re.sub(r"(?<=\d)(?=(\d{3})+$)", r"\\,", s) if len(s) > 3 else s


def ngat(s):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", r"\\allowbreak ", s)


def chiphi():
    dong = open(os.path.join(root("xdr"), XDR), encoding="utf8").read().split("\n")
    dau = dong.index("enum ContractCostType {")
    loai = []
    for i in range(dau + 1, len(dong)):
        if dong[i].startswith("}"):
            break
        m = re.match(r"\s+(\w+) = (\d+),?$", dong[i])
        if m:
            loai.append((int(m.group(2)), m.group(1), i + 1))
    assert [x[0] for x in loai] == list(range(95))
    md = tham_so(Path(root("env")) / "soroban-env-host/src/budget.rs")
    khac = json.load(open(os.path.join(DAY, "..", "ch11", "ket-qua", "goi-hop-dong.json"), encoding="utf8"))["tham_so"]["khac_mac_dinh"]
    nhom = dict(NHOM)
    for n, ten, d in loai:
        if n in nhom:
            print((r"\addlinespace " if n else "") + r"\multicolumn{6}{@{}l}{\emph{%s}} \\*" % nhom[n])
        c, m = md[ten]["cpu"], md[ten]["mem"]
        k = khac.get(ten)
        mang = so(k["mang"][0]) + "; " + so(k["mang"][1]) if k else "như mặc định"
        print(r"%d & \malk{xdr}{%s}{%d}{\texttt{%s}} & %s & %s & %s & %s; %s \\" % (
            n, XDR, d, ngat(ten), so(c[0]), so(c[1]), mang, so(m[0]), so(m[1])))
    print("%% %d loại, %d loại khác mặc định" % (len(loai), len(khac)), file=sys.stderr)


def nhan():
    tep = "soroban-env-common/src/val.rs"
    dong = open(os.path.join(root("env"), tep), encoding="utf8").read().split("\n")
    i = dong.index("pub enum Tag {")
    nho, dt = [], []
    for k in range(i + 1, len(dong)):
        if dong[k].startswith("}"):
            break
        m = re.match(r"\s+(\w+) = (\d+),$", dong[k])
        if m and "Bound" not in m.group(1):
            o = r"%s & \malk{env}{%s}{%d}{\texttt{%s}}" % (m.group(2), tep, k + 1, ngat(m.group(1)))
            (nho if int(m.group(2)) < 15 else dt).append(o)
    while len(nho) < len(dt):
        nho.append(" & ")
    for a, b in zip(nho, dt):
        print(a + " & " + b + r" \\")


print("% Sinh tự động bởi code/phuluc/bangchiphi.py; không sửa bằng tay.")
{"chiphi": chiphi, "nhan": nhan}[sys.argv[1]]()
