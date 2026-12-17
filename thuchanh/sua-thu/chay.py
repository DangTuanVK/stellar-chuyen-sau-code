#!/usr/bin/env python3
"""Phụ lục C, "Sửa thử một quy tắc": hai bản stellar-core sửa một dòng, chạy cạnh bản gốc.

  CORE_GOC=... CORE_PHI_NANG_2=... CORE_PHI_TOI_DA=... python chay.py

  phi-nang-2.patch  FEE_MULTIPLIER từ 10 xuống 2 (lựa chọn của phần mềm, ở hàng đợi)
  phi-toi-da.patch  khi áp dụng, thu đủ phí khai thay vì min(phí khai, phí cơ sở x số thao tác)
                    (quy tắc giao thức)
Thí nghiệm 1: gửi cùng giao dịch phí nâng tới nút gốc và nút sửa hàng đợi.
Thí nghiệm 2: mạng bốn nút, nút D chạy bản sửa phí; gửi một thanh toán khai phí 1000.
Kết quả: ket-qua/sua-thu.json. Chỉ để học: không nối bản sửa vào mạng công khai.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DAY = Path(__file__).resolve().parent
GOC = DAY.parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]
from stellar_sdk import (Account, Asset, CreateAccount, FeeBumpTransaction,  # noqa: E402
                         FeeBumpTransactionEnvelope, Payment, TransactionBuilder, xdr)

import nut  # noqa: E402
from kich_ban import Mang  # noqa: E402
from thuvien import mau  # noqa: E402

A, B, C = mau.ALICE, mau.BOB, mau.CAROL


def hang_doi(core, cong):
    """Phí nâng thấp nhất được nhận khi thay một giao dịch phí 100, một thao tác."""
    nut.CORE, d, kq = core, tempfile.mkdtemp(prefix="sua1-"), {}
    nut.lenh_doclap(argparse.Namespace(thu_muc=d, http=cong, peer=cong + 20, manual_close=True, them=None))
    try:
        m = Mang(d, cong)
        m.gui("tạo tài khoản", nut.khoa_root(), [CreateAccount(k.public_key, "1000") for k in (A, B, C)])
        t = m.dung(A, [Payment(B.public_key, Asset.native(), "1")])
        t.sign(A)
        kq["goc"] = nut.http(cong, "tx", {"blob": t.to_xdr()})["status"]
        for phi in (399, 400, 1999, 2000):
            f = FeeBumpTransactionEnvelope(FeeBumpTransaction(C.public_key, phi, t), nut.PASSPHRASE)
            f.sign(C)
            r = nut.http(cong, "tx", {"blob": f.to_xdr()})
            kq[phi] = r["status"] if "error" not in r else xdr.TransactionResult.from_xdr(r["error"]).result.code.name
            if r["status"] == "PENDING":
                break
    finally:
        nut.lenh_dung(argparse.Namespace(thu_muc=d))
    return kq


def mang4(core, core_d, cong):
    ten, d = ["A", "B", "C", "D"], tempfile.mkdtemp(prefix="sua2-")
    cg = {t: (cong + i, cong + 20 + i, 0) for i, t in enumerate(ten)}
    nhan = lambda t: core_d if t == "D" else core  # noqa: E731
    kq, pid = {"nhat_ky": []}, {}

    def chup(buoc):
        x = {}
        for t in ten:
            try:
                i = nut.info(cg[t][0])
                x[t] = [i["ledger"]["num"], i["ledger"]["hash"][:12], i["state"]]
            except OSError:
                x[t] = "không trả lời"
        kq["nhat_ky"].append({"buoc": buoc, "nut": x})
        print(buoc, x, flush=True)
    try:
        for t in ten:
            tm = os.path.join(d, t)
            os.makedirs(tm)
            Path(tm, "stellar-core.cfg").write_text(nut.cfg_nut(
                t, *cg[t], False, quorum=(75, ten), peers=[cg[u][1] for u in ten if u != t]))
            nut.CORE = nhan(t)
            nut.chay_core(tm, "new-db")
            nut.chay_core(tm, "new-hist", "local")
        for t in ten:
            nut.CORE = nhan(t)
            pid[t] = nut.chay_core(os.path.join(d, t), "run", nen=True)
        for t in ten:
            nut.cho(lambda: nut.info(cg[t][0]), "HTTP nút " + t)
            nut.nang_cap(cg[t][0], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60)))
        nut.cho(lambda: all(nut.info(cg[t][0])["state"] == "Synced!" and
                            nut.info(cg[t][0])["ledger"]["version"] == nut.GIAO_THUC for t in ten), "đồng bộ", han=300)
        chup("bốn nút đồng bộ, chưa có giao dịch")
        g = nut.khoa_root()
        tx = TransactionBuilder(Account(g.public_key, 0), nut.PASSPHRASE, 1000).add_time_bounds(0, 0)
        tx = tx.append_operation(CreateAccount(A.public_key, "1000")).build()
        tx.sign(g)
        kq["gui"] = nut.http(cg["A"][0], "tx", {"blob": tx.to_xdr()})["status"]
        n0 = nut.info(cg["A"][0])["ledger"]["num"]
        for k in range(4):
            nut.cho(lambda: nut.info(cg["A"][0])["ledger"]["num"] >= n0 + 2 * (k + 1), "thêm hai sổ cái", buoc=0.2)
            chup("sổ cái %d của nút A" % (n0 + 2 * (k + 1)))
        log = {t: Path(d, t, "nut.log").read_text(errors="replace") for t in ten}
        kq["loi_D"] = [re.sub(r"^\S+ ", "", x)[:300] for x in log["D"].splitlines() if re.search(r"\[[^]]*(ERROR|FATAL)\]", x)][:8]
        kq["loi_A"] = [re.sub(r"^\S+ ", "", x)[:300] for x in log["A"].splitlines() if re.search(r"\[[^]]*(ERROR|FATAL)\]", x)][:4]
        # Mã băm của sổ cái k là trường prev ở dòng "Got consensus" của sổ cái k + 1.
        kq["got_consensus"] = {t: [re.search(r"seq=(\d+), prev=(\w+), txs=(\d+).*?SIGNED\w*@(\w)", x).groups()
                                   for x in log[t].splitlines() if "Got consensus" in x][:6] for t in ("A", "D")}
        kq["canh_bao_D"] = [re.sub(r"^\S+ ", "", x)[:200] for x in log["D"].splitlines()
                            if re.search("Lost track|Lost sync|could NOT be fully", x)][:4]
        kq["D_con_chay"] = os.waitpid(pid["D"], os.WNOHANG)[0] == 0
    finally:
        nut.lenh_dung(argparse.Namespace(thu_muc=d))
        print("nhật ký:", d)
    return kq


if __name__ == "__main__":
    goc = os.environ["CORE_GOC"]
    kq = {"hang_doi": {"goc": hang_doi(goc, 12960), "sua": hang_doi(os.environ["CORE_PHI_NANG_2"], 12960)}}
    kq["mang4"] = mang4(goc, os.environ["CORE_PHI_TOI_DA"], 12960)
    (DAY / "ket-qua").mkdir(exist_ok=True)
    (DAY / "ket-qua" / "sua-thu.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(kq, indent=1, ensure_ascii=False))
