#!/usr/bin/env python3
"""Chương 14: một tổ chức neo thu nhỏ trên nút độc lập: SEP-1, SEP-10, một phần SEP-24, ngân hàng giả.

  STELLAR_CORE=... python neo.py [THU_MUC_TAM] [--http 12900]

AnchorVN phát hành VND với AUTH_REQUIRED, AUTH_REVOCABLE, AUTH_CLAWBACK_ENABLED. Máy chủ HTTP chạy ở
127.0.0.1:12950. Alice nạp tiền khi chưa có đường tin cậy, rút một phần, trả nhầm không kèm memo; cuối
cùng AnchorVN thu hồi. Sau mỗi bước, so tiền trong ngân hàng với số VND đang lưu hành.
Chỉ để minh họa: không lưu bền vững, không kiểm KYC thật. Kết quả: ket-qua/neo.json.
"""
import argparse
import base64
import hashlib
import hmac
import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from decimal import Decimal as D
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ch13"))
from ky_quy import S12, bat, mau, meta, nut, sv, tat, xdr  # noqa: E402
from stellar_sdk import (Account, AuthorizationFlag, ChangeTrust, Clawback, CreateAccount, IdMemo, Keypair,  # noqa: E402
                         Payment, SetOptions, SetTrustLineFlags, TransactionBuilder, TransactionEnvelope,
                         TrustLineFlags)
from stellar_sdk.sep import stellar_web_authentication as wa  # noqa: E402
from stellar_sdk.sep.ed25519_public_key_signer import Ed25519PublicKeySigner  # noqa: E402
from stellar_sdk.sep.exceptions import InvalidSep10ChallengeError  # noqa: E402
from stellar_sdk.sep.stellar_toml import fetch_stellar_toml  # noqa: E402

DAY = Path(__file__).resolve().parent
CONG, MIEN = 12950, "127.0.0.1:12950"
DV, VND, KHOA_JWT = 10 ** 7, mau.VND, b"khoa-jwt-minh-hoa"


# ---------------------------------------------------------------- JWT (HS256) bằng thư viện chuẩn

def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=")


def tao_jwt(sub, song=3600):
    n = int(time.time())
    p = b64(b'{"alg":"HS256"}') + b"." + b64(json.dumps({"iss": "http://" + MIEN, "sub": sub, "iat": n, "exp": n + song}).encode())
    return (p + b"." + b64(hmac.new(KHOA_JWT, p, hashlib.sha256).digest())).decode()


def doc_jwt(h):
    """Tài khoản trong tiêu đề Authorization, hoặc None nếu chữ ký sai hay hết hạn."""
    if not (h or "").startswith("Bearer "):
        return None
    p, _, k = h[7:].encode().rpartition(b".")
    if not hmac.compare_digest(k, b64(hmac.new(KHOA_JWT, p, hashlib.sha256).digest())):
        return None
    c = p.split(b".")[1]
    n = json.loads(base64.urlsafe_b64decode(c + b"=" * (-len(c) % 4)))
    return n["sub"] if n["exp"] > time.time() else None


# ---------------------------------------------------------------- tổ chức neo

