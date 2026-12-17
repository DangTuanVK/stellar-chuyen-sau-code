#!/usr/bin/env python3
"""Chương 14: giao dịch thử thách SEP-10 tại chỗ: dựng, đọc từng byte, ký, kiểm, và các ca hỏng.

  python sep10.py        (không cần mạng)
Dùng stellar_sdk.sep.stellar_web_authentication. Kết quả: ket-qua/sep10.json.
"""
import base64
import hashlib
import json
import sys
import time
import traceback
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stellar_sdk import (Account, Asset, Keypair, Network, TransactionBuilder,  # noqa: E402
                         TransactionEnvelope)
from stellar_sdk.sep import stellar_web_authentication as wa  # noqa: E402
from stellar_sdk.sep.ed25519_public_key_signer import Ed25519PublicKeySigner as Ky  # noqa: E402
from stellar_sdk.sep.exceptions import InvalidSep10ChallengeError  # noqa: E402

from thuvien import mau  # noqa: E402

A, B, C = (mau.khoa(t) for t in ("Alice", "Bob", "Carol"))
# Khóa ký đăng nhập của AnchorVN (SIGNING_KEY), tách khỏi khóa phát hành tài sản.
N = Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/anchorvn-web").digest())
MIEN, AUTH = "anchorvn.example", "auth.anchorvn.example"
NP = Network.TESTNET_NETWORK_PASSPHRASE
T0 = 1_797_500_000  # đồng hồ và số ngẫu nhiên cố định để kết quả lặp lại được


def thu_thach(**kw):
    with mock.patch.object(wa.time, "time", lambda: T0), mock.patch.object(wa.os, "urandom", lambda n: bytes(range(n))):
        return wa.build_challenge_transaction(N.secret, A.public_key, MIEN, AUTH, NP, **kw)


def ky(x, *khoa, mang=NP):
    t = TransactionEnvelope.from_xdr(x, mang)
    for k in khoa:
        t.sign(k)
    return t.to_xdr()


def kiem(x, nguong=1, nguoi_ky=((A, 1),), luc=T0 + 60, mien=MIEN, auth=AUTH):
    """Phía máy chủ. Trả về trọng số của khách đã ký, hoặc thông báo lỗi."""
    with mock.patch.object(wa.time, "time", lambda: luc):
        try:
            r = wa.verify_challenge_transaction_threshold(x, N.public_key, mien, auth, NP, nguong,
                                                          [Ky(k.public_key, w) for k, w in nguoi_ky])
            return "chấp nhận, trọng số %d" % sum(s.weight for s in r)
        except InvalidSep10ChallengeError as e:
            return "từ chối: " + str(e)


def tu_dung(seq=-1, op=None, ky_boi=(N,)):
    """Thử thách dựng tay để cài lỗi vào một chỗ."""
    b = TransactionBuilder(Account(N.public_key, seq), NP, 100).add_time_bounds(T0, T0 + 900)
    b.append_manage_data_op(MIEN + " auth", base64.b64encode(bytes(range(48))), A.public_key)
    if op:
        op(b)
    t = b.build()
    for k in ky_boi:
        t.sign(k)
    return t.to_xdr()


def main():
    x = thu_thach()
    e = TransactionEnvelope.from_xdr(x, NP)
    raw = base64.b64decode(x)
    kq = {"thu_thach": {"xdr": x, "byte": len(raw), "ma_bam": e.hash().hex(), "seq": e.transaction.sequence,
                        "nguon": e.transaction.source.account_id,
                        "thao_tac": [[o.data_name, o.data_value.decode(), o.source.account_id] for o in e.transaction.operations]}}
    ok = ky(x, A)
    hai = ((A, 1), (B, 1))
    ca = [
        ("hợp lệ, Alice ký", kiem(ok)),
        ("thiếu chữ ký của Alice", kiem(x)),
        ("gửi sau 16 phút", kiem(ok, luc=T0 + 960)),
        ("số thứ tự khác 0", kiem(ky(tu_dung(seq=41), A))),
        ("miền khác: thử thách của bên thứ ba", kiem(ok, mien="evil.example")),
        ("web_auth_domain khác", kiem(ok, auth="auth.evil.example")),
        ("máy chủ không ký", kiem(ky(tu_dung(ky_boi=()), A))),
        ("có thao tác Payment đi kèm", kiem(ky(tu_dung(op=lambda b: b.append_payment_op(
            C.public_key, Asset.native(), "100", source=A.public_key)), A))),
        ("ký cho mạng chính thay vì mạng thử", kiem(ky(x, A, mang=Network.PUBLIC_NETWORK_PASSPHRASE))),
        ("thừa một chữ ký lạ", kiem(ky(x, A, C))),
        ("ngưỡng 2, hai người ký trọng số 1, chỉ Alice ký", kiem(ok, 2, hai)),
        ("ngưỡng 2, Alice và Bob cùng ký", kiem(ky(x, A, B), 2, hai)),
        ("ngưỡng 2, khóa của máy chủ cũng là người ký của tài khoản", kiem(ok, 2, ((A, 1), (N, 1)))),
        ("khóa chủ của Alice đã đặt trọng số 0", kiem(ok, 0, ((A, 0), (B, 1)))),
    ]
    kq["ca"] = [{"ca": a, "ket_qua": b} for a, b in ca]
    # Lần theo: ngăn xếp Python tại chỗ kiểm chữ ký của máy chủ.
    ngan, goc = [], wa._verify_te_signed_by_account_id

    def dung(*a):
        if not ngan:
            ngan.extend("%s:%d %s" % (Path(f.filename).name, f.lineno, f.name) for f in reversed(traceback.extract_stack()[:-1]))
        return goc(*a)
    with mock.patch.object(wa, "_verify_te_signed_by_account_id", dung):
        kiem(ok)
    kq["ngan_xep"] = ngan
    (Path(__file__).resolve().parent / "ket-qua").mkdir(exist_ok=True)
    (Path(__file__).resolve().parent / "ket-qua" / "sep10.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    print(json.dumps(kq, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
