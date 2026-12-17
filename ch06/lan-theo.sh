#!/usr/bin/env bash
# Chương 6, "Thực hành: lần theo": ngăn xếp tại TransactionQueue::tryAdd khi Alice gửi giao dịch
# qua lệnh HTTP tx, và tại TransactionQueue::canAdd khi Carol gửi giao dịch phí nâng thay thế giao
# dịch đó (canReplaceByFee là hàm static, được trình biên dịch inline vào canAdd nên gdb không
# đặt được điểm dừng ở đó).
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-12180}
"$PY" "$CODE/mang/nut.py" doclap "$DIR" --http "$H" --peer $((H+20)) --manual-close
PID=$(cat "$DIR/core.pid")
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$DAY/lan_theo_tx.py" "$DIR" "$H" tao
mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::TransactionQueue::tryAdd \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H gui" -o "$DAY/ket-qua/lantheo-tryAdd.txt"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::TransactionQueue::canAdd \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H nang" -o "$DAY/ket-qua/lantheo-canAdd.txt"
