#!/usr/bin/env python3
"""Chương 14: làm ví cho dịch vụ neo thử nghiệm của SDF trên mạng thử (testanchor.stellar.org).

  python neo_sdf.py

Khóa sinh mới mỗi lần, XLM thử lấy từ Friendbot; dữ liệu trong biểu mẫu là dữ liệu giả. Các bước:
SEP-1 (stellar.toml) -> SEP-10 (JWT) -> SEP-24 nạp 5 SRT -> SEP-24 rút 2 SRT -> SEP-38 (báo giá) ->
SEP-45 (đăng nhập bằng tài khoản hợp đồng). Biểu mẫu tương tác của dịch vụ là một trang web; chương
trình gửi đúng các yêu cầu mà trang đó gửi. Kết quả: ket-qua/neo-sdf.json. Khóa và JWT không được ghi ra.
"""
import base64
import datetime
import hashlib
import json
import time
import tomllib
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path

from stellar_sdk import (Asset, Keypair, Network, Server, SorobanServer, TransactionBuilder, auth, scval, xdr)
from stellar_sdk.sep.stellar_soroban_web_authentication import read_challenge_authorization_entries
from stellar_sdk.sep.stellar_web_authentication import read_challenge_transaction

GOC = Path(__file__).resolve().parents[1]
MIEN = "testanchor.stellar.org"
BIEU_MAU = "https://anchor-reference-server-testanchor.stellar.org"  # máy chủ sau trang web của dịch vụ
MANG = Network.TESTNET_NETWORK_PASSPHRASE
HORIZON, RPC = "https://horizon-testnet.stellar.org", "https://soroban-testnet.stellar.org"
KQ = {"ngay": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "dich_vu": MIEN}


def http(url, du_lieu=None, jwt=None, phuong_thuc=None):
    h = {"User-Agent": "python", "Content-Type": "application/json", **({"Authorization": "Bearer " + jwt} if jwt else {})}
    y = urllib.request.Request(url, None if du_lieu is None else json.dumps(du_lieu).encode(), h, method=phuong_thuc)
    try:
        r = urllib.request.urlopen(y, timeout=60)
        return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def jn(*a, **k):
    ma, t = http(*a, **k)
    if ma not in (200, 201):
        raise RuntimeError("HTTP %s: %s" % (ma, t[:400]))
    return json.loads(t) if t else {}


def giai_jwt(j):
    return [json.loads(base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))) for x in j.split(".")[:2]]


def theo_doi(toml, jwt, i, dung, han=240):
    """Hỏi trạng thái giao dịch tới khi gặp một trạng thái trong `dung`; ghi các lần đổi."""
    ds, t0 = [], time.time()
    while time.time() - t0 < han:
        g = jn(toml["TRANSFER_SERVER_SEP0024"] + "/transaction?id=" + i, jwt=jwt)["transaction"]
        if not ds or ds[-1]["status"] != g["status"]:
            ds.append({"status": g["status"], "giay": round(time.time() - t0, 1)})
            print("   ", ds[-1])
        if g["status"] in dung:
            break
        time.sleep(1.5)
    return ds, g


def bieu_mau(url, form):
    """Những gì trang web của dịch vụ thực hiện sau khi người dùng bấm gửi."""
    tok = url.split("token=")[1]
    phien = jn(BIEU_MAU + "/start", {}, jwt=tok)["sessionId"]
    return http(BIEU_MAU + "/submit", form, jwt=phien)[0]


def sach(g):
    return {k: v for k, v in g.items() if k not in ("more_info_url",) and v is not None}


