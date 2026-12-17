#!/usr/bin/env bash
# Chương 4, "Thực hành: lần theo": ngăn xếp tại TransactionFrame::processFeeSeqNum và
# TransactionFrame::applyOperations khi một giao dịch ba thao tác được áp dụng.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-11960}
"$PY" "$CODE/mang/nut.py" doclap "$DIR" --http "$H" --peer $((H+20)) --manual-close
PID=$(cat "$DIR/core.pid")
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$DAY/lan_theo_tx.py" "$DIR" "$H" tao
mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::TransactionFrame::processFeeSeqNum \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H ba" -o "$DAY/ket-qua/lantheo-processFeeSeqNum.txt"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::TransactionFrame::applyOperations \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H ba" -o "$DAY/ket-qua/lantheo-applyOperations.txt"
