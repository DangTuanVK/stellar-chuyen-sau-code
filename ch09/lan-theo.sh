#!/usr/bin/env bash
# Chương 9, "Thực hành: lần theo": ngăn xếp tại LedgerManagerImpl::applyLedger,
# LedgerManagerImpl::processFeesSeqNums và LedgerManagerImpl::applyThread khi nút độc lập
# đóng một sổ cái có một thanh toán và một giao dịch Soroban; chạy hai lần, với
# PARALLEL_LEDGER_APPLY mặc định (true) và với PARALLEL_LEDGER_APPLY=false.
#   STELLAR_CORE=... PY=python ./lan-theo.sh [THU_MUC_TAM]
set -eu
DAY=$(cd "$(dirname "$0")" && pwd); CODE=$(dirname "$DAY")
PY=${PY:-python3}; GOCDIR=${1:-$(mktemp -d)}; H=${HTTP:-12440}
mkdir -p "$DAY/ket-qua"
for CHE_DO in mac-dinh tuan-tu; do
  DIR="$GOCDIR/$CHE_DO"
  THEM=(); [ "$CHE_DO" = tuan-tu ] && THEM=(--them "PARALLEL_LEDGER_APPLY=false")
  "$PY" "$CODE/mang/nut.py" doclap "$DIR" --http "$H" --peer $((H+20)) --manual-close "${THEM[@]}"
  PID=$(cat "$DIR/core.pid")
  trap '"$PY" "$CODE/mang/nut.py" dung "$DIR"' EXIT
  "$PY" "$DAY/lan_theo_tx.py" "$DIR" "$H" tao
  if [ "$CHE_DO" = mac-dinh ]; then HAM=(applyLedger processFeesSeqNums applyThread); else HAM=(applyLedger); fi
  for F in "${HAM[@]}"; do
    # Mỗi lần theo dõi cần một sổ cái mới; lần đầu tải hợp đồng, các lần sau tải lại
    # cùng mã (giao dịch vẫn đi qua pha song song).
    "$CODE/thuchanh/vet" --pid "$PID" -f "stellar::LedgerManagerImpl::$F" \
      --kich-hoat "$PY $DAY/lan_theo_tx.py $DIR $H dong" \
      -o "$DAY/ket-qua/lantheo-$F-$CHE_DO.txt" || true
  done
  "$PY" "$CODE/mang/nut.py" dung "$DIR"; trap - EXIT
  H=$((H+2))
done
