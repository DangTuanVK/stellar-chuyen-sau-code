#!/usr/bin/env python3
"""Chương 9: đóng một sổ cái có cả pha cổ điển và pha Soroban, đọc LedgerCloseMeta.

  STELLAR_CORE=/đường/dẫn/stellar-core python dong_so_cai.py [THU_MUC_TAM] [--http 12400]

Nút độc lập đóng sổ cái thủ công (Chương 3). Các bước:
  1. sổ cái "tạo": gốc tạo bốn tài khoản Alice, Bob, Carol, AnchorVN;
  2. sổ cái "chính": bốn thanh toán vòng (Alice -> Bob -> Carol -> AnchorVN -> Alice) cùng
     một giao dịch Soroban (gốc tải hợp đồng code/hopdong chao.wasm) được gửi vào hàng đợi,
     sau đó đóng MỘT sổ cái;
  3. sổ cái "rỗng": đóng thêm các sổ cái không có giao dịch tới sổ cái --toi (mặc định 51)
     để thấy skipList[0] được ghi ở sổ cái 50.
Từ luồng siêu dữ liệu (meta.xdr) đọc: tiêu đề sổ cái, cấu trúc tập giao dịch tổng quát,
thứ tự áp dụng (so với thứ tự XOR tự tính), thay đổi trừ phí, tăng số thứ tự, hoàn phí
Soroban; từ nhật ký nút đọc thời điểm các dòng "Got consensus", "applying ledger",
"Ledger close complete". Kết quả: ket-qua/dong-so-cai.json.
Cần chao.wasm: chạy `stellar contract build` trong code/hopdong (xem hopdong/README.md).
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang"), str(GOC / "ch09")]

from stellar_sdk import (Account, Asset, CreateAccount, Payment,  # noqa: E402
                         SorobanDataBuilder, TransactionBuilder, xdr)

import meta  # noqa: E402
import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402
from vi_du import less_than_xored  # noqa: E402

KET_QUA = GOC / "ch09" / "ket-qua"
WASM = GOC / "hopdong" / "target" / "wasm32v1-none" / "release" / "chao.wasm"


def tx_soroban(m, nguon, wasm):
    """Giao dịch tải mã hợp đồng; tài nguyên khai dư, phí tài nguyên khai dư để thấy hoàn phí."""
    seq, _ = nut.seq_tai_khoan(m.q, nguon.public_key)
    khoa = xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_CODE,
                         contract_code=xdr.LedgerKeyContractCode(
                             hash=xdr.Hash(hashlib.sha256(wasm).digest())))
    sd = (SorobanDataBuilder()
          .set_resources(instructions=2_000_000, disk_read_bytes=0, write_bytes=3_000)
          .set_read_write([khoa])
          .set_resource_fee(5_000_000)
          .build())
    b = TransactionBuilder(Account(nguon.public_key, seq), nut.PASSPHRASE, base_fee=100)
    b.append_upload_contract_wasm_op(wasm)
    b.set_soroban_data(sd)
    b.add_time_bounds(0, 0)
    tx = b.build()
    tx.sign(nguon)
    return tx


def gui_khong_dong(m, ten, env):
    g = nut.http(m.h, "tx", {"blob": env.to_xdr()})
    print(ten, g.get("status"), g.get("error", "")[:60])
    return {"ten": ten, "hash": env.hash_hex(), "trang_thai": g.get("status")}


def tom_tat_header(h):
    sv = h.scp_value
    ms = None
    if sv.ext.v == xdr.StellarValueType.STELLAR_VALUE_SIGNED_MS:
        ms = sv.ext.signed_ms_value.close_time_ms.time_point_ms.uint64
    return {
        "ledgerSeq": h.ledger_seq.uint32,
        "ledgerVersion": h.ledger_version.uint32,
        "previousLedgerHash": h.previous_ledger_hash.hash.hex(),
        "txSetHash": sv.tx_set_hash.hash.hex(),
        "closeTime": sv.close_time.time_point.uint64,
        "loai_gia_tri": sv.ext.v.name,
        "closeTimeMs": ms,
        "so_nang_cap": len(sv.upgrades),
        "txSetResultHash": h.tx_set_result_hash.hash.hex(),
        "bucketListHash": h.bucket_list_hash.hash.hex(),
        "feePool": h.fee_pool.int64,
        "totalCoins": h.total_coins.int64,
        "baseFee": h.base_fee.uint32,
        "skipList": [s.hash.hex() for s in h.skip_list],
    }


BAM_PHONG_BI = {}  # mã băm giao dịch -> getFullHash (SHA-256 của cả phong bì, kể cả chữ ký)


def bam_env(env):
    """Mã băm giao dịch của một TransactionEnvelope XDR; ghi kèm băm phong bì vào BAM_PHONG_BI."""
    from stellar_sdk import TransactionEnvelope
    h = TransactionEnvelope.from_xdr_object(env, nut.PASSPHRASE).hash_hex()
    BAM_PHONG_BI[h] = hashlib.sha256(env.to_xdr_bytes()).hexdigest()
    return h


def cau_truc_tap(ts):
    """Tóm tắt GeneralizedTransactionSet v1: các pha, thành phần, giai đoạn, cụm."""
    v1 = ts.v1_tx_set
    out = {"previousLedgerHash": v1.previous_ledger_hash.hash.hex(), "pha": []}
    for i, ph in enumerate(v1.phases):
        if ph.v == 0:
            comps = []
            for c in ph.v0_components:
                d = c.txs_maybe_discounted_fee
                comps.append({"baseFee": d.base_fee.int64 if d.base_fee else None,
                              "giao_dich": [bam_env(e) for e in d.txs]})
            out["pha"].append({"pha": i, "v": 0, "thanh_phan": comps})
        else:
            p = ph.parallel_txs_component
            out["pha"].append({"pha": i, "v": 1,
                               "baseFee": p.base_fee.int64 if p.base_fee else None,
                               "giai_doan": [[[bam_env(e) for e in cum.dependent_tx_cluster]
                                              for cum in gd.parallel_tx_execution_stage]
                                             for gd in p.execution_stages]})
    return out


def thay_doi_so_du(changes):
    """Các cặp (tài khoản, số dư trước, số dư sau, seq trước, seq sau) trong một LedgerEntryChanges."""
    truoc, kq = {}, []
    for c in changes.ledger_entry_changes:
        t = c.type
        e = c.state if t == xdr.LedgerEntryChangeType.LEDGER_ENTRY_STATE else (
            c.updated if t == xdr.LedgerEntryChangeType.LEDGER_ENTRY_UPDATED else None)
        if e is None or e.data.type != xdr.LedgerEntryType.ACCOUNT:
            continue
        a = e.data.account
        k = a.account_id.account_id.ed25519.uint256.hex()[:8]
        v = (a.balance.int64, a.seq_num.sequence_number.int64)
        if t == xdr.LedgerEntryChangeType.LEDGER_ENTRY_STATE:
            truoc[k] = v
        else:
            b = truoc.get(k, (None, None))
            kq.append({"tk": k, "so_du_truoc": b[0], "so_du_sau": v[0],
                       "seq_truoc": b[1], "seq_sau": v[1]})
    return kq


def giao_dich_meta(trm):
    """Một TransactionResultMetaV1 (meta v2) hoặc TransactionResultMeta."""
    h = trm.result.transaction_hash.hash.hex()
    kq = trm.result.result
    tm = trm.tx_apply_processing
    d = {"hash": h, "ma": kq.result.code.name, "feeCharged": kq.fee_charged.int64,
         "tru_phi": thay_doi_so_du(trm.fee_processing),
         "meta_v": tm.v}
    v = {3: tm.v3, 4: getattr(tm, "v4", None)}.get(tm.v)
    if v is not None:
        d["truoc_giao_dich"] = thay_doi_so_du(v.tx_changes_before)
        d["sau_giao_dich"] = thay_doi_so_du(v.tx_changes_after)
        if tm.v == 4:
            # Sự kiện phí: giai đoạn (trước mọi giao dịch / sau giao dịch / sau mọi giao dịch).
            d["su_kien"] = [e.stage.name for e in v.events]
    ptf = getattr(trm, "post_tx_apply_fee_processing", None)
    if ptf is not None:
        d["hoan_phi"] = thay_doi_so_du(ptf)
    return d


def thoi_gian_nhat_ky(thu_muc, so_cai):
    """Dấu thời gian của ba dòng nhật ký cho sổ cái so_cai (giờ thật)."""
    mau_ = {"Got consensus": r"Got consensus: \[seq=%d," % so_cai,
            "applying ledger": r"applying ledger %d " % so_cai,
            "Ledger close complete": r"Ledger close complete: %d\b" % so_cai}
    kq = {}
    with open(Path(thu_muc) / "nut.log", encoding="utf8", errors="replace") as f:
        for dong in f:
            for ten, m in mau_.items():
                if ten not in kq and re.search(m, dong):
                    kq[ten] = dong[:23]
    return kq


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12400)
    p.add_argument("--toi", type=int, default=51)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch09-")
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", d, "--http",
                    str(a.http), "--peer", str(a.http + 20), "--manual-close"], check=True)
    m = Mang(d, a.http)
    goc = nut.khoa_root()
    nguoi = [mau.ALICE, mau.BOB, mau.CAROL, mau.ANCHORVN]
    kq = {"wasm_byte": WASM.stat().st_size}
    try:
        kq["tao"] = m.gui("tạo tài khoản", goc, [CreateAccount(k.public_key, "1000") for k in nguoi])
        # Sổ cái chính: năm giao dịch trong hàng đợi, đóng một lần.
        gui = []
        for i, k in enumerate(nguoi):
            dich = nguoi[(i + 1) % 4]
            tx = m.dung(k, [Payment(dich.public_key, Asset.native(), "1")])
            tx.sign(k)
            gui.append(gui_khong_dong(m, "thanh toán %d" % (i + 1), tx))
        tx = tx_soroban(m, goc, WASM.read_bytes())
        gui.append(gui_khong_dong(m, "tải hợp đồng", tx))
        kq["gui"] = gui
        kq["dong_chinh"] = nut.dong_tay(a.http)[0]
        kq["dong_rong"] = nut.dong_tay(a.http)[0]
        while nut.info(a.http)["ledger"]["num"] < a.toi:
            nut.dong_tay(a.http)
        for g in gui:
            g.update(meta.ket_qua(d, g["hash"]) or {})
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d])

    lcms = list(meta.doc(d))
    so_cai_chinh = max(g["so_cai"] for g in gui)
    kq["so_cai"] = []
    for lcm in lcms:
        mm = {0: lcm.v0, 1: lcm.v1, 2: lcm.v2}[lcm.v]
        h = tom_tat_header(mm.ledger_header.header)
        if h["ledgerSeq"] < so_cai_chinh - 1 or (so_cai_chinh + 1 < h["ledgerSeq"] < 49):
            continue
        r = {"meta_v": lcm.v, "header": h,
             "ledger_hash": mm.ledger_header.hash.hash.hex(),
             "so_giao_dich": len(mm.tx_processing)}
        if h["ledgerSeq"] == so_cai_chinh:
            r["tap"] = cau_truc_tap(mm.tx_set)
            r["giao_dich"] = [giao_dich_meta(t) for t in mm.tx_processing]
            r["thu_tu_meta"] = [t["hash"] for t in r["giao_dich"]]
            # Thứ tự áp dụng tự tính: từng pha theo thứ tự pha, trong pha sắp theo XOR.
            khoa = bytes.fromhex(h["txSetHash"])
            import functools
            def cmp(x, y):
                # ApplyTxSorter so sánh getFullHash (băm phong bì), không phải mã băm giao dịch.
                bx, by = bytes.fromhex(BAM_PHONG_BI[x]), bytes.fromhex(BAM_PHONG_BI[y])
                return -1 if less_than_xored(bx, by, khoa) else (1 if less_than_xored(by, bx, khoa) else 0)
            tu_tinh = []
            for ph in r["tap"]["pha"]:
                if ph["v"] == 0:
                    hs = [x for c in ph["thanh_phan"] for x in c["giao_dich"]]
                else:
                    hs = [x for gd in ph["giai_doan"] for cum in gd for x in cum]
                tu_tinh += sorted(hs, key=functools.cmp_to_key(cmp))
            r["thu_tu_xor_tu_tinh"] = tu_tinh
            r["thu_tu_bam_thuan"] = sorted(tu_tinh, key=lambda x: BAM_PHONG_BI[x])
            r["bam_phong_bi"] = {x: BAM_PHONG_BI[x] for x in tu_tinh}
            r["sha256_tap_xdr"] = hashlib.sha256(mm.tx_set.to_xdr_bytes()).hexdigest()
            r["khop_xor"] = tu_tinh == r["thu_tu_meta"]
            r["nhat_ky"] = thoi_gian_nhat_ky(d, so_cai_chinh)
        kq["so_cai"].append(r)
    KET_QUA.mkdir(exist_ok=True)
    (KET_QUA / "dong-so-cai.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False),
                                              encoding="utf8")
    print(json.dumps({k: v for k, v in kq.items() if k != "so_cai"}, indent=1,
                     ensure_ascii=False)[:3000])


if __name__ == "__main__":
    main()
