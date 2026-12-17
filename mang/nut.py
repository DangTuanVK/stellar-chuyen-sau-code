#!/usr/bin/env python3
"""Dựng và điều khiển nút stellar-core trên một máy, dùng cho các ví dụ của sách.

Các lệnh (chạy bằng Python có stellar-sdk, ví dụ $STELLAR_PY):

  nut.py doclap THU_MUC [--http 11700] [--peer 11720] [--manual-close]
      Dựng một nút độc lập (RUN_STANDALONE) trong THU_MUC: sinh cấu hình, new-db,
      chạy nút, chờ cổng HTTP, gửi nâng cấp lên giao thức 30 và chờ tới khi sổ cái
      báo phiên bản 30.
  nut.py dung THU_MUC
      Dừng nút (hoặc cả mạng) đã dựng trong THU_MUC, theo PID ghi trong tệp.
  nut.py mang4 THU_MUC [--http 11710] [--peer 11730] [--so-ledger 6]
      Dựng mạng 4 trình xác thực A--D, quorum set {t:3, [A,B,C,D]}, bật nhật ký SCP
      mức TRACE, chờ cả bốn nút đồng bộ và cùng đóng thêm --so-ledger sổ cái.
  nut.py info --http CONG
      In tóm tắt /info của một nút.
  nut.py dongtay --http CONG [--so N] [--khong-closetime]
      Đóng N sổ cái thủ công trên nút độc lập có MANUAL_CLOSE, mặc định với closeTime
      tường minh lớn hơn đồng hồ ảo của nút (xem README).
  nut.py guitx --http CONG --query CONG_QUERY [--dong-tay] TX_BASE64
      Gửi giao dịch qua /tx?blob= và chờ tới khi số thứ tự của tài khoản nguồn
      tăng tới số thứ tự của giao dịch (tức giao dịch đã vào một sổ cái).

Đường dẫn stellar-core lấy từ biến STELLAR_CORE (mặc định: stellar-core trong PATH).
Khóa nút sinh tất định: hạt giống Ed25519 = sha256("stellar-chuyen-sau/nut-<tên>").
"""

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from stellar_sdk import FeeBumpTransactionEnvelope, parse_transaction_envelope_from_xdr
from stellar_sdk import Keypair, TransactionEnvelope, xdr

PASSPHRASE = "Standalone Network ; February 2017"
GIAO_THUC = 30
CORE = os.environ.get("STELLAR_CORE") or shutil.which("stellar-core") or "stellar-core"


def khoa_nut(ten):
    """Cặp khóa của nút tên `ten`, sinh tất định từ sha256 của một chuỗi cố định."""
    return Keypair.from_raw_ed25519_seed(
        hashlib.sha256(("stellar-chuyen-sau/nut-" + ten).encode()).digest())


def khoa_root(passphrase=PASSPHRASE):
    """Tài khoản root của sổ cái khởi tạo: hạt giống = sha256(passphrase mạng)."""
    return Keypair.from_raw_ed25519_seed(hashlib.sha256(passphrase.encode()).digest())


# ---------------------------------------------------------------- HTTP

def http(cong, lenh, tham_so=None, timeout=10):
    url = "http://127.0.0.1:%d/%s" % (cong, lenh)
    if tham_so:
        url += "?" + urllib.parse.urlencode(tham_so)
    with urllib.request.urlopen(url, timeout=timeout) as r:
        txt = r.read().decode()
    try:
        return json.loads(txt)
    except ValueError:
        return txt


def http_post(cong, lenh, du_lieu, timeout=10):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (cong, lenh),
                                 data=urllib.parse.urlencode(du_lieu, doseq=True).encode())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def info(cong):
    return http(cong, "info")["info"]


def cho(dieu_kien, mo_ta, han=120, buoc=0.5):
    """Gọi dieu_kien() tới khi trả về giá trị đúng hoặc hết hạn (giây)."""
    t0 = time.time()
    loi = None
    while time.time() - t0 < han:
        try:
            v = dieu_kien()
            if v:
                return v
        except Exception as e:  # nút chưa mở cổng, đang khởi động...
            loi = e
        time.sleep(buoc)
    raise TimeoutError("hết %d giây chờ: %s (lỗi cuối: %s)" % (han, mo_ta, loi))


# ---------------------------------------------------------------- cấu hình

