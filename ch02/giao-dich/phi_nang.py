#!/usr/bin/env python3
"""Chương 2: giao dịch phí nâng bọc T_pay, và gợi ý của signed payload.

  STELLAR_CORE=/đường/dẫn/stellar-core python phi_nang.py

1. Carol bọc T_pay (đã có chữ ký của Alice, mạng thử) trong giao dịch phí nâng với phí cơ
   sở 200 stroop. Tính dữ liệu được ký (nhãn ENVELOPE_TYPE_TX_FEE_BUMP = 5), định danh, độ
   dài phong bì; kiểm định danh của giao dịch bên trong không đổi; đối chiếu chữ ký của Carol
   với stellar-core sign-transaction.
2. Gợi ý của một người ký signed payload (CAP-40): XOR bốn byte cuối của khóa với bốn byte
   cuối của payload, theo SignatureUtils::getSignedPayloadHint.

Kết quả: ../ket-qua/phi-nang.json.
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
sys.path[:0] = [str(GOC)]
from stellar_sdk import TransactionBuilder  # noqa: E402
from thuvien import mau  # noqa: E402

CORE = os.environ.get("STELLAR_CORE") or shutil.which("stellar-core") or "stellar-core"
PASSPHRASE = "Test SDF Network ; September 2015"


def main():
    t_pay = mau.giao_dich_t_pay(0, PASSPHRASE)
    fb = TransactionBuilder.build_fee_bump_transaction(
        fee_source=mau.CAROL.public_key, base_fee=200, inner_transaction_envelope=t_pay,
        network_passphrase=PASSPHRASE)
    chua_ky = fb.to_xdr()
    fb.sign(mau.CAROL)
    b = base64.b64decode(fb.to_xdr())

    tx_xdr = fb.transaction.to_xdr_object().to_xdr_bytes()
    nid = hashlib.sha256(PASSPHRASE.encode()).digest()
    payload = nid + struct.pack(">I", 5) + tx_xdr
    dinh_danh = hashlib.sha256(payload).hexdigest()

    with tempfile.TemporaryDirectory() as tm:
        tep = Path(tm) / "fb.b64"
        tep.write_text(chua_ky + "\n")
        ra = subprocess.run([CORE, "sign-transaction", "--base64", "--netid", PASSPHRASE, str(tep)],
                            input=mau.CAROL.secret + "\n", stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, universal_newlines=True).stdout
    core_b64 = [d for d in ra.split() if d.startswith("AAAA")]

    alice = mau.ALICE.raw_public_key()
    pl = bytes(range(1, 33))
    goi_y = bytes(a ^ c for a, c in zip(alice[-4:], pl[-4:]))

    kq = {
        "phi_nang": {
            "fee": fb.transaction.to_xdr_object().fee.int64,
            "do_dai_FeeBumpTransaction": len(tx_xdr),
            "do_dai_payload": len(payload),
            "do_dai_phong_bi": len(b),
            "dinh_danh": dinh_danh,
            "dinh_danh_sdk_trung": fb.hash_hex() == dinh_danh,
            "dinh_danh_ben_trong": t_pay.hash_hex(),
            "goi_y_carol": mau.CAROL.raw_public_key()[-4:].hex(),
            "stellar_core_sign_transaction_trung": bool(core_b64) and core_b64[-1] == fb.to_xdr(),
        },
        "signed_payload": {
            "khoa_4_byte_cuoi": alice[-4:].hex(),
            "payload_4_byte_cuoi": pl[-4:].hex(),
            "goi_y_xor": goi_y.hex(),
        },
    }
    (DAY.parent / "ket-qua" / "phi-nang.json").write_text(
        json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(kq, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
