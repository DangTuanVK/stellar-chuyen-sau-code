# Hợp đồng Soroban của sách

Workspace Rust các hợp đồng dùng ở Chương 11--14, phụ thuộc `soroban-sdk = "=30.0.0"`.

```bash
cargo test                 # chạy kiểm thử (môi trường giả lập của soroban-sdk)
stellar contract build     # build ra target/wasm32v1-none/release/*.wasm
```

`soroban-sdk` 30 từ chối build hợp đồng bằng `cargo build --target wasm32v1-none`
trực tiếp ("requires stellar-cli v30.0.0+"); dùng `stellar contract build` của
stellar-cli 30.0.1 trở lên.

| Hợp đồng | Chương | Nội dung |
|---|---|---|
| `chao` | 11 | Hợp đồng nhỏ nhất: kiểm môi trường build và kiểm thử |
| `do-luong` | 11 | Tách riêng từng loại chi phí: rỗng, vòng lặp Wasm, gọi máy chủ, băm |
| `goi-nhau` | 11 | Gọi giữa các hợp đồng: `try_call`, hoàn tác, tái nhập, hết ngân sách, bộ nhớ đỉnh |
| `luu-tru` | 12 | Ba loại lưu trữ, gia hạn TTL, sự kiện; nơi đặt `ConfigUpgradeSet` để nâng cấp cấu hình nút thử |
| `uy-quyen` | 12 | Cây ủy quyền: ví, hoán đổi hai bên, tài khoản tùy biến có hạn mức (`__check_auth`) |
| `escrow` | 13 | Hợp đồng ký quỹ hoàn chỉnh dùng token SAC; 7 kiểm thử, gồm khóa, thu hồi và mã lỗi lan |
| `tai-khoan` | 14 | Tài khoản hợp đồng nhỏ nhất (một khóa Ed25519, `__check_auth`), dùng để đăng nhập theo SEP-45 |
