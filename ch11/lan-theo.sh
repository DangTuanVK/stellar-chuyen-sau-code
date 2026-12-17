#!/usr/bin/env bash
# Chương 11, "Thực hành: lần theo": ngăn xếp tại hàm máy chủ get_ledger_sequence khi hợp đồng
# do-luong gọi nó trên nút thật: C++ (stellar-core) -> Rust (máy chủ) -> wasmi -> Rust.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-12640}
"$PY" -c "import sys; sys.path.insert(0, '$DAY'); from goi_hop_dong import dung_nut; dung_nut('$DIR', $H)"
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
"$PY" "$DAY/lan_theo_tx.py" "$DIR" "$H" trien-khai
PID=$(cat "$DIR/core.pid"); mkdir -p "$DAY/ket-qua"
for F in "${@:2}" $([ $# -lt 2 ] && echo soroban_env_host::vm::dispatch::get_ledger_sequence); do
  T=$(echo "$F" | sed 's/.*:://; s/[^a-zA-Z0-9_]//g')
  "$CODE/thuchanh/vet" --pid "$PID" -f "$F" --cho 60 \
    --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H goi" -o "$DAY/ket-qua/lantheo-$T.txt" || true
done
