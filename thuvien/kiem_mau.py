"""Kiểm dữ liệu mẫu và in bảng tra; ghi kết quả vào thuvien/ket-qua/mau.txt.

Chạy từ thư mục gốc của kho mã: python -m thuvien.kiem_mau
"""

from pathlib import Path

from thuvien import mau

dong = []
for ten, (hat, cong_khai) in mau.RFC8032.items():
    kp = mau.khoa(ten)
    assert kp.raw_public_key().hex() == cong_khai, ten  # khớp khóa công khai trong RFC 8032
    dong.append(f"{ten:9s} {kp.public_key}  {kp.secret}")
for ten in mau.TEN_NUT:
    dong.append(f"Nút {ten}     {mau.khoa_nut(ten).public_key}")
dong.append(f"Gốc (độc lập) {mau.khoa_goc().public_key}")
dong.append(f"Tài sản   {mau.VND.code}:{mau.VND.issuer}")
tx = mau.giao_dich_t_pay(0)
dong.append(f"T_pay (seq 1) băm {tx.hash_hex()}")
dong.append(f"T_pay XDR {tx.to_xdr()}")

ra = Path(__file__).parent / "ket-qua" / "mau.txt"
ra.write_text("\n".join(dong) + "\n", encoding="utf-8")
print("\n".join(dong))
