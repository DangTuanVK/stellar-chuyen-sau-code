//! Chương 14: tài khoản hợp đồng nhỏ nhất, dùng để xác thực với dịch vụ web theo SEP-45.
//! Một khóa Ed25519 duy nhất, đặt lúc tạo. Chỉ để minh họa, chưa kiểm toán.
#![no_std]
use soroban_sdk::{
    auth::{Context, CustomAccountInterface},
    contract, contracterror, contractimpl,
    crypto::Hash,
    symbol_short, BytesN, Env, Symbol, Vec,
};

const KHOA: Symbol = symbol_short!("khoa");

#[contracterror]
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum Loi {
    ChuaKhoiTao = 1401,
}

#[contract]
pub struct TaiKhoan;

#[contractimpl]
impl TaiKhoan {
    pub fn __constructor(env: Env, khoa: BytesN<32>) {
        env.storage().instance().set(&KHOA, &khoa);
    }
}

#[contractimpl]
impl CustomAccountInterface for TaiKhoan {
    type Signature = BytesN<64>;
    type Error = Loi;

    fn __check_auth(env: Env, bam: Hash<32>, chu_ky: BytesN<64>, _ngu_canh: Vec<Context>) -> Result<(), Loi> {
        let khoa: BytesN<32> = env.storage().instance().get(&KHOA).ok_or(Loi::ChuaKhoiTao)?;
        env.crypto().ed25519_verify(&khoa, &bam.into(), &chu_ky);
        Ok(())
    }
}
