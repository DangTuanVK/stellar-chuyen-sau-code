#!/usr/bin/env python3
"""Chương 13: tính tay địa chỉ hợp đồng tài sản (SAC) và kích thước một mục ký quỹ.

  python du_lieu.py        (không cần nút; chỉ dùng hashlib và XDR của stellar-sdk để đối chiếu)
Kết quả: ket-qua/du-lieu.json.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from stellar_sdk import Asset, Network, StrKey, scval, xdr  # noqa: E402

from thuvien import mau  # noqa: E402

KQ = Path(__file__).resolve().parent / "ket-qua"
DOC_LAP, MANG_THU = mau.MANG_DOC_LAP, Network.TESTNET_NETWORK_PASSPHRASE


def dia_chi_sac(passphrase, ma=None, phat_hanh=None):
    """SHA-256(loại phong bì 8 || mã mạng || FROM_ASSET = 1 || tài sản XDR)."""
    ts = struct.pack(">I", 0) if ma is None else (
        struct.pack(">I", 1 if len(ma) <= 4 else 2) + ma.encode().ljust(4 if len(ma) <= 4 else 12, b"\0")
        + struct.pack(">I", 0) + StrKey.decode_ed25519_public_key(phat_hanh))
    p = struct.pack(">I", 8) + hashlib.sha256(passphrase.encode()).digest() + struct.pack(">I", 1) + ts
    return p, hashlib.sha256(p).digest()


def dai(v):
    return len(v.to_xdr_bytes())


def main():
    kq = {"sac": []}
    for ten, mang, ts in (("XLM, mạng thử", MANG_THU, ()), ("XLM, nút độc lập", DOC_LAP, ()),
                          ("VND:AnchorVN, nút độc lập", DOC_LAP, ("VND", mau.VND.issuer))):
        p, h = dia_chi_sac(mang, *ts)
        c = StrKey.encode_contract(h)
        assert c == (Asset(*ts) if ts else Asset.native()).contract_id(mang)
        kq["sac"].append({"tai_san": ten, "tien_anh": p.hex(), "byte": len(p), "sha256": h.hex(), "dia_chi": c})
    # Một ký quỹ như trên nút: Alice mua, Bob bán, Carol phân xử, token VND.
    D, u64 = scval.to_address, scval.to_uint64
    e = {"amount": scval.to_int128(400 * 10 ** 7), "arbiter": D(mau.khoa("Carol").public_key), "buyer": D(mau.khoa("Alice").public_key),
         "deadline": u64(10 ** 9), "seller": D(mau.khoa("Bob").public_key), "state": scval.to_uint32(0),
         "token": D(kq["sac"][2]["dia_chi"])}
    cd = xdr.LedgerEntry(
        last_modified_ledger_seq=xdr.Uint32(16), ext=xdr.LedgerEntryExt(0), data=xdr.LedgerEntryData(
            xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.ContractDataEntry(
                ext=xdr.ExtensionPoint(0), contract=e["token"].address, key=scval.to_vec([scval.to_symbol("Escrow"), u64(0)]),
                durability=xdr.ContractDataDurability.PERSISTENT,
                val=scval.to_map({scval.to_symbol(k): v for k, v in sorted(e.items())}))))
    kq["ky_quy"] = {"truong": {k: [dai(scval.to_symbol(k)), dai(v)] for k, v in sorted(e.items())},
                    "khoa": dai(cd.data.contract_data.key), "gia_tri": dai(cd.data.contract_data.val), "ca_muc": dai(cd)}
    KQ.mkdir(exist_ok=True)
    (KQ / "du-lieu.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    print(json.dumps(kq, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
