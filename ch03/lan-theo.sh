#!/usr/bin/env bash
# Chương 3, "Thực hành: lần theo": ngăn xếp tại LedgerTxnRoot::Impl::getNewestVersion và
# createEntryWithPossibleSponsorship khi Alice mở một đường tin cậy.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-11900}
"$PY" "$CODE/mang/nut.py" doclap "$DIR" --http "$H" --peer $((H+20)) --manual-close
PID=$(cat "$DIR/core.pid")
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$DAY/lan_theo_tx.py" "$H" tao
mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::LedgerTxnRoot::Impl::getNewestVersion \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $H tin-cay VND" \
  -o "$DAY/ket-qua/lantheo-getNewestVersion.txt"
"$CODE/thuchanh/vet" --pid "$PID" -f stellar::createEntryWithPossibleSponsorship \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $H tin-cay USD" \
  -o "$DAY/ket-qua/lantheo-createEntry.txt"
