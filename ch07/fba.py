"""Mô phỏng các hàm quorum của stellar-core v30 (commit 0e49751) trên mạng nhỏ.

Một quorum set là bộ (ngưỡng, [nút], [quorum set con]), đúng cấu trúc SCPQuorumSet.
  is_slice         -- LocalNode::isQuorumSliceInternal, scp/LocalNode.cpp:92
  is_vblocking     -- LocalNode::isVBlockingInternal, scp/LocalNode.cpp:132
  is_quorum_local  -- LocalNode::isQuorum (điểm bất động), scp/LocalNode.cpp:198
  is_quorum_global -- định nghĩa quorum của sách trắng SCP
  compute_weight, get_node_weight -- scp/SCPDriver.cpp:21, 146
  normalize        -- normalizeQSet, scp/QuorumSetUtils.cpp:136 (thứ tự sắp xếp đơn giản hóa)
  is_sane          -- QuorumSetSanityChecker::checkSanity, scp/QuorumSetUtils.cpp:56
  default_threshold, percent_threshold, generate_qset -- main/Config.cpp:88, 648, 2683
"""
from itertools import combinations

UINT64_MAX = (1 << 64) - 1

def Q(t, v, i=()):
    return (t, list(v), list(i))

# ---- LocalNode.cpp:93 isQuorumSliceInternal
def is_slice(q, nodes):
    t, vs, ins = q
    left = t
    for v in vs:
        if v in nodes:
            left -= 1
            if left <= 0:
                return True
    for inner in ins:
        if is_slice(inner, nodes):
            left -= 1
            if left <= 0:
                return True
    return False

# ---- LocalNode.cpp:133 isVBlockingInternal
def is_vblocking(q, nodes):
    t, vs, ins = q
    if t == 0:
        return False
    left = 1 + len(vs) + len(ins) - t
    for v in vs:
        if v in nodes:
            left -= 1
            if left <= 0:
                return True
    for inner in ins:
        if is_vblocking(inner, nodes):
            left -= 1
            if left <= 0:
                return True
    return False

# ---- LocalNode.cpp:199 isQuorum (fixpoint), qmap: node -> qset
def is_quorum_local(local_q, qmap, nodes):
    p = [n for n in nodes]
    while True:
        cnt = len(p)
        p = [n for n in p if qmap.get(n) is not None and is_slice(qmap[n], p)]
        if cnt == len(p):
            break
    return is_slice(local_q, p), p

# global definition (whitepaper): U nonempty, every member has slice in U
def is_quorum_global(qmap, U):
    return len(U) > 0 and all(is_slice(qmap[n], U) for n in U)

def all_nodes(q):
    t, vs, ins = q
    out = list(vs)
    for i in ins:
        out += all_nodes(i)
    return out

def enumerate_quorums(qmap):
    names = sorted(qmap)
    res = []
    for k in range(1, len(names) + 1):
        for U in combinations(names, k):
            if is_quorum_global(qmap, set(U)):
                res.append(frozenset(U))
    return res

def minimal(sets):
    return [s for s in sets if not any(o < s for o in sets)]

def min_vblocking(q, universe):
    res = []
    for k in range(1, len(universe) + 1):
        for B in combinations(sorted(universe), k):
            if is_vblocking(q, set(B)) and not any(set(r) <= set(B) for r in res):
                res.append(B)
    return res

