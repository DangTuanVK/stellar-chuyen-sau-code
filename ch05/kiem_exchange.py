#!/usr/bin/env python3
"""Đối chiếu dex.py với các bộ số kiểm thử của stellar-core (transactions/test/ExchangeTests.cpp).

Chương trình đọc thẳng tệp kiểm thử: với TEST_CASE "ExchangeV10", mỗi SECTION khai báo một
lambda (checkExchangeV10 hoặc check) ánh xạ tham số vào lời gọi exchangeV10; chương trình
dựng lại ánh xạ đó và chạy từng lời gọi bằng dex.exchange_v10. Với TEST_CASE "Exchange with
liquidity pools", mỗi lời gọi validate(...) không nằm trong REQUIRE_THROWS được chạy bằng
dex.doi_voi_nhom. Kết quả: ket-qua/kiem-exchange.txt.

  python kiem_exchange.py [ĐƯỜNG_DẪN_ExchangeTests.cpp]
"""

import re
import sys
from pathlib import Path

import dex

DAY = Path(__file__).resolve().parent
MAC_DINH = DAY.parents[1] / "code-stellar/stellar-core/src/transactions/test/ExchangeTests.cpp"
HANG = {"INT64_MAX": dex.INT64_MAX, "INT32_MAX": 2**31 - 1,
        "RoundingType::NORMAL": dex.NORMAL, "send": dex.SEND, "recv": dex.RECV,
        "RoundingType::PATH_PAYMENT_STRICT_SEND": dex.SEND,
        "RoundingType::PATH_PAYMENT_STRICT_RECEIVE": dex.RECV,
        "true": True, "false": False}


def tach_doi_so(s):
    """Tách danh sách đối số theo dấu phẩy ở mức ngoặc 0."""
    out, sau, cap = [], "", 0
    for c in s:
        if c in "({":
            cap += 1
        elif c in ")}":
            cap -= 1
        if c == "," and cap == 0:
            out.append(sau.strip())
            sau = ""
        else:
            sau += c
    if sau.strip():
        out.append(sau.strip())
    return out


def goi(text, ten, tu=0):
    """Mọi lời gọi ten(...) trong text: (vị trí, chuỗi đối số)."""
    for m in re.finditer(r"\b" + re.escape(ten) + r"\s*\(", text[tu:]):
        i = tu + m.end()
        cap, j = 1, i
        while cap:
            cap += {"(": 1, ")": -1}.get(text[j], 0)
            j += 1
        yield tu + m.start(), text[i:j - 1]


def gia_tri(bt, bien):
    bt = " ".join(bt.split())
    if bt in bien:
        return bien[bt]
    if bt in HANG:
        return HANG[bt]
    bt2 = bt
    for k, v in sorted(HANG.items(), key=lambda kv: -len(kv[0])):
        bt2 = bt2.replace(k, str(v))
    return eval(bt2.replace("/", "//"), {}, {})  # số nguyên: "/" của C++ là chia nguyên


