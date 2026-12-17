#!/usr/bin/env python3
"""Chương 11: đối chiếu ngân sách đo được với mô hình chi phí, và mã hóa Val.

  python3 chi_phi.py [--env ĐƯỜNG_DẪN/rs-soroban-env]

Cần: `stellar contract build` trong code/hopdong (xem hopdong/README.md). Chương trình
  1. đọc tham số mặc định của 95 loại chi phí từ soroban-env-host/src/budget.rs;
  2. chạy `cargo test` của hợp đồng do-luong và goi-nhau, đọc các dòng NGAN_SACH, VAL, KQ;
  3. tính lại chi phí CPU từng loại bằng a*I + (b*x >> 7) và so với số đo;
  4. mã hóa lại từng Val bằng Python và so với giá trị của SDK.
Kết quả: ket-qua/chi-phi.json, ket-qua/bang-chi-phi.md.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

DAY = Path(__file__).resolve().parent
GOC = DAY.parent


# ------------------------------------------------------------ tham số mặc định
def tham_so(tep):
    """{loại: {"cpu": (a, b), "mem": (a, b)}}; b đã nhân 128."""
    s = tep.read_text()
    s = s[s.index("impl Default for BudgetImpl"):]
    cpu, mem = s.split("define the memory cost model parameters", 1)
    kq = {}
    for ten, doan, bien in (("cpu", cpu, "cpu"), ("mem", mem, "mem")):
        for m in re.finditer(r"ContractCostType::(\w+)\s*=>\s*\{(.*?)\n                \}", doan, re.S):
            a = re.search(bien + r"\.const_term = ([\d_]+);", m.group(2))
            b = re.search(bien + r"\.lin_term = ScaledU64(::from_unscaled_u64)?\(([\d_]+)\)(?:\.safe_div\((\d+)\))?;",
                          m.group(2))
            if a:
                hs = int(b.group(2).replace("_", "")) * (128 if b.group(1) else 1) // int(b.group(3) or 1) if b else 0
                kq.setdefault(m.group(1), {})[ten] = (int(a.group(1).replace("_", "")), hs)
    return kq


def chi_phi(a, b, lan, x=None):
    """MeteredCostComponent::evaluate (không bão hòa)."""
    return a * lan + ((b * x * lan) >> 7 if x is not None else 0)


# ------------------------------------------------------------ Val
def ma_ky_tu(c):
    if c == "_":
        return 1
    if c.isdigit():
        return 2 + ord(c) - 48
    return 12 + ord(c) - 65 if c.isupper() else 38 + ord(c) - 97


def val(mo_ta):
    """Mã hóa Val 64 bit từ mô tả 'kiểu:giá trị'; None nếu phải thành đối tượng."""
    than56 = lambda v: (v & (1 << 56) - 1) << 8  # noqa: E731
    if mo_ta in ("false", "true", "void"):
        return {"false": 0, "true": 1, "void": 2}[mo_ta]
    kieu, gt = mo_ta.split(":", 1)
    if kieu == "sym":
        if len(gt) > 9:
            return None
        n = 0
        for c in gt:
            n = n << 6 | ma_ky_tu(c)
        return n << 8 | 14
    n = 1 << 56 if gt == "2^56" else int(gt)
    if kieu in ("u32", "i32"):
        return (n & 0xFFFFFFFF) << 32 | {"u32": 4, "i32": 5}[kieu]
    tag = {"u64": 6, "i64": 7, "i128": 11}[kieu]
    vua = 0 <= n < 1 << 56 if kieu[0] == "u" else -(1 << 55) <= n < 1 << 55
    return than56(n) | tag if vua else None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--env", default=str(GOC.parent / "code-stellar" / "rs-soroban-env"))
    a = p.parse_args()
    ts = tham_so(Path(a.env) / "soroban-env-host" / "src" / "budget.rs")
    r = subprocess.run(["cargo", "test", "-p", "do-luong", "-p", "goi-nhau", "--lib", "--", "--nocapture",
                        "--test-threads=1"], cwd=str(GOC / "hopdong"), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True)
    ra = r.stdout
    kq = {"so_loai": len(ts), "do": [], "val": [], "goi_nhau": re.findall(r"(?:KQ|NK) .*", ra)}
    for m in re.finditer(r"NGAN_SACH (\{.*\})", ra):
        d = json.loads(m.group(1))
        lech = {}
        for ten, lan, x, cpu, mem in d["loai"]:
            # tracker cộng dồn x*lan; làm tròn xuống ở từng lần trừ nên tổng có thể lệch < số lần trừ.
            c = ts[ten]["cpu"]
            du = c[0] * lan + ((c[1] * x) >> 7 if x > 0 else 0)
            if cpu != du:
                lech[ten] = du - cpu
        d["tong_cac_loai"] = sum(t[3] for t in d["loai"])
        d["lech_mo_hinh"] = lech
        kq["do"].append(d)
    for m in re.finditer(r"VAL (\S+) 0x([0-9a-f]+)", ra):
        v = int(m.group(2), 16)
        py = val(m.group(1)) if m.group(1) != "vec" else None
        kq["val"].append({"gia_tri": m.group(1), "val": "%#x" % v, "tag": v & 255, "than": "%#x" % (v >> 8),
                          "python": None if py is None else "%#x" % py, "khop": py is None or py == v})
    (DAY / "ket-qua").mkdir(exist_ok=True)
    (DAY / "ket-qua" / "chi-phi.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    bang = ["| Loại | CPU a | CPU b (×128) | Bộ nhớ a | Bộ nhớ b (×128) |", "|---|--:|--:|--:|--:|"]
    bang += ["| `%s` | %d | %d | %d | %d |" % ((t,) + v.get("cpu", (0, 0)) + v.get("mem", (0, 0))) for t, v in ts.items()]
    (DAY / "ket-qua" / "bang-chi-phi.md").write_text("\n".join(bang) + "\n", encoding="utf8")

    print("số loại chi phí:", len(ts))
    truoc = None
    for d in kq["do"]:
        print("%-12s cpu=%7d mem=%8d tổng=%s lệch mô hình=%s" % (
            d["ten"], d["cpu"], d["mem"], d["tong_cac_loai"] == d["cpu"], d["lech_mo_hinh"]),
            "" if truoc is None else "(+%d)" % (d["cpu"] - truoc))
        truoc = d["cpu"]
    print("Val khớp:", all(v["khop"] for v in kq["val"]), len(kq["val"]))
    for x in kq["goi_nhau"]:
        print(x)
    for x in (0, 64, 1024):
        print("SHA-256", x, chi_phi(*ts["ComputeSha256Hash"]["cpu"], 1, x))
    print("Keccak-256 500:", chi_phi(*ts["ComputeKeccak256Hash"]["cpu"], 1, 500),
          "Ed25519 32:", chi_phi(*ts["VerifyEd25519Sig"]["cpu"], 1, 32))
    assert r.returncode == 0


if __name__ == "__main__":
    main()
