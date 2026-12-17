#!/usr/bin/env bash
# Sinh lại các ngăn xếp mẫu trong ket-qua/ bằng vet.
# Cần: STELLAR_CORE (stellar-core build có kiểm thử), PY (Python có stellar-sdk), gdb trong
# PATH hoặc biến GDB. Tùy chọn: SOROBAN_TEST_BIN (binary kiểm thử thư viện soroban-sdk,
# in ra bởi `cargo test -p soroban-sdk --lib --no-run`).
#   THU_MUC=/tmp/vet-thu PY=python3 ./chay-mau.sh
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
THU_MUC=${THU_MUC:-$(mktemp -d)}
KQ=ket-qua
mkdir -p "$KQ"

# (a) Nút độc lập đang chạy: gắn gdb vào tiến trình, gửi một giao dịch thanh toán.
rm -rf "$THU_MUC/nut"
$PY ../mang/nut.py doclap "$THU_MUC/nut" --http 11702 --peer 11722 > /dev/null
PID=$(cat "$THU_MUC/nut/core.pid")
trap '$PY ../mang/nut.py dung "$THU_MUC/nut" > /dev/null' EXIT
./vet --pid "$PID" -f stellar::TransactionQueue::tryAdd -o "$KQ/tryAdd-nut-doc-lap.txt" \
    --kich-hoat "$PY ../mang/thanh_toan.py --http 11702 --query 11703 > /dev/null"
# advanceSlot: nút tự đóng sổ cái khoảng 5 giây một lần, không cần kích hoạt.
./vet --pid "$PID" -f stellar::BallotProtocol::advanceSlot -o "$KQ/advanceSlot-nut-doc-lap.txt"

# (b) Một kiểm thử của stellar-core (Catch2), chạy dưới gdb; dừng ở lần trúng thứ 3.
mkdir -p "$THU_MUC/test" && cd "$THU_MUC/test"
"$OLDPWD/vet" -f stellar::BallotProtocol::advanceSlot@3 -o "$OLDPWD/$KQ/advanceSlot-test-core5.txt" \
    -- "$STELLAR_CORE" test "ballot protocol core5"
cd "$OLDPWD"

# (c) Binary kiểm thử Rust của soroban-sdk (tùy chọn). Chạy trong thư mục tạm vì kiểm
#     thử ghi test_snapshots/ vào thư mục hiện hành.
if [ -n "${SOROBAN_TEST_BIN:-}" ]; then
  cd "$THU_MUC/test"
  "$OLDPWD/vet" -f soroban_env_host::auth::AuthorizationManager::require_auth \
      -o "$OLDPWD/$KQ/require_auth-soroban-sdk.txt" \
      -- "$SOROBAN_TEST_BIN" tests::auth::auth_10_one::test --exact --test-threads=1
  cd "$OLDPWD"
fi
