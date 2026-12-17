#!/usr/bin/env python3
"""Đóng sổ cái trên nút độc lập (cổng argv[1]) tới số argv[2]; dùng cho lan-theo.sh."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mang"))
import nut  # noqa: E402

h, toi = int(sys.argv[1]), int(sys.argv[2])
while nut.info(h)["ledger"]["num"] < toi:
    nut.dong_tay(h)
