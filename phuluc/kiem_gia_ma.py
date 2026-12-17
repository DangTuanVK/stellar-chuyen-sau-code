#!/usr/bin/env python3
"""Đối chiếu giả mã của sách với các chương trình đã kiểm với stellar-core.

    python3 code/phuluc/kiem_gia_ma.py      (Python 3.8 trở lên, không cần nút)

Mỗi hàm dưới đây dịch một giả mã đúng từng dòng, không dùng lại mã của chương trình được so.
  khop      Thuật toán "Khớp hai lệnh" (Chương 5)            so với ch05/dex.py:exchange_v10
  chon      Thuật toán "Chọn giao dịch và giá cơ sở" (6)     so với ch06/qua_tai.py
  giao      Thuật toán "Kiểm giao quorum" (7)                so với ch07/qic.py và vét cạn
  khoang    Thuật toán "Tìm khoảng cam kết" (8)              so với ch08/scp_sim.py:find_interval
  hop       Thuật toán "Hợp nhất hai bucket" (10)            so với ch10/bucket_list.py:hop_nhat
Kết quả: ket-qua/kiem-gia-ma.txt."""
import itertools
import random
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
GOC = Path(__file__).resolve().parents[1]
for c in ("ch05", "ch06", "ch07", "ch08", "ch10"):
    sys.path.insert(0, str(GOC / c))
import bucket_list  # noqa: E402
import dex  # noqa: E402
import fba  # noqa: E402
import qic  # noqa: E402
import qua_tai  # noqa: E402
import scp_sim  # noqa: E402


