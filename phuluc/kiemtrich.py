"""Kiểm tra các khối mã trích có đúng nguyên văn hay không.

Với mỗi khối minted có dòng \\nguonma (và \\nguonmatiep) ngay sau, mọi dòng mã (bỏ chú thích
và khoảng trắng) phải xuất hiện liên tiếp trong tệp nguồn, theo đúng thứ tự. Được phép: ngắt
dòng khác, thụt lề khác, chú thích của sách, và dòng `// ...` hoặc `# ...` đánh dấu đoạn lược.

    python3 code/phuluc/kiemtrich.py               # chỉ báo cáo, mọi chapters/chN/main.tex
    python3 code/phuluc/kiemtrich.py --sua         # chèn dòng `// ...` ở chỗ lược chưa đánh dấu
    python3 code/phuluc/kiemtrich.py tep.tex ...   # chỉ kiểm các tệp nêu tên

Mỗi khai báo ở cột đầu, đứng sau một dòng trống (hoặc chỉ là chữ ký hàm), được tìm lại từ đầu
tệp, nên một khối có thể ghép nhiều hàm của cùng tệp. Chú thích của sách nêu tên tệp
(`// LedgerManagerImpl.cpp`) chuyển việc so khớp sang nguồn \\nguonmatiep có tên đó.
Mã thoát 1 khi có khối sai."""
import os, re, sys

sys.dont_write_bytecode = True  # không để lại __pycache__ trong kho mã của sách
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kho import REPOS, LANG, MARK, lang_of, root, strip as strip1, chapters, short

SUA = "--sua" in sys.argv


def strip(line, lang, in_block=False):
    """Mã của một dòng, không chú thích và không khoảng trắng."""
    s, in_block = strip1(line.rstrip("\n"), lang, in_block)
    return re.sub(r"\s+", "", s), in_block


def source(path, lang):
    """Mã của cả tệp, đã bỏ chú thích, kèm vị trí bắt đầu của từng dòng."""
    text, starts = [], []
    size, blk, doc = 0, False, False
    with open(path, encoding="utf8", errors="replace") as fh:
        for line in fh:
            starts.append(size)
            if lang == "python":  # chuỗi tài liệu """...""" coi như chú thích
                s = line.strip()
                if s.startswith('"""'):
                    doc = not doc if s.count('"""') == 1 else doc
                    continue
                if doc:
                    continue
            code, blk = strip(line, lang, blk)
            text.append(code)
            size += len(code)
    return "".join(text), starts


FILE_CMT = re.compile(r"(?://|#)\s*([\w./-]+\.(?:cpp|h|rs|x|py|toml|json|sh|mdx?))\b")


def signature(line, lang):
    """Dòng chỉ nêu chữ ký hàm, không có thân."""
    s = line.split("//")[0].rstrip()
    if lang == "rust":
        return re.match(r"\s*(pub(\([\w:]+\))? )?((const|async|unsafe|extern \"C\") )*fn \w+.*[^{;]$", s) is not None
    if lang == "cpp":
        return re.match(r"[A-Za-z_][\w:<>~]*\(.*[^{;]$", s) is not None
    if lang == "python":
        return re.match(r"\s*(async )?def \w+", s) is not None
    return False


def check(block, lang, refs):
    """Trả về (danh sách lỗi, khối đã chèn dấu lược)."""
    srcs = [source(os.path.join(root(r), f), lang) for r, f, n in refs]
    err, out = [], []
    which = 0
    try:
        at = srcs[0][1][int(refs[0][2]) - 1]
    except IndexError:
        return [f"dòng {refs[0][2]} vượt quá độ dài tệp"], block
    marked, first, fresh = False, True, False
    mark = MARK[LANG[lang][0]]
    doc = blk = False
    for line in block:
        if lang == "python" and line.strip().startswith('"""'):  # chuỗi tài liệu: bỏ qua như phía nguồn
            doc = not doc if line.strip().count('"""') == 1 else doc
            out.append(line)
            continue
        if doc:
            out.append(line)
            continue
        if not line.strip():
            out.append(line)
            fresh = True
            continue
        code, blk = strip(line, lang, blk)
        if not code:
            m = FILE_CMT.search(line)  # chú thích nêu tên tệp: chuyển sang nguồn đó
            for w, (r, f, n) in enumerate(refs if m else []):
                if f.endswith(m.group(1)):
                    which, at, marked, fresh, first = w, srcs[w][1][int(n) - 1], True, False, True
            if "..." in line:
                marked = True
            out.append(line)
            continue
        text = srcs[which][0]
        if (fresh or signature(line, lang)) and not line[0].isspace() and len(code) > 4:  # khai báo mới ở cột đầu
            for w, (t, st) in enumerate(srcs):
                if w == which and text.startswith(code, at):
                    break
                q = t.find(code, at if w == which else st[int(refs[w][2]) - 1])
                if q < 0 and w == which:
                    q = t.find(code)
                if q >= 0:
                    which, at, marked, text = w, q, True, t
                    break
        fresh = False
        if text.startswith(code, at):
            at += len(code)
        else:
            q = text.find(code, at)
            if q < 0:
                err.append("KHÁC NGUỒN  " + line.strip())
                out.append(line)
                marked, first = True, False  # dòng sau so khớp lại, không báo lược do dòng sai này
                continue
            else:
                if first and q - at > 400:
                    err.append(f"dòng ghi {refs[0][2]} cách xa đầu khối")
                elif not first and not marked:
                    err.append("lược chưa đánh dấu trước  " + line.strip())
                    out.append(re.match(r"\s*", line).group() + mark)
                at = q + len(code)
        out.append(line)
        marked = bool(re.search(r"(//|#|/\*).*\.\.\.", line))  # chú thích cuối dòng báo lược
        first = False
    return err, out


begin = re.compile(r"\\begin\{minted\}(?:\[[^\]]*\])?\{([\w+]+)\}")
bad = total = 0
for path in chapters(sys.argv[1:]):
    name = short(path)
    with open(path, encoding="utf8") as fh:
        old = fh.read()
    L = old.split("\n")
    i = 0
    while i < len(L):
        m = begin.search(L[i])
        i += 1
        lang = lang_of(m.group(1)) if m else None
        if not lang:
            continue
        j = i
        while j < len(L) and "end{minted}" not in L[j]:
            j += 1
        refs, k = [], j + 1
        while k < len(L) and L[k].lstrip().startswith("\\nguonma"):
            refs.append(re.findall(r"\{([^}]*)\}", L[k]))
            k += 1
        refs = [x for x in refs if x[0] in REPOS]
        if not refs:
            i = j
            continue
        total += 1
        try:
            err, out = check(L[i:j], lang, refs)
        except OSError as e:
            err, out = [f"không mở được tệp nguồn: {e.filename}"], L[i:j]
        if err:
            bad += 1
            print(f"{name}:{i} {refs[0][0]}:{refs[0][1]}:{refs[0][2]}")
            for e in err:
                print("    ", e)
        if SUA:
            L[i:j] = out
            j = i + len(out)
        i = j
    new = "\n".join(L)
    if SUA and new != old:
        with open(path, "w", encoding="utf8") as fh:
            fh.write(new)
print(f"{total - bad}/{total} khối trích đúng nguyên văn")
sys.exit(bad > 0)
