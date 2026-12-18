# Công cụ trích nguồn mã cho sách "Stellar chuyên sâu"

Bốn script Python (chỉ dùng thư viện chuẩn, Python 3.6 trở lên) giữ cho các khối mã trích
trong sách khớp với mã nguồn ở đúng phiên bản ghi trong `code-stellar/VERSIONS.md`.

| Script | Việc |
|---|---|
| `nguonma.py` | Tìm nguồn của mỗi khối `minted` và chèn `\nguonma{kho}{tệp}{dòng}` ngay sau khối; cập nhật số dòng của `\nguonalg`, `\nguondn` |
| `kiemtrich.py` | Kiểm tra khối trích có đúng nguyên văn tệp nguồn không; báo chỗ lược chưa đánh dấu |
| `tranguoc.py` | Sinh bảng tra hàm, phương thức, lớp (C++, Rust) → nơi định nghĩa → mục của sách |
| `cautruc.py` | Sinh bảng tra cấu trúc dữ liệu (XDR struct/union/enum/typedef, lớp C++, kiểu Rust) → mục của sách |
| `bangchiphi.py` | Sinh bảng 95 loại chi phí của Soroban và bảng nhãn của `Val` (phụ lục D) |
| `kiem_gia_ma.py` | Dịch từng dòng các giả mã của sách (chương 5 đến 10) sang Python; so với mô phỏng của từng chương hoặc với định nghĩa, và kiểm tính chất khi không có mô phỏng, trên dữ liệu ngẫu nhiên |
| `kho.py` | Phần dùng chung: bảng kho, ngôn ngữ, cách bỏ chú thích |

## Thư mục và biến môi trường

Script không ghi cứng đường dẫn. Mặc định gốc sách là thư mục cha của `code/`, và mã nguồn
Stellar nằm ở `<gốc sách>/code-stellar/`. Đổi bằng biến môi trường:

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `SACH_GOC` | gốc của sách (chứa `chapters/`, `code/`) | `code/phuluc/../..` |
| `STELLAR_NGUON` | thư mục chứa `stellar-core`, `rs-soroban-env`, `rs-soroban-sdk`, `stellar-protocol`, `stellar-docs` | `$SACH_GOC/code-stellar` |

Lấy đúng phiên bản các kho theo `code-stellar/VERSIONS.md` (cần cả submodule
`stellar-core/src/protocol-curr/xdr`).

## Bảng kho

Tên kho trùng với macro `\nguonma@<kho>` trong `preamble.tex`.

| Kho | Thư mục | Tệp được dò tự động |
|---|---|---|
| `core` | `stellar-core` | `src/**/*.cpp`, `src/**/*.h`, `src/rust/src/**/*.rs` (trừ `src/protocol-curr/`) |
| `xdr` | `stellar-core/src/protocol-curr/xdr` | `*.x`; đường dẫn tính từ gốc submodule, vd. `Stellar-ledger-entries.x` |
| `env` | `rs-soroban-env` | `**/*.rs`, `**/*.toml`, `soroban-env-common/env.json` |
| `sdk` | `rs-soroban-sdk` | `**/*.rs`, `**/*.toml` (trừ `tests-expanded/`) |
| `proto` | `stellar-protocol` | `core/*.md`, `ecosystem/*.md` (CAP, SEP) |
| `docs` | `stellar-docs` | `**/*.md`, `**/*.mdx` |
| `pysdk` | `site-packages` có `stellar_sdk` 17.0.2 (đổi bằng `STELLAR_PYSDK`) | `stellar_sdk/sep/*.py` |
| `sach` | `code/` (kho này) | mã của sách, trừ `thuchanh/`, `phuluc/`, `ket-qua/`, `target/` |

## Ngôn ngữ khối `minted`

