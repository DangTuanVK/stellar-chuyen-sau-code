#!/usr/bin/env python3
"""Mô phỏng RÚT GỌN giao thức lá phiếu của stellar-core v30 (scp/BallotProtocol.cpp) cho 4 nút
A--D, quorum set {3: A, B, C, D}. Lá phiếu là cặp (n, x), so sánh theo thứ tự từ điển như
compareBallots. Số dòng ghi cạnh mỗi hàm là dòng trong BallotProtocol.cpp (commit 0e49751).
Bỏ qua: đề cử (giả sử mỗi nút đã có giá trị hợp thành), kiểm giá trị, chữ ký, CAP-83; hẹn giờ
được gọi bằng tay (abandon(0)). Mạng FIFO: mỗi thông điệp phát tới ba nút còn lại.

  python scp_sim.py      # in vết năm kịch bản KB1--KB5, ghi ket-qua/scp-sim.txt
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ch07"))
from fba import Q, is_slice, is_vblocking  # noqa: E402

INF = 0xFFFFFFFF  # UINT32_MAX
N4 = ["A", "B", "C", "D"]
QSET = Q(3, N4)

def compat(a, b): return a[1] == b[1]
def less_compat(a, b): return a <= b and compat(a, b)
def less_incompat(a, b): return a <= b and not compat(a, b)

def fmt_b(b): return "-" if b is None else ("(%s,%s)" % ("inf" if b[0] == INF else b[0], b[1]))
def fmt(st):
    t = st["t"]
    if t == "PREPARE":
        return "PREPARE b=%s p=%s p'=%s c.n=%d h.n=%d" % (fmt_b(st["b"]), fmt_b(st["p"]), fmt_b(st["pp"]), st["nC"], st["nH"])
    if t == "CONFIRM":
        return "CONFIRM b=%s p.n=%d c.n=%d h.n=%d" % (fmt_b(st["b"]), st["nP"], st["nC"], st["nH"])
    return "EXTERNALIZE c=%s h.n=%d" % (fmt_b(st["c"]), st["nH"])

ORDER = {"PREPARE": 0, "CONFIRM": 1, "EXTERNALIZE": 2}
def cmpopt(a, b):
    if a is None and b is None: return 0
    if a is None: return -1
    if b is None: return 1
    return (a > b) - (a < b)

def is_newer(old, new):  # BallotProtocol.cpp:56
    if old["t"] != new["t"]:
        return ORDER[old["t"]] < ORDER[new["t"]]
    if new["t"] == "EXTERNALIZE":
        return False
    if new["t"] == "CONFIRM":
        c = cmpopt(old["b"], new["b"])
        if c < 0: return True
        if c == 0:
            if old["nP"] == new["nP"]:
                return old["nH"] < new["nH"]
            return old["nP"] < new["nP"]
        return False
    c = cmpopt(old["b"], new["b"])
    if c < 0: return True
    if c > 0: return False
    c = cmpopt(old["p"], new["p"])
    if c < 0: return True
    if c > 0: return False
    c = cmpopt(old["pp"], new["pp"])
    if c < 0: return True
    if c > 0: return False
    return old["nH"] < new["nH"]

def qset_of(st):  # Slot::getQuorumSetFromStatement
    return Q(1, [st["v"]]) if st["t"] == "EXTERNALIZE" else QSET

class Node:
    def __init__(self, name, net):
        self.v, self.net = name, net
        self.phase = "PREPARE"
        self.b = self.p = self.pp = self.h = self.c = None
        self.z = None            # mValueOverride
        self.composite = None    # mLatestCompositeCandidate
        self.M = {}
        self.level = 0
        self.last = None; self.last_emit = None
        self.externalized = None

    # ---- federated voting (Slot.cpp:409, 439; LocalNode.cpp:199)
    def is_quorum(self, flt):
        p = [n for n, st in self.M.items() if flt(st)]
        while True:
            cnt = len(p)
            p = [n for n in p if is_slice(qset_of(self.M[n]), p)]
            if cnt == len(p): break
        return is_slice(QSET, p)
    def fed_accept(self, voted, accepted):
        if is_vblocking(QSET, [n for n, st in self.M.items() if accepted(st)]):
            return True
        return self.is_quorum(lambda st: accepted(st) or voted(st))
    def fed_ratify(self, voted):
        return self.is_quorum(voted)

    # ---- statement creation / emission
    def create(self):
        if self.phase == "PREPARE":
            return dict(v=self.v, t="PREPARE", b=self.b if self.b else (0, ""), p=self.p, pp=self.pp,
                        nC=self.c[0] if self.c else 0, nH=self.h[0] if self.h else 0)
        if self.phase == "CONFIRM":
            return dict(v=self.v, t="CONFIRM", b=self.b, nP=self.p[0], nC=self.c[0], nH=self.h[0])
        return dict(v=self.v, t="EXTERNALIZE", c=self.c, nH=self.h[0])
    def emit_current(self):  # BallotProtocol.cpp:676
        st = self.create()
        if self.M.get(self.v) != st:
            if not self.process(st, True):
                raise RuntimeError("moved to a bad state")
            if self.b is not None and (self.last is None or is_newer(self.last, st)):
                self.last = st
                self.send_latest()
    def send_latest(self):  # BallotProtocol.cpp:2153
        if self.level == 0 and self.last is not None and self.last is not self.last_emit:
            self.last_emit = self.last
            self.net.broadcast(self.v, self.last)

    # ---- processEnvelope (BallotProtocol.cpp:154), bo qua validateValue
    def sane(self, st, me):
        if st["t"] == "PREPARE":
            ok = me or st["b"][0] > 0
            if st["pp"] and st["p"]:
                ok = ok and less_incompat(st["pp"], st["p"])
            ok = ok and (st["nH"] == 0 or (st["p"] and st["nH"] <= st["p"][0]))
            ok = ok and (st["nC"] == 0 or (st["nH"] != 0 and st["b"][0] >= st["nH"] >= st["nC"]))
            return ok
        if st["t"] == "CONFIRM":
            return st["b"][0] > 0 and st["nH"] <= st["b"][0] and st["nC"] <= st["nH"]
        return st["c"][0] > 0 and st["nH"] >= st["c"][0]
    def process(self, st, me=False):
        if not self.sane(st, me): return False
        if st["v"] in self.M and not is_newer(self.M[st["v"]], st): return False
        if self.phase != "EXTERNALIZE":
            self.M[st["v"]] = st
            self.advance(st)
            return True
        wb = st["b"] if st["t"] == "PREPARE" else ((st["nC"], st["b"][1]) if st["t"] == "CONFIRM" else st["c"])
        if compat(self.c, wb):
            self.M[st["v"]] = st
            return True
        return False

    # ---- bumping
    def bump_state(self, value, n=None, force=False):  # :430, :444
        if n is None:
            if not force and self.b is not None: return False
            n = self.b[0] + 1 if self.b else 1
        if self.phase not in ("PREPARE", "CONFIRM"): return False
        nb = (n, self.z if self.z is not None else value)
        if self.update_current(nb):
            self.emit_current()
            return True
        return False
    def update_current(self, nb):  # :485
        if self.b is None:
            self.bump_to(nb); return True
        if self.c and not compat(self.c, nb): return False
        if self.b < nb:
            self.bump_to(nb); return True
        return False
    def bump_to(self, nb):  # :538
        self.b = nb
        if self.h and not compat(self.b, self.h):
            self.h = None; self.c = None
    def abandon(self, n=0):  # :348
        v = self.composite or (self.b[1] if self.b else None)
        if v is None: return False
        return self.bump_state(v, force=True) if n == 0 else self.bump_state(v, n=n)

    # ---- candidates (BallotProtocol.cpp:775)
    def prepare_candidates(self, hint):
        hb = set()
        if hint["t"] == "PREPARE":
            hb.add(hint["b"])
            if hint["p"]: hb.add(hint["p"])
            if hint["pp"]: hb.add(hint["pp"])
        elif hint["t"] == "CONFIRM":
            hb.add((hint["nP"], hint["b"][1])); hb.add((INF, hint["b"][1]))
        else:
            hb.add((INF, hint["c"][1]))
        cands = set()
        for top in sorted(hb, reverse=True):
            for st in self.M.values():
                if st["t"] == "PREPARE":
                    for x in (st["b"], st["p"], st["pp"]):
                        if x and less_compat(x, top): cands.add(x)
                elif st["t"] == "CONFIRM":
                    if compat(top, st["b"]):
                        cands.add(top)
                        if st["nP"] < top[0]: cands.add((st["nP"], top[1]))
                else:
                    if compat(top, st["c"]): cands.add(top)
        return sorted(cands, reverse=True)
    @staticmethod
    def has_prepared(ballot, st):  # :1697
        if st["t"] == "PREPARE":
            return bool((st["p"] and less_compat(ballot, st["p"])) or (st["pp"] and less_compat(ballot, st["pp"])))
        if st["t"] == "CONFIRM":
            return less_compat(ballot, (st["nP"], st["b"][1]))
        return compat(ballot, st["c"])

    def attempt_accept_prepared(self, hint):  # :892
        if self.phase not in ("PREPARE", "CONFIRM"): return False
        for ballot in self.prepare_candidates(hint):
            if self.phase == "CONFIRM" and not less_compat(self.p, ballot): continue
            if self.pp and ballot <= self.pp: continue
            if self.p and less_compat(ballot, self.p): continue
            def voted(st, ballot=ballot):
                if st["t"] == "PREPARE": return less_compat(ballot, st["b"])
                if st["t"] == "CONFIRM": return compat(ballot, st["b"])
                return compat(ballot, st["c"])
            if self.fed_accept(voted, lambda st, ballot=ballot: self.has_prepared(ballot, st)):
                return self.set_accept_prepared(ballot)
        return False
    def set_prepared(self, ballot):  # :1780
        if self.p:
            if self.p < ballot:
                if not compat(self.p, ballot): self.pp = self.p
                self.p = ballot; return True
            if self.p > ballot:
                if self.pp is None or (self.pp < ballot and not compat(self.p, ballot)):
                    self.pp = ballot; return True
            return False
        self.p = ballot; return True
    def set_accept_prepared(self, ballot):  # :980
        did = self.set_prepared(ballot)
        if self.c and self.h:
            if (self.p and less_incompat(self.h, self.p)) or (self.pp and less_incompat(self.h, self.pp)):
                self.c = None; did = True
        if did:
            self.net.log(self.v, "accept prepared %s" % fmt_b(ballot))
            self.emit_current()
        return did

    def attempt_confirm_prepared(self, hint):  # :1016
        if self.phase != "PREPARE" or not self.p: return False
        cands = self.prepare_candidates(hint)
        newH = None; idx = 0
        for idx, ballot in enumerate(cands):
            if self.h and self.h >= ballot: break
            if self.fed_ratify(lambda st, ballot=ballot: self.has_prepared(ballot, st)):
                newH = ballot; break
        if newH is None: return False
        newC = None
        b = self.b if self.b else (0, "")
        if not self.c and (not self.p or not less_incompat(newH, self.p)) and (not self.pp or not less_incompat(newH, self.pp)):
            for ballot in cands[idx:]:
                if ballot < b: break
                if not less_compat(ballot, newH): continue
                if self.fed_ratify(lambda st, ballot=ballot: self.has_prepared(ballot, st)):
                    newC = ballot
                else:
                    break
        return self.set_confirm_prepared(newC, newH)
    def set_confirm_prepared(self, newC, newH):  # :1137
        did = False
        self.z = newH[1]
        if self.b is None or compat(self.b, newH):
            if self.h is None or newH > self.h:
                did = True; self.h = newH
            if newC is not None:
                self.c = newC; did = True
            if did:
                self.net.log(self.v, "confirm prepared h=%s c=%s" % (fmt_b(newH), fmt_b(newC)))
        if self.b is None or self.b < newH:
            self.bump_to(newH); did = True
        if did: self.emit_current()
        return did

    def boundaries(self, ballot):  # :1262
        res = set()
        for st in self.M.values():
            if st["t"] == "PREPARE":
                if compat(ballot, st["b"]) and st["nC"]:
                    res |= {st["nC"], st["nH"]}
            elif st["t"] == "CONFIRM":
                if compat(ballot, st["b"]): res |= {st["nC"], st["nH"]}
            else:
                if compat(ballot, st["c"]): res |= {st["c"][0], st["nH"], INF}
        return res
    @staticmethod
    def find_interval(bounds, pred):  # :1224
        cand = (0, 0)
        for b in sorted(bounds, reverse=True):
            if cand[0] == 0: cur = (b, b)
            elif b > cand[1]: continue
            else: cur = (b, cand[1])
            if pred(cur): cand = cur
            elif cand[0] != 0: break
        return cand
    @staticmethod
    def commit_pred(ballot, iv, st):  # :1103
        if st["t"] == "CONFIRM":
            return compat(ballot, st["b"]) and st["nC"] <= iv[0] and iv[1] <= st["nH"]
        if st["t"] == "EXTERNALIZE":
            return compat(ballot, st["c"]) and st["c"][0] <= iv[0]
        return False
    def attempt_accept_commit(self, hint):  # :1312
        if self.phase not in ("PREPARE", "CONFIRM"): return False
        if hint["t"] == "PREPARE":
            if hint["nC"] == 0: return False
            ballot = (hint["nH"], hint["b"][1])
        elif hint["t"] == "CONFIRM":
            ballot = (hint["nH"], hint["b"][1])
        else:
            ballot = (hint["nH"], hint["c"][1])
        if self.phase == "CONFIRM" and not compat(ballot, self.h): return False
        def pred(iv):
            def voted(st):
                if st["t"] == "PREPARE":
                    return compat(ballot, st["b"]) and st["nC"] != 0 and st["nC"] <= iv[0] and iv[1] <= st["nH"]
                if st["t"] == "CONFIRM":
                    return compat(ballot, st["b"]) and st["nC"] <= iv[0]
                return compat(ballot, st["c"]) and st["c"][0] <= iv[0]
            return self.fed_accept(voted, lambda st: self.commit_pred(ballot, iv, st))
        bounds = self.boundaries(ballot)
        if not bounds: return False
        cand = self.find_interval(bounds, pred)
        if cand[0] != 0 and (self.phase != "CONFIRM" or cand[1] > self.h[0]):
            return self.set_accept_commit((cand[0], ballot[1]), (cand[1], ballot[1]))
        return False
    def set_accept_commit(self, c, h):  # :1469
        did = False
        self.z = h[1]
        if self.h != h or self.c != c:
            self.c, self.h = c, h; did = True
        if self.phase == "PREPARE":
            self.phase = "CONFIRM"
            if self.b and not less_compat(h, self.b):
                self.bump_to(h)
            self.pp = None; did = True
        if did:
            if self.b is None or self.b < self.h: self.bump_to(self.h)
            self.net.log(self.v, "accept commit c=%s h=%s -> CONFIRM" % (fmt_b(c), fmt_b(h)))
            self.emit_current()
        return did

    def attempt_confirm_commit(self, hint):  # :1605
        if self.phase != "CONFIRM" or not self.h or not self.c: return False
        if hint["t"] == "PREPARE": return False
        ballot = (hint["nH"], hint["b"][1]) if hint["t"] == "CONFIRM" else (hint["nH"], hint["c"][1])
        if not compat(ballot, self.c): return False
        bounds = self.boundaries(ballot)
        cand = self.find_interval(bounds, lambda iv: self.fed_ratify(lambda st: self.commit_pred(ballot, iv, st)))
        if cand[0] != 0:
            c, h = (cand[0], ballot[1]), (cand[1], ballot[1])
            self.c, self.h = c, h
            if self.b < h: self.bump_to(h)
            self.phase = "EXTERNALIZE"
            self.net.log(self.v, "confirm commit c=%s h=%s -> EXTERNALIZE %s" % (fmt_b(c), fmt_b(h), c[1]))
            self.emit_current()
            self.externalized = c[1]
            return True
        return False

    def attempt_bump(self):  # :1560
        if self.phase not in ("PREPARE", "CONFIRM"): return False
        def ctr(st):
            return st["b"][0] if st["t"] in ("PREPARE", "CONFIRM") else INF
        local = self.b[0] if self.b else 0
        ahead = lambda n: is_vblocking(QSET, [k for k, st in self.M.items() if ctr(st) > n])
        if not ahead(local): return False
        for n in sorted({ctr(st) for st in self.M.values() if ctr(st) > local}):
            if not ahead(n):
                self.net.log(self.v, "attemptBump -> counter %d" % n)
                return self.abandon(n)
        return False

    def advance(self, hint):  # :2026
        self.level += 1
        if self.level >= 50: raise RuntimeError("max recursion")
        did = False
        did = self.attempt_accept_prepared(hint) or did
        did = self.attempt_confirm_prepared(hint) or did
        did = self.attempt_accept_commit(hint) or did
        did = self.attempt_confirm_commit(hint) or did
        if self.level == 1:
            while self.attempt_bump():
                did = True
        self.level -= 1
        if did: self.send_latest()

class Net:
    def __init__(self, names):
        self.nodes = {n: Node(n, self) for n in names}
        self.queue = []; self.step = 0; self.rows = []
        self.cur = "init"
    def broadcast(self, frm, st):
        self.rows.append((self.cur, frm, "GUI  " + fmt(st)))
        for n in self.nodes:
            if n != frm:
                self.queue.append((n, dict(st)))
    def log(self, n, msg):
        self.rows.append((self.cur, n, "     " + msg))
    def run(self, drop=lambda to, st: False, limit=10000):
        while self.queue and limit:
            limit -= 1
            to, st = self.queue.pop(0)
            if drop(to, st): continue
            self.step += 1
            self.cur = "%d:%s<-%s" % (self.step, to, st["v"])
            self.nodes[to].process(st)
    def dump(self, title):
        print("=" * 90); print(title)
        for cur, n, msg in self.rows:
            print("%-12s %s %s" % (cur, n, msg))
        print("Ket qua:", {n: (x.phase, x.externalized) for n, x in self.nodes.items()})

def main():
    # Kich ban 1: ca 4 nut co cung gia tri hop thanh x
    net = Net(N4)
    for n in N4:
        net.cur = "start:" + n
        net.nodes[n].composite = "x"
        net.nodes[n].bump_state("x")
    net.run()
    net.dump("KB1: 4 nut, cung gia tri x, mang dong bo FIFO")

    # Kich ban 2: A,B co x; C,D co y (x < y); sau khi lang yen, het gio tat ca
    net = Net(N4)
    for n, v in zip(N4, ["x", "x", "y", "y"]):
        net.cur = "start:" + n
        net.nodes[n].composite = v
        net.nodes[n].bump_state(v)
    net.run()
    # tu nhien: sau de cu, ca bon nhan duoc ung vien hop thanh y (vd. combine chon y)
    for n in N4:
        net.nodes[n].composite = "y"
    for rnd in range(3):
        if all(x.phase == "EXTERNALIZE" for x in net.nodes.values()): break
        for n in N4:
            net.cur = "timeout%d:%s" % (rnd + 1, n)
            if net.nodes[n].phase != "EXTERNALIZE":
                net.nodes[n].abandon(0)
        net.run()
    net.dump("KB2: A,B -> x ; C,D -> y ; sau do hop thanh y ; het gio")

    # Kich ban 3: D mat ket noi (khong nhan, khong gui)
    net = Net(N4)
    for n in ["A", "B", "C"]:
        net.cur = "start:" + n
        net.nodes[n].composite = "x"
        net.nodes[n].bump_state("x")
    net.run(drop=lambda to, st: to == "D")
    net.dump("KB3: D im lang, A,B,C du quorum 3/4")

    # Kich ban 4: D bi tre; sau khi A,B,C chot, D moi nhan duoc cac thong diep cuoi
    net = Net(N4)
    held = []
    for n in ["A", "B", "C"]:
        net.cur = "start:" + n
        net.nodes[n].composite = "x"
        net.nodes[n].bump_state("x")
    def hold(to, st):
        if to == "D":
            held.append(st); return True
        return False
    net.run(drop=hold)
    # D chi nhan thong diep moi nhat cua moi nut (mang chuyen tiep trang thai hien tai)
    latest = {}
    for st in held:
        latest[st["v"]] = st
    net.rows.append(("---", "D", "     (D bat dau nhan thong diep moi nhat cua A,B,C)"))
    for v in ["A", "B", "C"]:
        net.queue.append(("D", latest[v]))
    net.run()
    net.dump("KB4: D tre, chi nhan EXTERNALIZE cua A,B,C")

    # Kich ban 5: attemptBump - A,B,C da o b=(3,x) (PREPARE), D o b=(1,x)
    net = Net(N4)
    for n in ["A", "B", "C"]:
        net.cur = "start:" + n
        net.nodes[n].composite = "x"
        net.nodes[n].bump_state("x", n=3)
    net.cur = "start:D"
    net.nodes["D"].composite = "x"
    net.nodes["D"].bump_state("x", n=1)
    # D nhan truoc PREPARE cua A va B (b=3) -> {A,B} la tap v-blocking cua D
    q = net.queue; net.queue = []
    first = [m for m in q if m[0] == "D" and m[1]["v"] in ("A", "B")]
    rest = [m for m in q if m not in first]
    net.queue = first
    net.run()
    net.queue += rest
    net.run()
    net.dump("KB5: D o counter 1, v-blocking {A,B} o counter 3 -> attemptBump")


if __name__ == "__main__":
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        main()
    out = Path(__file__).resolve().parent / "ket-qua" / "scp-sim.txt"
    out.write_text(buf.getvalue())
    print(buf.getvalue())
