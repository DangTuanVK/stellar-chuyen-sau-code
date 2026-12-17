#!/usr/bin/env python3
"""Chương 10: số học điểm kiểm và phạm vi bắt kịp (HistoryManager.h, CatchupRange.cpp).

  python3 bat_kip.py            # in bảng và ghi ket-qua/bat-kip.txt
"""
from pathlib import Path

F = 64  # getCheckpointFrequency


def diem_kiem(l):  # checkpointContainingLedger
    return (l // F + 1) * F - 1


def co(l):  # sizeOfCheckpointContaining
    return F - 1 if l < F else F


def dau(l):  # firstLedgerInCheckpointContaining
    return diem_kiem(l) - (co(l) - 1)


def truoc(l):  # lastLedgerBeforeCheckpointContaining
    return diem_kiem(l) - co(l)


def pham_vi(lcl, dich, dem):
    """calculateCatchupRange: (trường hợp, sổ cái áp bucket | None, sổ cái đầu, cuối chạy lại)."""
    if lcl > 1:
        return 1, None, lcl + 1, dich
    if dem >= dich - lcl:
        return 2, None, 2, dich
    if dem == 0 and diem_kiem(dich) == dich:
        return 3, dich, None, None
    bd = dich - dem + 1
    if dau(bd) == 1:
        return 4, None, 2, dich
    return 5, truoc(bd), dau(bd), dich


def main():
    ra = ["l, điểm kiểm chứa l, sổ cái đầu, số sổ cái"]
    for l in (1, 63, 64, 127, 1000):
        ra.append("%d, %d, %d, %d" % (l, diem_kiem(l), dau(l), co(l)))
    ra.append("LCL, đích, count -> (trường hợp, áp bucket tại, chạy lại từ, tới)")
    for x in ((5000, 6000, 0), (1, 1000, 2000), (1, 1023, 0), (1, 50, 10), (1, 1000, 100), (1, 1000, 0),
              (1, 127, 0), (1, 150, 0), (1, 191, 100), (1, 191, 1000)):
        ra.append("%s -> %s" % (x, pham_vi(*x)))
    print("\n".join(ra))
    (Path(__file__).resolve().parent / "ket-qua" / "bat-kip.txt").write_text("\n".join(ra) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
