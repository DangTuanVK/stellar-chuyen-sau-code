#!/usr/bin/env python3
"""Chương 10: bắt kịp trực tuyến trên mạng 4 nút (nối tiếp thí nghiệm tắt lâu của Chương 8).

  STELLAR_CORE=/đường/dẫn/stellar-core python bat_kip_mang.py [THU_MUC_TAM] [--http 12540]

Mạng A--D (code/mang/nut.py). D bị tắt sau vài sổ cái; kho lịch sử của A được thêm vào cấu
hình của D (kho của chính D thiếu các sổ cái D bỏ lỡ); D được bật lại quanh sổ cái --bat, khi
láng giềng không còn giữ thông điệp SCP của các slot D thiếu. D phải đợi điểm kiểm 63 được
công bố để bắt kịp từ kho. Kết quả: ket-qua/bat-kip-mang.json (mất khoảng 7 phút).
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang")]
import nut  # noqa: E402

CAN = re.compile(r"Lost track|buffered\. mBuffered|Waiting for trigger|Starting catchup|toLedger|lastClosedLedger|"
                 r"Verifying ledger|against SCP hash|History chain|Applying buckets|downloading and verifying buckets|"
                 r"Catchup finished|Changing state|apply-buffered|Ledger close complete|Got consensus|Caught up|"
                 r"Downloading, unzipping")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12540)
    p.add_argument("--bat", type=int, default=40)
    p.add_argument("--toi", type=int, default=72)
    a = p.parse_args()
    d = Path(a.thu_muc or tempfile.mkdtemp(prefix="ch10-mang-")).resolve()
    cli = [sys.executable, str(GOC / "mang" / "nut.py")]
    so = lambda i: nut.info(a.http + i)["ledger"]["num"]  # noqa: E731
    try:
        subprocess.run(cli + ["mang4", str(d), "--http", str(a.http), "--peer", str(a.http + 20),
                              "--so-ledger", "4"], check=True)
        pid = int((d / "D" / "core.pid").read_text())
        lcl = so(3)
        nut.dung_pid(pid)
        cfg = d / "D" / "stellar-core.cfg"
        cfg.write_text(cfg.read_text() + '\n[HISTORY.a]\nget="cp ../A/lich-su/{0} {1}"\n')
        print("tắt D ở sổ cái", lcl, flush=True)
        nut.cho(lambda: so(0) >= a.bat, "mạng tới sổ cái %d" % a.bat, han=600, buoc=1)
        vt = (d / "D" / "nut.log").stat().st_size
        bat = so(0)
        t0 = time.time()
        nut.chay_core(str(d / "D"), "run", nen=True)
        print("bật D khi mạng ở sổ cái", bat, flush=True)
        nut.cho(lambda: so(0) >= a.toi and so(3) >= a.toi, "D đuổi kịp sổ cái %d" % a.toi, han=420, buoc=1)
        kq = {"lcl_D_luc_tat": lcl, "mang_luc_bat_lai": bat, "giay_toi_khi_xong": round(time.time() - t0, 1),
              "cuoi": {t: [nut.info(a.http + i)["ledger"]["num"], nut.info(a.http + i)["state"]]
                       for i, t in enumerate("ABCD")}}
    finally:
        subprocess.run(cli + ["dung", str(d)])
    with open(d / "D" / "nut.log", "rb") as f:
        f.seek(vt)
        dong = f.read().decode(errors="replace").split("\n")
    kq["nhat_ky_D"] = [re.sub(r"^\S+T(\S+) \S+ ", r"\1 ", x)[:190] for x in dong if CAN.search(x)]
    (GOC / "ch10" / "ket-qua" / "bat-kip-mang.json").write_text(json.dumps(kq, indent=1, ensure_ascii=False),
                                                                encoding="utf8")
    print({k: v for k, v in kq.items() if k != "nhat_ky_D"})


if __name__ == "__main__":
    main()
