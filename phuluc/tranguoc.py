"""Sinh bảng tra từ mã nguồn về sách: từ hàm, phương thức hoặc kiểu của stellar-core (C++,
cùng phần Rust trong src/rust), rs-soroban-env và rs-soroban-sdk tới nơi định nghĩa và các
mục của sách nhắc tới.

    python3 code/phuluc/tranguoc.py > chapters/<phụ lục>/bang.tex
    python3 code/phuluc/tranguoc.py tep.tex ...   # chỉ quét các tệp nêu tên

Một tên trong \\texttt{} (ngoài khối minted, sau \\label{sec:...} đầu tiên) được đưa vào bảng
khi xác định được đúng một định nghĩa trong ba kho:
  - tên có kiểu nhận: Lớp::hàm (C++), Kiểu::hàm hoặc Kiểu.hàm (Rust); chỉ hai thành phần cuối
    của một đường dẫn dài được dùng;
  - tên trần chỉ được định nghĩa một lần trong cả ba kho (không kể kiểm thử), dài từ 4 ký tự
    và có chữ hoa hoặc dấu _ (để tránh từ thông thường).
Kiểu XDR (struct, union, enum) không nằm ở đây mà ở bảng của cautruc.py.

Mỗi dòng ra có ba cột: tên & liên kết tới tệp:dòng & tối đa ba \\ref mục."""
import collections, os, re, sys

sys.dont_write_bytecode = True  # không để lại __pycache__ trong kho mã của sách
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kho import files, is_test, chapters, check_roots

KHO = ("core", "env", "sdk")
TIENTO = {"core": "", "env": "rs-soroban-env/", "sdk": "rs-soroban-sdk/"}  # như \nguonma@tt@<kho>
BO = ("soroban-test-wasms/", "soroban-fuzz-targets/", "soroban-bench-utils/", "soroban-synth-wasm/")
NOT_FUNC = {"if", "for", "while", "switch", "return", "sizeof", "TEST_CASE", "SECTION", "REQUIRE", "CHECK"}

cpp_method = re.compile(r"^(?:[\w:<>,*& ]+[ *&])?(\w+)(?:<[^>]*>)?::(~?\w+)\s*\((?!.*;\s*$)")
cpp_free = re.compile(r"^([a-z]\w*)\s*\((?!.*;\s*$)")
cpp_type = re.compile(r"^(?:class|struct)\s+(\w+)(?:\s+final)?\s*(?::|\{|$)")
rs_fn = re.compile(r"^(\s*)(?:pub(?:\([\w:]+\))?\s+)?(?:(?:const|async|unsafe|extern\s+\"[^\"]*\")\s+)*fn\s+(\w+)")
rs_impl = re.compile(r"^(\s*)(?:unsafe\s+)?impl\b(?:\s*<.*?>)?\s+(?:[\w:]+(?:<.*?>)?\s+for\s+)?&?(?:'\w+\s+)?([\w:]+)")
rs_type = re.compile(r"^\s*(?:pub(?:\([\w:]+\))?\s+)?(struct|enum|trait|type|union)\s+(\w+)")

defs = collections.defaultdict(list)  # tên -> [(kiểu nhận hoặc '', kho, tệp, dòng)]
check_roots(KHO)
for repo in KHO:
    for rel, path in files(repo):
        if is_test(rel) or rel.startswith(BO):
            continue
        ext = os.path.splitext(rel)[1]
        if ext not in (".cpp", ".h", ".rs"):
            continue
        with open(path, encoding="utf8", errors="replace") as fh:
            lines = fh.read().split("\n")
        impls = []  # [(thụt lề, kiểu)] của các khối impl đang mở
        for n, line in enumerate(lines, 1):
            if ext == ".rs":
                while impls and re.match(r"^" + impls[-1][0] + r"\}", line):
                    impls.pop()
                m = rs_impl.match(line)
                if m and line.rstrip().endswith("{"):
                    impls.append((m.group(1), m.group(2).split("::")[-1]))
                    continue
                m = rs_fn.match(line)
                if m:
                    recv = next((t for ind, t in reversed(impls) if len(ind) < len(m.group(1))), "")
                    defs[m.group(2)].append((recv, repo, rel, n))
                    continue
                m = rs_type.match(line)
                if m:
                    defs[m.group(2)].append(("", repo, rel, n))
                continue
            m = cpp_type.match(line)
            if m:
                defs[m.group(1)].append(("", repo, rel, n))
                continue
            if ext != ".cpp":
                continue
            m = cpp_method.match(line)
            if m and m.group(2) not in NOT_FUNC:
                defs[m.group(2).lstrip("~")].append((m.group(1), repo, rel, n))
                continue
            m = cpp_free.match(line)
            if m and m.group(1) not in NOT_FUNC:
                defs[m.group(1)].append(("", repo, rel, n))


