#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch04/lan-theo.sh: `tao` (gốc tạo Alice, Bob), `ba` (Alice gửi 3 thao tác)."""
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]
from stellar_sdk import Asset, CreateAccount, Payment  # noqa: E402
import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

m = Mang(sys.argv[1], int(sys.argv[2]))
if sys.argv[3] == "tao":
    m.gui("tạo", nut.khoa_root(), [CreateAccount(k.public_key, "1000") for k in (mau.ALICE, mau.BOB)])
else:
    m.gui("ba thao tác", mau.ALICE, [Payment(mau.BOB.public_key, Asset.native(), "1")] * 3)
