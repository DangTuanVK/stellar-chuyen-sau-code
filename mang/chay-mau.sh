#!/usr/bin/env bash
# Chạy lại các kết quả mẫu trong ket-qua/: nút độc lập, giao dịch, đóng sổ cái thủ công,
# mạng 4 nút. Cần STELLAR_CORE (đường dẫn stellar-core) và PY (Python có stellar-sdk).
#   THU_MUC=/tmp/mang-thu PY=python3 ./chay-mau.sh
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
THU_MUC=${THU_MUC:-$(mktemp -d)}
KQ=ket-qua
mkdir -p "$KQ"
# Đường dẫn máy chạy không được ghi vào kết quả công khai.
an() { sed -e "s|$THU_MUC|\$THU_MUC|g"; }

echo "== 1. Nút độc lập, sổ cái tự đóng"
rm -rf "$THU_MUC/doclap"
{
  date -u +"ngày chạy: %Y-%m-%d %H:%M UTC"
  $PY -u nut.py doclap "$THU_MUC/doclap" --http 11700 --peer 11720
  $PY -u thanh_toan.py --http 11700 --query 11701
  $PY -u thanh_toan.py --http 11700 --query 11701
  $PY -u nut.py info --http 11700
  $PY -u nut.py dung "$THU_MUC/doclap"
} 2>&1 | an | tee "$KQ/doclap.txt"

echo "== 2. Nút độc lập MANUAL_CLOSE: 100 lần đóng có closeTime, 100 lần không"
rm -rf "$THU_MUC/dongtay"
{
  date -u +"ngày chạy: %Y-%m-%d %H:%M UTC"
  $PY -u nut.py doclap "$THU_MUC/dongtay" --http 11700 --peer 11720 --manual-close
  $PY -u thanh_toan.py --http 11700 --query 11701 --dong-tay
  $PY -u nut.py dongtay --http 11700 --so 100 | sed -n '1,3p;98,100p'
  $PY -u nut.py dongtay --http 11700 --so 100 --khong-closetime | sed -n '1,3p;98,100p'
  $PY -u thanh_toan.py --http 11700 --query 11701 --dong-tay
  $PY -u nut.py info --http 11700
  echo "assert trong nhật ký: $(grep -c 't >= mVirtualNow' "$THU_MUC/dongtay/run.out" || true)"
  $PY -u nut.py dung "$THU_MUC/dongtay"
} 2>&1 | an | tee "$KQ/dongtay.txt"

echo "== 3. Mạng 4 nút A-D, quorum {t:3, [A,B,C,D]}"
rm -rf "$THU_MUC/mang4"
{
  date -u +"ngày chạy: %Y-%m-%d %H:%M UTC"
  $PY -u nut.py mang4 "$THU_MUC/mang4" --so-ledger 6
  $PY -u nut.py dung "$THU_MUC/mang4"
} 2>&1 | an | tee "$KQ/mang4.txt"
cp "$THU_MUC"/mang4/scp-A-slot*.log "$KQ/"
