"""Gắn nguồn cho các khối mã trích trong các chương: tìm mỗi khối minted (cpp, rust, c cho
XDR, python, bash, toml, json) trong các kho mã ở đúng phiên bản của sách và chèn ngay sau
khối một dòng

    \\nguonma{kho}{đường dẫn}{dòng bắt đầu}

Chạy từ bất kỳ đâu (gốc sách lấy theo vị trí tệp này hoặc biến SACH_GOC):

    python3 code/phuluc/nguonma.py                 # chèn hoặc cập nhật trong chapters/chN/main.tex
    python3 code/phuluc/nguonma.py --kiem          # chỉ báo cáo, không sửa tệp
    python3 code/phuluc/nguonma.py tep.tex ...     # chỉ xử lý các tệp nêu tên

Dòng \\nguonma cũ ngay sau một khối được thay bằng kết quả mới, nên chạy lại được sau khi
đổi phiên bản mã nguồn hoặc sửa nội dung chương. Khối không tìm được nguồn giữ nguyên dòng
cũ (nếu có) và được liệt kê ở cuối. Cũng cập nhật số dòng của \\nguonalg và \\nguondn theo
dấu hiệu ghi trong lệnh."""
import collections, os, re, sys

sys.dont_write_bytecode = True  # không để lại __pycache__ trong kho mã của sách
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kho import (REPOS, LANG, LANG_REPOS, EXT, lang_of, root, files, is_test, norm, significant,
                 chapters, chapter_no, short, check_roots)

CHECK = "--kiem" in sys.argv

# Khối bị rút gọn, ngắt dòng lại, ghép từ nhiều tệp hoặc có dòng quá ngắn để dò tự động:
# (số chương hoặc None cho mọi tệp, đoạn văn bản có trong khối) ->
#     [(kho, tệp, dấu hiệu tìm dòng, độ dời so với dòng chứa dấu hiệu)]
# Ví dụ:
#     (8, "void\nBallotProtocol::bumpToBallot("): [("core", "src/scp/BallotProtocol.cpp", "BallotProtocol::bumpToBallot(", -1)],
TAY = {
    # Dòng đầu (if ... V_10) trùng với processSeqNum ở phía trên cùng tệp.
    (4, "in older versions, the account's sequence number is updated when"): [
        ("core", "src/transactions/TransactionFrame.cpp",
         "in older versions, the account's sequence number is updated when", 0)],
    # Dòng đầu "static bool" trùng với exchangeWithPool bản sổ cái.
    (5, "shouldConvertWithOffers(std::optional<ExchangedQuantities> const& poolExchange,"): [
        ("core", "src/transactions/OfferExchange.cpp",
         "shouldConvertWithOffers(std::optional<ExchangedQuantities> const& poolExchange,", -1)],
    # Dòng đầu "HmacSha256Key" trùng với getSharedKey ở phía trên cùng tệp.
    (6, "PeerAuth::getSendingMacKey(Curve25519Public const& remotePublic,"): [
        ("core", "src/overlay/PeerAuth.cpp",
         "PeerAuth::getSendingMacKey(Curve25519Public const& remotePublic,", -1)],
    # Phần đầu thân isQuorum trùng với isVBlocking (bản nhận map) ngay phía trên.
    (7, "auto qSetPtr = qfun(map.find(nodeID)->second->getStatement());"): [
        ("core", "src/scp/LocalNode.cpp", "LocalNode::isQuorum(", 7)],
    # Dòng mã đầu "for (auto const& v : nom.votes)" trùng với applyAll ở phía trên.
    (8, "// attempts to promote some of the votes to accepted"): [
        ("core", "src/scp/NominationProtocol.cpp",
         "// attempts to promote some of the votes to accepted", 0)],
    # Dòng đầu "mRoundNumber++;" trùng với updateRoundLeaders ở phía trên.
    (8, "mRoundNumber, /*isNomination=*/true);"): [
        ("core", "src/scp/NominationProtocol.cpp",
         "std::chrono::milliseconds timeout = mSlot.getSCPDriver().computeTimeout(", -3)],
    # Dòng đầu (boundaries = ...) trùng với attemptAcceptCommit ở phía trên.
    (8, "throwIfValueInvalidForConfirmCommit(c.value);"): [
        ("core", "src/scp/BallotProtocol.cpp",
         "BallotProtocol::setConfirmCommit(SCPBallot const& c, SCPBallot const& h)", -21)],
    # Dòng đầu "for (auto const& stage : stages)" trùng với vòng kiểm số cụm ở phía trên.
    (9, "UnorderedSet<LedgerKey> stageReadOnlyKeys;"): [
        ("core", "src/herder/TxSetFrame.cpp", "UnorderedSet<LedgerKey> stageReadOnlyKeys;", -2)],
    # Khối chỉ gồm chú thích (tám bước cam kết).
    (9, "// 1. Queue any history-checkpoint, _within_ the current"): [
        ("core", "src/ledger/LedgerManagerImpl.cpp",
         "// 1. Queue any history-checkpoint, _within_ the current", 0)],
}
da_dung = set()
DU_PHONG = ("proto", "docs")  # kho tài liệu: chỉ dò khi các kho mã không khớp đủ

