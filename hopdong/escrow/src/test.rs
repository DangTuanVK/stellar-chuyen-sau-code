extern crate std;
use super::*;
use soroban_sdk::{
    testutils::{
        Address as _, AuthorizedFunction, AuthorizedInvocation, Events as _, IssuerFlags, Ledger as _,
        MockAuth, MockAuthInvoke, StellarAssetContract,
    },
    token::StellarAssetClient,
    IntoVal, Symbol,
};
use std::println;

const WASM: &[u8] = include_bytes!("../../target/wasm32v1-none/release/escrow.wasm");
const HAN: u64 = 2_000_000;

struct San {
    env: Env,
    alice: Address,
    bob: Address,
    carol: Address,
    sac: StellarAssetContract,
    e: Address,
}

/// Alice giữ 1.000 đơn vị; đồng hồ ở 1.000.000 giây.
fn san() -> San {
    let env = Env::default();
    env.ledger().set_timestamp(1_000_000);
    let sac = env.register_stellar_asset_contract_v2(Address::generate(&env));
    let [alice, bob, carol] = [0; 3].map(|_| Address::generate(&env));
    StellarAssetClient::new(&env, &sac.address()).mock_all_auths().mint(&alice, &1000);
    let e = env.register(WASM, ());
    San { env, alice, bob, carol, sac, e }
}

impl San {
    fn hd(&self) -> EscrowContractClient<'_> {
        EscrowContractClient::new(&self.env, &self.e)
    }
    fn so_du(&self) -> [i128; 3] {
        let t = TokenClient::new(&self.env, &self.sac.address());
        [t.balance(&self.alice), t.balance(&self.bob), t.balance(&self.e)]
    }
    fn tao(&self) -> u64 {
        self.hd().mock_all_auths().create(
            &self.alice, &self.bob, &self.carol, &self.sac.address(), &400, &HAN)
    }
    fn chi_phi(&self, ten: &str) {
        let r = self.env.cost_estimate().resources();
        println!("KQ CP {ten}: lệnh={} bộ_nhớ={} đọc={} ghi={} byte_ghi={} sự_kiện={}", r.instructions, r.mem_bytes,
            r.memory_read_entries + r.disk_read_entries, r.write_entries, r.write_bytes, r.contract_events_size_bytes);
    }
}

#[test]
fn giai_ngan() {
    let s = san();
    let id = s.tao();
    s.chi_phi("create");
    assert_eq!(s.so_du(), [600, 0, 400]);
    s.hd().mock_all_auths().release(&id, &s.carol);
    s.chi_phi("release");
    println!("KQ sự kiện của release: {}", s.env.events().all().events().len());
    assert_eq!(s.so_du(), [600, 400, 0]);
    assert_eq!(s.hd().get(&id).unwrap().state, State::Released);
    // Không giải ngân hai lần.
    assert_eq!(s.hd().mock_all_auths().try_release(&id, &s.alice), Err(Ok(Error::NotFunded)));
}

#[test]
fn hoan_lai() {
    let s = san();
    let id = s.tao();
    s.env.set_auths(&[]); // refund không cần chữ ký nào
    assert_eq!(s.hd().try_refund(&id), Err(Ok(Error::TooEarly)));
    s.env.ledger().set_timestamp(HAN - 1);
    assert_eq!(s.hd().try_refund(&id), Err(Ok(Error::TooEarly)));
    s.env.ledger().set_timestamp(HAN);
    s.hd().refund(&id);
    s.chi_phi("refund");
    assert_eq!(s.so_du(), [1000, 0, 0]);
}

#[test]
fn sai_dau_vao() {
    let s = san();
    let c = |n: i128, h: u64| s.hd().mock_all_auths().try_create(
        &s.alice, &s.bob, &s.carol, &s.sac.address(), &n, &h);
    assert_eq!(c(0, HAN), Err(Ok(Error::InvalidAmount)));
    assert_eq!(c(1, 1_000_000), Err(Ok(Error::InvalidDeadline)));
    assert!(c(1001, HAN).is_err()); // quá số dư: lỗi của token
    assert_eq!(s.so_du(), [1000, 0, 0]);
    assert!(s.hd().get(&0).is_none()); // bộ đếm và mục ký quỹ đều được hoàn tác
    let id = s.tao();
    assert_eq!(id, 0);
    assert_eq!(s.hd().mock_all_auths().try_release(&id, &s.bob), Err(Ok(Error::NotAllowed)));
}

