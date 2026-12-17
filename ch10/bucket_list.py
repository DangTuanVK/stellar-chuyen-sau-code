#!/usr/bin/env python3
"""Chương 10: hình học của Bucket List và một Bucket List thu nhỏ.

  python3 bucket_list.py        # in các bảng và ghi ket-qua/bucket-list.txt

Phần 1 chép các công thức của src/bucket/BucketListBase.cpp (levelSize, levelHalf,
levelShouldSpill, bucketUpdatePeriod, sizeOfCurr, sizeOfSnap).
Phần 2, lớp BucketListNho, chạy đúng trình tự snap/commit/prepare của addBatchInternal trên
các mục chỉ có loại (INIT, LIVE, DEAD) và số sổ cái ghi, với bảng hợp nhất của CAP-20
(LiveBucket::mergeCasesWithEqualKeys). kho_lich_su.py đối chiếu lớp này với tệp bucket thật.
"""

from functools import lru_cache
from pathlib import Path

N = 11  # kNumLevels
INIT, LIVE, DEAD = "INIT", "LIVE", "DEAD"


# ---------------------------------------------------------------- 1. hình học
def lam_tron(v, m):
    return v & ~(m - 1)


def co_tang(i):  # levelSize
    return 1 << (2 * (i + 1))


def nua_tang(i):  # levelHalf
    return co_tang(i) >> 1


def tran(l, i):  # levelShouldSpill
    if i == N - 1:
        return False
    return l == lam_tron(l, nua_tang(i)) or l == lam_tron(l, co_tang(i))


def chu_ky(i, curr=True):  # bucketUpdatePeriod
    if not curr:
        return chu_ky(i + 1)
    return 1 if i == 0 else 1 << (2 * i - 1)


@lru_cache(None)
def co_curr(l, i):  # sizeOfCurr
    if i == 0:
        return 1 if l == 1 else 1 + l % 2
    s, h = co_tang(i), nua_tang(i)
    if i != N - 1 and lam_tron(l, h) != 0:
        d = 1 << (2 * i - 1)
        if lam_tron(l, h) == l or lam_tron(l, s) == l:
            return d
        ps, ph = co_tang(i - 1), nua_tang(i - 1)
        truoc = max(lam_tron(l - 1, ph), lam_tron(l - 1, ps), lam_tron(l - 1, h), lam_tron(l - 1, s))
        if lam_tron(l, ph) == l or lam_tron(l, ps) == l:
            return co_curr(truoc, i) + d
        return co_curr(truoc, i)
    return l - sum(co_curr(l, k) + co_snap(l, k) for k in range(i))


@lru_cache(None)
def co_snap(l, i):  # sizeOfSnap
    if i == N - 1:
        return 0
    if lam_tron(l, co_tang(i)) != 0:
        return nua_tang(i)
    return l - sum(co_curr(l, k) + co_snap(l, k) for k in range(i)) - co_curr(l, i)


def vi_tri(e, l):
    """Bucket chứa các thay đổi của sổ cái e, khi sổ cái hiện tại là l."""
    tren = l
    for i in range(N):
        for ten, co in (("curr", co_curr(l, i)), ("snap", co_snap(l, i))):
            if tren - co < e <= tren:
                return i, ten
            tren -= co
    return None


# ---------------------------------------------------------------- 2. Bucket List thu nhỏ
def hop_nhat(cu, moi, giu_bia_mo=True):
    """Hợp nhất hai bucket {khóa: (loại, sổ cái ghi)}; bảng của CAP-20."""
    ra = dict(cu)
    for k, (t, l) in moi.items():
        if k not in cu:
            ra[k] = (t, l)
            continue
        tc = cu[k][0]
        if t == INIT:
            if tc != DEAD:
                raise ValueError("Malformed bucket: old non-DEAD + new INIT.")
            ra[k] = (LIVE, l)
        elif tc == INIT:
            if t == LIVE:
                ra[k] = (INIT, l)
            else:
                del ra[k]
        else:
            ra[k] = (t, l)
    if not giu_bia_mo:
        ra = {k: v for k, v in ra.items() if v[0] != DEAD}
    return ra


def gop_voi_rong(l, i):  # shouldMergeWithEmptyCurr
    if i == 0:
        return False
    bat_dau = lam_tron(l, nua_tang(i - 1))
    return tran(bat_dau + nua_tang(i - 1), i)


class BucketListNho:
    def __init__(self):
        self.curr = [{} for _ in range(N)]
        self.snap = [{} for _ in range(N)]
        self.next = [None] * N

    def _commit(self, i):
        if self.next[i] is not None:
            self.curr[i], self.next[i] = self.next[i], None

    def _prepare(self, l, i, snap):
        curr = {} if gop_voi_rong(l, i) else self.curr[i]
        self.next[i] = hop_nhat(curr, snap, giu_bia_mo=i < N - 1)

    def them_lo(self, l, lo):
        """lo: {khóa: loại} — thay đổi ròng của sổ cái l (addBatchInternal)."""
        for i in range(N - 1, 0, -1):
            if tran(l, i - 1):
                self.snap[i - 1], self.curr[i - 1] = self.curr[i - 1], {}
                self._commit(i)
                self._prepare(l, i, self.snap[i - 1])
        self._prepare(l, 0, {k: (t, l) for k, t in lo.items()})
        self._commit(0)

    def tim(self, k):
        """Mọi nơi có khóa k, từ mới tới cũ: (tầng, curr|snap, loại, sổ cái ghi)."""
        return [(i, ten) + b[i][k] for i in range(N)
                for ten, b in (("curr", self.curr), ("snap", self.snap)) if k in b[i]]


# ---------------------------------------------------------------- bảng
def main():
    ra = []

    def p(*x):
        s = " ".join(str(v) for v in x)
        print(s)
        ra.append(s)

    p("== Bảng 11 tầng: tầng, levelSize, levelHalf, chu kỳ đổi curr, chu kỳ đổi snap, tuổi tối đa (5 s/sổ cái)")
    for i in range(N):
        p(i, co_tang(i), nua_tang(i), chu_ky(i), chu_ky(i, False) if i < N - 1 else "-",
          "%.2f giờ" % (co_tang(i) * 5 / 3600))
    L = 0x11F9AB
    p("== Ví dụ trong chú thích BucketListBase.h, sổ cái 0x11f9ab =", L)
    p(" ".join("%#x/%#x" % (co_curr(L, i), co_snap(L, i)) for i in range(N)))
    p("== Mục ghi ở sổ cái 1000, không sửa nữa")
    truoc = None
    for l in range(1000, 140000):
        w = vi_tri(1000, l)
        if w != truoc:
            p(l, "tầng %d %s" % w)
            truoc = w
    p("== Một khóa: tạo ở 3, sửa ở 5, xóa ở 9, tạo lại ở 12 (bài tập)")
    bl = BucketListNho()
    su_kien = {3: INIT, 5: LIVE, 9: DEAD, 12: INIT}
    for l in range(1, 41):
        bl.them_lo(l, {"k": su_kien[l]} if l in su_kien else {})
        p(l, bl.tim("k"))
    p("== Quét trục xuất: byte quét được trước khi bucket đổi, 100000 byte/sổ cái")
    for i in range(6, N):
        p(i, chu_ky(i) * 100000, chu_ky(i, False) * 100000 if i < N - 1 else "-")
    (Path(__file__).resolve().parent / "ket-qua" / "bucket-list.txt").write_text(
        "\n".join(ra) + "\n", encoding="utf8")


if __name__ == "__main__":
    import sys
    sys.setrecursionlimit(100000)
    main()