def sep45(toml, k):
    """Triển khai tài khoản hợp đồng và đăng nhập bằng nó."""
    rpc = SorobanServer(RPC)
    chu = Keypair.random()  # khóa của tài khoản hợp đồng, khác khóa k trả phí

    def gui(them):
        b = TransactionBuilder(rpc.load_account(k.public_key), MANG, 100_000)
        them(b)
        tx = rpc.prepare_transaction(b.set_timeout(120).build())
        tx.sign(k)
        r = rpc.poll_transaction(rpc.send_transaction(tx).hash, max_attempts=40)
        assert r.status.value == "SUCCESS", r
        return scval.to_native(xdr.TransactionMeta.from_xdr(r.result_meta_xdr).v4.soroban_meta.return_value)
    w = (GOC / "hopdong/target/wasm32v1-none/release/tai_khoan.wasm").read_bytes()
    gui(lambda b: b.append_upload_contract_wasm_op(w))
    c = gui(lambda b: b.append_create_contract_op(hashlib.sha256(w).digest(), k.public_key,
                                                  [scval.to_bytes(chu.raw_public_key())])).address
    diem = toml["WEB_AUTH_FOR_CONTRACTS_ENDPOINT"]

    def thu(khoa, sua=None):
        """Xin thử thách mới (mỗi nonce chỉ dùng được một lần), ký phần của tài khoản c, gửi lại."""
        t = jn("%s?account=%s&home_domain=%s" % (diem, c, MIEN))
        p = read_challenge_authorization_entries(t["authorization_entries"], toml["SIGNING_KEY"], MIEN, MIEN,
                                                 toml["WEB_AUTH_CONTRACT_ID"])
        ds, ra = p.authorization_entries.soroban_authorization_entries, []
        han = rpc.get_latest_ledger().sequence + 60
        for e in ds:
            cr = e.credentials.address or e.credentials.address_v2
            if scval.from_address(xdr.SCVal(xdr.SCValType.SCV_ADDRESS, address=cr.address)).address == c:
                e = auth.authorize_entry(e, lambda a: scval.to_bytes(khoa.sign(hashlib.sha256(a.to_xdr_bytes()).digest())), han, MANG)
            ra.append(e)
        goi = {"authorization_entries": xdr.SorobanAuthorizationEntries(ra).to_xdr()}
        return ds, goi, http(diem, goi)
    sai = thu(Keypair.random())[2]
    ds, goi, dung = thu(chu)
    assert dung[0] == 200, dung
    lai = http(diem, goi)
    dung = json.loads(dung[1])
    args = scval.to_native(ds[0].root_invocation.function.contract_fn.args[0])
    return {"tai_khoan": c, "hop_dong_xac_thuc": toml["WEB_AUTH_CONTRACT_ID"], "so_phan_tu": len(ds),
            "ham": ds[0].root_invocation.function.contract_fn.function_name.sc_symbol.decode(),
            "doi_so": {a: (b.decode() if isinstance(b, bytes) else b) for a, b in args.items()},
            "ky_sai_khoa": {"http": sai[0], "tra_loi": sai[1][:200]}, "gui_lai": {"http": lai[0], "tra_loi": lai[1][:200]},
            "chung_thuc": [e.credentials.type.name for e in ds],
            "jwt": {x: v for x, v in giai_jwt(dung["token"])[1].items() if x != "jti"}}


