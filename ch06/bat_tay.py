#!/usr/bin/env python3
"""Chương 6: một "nút giả" viết bằng Python bắt tay với stellar-core thật.

  STELLAR_CORE=/đường/dẫn/stellar-core python bat_tay.py [THU_MUC_TAM] [--http 12100]

Chương trình dựng mạng 4 nút A--D (code/mang/nut.py mang4), kết nối TCP tới cổng ngang hàng
của nút A và tự thực hiện bắt tay HELLO/AUTH theo đúng cách stellar-core làm:
  - chứng chỉ AuthCert: khóa Curve25519 tạm, hạn 3600 s, chữ ký Ed25519 của khóa nút trên
    SHA-256(XDR(networkID, ENVELOPE_TYPE_AUTH, expiration, pubkey))   (overlay/PeerAuth.cpp)
  - khóa chung K = HKDF-extract(X25519(bí mật, công khai bên kia) || pubA || pubB)
    (crypto/Curve25519.cpp), HKDF-extract(x) = HMAC-SHA256(32 byte 0, x)  (crypto/SHA.cpp)
  - K_AB = HKDF-expand(K, 0 || nonceA || nonceB), K_BA = HKDF-expand(K, 1 || nonceB || nonceA),
    HKDF-expand(K, x) = HMAC-SHA256(K, x || 0x01); A là bên gọi        (overlay/PeerAuth.cpp)
  - MAC mỗi thông điệp = HMAC-SHA256(khóa, XDR(uint64 sequence) || XDR(StellarMessage))
    (overlay/Hmac.cpp)
Sau bắt tay, chương trình nhận thông điệp trong vài giây, kiểm MAC từng thông điệp bằng khóa
tự dẫn xuất, và giải mã XDR các thông điệp SCP: nội dung đọc được trực tiếp, không mã hóa.
Bốn phép thử tiếp theo gửi thông điệp sai (số thứ tự, MAC, mạng, cờ AUTH) và ghi phản ứng của
nút. Kết quả: ket-qua/bat-tay.json.
"""

import argparse
import hashlib
import hmac
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]

import nacl.bindings as nb  # noqa: E402
from stellar_sdk import Keypair, StrKey, xdr  # noqa: E402

import nut  # noqa: E402

KET_QUA = GOC / "ch06" / "ket-qua"
TEN = {nut.khoa_nut(t).public_key: t for t in "ABCD"}
KHOA_GIA = Keypair.from_raw_ed25519_seed(hashlib.sha256(b"stellar-chuyen-sau/nut-gia").digest())
MT = xdr.MessageType


def hkdf_extract(b):
    return hmac.new(bytes(32), b, hashlib.sha256).digest()


def hkdf_expand(k, b):
    return hmac.new(k, b + b"\x01", hashlib.sha256).digest()


def xdr_u64(n):
    return struct.pack(">Q", n)


