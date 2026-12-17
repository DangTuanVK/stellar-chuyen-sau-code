//! Chương 12: ba loại lưu trữ, gia hạn thời hạn sống và kích thước mục.
//! loai: 0 = tạm thời, 1 = bền vững, 2 = instance.
#![no_std]
use soroban_sdk::{contract, contractevent, contractimpl, Bytes, Env};

#[contract]
pub struct LuuTru;

#[contractevent]
pub struct BaoTin {
    pub noi_dung: Bytes,
}

/// n byte 0, n <= 1024.
fn rong(env: &Env, n: u32) -> Bytes {
    Bytes::from_slice(env, &[0u8; 1024][..n as usize])
}

#[contractimpl]
impl LuuTru {
    /// Ghi một giá trị n byte vào khóa k của loại lưu trữ đã chọn.
    pub fn ghi(env: Env, loai: u32, k: u32, n: u32) {
        let v = rong(&env, n);
        match loai {
            0 => env.storage().temporary().set(&k, &v),
            1 => env.storage().persistent().set(&k, &v),
            _ => env.storage().instance().set(&k, &v),
        }
    }

    /// Độ dài giá trị ở khóa k; None nếu không có.
    pub fn doc(env: Env, loai: u32, k: u32) -> Option<u32> {
        let v: Option<Bytes> = match loai {
            0 => env.storage().temporary().get(&k),
            1 => env.storage().persistent().get(&k),
            _ => env.storage().instance().get(&k),
        };
        v.map(|b| b.len())
    }

    pub fn xoa(env: Env, loai: u32, k: u32) {
        match loai {
            0 => env.storage().temporary().remove(&k),
            1 => env.storage().persistent().remove(&k),
            _ => env.storage().instance().remove(&k),
        }
    }

    /// Nếu TTL hiện tại <= nguong, kéo TTL lên den sổ cái kể từ sổ cái này.
    pub fn gia_han(env: Env, loai: u32, k: u32, nguong: u32, den: u32) {
        match loai {
            0 => env.storage().temporary().extend_ttl(&k, nguong, den),
            1 => env.storage().persistent().extend_ttl(&k, nguong, den),
            _ => env.storage().instance().extend_ttl(nguong, den),
        }
    }

    /// Phát một sự kiện mang n byte (phí hoàn được).
    pub fn bao(env: Env, n: u32) {
        BaoTin { noi_dung: rong(&env, n) }.publish(&env);
    }

    /// Đặt một ConfigUpgradeSet (XDR) vào mục tạm thời có khóa là SHA-256 của nội dung:
    /// đúng chỗ stellar-core tìm khi bỏ phiếu nâng cấp cấu hình mạng.
    pub fn nang_cap(env: Env, b: Bytes) {
        let k: Bytes = env.crypto().sha256(&b).into();
        env.storage().temporary().set(&k, &b);
        env.storage().temporary().extend_ttl(&k, 1000, 1000);
    }
}
