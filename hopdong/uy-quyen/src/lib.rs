//! Chương 12: ủy quyền theo cây lời gọi. Ba vai trong một mã: ví giữ số dư (Vi), hợp đồng
//! hoán đổi gọi hai ví (HoanDoi), và một tài khoản tùy biến có hạn mức (HanMuc).
//! Chỉ để minh họa: chưa kiểm toán, nap() cho ai cũng in được tiền.
#![no_std]
use soroban_sdk::{
    auth::{Context, CustomAccountInterface},
    contract, contracterror, contractimpl,
    crypto::Hash,
    symbol_short, Address, BytesN, Env, Symbol, TryFromVal, Vec,
};

const KHOA: Symbol = symbol_short!("khoa");
const HAN: Symbol = symbol_short!("han");

#[contracterror]
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum Loi {
    ThieuTien = 1,
    DaKhoiTao = 2,
    QuaHanMuc = 3,
    LoiGoiLa = 4,
}

#[contract]
pub struct Vi;

#[contractimpl]
impl Vi {
    pub fn nap(env: Env, ai: Address, n: i128) {
        let d = env.storage().persistent();
        d.set(&ai, &(d.get::<_, i128>(&ai).unwrap_or(0) + n));
    }

    pub fn so_du(env: Env, ai: Address) -> i128 {
        env.storage().persistent().get(&ai).unwrap_or(0)
    }

    /// Chuyển n từ `tu` sang `den`; `tu` phải cho phép đúng lời gọi này.
    pub fn chuyen(env: Env, tu: Address, den: Address, n: i128) -> Result<(), Loi> {
        tu.require_auth();
        let d = env.storage().persistent();
        let con = d.get::<_, i128>(&tu).unwrap_or(0) - n;
        if n < 0 || con < 0 {
            return Err(Loi::ThieuTien);
        }
        d.set(&tu, &con);
        d.set(&den, &(d.get::<_, i128>(&den).unwrap_or(0) + n));
        Ok(())
    }
}

#[contract]
pub struct HoanDoi;

#[contractimpl]
impl HoanDoi {
    /// a đưa nx ở ví x, b đưa ny ở ví y. Cả hai cùng cho phép, trong một giao dịch.
    pub fn doi(env: Env, a: Address, b: Address, x: Address, y: Address, nx: i128, ny: i128) {
        a.require_auth();
        b.require_auth();
        ViClient::new(&env, &x).chuyen(&a, &b, &nx);
        ViClient::new(&env, &y).chuyen(&b, &a, &ny);
    }
}

#[contract]
pub struct HanMuc;

#[contractimpl]
impl HanMuc {
    pub fn khoi_tao(env: Env, khoa: BytesN<32>, han: i128) -> Result<(), Loi> {
        if env.storage().instance().has(&KHOA) {
            return Err(Loi::DaKhoiTao);
        }
        env.storage().instance().set(&KHOA, &khoa);
        env.storage().instance().set(&HAN, &han);
        Ok(())
    }
}

#[contractimpl]
impl CustomAccountInterface for HanMuc {
    type Signature = BytesN<64>;
    type Error = Loi;

    /// Chữ ký đúng khóa, và mỗi lời gọi được ký phải là chuyen() không quá hạn mức.
    fn __check_auth(
        env: Env,
        bam: Hash<32>,
        chu_ky: BytesN<64>,
        ngu_canh: Vec<Context>,
    ) -> Result<(), Loi> {
        let khoa: BytesN<32> = env.storage().instance().get(&KHOA).unwrap();
        let han: i128 = env.storage().instance().get(&HAN).unwrap();
        env.crypto().ed25519_verify(&khoa, &bam.into(), &chu_ky);
        for c in ngu_canh.iter() {
            let Context::Contract(g) = c else {
                return Err(Loi::LoiGoiLa);
            };
            if g.fn_name != symbol_short!("chuyen") {
                return Err(Loi::LoiGoiLa);
            }
            let n = i128::try_from_val(&env, &g.args.get(2).unwrap()).unwrap();
            if n > han {
                return Err(Loi::QuaHanMuc);
            }
        }
        Ok(())
    }
}

#[cfg(test)]
extern crate std;

#[cfg(test)]
mod test {
    use super::*;
    use soroban_sdk::{
        testutils::{Address as _, AuthorizedFunction, AuthorizedInvocation, MockAuth, MockAuthInvoke},
        IntoVal, Val,
    };
    use std::{println, string::String};

