//! Chương 11: lời gọi giữa hai hợp đồng, hoàn tác và tái nhập. Cùng một mã, đăng ký ở hai
//! địa chỉ A và B.
#![no_std]
use soroban_sdk::{contract, contracterror, contractimpl, symbol_short, Address, Env, Symbol, Vec};

const DEM: Symbol = symbol_short!("dem");

#[contracterror]
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum Loi {
    CoY = 7,
}

#[contract]
pub struct GoiNhau;

#[contractimpl]
impl GoiNhau {
    /// Tăng bộ đếm (lưu persistent). co_loi: ghi xong mới trả lỗi.
    pub fn tang(env: Env, co_loi: bool) -> Result<u32, Loi> {
        let n: u32 = env.storage().persistent().get(&DEM).unwrap_or(0) + 1;
        env.storage().persistent().set(&DEM, &n);
        if co_loi {
            return Err(Loi::CoY);
        }
        Ok(n)
    }

    pub fn doc(env: Env) -> u32 {
        env.storage().persistent().get(&DEM).unwrap_or(0)
    }

    /// Tăng bộ đếm của mình, sau đó gọi b.tang(true) bằng try_call và bỏ qua lỗi.
    pub fn thu(env: Env, b: Address) -> bool {
        let n: u32 = env.storage().persistent().get(&DEM).unwrap_or(0) + 1;
        env.storage().persistent().set(&DEM, &n);
        GoiNhauClient::new(&env, &b).try_tang(&true).is_err()
    }

    /// Như `thu` nhưng gọi thẳng: lỗi của b lan lên.
    pub fn thang(env: Env, b: Address) {
        let n: u32 = env.storage().persistent().get(&DEM).unwrap_or(0) + 1;
        env.storage().persistent().set(&DEM, &n);
        GoiNhauClient::new(&env, &b).tang(&true);
    }

    /// Gọi b.chuyen(a): b gọi ngược lại a.doc() khi a còn trên ngăn xếp.
    pub fn vong(env: Env, b: Address) -> u32 {
        GoiNhauClient::new(&env, &b).chuyen(&env.current_contract_address())
    }

    pub fn chuyen(env: Env, a: Address) -> u32 {
        GoiNhauClient::new(&env, &a).doc()
    }

    /// Gọi lồng nhau: mỗi hợp đồng lấy địa chỉ đầu danh sách và chuyển phần còn lại.
    pub fn long_nhau(env: Env, ds: Vec<Address>) -> u32 {
        match ds.first() {
            Some(b) => 1 + GoiNhauClient::new(&env, &b).long_nhau(&ds.slice(1..)),
            None => 0,
        }
    }

    /// Gọi nối tiếp: lần lượt từng hợp đồng trong danh sách, cùng từ khung này.
    pub fn noi_tiep(env: Env, ds: Vec<Address>) -> u32 {
        let rong = Vec::new(&env);
        ds.iter().map(|b| 1 + GoiNhauClient::new(&env, &b).long_nhau(&rong)).sum()
    }

    /// try_call một hàm chạy mãi: hết ngân sách là lỗi không phục hồi được.
    pub fn het_lenh(env: Env, b: Address) -> bool {
        GoiNhauClient::new(&env, &b).try_lap_mai().is_err()
    }

    pub fn lap_mai(env: Env) {
        loop {
            env.ledger().sequence();
        }
    }
}

#[cfg(test)]
extern crate std;

#[cfg(test)]
mod test {
    use super::*;
    use std::println;

    const WASM: &[u8] = include_bytes!("../../target/wasm32v1-none/release/goi_nhau.wasm");

    fn hai() -> (Env, Address, Address) {
        let env = Env::default();
        let a = env.register(WASM, ());
        let b = env.register(WASM, ());
        (env, a, b)
    }

    #[test]
    fn try_call_hoan_tac() {
        let (env, a, b) = hai();
        let (ka, kb) = (GoiNhauClient::new(&env, &a), GoiNhauClient::new(&env, &b));
        assert_eq!(kb.tang(&false), 1);
        assert!(ka.thu(&b)); // B ghi 2 và trả lỗi; A bắt lỗi
        println!("KQ try_call: A={} B={}", ka.doc(), kb.doc());
        assert_eq!((ka.doc(), kb.doc()), (1, 1)); // ghi của B bị hoàn tác, ghi của A còn
    }

    #[test]
    fn goi_thang_hoan_tac_ca_hai() {
        let (env, a, b) = hai();
        let (ka, kb) = (GoiNhauClient::new(&env, &a), GoiNhauClient::new(&env, &b));
        let e = ka.try_thang(&b);
        println!("KQ call: {:?} A={} B={}", e, ka.doc(), kb.doc());
        assert!(e.is_err());
        assert_eq!((ka.doc(), kb.doc()), (0, 0));
    }

    #[test]
    fn tai_nhap() {
        let (env, a, b) = hai();
        let e = GoiNhauClient::new(&env, &a).try_vong(&b);
        println!("KQ tai_nhap: {:?}", e);
        assert!(e.is_err());
        // Lý do thật nằm trong sự kiện chẩn đoán; mã gọi chỉ thấy lỗi đã gộp.
        for x in env.host().get_diagnostic_events().unwrap().0.iter() {
            let d = std::format!("{}", x);
            if d.contains("re-entry") {
                println!("NK {}", d);
            }
        }
    }

    #[test]
    fn bo_nho_dinh() {
        let env = Env::default();
        let a = env.register(WASM, ());
        let k = GoiNhauClient::new(&env, &a);
        for n in 0..4u32 {
            let mut ds = Vec::new(&env);
            for _ in 0..n {
                ds.push_back(env.register(WASM, ()));
            }
            for (ten, long) in [("long_nhau", true), ("noi_tiep", false)] {
                let r = if long { k.long_nhau(&ds) } else { k.noi_tiep(&ds) };
                assert_eq!(r, n);
                let b = env.cost_estimate().budget();
                println!("KQ {} {}: cpu={} mem={}", ten, n, b.cpu_instruction_cost(), b.memory_bytes_cost());
            }
        }
    }

    #[test]
    fn try_call_khong_bat_het_ngan_sach() {
        let (env, a, b) = hai();
        let e = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            GoiNhauClient::new(&env, &a).try_het_lenh(&b)
        }));
        match e {
            Ok(x) => {
                println!("KQ het_ngan_sach: {:?}", x);
                assert!(x.is_err()); // không bao giờ là Ok(true): A không được chạy tiếp
            }
            Err(_) => println!("KQ het_ngan_sach: panic"),
        }
    }
}