def kiem_v10(text, dong_cua):
    a = text.index('TEST_CASE("ExchangeV10"')
    b = text.index('TEST_CASE("Adjust Offer"')
    phan = text[a:b]
    dong, sai = [], []
    lam = None
    vt_lam = [(m.start(), m.group(1)) for m in
              re.finditer(r"auto (checkExchangeV10|check) =\s*\[\]\s*\(", phan)]
    for vt, ten in vt_lam:
        # tham số lambda
        k = phan.index("(", vt + phan[vt:].index("[]"))
        cap, j = 1, k + 1
        while cap:
            cap += {"(": 1, ")": -1}.get(phan[j], 0)
            j += 1
        tham = [t.split("=")[0].split()[-1] for t in tach_doi_so(phan[k + 1:j - 1])]
        _, ds = next(goi(phan, "exchangeV10", j))
        ds = tach_doi_so(ds)  # (phiên bản, p, mWS, mWR, mSS, mSR, round)
        ket = vt_lam[vt_lam.index((vt, ten)) + 1][0] if (vt, ten) != vt_lam[-1] else len(phan)
        for p, dso in goi(phan[:ket], ten, j):
            if "[]" in phan[p:p + 30]:
                continue
            ds_goi = tach_doi_so(dso)
            m = re.match(r"Price\{(\d+),\s*(\d+)\}", ds_goi[0])
            n, d = int(m.group(1)), int(m.group(2))
            bien = {}
            for t, v in zip(tham[1:], ds_goi[1:]):
                bien[t] = v if t == "protocolVersion" else gia_tri(v, {})
            v29 = not ("protocolVersion" in bien and "V_28" in bien["protocolVersion"])
            mWS, mWR, mSS, mSR = (gia_tri(x, bien) for x in ds[2:6])
            rnd = gia_tri(ds[6], bien)
            wr, ss, _ = dex.exchange_v10(n, d, mWS, mWR, mSS, mSR, rnd, v29)
            mong = (bien["wheatReceive"], bien["sheepSend"])
            so_dong = dong_cua(a + p)
            dong.append(f"ExchangeTests.cpp:{so_dong}  Price{{{n},{d}}} "
                        f"exchangeV10({mWS if mWS < dex.INT64_MAX else 'MAX'}, "
                        f"{mWR if mWR < dex.INT64_MAX else 'MAX'}, "
                        f"{mSS if mSS < dex.INT64_MAX else 'MAX'}, "
                        f"{mSR if mSR < dex.INT64_MAX else 'MAX'}, {rnd}"
                        f"{'' if v29 else ', V_28'}) = {(wr, ss)}  mong đợi {mong}"
                        f"  {'khớp' if (wr, ss) == mong else 'SAI'}")
            if (wr, ss) != mong:
                sai.append(dong[-1])
    return dong, sai


def kiem_nhom(text, dong_cua):
    a = text.index('TEST_CASE("Exchange with liquidity pools"')
    phan = text[a:]
    dong, sai = [], []
    for p, dso in goi(phan, "validate"):
        truoc = phan[max(0, p - 40):p]
        if "REQUIRE_THROWS" in truoc or "auto validate" in truoc or "[]" in dso[:3]:
            continue
        if "int64_t reservesToPool" in dso:
            continue
        x = [gia_tri(v, {}) for v in tach_doi_so(dso)]
        X, maxGui, Y, maxNhan, phi, rnd, tc, vao, ra = x
        ok, v, r = dex.doi_voi_nhom(X, maxGui, Y, maxNhan, phi, rnd)
        khop = (ok == tc) and (not ok or (v, r) == (vao, ra))
        dong.append(f"ExchangeTests.cpp:{dong_cua(a + p)}  nhóm X={X} Y={Y} phí={phi} {rnd}"
                    f" -> {(ok, v, r) if ok else (False,)}  mong đợi "
                    f"{(tc, vao, ra) if tc else (False,)}  {'khớp' if khop else 'SAI'}")
        if not khop:
            sai.append(dong[-1])
    return dong, sai


def main():
    tep = Path(sys.argv[1]) if len(sys.argv) > 1 else MAC_DINH
    text = tep.read_text()

    def dong_cua(vt):
        return text.count("\n", 0, vt) + 1

    d1, s1 = kiem_v10(text, dong_cua)
    d2, s2 = kiem_nhom(text, dong_cua)
    tom = (f"exchangeV10: {len(d1) - len(s1)}/{len(d1)} khớp; "
           f"exchangeWithPool: {len(d2) - len(s2)}/{len(d2)} khớp")
    ra = "\n".join(["# Đối chiếu dex.py với ExchangeTests.cpp (stellar-core v30.0.0)", tom, ""]
                   + d1 + [""] + d2) + "\n"
    (DAY / "ket-qua").mkdir(exist_ok=True)
    (DAY / "ket-qua" / "kiem-exchange.txt").write_text(ra)
    print(tom)
    for s in s1 + s2:
        print(s)
    return 1 if s1 or s2 else 0


if __name__ == "__main__":
    sys.exit(main())