def cfg_nut(ten, http_port, peer_port, query_port, doc_lap, manual_close=False,
            quorum=None, peers=(), them=()):
    kp = khoa_nut(ten)
    d = [
        "# Sinh bởi code/mang/nut.py; khóa nút: sha256(\"stellar-chuyen-sau/nut-%s\")" % ten,
        "HTTP_PORT=%d" % http_port,
        "PUBLIC_HTTP_PORT=false",
        "PEER_PORT=%d" % peer_port,
        'NETWORK_PASSPHRASE="%s"' % PASSPHRASE,
        # Nút độc lập đặt tên "self" cho khóa của mình (dùng trong [QUORUM_SET]); trong
        # mạng 4 nút, tên A--D khai báo ở VALIDATORS nên không đặt tên lần thứ hai.
        'NODE_SEED="%s%s"' % (kp.secret, " self" if doc_lap else ""),
        'NODE_HOME_DOMAIN="nut.local"',
        "NODE_IS_VALIDATOR=true",
        'DATABASE="sqlite3://stellar.db"',
        'BUCKET_DIR_PATH="buckets"',
        'LOG_FILE_PATH="nut.log"',
    ]
    if doc_lap:
        # Cổng truy vấn (/getledgerentryraw) chỉ được bật trên nút độc lập hoặc nút
        # không xác thực; nút xác thực trong mạng thật bị từ chối khi khởi động.
        d.insert(4, "HTTP_QUERY_PORT=%d" % query_port)
        d += ["RUN_STANDALONE=true", "UNSAFE_QUORUM=true", "FAILURE_SAFETY=0",
              # Luồng siêu dữ liệu đóng sổ cái (kết quả từng giao dịch, thao tác); chỉ
              # được bật khi nút không phải trình xác thực nối mạng. Đọc bằng meta.py.
              'METADATA_OUTPUT_STREAM="meta.xdr"']
        if manual_close:
            # Bộ hẹn giờ đòi giao dịch (TxDemandsManager) lặp mỗi 200 ms làm đồng hồ ảo
            # dừng ở phần lẻ của giây; manualclose không kèm closeTime khi đó vấp
            # releaseAssert(t >= mVirtualNow). Chu kỳ 1000 ms giữ đồng hồ ảo ở giây nguyên.
            d += ["MANUAL_CLOSE=true", "FLOOD_DEMAND_PERIOD_MS=1000"]
        # Dòng cấu hình thêm (vd. MAX_DEX_TX_OPERATIONS_IN_TX_SET=4 ở Chương 6).
        d += list(them)
        d += ["", "[QUORUM_SET]", "THRESHOLD_PERCENT=100", 'VALIDATORS=["$self"]']
    else:
        d += ["RUN_STANDALONE=false", "FAILURE_SAFETY=1",
              "KNOWN_PEERS=[%s]" % ", ".join('"127.0.0.1:%d"' % p for p in peers),
              "PREFERRED_PEERS=[%s]" % ", ".join('"127.0.0.1:%d"' % p for p in peers),
              "TARGET_PEER_CONNECTIONS=3"]
        # Nút xác thực ngoài chế độ độc lập phải có kho lịch sử đọc được. Mỗi nút
        # dùng một kho tệp cục bộ trong thư mục của mình (khởi tạo bằng new-hist).
        d += ["", "[HISTORY.local]",
              'get="cp lich-su/{0} {1}"',
              'put="cp {0} lich-su/{1}"',
              'mkdir="mkdir -p lich-su/{0}"']
        # Khai báo tên cho các khóa để nhật ký SCP in tên (A, B, ...) thay cho khóa.
        d += ["", "[QUORUM_SET]", "THRESHOLD_PERCENT=%d" % quorum[0],
              "VALIDATORS=[%s]" % ", ".join('"%s %s"' % (khoa_nut(t).public_key, t)
                                           for t in quorum[1])]
    return "\n".join(d) + "\n"


def chay_core(thu_muc, *tham_so, nen=False):
    """Chạy stellar-core trong thu_muc. nen=True: chạy nền, trả về PID."""
    lenh = [CORE] + list(tham_so) + ["--conf", "stellar-core.cfg"]
    if not nen:
        r = subprocess.run(lenh, cwd=thu_muc, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True)
        with open(os.path.join(thu_muc, tham_so[0] + ".out"), "w") as f:
            f.write(r.stdout)
        if r.returncode != 0:
            raise RuntimeError("stellar-core %s lỗi:\n%s" % (tham_so[0], r.stdout[-2000:]))
        return r
    out = open(os.path.join(thu_muc, "run.out"), "w")
    p = subprocess.Popen(lenh, cwd=thu_muc, stdout=out, stderr=subprocess.STDOUT,
                         start_new_session=True)
    with open(os.path.join(thu_muc, "core.pid"), "w") as f:
        f.write("%d\n" % p.pid)
    return p.pid


