#!/usr/bin/env python3
"""Chương 9: các ví dụ tính tay, theo đúng quy tắc của stellar-core v30.

  python3 vi_du.py            # in kết quả và ghi ket-qua/vi-du.txt

VD-A  "lệnh tuần tự" của pha Soroban song song (TxSetPhaseFrame::checkValidSoroban):
      tổng theo giai đoạn của max theo cụm của tổng lệnh trong cụm.
VD-B  tham số chia của bộ dựng tập song song (ParallelPartitionConfig).
VD-C  thứ tự áp dụng: so sánh băm giao dịch sau khi XOR từng byte với băm tập giao dịch
      (lessThanXored, util/types.cpp), so với thứ tự băm thuần dùng khi kiểm cấu trúc XDR.
VD-D  thời điểm đóng: ConsensusTime (mili giây) và ApplyTime (giây), ConsensusTime::next
      trước và từ giao thức 30 (CAP-88).
Số liệu trong các ví dụ là số minh họa, không phải tham số mạng thật.
"""

from pathlib import Path

RA = []


def in_(*dong):
    s = " ".join(str(x) for x in dong)
    print(s)
    RA.append(s)


# ---------------------------------------------------------------- VD-A
def lenh_tuan_tu(giai_doan):
    """giai_doan: danh sách giai đoạn; mỗi giai đoạn là danh sách cụm; mỗi cụm là
    danh sách số lệnh của từng giao dịch."""
    return sum(max(sum(cum) for cum in gd) for gd in giai_doan)


def vd_a():
    in_("== VD-A: lệnh tuần tự (triệu lệnh)")
    pha = [[[30, 20], [50], [10, 10]], [[60], [15, 25]]]
    for i, gd in enumerate(pha, 1):
        in_("giai đoạn %d: cụm %s -> tổng theo cụm %s -> max %d" % (
            i, gd, [sum(c) for c in gd], max(sum(c) for c in gd)))
    tt = lenh_tuan_tu(pha)
    tho = sum(sum(sum(c) for c in gd) for gd in pha)
    in_("lệnh tuần tự =", tt, "; tổng thô =", tho)
    for gioi_han in (100, 110):
        in_("ledgerMaxInstructions = %d triệu -> %s" % (
            gioi_han, "hợp lệ" if tt <= gioi_han else "bị từ chối"))
    # Xếp lại: dời cụm {60} sang giai đoạn 1 thì giai đoạn 1 có 4 cụm.
    pha2 = [[[30, 20], [50], [10, 10], [60]], [[15, 25]]]
    in_("xếp lại %s -> lệnh tuần tự %d, số cụm giai đoạn 1 = %d" % (
        pha2, lenh_tuan_tu(pha2), len(pha2[0])))


# ---------------------------------------------------------------- VD-B
def vd_b():
    in_("== VD-B: ParallelPartitionConfig, L = 100 000 000, C = 8")
    L, C = 100_000_000, 8
    for s in range(1, 5):
        moi_cum = L // s
        in_("S = %d: lệnh/cụm = %d; lệnh/giai đoạn = %d" % (s, moi_cum, moi_cum * C))


# ---------------------------------------------------------------- VD-C
def less_than_xored(l, r, x):
    """Bản Python của lessThanXored (util/types.cpp:93-103)."""
    v1 = bytes(a ^ b for a, b in zip(x, l))
    v2 = bytes(a ^ b for a, b in zip(x, r))
    return v1 < v2


def thu_tu_xor(bam_gd, bam_tap):
    import functools
    def cmp(a, b):
        if less_than_xored(bam_gd[a], bam_gd[b], bam_tap):
            return -1
        if less_than_xored(bam_gd[b], bam_gd[a], bam_tap):
            return 1
        return 0
    return sorted(bam_gd, key=functools.cmp_to_key(cmp))


def vd_c():
    in_("== VD-C: thứ tự áp dụng XOR (băm 1 byte)")
    tap = bytes([0x6B])
    gd = {"A": bytes([0x3C]), "B": bytes([0xA1]), "C": bytes([0x5F]), "D": bytes([0x90])}
    for k, v in gd.items():
        in_("%s: băm %02x, XOR %02x -> %02x" % (k, v[0], tap[0], v[0] ^ tap[0]))
    in_("thứ tự XOR:", ", ".join(thu_tu_xor(gd, tap)))
    in_("thứ tự băm thuần:", ", ".join(sorted(gd, key=lambda k: gd[k])))


# ---------------------------------------------------------------- VD-D
MS_CLOSE_TIME_PROTOCOL_VERSION = 30


def tiep(ms, giao_thuc):
    """ConsensusTime::next: +1 ms từ giao thức 30, giây kế tiếp trước đó."""
    if giao_thuc >= MS_CLOSE_TIME_PROTOCOL_VERSION:
        return ms + 1
    return (ms // 1000 + 1) * 1000


def tu_dong_ho(ms, giao_thuc):
    """ConsensusTime::fromSystemTime: làm tròn xuống giây trước giao thức 30."""
    return ms if giao_thuc >= MS_CLOSE_TIME_PROTOCOL_VERSION else ms // 1000 * 1000


def de_xuat(lcl_ms, dong_ho_ms, giao_thuc):
    """Phần chọn thời điểm đóng của HerderImpl::triggerNextLedger."""
    ct = tu_dong_ho(dong_ho_ms, giao_thuc)
    if ct <= lcl_ms:
        ct = tiep(lcl_ms, giao_thuc)
    offset = ct // 1000 - lcl_ms // 1000  # closeTimeOffset tính bằng giây áp dụng
    return ct, offset


def vd_d():
    in_("== VD-D: thời điểm đóng (CAP-88)")
    lcl = 1_700_000_000_900
    for gt in (29, 30):
        lcl_gt = lcl if gt >= 30 else lcl // 1000 * 1000
        for dong_ho in (1_700_000_000_850, 1_700_000_001_250):
            ct, off = de_xuat(lcl_gt, dong_ho, gt)
            in_("giao thức %d: LCL %d ms, đồng hồ %d ms -> closeTimeMs %d, closeTime %d s, "
                "closeTimeOffset %d s" % (gt, lcl_gt, dong_ho, ct, ct // 1000, off))
    # Ba sổ cái liên tiếp của hình hai đồng hồ.
    ba = [1_700_000_000_200, 1_700_000_000_800, 1_700_000_001_300]
    in_("ba sổ cái:", ["%d ms -> %d s" % (x, x // 1000) for x in ba])


def main():
    vd_a(); vd_b(); vd_c(); vd_d()
    ra = Path(__file__).resolve().parent / "ket-qua" / "vi-du.txt"
    ra.parent.mkdir(exist_ok=True)
    ra.write_text("\n".join(RA) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