/// Alice phải ký create() kèm nút con transfer(); release() không cần chữ ký cho việc chuyển tiền.
#[test]
fn cay_uy_quyen() {
    let s = san();
    let id = s.tao();
    let (t, ten) = (s.sac.address(), |x: &str| Symbol::new(&s.env, x));
    let cay = AuthorizedInvocation {
        function: AuthorizedFunction::Contract((s.e.clone(), ten("create"),
            (&s.alice, &s.bob, &s.carol, &t, 400i128, HAN).into_val(&s.env))),
        sub_invocations: std::vec![AuthorizedInvocation {
            function: AuthorizedFunction::Contract((t.clone(), ten("transfer"),
                (&s.alice, &s.e, 400i128).into_val(&s.env))),
            sub_invocations: std::vec![],
        }],
    };
    assert_eq!(s.env.auths(), std::vec![(s.alice.clone(), cay)]);
    s.hd().mock_all_auths().release(&id, &s.carol);
    let a = s.env.auths();
    assert!(a.len() == 1 && a[0].0 == s.carol && a[0].1.sub_invocations.is_empty());

    // Chỉ ký nút gốc: bị từ chối, dù mock_all_auths ở trên vẫn qua.
    let kq = s.hd().mock_auths(&[MockAuth {
        address: &s.alice,
        invoke: &MockAuthInvoke {
            contract: &s.e, fn_name: "create",
            args: (&s.alice, &s.bob, &s.carol, &t, 100i128, HAN).into_val(&s.env), sub_invokes: &[],
        },
    }]).try_create(&s.alice, &s.bob, &s.carol, &t, &100, &HAN);
    assert!(kq.is_err());
}

/// Tổ chức phát hành khóa số dư của hợp đồng: cả hai lối ra đều đóng cho tới khi mở khóa.
#[test]
fn phat_hanh_khoa() {
    let s = san();
    s.sac.issuer().set_flag(IssuerFlags::RevocableFlag);
    let id = s.tao();
    let ad = StellarAssetClient::new(&s.env, &s.sac.address());
    ad.mock_all_auths().set_authorized(&s.e, &false);
    s.env.ledger().set_timestamp(HAN);
    let loi = s.hd().mock_all_auths().try_release(&id, &s.carol);
    println!("KQ khóa: release {:?}", loi);
    assert!(loi.is_err() && s.hd().try_refund(&id).is_err());
    assert_eq!(s.hd().get(&id).unwrap().state, State::Funded);
    ad.mock_all_auths().set_authorized(&s.e, &true);
    s.hd().refund(&id);
    assert_eq!(s.so_du(), [1000, 0, 0]);
}

/// Tổ chức phát hành bật thu hồi trước khi số dư của hợp đồng được tạo: rút được tiền ký quỹ.
#[test]
fn phat_hanh_thu_hoi() {
    let s = san();
    s.sac.issuer().set_flag(IssuerFlags::RevocableFlag);
    s.sac.issuer().set_flag(IssuerFlags::ClawbackEnabledFlag);
    let id = s.tao();
    StellarAssetClient::new(&s.env, &s.sac.address()).mock_all_auths().clawback(&s.e, &400);
    assert_eq!(s.so_du(), [600, 0, 0]);
    assert!(s.hd().mock_all_auths().try_release(&id, &s.carol).is_err());
    assert_eq!(s.hd().get(&id).unwrap().state, State::Funded);
}

/// Token giả luôn trả lỗi số 5 khi chuyển.
mod token_loi {
    use super::*;
    #[contracterror]
    pub enum LoiToken {
        BatKy = 5,
    }
    #[contract]
    pub struct TokenLoi;
    #[contractimpl]
    impl TokenLoi {
        pub fn transfer(_tu: Address, _den: Address, _n: i128) -> Result<(), LoiToken> {
            Err(LoiToken::BatKy)
        }
    }
}

/// Lỗi của hợp đồng được gọi lan ra ngoài với nguyên mã số, và bị đọc theo bảng lỗi của mình.
#[test]
fn ma_loi_lan() {
    let s = san();
    let t = s.env.register(token_loi::TokenLoi, ());
    let kq = s.hd().mock_all_auths().try_create(&s.alice, &s.bob, &s.carol, &t, &400, &HAN);
    println!("KQ mã lỗi lan: {:?}", kq);
    assert_eq!(kq, Err(Ok(Error::TooEarly))); // TooEarly = 5, dù create() không bao giờ trả lỗi này
}
