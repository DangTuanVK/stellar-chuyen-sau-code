"""Mô phỏng bộ kiểm giao quorum v1 của stellar-core (herder/QuorumIntersectionCheckerImpl.cpp):
thành phần liên thông mạnh (Tarjan), contractToMaximalQuorum, MinQuorumEnumerator (thuật toán
Lachowski; nút tách chọn theo bậc vào lớn nhất, hòa thì theo thứ tự tên thay vì ngẫu nhiên),
và getIntersectionCriticalGroups."""
from fba import Q, is_slice, all_nodes

def succ(q):
    t, vs, ins = q
    s = set(vs)
    for i in ins:
        s |= succ(i)
    return s

def tarjan(nodes, edges):
    index, low, onst, st, out = {}, {}, set(), [], []
    c = [0]
    def strong(v):
        index[v] = low[v] = c[0]; c[0] += 1; st.append(v); onst.add(v)
        for w in edges[v]:
            if w not in index:
                strong(w); low[v] = min(low[v], low[w])
            elif w in onst:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = set()
            while True:
                w = st.pop(); onst.discard(w); comp.add(w)
                if w == v: break
            out.append(comp)
    for v in nodes:
        if v not in index:
            strong(v)
    return out

class QIC:
    def __init__(self, qmap):
        self.qmap = {n: q for n, q in qmap.items() if q is not None}
        self.edges = {n: succ(q) & set(self.qmap) for n, q in self.qmap.items()}
        self.stats = dict(calls=0, exit1=0, exit21=0, exit22=0, exit31=0, exit32=0, term=0)
        self.split = None
        self.vet = []  # (độ sâu, C, R, lối ra)
    def contract(self, nodes):
        nodes = set(nodes)
        while True:
            f = {n for n in nodes if is_slice(self.qmap[n], nodes)}
            if len(f) == len(nodes) or not f:
                return f
            nodes = f
    def is_min(self, q):
        for n in q:
            if self.contract(q - {n}):
                return False
        return True
    def pick(self, remaining):
        indeg = {n: 0 for n in remaining}
        for i in sorted(remaining):
            for j in self.edges[i] & remaining:
                indeg[j] += 1
        return max(sorted(remaining), key=lambda n: indeg[n])
    def _ghi(self, d, committed, remaining, loi):
        self.vet.append((d, sorted(committed), sorted(remaining), loi))

    def enum(self, committed, remaining, scc, d=0):
        self.stats["calls"] += 1
        if len(committed) > len(scc) // 2:
            self.stats["exit1"] += 1; self._ghi(d, committed, remaining, "1"); return False
        cq = self.contract(committed)
        if cq:
            if self.is_min(cq):
                self.stats["exit31"] += 1
                disj = self.contract(scc - cq)
                self._ghi(d, committed, remaining, "3.1" + (" (tách)" if disj else ""))
                if disj:
                    self.split = (sorted(cq), sorted(disj))
                return bool(disj)
            self.stats["exit32"] += 1; self._ghi(d, committed, remaining, "3.2"); return False
        ext = self.contract(committed | remaining)
        if not ext:
            self.stats["exit21"] += 1; self._ghi(d, committed, remaining, "2.1"); return False
        if not committed <= ext:
            self.stats["exit22"] += 1; self._ghi(d, committed, remaining, "2.2"); return False
        if not remaining:
            self.stats["term"] += 1; self._ghi(d, committed, remaining, "R rỗng"); return False
        s = self.pick(remaining)
        self._ghi(d, committed, remaining, "tách " + s)
        r2 = remaining - {s}
        if self.enum(set(committed), r2, scc, d + 1):
            return True
        return self.enum(committed | {s}, r2, scc, d + 1)
    def enjoys(self):
        sccs = tarjan(sorted(self.qmap), self.edges)
        scan = None
        for scc in sccs:
            q = self.contract(scc)
            if q:
                if scan is None:
                    scan = scc
                else:
                    self.split = (sorted(self.contract(scan)), sorted(q))
                    return False, sccs
        if scan is None:
            return True, sccs
        return not self.enum(set(), set(scan), set(scan)), sccs

def criticality(qmap):
    """getIntersectionCriticalGroups (QuorumIntersectionCheckerImpl.cpp:833)"""
    cands = set()
    def find(q, root):
        t, vs, ins = q
        for v in vs:
            cands.add(frozenset([v]))
        if not root and not ins:
            cands.add(frozenset(vs))
        for i in ins:
            find(i, False)
    for q in qmap.values():
        if q is not None:
            find(q, True)
    crit = []
    for g in sorted(cands, key=lambda s: (len(s), sorted(s))):
        pts = sorted({d for d, q in qmap.items()
                      if q is not None and d not in g and any(c in all_nodes(q) for c in g)})
        fickle = Q(2, [], [Q(len(g), sorted(g)), Q(1, pts)])
        test = dict(qmap)
        for c in g:
            test[c] = fickle
        ok, _ = QIC(test).enjoys()
        if not ok:
            crit.append(sorted(g))
    return crit
