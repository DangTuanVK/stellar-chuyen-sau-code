#!/usr/bin/env python3
"""Chương 2: strkey theo SEP-23, viết lại bằng Python thuần (không dùng thư viện ngoài).

  python strkey.py

1. Kiểm CRC16-XModem với chuỗi "123456789" (giá trị chuẩn 0x31C3).
2. Mã hóa khóa công khai mẫu của SEP-23 và khóa của Bob theo từng bước.
3. Đọc toàn bộ véc-tơ kiểm thử trong SEP-23 (code-stellar/stellar-protocol/ecosystem/
   sep-0023.md, đường dẫn đổi được bằng biến STELLAR_NGUON) và chạy bộ giải mã trên
   từng véc-tơ: véc-tơ hợp lệ phải giải mã được, véc-tơ không hợp lệ phải bị từ chối.

Kết quả: ../ket-qua/strkey.txt.
"""

import os
import re
import struct
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
NGUON = Path(os.environ.get("STELLAR_NGUON", GOC.parent / "code-stellar"))
BANG = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"

# Giá trị cơ sở (5 bit cao của byte phiên bản) và độ dài phần khóa, theo SEP-23.
LOAI = {
    "G": (6, 32), "M": (12, 40), "S": (18, 32), "T": (19, 32), "X": (23, 32),
    "P": (15, None), "C": (2, 32), "L": (11, 32), "B": (1, 33), "W": (22, 40),
}
THEO_GIA_TRI = {v: k for k, (v, _) in LOAI.items()}


def crc16_xmodem(du_lieu: bytes) -> int:
    """CRC16 đa thức x^16 + x^12 + x^5 + 1 (0x1021), giá trị đầu 0."""
    crc = 0
    for b in du_lieu:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def base32_khong_dem(du_lieu: bytes) -> str:
    bit = "".join(f"{b:08b}" for b in du_lieu)
    bit += "0" * (-len(bit) % 5)
    return "".join(BANG[int(bit[i:i + 5], 2)] for i in range(0, len(bit), 5))


def ma_hoa(ten_loai: str, khoa: bytes) -> str:
    """Bước 1--6 của SEP-23: byte phiên bản, khóa, CRC (little-endian), base32."""
    v = bytes([LOAI[ten_loai][0] << 3]) + khoa
    return base32_khong_dem(v + struct.pack("<H", crc16_xmodem(v)))


class StrkeyLoi(ValueError):
    pass


def giai_ma(s: str):
    """Giải mã và kiểm mọi điều kiện của SEP-23. Trả về (loại, khóa)."""
    if "=" in s:
        raise StrkeyLoi("có ký tự đệm '='")
    if len(s) % 8 in (1, 3, 6):
        raise StrkeyLoi("độ dài %d đồng dư %d mod 8" % (len(s), len(s) % 8))
    if any(c not in BANG for c in s):
        raise StrkeyLoi("ký tự ngoài bảng base32")
    bit = "".join(f"{BANG.index(c):05b}" for c in s)
    du = len(bit) % 8
    if du and int(bit[-du:], 2) != 0:
        raise StrkeyLoi("%d bit thừa của ký tự cuối khác 0" % du)
    raw = bytes(int(bit[i:i + 8], 2) for i in range(0, len(bit) - du, 8))
    if len(raw) < 3:
        raise StrkeyLoi("quá ngắn")
    v, khoa, crc = raw[0], raw[1:-2], struct.unpack("<H", raw[-2:])[0]
    if v & 7:
        raise StrkeyLoi("3 bit thuật toán = %d, khác 0" % (v & 7))
    loai = THEO_GIA_TRI.get(v >> 3)
    if loai is None:
        raise StrkeyLoi("giá trị cơ sở %d không có trong SEP-23" % (v >> 3))
    if crc16_xmodem(raw[:-2]) != crc:
        raise StrkeyLoi("sai CRC")
    do_dai = LOAI[loai][1]
    if loai == "P":
        if len(khoa) < 36:
            raise StrkeyLoi("signed payload quá ngắn")
        n = struct.unpack(">I", khoa[32:36])[0]
        phan = khoa[36:]
        if n > 64:
            raise StrkeyLoi("payload dài %d > 64 byte" % n)
        if len(phan) != n + (-n % 4):
            raise StrkeyLoi("tiền tố độ dài %d không khớp %d byte còn lại" % (n, len(phan)))
        if any(phan[n:]):
            raise StrkeyLoi("phần đệm của payload khác 0")
    elif len(khoa) != do_dai:
        raise StrkeyLoi("khóa %d byte, loại %s cần %d" % (len(khoa), loai, do_dai))
    if loai == "B" and khoa[0] != 0:
        raise StrkeyLoi("loại claimable balance %d khác 0" % khoa[0])
    if ma_hoa(loai, khoa) != s:
        raise StrkeyLoi("mã hóa lại không ra cùng chuỗi")
    return loai, khoa


