#!/usr/bin/env python3
"""Chương 2: mã hóa, băm và ký giao dịch T_pay từng byte, đối chiếu ba cài đặt.

  STELLAR_CORE=/đường/dẫn/stellar-core python t_pay.py

T_pay: Alice trả Bob 10 XLM, phí 100 stroop, số thứ tự 1, MEMO_TEXT "hi", không điều kiện
trước, trên mạng thử ("Test SDF Network ; September 2015"). Ba cài đặt:
  (a) mã hóa XDR và Ed25519 viết tay trong tệp này và ../ed25519/ed25519.py;
  (b) stellar-sdk (code/thuvien/mau.py);
  (c) stellar-core: print-xdr đọc phong bì chưa ký, sign-transaction ký nó.

Kết quả: ../ket-qua/t_pay.json và ../ket-qua/t_pay-byte.txt (bản đồ byte).
"""

import base64
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

DAY = Path(__file__).resolve().parent
GOC = DAY.parents[1]
sys.path[:0] = [str(GOC), str(DAY.parent / "ed25519")]
import ed25519  # noqa: E402
from thuvien import mau  # noqa: E402

CORE = os.environ.get("STELLAR_CORE") or shutil.which("stellar-core") or "stellar-core"
PASSPHRASE = "Test SDF Network ; September 2015"


class Xdr:
    """Bộ mã hóa XDR tối giản (RFC 4506) ghi lại vị trí từng trường."""

    def __init__(self):
        self.b = bytearray()
        self.truong = []

    def _them(self, ten, du_lieu):
        self.truong.append((len(self.b), len(du_lieu), ten, du_lieu.hex()))
        self.b += du_lieu

    def u32(self, ten, x):
        self._them(ten, struct.pack(">I", x))

    def i32(self, ten, x):
        self._them(ten, struct.pack(">i", x))

    def i64(self, ten, x):
        self._them(ten, struct.pack(">q", x))

    def fixed(self, ten, du_lieu):          # opaque[n]: không có tiền tố độ dài
        self._them(ten, du_lieu + bytes(-len(du_lieu) % 4))

    def var(self, ten, du_lieu):            # opaque<> / string<>: độ dài + dữ liệu + đệm
        self.u32(ten + " (độ dài)", len(du_lieu))
        self._them(ten, du_lieu + bytes(-len(du_lieu) % 4))


def ma_hoa_giao_dich(nguon: bytes, dich: bytes) -> Xdr:
    x = Xdr()
    x.u32("sourceAccount: KEY_TYPE_ED25519", 0)
    x.fixed("sourceAccount: khóa Alice", nguon)
    x.u32("fee", 100)
    x.i64("seqNum", 1)
    x.u32("cond: PRECOND_NONE", 0)
    x.u32("memo: MEMO_TEXT", 1)
    x.var("memo: text", b"hi")
    x.u32("operations (số phần tử)", 1)
    x.u32("op.sourceAccount: không có", 0)
    x.u32("op.body: PAYMENT", 1)
    x.u32("destination: KEY_TYPE_ED25519", 0)
    x.fixed("destination: khóa Bob", dich)
    x.u32("asset: ASSET_TYPE_NATIVE", 0)
    x.i64("amount (stroop)", 100_000_000)
    x.i32("ext: v = 0", 0)
    return x


