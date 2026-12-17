//! Chương 13: hợp đồng ký quỹ. Người mua gửi token vào hợp đồng; người mua hoặc trọng tài
//! giải ngân cho người bán; quá hạn mà chưa giải ngân thì tiền quay về người mua.
//! Chỉ để minh họa, chưa kiểm toán.
#![no_std]
use soroban_sdk::{
    contract, contracterror, contractevent, contractimpl, contracttype, token::TokenClient,
    Address, Env,
};

const DAY: u32 = 17_280; // sổ cái mỗi ngày, nếu mỗi sổ cái 5 giây
const EXTEND_TO: u32 = 30 * DAY;
const THRESHOLD: u32 = EXTEND_TO - DAY;

#[contracttype]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Funded = 0,
    Released = 1,
    Refunded = 2,
}

#[contracttype]
#[derive(Clone, Debug, PartialEq)]
pub struct Escrow {
    pub buyer: Address,
    pub seller: Address,
    pub arbiter: Address,
    pub token: Address,
    pub amount: i128,
    pub deadline: u64, // giây, so với thời điểm đóng sổ cái
    pub state: State,
}

#[contracttype]
pub enum DataKey {
    NextId,      // instance
    Escrow(u64), // persistent
}

#[contracterror]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    NotFound = 1,
    InvalidAmount = 2,
    InvalidDeadline = 3,
    NotFunded = 4,
    TooEarly = 5,
    NotAllowed = 6,
}

#[contractevent]
pub struct Created {
    #[topic]
    pub id: u64,
    pub buyer: Address,
    pub seller: Address,
    pub amount: i128,
}

#[contractevent(data_format = "single-value")]
pub struct Closed {
    #[topic]
    pub id: u64,
    pub state: State,
}

#[contract]
pub struct EscrowContract;

#[contractimpl]
impl EscrowContract {
    /// Người mua gửi `amount` token vào hợp đồng. Trả về số hiệu ký quỹ.
    pub fn create(
        env: Env,
        buyer: Address,
        seller: Address,
        arbiter: Address,
        token: Address,
        amount: i128,
        deadline: u64,
    ) -> Result<u64, Error> {
        buyer.require_auth();
        if amount <= 0 {
            return Err(Error::InvalidAmount);
        }
        if deadline <= env.ledger().timestamp() {
            return Err(Error::InvalidDeadline);
        }
        let id: u64 = env.storage().instance().get(&DataKey::NextId).unwrap_or(0);
        env.storage().instance().set(&DataKey::NextId, &(id + 1));
        env.storage().instance().extend_ttl(THRESHOLD, EXTEND_TO);

        let e = Escrow {
            buyer: buyer.clone(), seller: seller.clone(), arbiter, token,
            amount, deadline, state: State::Funded,
        };
        save(&env, id, &e);
        TokenClient::new(&env, &e.token).transfer(&buyer, env.current_contract_address(), &amount);
        Created { id, buyer, seller, amount }.publish(&env);
        Ok(id)
    }

    /// Người mua hoặc trọng tài giải ngân cho người bán.
    pub fn release(env: Env, id: u64, by: Address) -> Result<(), Error> {
        by.require_auth();
        let e = load(&env, id)?;
        if by != e.buyer && by != e.arbiter {
            return Err(Error::NotAllowed);
        }
        let to = e.seller.clone();
        close(&env, id, e, State::Released, &to)
    }

    /// Quá hạn, ai cũng gọi được: tiền chỉ có thể về người mua.
    pub fn refund(env: Env, id: u64) -> Result<(), Error> {
        let e = load(&env, id)?;
        if env.ledger().timestamp() < e.deadline {
            return Err(Error::TooEarly);
        }
        let to = e.buyer.clone();
        close(&env, id, e, State::Refunded, &to)
    }

    pub fn get(env: Env, id: u64) -> Option<Escrow> {
        env.storage().persistent().get(&DataKey::Escrow(id))
    }
}

fn load(env: &Env, id: u64) -> Result<Escrow, Error> {
    let e: Escrow = env.storage().persistent().get(&DataKey::Escrow(id)).ok_or(Error::NotFound)?;
    if e.state != State::Funded {
        return Err(Error::NotFunded);
    }
    Ok(e)
}

fn save(env: &Env, id: u64, e: &Escrow) {
    let key = DataKey::Escrow(id);
    env.storage().persistent().set(&key, e);
    env.storage().persistent().extend_ttl(&key, THRESHOLD, EXTEND_TO);
}

/// Ghi trạng thái trước, chuyển tiền sau.
fn close(env: &Env, id: u64, mut e: Escrow, state: State, to: &Address) -> Result<(), Error> {
    e.state = state;
    save(env, id, &e);
    TokenClient::new(env, &e.token).transfer(&env.current_contract_address(), to, &e.amount);
    Closed { id, state }.publish(env);
    Ok(())
}

#[cfg(test)]
mod test;