    struct San {
        env: Env,
        a: Address,
        b: Address,
        x: Address,
        y: Address,
        d: Address,
    }

    fn san() -> San {
        let env = Env::default();
        let (a, b) = (Address::generate(&env), Address::generate(&env));
        let (x, y, d) = (env.register(Vi, ()), env.register(Vi, ()), env.register(HoanDoi, ()));
        ViClient::new(&env, &x).nap(&a, &100);
        ViClient::new(&env, &y).nap(&b, &500);
        San { env, a, b, x, y, d }
    }

    impl San {
        fn so_du(&self) -> [i128; 4] {
            let (x, y) = (ViClient::new(&self.env, &self.x), ViClient::new(&self.env, &self.y));
            [x.so_du(&self.a), x.so_du(&self.b), y.so_du(&self.a), y.so_du(&self.b)]
        }
        fn ten(&self, p: &Address) -> &'static str {
            [(&self.a, "Alice"), (&self.b, "Bob"), (&self.x, "X"), (&self.y, "Y"), (&self.d, "D")]
                .iter().find(|c| c.0 == p).unwrap().1
        }
        fn in_cay(&self, t: &AuthorizedInvocation, sau: usize) {
            if let AuthorizedFunction::Contract((c, f, _)) = &t.function {
                println!("KQ   {}{}.{:?}", String::from("  ").repeat(sau), self.ten(c), f);
            }
            t.sub_invocations.iter().for_each(|s| self.in_cay(s, sau + 1));
        }
    }

    /// Máy chủ tự ghi lại cây ủy quyền cần có cho từng địa chỉ.
    #[test]
    fn ghi_cay() {
        let s = san();
        s.env.mock_all_auths();
        HoanDoiClient::new(&s.env, &s.d).doi(&s.a, &s.b, &s.x, &s.y, &10, &50);
        for (ai, t) in s.env.auths() {
            println!("KQ {}:", s.ten(&ai));
            s.in_cay(&t, 0);
        }
        assert_eq!(s.so_du(), [90, 10, 50, 450]);
    }

    #[derive(Clone, Copy, Debug, PartialEq)]
    enum Cay {
        Du,       // D.doi -> X.chuyen
        ThieuCon, // chỉ D.doi
        TachRoi,  // D.doi và X.chuyen là hai cây riêng
        SaiSo,    // D.doi -> X.chuyen với số tiền khác
    }

    fn thu(cay: Cay) -> (bool, [i128; 4]) {
        let s = san();
        let env = &s.env;
        let doi: Vec<Val> = (&s.a, &s.b, &s.x, &s.y, 10i128, 50i128).into_val(env);
        let nx = if cay == Cay::SaiSo { 11i128 } else { 10 };
        let cx = MockAuthInvoke { contract: &s.x, fn_name: "chuyen",
            args: (&s.a, &s.b, nx).into_val(env), sub_invokes: &[] };
        let cy = MockAuthInvoke { contract: &s.y, fn_name: "chuyen",
            args: (&s.b, &s.a, 50i128).into_val(env), sub_invokes: &[] };
        let (con_a, con_b) = ([cx.clone()], [cy]);
        let goc = |con| MockAuthInvoke { contract: &s.d, fn_name: "doi", args: doi.clone(), sub_invokes: con };
        let day_du = matches!(cay, Cay::Du | Cay::SaiSo);
        let (ga, gb) = (goc(if day_du { &con_a[..] } else { &[] }), goc(&con_b[..]));
        let mut ds = std::vec![MockAuth { address: &s.a, invoke: &ga }, MockAuth { address: &s.b, invoke: &gb }];
        if cay == Cay::TachRoi {
            ds.push(MockAuth { address: &s.a, invoke: &cx });
        }
        let kq = HoanDoiClient::new(env, &s.d).mock_auths(&ds)
            .try_doi(&s.a, &s.b, &s.x, &s.y, &10, &50).is_ok();
        (kq, s.so_du())
    }

    #[test]
    fn bon_cay() {
        for c in [Cay::Du, Cay::ThieuCon, Cay::TachRoi, Cay::SaiSo] {
            let (ok, d) = thu(c);
            println!("KQ {:?}: {} {:?}", c, if ok { "qua" } else { "từ chối" }, d);
            assert_eq!(ok, c == Cay::Du);
            assert_eq!(d, if ok { [90, 10, 50, 450] } else { [100, 0, 0, 500] });
        }
    }
}
