#!/usr/bin/env bash
# Chương 2, "Thực hành: lần theo": ngăn xếp tại TransactionFrame::getContentsHash và
# PubKeyUtils::verifySig khi một giao dịch được gửi tới nút độc lập qua HTTP.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-11860}
"$PY" "$CODE/mang/nut.py" doclap "$DIR" --http "$H" --peer $((H+20)) --manual-close
PID=$(cat "$DIR/core.pid")
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::TransactionFrame::getContentsHash \
  --kich-hoat "$PY $CODE/mang/thanh_toan.py --http $H --query $((H+1)) --dong-tay" \
  -o "$DAY/ket-qua/lantheo-getContentsHash.txt"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::PubKeyUtils::verifySig \
  --kich-hoat "$PY $CODE/mang/thanh_toan.py --http $H --query $((H+1)) --dong-tay" \
  -o "$DAY/ket-qua/lantheo-verifySig.txt"
