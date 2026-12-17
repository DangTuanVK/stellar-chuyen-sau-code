//! Hợp đồng nhỏ nhất của sách: kiểm môi trường build và kiểm thử Soroban.
#![no_std]
use soroban_sdk::{contract, contractimpl, symbol_short, vec, Env, Symbol, Vec};

#[contract]
pub struct Chao;

#[contractimpl]
impl Chao {
    /// Trả về ["Chao", ten].
    pub fn chao(env: Env, ten: Symbol) -> Vec<Symbol> {
        vec![&env, symbol_short!("Chao"), ten]
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn chao_alice() {
        let env = Env::default();
        let id = env.register(Chao, ());
        let kh = ChaoClient::new(&env, &id);
        let kq = kh.chao(&symbol_short!("Alice"));
        assert_eq!(kq, vec![&env, symbol_short!("Chao"), symbol_short!("Alice")]);
    }
}