def doc_vec_to(sep23: Path):
    """Lấy các strkey trong mục 'Valid test cases' và 'Invalid test cases'."""
    van = sep23.read_text(encoding="utf-8")
    hop_le = van[van.index("### Valid test cases"):van.index("### Invalid test cases")]
    khong = van[van.index("### Invalid test cases"):van.index("## Implementation")]
    mau = re.compile(r"Strkey:?\s*\n?\s*`([A-Z2-7=]+)`")
    return mau.findall(hop_le), mau.findall(khong)


def main():
    ra = []
    p = ra.append
    p("CRC16-XModem(\"123456789\") = 0x%04X (chuẩn: 0x31C3)" % crc16_xmodem(b"123456789"))

    sep_pk = bytes.fromhex("3f0c34bf93ad0d9971d04ccc90f705511c838aad9734a4a2fb0d7a03fc7fe89a")
    v = bytes([6 << 3]) + sep_pk
    c = crc16_xmodem(v)
    p("Khóa SEP-23: byte phiên bản 0x%02x, CRC 0x%04x, ghi little-endian %s"
      % (6 << 3, c, struct.pack("<H", c).hex()))
    p("  35 byte: %s" % (v + struct.pack("<H", c)).hex())
    p("  G = %s (%d ký tự)" % (ma_hoa("G", sep_pk), len(ma_hoa("G", sep_pk))))
    sys.path.insert(0, str(GOC))
    from thuvien.mau import RFC8032  # khóa công khai của Bob (RFC 8032, TEST 2)
    bob = bytes.fromhex(RFC8032["Bob"][1])
    p("Bob: G = %s" % ma_hoa("G", bob))
    p("Bob: M (id = 1) = %s (%d ký tự)"
      % (ma_hoa("M", bob + struct.pack(">Q", 1)), len(ma_hoa("M", bob + struct.pack(">Q", 1)))))
    p("C (32 byte 0x00) = %s" % ma_hoa("C", bytes(32)))
    p("W (32 byte 0x00, id = 1) = %s" % ma_hoa("W", bytes(32) + struct.pack(">Q", 1)))

    hop_le, khong = doc_vec_to(NGUON / "stellar-protocol" / "ecosystem" / "sep-0023.md")
    dat = 0
    p("")
    p("Véc-tơ hợp lệ của SEP-23: %d" % len(hop_le))
    for s in hop_le:
        try:
            loai, khoa = giai_ma(s)
            dat += 1
            p("  ĐẠT   %s  %s, %d byte" % (s[:24] + "…", loai, len(khoa)))
        except StrkeyLoi as e:
            p("  SAI   %s  bị từ chối: %s" % (s, e))
    p("Véc-tơ không hợp lệ của SEP-23: %d" % len(khong))
    for s in khong:
        try:
            giai_ma(s)
            p("  SAI   %s  lại được chấp nhận" % s)
        except StrkeyLoi as e:
            dat += 1
            p("  ĐẠT   %-26s %s" % (s[:24] + ("…" if len(s) > 24 else ""), e))
    p("Tổng: %d/%d véc-tơ cho kết quả đúng" % (dat, len(hop_le) + len(khong)))

    dich = GOC / "ch02" / "ket-qua" / "strkey.txt"
    dich.parent.mkdir(parents=True, exist_ok=True)
    dich.write_text("\n".join(ra) + "\n", encoding="utf-8")
    print("\n".join(ra))
    return 0 if dat == len(hop_le) + len(khong) else 1


if __name__ == "__main__":
    sys.exit(main())
