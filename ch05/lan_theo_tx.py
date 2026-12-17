#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch05/lan-theo.sh: `tao` (tài khoản, tài sản X, Y, lệnh của Bob bán 100 X
giá 3/2), `ban` (Alice bán 10 Y lấy X giá 1/2)."""
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]
from stellar_sdk import Asset, ChangeTrust, CreateAccount, ManageSellOffer, Payment, Price  # noqa: E402
import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

A, B, PH = mau.ALICE, mau.BOB, mau.ANCHORVN
X, Y = Asset("X", PH.public_key), Asset("Y", PH.public_key)
m = Mang(sys.argv[1], int(sys.argv[2]))
if sys.argv[3] == "tao":
    m.gui("tạo", nut.khoa_root(), [CreateAccount(k.public_key, "1000") for k in (PH, A, B)])
    for k in (A, B):
        m.gui("tin cậy", k, [ChangeTrust(X), ChangeTrust(Y)])
    m.gui("phát hành", PH, [Payment(k.public_key, t, "0.1") for k in (A, B) for t in (X, Y)])
    m.gui("Bob bán 100 X", B, [ManageSellOffer(X, Y, "0.00001", Price(3, 2))])
else:
    m.gui("Alice bán 10 Y", A, [ManageSellOffer(Y, X, "0.000001", Price(1, 2))])
