#!/usr/bin/env python3
"""Đối chiếu giả mã của sách với các chương trình đã kiểm với stellar-core.

    python3 code/phuluc/kiem_gia_ma.py      (Python 3.8 trở lên, không cần nút)

Mỗi hàm dưới đây dịch một giả mã đúng từng dòng, không dùng lại mã của chương trình được so.
  khop      Thuật toán "Khớp hai lệnh" (Chương 5)            so với ch05/dex.py:exchange_v10
  chon      Thuật toán "Chọn giao dịch và giá cơ sở" (6)     so với ch06/qua_tai.py
  giao      Thuật toán "Kiểm giao quorum" (7)                so với ch07/qic.py và vét cạn
  khoang    Thuật toán "Tìm khoảng cam kết" (8)              so với ch08/scp_sim.py:find_interval
  hop       Thuật toán "Hợp nhất hai bucket" (10)            so với ch10/bucket_list.py:hop_nhat
  NutGiaMa  Thuật toán "Xử lý một thông điệp lá phiếu" và
            "Bốn mốc của giao thức lá phiếu" (8)             so với ch08/scp_sim.py:Node
  DanhSachGiaMa  Thuật toán "Thêm thay đổi của một sổ cái
            vào Bucket List" (10)                            so với ch10/bucket_list.py:BucketListNho
  kiem_pha  Thuật toán "Kiểm một pha Soroban song song" (9)  so với định nghĩa theo từng cặp của CAP-63
  TrucXuatGiaMa  Thuật toán "Quét và trục xuất" (10)         không có mô phỏng để so: kiểm các tính chất
            (ngân sách byte, trần số mục, chỉ trục xuất mục hết hạn, không sót) trên Bucket List của DanhSachGiaMa
Hai lớp NutGiaMa và DanhSachGiaMa dùng lại các phép tính cơ sở của mô phỏng (bỏ phiếu liên bang, tập lá phiếu đáng thử,
phát thông điệp; hình học không dùng lại) và viết lại trình tự điều khiển theo giả mã.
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


# ---------------------------------------------------------------- Chương 8, lá phiếu
class NutGiaMa(scp_sim.Node):
    """Thuật toán "Xử lý một thông điệp lá phiếu" và "Bốn mốc của giao thức lá phiếu".
    Dùng lại của scp_sim: bỏ phiếu liên bang, tập ứng viên, cập nhật p và p', phát thông điệp.
    Viết lại: năm hàm bước và hàm Tiến, theo đúng từng dòng giả mã."""

    def phat(self, truoc):
        if truoc != self.tt():
            self.emit_current()
            return True
        return False

    def tt(self):
        return (self.phase, self.b, self.p, self.pp, self.c, self.h, self.z)

    def gan_b(self, beta):  # "b <- beta": nếu h không tương thích với b thì h, c bị xóa
        self.bump_to(beta)

    def chap_nhan_chuan_bi(self, m):
        C, LC, LI = scp_sim.compat, scp_sim.less_compat, scp_sim.less_incompat
        if self.phase == "EXTERNALIZE":
            return False
        for beta in self.prepare_candidates(m):
            if (self.phase == "CONFIRM" and not LC(self.p, beta)) or (self.pp and beta <= self.pp) \
                    or (self.p and LC(beta, self.p)):
                continue

            def bo_phieu(st, beta=beta):
                if st["t"] == "PREPARE":
                    return LC(beta, st["b"])
                return C(beta, st["b"] if st["t"] == "CONFIRM" else st["c"])
            if self.fed_accept(bo_phieu, lambda st, beta=beta: self.has_prepared(beta, st)):
                truoc = self.tt()
                self.set_prepared(beta)
                if self.c and ((self.p and LI(self.h, self.p)) or (self.pp and LI(self.h, self.pp))):
                    self.c = None
                return self.phat(truoc)
        return False

    def xac_nhan_chuan_bi(self, m):
        LC, LI = scp_sim.less_compat, scp_sim.less_incompat
        if self.phase != "PREPARE" or not self.p:
            return False
        U = self.prepare_candidates(m)
        xn = lambda beta: self.fed_ratify(lambda st: self.has_prepared(beta, st))  # noqa: E731
        H = [beta for beta in U if (self.h is None or beta > self.h) and xn(beta)]
        if not H:
            return False
        h1, c1 = max(H), None
        if not self.c and not (self.p and LI(h1, self.p)) and not (self.pp and LI(h1, self.pp)):
            for beta in [x for x in U if x <= h1]:
                if self.b is not None and beta < self.b:
                    break
                if not LC(beta, h1):
                    continue
                if xn(beta):
                    c1 = beta
                else:
                    break
        truoc = self.tt()
        self.z = h1[1]
        if self.b is None or scp_sim.compat(self.b, h1):
            self.h = h1
            if c1 is not None:
                self.c = c1
        if self.b is None or self.b < h1:
            self.gan_b(h1)
        return self.phat((truoc[0],) + truoc[1:6] + (self.z,))

    def gia_tri(self, m):
        return m["c"][1] if m["t"] == "EXTERNALIZE" else m["b"][1]

    def chap_nhan_cam_ket(self, m):
        C = scp_sim.compat
        if self.phase == "EXTERNALIZE" or (m["t"] == "PREPARE" and m["nC"] == 0):
            return False
        x = self.gia_tri(m)
        if self.phase == "CONFIRM" and x != self.h[1]:
            return False
        beta = (m["nH"], x)

        def P(iv):
            def bo_phieu(st):
                if st["t"] == "PREPARE":
                    return C(beta, st["b"]) and st["nC"] != 0 and st["nC"] <= iv[0] and iv[1] <= st["nH"]
                if st["t"] == "CONFIRM":
                    return C(beta, st["b"]) and st["nC"] <= iv[0]
                return C(beta, st["c"]) and st["c"][0] <= iv[0]
            return self.fed_accept(bo_phieu, lambda st: self.commit_pred(beta, iv, st))
        n1, n2 = khoang(sorted(self.boundaries(beta), reverse=True), P)
        if n1 == 0 or (self.phase == "CONFIRM" and n2 <= self.h[0]):
            return False
        truoc = self.tt()
        self.z, self.c, self.h = x, (n1, x), (n2, x)
        if self.phase == "PREPARE":
            self.phase, self.pp = "CONFIRM", None
            if self.b is not None and not scp_sim.less_compat(self.h, self.b):
                self.gan_b(self.h)
        if self.b is None or self.b < self.h:
            self.gan_b(self.h)
        self.phat(truoc)
        return True

    def xac_nhan_cam_ket(self, m):
        if self.phase != "CONFIRM" or m["t"] == "PREPARE":
            return False
        x = self.gia_tri(m)
        if x != self.c[1]:
            return False
        beta = (m["nH"], x)
        n1, n2 = khoang(sorted(self.boundaries(beta), reverse=True),
                        lambda iv: self.fed_ratify(lambda st: self.commit_pred(beta, iv, st)))
        if n1 == 0:
            return False
        self.c, self.h = (n1, x), (n2, x)
        if self.b < self.h:
            self.gan_b(self.h)
        self.phase = "EXTERNALIZE"
        self.emit_current()
        self.externalized = x
        return True

    def tang_bo_dem(self):
        dem = lambda st: scp_sim.INF if st["t"] == "EXTERNALIZE" else st["b"][0]  # noqa: E731
        chan = lambda n: fba.is_vblocking(scp_sim.QSET, [u for u, st in self.M.items() if dem(st) > n])  # noqa: E731
        bn = self.b[0] if self.b else 0
        if self.phase == "EXTERNALIZE" or not chan(bn):
            return False
        ds = [dem(st) for st in self.M.values() if dem(st) > bn and not chan(dem(st))]
        return self.abandon(min(ds)) if ds else False

    def advance(self, m):  # hàm Tiến
        self.level += 1
        d = False
        d = self.chap_nhan_chuan_bi(m) or d
        d = self.xac_nhan_chuan_bi(m) or d
        d = self.chap_nhan_cam_ket(m) or d
        d = self.xac_nhan_cam_ket(m) or d
        if self.level == 1:
            while self.tang_bo_dem():
                d = True
        self.level -= 1
        if d:
            self.send_latest()


def gia_mao(r):
    """Một thông điệp tùy ý (nhưng hợp cách) của nút D, nút Byzantine của nửa số kịch bản."""
    x, n = r.choice("xyz"), r.randint(1, 4)
    t = r.choice(("PREPARE", "PREPARE", "CONFIRM", "EXTERNALIZE"))
    if t == "PREPARE":
        p = r.choice((None, (r.randint(1, n), r.choice("xyz"))))
        pp = r.choice((None, (r.randint(1, p[0]), r.choice("xyz")))) if p else None
        if pp and not scp_sim.less_incompat(pp, p):
            pp = None
        nH = r.randint(0, p[0]) if p else 0
        nC = r.randint(0, nH) if nH and n >= nH else 0
        return dict(v="D", t=t, b=(n, x), p=p, pp=pp, nC=nC, nH=nH)
    if t == "CONFIRM":
        nH = r.randint(1, n)
        return dict(v="D", t=t, b=(n, x), nP=r.randint(nH, n + 1), nC=r.randint(1, nH), nH=nH)
    return dict(v="D", t=t, c=(n, x), nH=r.randint(n, n + 2))


def chay_kich_ban(lop, hat):
    r = random.Random(hat)
    net = scp_sim.Net(scp_sim.N4)
    net.nodes = {n: lop(n, net) for n in scp_sim.N4}
    net.log = lambda n, msg: None
    byz = hat % 2 == 1
    song = ["A", "B", "C"] if byz else ([n for n in scp_sim.N4 if r.random() < 0.9] or scp_sim.N4)
    for n in song:
        v = r.choice("xxyz")
        net.nodes[n].composite = v
        net.nodes[n].bump_state(v, n=r.choice((1, 1, 1, 2, 3)))
    mat = r.choice((0, 0, 0.1, 0.3))
    for _ in range(400):
        if byz and r.random() < 0.3:
            net.nodes[r.choice(song)].process(gia_mao(r))
        if net.queue:
            to, st = net.queue.pop(r.randrange(min(len(net.queue), r.choice((1, 4, 50)))))
            if r.random() >= mat and to in song:
                net.nodes[to].process(st)
        else:
            cho = [n for n in song if net.nodes[n].phase != "EXTERNALIZE"]
            if not cho:
                break
            for n in cho:
                if r.random() < 0.7:
                    if r.random() < 0.3:
                        net.nodes[n].composite = r.choice("xyz")
                    net.nodes[n].abandon(0)
    return net.rows, {n: NutGiaMa.tt(x) for n, x in net.nodes.items() if n in song}


def thu_la_phieu(N):
    chot = buoc = 0
    for hat in range(N):
        a, b = chay_kich_ban(scp_sim.Node, hat), chay_kich_ban(NutGiaMa, hat)
        assert a == b, hat
        buoc += len(a[0])
        chot += any(t[0] == "EXTERNALIZE" for t in a[1].values())
        assert len({t[4][1] for t in a[1].values() if t[0] == "EXTERNALIZE"}) <= 1, hat
    return ("khớp %d kịch bản ngẫu nhiên, một nửa có nút D gửi thông điệp tùy ý (%d thông điệp gửi đi; %d kịch bản "
            "có nút chốt, không kịch bản nào có hai nút trung thực chốt hai giá trị)" % (N, buoc, chot))


# ---------------------------------------------------------------- Chương 10, thêm lô
class DanhSachGiaMa:
    """Thuật toán "Thêm thay đổi của một sổ cái vào Bucket List"."""

    def __init__(self):
        K = bucket_list.N
        self.curr, self.snap, self.next = [[] for _ in range(K)], [[] for _ in range(K)], [None] * K

    def chuan_bi(self, l, i, S):
        half = lambda j: 2 ** (2 * j + 1)  # noqa: E731
        B = self.curr[i]
        if i > 0:
            l2 = l - l % half(i - 1) + half(i - 1)
            if i < bucket_list.N - 1 and l2 % half(i) == 0:
                B = []
        return hop(B, S, i < bucket_list.N - 1)

    def them(self, l, D):
        K = bucket_list.N
        for i in range(K - 1, 0, -1):
            if l % 2 ** (2 * (i - 1) + 1) == 0:
                self.snap[i - 1], self.curr[i - 1] = self.curr[i - 1], []
                if self.next[i] is not None:
                    self.curr[i], self.next[i] = self.next[i], None
                self.next[i] = self.chuan_bi(l, i, self.snap[i - 1])
        self.curr[0] = self.chuan_bi(l, 0, D)


def thu_them_lo(N, L):
    for _ in range(N):
        a, b, song = bucket_list.BucketListNho(), DanhSachGiaMa(), set()
        for l in range(1, L + 1):
            lo = {}
            for k in random.sample(range(40), random.randint(0, 5)):
                lo[k] = random.choice(("LIVE", "DEAD")) if k in song else "INIT"
                song.discard(k) if lo[k] == "DEAD" else song.add(k)
            a.them_lo(l, lo)
            b.them(l, [(k, lo[k], l) for k in sorted(lo)])
            d = lambda x: None if x is None else {k: (t, v) for k, t, v in x}  # noqa: E731
            assert [d(x) for x in b.curr] == a.curr and [d(x) for x in b.snap] == a.snap, l
            assert [d(x) for x in b.next] == a.next, l
    return "khớp %d lần chạy, mỗi lần %d sổ cái (curr, snap, next của 11 tầng sau từng sổ cái)" % (N, L)


# ---------------------------------------------------------------- Chương 9, kiểm pha song song
def kiem_pha(P, C, L):
    """Thuật toán "Kiểm một pha Soroban song song", từ dòng 3. Giao dịch là bộ (I, RO, RW)."""
    for g in P:
        if len(g) > C:
            return "cum"
    Itt = 0
    for g in P:
        m = 0
        for c in g:
            m = max(m, sum(t[0] for t in c))
        Itt += m
    if Itt > L:
        return "lenh"
    for g in P:
        ROg, RWg = set(), set()
        for c in g:
            ROc, RWc = set(), set()
            for I, ROt, RWt in c:
                if ROt & RWg or RWt & (ROg | RWg):
                    return "xung dot"
                ROc |= ROt
                RWc |= RWt
            ROg |= ROc
            RWg |= RWc
    return "hop le"


def kiem_pha_dinh_nghia(P, C, L):
    """Điều kiện 2, 4, 3 của CAP-63 viết theo định nghĩa: xét từng cặp giao dịch ở hai cụm khác nhau."""
    if any(len(g) > C for g in P):
        return "cum"
    if sum(max(sum(t[0] for t in c) for c in g) for g in P) > L:
        return "lenh"
    for g in P:
        for c1, c2 in itertools.combinations(g, 2):
            for (_, ro1, rw1), (_, ro2, rw2) in itertools.product(c1, c2):
                if rw1 & (ro2 | rw2) or rw2 & (ro1 | rw1):
                    return "xung dot"
    return "hop le"


def thu_kiem_pha(N):
    dem = {}
    for _ in range(N):
        nk = random.choice((6, 12, 40))
        P = [[[(random.randint(1, 30),
                set(random.sample(range(nk), random.randint(0, 2))),
                set(random.sample(range(nk), random.randint(0, 2))))
               for _ in range(random.randint(1, 3))]
              for _ in range(random.randint(1, 4))]
             for _ in range(random.randint(1, 3))]
        C, L = random.randint(2, 4), random.randint(40, 160)
        a, b = kiem_pha(P, C, L), kiem_pha_dinh_nghia(P, C, L)
        assert a == b, (P, C, L, a, b)
        dem[a] = dem.get(a, 0) + 1
    return "khớp %d pha ngẫu nhiên với định nghĩa theo từng cặp (%s)" % (
        N, ", ".join("%s: %d" % kv for kv in sorted(dem.items())))


# ---------------------------------------------------------------- Chương 10, quét và trục xuất
CO = lambda e: 8 + 4 * (e[0][1] % 5)  # noqa: E731  số byte của một mục trong mô hình


class TrucXuatGiaMa:
    """Thuật toán "Quét và trục xuất cho sổ cái l" trên Bucket List của DanhSachGiaMa.

    Khóa (0, k) là mục dữ liệu Soroban, giá trị (loại 'T'/'P', phiên bản); khóa (1, k) là mục TTL, giá trị
    liveUntil. dl, ttl là trạng thái hiện hành (ảnh chụp sau sổ cái vừa đóng)."""

    def __init__(self, s, M, i0):
        self.bl, self.s, self.M, self.i0 = DanhSachGiaMa(), s, M, i0
        self.dl, self.ttl, self.ptr = {}, {}, (i0, 0, 0)  # b = 0: curr, 1: snap
        self.hot, self.da_doc = [], 0

    def bucket(self, i, b):
        return self.bl.snap[i] if b else self.bl.curr[i]

    def ke(self, i, b):
        if b == 0 and i < 10:
            return i, 1
        return (i + 1, 0) if i < 10 else (self.i0, 0)

    def quet(self, l, p):
        half = lambda j: 2 ** (2 * j + 1)  # noqa: E731
        i, b, o = p
        if i < self.i0:
            i, b, o = self.i0, 0, 0
        if (l - 1) % half(i - 1 if b == 0 else i) == 0:
            o = 0
        i1, b1, n, E = i, b, self.s, []
        self.da_doc = 0
        while True:
            H = []
            while n > 0:
                B, vt, e = self.bucket(i, b), 0, None
                for x in B:
                    if vt == o:
                        e = x
                        break
                    vt += CO(x)
                if e is None:
                    assert vt == o, "con trỏ lệch khỏi biên mục"
                    break
                o2 = o + CO(e)
                self.da_doc += o2 - o
                n, o = max(0, n - (o2 - o)), o2
                if e[1] in ("INIT", "LIVE") and e[0][0] == 0 and all(x[0][0] != e[0] for x in E):
                    H.append((e, (i, b, o)))
            for e, q in H:
                k = e[0][1]
                if k in self.ttl and self.ttl[k] < l:
                    if e[2][0] == "P":
                        e = (e[0], "LIVE", self.dl[k])
                    E.append((e, q))
            if n > 0:
                (i, b), o = self.ke(i, b), 0
            if n == 0 or (i, b) == (i1, b1):
                break
        return E, (i, b, o)

    def truc_xuat(self, l, K, lo, kq):
        E, p = kq  # kết quả của quet(l, ...) trên ảnh chụp sau sổ cái l - 1
        E = [(e, q) for e, q in E if (1, e[0][1]) not in K]
        pm, d, ds = p, 0, []
        for e, q in E:
            if not d < self.M:
                break
            k = e[0][1]
            assert k in self.dl and self.ttl[k] < l and (0, k) not in K, "trục xuất mục còn hạn hoặc đã xóa"
            assert e[2] == self.dl[k] or e[2][0] == "T", "mục PERSISTENT vào Hot Archive không phải bản mới nhất"
            del self.dl[k], self.ttl[k]
            lo[(0, k)] = lo[(1, k)] = ("DEAD", None)
            d, pm = d + 1, q
            ds.append(k)
            if e[2][0] == "P":
                self.hot.append((k, e[2]))
        if d < self.M:
            pm = p
        # con trỏ mới không vượt qua ứng viên nào chưa xử lý, và không lùi khi đã xử lý hết
        assert pm == (E[d - 1][1] if d < len(E) else p) or (d == len(E) == self.M and pm == E[-1][1])
        self.ptr = pm
        return ds


def thu_truc_xuat(N, L):
    tong, lon = 0, 0
    for _ in range(N):
        m = TrucXuatGiaMa(random.choice((60, 150, 400)), random.choice((1, 3, 100)), random.choice((1, 2, 3)))
        ver = 0
        for l in range(1, 2 * L + 1):
            lo, K = {}, set()
            kq = m.quet(l, m.ptr)  # luồng phụ: chạy trước các giao dịch của sổ cái l
            if l <= L:  # nửa đầu: giao dịch tạo, sửa, gia hạn, khôi phục; nửa sau: sổ cái rỗng
                for k in random.sample(range(120), random.randint(0, 4)):
                    ver += 1
                    if k not in m.dl:
                        m.dl[k], m.ttl[k] = (random.choice("TP"), ver), l + random.randint(0, 30)
                        lo[(0, k)], lo[(1, k)] = ("INIT", m.dl[k]), ("INIT", m.ttl[k])
                        K |= {(0, k), (1, k)}
                    elif m.ttl[k] >= l or m.dl[k][0] == "P":  # còn hạn: gia hạn (và có thể sửa); hết hạn: khôi phục
                        if m.ttl[k] >= l and random.random() < 0.5:
                            m.dl[k] = (m.dl[k][0], ver)
                            lo[(0, k)] = ("LIVE", m.dl[k])
                            K.add((0, k))
                        m.ttl[k] = l + random.randint(0, 30)
                        lo[(1, k)] = ("LIVE", m.ttl[k])
                        K.add((1, k))
            ds = m.truc_xuat(l, K, lo, kq)
            assert m.da_doc < m.s + 24 + 1 and len(ds) <= m.M and len(set(ds)) == len(ds)
            tong, lon = tong + len(ds), max(lon, m.da_doc)
            m.bl.them(l, [(k, lo[k][0], lo[k][1]) for k in sorted(lo)])
        con = [k for k in m.dl if m.ttl[k] < 2 * L]
        assert not con, ("còn mục hết hạn chưa bị trục xuất", m.s, m.M, m.i0, con)
        assert len(m.hot) == len(set(m.hot))
    return ("%d lần chạy, mỗi lần %d sổ cái có giao dịch và %d sổ cái rỗng: mỗi lần quét đọc không quá s byte "
            "cộng một mục (nhiều nhất %d byte), mỗi sổ cái trục xuất không quá M mục, chỉ trục xuất mục hết hạn và "
            "bản mới nhất, cuối cùng không còn mục hết hạn (%d mục bị trục xuất)" % (N, L, L, lon, tong))


if __name__ == "__main__":
    random.seed(2015)
    ra = ["Chương 5, khớp hai lệnh:        " + thu_khop(200000),
          "Chương 6, chọn giao dịch:       " + thu_chon(20000),
          "Chương 7, kiểm giao quorum:     " + thu_giao(3000),
          "Chương 8, khoảng cam kết:       " + thu_khoang(20000),
          "Chương 8, thông điệp lá phiếu:  " + thu_la_phieu(4000),
          "Chương 9, kiểm pha song song:   " + thu_kiem_pha(20000),
          "Chương 10, hợp nhất bucket:     " + thu_hop(50000),
          "Chương 10, thêm lô vào danh sách: " + thu_them_lo(20, 3000),
          "Chương 10, quét và trục xuất:   " + thu_truc_xuat(30, 1500)]
    print("\n".join(ra))
    (Path(__file__).resolve().parent / "ket-qua").mkdir(exist_ok=True)
    (Path(__file__).resolve().parent / "ket-qua" / "kiem-gia-ma.txt").write_text("\n".join(ra) + "\n", encoding="utf8")