def nang_cap(cong, thoi_diem="1970-01-01T00:00:00Z"):
    """Hẹn nâng cấp giao thức. Lời hẹn hết hạn 15 phút sau thoi_diem (tính theo
    closeTime của sổ cái, Upgrades::removeUpgrades): nút độc lập dùng mốc 1970 vì
    sổ cái kế tiếp đóng ngay; mạng nhiều nút phải dùng mốc gần giờ hiện tại."""
    return http(cong, "upgrades", {"mode": "set", "upgradetime": thoi_diem,
                                   "protocolversion": GIAO_THUC})


# ---------------------------------------------------------------- đóng thủ công

RE_NOW = re.compile(r"last close time=(\d+), now=(\d+)")


def dong_tay(cong, bien=300, so_lan_thu=12):
    """Đóng một sổ cái trên nút RUN_STANDALONE + MANUAL_CLOSE một cách an toàn.

    Gọi manualclose không kèm closeTime có thể làm nút dừng ở
    releaseAssert(t >= mVirtualNow) (util/Timer.cpp): nút đặt đồng hồ ảo về giây
    nguyên, nhỏ hơn giá trị hiện tại khi đồng hồ ảo đang ở giữa một giây. Cách tránh:
    dò đồng hồ ảo bằng một closeTime cố ý quá sớm (nút từ chối và báo "now=<giây>"),
    sau đó truyền closeTime = max(now, last + 1) + bien. Đồng hồ ảo tự trôi rất nhanh
    khi nút rảnh, nên nếu bị từ chối "too early" thì nhân đôi bien và thử lại; lời từ
    chối này không làm nút dừng. Xem phan-tich/e06-manual-close.md.
    """
    for _ in range(so_lan_thu):
        tb = http(cong, "manualclose", {"closeTime": 1})
        m = RE_NOW.search(json.dumps(tb))
        if not m:
            raise RuntimeError("không đọc được đồng hồ ảo: %r" % tb)
        last, now = int(m.group(1)), int(m.group(2))
        ct = max(now, last + 1) + bien
        kq = http(cong, "manualclose", {"closeTime": ct}, timeout=60)
        if "too early" not in json.dumps(kq):
            return kq, now, ct
        bien *= 2
    raise RuntimeError("manualclose vẫn bị từ chối sau %d lần: %r" % (so_lan_thu, kq))


# ---------------------------------------------------------------- lệnh

def lenh_doclap(a):
    os.makedirs(a.thu_muc, exist_ok=True)
    with open(os.path.join(a.thu_muc, "stellar-core.cfg"), "w") as f:
        f.write(cfg_nut("doc-lap", a.http, a.peer, a.http + 1, True, a.manual_close,
                        them=a.them or ()))
    t0 = time.time()
    chay_core(a.thu_muc, "new-db")
    pid = chay_core(a.thu_muc, "run", nen=True)
    print("stellar-core:", subprocess.run([CORE, "version"], stdout=subprocess.PIPE,
                                          universal_newlines=True).stdout.split("\n")[0])
    print("PID", pid, "HTTP", a.http, "query", a.http + 1)
    cho(lambda: info(a.http), "cổng HTTP mở")
    print("nâng cấp:", nang_cap(a.http))
    if a.manual_close:
        print("manualclose:", dong_tay(a.http)[0])
    i = cho(lambda: (lambda x: x if x["ledger"]["version"] == GIAO_THUC else None)(info(a.http)),
            "sổ cái lên giao thức %d" % GIAO_THUC)
    print("sổ cái %d, giao thức %d, trạng thái %s, sau %.1f s" % (
        i["ledger"]["num"], i["ledger"]["version"], i["state"], time.time() - t0))
    print("root:", khoa_root().public_key)


def dung_pid(pid, han=30):
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return "đã dừng từ trước"
    t0 = time.time()
    while time.time() - t0 < han:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return "dừng sau %.1f s" % (time.time() - t0)
        # Tiến trình con của chính script này: thu hồi để không thành zombie.
        try:
            if os.waitpid(pid, os.WNOHANG)[0] == pid:
                return "dừng sau %.1f s" % (time.time() - t0)
        except ChildProcessError:
            pass
        time.sleep(0.2)
    os.kill(pid, signal.SIGKILL)
    return "SIGKILL sau %d s" % han


def lenh_dung(a):
    for goc, _, tep in os.walk(a.thu_muc):
        if "core.pid" in tep:
            pid = int(open(os.path.join(goc, "core.pid")).read())
            print(goc, pid, dung_pid(pid))
            os.remove(os.path.join(goc, "core.pid"))


