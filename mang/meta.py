#!/usr/bin/env python3
"""Đọc luồng siêu dữ liệu đóng sổ cái (METADATA_OUTPUT_STREAM) của nút độc lập.

Tệp gồm các bản ghi LedgerCloseMeta nối tiếp; mỗi bản ghi có 4 byte độ dài ở đầu, bit cao
nhất bằng 1 (đánh dấu bản ghi kiểu RFC 5531). Hàm ket_qua(thu_muc, ma_bam) trả về mã kết
quả của giao dịch và của từng thao tác.

  python meta.py THU_MUC_NUT [MA_BAM_GIAO_DICH]
"""

import os
import struct
import sys

from stellar_sdk import xdr


def doc(thu_muc):
    with open(os.path.join(thu_muc, "meta.xdr"), "rb") as f:
        du = f.read()
    i = 0
    while i + 4 <= len(du):
        n = struct.unpack(">I", du[i:i + 4])[0] & 0x7FFFFFFF
        if i + 4 + n > len(du):
            break
        yield xdr.LedgerCloseMeta.from_xdr_bytes(du[i + 4:i + 4 + n])
        i += 4 + n


def _giao_dich(lcm):
    """(số sổ cái, TransactionResultPair) cho mọi giao dịch của một LedgerCloseMeta."""
    m = {0: lcm.v0, 1: lcm.v1, 2: lcm.v2}[lcm.v]
    seq = m.ledger_header.header.ledger_seq.uint32
    for t in m.tx_processing:
        yield seq, t.result


def ket_qua_tho(thu_muc, ma_bam):
    """(số sổ cái, TransactionResult) của giao dịch có mã băm ma_bam, hoặc None."""
    for lcm in doc(thu_muc):
        for seq, cap in _giao_dich(lcm):
            if cap.transaction_hash.hash.hex() == ma_bam:
                return seq, cap.result
    return None


def ket_qua(thu_muc, ma_bam):
    for lcm in doc(thu_muc):
        for seq, cap in _giao_dich(lcm):
            if cap.transaction_hash.hash.hex() == ma_bam:
                kq = cap.result.result
                ma = kq.code.name
                ops = []
                if kq.code in (xdr.TransactionResultCode.txSUCCESS,
                               xdr.TransactionResultCode.txFAILED):
                    for o in kq.results:
                        if o.code != xdr.OperationResultCode.opINNER:
                            ops.append(o.code.name)
                            continue
                        tr = o.tr
                        loai = tr.type.name
                        ten = {"CREATE_ACCOUNT": "create_account_result",
                               "PAYMENT": "payment_result"}.get(loai)
                        # Lấy trường kết quả đầu tiên khác None của nhánh tr.
                        con = next((getattr(tr, a) for a in vars(tr)
                                    if a != "type" and getattr(tr, a) is not None), None)
                        ops.append(getattr(con, "code").name if con is not None else loai)
                return {"so_cai": seq, "ma": ma, "thao_tac": ops,
                        "phi_thu": cap.result.fee_charged.int64}
    return None


if __name__ == "__main__":
    if len(sys.argv) > 2:
        print(ket_qua(sys.argv[1], sys.argv[2]))
    else:
        for lcm in doc(sys.argv[1]):
            for seq, cap in _giao_dich(lcm):
                print(seq, cap.transaction_hash.hash.hex()[:16], cap.result.result.code.name)
