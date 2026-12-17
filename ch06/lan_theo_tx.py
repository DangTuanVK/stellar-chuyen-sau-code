#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch06/lan-theo.sh: `tao` (gốc tạo Alice, Carol), `gui` (Alice gửi một
thanh toán, không đóng sổ cái; phong bì lưu ở THU_MUC/alice.xdr), `nang` (Carol bọc giao dịch đó
trong giao dịch phí nâng 2000 stroop để thay thế)."""
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]
from stellar_sdk import (Asset, CreateAccount, FeeBumpTransaction,  # noqa: E402
                         FeeBumpTransactionEnvelope, Payment, TransactionEnvelope)
import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

d, h, lenh = sys.argv[1], int(sys.argv[2]), sys.argv[3]
m = Mang(d, h)
A, C = mau.ALICE, mau.CAROL
tep = Path(d) / "alice.xdr"
if lenh == "tao":
    m.gui("tạo", nut.khoa_root(), [CreateAccount(k.public_key, "1000") for k in (A, C)])
elif lenh == "gui":
    tx = m.dung(A, [Payment(C.public_key, Asset.native(), "1")])
    tx.sign(A)
    tep.write_text(tx.to_xdr())
    print(nut.http(h, "tx", {"blob": tx.to_xdr()}))
else:
    trong = TransactionEnvelope.from_xdr(tep.read_text(), nut.PASSPHRASE)
    fb = FeeBumpTransactionEnvelope(FeeBumpTransaction(C.public_key, 2000, trong), nut.PASSPHRASE)
    fb.sign(C)
    print(nut.http(h, "tx", {"blob": fb.to_xdr()}))