def main():
    hat_alice = bytes.fromhex(mau.RFC8032["Alice"][0])
    alice = ed25519.khoa_cong_khai(hat_alice)
    bob = bytes.fromhex(mau.RFC8032["Bob"][1])
    tx = ma_hoa_giao_dich(alice, bob)

    network_id = hashlib.sha256(PASSPHRASE.encode()).digest()
    payload = network_id + struct.pack(">I", 2) + bytes(tx.b)   # ENVELOPE_TYPE_TX = 2
    contents_hash = hashlib.sha256(payload).digest()
    chu_ky = ed25519.ky(hat_alice, contents_hash)
    assert ed25519.xac_minh(alice, contents_hash, chu_ky)
    phong_bi = (struct.pack(">I", 2) + bytes(tx.b) + struct.pack(">I", 1)
                + alice[-4:] + struct.pack(">I", 64) + chu_ky)
    chua_ky = struct.pack(">I", 2) + bytes(tx.b) + struct.pack(">I", 0)

    # Các đại lượng trung gian của Ed25519 (RFC 8032 mục 5.1.6) khi Alice ký contents_hash.
    a, tien_to = ed25519.bung_khoa(hat_alice)
    r = int.from_bytes(ed25519.sha512(tien_to + contents_hash), "little") % ed25519.L
    R = ed25519.nen(ed25519.nhan(r, ed25519.G))
    k = int.from_bytes(ed25519.sha512(R + alice + contents_hash), "little") % ed25519.L
    S = (r + k * a) % ed25519.L
    trai = ed25519.nhan(S, ed25519.G)
    phai = ed25519.cong(ed25519.giai_nen(R), ed25519.nhan(k, ed25519.giai_nen(alice)))
    trung_gian = {
        "s_bi_mat_hex": "%064x" % a, "r_hex": "%064x" % r, "R": R.hex(), "k_hex": "%064x" % k,
        "S_hex": "%064x" % S, "R_S_trung_chu_ky": (R + S.to_bytes(32, "little")) == chu_ky,
        "SB_bang_R_cong_kA": ed25519.bang_nhau(trai, phai),
    }

    # (b) stellar-sdk
    sdk = mau.giao_dich_t_pay(0, PASSPHRASE)
    sdk_b64 = sdk.to_xdr()

    # (c) stellar-core
    with tempfile.TemporaryDirectory() as tm:
        tep = Path(tm) / "tx.b64"
        tep.write_text(base64.b64encode(chua_ky).decode() + "\n")
        in_xdr = subprocess.run([CORE, "print-xdr", "--base64", "--filetype", "tx", str(tep)],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True).stdout
        ky_core = subprocess.run([CORE, "sign-transaction", "--base64", "--netid", PASSPHRASE,
                                  str(tep)], input=mau.ALICE.secret + "\n",
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 universal_newlines=True).stdout
    core_b64 = [d for d in ky_core.split() if d.startswith("AAAA")]

    ket_qua = {
        "passphrase": PASSPHRASE,
        "network_id": network_id.hex(),
        "do_dai": {"Transaction": len(tx.b), "TransactionSignaturePayload": len(payload),
                   "TransactionEnvelope": len(phong_bi)},
        "contents_hash": contents_hash.hex(),
        "goi_y": alice[-4:].hex(),
        "chu_ky": chu_ky.hex(),
        "phong_bi_base64": base64.b64encode(phong_bi).decode(),
        "full_hash": hashlib.sha256(phong_bi).hexdigest(),
        "ed25519_trung_gian": trung_gian,
        "so_sanh": {
            "stellar_sdk_phong_bi_trung": sdk_b64 == base64.b64encode(phong_bi).decode(),
            "stellar_sdk_hash_trung": sdk.hash_hex() == contents_hash.hex(),
            "stellar_core_sign_transaction_trung": bool(core_b64)
            and core_b64[-1] == base64.b64encode(phong_bi).decode(),
            "stellar_core_print_xdr_thay_bob": mau.BOB.public_key in in_xdr,
        },
        "stellar_core_print_xdr": in_xdr.strip().splitlines(),
    }
    kq = DAY.parent / "ket-qua"
    kq.mkdir(parents=True, exist_ok=True)
    (kq / "t_pay.json").write_text(json.dumps(ket_qua, indent=1, ensure_ascii=False) + "\n")
    dong = ["%-5s %-4s %-36s %s" % ("vị trí", "dài", "trường", "hex")]
    dong += ["%-6d %-4d %-36s %s" % t for t in tx.truong]
    dong.append("Transaction: %d byte" % len(tx.b))
    (kq / "t_pay-byte.txt").write_text("\n".join(dong) + "\n", encoding="utf-8")
    print("\n".join(dong))
    print(json.dumps({k: v for k, v in ket_qua.items() if k != "stellar_core_print_xdr"},
                     indent=1, ensure_ascii=False))
    return 0 if all(ket_qua["so_sanh"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
