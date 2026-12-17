"""Phần dùng chung cho các script trích nguồn của sách "Stellar chuyên sâu".

Bảng kho, cách tìm thư mục mã nguồn, cách bỏ chú thích theo ngôn ngữ và danh sách
tệp chương. Không chạy trực tiếp tệp này.

Thư mục:
    SACH_GOC       gốc của sách (mặc định: hai cấp trên thư mục chứa tệp này, tức là
                   thư mục cha của code/)
    STELLAR_NGUON  thư mục chứa năm kho stellar-core, rs-soroban-env, rs-soroban-sdk,
                   stellar-protocol, stellar-docs (mặc định: $SACH_GOC/code-stellar)
    STELLAR_PYSDK  thư mục chứa gói stellar_sdk 17.0.2 đã cài (mặc định: site-packages của
                   $SACH_GOC/../stellar-tools/pyenv); tệp .py trùng bản trên GitHub
"""
import glob, os, re, sys

GOC = os.path.abspath(os.environ.get("SACH_GOC") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
NGUON = os.path.abspath(os.environ.get("STELLAR_NGUON") or os.path.join(GOC, "code-stellar"))
CORE = os.path.join(NGUON, "stellar-core")
PYSDK = os.path.abspath(os.environ.get("STELLAR_PYSDK") or os.path.join(
    GOC, "..", "stellar-tools", "pyenv", "lib", "python3.12", "site-packages"))

# kho -> (thư mục gốc, các mẫu tệp được dò tự động, các tiền tố đường dẫn bỏ qua).
# Tên kho khớp với các macro \nguonma@<kho> trong preamble.tex.
# Tệp .x của XDR thuộc submodule stellar-xdr: kho xdr, đường dẫn tính từ gốc submodule.
REPOS = {
    "core": (CORE, ["src/**/*.cpp", "src/**/*.h", "src/rust/src/**/*.rs", "lib/util/*.cpp", "lib/util/*.h"],
             ("src/protocol-curr/", "src/protocol-next/", "src/rust/soroban/", "src/testdata/")),
    "xdr": (os.path.join(CORE, "src/protocol-curr/xdr"), ["*.x"], ()),
    "env": (os.path.join(NGUON, "rs-soroban-env"), ["**/*.rs", "**/*.toml", "soroban-env-common/env.json"], ()),
    "sdk": (os.path.join(NGUON, "rs-soroban-sdk"), ["**/*.rs", "**/*.toml"], ("tests-expanded/",)),
    "proto": (os.path.join(NGUON, "stellar-protocol"), ["core/*.md", "ecosystem/*.md"], ()),
    "docs": (os.path.join(NGUON, "stellar-docs"), ["**/*.md", "**/*.mdx"], ()),
    "pysdk": (PYSDK, ["stellar_sdk/sep/*.py"], ()),
    "sach": (os.path.join(GOC, "code"),
             ["**/*.rs", "**/*.py", "**/*.cpp", "**/*.h", "**/*.x", "**/*.toml", "**/*.json", "**/*.sh"],
             ("thuchanh/", "phuluc/")),
}
BO_THU_MUC = {"target", "node_modules", ".git", "test_snapshots", "ket-qua", "__pycache__"}

# Ngôn ngữ của khối minted. XDR không có lexer riêng: sách viết khối XDR bằng
# \begin{minted}{c} (lexer C tô đúng struct/union/enum/switch/case; chỉ dòng %#include
# bị tô lỗi, nên không trích dòng đó). Vì mã C++ của stellar-core luôn dùng cpp,
# khối c được hiểu là XDR.
# ngôn ngữ -> (dấu chú thích dòng, có chú thích khối /* */, các dấu nháy, # chỉ là chú thích ở đầu từ)
LANG = {
    "cpp": ("//", True, "\"'", False),
    "c": ("//", True, "\"", False),        # XDR
    "rust": ("//", True, "\"", False),     # không coi ' là nháy vì vòng đời 'a
    "python": ("#", False, "\"'", False),
    "bash": ("#", False, "\"'", True),
    "toml": ("#", False, "\"'", False),
    "json": (None, False, "\"", False),
}
ALIAS = {"c++": "cpp", "rs": "rust", "sh": "bash", "shell": "bash", "xdr": "c", "py": "python", "python3": "python"}
# ngôn ngữ -> các kho được dò, kho đầu được ưu tiên khi hai kho khớp như nhau
LANG_REPOS = {
    "cpp": ("core", "sach"),
    "c": ("xdr", "sach", "proto"),
    "rust": ("env", "sdk", "core", "sach", "proto", "docs"),
    "python": ("sach", "pysdk", "docs"),
    "bash": ("sach", "docs"),
    "toml": ("sach", "env", "sdk", "docs"),
    "json": ("sach", "env", "docs"),
}
EXT = {".cpp": "cpp", ".h": "cpp", ".hpp": "cpp", ".x": "c", ".rs": "rust", ".py": "python",
       ".sh": "bash", ".toml": "toml", ".json": "json"}
MARK = {"//": "// ...", "#": "# ...", None: "..."}


def lang_of(name):
    name = name.lower()
    name = ALIAS.get(name, name)
    return name if name in LANG else None


def root(repo):
    return REPOS[repo][0]


def files(repo):
    """Các tệp được dò tự động của một kho: [(đường dẫn tương đối, đường dẫn đầy đủ)]."""
    base, pats, skip = REPOS[repo]
    seen = set()
    for pat in pats:
        for path in sorted(glob.glob(os.path.join(base, pat), recursive=True)):
            rel = os.path.relpath(path, base).replace(os.sep, "/")
            if rel in seen or rel.startswith(skip) or BO_THU_MUC & set(rel.split("/")[:-1]):
                continue
            seen.add(rel)
            yield rel, path


def is_test(rel):
    parts = rel.split("/")
    return any(p in ("test", "tests") for p in parts[:-1]) or re.search(r"(Tests?\.cpp|_test\.rs)$", rel) is not None


def strip(line, lang, in_block=False):
    """Bỏ chú thích của một dòng theo ngôn ngữ, giữ nguyên chuỗi trong dấu nháy.

    Trả về (mã còn lại, đang ở trong chú thích khối /* */ sau dòng này hay không)."""
    cmt, block, quotes, word_start = LANG[lang]
    out, quote, i, n = [], "", 0, len(line)
    while i < n:
        c = line[i]
        if in_block:
            if line.startswith("*/", i):
                in_block = False
                out.append(" ")
                i += 2
                continue
            i += 1
            continue
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(line[i + 1])
                i += 1
            elif c == quote:
                quote = ""
        elif c in quotes:
            quote = c
            out.append(c)
        elif block and line.startswith("/*", i):
            in_block = True
            i += 2
            continue
        elif cmt and line.startswith(cmt, i) and not (word_start and i > 0 and not line[i - 1].isspace()):
            break
        else:
            out.append(c)
        i += 1
    return "".join(out), in_block


def norm(line, lang, in_block=False):
    """Mã của một dòng, khoảng trắng gộp lại: (chuỗi, trạng thái chú thích khối)."""
    s, in_block = strip(line.replace("\t", " "), lang, in_block)
    return re.sub(r"\s+", " ", s).strip(), in_block


BOILER = ("use ", "pub use ", "mod ", "pub mod ", "extern crate", "#include", "%#include", "namespace ",
          "import ", "from ", "#[", "#![", "using namespace", "#pragma", "#!/")


def significant(s):
    """Dòng đủ đặc trưng để dò: không phải dòng khuôn mẫu tệp nào cũng có."""
    if s.startswith(BOILER) or "SPDX-License" in s:
        return False
    return len(s) >= 10 and "..." not in s and not re.fullmatch(r"[{}()\[\];,: ]*", s)


def chapters(args):
    """Các tệp chương: tham số dòng lệnh nếu có, mặc định chapters/chN/main.tex theo thứ tự N."""
    paths = [a for a in args if not a.startswith("--")]
    if paths:
        return [os.path.abspath(p) for p in paths]
    found = glob.glob(os.path.join(GOC, "chapters", "ch*", "main.tex"))
    key = lambda p: int(re.search(r"ch(\d+)", os.path.basename(os.path.dirname(p))).group(1))
    return sorted((p for p in found if re.fullmatch(r"ch\d+", os.path.basename(os.path.dirname(p)))), key=key)


def chapter_no(path):
    m = re.fullmatch(r"ch(\d+)", os.path.basename(os.path.dirname(path)))
    return int(m.group(1)) if m else None


def short(path):
    """Tên tệp chương để in: tương đối với gốc sách nếu nằm trong sách."""
    rel = os.path.relpath(path, GOC)
    return path if rel.startswith("..") else rel


def check_roots(repos):
    for r in repos:
        if not os.path.isdir(root(r)):
            print(f"thiếu thư mục kho {r}: {root(r)} (đặt STELLAR_NGUON hoặc SACH_GOC)", file=sys.stderr)