| Ngôn ngữ | Chú thích | Kho được dò (kho đầu ưu tiên) |
|---|---|---|
| `cpp` | `//`, `/* */` | core, sach |
| `c` (dùng cho **XDR**) | `//`, `/* */` | xdr, sach, proto |
| `rust` | `//`, `/* */` | env, sdk, core, sach, proto, docs |
| `python` | `#`, `"""` | sach, pysdk, docs |
| `bash` | `#` đầu từ | sach, docs |
| `toml` | `#` | sach, env, sdk, docs |
| `json` | không có | sach, env, docs |

XDR không có lexer Pygments riêng. Viết khối XDR bằng `\begin{minted}{c}`: lexer C tô đúng
`struct`, `union ... switch`, `case`, `enum`, `typedef`; trên toàn bộ 13 tệp `.x` chỉ các dòng
`%#include` bị tô lỗi, nên không trích các dòng đó. Mã C++ của stellar-core luôn dùng `cpp`, vì
vậy khối `c` được hiểu là XDR. Khối `text` và các ngôn ngữ khác bị bỏ qua (dòng `\nguonma` đặt
tay sau chúng được giữ nguyên).

Hai kho tài liệu `proto`, `docs` chỉ được dò khi các kho mã chưa khớp đủ mọi dòng, vì dựng
chỉ mục của chúng chậm.

## Cách chạy

Từ gốc sách (hoặc bất kỳ đâu, gốc sách tự xác định):

```bash
python3 code/phuluc/nguonma.py --kiem     # báo cáo nguồn tìm được, không sửa tệp
python3 code/phuluc/nguonma.py            # chèn hoặc cập nhật \nguonma trong chapters/chN/main.tex
python3 code/phuluc/kiemtrich.py          # kiểm nguyên văn; mã thoát 1 nếu có khối sai
python3 code/phuluc/kiemtrich.py --sua    # chèn `// ...` ở chỗ lược chưa đánh dấu
python3 code/phuluc/tranguoc.py > chapters/<phụ lục D>/bang.tex
python3 code/phuluc/cautruc.py  > chapters/<phụ lục E>/cautruc.tex
```

Mọi script nhận thêm danh sách tệp `.tex` để chỉ xử lý các tệp đó (mặc định:
`chapters/chN/main.tex`, theo thứ tự N). Khi các chương chưa có khối mã, script chạy bình
thường và báo `0/0`.

Chạy lại sau mỗi lần sửa khối mã hoặc đổi phiên bản mã nguồn. Chạy lại `nguonma.py` không đổi
tệp nếu nguồn không đổi.

## Quy ước viết khối trích

- Một khối trích nguyên văn một đoạn liên tục; được phép đổi thụt lề, ngắt dòng, bỏ hoặc thay
  chú thích bằng chú thích tiếng Việt.
- Lược một đoạn ở giữa: thêm dòng `// ...` (hoặc `# ...`) đúng chỗ lược, hoặc chú thích cuối
  dòng có `...`.
- Khối ghép nhiều hàm của cùng tệp: để một dòng trống trước mỗi khai báo ở cột đầu.
- Khối ghép nhiều tệp: thêm chú thích nêu tên tệp (`// Stellar-types.x`) trước phần của tệp đó,
  và khai báo các nguồn trong bảng `TAY` của `nguonma.py`:

  ```python
  TAY = {
      # (số chương hoặc None, đoạn văn bản có trong khối): [(kho, tệp, dấu hiệu, độ dời)]
      (2, "typedef opaque Hash[32];"): [("xdr", "Stellar-types.x", "typedef opaque Hash[32];", 0),
                                        ("xdr", "Stellar-ledger-entries.x", "typedef opaque Thresholds[4];", 0)],
  }
  ```

  Script ghi `\nguonma` cho nguồn đầu và `\nguonmatiep` cho các nguồn sau.
- Bảng hoặc hình mô tả một cấu trúc: `\nguondn{xdr}{Stellar-ledger-entries.x}{struct AccountEntry}{1}`;
  giả mã: `\nguonalg{core}{src/scp/BallotProtocol.cpp}{BallotProtocol::bumpToBallot(}{1}`.
  Số dòng cuối do `nguonma.py` điền lại theo dấu hiệu (ưu tiên chỗ dấu hiệu không bị nối thêm
  chữ, nên `struct TrustLineEntry` không nhầm với `struct TrustLineEntryExtensionV2`).

