# Hợp đồng Soroban của sách

Workspace Rust các hợp đồng dùng ở Chương 11--13, phụ thuộc `soroban-sdk = "=30.0.0"`.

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
