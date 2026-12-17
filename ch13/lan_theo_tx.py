#!/usr/bin/env python3
"""Giao dịch dùng cho code/ch13/lan-theo.sh: `chuan-bi` (tài khoản, SAC, hợp đồng E) hoặc `create`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ky_quy import (DV, S12, WASM, San, dc, goi, i128, khoa_du_lieu, khoa_instance, mau,  # noqa: E402
                    nguon_tu_ky, nut, nut_cay, scval)

d, http = sys.argv[1], int(sys.argv[2])
tep = Path(d) / "e.txt"
if sys.argv[3] == "chuan-bi":
    S = San(d, http)
    S.chay("tạo SAC cho VND", lambda b: b.append_create_stellar_asset_contract_from_asset_op(S.vnd), rw=[S.ks])
    e, km, _ = S.s.trien_khai((WASM / "escrow.wasm").read_bytes(), b"ch13-escrow")
    tep.write_text(e + " " + km.to_xdr())
else:
    from stellar_sdk import xdr
    e, km = tep.read_text().split()
    km = xdr.LedgerKey.from_xdr(km)
    S = San.__new__(San)
    S.s, S.vnd, S.K, S.nk = S12(d, http), mau.VND, {t: mau.khoa(t) for t in ("Alice", "Bob", "Carol", "AnchorVN")}, []
    S.sac = S.vnd.contract_id(nut.PASSPHRASE)
    pk = {t: k.public_key for t, k in S.K.items()}
    ds = [dc(pk["Alice"]), dc(pk["Bob"]), dc(pk["Carol"]), dc(S.sac), i128(400 * DV), scval.to_uint64(10 ** 11)]
    cay = nut_cay(e, "create", ds, [nut_cay(S.sac, "transfer", [ds[0], dc(e), ds[4]])])
    tx = S.s.gd(goi(e, "create", *ds, auth=[nguon_tu_ky(cay)]), nguon=S.K["Alice"],
                ro=[km, khoa_instance(S.sac), S.tk("AnchorVN")],
                rw=[khoa_instance(e), khoa_du_lieu(e, scval.to_vec([scval.to_symbol("Escrow"), scval.to_uint64(0)])),
                    S.so_du_hd(e), S.tl("Alice")])
    S.s.gui("create", tx)