class Neo:
    """Sổ giao dịch, tài khoản ngân hàng, và bộ xử lý chạy sau mỗi sổ cái."""
    PHI = D("0.01")

    def __init__(self, s, phat_hanh, quay, web):
        self.s, self.ph, self.quay, self.web = s, phat_hanh, quay, web
        self.gd, self.ngan_hang, self.da_xem, self.thu_thach, self.la = {}, D(0), 0, {}, []

    def tin_cay(self, g):
        k = xdr.LedgerKey(xdr.LedgerEntryType.TRUSTLINE, trust_line=xdr.LedgerKeyTrustLine(
            Keypair.from_public_key(g).xdr_account_id(), VND.to_trust_line_asset_xdr_object()))
        e = nut.http_post(self.s.m.q, "getledgerentryraw", {"key": [k.to_xdr()]}).get("entries")
        return xdr.LedgerEntry.from_xdr(e[0]["entry"]).data.trust_line if e else None

    def doi(self, g, tt, **kw):
        g.update(kw, status=tt)
        g["lich_su"].append(tt)

    def tao(self, loai, ai):
        i = str(len(self.gd) + 1)
        self.gd[i] = g = {"id": i, "kind": loai, "account": ai, "lich_su": []}
        self.doi(g, "incomplete")
        return g

    def dien(self, i, so):
        """Người dùng điền xong biểu mẫu web."""
        g, so = self.gd[i], D(so)
        them = {} if g["kind"] == "deposit" else {
            "withdraw_anchor_account": self.quay.public_key, "withdraw_memo": i, "withdraw_memo_type": "id"}
        phi = so * self.PHI
        self.doi(g, "pending_user_transfer_start", amount_in=str(so), amount_fee=str(phi), amount_out=str(so - phi), **them)

    def ngan_hang_nhan(self, i, so):
        self.ngan_hang += D(so)
        self.doi(self.gd[i], "pending_anchor")

    def xu_ly(self):
        for g in [g for g in self.gd.values() if g["kind"] == "deposit" and g["status"] in ("pending_anchor", "pending_trust")]:
            tl = self.tin_cay(g["account"])
            if tl is None:
                if g["status"] != "pending_trust":
                    self.doi(g, "pending_trust")
                continue
            ops = [Payment(g["account"], VND, g["amount_out"])]
            if not tl.flags.uint32 & 1:  # phê duyệt và trả tiền trong cùng một giao dịch
                ops.insert(0, SetTrustLineFlags(g["account"], VND, set_flags=TrustLineFlags.AUTHORIZED_FLAG))
            self.doi(g, "pending_stellar")
            r = self.s.m.gui("AnchorVN trả %s" % g["amount_out"], self.ph, ops, phi=200)
            self.doi(g, "completed" if r["ma"] == "txSUCCESS" else "error", stellar_transaction_id=r["hash"])
        # Tiền đến quầy: đọc sự kiện transfer; memo của Payment nằm ở to_muxed_id (CAP-67).
        for lcm in meta.doc(self.s.m.d):
            m = lcm.v2 if lcm.v == 2 else None
            if m is None or m.ledger_header.header.ledger_seq.uint32 <= self.da_xem:
                continue
            self.da_xem = m.ledger_header.header.ledger_seq.uint32
            for t in m.tx_processing:
                for o in t.tx_apply_processing.v4.operations:
                    for e in o.events:
                        tp, d = [sv(x) for x in e.body.v0.topics], sv(e.body.v0.data)
                        if tp[0] == "transfer" and tp[2] == self.quay.public_key and tp[3].startswith("VND:"):
                            self.tien_den(tp[1], d, t.result.transaction_hash.hash.hex())

    def tien_den(self, tu, d, h):
        so, memo = (d["amount"], str(d.get("to_muxed_id"))) if isinstance(d, dict) else (d, None)
        g = self.gd.get(memo)
        if not g or g["status"] != "pending_user_transfer_start" or D(g["amount_in"]) * DV != so:
            self.la.append({"tu": tu, "so": so / DV, "memo": memo, "tx": h})
            return
        self.s.m.gui("quầy hủy %d VND" % (so / DV), self.quay, [Payment(self.ph.public_key, VND, g["amount_in"])])
        self.ngan_hang -= D(g["amount_out"])  # chuyển khoản cho khách; phí ở lại ngân hàng
        self.doi(g, "pending_external", stellar_transaction_id=h)
        self.doi(g, "completed")