def resolve(tok):
    """Trả về (tên hiển thị, kho, tệp, dòng) hoặc None."""
    tok = re.sub(r"\(.*\)$", "", tok).strip(":.")
    parts = [p for p in re.split(r"::|\.", tok) if p]
    if not parts or not all(re.fullmatch(r"~?\w+", p) for p in parts):
        return None
    name = parts[-1].lstrip("~")
    if len(parts) >= 2:
        recv = parts[-2]
        c = [d for d in defs.get(name, []) if d[0] == recv]
        if len(c) == 1:
            return (f"{recv}::{name}", c[0][1], c[0][2], c[0][3])
        return None
    if len(name) < 4 or not (re.search(r"[A-Z_]", name)) or name.isupper():
        return None
    c = [d for d in defs.get(name, []) if d[0] != name]  # tên trần của lớp: bỏ hàm dựng Lớp::Lớp
    if len(c) == 1:
        recv, repo, rel, n = c[0]
        return ((f"{recv}::{name}" if recv else name), repo, rel, n)
    return None


tt = re.compile(r"\\texttt\{((?:[^{}]|\\[{}])*)\}")
found = {}  # tên hiển thị -> [kho, tệp, dòng, [nhãn mục theo thứ tự gặp]]
for path in chapters(sys.argv[1:]):
    label = None
    in_code = False
    with open(path, encoding="utf8") as fh:
        for line in fh:
            if "\\begin{minted}" in line:
                in_code = True
            if "\\end{minted}" in line:
                in_code = False
                continue
            if in_code:
                continue
            m = re.search(r"\\label\{(sec:[^}]+)\}", line)
            if m:
                label = m.group(1)
            if label is None:
                continue
            for raw in tt.findall(line):
                tok = raw.replace("\\_", "_").replace("\\allowbreak", "").replace("\\-", "").replace(" ", "")
                tok = tok.replace("\\textasciitilde{}", "~").replace("\\textasciitilde", "~")
                r = resolve(tok)
                if not r:
                    continue
                e = found.setdefault(r[0], [r[1], r[2], r[3], []])
                if label not in e[3]:
                    e[3].append(label)


def brk(s):  # cho phép ngắt dòng sau / . _ :: và giữa chữ thường với chữ hoa
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "\x00", s).replace("_", "\\_")
    s = s.replace("/", "/\\allowbreak ").replace(".", ".\\allowbreak ").replace("\\_", "\\_\\allowbreak ")
    return s.replace("::", "::\\allowbreak ").replace("\x00", "\\allowbreak ")


print("% Sinh tự động bởi code/phuluc/tranguoc.py; không sửa bằng tay.")
names = sorted(found, key=lambda k: (k.split("::")[-1].lower(), k.lower()))
for k in names:
    repo, rel, n, labels = found[k]
    refs = ", ".join(f"\\ref{{{l}}}" for l in labels[:3])
    print(f"\\texttt{{{brk(k)}}} & \\malk{{{repo}}}{{{rel}}}{{{n}}}{{\\texttt{{{brk(TIENTO[repo] + rel)}:{n}}}}} & {refs} \\\\")
print(f"% {len(names)} mục", file=sys.stderr)
