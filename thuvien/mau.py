"""Nhân vật, tài sản và giao dịch mẫu dùng xuyên suốt sách.

Khóa của bốn nhân vật lấy từ các véc-tơ kiểm thử Ed25519 công khai trong
RFC 8032, mục 7.1 (TEST 1, TEST 2, TEST 3, TEST SHA(abc)). Đây là khóa ai cũng
biết: chỉ dùng trên mạng độc lập hoặc mạng thử, không bao giờ giữ tài sản thật.

Khóa của bốn trình xác thực A--D sinh tất định: hạt giống = SHA-256 của chuỗi
"stellar-chuyen-sau/nut-<tên>".
"""

import hashlib
import warnings

from stellar_sdk import Asset, Keypair, Network, TransactionBuilder, Account

# Hạt giống 32 byte (RFC 8032, mục 7.1) và khóa công khai tương ứng trong RFC.
RFC8032 = {
    "Alice":    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
                 "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"),  # TEST 1
    "Bob":      ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
                 "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c"),  # TEST 2
    "Carol":    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
                 "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025"),  # TEST 3
    "AnchorVN": ("833fe62409237b9d62ec77587520911e9a759cec1d19755b7da901b96dca3d42",
                 "ec172b93ad5e563bf4932c70e1245034c35467ef2efd4d64ebf819683467e2bf"),  # TEST SHA(abc)
}


def khoa(ten: str) -> Keypair:
    """Cặp khóa của một nhân vật: Alice, Bob, Carol hoặc AnchorVN."""
    return Keypair.from_raw_ed25519_seed(bytes.fromhex(RFC8032[ten][0]))


ALICE, BOB, CAROL, ANCHORVN = (khoa(t) for t in ("Alice", "Bob", "Carol", "AnchorVN"))

# Khóa công khai mẫu của SEP-23 (chỉ dùng cho ví dụ strkey, không có khóa bí mật).
SEP23_G = "GA7QYNF7SOWQ3GLR2BGMZEHXAVIRZA4KVWLTJJFC7MGXUA74P7UJVSGZ"

# Trình xác thực của mạng 4 nút.
TEN_NUT = ("A", "B", "C", "D")


def khoa_nut(ten: str) -> Keypair:
    hat = hashlib.sha256(f"stellar-chuyen-sau/nut-{ten}".encode()).digest()
    return Keypair.from_raw_ed25519_seed(hat)


# Tài sản tín dụng mẫu do AnchorVN phát hành.
VND = Asset("VND", ANCHORVN.public_key)

# Mạng độc lập (passphrase mặc định của chế độ RUN_STANDALONE) và tài khoản gốc:
# khóa của tài khoản gốc có hạt giống = SHA-256(passphrase).
MANG_DOC_LAP = "Standalone Network ; February 2017"
MANG_THU = Network.TESTNET_NETWORK_PASSPHRASE


def khoa_goc(passphrase: str = MANG_DOC_LAP) -> Keypair:
    return Keypair.from_raw_ed25519_seed(hashlib.sha256(passphrase.encode()).digest())


def giao_dich_t_pay(so_thu_tu_hien_tai: int, passphrase: str = MANG_DOC_LAP):
    """Giao dịch T_pay: Alice trả Bob 10 XLM, phí 100 stroop, memo "hi".

    `so_thu_tu_hien_tai` là số thứ tự đang lưu trong tài khoản của Alice;
    giao dịch dùng số kế tiếp. Không đặt điều kiện trước (PRECOND_NONE), để
    byte của giao dịch chỉ phụ thuộc vào số thứ tự; stellar-sdk cảnh báo khi
    thiếu giới hạn thời gian, cảnh báo này được tắt có chủ ý.
    """
    tk = Account(ALICE.public_key, so_thu_tu_hien_tai)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        tx = (
            TransactionBuilder(tk, network_passphrase=passphrase, base_fee=100)
            .append_payment_op(destination=BOB.public_key, asset=Asset.native(), amount="10")
            .add_text_memo("hi")
            .build()
        )
    tx.sign(ALICE)
    return tx