class May(BaseHTTPRequestHandler):
    neo = None

    def log_message(self, *a):
        pass

    def tra(self, ma, x, loai="application/json"):
        b = x if isinstance(x, bytes) else json.dumps(x).encode()
        self.send_response(ma)
        self.send_header("Content-Type", loai)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        duong, _, q = self.path.partition("?")
        q = dict(x.split("=", 1) for x in q.split("&") if x)
        if duong == "/.well-known/stellar.toml":
            return self.tra(200, (DAY / "stellar.toml").read_bytes(), "text/plain")
        if duong == "/auth":
            x = wa.build_challenge_transaction(self.neo.web.secret, q["account"], MIEN, MIEN, nut.PASSPHRASE)
            h = TransactionEnvelope.from_xdr(x, nut.PASSPHRASE).hash().hex()
            self.neo.thu_thach[h] = True  # mỗi thử thách đổi được nhiều nhất một JWT
            return self.tra(200, {"transaction": x, "network_passphrase": nut.PASSPHRASE})
        ai = doc_jwt(self.headers.get("Authorization"))
        if ai is None:
            return self.tra(403, {"type": "authentication_required"})
        g = self.neo.gd.get(q.get("id"))
        if duong != "/sep24/transaction" or not g or g["account"] != ai:  # không để lộ giao dịch của người khác
            return self.tra(404, {"error": "not found"})
        self.tra(200, {"transaction": {k: v for k, v in g.items() if k not in ("lich_su", "account")}})

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/auth":
            return self.dang_nhap(d["transaction"])
        ai = doc_jwt(self.headers.get("Authorization"))
        if ai is None:
            return self.tra(403, {"type": "authentication_required"})
        loai = {"/sep24/transactions/deposit/interactive": "deposit", "/sep24/transactions/withdraw/interactive": "withdrawal"}[self.path]
        g = self.neo.tao(loai, ai)
        self.tra(200, {"type": "interactive_customer_info_needed", "id": g["id"], "url": "http://%s/bieu-mau?id=%s" % (MIEN, g["id"])})

    def dang_nhap(self, x):
        n = self.neo
        try:
            c = wa.read_challenge_transaction(x, n.web.public_key, MIEN, MIEN, nut.PASSPHRASE)
            tk, _ = nut.tai_khoan(n.s.m.q, c.client_account_id)
            t = list(tk.thresholds.thresholds)  # [trọng số khóa chủ, thấp, trung bình, cao]
            ky = [Ed25519PublicKeySigner(c.client_account_id, t[0])]
            wa.verify_challenge_transaction_threshold(x, n.web.public_key, MIEN, MIEN, nut.PASSPHRASE, t[2], ky)
            if not n.thu_thach.pop(c.transaction.hash().hex(), None):
                raise InvalidSep10ChallengeError("challenge already used or unknown")
        except InvalidSep10ChallengeError as e:
            return self.tra(400, {"error": str(e)})
        self.tra(200, {"token": tao_jwt(c.client_account_id)})


# ---------------------------------------------------------------- ví của Alice

