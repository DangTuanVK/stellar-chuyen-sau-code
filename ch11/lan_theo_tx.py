#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch11/lan-theo.sh: `trien-khai`, hoặc `goi` (gọi qua_lai(1))."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from goi_hop_dong import WASM, Soroban, dia_chi_hop_dong, khoa_instance, khoa_ma, trien_khai  # noqa: E402
import hashlib  # noqa: E402
from stellar_sdk import scval  # noqa: E402

s, w = Soroban(sys.argv[1], int(sys.argv[2])), WASM.read_bytes()
if sys.argv[3] == "trien-khai":
    trien_khai(s, w)
else:
    c = dia_chi_hop_dong(s.goc.public_key)
    s.gui("qua_lai 1", s.dung(lambda b: b.append_invoke_contract_function_op(c, "qua_lai", [scval.to_uint32(1)]),
                              ro=[khoa_instance(c), khoa_ma(hashlib.sha256(w).digest())]))
