#!/usr/bin/env bash
# Chương 7, "Thực hành: lần theo": ngăn xếp tại LocalNode::isQuorum và LocalNode::isVBlocking trên
# nút A của mạng 4 nút A--D (ngưỡng 3/4) khi mạng tự đóng sổ cái.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-12220}
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$CODE/mang/nut.py" mang4 "$DIR" --http "$H" --peer $((H+20)) --so-ledger 2
PID=$(cat "$DIR/A/core.pid")
mkdir -p "$DAY/ket-qua"
for F in isQuorum isVBlocking; do
  "$CODE/thuchanh/vet" --pid "$PID" -f stellar::LocalNode::$F --kich-hoat "sleep 1" \
    -o "$DAY/ket-qua/lantheo-$F.txt"
done
