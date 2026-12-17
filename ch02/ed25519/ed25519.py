#!/usr/bin/env python3
"""Chương 2: Ed25519 viết lại bằng Python thuần, theo mã tham chiếu của RFC 8032, mục 6.

Chỉ dùng để học: chậm và không chống tấn công kênh kề. Chạy trực tiếp để kiểm trên các
véc-tơ TEST 1, TEST 2, TEST 3 và TEST SHA(abc) của RFC 8032 mục 7.1, đọc từ
<gốc sách>/refs/txt/rfc8032.txt (đổi bằng biến RFC8032_TXT):

  python ed25519.py

Kết quả: ../ket-qua/ed25519.txt.
"""

import hashlib
import os
import re
import sys
from pathlib import Path

p = 2**255 - 19                                     # số nguyên tố của trường
d = -121665 * pow(121666, p - 2, p) % p             # hằng số của đường cong
L = 2**252 + 27742317777372353535851937790883648493  # bậc của nhóm con
SQRT_M1 = pow(2, (p - 1) // 4, p)


def sha512(m: bytes) -> bytes:
    return hashlib.sha512(m).digest()


def cong(P, Q):
    """Cộng hai điểm ở tọa độ mở rộng (X, Y, Z, T)."""
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % p
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % p
    C = 2 * P[3] * Q[3] * d % p
    D = 2 * P[2] * Q[2] % p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % p, G * H % p, F * G % p, E * H % p)


def nhan(s, P):
    Q = (0, 1, 1, 0)                                # điểm trung hòa
    while s > 0:
        if s & 1:
            Q = cong(Q, P)
        P = cong(P, P)
        s >>= 1
    return Q


def bang_nhau(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % p == 0


def khoi_phuc_x(y, dau):
    if y >= p:
        return None
    x2 = (y * y - 1) * pow(d * y * y + 1, p - 2, p) % p
    if x2 == 0:
        return None if dau else 0
    x = pow(x2, (p + 3) // 8, p)
    if (x * x - x2) % p != 0:
        x = x * SQRT_M1 % p
    if (x * x - x2) % p != 0:
        return None
    if (x & 1) != dau:
        x = p - x
    return x


Gy = 4 * pow(5, p - 2, p) % p
Gx = khoi_phuc_x(Gy, 0)
G = (Gx, Gy, 1, Gx * Gy % p)                        # điểm sinh B


def nen(P):
    zi = pow(P[2], p - 2, p)
    x, y = P[0] * zi % p, P[1] * zi % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def giai_nen(s: bytes):
    y = int.from_bytes(s, "little")
    dau = y >> 255
    y &= (1 << 255) - 1
    x = khoi_phuc_x(y, dau)
    return None if x is None else (x, y, 1, x * y % p)


def bung_khoa(hat: bytes):
    h = sha512(hat)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def khoa_cong_khai(hat: bytes) -> bytes:
    a, _ = bung_khoa(hat)
    return nen(nhan(a, G))


def ky(hat: bytes, thong_diep: bytes) -> bytes:
    a, tien_to = bung_khoa(hat)
    A = nen(nhan(a, G))
    r = int.from_bytes(sha512(tien_to + thong_diep), "little") % L
    R = nen(nhan(r, G))
    h = int.from_bytes(sha512(R + A + thong_diep), "little") % L
    s = (r + h * a) % L
    return R + int.to_bytes(s, 32, "little")


def xac_minh(cong_khai: bytes, thong_diep: bytes, chu_ky: bytes) -> bool:
    A, R = giai_nen(cong_khai), giai_nen(chu_ky[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(chu_ky[32:], "little")
    if s >= L:
        return False
    h = int.from_bytes(sha512(chu_ky[:32] + cong_khai + thong_diep), "little") % L
    return bang_nhau(nhan(s, G), cong(R, nhan(h, A)))


def doc_vec_to_rfc(duong_dan: Path):
    """Các khối -----TEST ... của mục 7.1 (chỉ thuật toán Ed25519)."""
    van = duong_dan.read_text(encoding="utf-8")
    van = van[van.index("7.1.  Test Vectors for Ed25519\n", 2000):]
    van = van[:van.index("7.2.")]
    ket = {}
    for khoi in re.split(r"\n   -----", van)[1:]:
        ten = khoi.splitlines()[0].strip()
        if ten == "TEST 1024":
            continue
        phan, cur = {}, None
        for dong in khoi.splitlines()[1:]:
            t = dong.strip()
            m = re.match(r"(SECRET KEY|PUBLIC KEY|MESSAGE|SIGNATURE)", t)
            if m:
                cur = m.group(1)
                phan[cur] = ""
            elif cur and re.fullmatch(r"[0-9a-f]+", t):
                phan[cur] += t
        if "SECRET KEY" in phan and "SIGNATURE" in phan:
            ket[ten] = {k: bytes.fromhex(v) for k, v in phan.items()}
    return ket


def main():
    goc = Path(__file__).resolve().parents[3]
    rfc = Path(os.environ.get("RFC8032_TXT", goc / "refs" / "txt" / "rfc8032.txt"))
    ra, dat, tong = [], 0, 0
    for ten, v in doc_vec_to_rfc(rfc).items():
        pk = khoa_cong_khai(v["SECRET KEY"])
        sig = ky(v["SECRET KEY"], v["MESSAGE"])
        ok = (pk == v["PUBLIC KEY"], sig == v["SIGNATURE"],
              xac_minh(pk, v["MESSAGE"], sig),
              not xac_minh(pk, v["MESSAGE"] + b"x", sig))
        tong += 1
        dat += all(ok)
        ra.append("%-10s khóa công khai %s, chữ ký %s, xác minh %s, sửa thông điệp bị từ chối %s"
                  % (ten, *("khớp" if x else "SAI" for x in ok[:2]),
                     *("đúng" if x else "SAI" for x in ok[2:])))
        if ten == "TEST 1":
            ra.append("           khóa công khai %s, gợi ý 4 byte cuối %s"
                      % (pk.hex(), pk[-4:].hex()))
    ra.append("Tổng: %d/%d véc-tơ đạt" % (dat, tong))
    dich = Path(__file__).resolve().parents[1] / "ket-qua" / "ed25519.txt"
    dich.parent.mkdir(parents=True, exist_ok=True)
    dich.write_text("\n".join(ra) + "\n", encoding="utf-8")
    print("\n".join(ra))
    return 0 if dat == tong else 1


if __name__ == "__main__":
    sys.exit(main())
