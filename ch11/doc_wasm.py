#!/usr/bin/env python3
"""Chương 11: đọc một tệp Wasm nhỏ bằng Python thuần: các phần (section), hàm nhập, mục xuất,
bộ nhớ ban đầu, và mã của một hàm xuất dưới dạng văn bản.

    python3 doc_wasm.py [tệp.wasm] [tên hàm]
"""
import sys
from pathlib import Path

DAY = Path(__file__).resolve().parent
MAC_DINH = DAY.parent / "hopdong" / "target" / "wasm32v1-none" / "release" / "do_luong.wasm"
PHAN = {0: "custom", 1: "type", 2: "import", 3: "function", 4: "table", 5: "memory", 6: "global",
        7: "export", 8: "start", 9: "element", 10: "code", 11: "data", 12: "data count"}
KIEU = {0x7F: "i32", 0x7E: "i64", 0x40: ""}
# mã lệnh -> (tên, dạng toán hạng): u = LEB không dấu, s = LEB có dấu, b = kiểu khối, m = căn lề + độ dời
LENH = {0x00: ("unreachable", ""), 0x01: ("nop", ""), 0x02: ("block", "b"), 0x03: ("loop", "b"),
        0x04: ("if", "b"), 0x05: ("else", ""), 0x0B: ("end", ""), 0x0C: ("br", "u"), 0x0D: ("br_if", "u"),
        0x0F: ("return", ""), 0x10: ("call", "u"), 0x1A: ("drop", ""), 0x1B: ("select", ""),
        0x20: ("local.get", "u"), 0x21: ("local.set", "u"), 0x22: ("local.tee", "u"),
        0x23: ("global.get", "u"), 0x24: ("global.set", "u"), 0x28: ("i32.load", "m"), 0x29: ("i64.load", "m"),
        0x36: ("i32.store", "m"), 0x37: ("i64.store", "m"), 0x41: ("i32.const", "s"), 0x42: ("i64.const", "s"),
        0x45: ("i32.eqz", ""), 0x46: ("i32.eq", ""), 0x47: ("i32.ne", ""), 0x50: ("i64.eqz", ""),
        0x51: ("i64.eq", ""), 0x52: ("i64.ne", ""), 0x6A: ("i32.add", ""), 0x6B: ("i32.sub", ""),
        0x6C: ("i32.mul", ""), 0x71: ("i32.and", ""), 0x72: ("i32.or", ""), 0x7C: ("i64.add", ""),
        0x7E: ("i64.mul", ""), 0x83: ("i64.and", ""), 0x84: ("i64.or", ""), 0x86: ("i64.shl", ""),
        0x88: ("i64.shr_u", ""), 0xA7: ("i32.wrap_i64", ""), 0xAD: ("i64.extend_i32_u", "")}


def leb(b, i, dau=False):
    n = d = 0
    while True:
        x = b[i]
        i += 1
        n |= (x & 0x7F) << d
        d += 7
        if not x & 0x80:
            return (n - (1 << d) if dau and x & 0x40 else n), i


def ten(b, i):
    n, i = leb(b, i)
    return b[i:i + n].decode(), i + n


def giai_ma(b, i, het):
    ra, thut = [], 0
    while i < het:
        op = b[i]
        i += 1
        t, dang = LENH.get(op, ("op 0x%02x" % op, ""))
        doi = []
        if dang == "b":
            doi, i = ([KIEU[b[i]]] if KIEU[b[i]] else []), i + 1
        elif dang:
            for _ in range(2 if dang == "m" else 1):
                n, i = leb(b, i, dang == "s")
                doi.append(str(n))
        if t in ("end", "else"):
            thut -= 1
        ra.append("  " * max(thut, 0) + " ".join([t] + doi))
        if t in ("block", "loop", "if", "else"):
            thut += 1
    return ra


def doc(b):
    assert b[:8] == b"\0asm\x01\0\0\0"
    kq, i = {"phan": [], "nhap": [], "xuat": {}, "bo_nho": None, "ma": []}, 8
    while i < len(b):
        loai, (n, j) = b[i], leb(b, i + 1)
        het = j + n
        mo_ta = PHAN[loai]
        if loai == 0:
            mo_ta += ":" + ten(b, j)[0]
        kq["phan"].append((mo_ta, n))
        if loai in (2, 5, 7, 10):
            so, j = leb(b, j)
            for _ in range(so):
                if loai == 2:
                    m, j = ten(b, j)
                    f, j = ten(b, j)
                    assert b[j] == 0
                    _, j = leb(b, j + 1)
                    kq["nhap"].append(m + "." + f)
                elif loai == 5:
                    kq["bo_nho"], j = leb(b, j + 1)
                elif loai == 7:
                    t, j = ten(b, j)
                    k = b[j]
                    x, j = leb(b, j + 1)
                    kq["xuat"][t] = ("func", "table", "memory", "global")[k], x
                else:
                    dai, j = leb(b, j)
                    kq["ma"].append((j, j + dai))
                    j += dai
        i = het
    return kq


def main():
    b = Path(sys.argv[1] if len(sys.argv) > 1 else MAC_DINH).read_bytes()
    ham = sys.argv[2] if len(sys.argv) > 2 else "lap"
    k = doc(b)
    print("tổng %d byte" % len(b))
    for p in k["phan"]:
        print("  phần %-28s %4d byte" % p)
    print("nhập:", " ".join(k["nhap"]))
    print("xuất:", " ".join("%s(%s)" % (t, v[0]) for t, v in k["xuat"].items()))
    print("bộ nhớ ban đầu: %d trang = %d byte" % (k["bo_nho"], k["bo_nho"] * 65536))
    i, het = k["ma"][k["xuat"][ham][1] - len(k["nhap"])]
    nhom, i = leb(b, i)
    for _ in range(nhom):
        _, i = leb(b, i)
        i += 1
    print("\nhàm %s:" % ham)
    print("\n".join("  " + x for x in giai_ma(b, i, het)))


if __name__ == "__main__":
    main()
