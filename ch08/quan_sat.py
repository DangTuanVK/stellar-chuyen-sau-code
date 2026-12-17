#!/usr/bin/env python3
"""Chương 8: quan sát thông điệp SCP thật của mạng 4 nút A--D qua một nút giả.

  STELLAR_CORE=/đường/dẫn/stellar-core python quan_sat.py [THU_MUC_TAM] [--http 12260]

Chương trình dựng mạng 4 nút (code/mang/nut.py mang4, quorum set {3: A, B, C, D}), dùng nút
giả của Chương 6 (code/ch06/bat_tay.py) bắt tay với nút A và ghi mọi SCP_MESSAGE mà A gửi
hoặc chuyển tiếp, theo ba pha:
  1. bình thường (khoảng 25 giây);
  2. tắt nút D (SIGTERM), quan sát tiếp --tat giây (mặc định 75; với 25 giây D bắt kịp
     ngay khi bật lại, với 75 giây D phải chờ điểm kiểm tra để bắt kịp từ kho lịch sử);
  3. khởi động lại D, quan sát tiếp.
Mỗi thông điệp được ghi: nút ký, slot, loại, và các trường lá phiếu (b, p, p', c.n, h.n) hoặc
đề cử (số phiếu X, Y); giá trị được rút gọn thành 4 byte đầu của SHA-256 kèm closeTime. Cuối
cùng lấy `http-command 'scp?limit=1'` của nút A và đọc nhật ký SCP của A (nút dẫn đầu, hết giờ đề
cử). Kết quả: ket-qua/<--ra>.
"""

import argparse
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang"), str(GOC / "ch06")]

from stellar_sdk import StrKey, xdr  # noqa: E402

import nut  # noqa: E402
from bat_tay import MT, NutGia, bat_tay_day_du  # noqa: E402

KET_QUA = GOC / "ch08" / "ket-qua"
TEN = {nut.khoa_nut(t).public_key: t for t in "ABCD"}
INF = 0xFFFFFFFF


def gia_tri(v):
    """Value (StellarValue đã mã hóa) -> 'abcd@closeTime/người đề xuất'. Người đề xuất đọc từ
    chữ ký lcValueSignature trong phần mở rộng của StellarValue."""
    h = hashlib.sha256(v.value).hexdigest()[:8]
    try:
        sv = xdr.StellarValue.from_xdr_bytes(v.value)
    except Exception:
        return h
    e = sv.ext
    sig = e.lc_value_signature or (e.signed_ms_value.lc_value_signature if e.signed_ms_value else None) \
        or (e.proposed_value.lc_value_signature if e.proposed_value else None) \
        or (e.proposed_ms_value.lc_value_signature if e.proposed_ms_value else None)
    ai = "?"
    if sig is not None:
        pk = StrKey.encode_ed25519_public_key(sig.node_id.node_id.ed25519.uint256)
        ai = TEN.get(pk, pk[:6])
    return "%s@%d/%s/%s" % (h, sv.close_time.time_point.uint64, ai, e.v.name.replace("STELLAR_VALUE_", ""))


def la_phieu(b):
    if b is None:
        return None
    n = b.counter.uint32
    return ["inf" if n == INF else n, gia_tri(b.value)]


def tom_tat(env):
    st = env.statement
    pk = StrKey.encode_ed25519_public_key(st.node_id.node_id.ed25519.uint256)
    p = st.pledges
    r = {"nut": TEN.get(pk, pk[:6]), "slot": st.slot_index.uint64, "loai": p.type.name.replace("SCP_ST_", "")}
    if p.prepare is not None:
        x = p.prepare
        r.update(b=la_phieu(x.ballot), p=la_phieu(x.prepared), pp=la_phieu(x.prepared_prime),
                 cn=x.n_c.uint32, hn=x.n_h.uint32)
    elif p.confirm is not None:
        x = p.confirm
        r.update(b=la_phieu(x.ballot), pn=x.n_prepared.uint32, cn=x.n_commit.uint32, hn=x.n_h.uint32)
    elif p.externalize is not None:
        x = p.externalize
        r.update(c=la_phieu(x.commit), hn=x.n_h.uint32)
    elif p.nominate is not None:
        x = p.nominate
        r.update(X=[gia_tri(v) for v in x.votes], Y=[gia_tri(v) for v in x.accepted])
    return r