# ---------------------------------------------------------------- Chương 5
def khop(n, d, Wg, Sn, Sg, Wn, r):
    tren = lambda a, b: -(-a // b)  # noqa: E731
    VW, VS = min(Wg * n, Sn * d), min(Sg * d, Wn * n)
    if VW > VS:
        if r == "gui":
            w, s = VS // n, min(Sg, Sn)
        elif n > d or r == "nhan":
            w = VS // n
            s = tren(w * n, d)
        else:
            s = min(Sg * d, Wn * n + n - 1) // d
            w = s * d // n
    else:
        if n > d:
            w = min(Wg * n, Sn * d + d - 1) // n
            s = w * n // d
        else:
            s = VW // d
            w = tren(s * d, n)
    lech = abs(100 * n * w - 100 * d * s)
    if w > 0 and s > 0:
        if lech > n * w:
            if r == "thuong":
                w = s = 0
            elif d * s < n * w:
                return "lỗi"
    elif r != "gui":
        w = s = 0
    return w, s, VW > VS


def thu_khop(N):
    ten = {"thuong": dex.NORMAL, "gui": dex.SEND, "nhan": dex.RECV}
    dem = dict.fromkeys(ten, 0)
    for _ in range(N):
        n, d = random.randint(1, 60), random.randint(1, 60)
        Wg, Sn, Sg, Wn = (random.randint(1, random.choice((20, 500, 10 ** 6))) for _ in range(4))
        r = random.choice(list(ten))
        try:
            b = dex.exchange_v10(n, d, Wg, Wn, Sg, Sn, ten[r])
        except RuntimeError:
            b = "lỗi"
        assert khop(n, d, Wg, Sn, Sg, Wn, r) == b, (n, d, Wg, Sn, Sg, Wn, r)
        dem[r] += 1
    return "khớp %d bộ (%s)" % (N, ", ".join("%s %d" % x for x in dem.items()))


# ---------------------------------------------------------------- Chương 6
def chon(Q, L0, L1, b0):
    c, h, S = [L0, L1], [False, False], []
    for t in sorted(Q, key=lambda t: Fraction(t[1], t[2]), reverse=True):
        lan, nt = int(t[3]), t[2]
        if nt > c[lan]:
            h[lan] = True
            continue
        elif nt > c[0]:
            h[0] = True
            continue
        S.append(t)
        c[0] -= nt
        if lan == 1:
            c[1] -= nt
    m = [min((t[1] // t[2] for t in S if int(t[3]) == lan), default=2 ** 63 - 1) for lan in (0, 1)]
    g = [b0, b0]
    if h[0]:
        g = [min(m), min(m)]
    if h[1]:
        g[1] = m[1]
    return S, g


def thu_chon(N):
    k = 0
    while k < N:
        T = []
        for i in range(12):
            o = random.randint(1, 5)
            T.append((i, random.randint(100, 5000) * o + random.randint(0, o - 1), o, random.random() < 0.4))
        if len({Fraction(t[1], t[2]) for t in T}) < 12:  # phí bằng nhau: thứ tự ngẫu nhiên trong mã
            continue
        L0 = random.randint(3, 40)
        L1 = random.randint(1, L0)
        dc, _, _, kv = qua_tai.chon(T, [L0, L1])
        assert chon(T, L0, L1, 100) == (dc, qua_tai.gia_co_so(dc, kv, 100)[1])
        k += 1
    return "khớp %d bộ" % N


# ---------------------------------------------------------------- Chương 7
def giao(qmap):
    def co(X):
        X = set(X)
        while True:
            cu = set(X)
            for v in sorted(cu):
                if not fba.is_slice(qmap[v], X):
                    X.discard(v)
            if X == cu:
                return X

    def toi_thieu(U):
        return all(not co(U - {v}) for v in U)

    def tach(C, R):
        if len(C) > len(S) // 2:
            return False
        U = co(C)
        if U:
            return toi_thieu(U) and bool(co(S - U))
        P = co(C | R)
        if not P or not C <= P or not R:
            return False
        bac = {v: sum(v in canh[u] for u in R) for v in R}
        v = max(sorted(R), key=bac.get)
        return tach(C, R - {v}) or tach(C | {v}, R - {v})

    canh = {v: qic.succ(q) & set(qmap) for v, q in qmap.items()}
    S = set()
    for T in qic.tarjan(sorted(qmap), canh):
        if co(T):
            if S:
                return False
            S = T
    return not S or not tach(set(), set(S))


def vet_can(qmap):
    V = sorted(qmap)
    qs = [set(c) for k in range(1, len(V) + 1) for c in itertools.combinations(V, k)
          if all(fba.is_slice(qmap[v], set(c)) for v in c)]
    return all(a & b for a, b in itertools.combinations(qs, 2))


def thu_giao(N):
    dem = [0, 0]
    for _ in range(N):
        V = ["v%d" % i for i in range(random.randint(3, 7))]
        qmap = {}
        for v in V:
            ds = sorted(set(random.sample(V, random.randint(1, len(V)))) | {v})
            trong = sorted(random.sample(V, 3)) if random.random() < 0.3 else None
            k = len(ds) + (trong is not None)
            qmap[v] = fba.Q(random.randint(max(1, k // 2), k), ds, [fba.Q(2, trong)] if trong else [])
        a = giao(qmap)
        assert a == qic.QIC(qmap).enjoys()[0] == vet_can(qmap), qmap
        dem[a] += 1
    return "khớp %d mạng ngẫu nhiên 3-7 nút, cả với vét cạn (có giao: %d, không giao: %d)" % (N, dem[1], dem[0])


# ---------------------------------------------------------------- Chương 8
def khoang(B, P):
    lo, u = 0, 0
    for b in sorted(B, reverse=True):
        if lo == 0:
            K = (b, b)
        else:
            if b > u:
                continue
            K = (b, u)
        if P(K):
            lo, u = K
        elif lo != 0:
            break
    return lo, u


def thu_khoang(N):
    tim = next(getattr(c, "find_interval") for c in vars(scp_sim).values() if hasattr(c, "find_interval"))
    for _ in range(N):
        B = {random.randint(1, 12) for _ in range(6)}
        iv = [tuple(sorted((random.randint(1, 12), random.randint(1, 12)))) for _ in range(4)]
        P = lambda K: sum(a <= K[0] and K[1] <= b for a, b in iv) >= 3  # noqa: E731
        assert khoang(B, P) == tim(B, P)
    return "khớp %d bộ" % N


# ---------------------------------------------------------------- Chương 10
def hop(O, N, g):
    """O, N: danh sách (khóa, loại, nội dung) tăng theo khóa."""
    R, i, j = [], 0, 0
    while i < len(O) or j < len(N):
        if j == len(N) or (i < len(O) and O[i][0] < N[j][0]):
            e = O[i]
            i += 1
        elif i == len(O) or N[j][0] < O[i][0]:
            e = N[j]
            j += 1
        else:
            o, n = O[i], N[j]
            if n[1] == "INIT":
                if o[1] != "DEAD":
                    return "lỗi"
                e = (n[0], "LIVE", n[2])
            elif o[1] == "INIT" and n[1] == "LIVE":
                e = (n[0], "INIT", n[2])
            elif o[1] == "INIT":
                e = None
            else:
                e = n
            i += 1
            j += 1
        if e is not None and (e[1] != "DEAD" or g):
            R.append(e)
    return R


def thu_hop(N):
    loi = 0
    for _ in range(N):
        tao = lambda s, w: [(k, random.choices(("INIT", "LIVE", "DEAD"), w)[0], s + k)  # noqa: E731
                            for k in sorted(random.sample(range(12), random.randint(0, 9)))]
        O, M, g = tao(0, (4, 3, 4)), tao(100, (1, 4, 4)), random.random() < 0.7
        d = lambda x: {k: (t, v) for k, t, v in x}  # noqa: E731
        try:
            b = bucket_list.hop_nhat(d(O), d(M), g)
        except ValueError:
            b = "lỗi"
            loi += 1
        a = hop(O, M, g)
        assert (a if a == "lỗi" else d(a)) == b
        assert a == "lỗi" or [x[0] for x in a] == sorted(x[0] for x in a)
    return "khớp %d cặp bucket (trong đó %d cặp dị dạng, cả hai cùng báo lỗi)" % (N, loi)


if __name__ == "__main__":
    random.seed(2015)
    ra = ["Chương 5, khớp hai lệnh:        " + thu_khop(200000),
          "Chương 6, chọn giao dịch:       " + thu_chon(20000),
          "Chương 7, kiểm giao quorum:     " + thu_giao(3000),
          "Chương 8, khoảng cam kết:       " + thu_khoang(20000),
          "Chương 10, hợp nhất bucket:     " + thu_hop(50000)]
    print("\n".join(ra))
    (Path(__file__).resolve().parent / "ket-qua").mkdir(exist_ok=True)
    (Path(__file__).resolve().parent / "ket-qua" / "kiem-gia-ma.txt").write_text("\n".join(ra) + "\n", encoding="utf8")
