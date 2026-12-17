#!/usr/bin/env bash
# Chương 10, "Thực hành: lần theo":
#  (a) BucketLevel<LiveBucket>::snap, hai lần trúng đầu khi đóng sổ cái 8 (tầng 1 trước, tầng 0 sau);
#  (b) BucketOutputIterator<LiveBucket>::getBucket: cuối một lần hợp nhất tệp trên luồng phụ;
#  (c) VerifyLedgerChainWork::verifyHistoryOfSingleCheckpoint và BucketManager::assumeState khi chạy `stellar-core catchup 127/0` từ kho của kho_lich_su.py.
#   STELLAR_CORE=... PY=python KHO=/đường/dẫn/lich-su ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; DIR=${1:-$(mktemp -d)}; H=${HTTP:-12580}
mkdir -p "$DAY/ket-qua"
"$PY" "$CODE/mang/nut.py" doclap "$DIR/nut" --http "$H" --peer $((H+20)) --manual-close
PID=$(cat "$DIR/nut/core.pid")
trap '"$PY" "$CODE/mang/nut.py" dung "$DIR/nut"' EXIT
"$PY" "$DAY/dong_toi.py" "$H" 7
"$CODE/thuchanh/vet" --pid "$PID" -f 'stellar::BucketLevel<stellar::LiveBucket>::snap@1' \
  --kich-hoat "$PY $DAY/dong_toi.py $H 8" -o "$DAY/ket-qua/lantheo-snap-1.txt" || true
"$PY" "$DAY/dong_toi.py" "$H" 15
"$CODE/thuchanh/vet" --pid "$PID" -f 'stellar::BucketLevel<stellar::LiveBucket>::snap@2' \
  --kich-hoat "$PY $DAY/dong_toi.py $H 16" -o "$DAY/ket-qua/lantheo-snap-2.txt" || true
for N in 1 2; do
  # Sổ cái chẵn: tầng 1 hợp nhất trên luồng phụ, tầng 0 hợp nhất trong bộ nhớ trên luồng áp dụng.
  "$PY" "$DAY/dong_toi.py" "$H" $((15 + 2 * N))
  "$CODE/thuchanh/vet" --pid "$PID" -f "stellar::BucketOutputIterator<stellar::LiveBucket>::getBucket@$N" \
    --kich-hoat "$PY $DAY/dong_toi.py $H $((16 + 2 * N))" -o "$DAY/ket-qua/lantheo-merge-$N.txt" || true
done
if [ -n "${KHO:-}" ]; then
  mkdir -p "$DIR/bk"
  "$PY" - "$CODE" "$DIR/bk" "$KHO" "$H" <<'PYEOF'
import sys
code, x, kho, h = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
sys.path[:0] = [code, code + "/mang", code + "/ch10"]
from pathlib import Path
from kho_lich_su import nut_moi
nut_moi(Path(x), kho, h + 5)
PYEOF
  for F in VerifyLedgerChainWork::verifyHistoryOfSingleCheckpoint@1 BucketManager::assumeState@2; do
    T=${F##*::}
    # assumeState lần 1 là trạng thái khởi tạo lúc nút mở cơ sở dữ liệu; lần 2 là lúc bắt kịp.
    (cd "$DIR/bk" && "$CODE/thuchanh/vet" -f "stellar::$F" --sau thoat \
      -o "$DAY/ket-qua/lantheo-${T%@*}.txt" -- \
      "$STELLAR_CORE" catchup 127/0 --conf stellar-core.cfg) || true
  done
fi
