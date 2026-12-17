#!/usr/bin/env bash
# Chương 13: triển khai hợp đồng ký quỹ lên mạng thử Stellar và chạy một vòng create -> release
# bằng stellar-cli, dùng XLM của mạng thử qua SAC. Khóa được sinh mới mỗi lần, để trong thư mục tạm,
# và được Friendbot cấp XLM thử (không có giá trị). Kết quả: ket-qua/mang-thu.txt.
#   ./mang-thu.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); D=${1:-$(mktemp -d)}; mkdir -p "$D" "$DAY/ket-qua"
W="$DAY/../hopdong/target/wasm32v1-none/release/escrow.wasm"
S() { stellar --config-dir "$D" "$@"; }
for K in alice bob carol; do S keys generate "$K" --network testnet --fund >/dev/null 2>&1; done
X=$(S contract id asset --asset native --network testnet)
{
  echo "ngày: $(date -u '+%Y-%m-%d %H:%M UTC')"
  echo "sha256(escrow.wasm): $(sha256sum "$W" | cut -d' ' -f1)"
  E=$(S contract deploy --wasm "$W" --source alice --network testnet 2>"$D/deploy.log")
  echo "hợp đồng: $E"; echo "SAC của XLM: $X"
  H=$(( $(date +%s) + 3600 ))
  A=$(S keys address alice); B=$(S keys address bob); C=$(S keys address carol)
  V() { S contract invoke --id "$X" --source alice --network testnet --send no -- balance --id "$1" 2>/dev/null; }
  ID=$(S contract invoke --id "$E" --source alice --network testnet -- create --buyer "$A" --seller "$B" \
        --arbiter "$C" --token "$X" --amount 25000000 --deadline "$H" 2>"$D/create.log")
  echo "create -> $ID; số dư hợp đồng: $(V "$E"); Bob: $(V "$B")"
  S contract invoke --id "$E" --source carol --network testnet -- release --id "$ID" --by "$C" 2>"$D/release.log"
  echo "release; số dư hợp đồng: $(V "$E"); Bob: $(V "$B")"
  S contract invoke --id "$E" --source alice --network testnet --send no -- get --id "$ID" 2>/dev/null
  echo "refund lần nữa:"; S contract invoke --id "$E" --source alice --network testnet -- refund --id "$ID" 2>&1 | grep -i -m2 "error" || true
  for L in deploy create release; do sed -n "s/.*Signing transaction: \([0-9a-f]*\).*/giao dịch ($L): \1/p" "$D/$L.log"; done
} | tee "$DAY/ket-qua/mang-thu.txt"
