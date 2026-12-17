"""Mô phỏng số học khớp lệnh và nhóm thanh khoản của stellar-core v30, bằng số nguyên Python.

Mỗi hàm viết lại đúng công thức trong mã nguồn (dòng ghi theo commit 0e49751):
  exchange_v10_tho  -- exchangeV10WithoutPriceErrorThresholds, OfferExchange.cpp:667
  kiem_sai_so_gia   -- checkPriceErrorBound, OfferExchange.cpp:186
  exchange_v10      -- exchangeV10 = hai hàm trên + applyPriceErrorThresholds (586, 749)
  adjust_offer      -- adjustOffer bản số, OfferExchange.cpp:997
  doi_voi_nhom      -- exchangeWithPool bản số, OfferExchange.cpp:1318 (kể cả hugeDivide)
  nap_nhom_rong, nap_nhom, rut_nhom -- LiquidityPoolDeposit/WithdrawOpFrame
Số nguyên Python không tràn, nên các phép nhân 128 bit của C++ cho cùng kết quả.
"""

from math import isqrt

INT64_MAX = 2**63 - 1
NORMAL, SEND, RECV = "NORMAL", "PATH_PAYMENT_STRICT_SEND", "PATH_PAYMENT_STRICT_RECEIVE"


def chia(a, b, len_tren):
    """bigDivide: a/b làm tròn xuống hoặc lên."""
    return -(-a // b) if len_tren else a // b


def gia_tri(pn, pd, max_gui, max_nhan):
    """calculateOfferValue: min(max_gui * pn, max_nhan * pd)."""
    return min(max_gui * pn, max_nhan * pd)


def luong_tu_gia_tri(pn, pd, max_gui, max_nhan):
    """calculateOfferAmountFromValue (từ giao thức 29)."""
    nhan = min(max_nhan * pd + (pd - 1), INT64_MAX * pd)
    return min(max_gui * pn, nhan) // pn


def exchange_v10_tho(n, d, mWS, mWR, mSS, mSR, rnd=NORMAL, v29=True):
    """Trả (wheatReceive, sheepSend, wheatStays) trước khi áp ngưỡng sai số giá."""
    wV = gia_tri(n, d, mWS, mSR)
    sV = gia_tri(d, n, mSS, mWR)
    ws = wV > sV
    if ws:
        if rnd == SEND:
            wr, ss = sV // n, min(mSS, mSR)
        elif n > d or rnd == RECV:
            wr = sV // n
            ss = chia(wr * n, d, True)
        else:
            ss = luong_tu_gia_tri(d, n, mSS, mWR) if v29 else sV // d
            wr = ss * d // n
    else:
        if n > d:
            wr = luong_tu_gia_tri(n, d, mWS, mSR) if v29 else wV // n
            ss = wr * n // d
        else:
            ss = wV // d
            wr = chia(ss * d, n, True)
    return wr, ss, ws


def kiem_sai_so_gia(n, d, wr, ss, uu_wheat):
    """checkPriceErrorBound với ngưỡng 1% (K = 100)."""
    lhs, rhs = 100 * n * wr, 100 * d * ss
    if uu_wheat and rhs > lhs:
        return True
    return abs(lhs - rhs) <= n * wr


def exchange_v10(n, d, mWS, mWR, mSS, mSR, rnd=NORMAL, v29=True):
    wr, ss, ws = exchange_v10_tho(n, d, mWS, mWR, mSS, mSR, rnd, v29)
    if wr > 0 and ss > 0:
        if rnd == NORMAL:
            if not kiem_sai_so_gia(n, d, wr, ss, False):
                wr = ss = 0
        elif not kiem_sai_so_gia(n, d, wr, ss, True):
            raise RuntimeError("exceeded price error bound")
    elif rnd != SEND:
        wr = ss = 0
    return wr, ss, ws


def adjust_offer(n, d, max_wheat_send, max_sheep_receive):
    """Lượng lệnh khớp trọn được với một đối tác không giới hạn."""
    return exchange_v10(n, d, max_wheat_send, INT64_MAX, INT64_MAX, max_sheep_receive)[0]


def _huge_divide(a, B, C, len_tren):
    """hugeDivide: a*B/C; thất bại (None) khi thương B/C hoặc kết quả vượt INT64_MAX."""
    if B // C > INT64_MAX:
        return None
    kq = chia(a * B, C, len_tren)
    return kq if kq <= INT64_MAX else None


def doi_voi_nhom(X, max_gui, Y, max_nhan, phi_bps, rnd):
    """exchangeWithPool: X, Y là dự trữ phía nhận vào và phía trả ra của nhóm.
    Trả (thanh_cong, vao_nhom, ra_nhom)."""
    B = 10000
    if rnd == SEND:
        if max_gui > INT64_MAX - X:
            return False, 0, 0
        x = max_gui
        y = _huge_divide(B - phi_bps, Y * x, B * X + (B - phi_bps) * x, False)
        return (y is not None and y != 0), x, (y or 0)
    if max_nhan >= Y:
        return False, 0, 0
    y = max_nhan
    x = _huge_divide(B, X * y, (Y - y) * (B - phi_bps), True)
    return (x is not None and x <= INT64_MAX - X), (x or 0), y


def nap_nhom_rong(a, b):
    """depositIntoEmptyPool: cổ phần = floor(sqrt(a*b))."""
    return isqrt(a * b)


def nap_nhom(rA, rB, T, maxA, maxB):
    """depositIntoNonEmptyPool: trả (cổ phần, lượng A, lượng B)."""
    s = min(T * maxA // rA, T * maxB // rB)
    return s, chia(s * rA, T, True), chia(s * rB, T, True)


def rut_nhom(co_phan, T, r):
    """getPoolWithdrawalAmount: floor(co_phan * r / T)."""
    return co_phan * r // T