def doc_nhat_ky_A(tep, ghi):
    """Từ nhật ký SCP của nút A: tập nút dẫn đầu A tính cho mỗi giá trị A đề cử (gắn với slot qua
    closeTime của giá trị), và các dòng 'Nomination for slot ... timed out'."""
    ct_slot = {}
    for m in ghi:
        for v in m.get("X", []):
            ct_slot.setdefault(int(v.split("@")[1].split("/")[0]), m["slot"])
    dan_dau, het_gio, ct = {}, [], None
    for dong in open(tep, errors="replace"):
        x = re.search(r"NominationProtocol::nominate \((\d+)\).*ct: (\d+)", dong)
        if x:
            ct = int(x.group(2))
            continue
        x = re.search(r"\]\s+leader (\S+)", dong)
        if x and ct is not None and ct in ct_slot:
            dan_dau.setdefault(ct_slot[ct], [])
            if x.group(1) not in dan_dau[ct_slot[ct]]:
                dan_dau[ct_slot[ct]].append(x.group(1))
            continue
        x = re.search(r"Nomination for slot (\d+) timed out (\d+) time\(s\) with the following round leaders: (\[.*\])", dong)
        if x:
            het_gio.append({"slot": int(x.group(1)), "so_lan": int(x.group(2)), "dan_dau": x.group(3)})
    return {"dan_dau_theo_A": dan_dau, "het_gio_de_cu": het_gio}


def nghe(g, giay, ghi, t0):
    g.s.settimeout(1)
    het = time.time() + giay
    while time.time() < het:
        try:
            m, _ = g.nhan()
        except socket.timeout:
            continue
        if m.type == MT.SCP_MESSAGE:
            r = tom_tat(m.envelope)
            r["t"] = round(time.time() - t0, 2)
            ghi.append(r)
        elif m.type == MT.SEND_MORE_EXTENDED:
            pass
        if len(ghi) % 100 == 0:
            # cấp thêm tín dụng để nút A không ngừng gửi
            g.gui(xdr.StellarMessage(MT.SEND_MORE_EXTENDED, send_more_extended_message=xdr.SendMoreExtended(
                xdr.Uint32(100), xdr.Uint32(150000))))


def ket_noi(peer):
    g, _, _ = bat_tay_day_du(peer)
    g.nhan()  # AUTH
    g.gui(xdr.StellarMessage(MT.SEND_MORE_EXTENDED, send_more_extended_message=xdr.SendMoreExtended(
        xdr.Uint32(200), xdr.Uint32(300000))))
    return g


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12260)
    p.add_argument("--giay", type=float, default=25, help="thời gian pha 1")
    p.add_argument("--tat", type=float, default=75, help="thời gian tắt D (pha 2)")
    p.add_argument("--ra", default="quan-sat-tat-lau.json", help="tên tệp kết quả")
    a = p.parse_args()
    d = Path(a.thu_muc or tempfile.mkdtemp(prefix="ch08-"))
    peer = a.http + 20
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "mang4", str(d), "--http", str(a.http),
                    "--peer", str(peer), "--so-ledger", "2"], check=True)
    kq = {}
    t0 = time.time()
    try:
        g = ket_noi(peer)
        ghi = []
        nghe(g, a.giay, ghi, t0)
        kq["pha1_binh_thuong"] = ghi
        # Pha 2: tắt D.
        pid_d = int((d / "D" / "core.pid").read_text())
        os.kill(pid_d, signal.SIGTERM)
        kq["tat_D_luc"] = round(time.time() - t0, 2)
        ghi = []
        nghe(g, a.tat, ghi, t0)
        kq["pha2_tat_D"] = ghi
        # Pha 3: khởi động lại D.
        time.sleep(1)
        pid = nut.chay_core(str(d / "D"), "run", nen=True)
        kq["bat_lai_D_luc"] = round(time.time() - t0, 2)
        ghi = []
        nghe(g, a.giay * 1.6, ghi, t0)
        kq["pha3_bat_lai_D"] = ghi
        g.dong()
        kq["scp_A"] = nut.http(a.http, "scp", {"limit": 1})
        kq["info"] = {t: nut.info(a.http + i)["ledger"]["num"] for i, t in enumerate("ABCD")}
        kq["nhat_ky_A"] = doc_nhat_ky_A(d / "A" / "nut.log",
                                        kq["pha1_binh_thuong"] + kq["pha2_tat_D"] + kq["pha3_bat_lai_D"])
        KET_QUA.mkdir(parents=True, exist_ok=True)
        (KET_QUA / a.ra).write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
        for k in ("pha1_binh_thuong", "pha2_tat_D", "pha3_bat_lai_D"):
            print(k, len(kq[k]), "thông điệp")
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", str(d)])


if __name__ == "__main__":
    main()