class NutGia:
    """Một kết nối TCP tới stellar-core, phía ta là bên gọi (A, WE_CALLED_REMOTE)."""

    def __init__(self, cong, passphrase=nut.PASSPHRASE):
        self.s = socket.create_connection(("127.0.0.1", cong), timeout=5)
        self.network_id = hashlib.sha256(passphrase.encode()).digest()
        self.bi_mat = os.urandom(32)
        self.cong_khai = nb.crypto_scalarmult_base(self.bi_mat)
        self.nonce = os.urandom(32)
        self.seq_gui = 0
        self.seq_nhan = 0
        self.k_gui = self.k_nhan = None

    # --- khung bản ghi: 4 byte độ dài, bit cao bằng 1 -----------------------------------
    def gui_tho(self, am):
        b = am.to_xdr_bytes()
        self.s.sendall(struct.pack(">I", len(b) | 0x80000000) + b)

    def nhan_tho(self):
        dau = self._doc(4)
        n = struct.unpack(">I", dau)[0] & 0x7FFFFFFF
        return xdr.AuthenticatedMessage.from_xdr_bytes(self._doc(n)), n

    def _doc(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c:
                raise ConnectionError("nút đóng kết nối")
            b += c
        return b

    # --- MAC ---------------------------------------------------------------------------
    def gui(self, msg, seq=None, hong_mac=False):
        s = self.seq_gui if seq is None else seq
        mac = b"\0" * 32
        if msg.type not in (MT.HELLO, MT.ERROR_MSG):
            mac = hmac.new(self.k_gui, xdr_u64(s) + msg.to_xdr_bytes(), hashlib.sha256).digest()
            if hong_mac:
                mac = bytes([mac[0] ^ 1]) + mac[1:]
            self.seq_gui += 1
        else:
            s = 0
        self.gui_tho(xdr.AuthenticatedMessage(xdr.Uint32(0), xdr.AuthenticatedMessageV0(
            xdr.Uint64(s), msg, xdr.HmacSha256Mac(mac))))

    def nhan(self):
        am, n = self.nhan_tho()
        v0 = am.v0
        m = v0.message
        kq = {"loai": m.type.name, "seq": v0.sequence.uint64, "byte": n}
        if m.type not in (MT.HELLO, MT.ERROR_MSG):
            mong = hmac.new(self.k_nhan, xdr_u64(v0.sequence.uint64) + m.to_xdr_bytes(),
                            hashlib.sha256).digest()
            kq["mac_dung"] = hmac.compare_digest(mong, v0.mac.mac)
            kq["seq_dung"] = v0.sequence.uint64 == self.seq_nhan
            self.seq_nhan += 1
        return m, kq

    # --- bắt tay -----------------------------------------------------------------------
    def hello(self, overlay=(43, 42), ledger=30, network_id=None, cert_network_id=None):
        """network_id: mã mạng ghi trong Hello; cert_network_id: mã mạng dùng khi ký chứng chỉ."""
        het_han = int(time.time()) + 3600
        bam = hashlib.sha256((cert_network_id or self.network_id) + struct.pack(">i", 3) +
                             xdr_u64(het_han) + self.cong_khai).digest()
        cert = xdr.AuthCert(xdr.Curve25519Public(self.cong_khai), xdr.Uint64(het_han),
                            xdr.Signature(KHOA_GIA.sign(bam)))
        h = xdr.Hello(xdr.Uint32(ledger), xdr.Uint32(overlay[0]), xdr.Uint32(overlay[1]),
                      xdr.Hash(network_id or self.network_id), b"nut-gia-python", 11999,
                      xdr.NodeID(KHOA_GIA.xdr_public_key()), cert, xdr.Uint256(self.nonce))
        self.gui(xdr.StellarMessage(MT.HELLO, hello=h))

    def nhan_hello(self):
        m, kq = self.nhan()
        if m.type != MT.HELLO:
            return m, kq, None
        h = m.hello
        pk = StrKey.encode_ed25519_public_key(h.peer_id.node_id.ed25519.uint256)
        cert = h.cert
        bam = hashlib.sha256(h.network_id.hash + struct.pack(">i", 3) +
                             xdr_u64(cert.expiration.uint64) + cert.pubkey.key).digest()
        try:
            Keypair.from_public_key(pk).verify(bam, cert.sig.signature)
            cert_dung = True
        except Exception:
            cert_dung = False
        # Dẫn xuất khóa: ta là A (bên gọi), nút là B.
        q = nb.crypto_scalarmult(self.bi_mat, cert.pubkey.key)
        K = hkdf_extract(q + self.cong_khai + cert.pubkey.key)
        self.k_gui = hkdf_expand(K, b"\x00" + self.nonce + h.nonce.uint256)
        self.k_nhan = hkdf_expand(K, b"\x01" + h.nonce.uint256 + self.nonce)
        tt = {"nut": TEN.get(pk, pk[:8]), "ledgerVersion": h.ledger_version.uint32,
              "overlayVersion": h.overlay_version.uint32,
              "overlayMinVersion": h.overlay_min_version.uint32,
              "versionStr": h.version_str.decode(), "listeningPort": h.listening_port,
              "cert_con_han_giay": cert.expiration.uint64 - int(time.time()),
              "cert_chu_ky_dung": cert_dung,
              "khoa_curve25519_nut": cert.pubkey.key.hex()}
        return m, kq, tt

    def dong(self):
        try:
            self.s.close()
        except OSError:
            pass


def phan_ung(g, so_lan=6):
    """Đọc tới khi nút đóng kết nối; trả danh sách thông điệp nhận được và lý do kết thúc."""
    da_nhan = []
    try:
        for _ in range(so_lan):
            m, kq = g.nhan()
            if m.type == MT.ERROR_MSG:
                kq["loi"] = {"ma": m.error.code.name, "thong_diep": m.error.msg.decode()}
            da_nhan.append(kq)
        return da_nhan, "kết nối vẫn mở"
    except (ConnectionError, socket.timeout, OSError) as e:
        return da_nhan, "nút đóng kết nối (%s)" % type(e).__name__


def bat_tay_day_du(cong):
    g = NutGia(cong)
    g.hello()
    _, kq_hello, tt = g.nhan_hello()
    g.gui(xdr.StellarMessage(MT.AUTH, auth=xdr.Auth(200)))
    return g, kq_hello, tt


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12100)
    p.add_argument("--giay", type=float, default=12)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch06-")
    peer = a.http + 20
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "mang4", d, "--http", str(a.http),
                    "--peer", str(peer), "--so-ledger", "2"], check=True)
    kq = {"khoa_nut_gia": KHOA_GIA.public_key}
    try:
        # 1. Bắt tay đầy đủ, nhận thông điệp trong a.giay giây.
        g, kq_hello, tt = bat_tay_day_du(peer)
        kq["hello_cua_nut_A"] = tt
        nhat = []
        m, x = g.nhan()
        nhat.append(x)
        auth_ok = m.type == MT.AUTH
        g.gui(xdr.StellarMessage(MT.SEND_MORE_EXTENDED, send_more_extended_message=xdr.SendMoreExtended(
            xdr.Uint32(200), xdr.Uint32(300000))))
        g.gui(xdr.StellarMessage(MT.GET_SCP_STATE, get_scp_ledger_seq=xdr.Uint32(0)))
        scp = []
        t0 = time.time()
        g.s.settimeout(1)
        while time.time() - t0 < a.giay:
            try:
                m, x = g.nhan()
            except socket.timeout:
                continue
            nhat.append(x)
            if m.type == MT.SCP_MESSAGE:
                st = m.envelope.statement
                pk = StrKey.encode_ed25519_public_key(st.node_id.node_id.ed25519.uint256)
                scp.append({"nut": TEN.get(pk, pk[:8]), "slot": st.slot_index.uint64,
                            "pha": st.pledges.type.name, "byte_xdr": x["byte"]})
            if m.type == MT.SEND_MORE_EXTENDED:
                x["cap"] = [m.send_more_extended_message.num_messages.uint32,
                            m.send_more_extended_message.num_bytes.uint32]
        g.dong()
        dem = {}
        for x in nhat:
            dem[x["loai"]] = dem.get(x["loai"], 0) + 1
        kq["phien_day_du"] = {
            "auth_cua_nut": auth_ok, "so_thong_diep": len(nhat),
            "moi_mac_dung": all(x.get("mac_dung", True) for x in nhat),
            "moi_seq_dung": all(x.get("seq_dung", True) for x in nhat),
            "seq_dau_cuoi": [nhat[0]["seq"], nhat[-1]["seq"]],
            "dem_theo_loai": dem, "vai_thong_diep_scp": scp[:6],
            "scp_slot": sorted({x["slot"] for x in scp}),
            "scp_theo_pha": {p_: sum(1 for x in scp if x["pha"] == p_)
                             for p_ in sorted({x["pha"] for x in scp})},
            "scp_theo_nut": {n_: sum(1 for x in scp if x["nut"] == n_)
                             for n_ in sorted({x["nut"] for x in scp})},
            "so_cai_nut_A_luc_dong": nut.info(a.http)["ledger"]["num"],
            "send_more_dau": next((x.get("cap") for x in nhat if "cap" in x), None)}

        # 2. Thông điệp sai số thứ tự (gửi seq 5 khi nút chờ seq 1).
        thu = {}
        g, _, _ = bat_tay_day_du(peer)
        g.nhan()
        g.gui(xdr.StellarMessage(MT.GET_SCP_STATE, get_scp_ledger_seq=xdr.Uint32(0)), seq=5)
        thu["sai_so_thu_tu"] = phan_ung(g)
        g.dong()
        # 3. MAC bị sửa một bit.
        g, _, _ = bat_tay_day_du(peer)
        g.nhan()
        g.gui(xdr.StellarMessage(MT.GET_SCP_STATE, get_scp_ledger_seq=xdr.Uint32(0)), hong_mac=True)
        thu["mac_hong"] = phan_ung(g)
        g.dong()
        # 4. Chứng chỉ ký với mã mạng khác (mạng thử); 5. chứng chỉ đúng, Hello ghi mạng khác.
        mang_thu = hashlib.sha256(b"Test SDF Network ; September 2015").digest()
        g = NutGia(peer)
        g.hello(network_id=mang_thu, cert_network_id=mang_thu)
        thu["chung_chi_sai_mang"] = phan_ung(g)
        g.dong()
        g = NutGia(peer)
        g.hello(network_id=mang_thu)
        thu["hello_sai_mang"] = phan_ung(g)
        g.dong()
        # 6. AUTH với cờ 100 thay vì 200.
        g = NutGia(peer)
        g.hello()
        g.nhan_hello()
        g.gui(xdr.StellarMessage(MT.AUTH, auth=xdr.Auth(100)))
        thu["co_auth_sai"] = phan_ung(g)
        g.dong()
        kq["phep_thu"] = {k: {"nhan": v[0], "ket_thuc": v[1]} for k, v in thu.items()}

        KET_QUA.mkdir(parents=True, exist_ok=True)
        (KET_QUA / "bat-tay.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
        print(json.dumps(kq, indent=1, ensure_ascii=False))
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d])


if __name__ == "__main__":
    main()