# ---- SCPDriver.cpp:22 computeWeight + :149 getNodeWeight
def compute_weight(m, total, threshold):
    # bigDivideUnsigned(res, m, threshold, total, ROUND_UP): ceil(m*threshold/total)
    return -(-(m * threshold) // total)

def get_node_weight(node, q, is_local=False):
    if is_local:
        return UINT64_MAX
    t, vs, ins = q
    n = t
    d = len(ins) + len(vs)
    for v in vs:
        if v == node:
            return compute_weight(UINT64_MAX, d, n)
    for inner in ins:
        w = get_node_weight(node, inner)
        if w:
            return compute_weight(w, d, n)
    return 0

# ---- QuorumSetUtils.cpp:136 normalizeQSetSimplify (+ sắp xếp lại, đơn giản hóa bằng repr)
def normalize(q, remove=None):
    t, vs, ins = q
    vs = list(vs)
    if remove is not None:
        k = vs.count(remove)
        vs = [v for v in vs if v != remove]
        t -= k
    new_ins = []
    for inner in ins:
        ni = normalize(inner, remove)
        if ni[0] == 1 and len(ni[1]) == 1 and len(ni[2]) == 0:
            vs.append(ni[1][0])
        else:
            new_ins.append(ni)
    if t == 1 and len(vs) == 0 and len(new_ins) == 1:
        return new_ins[0]
    return (t, sorted(vs), sorted(new_ins, key=repr))

# ---- QuorumSetUtils.cpp:57 checkSanity
def is_sane(q, extra=True, depth=0, seen=None, cnt=None):
    if seen is None:
        seen, cnt = set(), [0]
        ok, err = is_sane(q, extra, 0, seen, cnt)
        if ok and not (1 <= cnt[0] <= 1000):
            return False, "Total number of nodes in a quorum must be within 1 and 1000"
        return ok, err
    if depth > 4:
        return False, "Maximum quorum nesting level exceeded"
    t, vs, ins = q
    if t < 1:
        return False, "Threshold must be greater than 0"
    tot = len(vs) + len(ins)
    vbs = tot - t + 1
    cnt[0] += len(vs)
    if t > tot:
        return False, "Threshold exceeds total number of entries"
    if extra and t < vbs:
        return False, "Threshold is lower than the v-blocking size (< 51%)."
    for v in vs:
        if v in seen:
            return False, "Duplicate node found in quorum configuration"
        seen.add(v)
    for i in ins:
        ok, err = is_sane(i, extra, depth + 1, seen, cnt)
        if not ok:
            return False, err
    return True, None

# ---- Config.cpp:89 computeDefaultThreshold
def default_threshold(q, level):
    t, vs, ins = q
    top = len(vs) + len(ins)
    if top == 0:
        return 0
    if level == "SIMPLE_MAJORITY" and not ins:
        return top - (top - 1) // 2
    if level == "ALL_REQUIRED":
        return top
    return top - (top - 1) // 3

# ---- Config.cpp:649 loadQset threshold from THRESHOLD_PERCENT
def percent_threshold(entries, pct=67):
    return 1 + ((entries * pct - 1) // 100)

# ---- Config.cpp:2684 generateQuorumSetHelper / :2744 generateQuorumSet
QUAL = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
def gen_helper(vals, i, cur):
    ret_ins = []
    while i < len(vals) and vals[i][2] == cur:
        dom = vals[i][1]
        j = i
        members = []
        while j < len(vals) and vals[j][1] == dom:
            members.append(vals[j][0]); j += 1
        if len(members) < 3 and cur >= 2:
            raise ValueError("Critical and High quality validators must have redundancy of at least 3")
        inner = (0, members, [])
        inner = (default_threshold(inner, "SIMPLE_MAJORITY"), members, [])
        ret_ins.append(inner)
        i = j
    if i < len(vals):
        low = gen_helper(vals, i, vals[i][2])
        ret_ins.append(low)
    level = "ALL_REQUIRED" if cur == 3 else "BYZANTINE_FAULT_TOLERANCE"
    ret = (0, [], ret_ins)
    return (default_threshold(ret, level), [], ret_ins)

def generate_qset(validators):
    # validators: (name, home_domain, quality_str)
    v = [(n, d, QUAL[q]) for (n, d, q) in validators]
    v.sort(key=lambda e: (-e[2], e[1]))
    return normalize(gen_helper(v, 0, 3))
