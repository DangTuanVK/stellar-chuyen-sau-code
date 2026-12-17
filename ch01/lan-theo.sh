#!/usr/bin/env bash
# Chương 1, "Thực hành: lần theo": ngăn xếp tại HerderImpl::recvTransaction (khi gửi một
# giao dịch) và tại LedgerManagerImpl::applyLedger (khi đóng sổ cái thủ công).
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-11840}
"$PY" "$CODE/mang/nut.py" doclap "$DIR" --http "$H" --peer $((H+20)) --manual-close
PID=$(cat "$DIR/core.pid")
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::HerderImpl::recvTransaction \
  --kich-hoat "$PY $CODE/mang/thanh_toan.py --http $H --query $((H+1)) --dong-tay" \
  -o "$DAY/ket-qua/lantheo-recvTransaction.txt"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::LedgerManagerImpl::applyLedger \
  --kich-hoat "$PY $CODE/mang/nut.py dongtay --http $H" \
  -o "$DAY/ket-qua/lantheo-applyLedger.txt"
