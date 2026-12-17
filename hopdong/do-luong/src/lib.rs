//! Chương 11: hợp đồng đo chi phí. Mỗi hàm cô lập một loại công việc:
//! không làm gì, tính toán thuần trong Wasm, qua lại ranh giới máy chủ, băm.
#![no_std]
use soroban_sdk::{contract, contractimpl, Bytes, BytesN, Env};

#[contract]
pub struct DoLuong;

#[contractimpl]
impl DoLuong {
    /// Không làm gì: chi phí cố định của một lời gọi.
    pub fn khong() {}

    /// n vòng lặp thuần Wasm (bộ sinh đồng dư tuyến tính), không gọi máy chủ.
    pub fn lap(n: u32) -> u32 {
        let mut x: u32 = 1;
        for _ in 0..n {
            x = x.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        }
        x
    }

    /// n lần gọi một hàm máy chủ rẻ (get_ledger_sequence).
    pub fn qua_lai(env: Env, n: u32) -> u32 {
        let mut x: u32 = 0;
        for _ in 0..n {
            x = x.wrapping_add(env.ledger().sequence());
        }
        x
    }

    /// Một lần SHA-256 bằng hàm máy chủ.
    pub fn bam(env: Env, b: Bytes) -> BytesN<32> {
        env.crypto().sha256(&b).to_bytes()
    }
}

#[cfg(test)]
extern crate std;

#[cfg(test)]
mod test {
    use super::*;
    use soroban_sdk::{
        symbol_short, testutils::Ledger, vec, xdr::ContractCostType, IntoVal, Symbol, Val,
    };
    use std::{format, println, string::String, vec::Vec};

    const WASM: &[u8] = include_bytes!("../../target/wasm32v1-none/release/do_luong.wasm");

    /// In một dòng JSON: tổng và từng loại chi phí khác 0 của lời gọi vừa xong.
    fn in_ngan_sach(env: &Env, ten: &str) {
        let b = env.cost_estimate().budget();
        let loai: Vec<String> = ContractCostType::VARIANTS
            .iter()
            .filter_map(|t| {
                let k = b.tracker(*t);
                (k.iterations > 0).then(|| {
                    format!(
                        "[\"{}\",{},{},{},{}]",
                        t.name(), k.iterations, k.inputs.map_or(-1, |x| x as i64), k.cpu, k.mem
                    )
                })
            })
            .collect();
        println!(
            "NGAN_SACH {{\"ten\":\"{}\",\"cpu\":{},\"mem\":{},\"loai\":[{}]}}",
            ten, b.cpu_instruction_cost(), b.memory_bytes_cost(), loai.join(",")
        );
    }

    #[test]
    fn do_chi_phi() {
        let env = Env::default();
        env.ledger().set_sequence_number(100);
        let id = env.register(WASM, ());
        let kh = DoLuongClient::new(&env, &id);
        kh.khong();
        in_ngan_sach(&env, "khong");
        for n in [0u32, 1000, 2000] {
            kh.lap(&n);
            in_ngan_sach(&env, &format!("lap {n}"));
        }
        for n in [0u32, 100, 200] {
            kh.qua_lai(&n);
            in_ngan_sach(&env, &format!("qua_lai {n}"));
        }
        for n in [0usize, 64, 1024] {
            let b = Bytes::from_slice(&env, &std::vec![7u8; n]);
            kh.bam(&b);
            in_ngan_sach(&env, &format!("bam {n}"));
        }
    }

    #[test]
    fn val_64_bit() {
        let env = Env::default();
        let in_val = |ten: &str, v: Val| println!("VAL {} {:#x}", ten, v.get_payload());
        in_val("false", false.into_val(&env));
        in_val("true", true.into_val(&env));
        in_val("void", ().into_val(&env));
        in_val("u32:7", 7u32.into_val(&env));
        in_val("u32:1000", 1000u32.into_val(&env));
        in_val("i32:-2", (-2i32).into_val(&env));
        in_val("i64:-1", (-1i64).into_val(&env));
        in_val("u64:1000000", 1_000_000u64.into_val(&env));
        in_val("i128:-5", (-5i128).into_val(&env));
        in_val("sym:hello", symbol_short!("hello").into_val(&env));
        in_val("sym:escrow", symbol_short!("escrow").into_val(&env));
        in_val("sym:transfer", symbol_short!("transfer").into_val(&env));
        // Không vừa 56 bit / 9 ký tự: thành đối tượng, thân là handle.
        in_val("u64:2^56", (1u64 << 56).into_val(&env));
        in_val("sym:transfer_from", Symbol::new(&env, "transfer_from").into_val(&env));
        in_val("vec", vec![&env, 1u32].into_val(&env));
    }
}
