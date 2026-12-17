#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch09/lan-theo.sh.

  tao      gốc tạo Alice, Bob
  dong     Alice trả Bob 1 XLM và gốc tải hợp đồng chao.wasm (lần đầu), cùng một sổ cái
"""
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang"), str(GOC / "ch09")]
from stellar_sdk import Asset, CreateAccount, Payment  # noqa: E402
import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402
from dong_so_cai import WASM, gui_khong_dong, tx_soroban  # noqa: E402

m = Mang(sys.argv[1], int(sys.argv[2]))
if sys.argv[3] == "tao":
    m.gui("tạo", nut.khoa_root(), [CreateAccount(k.public_key, "1000") for k in (mau.ALICE, mau.BOB)])
else:
    tx = m.dung(mau.ALICE, [Payment(mau.BOB.public_key, Asset.native(), "1")])
    tx.sign(mau.ALICE)
    gui_khong_dong(m, "thanh toán", tx)
    gui_khong_dong(m, "tải hợp đồng", tx_soroban(m, nut.khoa_root(), WASM.read_bytes()))
    print(nut.dong_tay(m.h)[0])