_index = {}  # (kho, ngôn ngữ) -> {dòng chuẩn hóa: [(tệp, số dòng)]}
_lines = {}  # (kho, tệp) -> các dòng của tệp


def read(repo, rel):
    key = (repo, rel)
    if key not in _lines:
        with open(os.path.join(root(repo), rel), encoding="utf8", errors="replace") as fh:
            _lines[key] = fh.read().split("\n")
    return _lines[key]


def index(repo, lang):
    """Chỉ mục dòng -> vị trí của một kho, dựng khi cần lần đầu."""
    key = (repo, lang)
    if key in _index:
        return _index[key]
    idx = collections.defaultdict(list)
    for rel, path in files(repo):
        ext = os.path.splitext(rel)[1]
        if EXT.get(ext) != lang and ext not in (".md", ".mdx"):
            continue  # tệp markdown được dò với mọi ngôn ngữ vì chứa khối mã đủ loại
        try:
            lines = read(repo, rel)
        except OSError:
            continue
        blk = False
        for n, line in enumerate(lines, 1):
            s, blk = norm(line, lang, blk)
            if significant(s):
                idx[s].append((rel, n))
    _index[key] = idx
    return idx


def back_up(block, first_sig, repo, f, p):
    """Dời dòng bắt đầu lên khi các dòng của khối trước dòng khớp đầu tiên (chú thích,
    thuộc tính #[...], kiểu trả về) cũng có nguyên văn ngay phía trên trong tệp nguồn."""
    src = read(repo, f)
    q = p - 1  # chỉ số (từ 0) của dòng khớp trong tệp
    for line in reversed(block[:first_sig]):
        t = line.strip()
        if not t:
            continue
        k = q - 1
        while k >= 0 and not src[k].strip():
            k -= 1
        if k < 0 or src[k].strip() != t:
            break
        q = k
    return q + 1