def main():
    ma, t = http("https://%s/.well-known/stellar.toml" % MIEN)
    toml = tomllib.loads(t)
    KQ["sep1"] = {x: v for x, v in toml.items() if isinstance(v, str)}
    srt = next(Asset(c["code"], c["issuer"]) for c in toml["CURRENCIES"] if c["code"] == "SRT")
    k, sv = Keypair.random(), Server(HORIZON)
    http("https://friendbot.stellar.org/?addr=" + k.public_key)
    KQ["tai_khoan"] = k.public_key

    # SEP-10
    y = jn("%s?account=%s" % (toml["WEB_AUTH_ENDPOINT"], k.public_key))
    p = read_challenge_transaction(y["transaction"], toml["SIGNING_KEY"], MIEN, MIEN, MANG).transaction
    tx = p.transaction
    KQ["sep10"] = {"seq": tx.sequence, "thoi_han": tx.preconditions.time_bounds.max_time - tx.preconditions.time_bounds.min_time,
                   "thao_tac": [[o.data_name, len(o.data_value), o.source.account_id] for o in tx.operations]}
    khong_ky = http(toml["WEB_AUTH_ENDPOINT"], {"transaction": p.to_xdr()})
    p.sign(k)
    jwt = jn(toml["WEB_AUTH_ENDPOINT"], {"transaction": p.to_xdr()})["token"]
    d, n = giai_jwt(jwt)
    KQ["sep10"].update(khong_ky={"http": khong_ky[0], "tra_loi": khong_ky[1][:200]}, dau=d,
                       jwt={x: v for x, v in n.items() if x != "jti"}, jwt_song_giay=n["exp"] - n["iat"])
    print("JWT:", KQ["sep10"]["jwt"])

    # SEP-24 nạp: cố ý chưa mở đường tin cậy để xem dịch vụ xử lý ra sao.
    s24 = toml["TRANSFER_SERVER_SEP0024"]
    KQ["khong_jwt"] = http(s24 + "/transactions/deposit/interactive", {"asset_code": "SRT"})[0]
    KQ["info"] = jn(s24 + "/info")["deposit"]["SRT"]

    def nap():
        r = jn(s24 + "/transactions/deposit/interactive", {"asset_code": "SRT", "amount": "5"}, jwt=jwt)
        dau = jn(s24 + "/transaction?id=" + r["id"], jwt=jwt)["transaction"]["status"]
        bieu_mau(r["url"], {"amount": "5", "name": "Alice", "surname": "Test", "email": "alice@example.com"})
        ds, g = theo_doi(toml, jwt, r["id"], {"pending_trust", "completed", "error"})
        kq = {"loai": r["type"], "trang_thai": [{"status": dau}] + ds, "giao_dich": sach(g)}
        h = g.get("stellar_transaction_id")
        if h:
            kq["tren_chuoi"] = [{x: o.get(x) for x in ("type", "function", "from", "to", "amount", "asset_code", "source_account",
                                                       "asset_balance_changes")}
                                for o in sv.operations().for_transaction(h).call()["_embedded"]["records"]]
        return kq
    KQ["nap_khong_tin_cay"] = nap()
    b = TransactionBuilder(sv.load_account(k.public_key), MANG, 100_000).append_change_trust_op(srt).set_timeout(60).build()
    b.sign(k)
    sv.submit_transaction(b)
    KQ["nap"] = nap()

    # SEP-24 rút: ví chỉ trả tiền khi trạng thái là pending_user_transfer_start.
    r = jn(s24 + "/transactions/withdraw/interactive", {"asset_code": "SRT", "amount": "2"}, jwt=jwt)
    bieu_mau(r["url"], {"amount": "2", "name": "Alice", "surname": "Test", "email": "alice@example.com", "bank": "Bank", "account": "123"})
    ds, g = theo_doi(toml, jwt, r["id"], {"pending_user_transfer_start", "error"})
    b = TransactionBuilder(sv.load_account(k.public_key), MANG, 100_000).append_payment_op(
        g["withdraw_anchor_account"], srt, str(Decimal(g["amount_in"])))
    if g["withdraw_memo_type"] == "hash":
        b.add_hash_memo(base64.b64decode(g["withdraw_memo"]))
    elif g["withdraw_memo_type"] == "id":
        b.add_id_memo(int(g["withdraw_memo"]))
    else:
        b.add_text_memo(g["withdraw_memo"])
    b = b.set_timeout(60).build()
    b.sign(k)
    tra = sv.submit_transaction(b)["hash"]
    ds2, g = theo_doi(toml, jwt, r["id"], {"completed", "error"})
    KQ["rut"] = {"trang_thai": ds + [{"status": "(ví trả tiền kèm memo)"}] + ds2, "thanh_toan": tra, "giao_dich": sach(g)}

    # SEP-38: giá tham khảo và giá chắc chắn; kiểm công thức giá.
    q = toml["ANCHOR_QUOTE_SERVER"]
    a = "sell_asset=iso4217:USD&buy_asset=stellar:%s:%s&sell_amount=100&context=sep6" % (srt.code, srt.issuer)
    g1 = http(q + "/price?" + a, jwt=jwt)
    g2 = http(q + "/quote", {"sell_asset": "iso4217:USD", "buy_asset": "stellar:%s:%s" % (srt.code, srt.issuer),
                             "sell_amount": "100", "context": "sep6"}, jwt=jwt)
    KQ["sep38"] = {"price": [g1[0], json.loads(g1[1])], "quote": [g2[0], json.loads(g2[1])]}

    KQ["sep45"] = sep45(toml, k)


if __name__ == "__main__":
    try:
        main()
    finally:
        (Path(__file__).resolve().parent / "ket-qua" / "neo-sdf.json").write_text(
            json.dumps(KQ, indent=1, ensure_ascii=False), encoding="utf8")
        print(json.dumps(KQ, indent=1, ensure_ascii=False))