def lenh_mang4(a):
    ten = ["A", "B", "C", "D"]
    os.makedirs(a.thu_muc, exist_ok=True)
    cong = {t: (a.http + i, a.peer + i, 0) for i, t in enumerate(ten)}
    for t in ten:
        tm = os.path.join(a.thu_muc, t)
        os.makedirs(tm, exist_ok=True)
        khac = [cong[u][1] for u in ten if u != t]
        with open(os.path.join(tm, "stellar-core.cfg"), "w") as f:
            f.write(cfg_nut(t, cong[t][0], cong[t][1], cong[t][2], False,
                            quorum=(75, ten), peers=khac))
        chay_core(tm, "new-db")
        chay_core(tm, "new-hist", "local")
    try:
        mang4_chay(a, ten, cong)
    except BaseException:
        lenh_dung(a)
        raise


def mang4_chay(a, ten, cong):
    t0 = time.time()
    for t in ten:
        pid = chay_core(os.path.join(a.thu_muc, t), "run", nen=True)
        print("nút %s: %s PID %d HTTP %d peer %d" % (t, khoa_nut(t).public_key, pid,
                                                    cong[t][0], cong[t][1]))
    for t in ten:
        cho(lambda: info(cong[t][0]), "HTTP nút " + t)
        print("  ll SCP:", http(cong[t][0], "ll", {"level": "TRACE", "partition": "SCP"}))
        nang_cap(cong[t][0], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60)))

    def dong_bo():
        ii = {t: info(cong[t][0]) for t in ten}
        ok = all(x["state"] == "Synced!" and x["ledger"]["version"] == GIAO_THUC
                 for x in ii.values())
        return ii if ok else None
    ii = cho(dong_bo, "bốn nút Synced! và giao thức %d" % GIAO_THUC, han=300, buoc=1)
    t1 = time.time()
    dau = min(x["ledger"]["num"] for x in ii.values())
    print("đồng bộ sau %.1f s, sổ cái %d" % (t1 - t0, dau))
    dich = dau + a.so_ledger
    cho(lambda: all(info(cong[t][0])["ledger"]["num"] >= dich for t in ten),
        "đóng tới sổ cái %d" % dich, han=60 + 10 * a.so_ledger, buoc=1)
    t2 = time.time()
    ii = {t: info(cong[t][0]) for t in ten}
    for t in ten:
        x = ii[t]
        print("nút %s: sổ cái %d hash %s giao thức %d %s" % (
            t, x["ledger"]["num"], x["ledger"]["hash"][:16], x["ledger"]["version"], x["state"]))
    print("%d sổ cái trong %.1f s (%.2f s/sổ cái)" % (a.so_ledger, t2 - t1,
                                                     (t2 - t1) / a.so_ledger))
    q = http(cong["A"][0], "quorum")["qset"]
    print("quorum nút A:", json.dumps({k: v for k, v in q.items() if k != "cost"},
                                       ensure_ascii=False, sort_keys=True))
    # Trích nhật ký SCP của một slot ở giữa (đủ các pha) từ nút A cho Chương 8.
    slot = dau + a.so_ledger // 2
    with open(os.path.join(a.thu_muc, "A", "nut.log")) as f, \
            open(os.path.join(a.thu_muc, "scp-A-slot%d.log" % slot), "w") as g:
        for dong in f:
            if " [SCP " in dong and ("i: %d " % slot in dong or "slot: %d" % slot in dong
                                    or "%d|" % slot in dong):
                g.write(dong)
    print("nhật ký SCP slot %d của nút A: scp-A-slot%d.log" % (slot, slot))


def lenh_info(a):
    i = info(a.http)
    print(json.dumps({k: i[k] for k in ("build", "protocol_version", "state", "ledger")
                      if k in i}, indent=1, ensure_ascii=False))


def lenh_dongtay(a):
    if a.khong_closetime:
        for _ in range(a.so):
            print(http(a.http, "manualclose", timeout=60))
        return
    for _ in range(a.so):
        kq, now, ct = dong_tay(a.http, a.bien)
        print("đồng hồ ảo %d -> closeTime %d: %s" % (now, ct, kq))


def tai_khoan(cong_query, dia_chi):
    """Đọc mục ACCOUNT qua cổng truy vấn /getledgerentryraw. Trả về (AccountEntry|None, sổ cái)."""
    k = xdr.LedgerKey(xdr.LedgerEntryType.ACCOUNT,
                      account=xdr.LedgerKeyAccount(Keypair.from_public_key(dia_chi)
                                                   .xdr_account_id()))
    r = http_post(cong_query, "getledgerentryraw", {"key": [k.to_xdr()]})
    for e in r.get("entries", []):
        return xdr.LedgerEntry.from_xdr(e["entry"]).data.account, r["ledgerSeq"]
    return None, r.get("ledgerSeq")


