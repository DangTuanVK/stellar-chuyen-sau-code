# code/thuchanh -- công cụ "lần theo" `vet`

`vet` in ngăn xếp lời gọi tại lần thứ N một hàm C++ (stellar-core) hoặc Rust (Soroban)
được chạy. Công cụ không sửa mã nguồn: nó chạy gdb ở chế độ batch, đặt điểm dừng tại hàm,
đếm số lần trúng, ở lần thứ N in ngăn xếp đã lược các khung thư viện chuẩn (C++ `std::`,
asio, libc, Rust `core::`/`alloc::`/`std::`), sau đó gỡ điểm dừng và để chương trình chạy
tiếp. Đường dẫn tệp nguồn in ra được rút gọn về dạng `src/herder/TransactionQueue.cpp`
(stellar-core) hoặc `soroban-env-host-30.0.1/src/auth.rs` (crate Rust).

Cần: Python 3, gdb có Python (sách dùng gdb 18.1; chọn bằng biến `GDB`), binary có thông
tin gỡ lỗi. stellar-core build mặc định với `-g1`: đủ tên hàm và số dòng nhưng không có
biến cục bộ, nên tùy chọn `--in` (in giá trị biểu thức) chỉ dùng được với binary Rust
build debug hoặc stellar-core build lại với `-g`.

## Ba cách dùng

```bash
# (a) Gắn vào nút đang chạy và gửi một giao dịch sau khi đặt điểm dừng.
python ../mang/nut.py doclap /tmp/nut --http 11702 --peer 11722
./vet --pid $(cat /tmp/nut/core.pid) -f stellar::TransactionQueue::tryAdd \
      --kich-hoat "python ../mang/thanh_toan.py --http 11702 --query 11703"
./vet --pid $(cat /tmp/nut/core.pid) -f stellar::BallotProtocol::advanceSlot
python ../mang/nut.py dung /tmp/nut

# (b) Một kiểm thử của stellar-core (cần build có kiểm thử); dừng ở lần trúng thứ 3.
./vet -f stellar::BallotProtocol::advanceSlot@3 -- "$STELLAR_CORE" test "ballot protocol core5"

# (c) Binary kiểm thử Rust của soroban-sdk (đường dẫn do cargo in ra).
cargo test -p soroban-sdk --lib --no-run
./vet -f soroban_env_host::auth::AuthorizationManager::require_auth \
      -- <binary-kiểm-thử> tests::auth::auth_10_one::test --exact --test-threads=1
```

Ở cách (a), gdb dừng mọi luồng của nút trong lúc nạp ký hiệu (khoảng 2 giây với binary
stellar-core 700 MB) và khi in ngăn xếp; sau đó tách khỏi tiến trình, nút chạy tiếp. Ở
cách (b), (c), chương trình chạy tới hết sau khi in (`--sau thoat` để dừng ngay).

| Tùy chọn | Nghĩa |
|---|---|
| `-f HAM[@N]` | Hàm cần theo dõi, tên đầy đủ (`stellar::HerderImpl::recvSCPEnvelope`, `soroban_env_host::host::Host::call_n_internal`); lặp lại được; `@N` chọn lần trúng riêng |
| `-n N` | Lần trúng in ngăn xếp (mặc định 1) |
| `--pid PID` | Gắn vào tiến trình đang chạy (thay cho `-- LỆNH ...`) |
| `--kich-hoat L` | Lệnh shell chạy ngay sau khi điểm dừng đã đặt |
| `--day` | In cả các khung thư viện |
| `--in BT` | In giá trị biểu thức ở khung trên cùng |
| `--cho GIAY` | Hết giờ chờ (mặc định 120); khi hết giờ, gdb gỡ điểm dừng và tách ra |
| `-o TEP` | Ghi kết quả vào tệp |

Với Rust, có thể dùng thêm `RUST_BACKTRACE=1` để xem ngăn xếp tại chỗ panic; `vet` dùng
cho hàm không panic.

## Kết quả mẫu (`ket-qua/`, sinh lại bằng `chay-mau.sh`)

| Tệp | Nội dung |
|---|---|
| `tryAdd-nut-doc-lap.txt` | Giao dịch thanh toán gửi qua HTTP `/tx` vào hàng đợi: `CommandHandler::tx` → `HerderImpl::recvTransaction` → `TransactionQueue::tryAdd` |
| `advanceSlot-nut-doc-lap.txt` | Nút độc lập đóng sổ cái: từ bộ hẹn giờ `HerderImpl::triggerNextLedger` qua đề cử (`NominationProtocol`) tới lá phiếu (`BallotProtocol::advanceSlot`), cùng một ngăn xếp vì nút tự đủ quorum |
| `advanceSlot-test-core5.txt` | Kiểm thử `"ballot protocol core5"` (`src/scp/test/SCPTests.cpp`), lần trúng thứ 3 |
| `require_auth-soroban-sdk.txt` | Kiểm thử `auth_10_one` của soroban-sdk: `Address::require_auth` trong hợp đồng → host `AuthorizationManager::require_auth` |

Số dòng trong ngăn xếp ứng với stellar-core v30.0.0 (`0e49751`), soroban-sdk `414dd7d`,
soroban-env-host 30.0.1.

## `sua-thu/` -- sửa một quy tắc và quan sát (Phụ lục C)

| Bản vá | Sửa gì | Kết quả |
|---|---|---|
| `phi-nang-2.patch` | `FEE_MULTIPLIER` 10 -> 2 (lựa chọn của hàng đợi) | phí nâng thay thế được nhận từ 400 thay vì 2000 stroop; nút vẫn đồng ý với mạng |
| `phi-toi-da.patch` | thu đủ phí khai khi áp dụng (quy tắc giao thức) | nút tách khỏi mạng ở sổ cái đầu tiên có giao dịch khai phí cao hơn mức tối thiểu |

Áp từng bản vá vào một bản clone riêng của stellar-core v30.0.0 (`git apply`), `make`, chép tệp
thực thi ra chỗ khác, sau đó `git checkout` tệp nguồn và build lại. Chạy thí nghiệm:

```bash
CORE_GOC=... CORE_PHI_NANG_2=... CORE_PHI_TOI_DA=... python sua-thu/chay.py
```
