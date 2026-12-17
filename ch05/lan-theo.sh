#!/usr/bin/env bash
# Chương 5, "Thực hành: lần theo": ngăn xếp tại exchangeV10WithoutPriceErrorThresholds khi lệnh
# của Alice (bán 10 Y) khớp với lệnh của Bob (bán 100 X giá 3/2). Mỗi lần chạy dựng một nút mới
# và in ngăn xếp ở lần trúng thứ N; mặc định chạy N = 1..10 (lần 10 xác nhận chỉ có 9 lần gọi).
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM] [N ...]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; GOC_DIR=${1:-$(mktemp -d)}; shift || true; H=${HTTP:-12000}
for N in ${@:-1 2 3 4 5 6 7 8 9 10}; do
DIR="$GOC_DIR/lan$N"; mkdir -p "$DIR"
(
"$PY" "$CODE/mang/nut.py" doclap "$DIR" --http "$H" --peer $((H+20)) --manual-close
PID=$(cat "$DIR/core.pid")
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$DAY/lan_theo_tx.py" "$DIR" "$H" tao
mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::exchangeV10WithoutPriceErrorThresholds -n "$N" \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H ban" -o "$DAY/ket-qua/lantheo-exchangeV10-lan$N.txt" || true
)
done