def seq_tai_khoan(cong_query, dia_chi):
    tk, l = tai_khoan(cong_query, dia_chi)
    return (tk.seq_num.sequence_number.int64 if tk else None), l


def so_du_tai_khoan(cong_query, dia_chi):
    tk, l = tai_khoan(cong_query, dia_chi)
    return (tk.balance.int64 if tk else None), l


def gui_tx(cong, cong_query, blob, han=60, dong_thu_cong=False):
    """Gửi giao dịch; chờ tới khi giao dịch vào sổ cái. Trả về dict kết quả.

    dong_thu_cong=True: nút chạy MANUAL_CLOSE, nên tự đóng một sổ cái sau khi gửi.
    """
    env = parse_transaction_envelope_from_xdr(blob, PASSPHRASE)
    tx = env.transaction
    if isinstance(env, FeeBumpTransactionEnvelope):
        # Phí nâng: số thứ tự và tài khoản nguồn lấy từ giao dịch bên trong.
        tx = tx.inner_transaction_envelope.transaction
    nguon = tx.source.account_id
    kq = {"hash": env.hash_hex(), "nguon": nguon, "seq": tx.sequence}
    t0 = time.time()
    tl = http(cong, "tx", {"blob": blob})
    kq["tx"] = tl
    if tl.get("status") != "PENDING":
        if "error" in tl:
            tr = xdr.TransactionResult.from_xdr(tl["error"])
            kq["loi"] = tr.result.code.name
            kq["fee_charged_bao_loi"] = tr.fee_charged.int64
            if tr.result.results:
                kq["thao_tac_loi"] = [o.code.name if o.tr is None else
                                      next(getattr(o.tr, k).code.name for k in vars(o.tr)
                                           if k != "type" and getattr(o.tr, k) is not None)
                                      for o in tr.result.results]
        return kq
    if dong_thu_cong:
        kq["manualclose"] = dong_tay(cong)[0]

    def da_vao():
        s, l = seq_tai_khoan(cong_query, nguon)
        return (s, l) if s is not None and s >= tx.sequence else None
    s, l = cho(da_vao, "giao dịch vào sổ cái", han=han)
    kq.update({"so_cai": l, "giay": round(time.time() - t0, 2)})
    return kq


def lenh_guitx(a):
    print(json.dumps(gui_tx(a.http, a.query, a.blob, dong_thu_cong=a.dong_tay),
                     indent=1, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    s = p.add_subparsers(dest="lenh")
    x = s.add_parser("doclap"); x.add_argument("thu_muc")
    x.add_argument("--http", type=int, default=11700); x.add_argument("--peer", type=int, default=11720)
    x.add_argument("--manual-close", action="store_true")
    x.add_argument("--them", action="append", help="dòng cấu hình thêm, lặp lại được")
    x.set_defaults(f=lenh_doclap)
    x = s.add_parser("dung"); x.add_argument("thu_muc"); x.set_defaults(f=lenh_dung)
    x = s.add_parser("mang4"); x.add_argument("thu_muc")
    x.add_argument("--http", type=int, default=11710); x.add_argument("--peer", type=int, default=11730)
    x.add_argument("--so-ledger", type=int, default=6); x.set_defaults(f=lenh_mang4)
    x = s.add_parser("info"); x.add_argument("--http", type=int, default=11700); x.set_defaults(f=lenh_info)
    x = s.add_parser("dongtay"); x.add_argument("--http", type=int, default=11700)
    x.add_argument("--so", type=int, default=1); x.add_argument("--bien", type=int, default=300)
    x.add_argument("--khong-closetime", action="store_true",
                   help="gọi manualclose trơn (chỉ an toàn khi FLOOD_DEMAND_PERIOD_MS=1000)")
    x.set_defaults(f=lenh_dongtay)
    x = s.add_parser("guitx"); x.add_argument("blob")
    x.add_argument("--http", type=int, default=11700); x.add_argument("--query", type=int, default=11701)
    x.add_argument("--dong-tay", action="store_true", help="nút MANUAL_CLOSE: tự đóng sổ cái")
    x.set_defaults(f=lenh_guitx)
    a = p.parse_args()
    if not a.lenh:
        p.print_help(); sys.exit(2)
    a.f(a)


if __name__ == "__main__":
    main()
