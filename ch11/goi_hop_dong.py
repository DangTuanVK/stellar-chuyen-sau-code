#!/usr/bin/env python3
"""Chương 11: tải lên, tạo và gọi hợp đồng do-luong trên nút stellar-core thật.

  STELLAR_CORE=/đường/dẫn/stellar-core python goi_hop_dong.py [THU_MUC_TAM] [--http 12600]

Nút độc lập đóng sổ cái thủ công, bật ENABLE_SOROBAN_DIAGNOSTIC_EVENTS để meta chứa các sự
kiện core_metrics (cpu_insn, mem_byte...). Chạy hai nút: giới hạn khởi tạo của giao thức (trần bộ
nhớ 2 MB, không đủ để khởi tạo hợp đồng Rust thông thường) và giới hạn cao của cờ thử nghiệm
TESTING_SOROBAN_HIGH_LIMIT_OVERRIDE. Tham số chi phí như nhau ở cả hai. Không dùng RPC: vết truy cập, tài nguyên và phí
do chương trình tự khai. Các bước:
  1. đọc tham số chi phí CPU từ cấu hình mạng (CONFIG_SETTING 6), so với mặc định của máy chủ;
  2. tải mã, tạo hợp đồng, gọi các hàm với tài nguyên đủ;
  3. gọi với giới hạn lệnh quá thấp, gọi hàm không tồn tại, và gọi với vết truy cập thiếu mã.
Kết quả: ket-qua/goi-hop-dong.json.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang"), str(GOC / "ch11")]

from stellar_sdk import (Account, Address, SorobanDataBuilder, StrKey,  # noqa: E402
                         TransactionBuilder, scval, xdr)

import meta  # noqa: E402
import nut  # noqa: E402
from chi_phi import tham_so  # noqa: E402
from kich_ban import Mang  # noqa: E402

WASM = GOC / "hopdong" / "target" / "wasm32v1-none" / "release" / "do_luong.wasm"
SALT = hashlib.sha256(b"stellar-chuyen-sau/ch11").digest()
PHI = 20_000_000


def khoa_ma(h):
    return xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_CODE,
                         contract_code=xdr.LedgerKeyContractCode(hash=xdr.Hash(h)))


def khoa_instance(cid):
    return xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
        contract=Address(cid).to_xdr_sc_address(),
        key=xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
        durability=xdr.ContractDataDurability.PERSISTENT))


def tien_anh(nguon):
    return xdr.ContractIDPreimage(
        xdr.ContractIDPreimageType.CONTRACT_ID_PREIMAGE_FROM_ADDRESS,
        from_address=xdr.ContractIDPreimageFromAddress(Address(nguon).to_xdr_sc_address(), xdr.Uint256(SALT)))


def dia_chi_hop_dong(nguon):
    """SHA-256(HashIDPreimage ENVELOPE_TYPE_CONTRACT_ID {network id, tiền ảnh})."""
    p = xdr.HashIDPreimage(xdr.EnvelopeType.ENVELOPE_TYPE_CONTRACT_ID, contract_id=xdr.HashIDPreimageContractID(
        network_id=xdr.Hash(hashlib.sha256(nut.PASSPHRASE.encode()).digest()), contract_id_preimage=tien_anh(nguon)))
    return StrKey.encode_contract(hashlib.sha256(p.to_xdr_bytes()).digest())


def uy_quyen_tao(nguon, ma):
    """Ủy quyền tạo hợp đồng bằng chính tài khoản nguồn giao dịch."""
    return xdr.SorobanAuthorizationEntry(
        credentials=xdr.SorobanCredentials(xdr.SorobanCredentialsType.SOROBAN_CREDENTIALS_SOURCE_ACCOUNT),
        root_invocation=xdr.SorobanAuthorizedInvocation(
            function=xdr.SorobanAuthorizedFunction(
                xdr.SorobanAuthorizedFunctionType.SOROBAN_AUTHORIZED_FUNCTION_TYPE_CREATE_CONTRACT_V2_HOST_FN,
                create_contract_v2_host_fn=xdr.CreateContractArgsV2(
                    contract_id_preimage=tien_anh(nguon),
                    executable=xdr.ContractExecutable(xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM,
                                                      wasm_hash=xdr.Hash(ma)),
                    constructor_args=[])),
            sub_invocations=[]))


class Soroban:
    def __init__(self, d, http):
        self.m, self.goc = Mang(d, http), nut.khoa_root()

    def dung(self, them_op, ro=(), rw=(), lenh=10_000_000, ghi=3_200, doc=0):
        seq, _ = nut.seq_tai_khoan(self.m.q, self.goc.public_key)
        b = TransactionBuilder(Account(self.goc.public_key, seq), nut.PASSPHRASE, base_fee=100)
        them_op(b)
        b.set_soroban_data(SorobanDataBuilder().set_resources(lenh, doc, ghi).set_read_only(list(ro))
                           .set_read_write(list(rw)).set_resource_fee(PHI).build())
        b.add_time_bounds(0, 0)
        tx = b.build()
        tx.sign(self.goc)
        return tx

    def gui(self, ten, tx):
        g = nut.http(self.m.h, "tx", {"blob": tx.to_xdr()})
        if g.get("status") != "PENDING":
            kq = {"ten": ten, "trang_thai": g.get("status"),
                  "loi": xdr.TransactionResult.from_xdr(g["error"]).result.code.name if "error" in g else None}
            print(kq)
            return kq
        nut.dong_tay(self.m.h)
        h = tx.hash_hex()
        kq = {"ten": ten, **meta.ket_qua(self.m.d, h)}
        so_do, loi = {}, []
        for lcm in meta.doc(self.m.d):
            for t in lcm.v2.tx_processing if lcm.v == 2 else []:
                if t.result.transaction_hash.hash.hex() != h:
                    continue
                v4 = t.tx_apply_processing.v4
                rv = v4.soroban_meta.return_value if v4.soroban_meta else None
                kq["tra_ve"] = None if rv is None else str(scval.to_native(rv))
                for e in v4.diagnostic_events:
                    b = e.event.body.v0
                    tp = [str(scval.to_native(x)) if x.type != xdr.SCValType.SCV_ERROR else
                          "%s/%s" % (x.error.type.name, x.error.code.name if x.error.code else "") for x in b.topics]
                    if tp[0] == "core_metrics":
                        so_do[tp[1]] = b.data.u64.uint64
                    elif tp[0] == "error":
                        d = b.data
                        while d.type == xdr.SCValType.SCV_VEC:
                            d = d.vec.sc_vec[0]
                        loi.append([tp[1], str(scval.to_native(d))])
        kq["so_do"] = {k: so_do[k] for k in ("cpu_insn", "mem_byte", "read_entry", "write_entry",
                                             "ledger_read_byte", "ledger_write_byte") if k in so_do}
        kq["loi_chan_doan"] = loi
        print(kq)
        return kq


def tham_so_mang(q):
    """[(a, b)] của 95 loại chi phí CPU, đọc từ mục CONFIG_SETTING của nút."""
    k = xdr.LedgerKey(xdr.LedgerEntryType.CONFIG_SETTING, config_setting=xdr.LedgerKeyConfigSetting(
        xdr.ConfigSettingID.CONFIG_SETTING_CONTRACT_COST_PARAMS_CPU_INSTRUCTIONS))
    r = nut.http_post(q, "getledgerentryraw", {"key": [k.to_xdr()]})
    c = xdr.LedgerEntry.from_xdr(r["entries"][0]["entry"]).data.config_setting
    return [(x.const_term.int64, x.linear_term.int64) for x in c.contract_cost_params_cpu_insns.contract_cost_params]


def dung_nut(d, http, cao=True):
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", d, "--http", str(http), "--peer",
                    str(http + 20), "--manual-close", "--them", "ENABLE_SOROBAN_DIAGNOSTIC_EVENTS=true"]
                   + (["--them", "TESTING_SOROBAN_HIGH_LIMIT_OVERRIDE=true"] if cao else []), check=True)


def trien_khai(s, wasm):
    """Tải mã và tạo hợp đồng; trả về (địa chỉ, khóa mã, khóa instance, [kết quả])."""
    ma = hashlib.sha256(wasm).digest()
    lenh = 2_500_000  # vừa giới hạn khởi tạo
    cid = dia_chi_hop_dong(s.goc.public_key)
    km, ki = khoa_ma(ma), khoa_instance(cid)
    kq = [s.gui("tải mã", s.dung(lambda b: b.append_upload_contract_wasm_op(wasm), rw=[km], lenh=lenh)),
          s.gui("tạo hợp đồng", s.dung(lambda b: b.append_create_contract_op(
              ma, s.goc.public_key, salt=SALT, auth=[uy_quyen_tao(s.goc.public_key, ma)]), ro=[km], rw=[ki], lenh=lenh))]
    return cid, km, ki, kq


def main():
    p = argparse.ArgumentParser()
    p.add_argument("thu_muc", nargs="?")
    p.add_argument("--http", type=int, default=12600)
    a = p.parse_args()
    d = a.thu_muc or tempfile.mkdtemp(prefix="ch11-")
    kq = {}
    dung_nut(d + "/thap", a.http, cao=False)
    try:
        kq["gioi_han_khoi_tao"] = trien_khai(Soroban(d + "/thap", a.http), WASM.read_bytes())[3]
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d + "/thap"])
    a.http += 4
    d += "/cao"
    dung_nut(d, a.http)
    try:
        s = Soroban(d, a.http)
        mang = tham_so_mang(s.m.q)
        mac_dinh = tham_so(GOC.parent / "code-stellar/rs-soroban-env/soroban-env-host/src/budget.rs")
        ten = [x.name for x in xdr.ContractCostType]
        bo = lambda t: t.replace("_", "").lower()  # noqa: E731
        md = {bo(k): v["cpu"] for k, v in mac_dinh.items()}
        kq["tham_so"] = {"so_loai": len(mang), "khac_mac_dinh": {
            t: {"mang": list(m), "mac_dinh": list(md[bo(t)])} for t, m in zip(ten, mang) if tuple(md[bo(t)]) != m}}
        wasm = WASM.read_bytes()
        cid, km, ki, kq["trien_khai"] = trien_khai(s, wasm)
        kq["hop_dong"], kq["wasm_byte"] = cid, len(wasm)
        goi = lambda f, *ds: (lambda b: b.append_invoke_contract_function_op(cid, f, list(ds)))  # noqa: E731
        u = scval.to_uint32
        kq["goi"] = [s.gui(t, s.dung(goi(f, *ds), ro=[ki, km])) for t, f, ds in (
            ("khong", "khong", ()), ("lap 1000", "lap", (u(1000),)), ("lap 2000", "lap", (u(2000),)),
            ("qua_lai 100", "qua_lai", (u(100),)), ("qua_lai 200", "qua_lai", (u(200),)),
            ("bam 64", "bam", (scval.to_bytes(b"\x07" * 64),)), ("bam 1024", "bam", (scval.to_bytes(b"\x07" * 1024),)))]
        kq["loi"] = [
            s.gui("lap 1000, giới hạn 250000 lệnh", s.dung(goi("lap", u(1000)), ro=[ki, km], lenh=250_000)),
            s.gui("gọi hàm không tồn tại", s.dung(goi("khong_co"), ro=[ki, km])),
            s.gui("sai kiểu đối số", s.dung(goi("lap", scval.to_bool(True)), ro=[ki, km])),
            s.gui("vết truy cập thiếu mã hợp đồng", s.dung(goi("khong"), ro=[ki])),
            s.gui("khai 300 triệu lệnh (quá giới hạn mạng)", s.dung(goi("khong"), ro=[ki, km], lenh=300_000_000))]
    finally:
        subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d])
        (GOC / "ch11" / "ket-qua" / "goi-hop-dong.json").write_text(
            json.dumps(kq, indent=1, ensure_ascii=False), encoding="utf8")
    print(json.dumps(kq["tham_so"], indent=1)[:1500])


if __name__ == "__main__":
    main()
