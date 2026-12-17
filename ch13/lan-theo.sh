#!/usr/bin/env bash
# Chương 13, "Thực hành: lần theo": ngăn xếp tại transfer_classic_balance khi hợp đồng ký quỹ E gọi
# SAC.transfer(Alice -> E): ba khung hợp đồng (giao dịch, Wasm, hợp đồng dựng sẵn) trong một ngăn xếp.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-12840}
"$PY" -c "import sys; sys.path.insert(0, '$CODE/ch12'); from nut12 import bat; bat('$DIR', $H)"
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$DAY/lan_theo_tx.py" "$DIR" "$H" chuan-bi
PID=$(cat "$DIR/core.pid"); mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" --cho 90 \
  -f soroban_env_host::builtin_contracts::stellar_asset_contract::balance::transfer_classic_balance \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H create" -o "$DAY/ket-qua/lantheo.txt" || true
