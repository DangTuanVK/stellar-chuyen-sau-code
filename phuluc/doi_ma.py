#!/usr/bin/env python3
"""Đổi \\texttt{X} thành \\ma{X} (ngắt dòng được) cho tên mã dài trong văn bản của một chương.

  python doi_ma.py chapters/chN/main.tex

Không đổi trong \\caption, \\section, \\subsection, \\paragraph, đối số của \\malk, nút TikZ
(\\node) và dòng minted, vì \\ma (dựa trên \\url) không dùng được trong đối số di động.
Chỉ đổi X không có khoảng trắng, lệnh hay ký hiệu toán, và dài từ 14 ký tự hoặc chứa _ / :.
"""
import re
import sys


def camel(raw):
    """Tên CamelCase không có ký tự ngắt: \\texttt kèm \\allowbreak ở ranh giới chữ thường--hoa."""
    return "\\texttt{" + re.sub(r"(?<=[a-z0-9])(?=[A-Z])", r"\\allowbreak ", raw) + "}"


def doi(m):
    raw = m.group(1).replace("\\_", "_").replace("\\&", "&")
    if any(c in raw for c in " \\{}$%#~^"):
        return m.group(0)
    if len(raw) < 14 and not any(c in raw for c in "_/:"):
        return m.group(0)
    if re.fullmatch(r"[A-Za-z0-9]+", raw):
        return camel(raw)
    return "\\ma{" + raw + "}"


def doi_ma_camel(m):
    raw = m.group(1)
    return camel(raw) if re.fullmatch(r"[A-Za-z0-9]{14,}", raw) else m.group(0)


def vung_cam(van):
    """Các khoảng [a, b) là đối số của lệnh có đối số di động, hoặc nút TikZ."""
    vung = []
    for lenh in ("\\caption", "\\section", "\\subsection", "\\paragraph", "\\node",
                 "\\malk"):
        for m in re.finditer(re.escape(lenh), van):
            k = m.end()
            while k < len(van) and van[k] in "[*":
                if van[k] == "*":
                    k += 1
                    continue
                d = 0
                while True:
                    d += {"[": 1, "]": -1}.get(van[k], 0)
                    k += 1
                    if d == 0:
                        break
            # tới hết đối số {...} cuối cùng (với \node: tới dấu ;)
            if lenh == "\\node":
                e = van.find(";", k)
                vung.append((m.start(), e + 1))
                continue
            e = k
            while e < len(van) and van[e] == "{":
                d = 0
                while True:
                    d += {"{": 1, "}": -1}.get(van[e], 0)
                    e += 1
                    if d == 0:
                        break
            vung.append((m.start(), e))
    for m in re.finditer(r"\\begin\{minted\}.*?\\end\{minted\}", van, re.S):
        vung.append((m.start(), m.end()))
    return vung


def xu_ly(van):
    vung = vung_cam(van)
    def ngoai(i):
        return not any(a <= i < b for a, b in vung)
    van = re.sub(r"\\texttt\{([^{}]*)\}",
                 lambda m: doi(m) if ngoai(m.start()) else m.group(0), van)
    vung = vung_cam(van)
    return re.sub(r"\\ma\{([^{}]*)\}",
                  lambda m: doi_ma_camel(m) if ngoai(m.start()) else m.group(0), van)


if __name__ == "__main__":
    for tep in sys.argv[1:]:
        van = open(tep, encoding="utf-8").read()
        moi = xu_ly(van)
        open(tep, "w", encoding="utf-8").write(moi)
        print(tep, van.count("\\texttt{") - moi.count("\\texttt{"), "chỗ đổi")