def locate(block, lang):
    normed, blk = [], False
    for l in block:
        s, blk = norm(l, lang, blk)
        normed.append(s)
    sig = [s for s in normed if significant(s)]
    if len(sig) < 2:
        return None, sig
    best = None
    for repo in LANG_REPOS[lang]:
        if not os.path.isdir(root(repo)):
            continue
        if repo in DU_PHONG and best and best[4] == len(set(sig)):
            continue  # đã khớp đủ trong kho mã, khỏi dựng chỉ mục của kho tài liệu (chậm)
        idx = index(repo, lang)
        per_file = collections.Counter()
        for s in sorted(set(sig)):  # thứ tự cố định, để các lần chạy cho cùng kết quả
            for f in sorted({f for f, _ in idx.get(s, [])}):
                per_file[f] += 1
        for f, cnt in per_file.most_common(5):
            # vị trí bắt đầu: lần xuất hiện của dòng khớp đầu tiên có nhiều dòng sau đó nằm gần nhất
            first = next(s for s in sig if any(g == f for g, _ in idx.get(s, [])))
            cand = [n for g, n in idx[first] if g == f]
            others = [[n for g, n in idx.get(s, []) if g == f] for s in set(sig)]
            score, start = max((sum(any(p <= n <= p + 400 for n in o) for o in others), -p) for p in cand)
            key = (score, repo == LANG_REPOS[lang][0], not is_test(f))
            if best is None or key > best[0]:
                best = (key, repo, f, -start, score, normed.index(first))
    if best is None:
        return None, sig
    _, repo, f, start, score, at = best
    if score < max(2, (len(set(sig)) + 1) // 2):
        return None, sig
    return (repo, f, back_up(block, at, repo, f, start), score, len(set(sig))), sig


def find_mark(lines, mark):
    """Số dòng (từ 1) đầu tiên chứa dấu hiệu; ưu tiên chỗ dấu hiệu không bị nối thêm chữ
    (dấu hiệu "struct TrustLineEntry" không khớp "struct TrustLineEntryExtensionV2")."""
    whole = re.compile(re.escape(mark) + (r"(?!\w)" if re.search(r"\w$", mark) else ""))
    plain = None
    for n, line in enumerate(lines, 1):
        if mark in line:
            if whole.search(line):
                return n
            plain = plain or n
    return plain


def manual(ch, block):
    text = "\n".join(block)
    for (c, mark), srcs in TAY.items():
        if (c is not None and c != ch) or mark not in text:
            continue
        da_dung.add((c, mark))
        res = []
        for repo, f, m, d in srcs:
            n = find_mark(read(repo, f), m)
            if n:
                res.append((repo, f, n + d))
            else:
                print(f"không tìm được dấu hiệu: ch{ch} {f} {m}", file=sys.stderr)
        return res
    return None


begin = re.compile(r"\\begin\{minted\}(?:\[[^\]]*\])?\{([\w+]+)\}")
tag = re.compile(r"^\s*\\nguonma(?:tiep)?\{[^}]*\}\{[^}]*\}\{\d+\}\s*$")
alg = re.compile(r"\\(nguonalg|nguondn)\{(\w+)\}\{([^}]*)\}\{([^}]*)\}\{(\d+)\}")
total = found = nalg = 0
missing = []
paths = chapters(sys.argv[1:])
check_roots(REPOS)
for path in paths:
    ch, name = chapter_no(path), short(path)
    with open(path, encoding="utf8") as fh:
        old_text = fh.read()
    lines = old_text.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = begin.search(lines[i])
        out.append(lines[i])
        lang = lang_of(m.group(1)) if m else None
        if not lang:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and "\\end{minted}" not in lines[j]:
            out.append(lines[j])
            j += 1
        if j == len(lines):
            print(f"{name}:{i + 1}: khối minted không có \\end{{minted}}", file=sys.stderr)
            break
        out.append(lines[j])
        k = j + 1
        old_tags = []
        while k < len(lines) and tag.match(lines[k]):
            old_tags.append(lines[k])
            k += 1
        total += 1
        block = lines[i + 1:j]
        tay = manual(ch, block)
        if tay:
            found += 1
            for thu_tu, (repo, f, start) in enumerate(tay):
                lenh = "nguonmatiep" if thu_tu else "nguonma"
                out.append(f"\\{lenh}{{{repo}}}{{{f}}}{{{start}}}")
                if CHECK:
                    print(f"{name}:{i + 1:5d} {repo:5} {f}:{start}  (ánh xạ tay)")
        else:
            loc, sig = locate(block, lang)
            if loc:
                found += 1
                repo, f, start, score, n = loc
                out.append(f"\\nguonma{{{repo}}}{{{f}}}{{{start}}}")
                if CHECK:
                    print(f"{name}:{i + 1:5d} {repo:5} {f}:{start}  ({score}/{n} dòng khớp)")
            else:
                out.extend(old_tags)
                missing.append((name, i + 1, lang, sig[0] if sig else "(khối quá ngắn)", bool(old_tags)))
        i = k
    text = "\n".join(out)

    # Giả mã và bảng: \nguonalg|\nguondn{kho}{tệp}{dấu hiệu}{dòng}. Tìm lại dòng đầu tiên chứa
    # dấu hiệu và cập nhật số dòng.
    def fix(m):
        global nalg
        cmd, repo, f, mark, old = m.groups()
        key = mark.replace("\\_", "_").replace("\\#", "#").replace("\\&", "&").replace("\\%", "%")
        if repo not in REPOS:
            print(f"{name}: kho lạ {repo} trong \\{cmd}", file=sys.stderr)
            return m.group(0)
        try:
            src = read(repo, f)
        except OSError:
            print(f"{name}: không mở được {repo}/{f}", file=sys.stderr)
            return m.group(0)
        n = find_mark(src, key)
        if n:
            nalg += 1
            if str(n) != old:
                print(f"{name}: {f} {mark}: dòng {old} -> {n}", file=sys.stderr)
            return "\\" + cmd + "{" + repo + "}{" + f + "}{" + mark + "}{" + str(n) + "}"
        print(f"không tìm được dấu hiệu: {name} {f} {mark}", file=sys.stderr)
        return m.group(0)

    text = alg.sub(fix, text)
    if text != old_text and not CHECK:
        with open(path, "w", encoding="utf8") as fh:
            fh.write(text)
for k in TAY:
    if k not in da_dung:
        print(f"ánh xạ tay không dùng tới: {k}", file=sys.stderr)
print(f"{nalg} giả mã/bảng có dòng nguồn", file=sys.stderr)
print(f"{found}/{total} khối có nguồn ({len(paths)} tệp)", file=sys.stderr)
for name, n, lang, first, kept in missing:
    note = " [giữ dòng nguồn cũ]" if kept else ""
    print(f"không tìm được: {name}:{n} ({lang}) {first[:70]}{note}", file=sys.stderr)
