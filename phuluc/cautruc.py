"""Sinh bảng tra cấu trúc dữ liệu: với mỗi kiểu XDR (struct, union, enum, typedef), lớp C++
hoặc kiểu Rust mà sách trích, liên kết hoặc nhắc tên, ghi nơi định nghĩa và các mục của sách.

    python3 code/phuluc/cautruc.py > chapters/<phụ lục>/cautruc.tex
    python3 code/phuluc/cautruc.py --chi-nguon     # chỉ lấy theo \\nguonma, bỏ tên trong \\texttt
    python3 code/phuluc/cautruc.py tep.tex ...     # chỉ quét các tệp nêu tên

Hai nguồn:
  1. Các dòng \\nguonma, \\nguonmatiep, \\nguondn trong chương: định nghĩa nằm ở dòng ghi hoặc
     tối đa ba dòng sau (bỏ qua chú thích, thuộc tính #[...]); kho bất kỳ.
  2. Tên trong \\texttt{} (ngoài khối minted) trùng tên một định nghĩa ở cột đầu của các tệp
     .x trong kho xdr. Đây là nguồn chính của bảng tra XDR.

Mỗi dòng ra có bốn cột: tên & loại & nơi định nghĩa & tối đa ba \\ref mục."""
import collections, os, re, sys

sys.dont_write_bytecode = True  # không để lại __pycache__ trong kho mã của sách
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kho import REPOS, root, files, chapters, short, check_roots

CHI_NGUON = "--chi-nguon" in sys.argv
NAME = {"core": "stellar-core", "xdr": "stellar-xdr", "env": "rs-soroban-env", "sdk": "rs-soroban-sdk",
        "proto": "stellar-protocol", "docs": "stellar-docs", "sach": "mã của sách"}

# Định nghĩa theo đuôi tệp: trả về (loại, tên)
xdr_decl = re.compile(r"^(struct|union|enum)\s+(\w+)")
xdr_typedef = re.compile(r"^typedef\s+[^;]*?(\w+)\s*(?:\[[^\]]*\]|<[^>]*>)?\s*;")
cpp_decl = re.compile(r"^\s*(?:template\s*<.*>\s*)?(class|struct|enum class|enum)\s+(\w+)(?:\s+final)?\s*(?::(?!:)|\{|$)")
rs_decl = re.compile(r"^\s*(?:pub(?:\([\w:]+\))?\s+)?(struct|enum|trait|union)\s+(\w+)")


def decl(line, ext):
    if ext == ".x":
        m = xdr_decl.match(line)
        if m:
            return m.group(1), m.group(2)
        m = xdr_typedef.match(line)
        return ("typedef", m.group(1)) if m else None
    if ext in (".h", ".cpp", ".hpp"):
        m = cpp_decl.match(line)
        return (m.group(1).replace("enum class", "enum"), m.group(2)) if m and not line.rstrip().endswith(";") else None
    if ext == ".rs":
        m = rs_decl.match(line)
        return (m.group(1), m.group(2)) if m else None
    return None


# Mọi định nghĩa XDR: tên -> (loại, tệp, dòng)
xdr = {}
check_roots(["xdr"])
for rel, path in files("xdr"):
    with open(path, encoding="utf8") as fh:
        for n, line in enumerate(fh, 1):
            d = decl(line, ".x")
            if d and d[1] not in xdr:
                xdr[d[1]] = (d[0], rel, n)

ref = re.compile(r"\\(nguonma|nguonmatiep|nguondn)\{(\w+)\}\{([^}]*)\}(?:\{[^}]*\})?\{(\d+)\}")
tt = re.compile(r"\\texttt\{((?:[^{}]|\\[{}])*)\}")
found = collections.OrderedDict()  # tên -> {"kind": loại, "src": {(kho, tệp, dòng)}, "sec": [nhãn]}
src_cache = {}


def add(name, kind, src, label):
    e = found.setdefault(name, {"kind": kind, "src": set(), "sec": []})
    e["src"].add(src)
    if label and label not in e["sec"]:
        e["sec"].append(label)


for path in chapters(sys.argv[1:]):
    label, in_code = None, False
    with open(path, encoding="utf8") as fh:
        for line in fh:
            m = re.search(r"\\label\{(sec:[^}]+)\}", line)
            if m:
                label = m.group(1)
            for cmd, repo, rel, n in ref.findall(line):
                if repo not in REPOS:
                    continue
                key = (repo, rel)
                if key not in src_cache:
                    try:
                        with open(os.path.join(root(repo), rel), encoding="utf8", errors="replace") as sf:
                            src_cache[key] = sf.read().split("\n")
                    except OSError:
                        print(f"{short(path)}: không mở được {repo}/{rel}", file=sys.stderr)
                        src_cache[key] = []
                src = src_cache[key]
                ext = os.path.splitext(rel)[1]
                n = int(n)
                # dòng ghi là dòng đầu của khối; định nghĩa có thể nằm ngay sau vài dòng chú thích
                for k in range(n - 1, min(n + 3, len(src))):
                    d = decl(src[k], ext)
                    if d:
                        add(d[1], d[0], (repo, rel, k + 1), label)
                        break
            if "\\begin{minted}" in line:
                in_code = True
            if "\\end{minted}" in line:
                in_code = False
                continue
            if in_code or CHI_NGUON or label is None:
                continue
            for raw in tt.findall(line):
                tok = raw.replace("\\_", "_").replace("\\allowbreak", "").replace("\\-", "").strip()
                if tok in xdr:
                    kind, rel, n = xdr[tok]
                    add(tok, kind, ("xdr", rel, n), label)


def brk(s):
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "\x00", s).replace("_", "\\_")
    s = s.replace("/", "/\\allowbreak ").replace(".", ".\\allowbreak ").replace("\\_", "\\_\\allowbreak ")
    return s.replace("\x00", "\\allowbreak ")


print("% Sinh tự động bởi code/phuluc/cautruc.py; không sửa bằng tay.")
for name in sorted(found, key=str.lower):
    e = found[name]
    links = " \\newline ".join(
        f"{NAME[r]}: \\malk{{{r}}}{{{p}}}{{{n}}}{{\\texttt{{{brk(p)}:{n}}}}}" for r, p, n in sorted(e["src"]))
    secs = ", ".join(f"\\ref{{{l}}}" for l in e["sec"][:3])
    print(f"\\texttt{{{brk(name)}}} & {e['kind']} & {links} & {secs} \\\\")
print(f"% {len(found)} cấu trúc ({len(xdr)} định nghĩa XDR đã đọc)", file=sys.stderr)
