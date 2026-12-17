#!/usr/bin/env bash
# Chương 14, "Thực hành: lần theo": ngăn xếp C++ khi AnchorVN phê duyệt đường tin cậy của Alice
# (SetTrustLineFlags) và thu hồi (Clawback) trong lúc neo.py chạy.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-12900}
rm -f "$DIR/bat-dau"
"$PY" -u "$DAY/neo.py" "$DIR" --http "$H" --cho-tep "$DIR/bat-dau" > "$DIR.log" 2>&1 &
NEO=$!
until grep -q "phê duyệt quầy" "$DIR.log"; do sleep 0.2; kill -0 $NEO; done
"$CODE/thuchanh/vet" --pid "$(cat "$DIR/core.pid")" -f 'stellar::TrustFlagsOpFrameBase::doApply' \
  -f 'stellar::ClawbackOpFrame::doApply' --cho 90 --kich-hoat "touch $DIR/bat-dau" -o "$DAY/ket-qua/lantheo.txt" || true
wait $NEO || true