def http(duong, d=None, jwt=None):
    y = urllib.request.Request(duong, None if d is None else json.dumps(d).encode(),
                               {"Content-Type": "application/json", **({"Authorization": "Bearer " + jwt} if jwt else {})})
    try:
        r = urllib.request.urlopen(y, timeout=20)
        return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12900)
    p.add_argument("--cho-tep", help="chờ tệp này xuất hiện trước khi bắt đầu (dùng cho lan-theo.sh)")
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch14-")
    bat(d, a.http, "EMIT_CLASSIC_EVENTS=true")
    may = None
    try:
        s = S12(d, a.http)
        A, N = mau.khoa("Alice"), mau.khoa("AnchorVN")
        Q = Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/quay").digest())
        W = Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/anchorvn-web").digest())
        F = AuthorizationFlag
        s.m.gui("tạo tài khoản", s.goc, [CreateAccount(k.public_key, "1000") for k in (A, N, Q, W)], phi=400)
        s.m.gui("AnchorVN đặt cờ và home_domain", N, [SetOptions(
            set_flags=F.AUTHORIZATION_REQUIRED | F.AUTHORIZATION_REVOCABLE | F.AUTHORIZATION_CLAWBACK_ENABLED, home_domain=MIEN)])
        s.m.gui("quầy mở đường tin cậy", Q, [ChangeTrust(VND)])
        s.m.gui("phê duyệt quầy", N, [SetTrustLineFlags(Q.public_key, VND, set_flags=TrustLineFlags.AUTHORIZED_FLAG)])
        neo = May.neo = Neo(s, N, Q, W)
        may = ThreadingHTTPServer(("127.0.0.1", CONG), May)
        threading.Thread(target=may.serve_forever, daemon=True).start()
        nk, kq = [], {}
        while a.cho_tep and not Path(a.cho_tep).exists():
            time.sleep(0.1)

        def chup(ten):
            luu = sum((neo.tin_cay(k.public_key).balance.int64 if neo.tin_cay(k.public_key) else 0) for k in (A, Q)) / DV
            al = neo.tin_cay(A.public_key)
            nk.append({"buoc": ten, "ngan_hang": float(neo.ngan_hang), "luu_hanh": luu, "alice": al.balance.int64 / DV if al else None,
                       "co_alice": al.flags.uint32 if al else None, "trang_thai": {i: g["status"] for i, g in neo.gd.items()}})
            print(nk[-1])

        toml = fetch_stellar_toml(MIEN, use_http=True)
        w, s24 = toml["WEB_AUTH_ENDPOINT"], toml["TRANSFER_SERVER_SEP0024"]
        c = http(w + "?account=" + A.public_key)[1]
        t = TransactionEnvelope.from_xdr(c["transaction"], nut.PASSPHRASE)
        t.sign(A)
        # Thử thách là một giao dịch đúng cú pháp: nộp lên mạng thì sao? (Bỏ giới hạn thời gian vì đồng
        # hồ ảo của nút độc lập chậm hơn giờ thật.)
        x = TransactionBuilder(Account(W.public_key, -1), nut.PASSPHRASE, 100).add_time_bounds(0, 0)
        x = x.append_manage_data_op(MIEN + " auth", "x", A.public_key).build()
        x.sign(W)
        x.sign(A)
        kq["nop_thu_thach_len_mang"] = [xdr.TransactionResult.from_xdr(nut.http(a.http, "tx", {"blob": y.to_xdr()})["error"]).result.code.name
                                        for y in (t, x)]
        jwt = http(w, {"transaction": t.to_xdr()})[1]["token"]
        kq["doi_lan_hai"] = http(w, {"transaction": t.to_xdr()})
        kq["khong_jwt"] = http(s24 + "/transactions/deposit/interactive", {"asset_code": "VND"})
        kq["jwt_sua"] = http(s24 + "/transactions/deposit/interactive", {"asset_code": "VND"}, jwt[:-2] + "xx")[0]

        # Nạp 1.000.000 khi chưa có đường tin cậy.
        i = http(s24 + "/transactions/deposit/interactive", {"asset_code": "VND"}, jwt)[1]["id"]
        chup("Alice mở giao dịch nạp")
        neo.dien(i, 1_000_000)
        neo.ngan_hang_nhan(i, 1_000_000)
        chup("ngân hàng nhận 1.000.000")
        neo.xu_ly()
        chup("AnchorVN xử lý: thiếu đường tin cậy")
        s.m.gui("Alice mở đường tin cậy", A, [ChangeTrust(VND)])
        chup("Alice mở đường tin cậy")
        neo.xu_ly()
        chup("phê duyệt và phát hành")

        # Rút 300.000, đúng memo.
        r = http(s24 + "/transactions/withdraw/interactive", {"asset_code": "VND"}, jwt)[1]
        neo.dien(r["id"], 300_000)
        g = http(s24 + "/transaction?id=" + r["id"], jwt=jwt)[1]["transaction"]
        kq["huong_dan_rut"] = g
        tra = lambda so, memo, ten: s.m.gui(ten, A, [Payment(g["withdraw_anchor_account"], VND, so)],  # noqa: E731
                                            cau_hinh=lambda b: (b.add_time_bounds(0, 0), memo and b.add_memo(IdMemo(int(memo)))))
        tra(g["amount_in"], g["withdraw_memo"], "Alice trả quầy, đúng memo")
        chup("Alice trả quầy 300.000 kèm memo")
        neo.xu_ly()
        chup("hủy 300.000, trả 297.000 qua ngân hàng")

        # Quên memo: tiền đến quầy nhưng không khớp giao dịch nào; trả lại tay.
        tra("50000", None, "Alice trả quầy, quên memo")
        neo.xu_ly()
        chup("Alice trả quầy 50.000, quên memo")
        kq["tien_la"] = [dict(x) for x in neo.la]
        s.m.gui("hoàn 50.000", Q, [Payment(A.public_key, VND, "50000")])
        chup("quầy hoàn lại 50.000")

        # Khóa, sau đó thu hồi theo lệnh tòa (giả định).
        s.m.gui("khóa đường tin cậy của Alice", N, [SetTrustLineFlags(
            A.public_key, VND, clear_flags=TrustLineFlags.AUTHORIZED_FLAG, set_flags=TrustLineFlags.AUTHORIZED_TO_MAINTAIN_LIABILITIES_FLAG)])
        kq["tra_khi_bi_khoa"] = tra("1", None, "Alice trả khi bị khóa").get("thao_tac")
        s.m.gui("thu hồi 100.000", N, [Clawback(VND, A.public_key, "100000")])
        chup("khóa và thu hồi 100.000")
        kq["buoc"], kq["giao_dich"] = nk, {i: {k: v for k, v in g.items() if k != "account"} for i, g in neo.gd.items()}
    finally:
        if may:
            may.shutdown()
        tat(d)
    (DAY / "ket-qua" / "neo.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    print(json.dumps({k: v for k, v in kq.items() if k != "buoc"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
