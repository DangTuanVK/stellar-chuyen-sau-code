#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch03/lan-theo.sh.

  python lan_theo_tx.py HTTP tao          # gốc tạo Alice và AnchorVN
  python lan_theo_tx.py HTTP tin-cay MA   # Alice mở đường tin cậy MA:AnchorVN
"""
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]
from stellar_sdk import Account, Asset, ChangeTrust, CreateAccount, TransactionBuilder  # noqa
import nut  # noqa: E402
from thuvien import mau  # noqa: E402

h = int(sys.argv[1])
q = h + 1
if sys.argv[2] == "tao":
    nguon, ops = nut.khoa_root(), [CreateAccount(k.public_key, "1000")
                                   for k in (mau.ALICE, mau.ANCHORVN)]
else:
    nguon, ops = mau.ALICE, [ChangeTrust(Asset(sys.argv[3], mau.ANCHORVN.public_key))]
seq, _ = nut.seq_tai_khoan(q, nguon.public_key)
b = TransactionBuilder(Account(nguon.public_key, seq), nut.PASSPHRASE, base_fee=100)
for op in ops:
    b.append_operation(op)
tx = b.add_time_bounds(0, 0).build()
tx.sign(nguon)
print(nut.gui_tx(h, q, tx.to_xdr(), dong_thu_cong=True))
