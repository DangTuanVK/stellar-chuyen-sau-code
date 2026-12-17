# Phiên bản mã nguồn dùng cho sách

Ghi ngày 13/12/2026. Mọi trích dẫn mã và số dòng trong sách lấy theo các commit dưới đây.

| Repo | Nhánh hoặc bản phát hành | Commit | Ngày commit |
|---|---|---|---|
| [stellar-core](https://github.com/stellar/stellar-core) | `v30.0.0` | `0e49751aa9ddf892302cca02cea7f3f5d97df9f1` | 09/10/2026 |
| [rs-soroban-env](https://github.com/stellar/rs-soroban-env) | `p30` | `6e6c4a87f46c7fdab0c2e2be82901b1e32378223` | 09/10/2026 |
| [rs-soroban-sdk](https://github.com/stellar/rs-soroban-sdk) | `v30.0.0` | `414dd7dd95e6798db7d23899f94187017e41077d` | 24/11/2026 |
| [stellar-protocol](https://github.com/stellar/stellar-protocol) | `master` | `8b1533dd56e35ba1d2504c4a778bbae62eddf621` | 07/12/2026 |
| [stellar-docs](https://github.com/stellar/stellar-docs) | `main` | `9d07640b33ef5df67308479b4953636b7b4602ef` | 11/12/2026 |

Thư viện Python [py-stellar-base](https://github.com/StellarCN/py-stellar-base) 17.0.2 (gói `stellar-sdk` trên PyPI), thẻ `17.0.2`, commit `b8f556c47a6c05308c6444f78cb80ad14859788f`, được trích ở Chương 14. Không clone: cài bằng `pip install stellar-sdk==17.0.2`; hai tệp được trích trùng từng byte với bản trên GitHub.

- `p30` là cách gọi ở đây, không phải tên nhánh: `rs-soroban-env` đặt đúng commit mà stellar-core v30.0.0 dùng cho giao thức 30 (submodule `src/rust/soroban/p30`). Các bản v30.0.0 và v30.0.1 của repo này ra sau commit đó.
- Các tệp XDR nằm trong submodule `stellar-core/src/protocol-curr/xdr`, commit `4f524bbac80c781c06e4fb5fc93a2d0d331d6705`. Các submodule khác của stellar-core chưa tải vì không cần để đọc.
- `stellar-docs` chỉ tải commit mới nhất, không có lịch sử.

## Lấy lại đúng các phiên bản này

Chạy trong thư mục chứa file này:

```bash
[ -d stellar-core ] || git clone https://github.com/stellar/stellar-core.git
git -C stellar-core checkout v30.0.0
git -C stellar-core submodule update --init src/protocol-curr/xdr
[ -d rs-soroban-env ] || git clone https://github.com/stellar/rs-soroban-env.git
git -C rs-soroban-env checkout 6e6c4a87f46c7fdab0c2e2be82901b1e32378223
[ -d rs-soroban-sdk ] || git clone https://github.com/stellar/rs-soroban-sdk.git
git -C rs-soroban-sdk checkout v30.0.0
[ -d stellar-protocol ] || git clone https://github.com/stellar/stellar-protocol.git
git -C stellar-protocol checkout 8b1533dd56e35ba1d2504c4a778bbae62eddf621
[ -d stellar-docs ] || git init -q stellar-docs
git -C stellar-docs fetch --depth 1 https://github.com/stellar/stellar-docs.git 9d07640b33ef5df67308479b4953636b7b4602ef
git -C stellar-docs checkout 9d07640b33ef5df67308479b4953636b7b4602ef
```

## Khi cập nhật

Nếu đổi phiên bản repo nào thì sửa bảng trên, `chapters/appendix/main.tex`, `references.bib`, rồi kiểm tra lại các trích dẫn lấy từ repo đó.
