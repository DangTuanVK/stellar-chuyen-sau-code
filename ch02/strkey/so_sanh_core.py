#!/usr/bin/env python3
"""Chương 2: so sánh bộ giải mã strkey của stellar-core với SEP-23.

  STELLAR_CORE=/đường/dẫn/stellar-core python so_sanh_core.py

Đưa từng véc-tơ kiểm thử của SEP-23 vào lệnh `stellar-core convert-id` (lệnh này nhận
khóa công khai G và khóa bí mật S; loại khác báo "Unknown key type") và ghi lại chuỗi nào
được chấp nhận. Thêm hai trường hợp: Bob ở dạng G có đệm "=" và dạng M (id = 1) của
SEP-23, không đệm, cùng dạng có đệm theo kiểu của stellar-core.

Kết quả: ../ket-qua/so-sanh-core.txt.
"""

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

DAY = Path(__file__).resolve().parent
sys.path.insert(0, str(DAY))
from strkey import NGUON, StrkeyLoi, doc_vec_to, giai_ma, ma_hoa  # noqa: E402

CORE = os.environ.get("STELLAR_CORE") or shutil.which("stellar-core") or "stellar-core"


def core_doc(s):
    r = subprocess.run([CORE, "convert-id", s], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True)
    dong = [x.strip() for x in r.stdout.splitlines() if x.strip()]
    if dong and dong[0] in ("PublicKey:", "Seed:"):
        chuan = next((x.split()[-1] for x in dong if x.startswith("strKey:")), "")
        return "chấp nhận" + ("" if chuan == s else ", đổi thành " + chuan[:12] + "…")
    if dong and dong[0] == "StrKey:":
        loai = next((x.split()[-1] for x in dong if x.startswith("type:")), None)
        if loai:
            return "không nhận là khóa; giải mã thô ra " + loai
        return "ngoại lệ (" + next((x.split("Got an exception: ")[-1] for x in dong
                                     if "exception" in x), "?") + ")"
    return "từ chối (" + (dong[-1] if dong else "không in gì") + ")"


def sep(s):
    try:
        giai_ma(s)
        return "hợp lệ"
    except StrkeyLoi as e:
        return "không hợp lệ: " + str(e)


def main():
    hop_le, khong = doc_vec_to(NGUON / "stellar-protocol" / "ecosystem" / "sep-0023.md")
    bob = bytes.fromhex("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c")
    m = ma_hoa("M", bob + struct.pack(">Q", 1))
    them = [ma_hoa("G", bob) + "========", m, m + "==="]
    ra = ["%-14s %-44s %s" % ("chuỗi", "theo SEP-23", "stellar-core convert-id")]
    for s in hop_le + khong + them:
        if s[0] not in "GS":
            continue
        ra.append("%-14s %-44s %s" % (s[:12] + "…", sep(s)[:44], core_doc(s)))
    for s in them[1:]:
        ra.append("%-14s %-44s %s" % (s[:12] + "…" + s[-3:], sep(s)[:44], core_doc(s)))
    dich = DAY.parent / "ket-qua" / "so-sanh-core.txt"
    dich.write_text("\n".join(ra) + "\n", encoding="utf-8")
    print("\n".join(ra))


if __name__ == "__main__":
    main()
