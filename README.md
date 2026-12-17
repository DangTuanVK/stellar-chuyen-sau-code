# Mã nguồn của sách "Stellar chuyên sâu"

Mã nguồn đi kèm sách **Stellar chuyên sâu -- Từ thỏa thuận liên bang đến Soroban:
giao thức, mã nguồn và thực nghiệm** (TS. Đặng Minh Tuấn). Các con số, bảng và kết quả
chạy in trong sách do các chương trình trong kho này sinh ra; đầu ra gốc lưu ở
`chNN/ket-qua/`. Trong sách, đường dẫn bắt đầu bằng `code/` tính từ thư mục gốc của
kho này.

> **Cảnh báo.** Không hợp đồng nào trong kho đã được kiểm toán; không triển khai lên mạng
> chính. Các khóa bí mật trong mã là khóa thử công khai, không dùng để giữ tài sản.

## Cấu trúc

```
chNN/<tên>/        chương trình ví dụ của Chương NN
chNN/ket-qua/      kết quả chạy thật (lantheo.txt: ngăn xếp của mục "Thực hành: lần theo")
thuvien/           thư viện Python dùng chung: khóa mẫu Alice, Bob, Carol, AnchorVN; strkey; XDR; ký giao dịch
hopdong/           workspace Rust các hợp đồng Soroban dùng ở Chương 11--13
thuchanh/          công cụ in ngăn xếp lời gọi tại một hàm của stellar-core hoặc Soroban
phuluc/            chương trình của các phụ lục (kiểm mã trích, bảng tra)
VERSIONS.md        phiên bản stellar-core, Soroban, các kho đặc tả và công cụ dùng trong sách
```

## Chạy

Môi trường (Python 3.12 với `stellar-sdk`, Rust 1.95.0, `stellar-cli` 30.0.1, stellar-core
v30.0.0 build từ mã) được mô tả ở phụ lục "Cài đặt môi trường và chạy lại các ví dụ" của
sách. Mỗi chương trình chạy lại được bằng một lệnh ghi trong thư mục của nó.
