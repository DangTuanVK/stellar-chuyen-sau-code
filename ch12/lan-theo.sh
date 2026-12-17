#!/usr/bin/env bash
# Chương 12, "Thực hành: lần theo" khi Alice và Bob ký lời gọi D.doi (code/ch12/uy_quyen.py):
#  (a) Host::consume_nonce: từ require_auth của hợp đồng tới chỗ ghi nonce;
#  (b) buildSurgePricedParallelSorobanPhase: nút dựng pha Soroban khi đề cử sổ cái.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-12760}
"$PY" -c "import sys; sys.path.insert(0, '$DAY'); from nut12 import bat; bat('$DIR', $H)"
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$DAY/lan_theo_tx.py" "$DIR" "$H" trien-khai
PID=$(cat "$DIR/core.pid"); mkdir -p "$DAY/ket-qua"
"$CODE/thuchanh/vet" --pid "$PID" -f 'soroban_env_host::host::Host::consume_nonce' -f 'stellar::buildSurgePricedParallelSorobanPhase' --cho 90 \
  --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H doi" -o "$DAY/ket-qua/lantheo.txt" || true
