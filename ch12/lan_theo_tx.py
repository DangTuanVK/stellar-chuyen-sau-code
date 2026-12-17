#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch12/lan-theo.sh: `trien-khai`, hoặc `doi` (Alice, Bob ký D.doi)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from uy_quyen import San, ky  # noqa: E402

d, http = sys.argv[1], int(sys.argv[2])
tep = Path(d) / "san.json"
if sys.argv[3] == "trien-khai":
    S = San(d, http)
    tep.write_text(json.dumps({k: getattr(S, k) for k in ("a", "b", "x", "y", "d", "h")}
                              | {k: getattr(S, k).to_xdr() for k in ("km", "kx", "ky", "kd", "kh")}))
else:
    from nut12 import S12, khoa_du_lieu, scval, xdr
    from thuvien import mau
    S = San.__new__(San)
    for k, v in json.loads(tep.read_text()).items():
        setattr(S, k, xdr.LedgerKey.from_xdr(v) if k[0] == "k" else v)
    S.s, S.A, S.B = S12(d, http), mau.khoa("Alice"), mau.khoa("Bob")
    S.sd = lambda vi, ai: khoa_du_lieu(vi, scval.to_address(ai))
    han = S.lcl() + 101
    S.doi("doi", [ky(S.a, 9, han, S.cay(S.a), S.A), ky(S.b, 9, han, S.cay(S.b), S.B)], [(S.a, 9), (S.b, 9)])
