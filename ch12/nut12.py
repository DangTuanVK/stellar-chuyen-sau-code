"""Chương 12: tiện ích chung trên nút độc lập, mở rộng lớp Soroban của Chương 11: giao dịch
Soroban bất kỳ, đọc phí thực thu từ siêu dữ liệu, đối chiếu với phi.py, đọc TTL."""
import hashlib
import subprocess
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC), str(GOC / "mang"), str(GOC / "ch11"), str(GOC / "ch12")]

from stellar_sdk import (Account, Address, SorobanDataBuilder, StrKey,  # noqa: E402,F401
                         TransactionBuilder, scval, xdr)

import meta  # noqa: E402
import nut  # noqa: E402
import phi  # noqa: E402
from goi_hop_dong import Soroban, khoa_instance, khoa_ma  # noqa: E402

WASM = GOC / "hopdong" / "target" / "wasm32v1-none" / "release"
u32 = scval.to_uint32
PERS, TEMP = xdr.ContractDataDurability.PERSISTENT, xdr.ContractDataDurability.TEMPORARY


def bat(d, http, *them):
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "doclap", d, "--http", str(http), "--peer",
                    str(http + 20), "--manual-close"] + [x for t in (
                        "ENABLE_SOROBAN_DIAGNOSTIC_EVENTS=true", "EMIT_SOROBAN_TRANSACTION_META_EXT_V1=true", "TESTING_SOROBAN_HIGH_LIMIT_OVERRIDE=true") + them
                        for x in ("--them", t)], check=True, stdout=subprocess.DEVNULL)


def tat(d):
    subprocess.run([sys.executable, str(GOC / "mang" / "nut.py"), "dung", d], stdout=subprocess.DEVNULL)


def khoa_du_lieu(cid, k, loai=PERS):
    return xdr.LedgerKey(xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
        contract=Address(cid).to_xdr_sc_address(), key=k, durability=loai))


def khoa_tai_khoan(g):
    return xdr.LedgerKey.from_xdr_bytes(xdr.LedgerKey(xdr.LedgerEntryType.ACCOUNT, account=xdr.LedgerKeyAccount(
        nut.Keypair.from_public_key(g).xdr_account_id())).to_xdr_bytes())


class S12(Soroban):
    def cau_hinh(self):
        def doc(i):
            r = nut.http_post(self.m.q, "getledgerentryraw", {"key": [phi.khoa_cau_hinh(i).to_xdr()]})
            return xdr.LedgerEntry.from_xdr(r["entries"][0]["entry"]).data.config_setting
        return phi.tu_cau_hinh(doc)

    def gd(self, them_op, ro=(), rw=(), nguon=None, lenh=50_000_000, doc=20_000, ghi=20_000, phi_tn=50_000_000,
           da_luu=(), phi_bh=100):
        """Như Soroban.dung, thêm: nguồn khác root, danh sách mục đã lưu trữ cần khôi phục."""
        nguon = nguon or self.goc
        seq, _ = nut.seq_tai_khoan(self.m.q, nguon.public_key)
        b = TransactionBuilder(Account(nguon.public_key, seq), nut.PASSPHRASE, base_fee=phi_bh)
        them_op(b)
        sd = SorobanDataBuilder().set_resources(lenh, doc, ghi).set_read_only(list(ro)).set_read_write(
            list(rw)).set_resource_fee(phi_tn).build()
        if da_luu:
            sd.ext = xdr.SorobanTransactionDataExt(1, resource_ext=xdr.SorobanResourcesExtV0(
                [xdr.Uint32(i) for i in da_luu]))
        b.set_soroban_data(sd)
        b.add_time_bounds(0, 0)
        tx = b.build()
        tx.sign(nguon)
        return tx

    def sieu_du_lieu(self, h):
        for lcm in meta.doc(self.m.d):
            for t in lcm.v2.tx_processing if lcm.v == 2 else []:
                if t.result.transaction_hash.hash.hex() == h:
                    return t
        return None

    def chay(self, ten, them_op, **kw):
        """Dựng, gửi, đóng sổ cái; thêm vào kết quả phần phí trong meta và phần tính lại."""
        tx = self.gd(them_op, **kw)
        kq = self.gui(ten, tx)
        t = self.sieu_du_lieu(tx.hash_hex()) if "so_cai" in kq else None
        if t is not None:
            sm = t.tx_apply_processing.v4.soroban_meta
            if sm is not None and sm.ext.v == 1:
                x = sm.ext.v1
                ts = self.cau_hinh()
                p = phi.phi_khong_hoan(phi.tai_nguyen_gd(tx.to_xdr_object()), ts[0])
                kq["phi"] = {"khong_hoan": x.total_non_refundable_resource_fee_charged.int64,
                             "hoan_duoc": x.total_refundable_resource_fee_charged.int64,
                             "thue": x.rent_fee_charged.int64, "tinh_lai_khong_hoan": sum(p.values())}
        return kq

    def muc(self, k):
        """(kích thước XDR, sổ cái cuối còn sống, trạng thái) qua cổng truy vấn."""
        r = nut.http_post(self.m.q, "getledgerentry", {"key": [k.to_xdr()]})
        e = r["entries"][0]
        return {"so_cai": r["ledgerSeq"] if "ledgerSeq" in r else r.get("ledger"), "trang_thai": e.get("state"),
                "ttl": e.get("liveUntilLedgerSeq", e.get("ttl")),
                "byte": len(xdr.LedgerEntry.from_xdr(e["entry"]).to_xdr_bytes()) if e.get("entry") else 0}

    def trien_khai(self, wasm, salt):
        import goi_hop_dong as g
        g.SALT = hashlib.sha256(salt).digest()
        ma = hashlib.sha256(wasm).digest()
        cid = g.dia_chi_hop_dong(self.goc.public_key)
        km, ki = khoa_ma(ma), khoa_instance(cid)
        if self.muc(km)["trang_thai"] != "live":
            self.chay("tải mã", lambda b: b.append_upload_contract_wasm_op(wasm), rw=[km])
        r = self.chay("tạo hợp đồng", lambda b: b.append_create_contract_op(
            ma, self.goc.public_key, salt=g.SALT, auth=[g.uy_quyen_tao(self.goc.public_key, ma)]), ro=[km], rw=[ki])
        assert r["ma"] == "txSUCCESS", r
        return cid, km, ki


def goi(cid, f, *ds, auth=None):
    return lambda b: b.append_invoke_contract_function_op(cid, f, list(ds), auth=auth)