## Ví dụ đầu ra

Tệp thử có sáu khối: C++ nguyên văn, Rust có lược đánh dấu, XDR nguyên văn (chú thích gốc thay
bằng chú thích tiếng Việt), C++ sai một ký tự (`sv` thành `sw`), Rust lược không đánh dấu, Rust
mở đầu bằng chú thích tài liệu `///`.

```text
$ python3 code/phuluc/nguonma.py --kiem mau.tex
mau.tex:    5 core  src/herder/HerderUtils.cpp:21  (4/4 dòng khớp)
mau.tex:   21 env   soroban-env-host/src/budget.rs:246  (14/14 dòng khớp)
mau.tex:   45 xdr   Stellar-ledger-entries.x:190  (12/12 dòng khớp)
mau.tex:   77 core  src/herder/HerderUtils.cpp:34  (7/8 dòng khớp)
mau.tex:   94 env   soroban-env-host/src/budget.rs:246  (14/14 dòng khớp)
mau.tex:  117 env   soroban-env-host/src/budget.rs:1399  (2/2 dòng khớp)
0 giả mã/bảng có dòng nguồn
6/6 khối có nguồn (1 tệp)

$ python3 code/phuluc/nguonma.py mau.tex     # sau khối thứ nhất:
\end{minted}
\nguonma{core}{src/herder/HerderUtils.cpp}{21}

$ python3 code/phuluc/kiemtrich.py mau.tex
mau.tex:80 core:src/herder/HerderUtils.cpp:34
     KHÁC NGUỒN  if (!toStellarValue(v, sw))
mau.tex:98 env:soroban-env-host/src/budget.rs:246
     lược chưa đánh dấu trước  let cpu_charged = self.cpu_insns.charge(
4/6 khối trích đúng nguyên văn

$ python3 code/phuluc/cautruc.py mau.tex
\texttt{Account\allowbreak Entry} & struct & stellar-xdr: \malk{xdr}{Stellar-ledger-entries.x}{190}{...} & \ref{sec:thu} \\
\texttt{Trust\allowbreak Line\allowbreak Flags} & enum & stellar-xdr: \malk{xdr}{Stellar-ledger-entries.x}{225}{...} & \ref{sec:thu} \\

$ python3 code/phuluc/tranguoc.py mau.tex
\texttt{Budget::\allowbreak charge} & \malk{env}{soroban-env-host/src/budget.rs}{1404}{...} & \ref{sec:thu} \\
\texttt{to\allowbreak Stellar\allowbreak Value\allowbreak Or\allowbreak Throw} & \malk{core}{src/herder/HerderUtils.cpp}{35}{...} & \ref{sec:thu} \\
```

Bảng của `tranguoc.py` có ba cột (tên & tệp:dòng & mục), bảng của `cautruc.py` có bốn cột
(tên & loại & tệp:dòng & mục); môi trường bảng trong phụ lục phải khớp số cột.

## Giới hạn

- Dò theo dòng chuẩn hóa: khối dưới hai dòng đặc trưng (dòng ngắn, `use`, `#include`, `#[...]`
  không tính) không dò được; dùng bảng `TAY`.
- `tranguoc.py` nhận định nghĩa C++ ở cột đầu (`Lớp::hàm(` trong `.cpp`, `class`/`struct` ở cột
  đầu) và Rust (`fn` trong `impl`, `struct`/`enum`/`trait`); hàm sinh bằng macro (hàm host trong
  `env.json`) và phương thức viết trong thân lớp ở tệp `.h` không có trong bảng.
- Tên trần trùng ở nhiều kho (vd. `Env` có ở cả env và sdk) bị bỏ; viết rõ `Kiểu::hàm`.
