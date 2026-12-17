#!/usr/bin/env python3
"""Chương 12: phí tài nguyên và phí thuê của Soroban, cài lại bằng số nguyên Python theo
soroban-env-host/src/fees.rs và stellar-core getNumDiskReadEntries.

  python phi.py                  các ví dụ tính tay của chương (tham số khởi tạo)
  python phi.py mang-thu [SO_GD] đọc tham số của mạng thử qua RPC, tính lại phí của các giao
                                 dịch Soroban thật gần nhất và so với siêu dữ liệu của mạng
Kết quả: ket-qua/phi.json, ket-qua/phi-mang-thu.json. Chế độ mang-thu chỉ đọc, không gửi giao dịch.
"""
import datetime
import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

KQ = Path(__file__).resolve().parent / "ket-qua"
RPC = "https://soroban-testnet.stellar.org"


def tran(a, b):
    """Chia làm tròn lên."""
    return -(-a // b)


@dataclass(frozen=True)
class ThamSo:
    """Mặc định: giá trị khởi tạo trong ledger/NetworkConfig.h, sau nâng cấp giao thức 23."""
    lenh_10k: int = 100
    doc_muc: int = 5_000
    ghi_muc: int = 20_000
    doc_1kb: int = 1_000
    ghi_1kb: int = 3_500
    lich_su_1kb: int = 100
    su_kien_1kb: int = 200
    bang_thong_1kb: int = 2_000
    dich_trang_thai: int = 3_000_000_000
    thue_thap: int = -17_000
    thue_cao: int = 10_000
    he_so_tang: int = 1
    mau_ben_vung: int = 1_215
    mau_tam_thoi: int = 2_430


@dataclass(frozen=True)
class TaiNguyen:
    lenh: int
    doc_muc: int
    ghi_muc: int
    doc_byte: int
    ghi_byte: int
    giao_dich_byte: int


def phi_khong_hoan(r, t):
    """compute_transaction_resource_fee: bảy thành phần không hoàn."""
    return {
        "lenh": tran(r.lenh * t.lenh_10k, 10_000),
        "doc_muc": r.doc_muc * t.doc_muc,
        "ghi_muc": r.ghi_muc * t.ghi_muc,
        "doc_byte": tran(r.doc_byte * t.doc_1kb, 1024),
        "ghi_byte": tran(r.ghi_byte * t.ghi_1kb, 1024),
        "lich_su": tran((r.giao_dich_byte + 300) * t.lich_su_1kb, 1024),
        "bang_thong": tran(r.giao_dich_byte * t.bang_thong_1kb, 1024),
    }


def phi_su_kien(byte, t):
    return tran(byte * t.su_kien_1kb, 1024)


def phi_thue_1kb(trang_thai, t):
    """compute_rent_write_fee_per_1kb."""
    doc = t.thue_cao - t.thue_thap
    if trang_thai < t.dich_trang_thai:
        p = tran(doc * trang_thai, t.dich_trang_thai) + t.thue_thap
    else:
        p = t.thue_cao + tran(doc * (trang_thai - t.dich_trang_thai) * t.he_so_tang, t.dich_trang_thai)
    return max(p, 1000)


@dataclass(frozen=True)
class ThayDoi:
    """LedgerEntryRentChange: kích thước tính thuê và sổ cái cuối còn sống, trước và sau."""
    ben_vung: bool
    la_ma: bool
    cu_byte: int
    moi_byte: int
    cu_song: int
    moi_song: int


def thue(ben_vung, byte, so_cai, t, p1kb):
    return tran(byte * p1kb * so_cai, 1024 * (t.mau_ben_vung if ben_vung else t.mau_tam_thoi))


def phi_mot_muc(d, t, p1kb, seq):
    """rent_fee_per_entry_change."""
    moi = d.cu_byte == 0 and d.cu_song == 0
    phi = 0
    them = d.moi_song - (seq - 1 if moi else d.cu_song)
    if them >= 0:
        phi += thue(d.ben_vung, d.moi_byte, them, t, p1kb)
    if not moi and d.cu_song >= seq and d.moi_byte >= d.cu_byte:
        phi += thue(d.ben_vung, d.moi_byte - d.cu_byte, d.cu_song - seq + 1, t, p1kb)
    return tran(phi, 3) if d.la_ma else phi


def phi_thue(ds, t, p1kb, seq):
    """compute_rent_fee: tiền thuê từng mục, cộng phí ghi các mục TTL đã đổi."""
    n = sum(d.cu_song < d.moi_song for d in ds)
    return sum(phi_mot_muc(d, t, p1kb, seq) for d in ds) + n * t.ghi_muc + tran(48 * n * t.ghi_1kb, 1024)


def vi_du():
    t, kq = ThamSo(), {}
    r = TaiNguyen(1_000_000, 2, 1, 2_048, 512, 600)
    p = phi_khong_hoan(r, t)
    kq["giao_dich"] = {"thanh_phan": p, "khong_hoan": sum(p.values()), "su_kien_200_byte": phi_su_kien(200, t)}
    kq["thue_1kb"] = {str(g): phi_thue_1kb(int(g * 10**9), t) for g in (0, 1, 2, 2.5, 3, 4.5)}
    kq["thue_1kb_he_so_5000"] = {str(g): phi_thue_1kb(int(g * 10**9), replace(t, he_so_tang=5000)) for g in (3, 3.1)}
    g = phi_thue_1kb(2_500_000_000, t)
    s = 1000
    moi = lambda bv, ma: ThayDoi(bv, ma, 0, 100, 0, s + 4095)  # noqa: E731
    kq["muc_100_byte_4096_so_cai"] = {
        "ben_vung": phi_mot_muc(moi(True, False), t, g, s), "tam_thoi": phi_mot_muc(moi(False, False), t, g, s),
        "ma": phi_mot_muc(moi(True, True), t, g, s), "ghi_ttl": t.ghi_muc + tran(48 * t.ghi_1kb, 1024),
        "tong_ben_vung": phi_thue([moi(True, False)], t, g, s)}
    # Mục 100 byte còn 1.000 sổ cái: kéo tới 5.000; lớn lên 300 byte không gia hạn; cả hai.
    co = lambda mb, ms: ThayDoi(True, False, 100, mb, s + 1000, ms)  # noqa: E731
    kq["muc_co_san"] = {"gia_han": phi_mot_muc(co(100, s + 5000), t, g, s),
                        "lon_len": phi_mot_muc(co(300, s + 1000), t, g, s),
                        "ca_hai": phi_mot_muc(co(300, s + 5000), t, g, s),
                        "nho_di": phi_mot_muc(co(50, s + 1000), t, g, s)}
    # Hai giao dịch cùng kéo một mục tạm thời 172 byte, còn TTL 10: A tới 50, B tới 150.
    gh = lambda a, b: phi_thue([ThayDoi(False, False, 172, 172, s + a, s + b)], t, g, s)  # noqa: E731
    kq["giao_hoan"] = {"A_truoc": [gh(10, 50), gh(50, 150)], "B_truoc": [0, gh(10, 150)]}
    return kq


# ---------------------------------------------------------------- mạng thử

def tu_cau_hinh(doc):
    """Dựng (ThamSo, {các giới hạn}, phí thuê 1 KB) từ doc(id) -> ConfigSettingEntry."""
    from stellar_sdk import xdr
    C = xdr.ConfigSettingID
    tt, tn = doc(C.CONFIG_SETTING_CONTRACT_COMPUTE_V0).contract_compute, \
        doc(C.CONFIG_SETTING_CONTRACT_LEDGER_COST_V0).contract_ledger_cost
    ext = doc(C.CONFIG_SETTING_CONTRACT_LEDGER_COST_EXT_V0).contract_ledger_cost_ext
    ls = doc(C.CONFIG_SETTING_CONTRACT_HISTORICAL_DATA_V0).contract_historical_data
    sk = doc(C.CONFIG_SETTING_CONTRACT_EVENTS_V0).contract_events
    bt = doc(C.CONFIG_SETTING_CONTRACT_BANDWIDTH_V0).contract_bandwidth
    sa = doc(C.CONFIG_SETTING_STATE_ARCHIVAL).state_archival_settings
    lan = doc(C.CONFIG_SETTING_CONTRACT_EXECUTION_LANES).contract_execution_lanes
    pr = doc(C.CONFIG_SETTING_CONTRACT_PARALLEL_COMPUTE_V0).contract_parallel_compute
    cs = [x.uint64 for x in doc(C.CONFIG_SETTING_LIVE_SOROBAN_STATE_SIZE_WINDOW).live_soroban_state_size_window]
    t = ThamSo(tt.fee_rate_per_instructions_increment.int64, tn.fee_disk_read_ledger_entry.int64,
               tn.fee_write_ledger_entry.int64, tn.fee_disk_read1_kb.int64, ext.fee_write1_kb.int64,
               ls.fee_historical1_kb.int64, sk.fee_contract_events1_kb.int64, bt.fee_tx_size1_kb.int64,
               tn.soroban_state_target_size_bytes.int64, tn.rent_fee1_kb_soroban_state_size_low.int64,
               tn.rent_fee1_kb_soroban_state_size_high.int64, tn.soroban_state_rent_fee_growth_factor.uint32,
               sa.persistent_rent_rate_denominator.int64, sa.temp_rent_rate_denominator.int64)
    tb = sum(cs) // len(cs)
    gh = {"txMaxInstructions": tt.tx_max_instructions.int64, "ledgerMaxInstructions": tt.ledger_max_instructions.int64,
          "txMemoryLimit": tt.tx_memory_limit.uint32, "txMaxDiskReadEntries": tn.tx_max_disk_read_entries.uint32,
          "txMaxWriteLedgerEntries": tn.tx_max_write_ledger_entries.uint32,
          "txMaxDiskReadBytes": tn.tx_max_disk_read_bytes.uint32, "txMaxWriteBytes": tn.tx_max_write_bytes.uint32,
          "txMaxFootprintEntries": ext.tx_max_footprint_entries.uint32, "txMaxSizeBytes": bt.tx_max_size_bytes.uint32,
          "ledgerMaxTxCount": lan.ledger_max_tx_count.uint32,
          "ledgerMaxDependentTxClusters": pr.ledger_max_dependent_tx_clusters.uint32,
          "maxEntryTTL": sa.max_entry_ttl.uint32, "minTemporaryTTL": sa.min_temporary_ttl.uint32,
          "minPersistentTTL": sa.min_persistent_ttl.uint32, "trang_thai_soroban_byte": tb}
    return t, gh, phi_thue_1kb(tb, t)


def khoa_cau_hinh(i):
    from stellar_sdk import xdr
    return xdr.LedgerKey(xdr.LedgerEntryType.CONFIG_SETTING, config_setting=xdr.LedgerKeyConfigSetting(i))


def so_muc_doc_dia(sd, khoi_phuc=False):
    """getNumDiskReadEntries: mục cổ điển trong vết, cộng mục được đánh dấu đã lưu trữ."""
    from stellar_sdk import xdr
    f = sd.resources.footprint
    if khoi_phuc:
        return len(f.read_write)
    E = xdr.LedgerEntryType
    n = sum(k.type not in (E.CONTRACT_DATA, E.CONTRACT_CODE) for k in f.read_only + f.read_write)
    return n + (len(sd.ext.resource_ext.archived_soroban_entries) if sd.ext.v == 1 else 0)


def tai_nguyen_gd(env):
    """TaiNguyen của một TransactionEnvelope (XDR, dạng v1) có SorobanTransactionData."""
    from stellar_sdk import xdr
    tx = env.v1.tx
    sd = tx.ext.soroban_data
    kp = tx.operations[0].body.type == xdr.OperationType.RESTORE_FOOTPRINT
    r = sd.resources
    return TaiNguyen(r.instructions.uint32, so_muc_doc_dia(sd, kp), len(r.footprint.read_write),
                     r.disk_read_bytes.uint32, r.write_bytes.uint32, len(env.to_xdr_bytes()))


def mang_thu(can):
    import urllib.request

    from stellar_sdk import xdr

    def goi(pt, ts=None):
        d = json.dumps({"jsonrpc": "2.0", "id": 1, "method": pt, **({"params": ts} if ts else {})}).encode()
        y = urllib.request.Request(RPC, d, {"Content-Type": "application/json", "User-Agent": "python"})
        r = json.load(urllib.request.urlopen(y, timeout=60))
        if "error" in r:
            raise RuntimeError(r["error"])
        return r["result"]

    ma = [i for i in xdr.ConfigSettingID if i.value <= 15 and i.value not in (6, 7, 13)]
    r, bang = None, {}
    for j in range(0, len(ma), 5):
        r = goi("getLedgerEntries", {"keys": [khoa_cau_hinh(i).to_xdr() for i in ma[j:j + 5]]})
        for e in r["entries"]:
            c = xdr.LedgerEntryData.from_xdr(e["xdr"]).config_setting
            bang[c.config_setting_id] = c
    t, gh, p1kb = tu_cau_hinh(bang.__getitem__)
    seq = r["latestLedger"]
    ds, tro, quet = [], None, 0
    bat_dau = max(seq - 600, goi("getHealth")["oldestLedger"])
    while len(ds) < can and quet < 60:
        quet += 1
        ts = {"pagination": {"limit": 200, **({"cursor": tro} if tro else {})}}
        if not tro:
            ts["startLedger"] = bat_dau
        r = goi("getTransactions", ts)
        if not r["transactions"]:
            break
        tro = r["cursor"]
        for g in r["transactions"]:
            env = xdr.TransactionEnvelope.from_xdr(g["envelopeXdr"])
            boc = env.type == xdr.EnvelopeType.ENVELOPE_TYPE_TX_FEE_BUMP
            if boc:
                env = xdr.TransactionEnvelope(xdr.EnvelopeType.ENVELOPE_TYPE_TX, v1=env.fee_bump.tx.inner_tx.v1)
            if env.type != xdr.EnvelopeType.ENVELOPE_TYPE_TX or env.v1.tx.ext.v != 1:
                continue
            m = xdr.TransactionMeta.from_xdr(g["resultMetaXdr"])
            sm = {3: m.v3, 4: m.v4}[m.v].soroban_meta
            if sm is None or sm.ext.v != 1:
                continue
            p = phi_khong_hoan(tai_nguyen_gd(env), t)
            x = sm.ext.v1
            ds.append({"hash": g["txHash"], "so_cai": g["ledger"], "trang_thai": g["status"],
                       "thao_tac": env.v1.tx.operations[0].body.type.name, "boc_phi": boc,
                       "khai": env.v1.tx.ext.soroban_data.resource_fee.int64, "thanh_phan": p,
                       "tinh_lai": sum(p.values()),
                       "mang_thu_khong_hoan": x.total_non_refundable_resource_fee_charged.int64,
                       "mang_thu_hoan_duoc": x.total_refundable_resource_fee_charged.int64,
                       "trong_do_thue": x.rent_fee_charged.int64})
            if len(ds) >= can:
                break
    khop = sum(d["tinh_lai"] == d["mang_thu_khong_hoan"] for d in ds)
    tc = [d for d in ds if d["trang_thai"] == "SUCCESS"]
    tong = {k: sum(d["thanh_phan"][k] for d in tc) for k in tc[0]["thanh_phan"]} if tc else {}
    return {"ngay": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "mang": "testnet",
            "so_cai_doc_tham_so": seq, "tham_so": t.__dict__, "gioi_han": gh, "phi_thue_1kb": p1kb,
            "so_giao_dich": len(ds), "so_cai_dau": ds[0]["so_cai"] if ds else None,
            "so_cai_cuoi": ds[-1]["so_cai"] if ds else None, "khop_khong_hoan": khop,
            "thanh_cong": len(tc), "tong_thanh_phan_thanh_cong": tong,
            "tong_thue": sum(d["trong_do_thue"] for d in tc), "tong_khai": sum(d["khai"] for d in tc),
            "tong_hoan_duoc_da_thu": sum(d["mang_thu_hoan_duoc"] for d in tc), "giao_dich": ds}


def ghi_gon(kq):
    """Phần tổng hợp thụt lề; mỗi giao dịch một dòng."""
    dau = json.dumps({k: v for k, v in kq.items() if k != "giao_dich"}, indent=1, ensure_ascii=False)[:-2]
    gd = ",\n  ".join(json.dumps(d, separators=(",", ":")) for d in kq["giao_dich"])
    (KQ / "phi-mang-thu.json").write_text(dau + ',\n "giao_dich": [\n  ' + gd + "\n ]\n}\n", encoding="utf8")


if __name__ == "__main__":
    KQ.mkdir(exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] == "mang-thu":
        kq = mang_thu(int(sys.argv[2]) if len(sys.argv) > 2 else 300)
        ghi_gon(kq)
        print(json.dumps({k: v for k, v in kq.items() if k != "giao_dich"}, indent=1, ensure_ascii=False))
    else:
        kq = vi_du()
        (KQ / "phi.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
        print(json.dumps(kq, indent=1, ensure_ascii=False))
