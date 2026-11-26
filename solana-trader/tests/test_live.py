import base64
import json

import pandas as pd
import pytest
from solders.hash import Hash
from solders.keypair import Keypair
from solders.message import MessageV0
from solders.system_program import TransferParams, transfer
from solders.transaction import VersionedTransaction

from tests.conftest import make_ohlc
from trader.live import jupiter as J
from trader.live.bot import Bot, BotConfig, LiveBroker, PaperBroker
from trader.live.wallet import WalletError, parse_secret
from trader.system import SystemConfig


# ------------------------------------------------------------------ wallet
def test_parse_phantom_base58_and_json_array():
    kp = Keypair()
    assert parse_secret(str(kp)).pubkey() == kp.pubkey()          # Phantom export format
    assert parse_secret(json.dumps(list(bytes(kp)))).pubkey() == kp.pubkey()  # solana-keygen


def test_invalid_key_error_does_not_leak_secret():
    secret = "notavalidkey" * 5
    with pytest.raises(WalletError) as e:
        parse_secret(secret)
    assert secret not in str(e.value)


# ----------------------------------------------------------------- jupiter
def _unsigned_tx(payer: Keypair, extra_signer: Keypair | None = None) -> str:
    to = extra_signer.pubkey() if extra_signer else Keypair().pubkey()
    ix = transfer(TransferParams(from_pubkey=(extra_signer or payer).pubkey(), to_pubkey=to, lamports=1))
    msg = MessageV0.try_compile(payer.pubkey(), [ix], [], Hash.default())
    n = msg.header.num_required_signatures
    from solders.signature import Signature
    tx = VersionedTransaction.populate(msg, [Signature.default()] * n)
    return base64.b64encode(bytes(tx)).decode()


def test_sign_transaction_valid_signature():
    kp = Keypair()
    signed = VersionedTransaction.from_bytes(base64.b64decode(J.sign_transaction(_unsigned_tx(kp), kp)))
    assert signed.verify_with_results() == [True]


def test_refuse_to_sign_foreign_fee_payer():
    with pytest.raises(J.JupiterError):
        J.sign_transaction(_unsigned_tx(Keypair()), Keypair())


def test_refuse_multi_signer_transactions():
    kp = Keypair()
    with pytest.raises(J.JupiterError):
        J.sign_transaction(_unsigned_tx(kp, extra_signer=Keypair()), kp)


def test_quote_price_both_directions():
    sell = {"inputMint": J.SOL_MINT, "outputMint": J.USDC_MINT, "inAmount": "2000000000", "outAmount": "300000000"}
    buy = {"inputMint": J.USDC_MINT, "outputMint": J.SOL_MINT, "inAmount": "150000000", "outAmount": "1000000000"}
    assert J.quote_price_usd(sell) == pytest.approx(150)
    assert J.quote_price_usd(buy) == pytest.approx(150)


class FakeHTTP:
    def __init__(self, quote_body, swap_body=None, status=200):
        self.quote_body, self.swap_body, self.status, self.calls = quote_body, swap_body, status, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(("GET", url, params))
        return _Resp(self.status, self.quote_body)

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append(("POST", url, json))
        return _Resp(self.status, self.swap_body)


class _Resp:
    def __init__(self, code, body):
        self.status_code, self._b, self.text = code, body, str(body)

    def json(self):
        return self._b


def test_jupiter_client_requests():
    q = {"inputMint": J.SOL_MINT, "outputMint": J.USDC_MINT, "inAmount": "1000000000", "outAmount": "150000000"}
    http = FakeHTTP(q, {"swapTransaction": "abc"})
    jup = J.Jupiter(session=http)
    assert jup.quote(J.SOL_MINT, J.USDC_MINT, 10**9)["outAmount"] == "150000000"
    assert jup.swap_transaction(q, "Pubkey111")== "abc"
    body = http.calls[-1][2]
    assert body["wrapAndUnwrapSol"] and body["userPublicKey"] == "Pubkey111"
    assert http.calls[0][2]["slippageBps"] == 50
    with pytest.raises(J.JupiterError):
        J.Jupiter(session=FakeHTTP({"error": "x"}, status=400)).quote(J.SOL_MINT, J.USDC_MINT, 1)


# --------------------------------------------------------------------- bot
class FakeMarket:
    def __init__(self, sol, btc, last=None):
        self.sol, self.btc, self.last = sol, btc, last

    def daily(self, symbol):
        return self.sol if symbol == "SOL-USD" else self.btc

    def last_hour_close(self, symbol):
        return self.last if self.last is not None else float(self.sol["close"].iloc[-1])


def _uptrend():
    return make_ohlc(400, seed=2, drift=0.01, vol=0.01), make_ohlc(400, seed=3, drift=0.005, vol=0.01, start=30000)


def _paper_bot(tmp_path, market, **kw):
    cfg = BotConfig(state_dir=tmp_path, paper_initial_usd=1000, max_trade_usd=10_000, **kw)
    broker = PaperBroker(cfg, jupiter=None, market=market)
    return Bot(cfg, broker, SystemConfig(), market), broker


def test_paper_bot_buys_in_uptrend_then_holds(tmp_path):
    sol, btc = _uptrend()
    bot, broker = _paper_bot(tmp_path, FakeMarket(sol, btc))
    rec = bot.step()
    assert rec["action"] == "buy" and rec["status"] == "filled(paper)"
    s, u = broker.balances()
    assert s > 0.03 and u < 1000
    assert bot.step()["reason"] == "candle already processed"
    assert (tmp_path / "journal.csv").read_text().count("\n") == 2


def test_state_survives_restart(tmp_path):
    sol, btc = _uptrend()
    m = FakeMarket(sol, btc)
    bot, _ = _paper_bot(tmp_path, m)
    bot.step()
    bot2, _ = _paper_bot(tmp_path, m)
    assert bot2.step()["reason"] == "candle already processed"


def test_kill_switch(tmp_path):
    sol, btc = _uptrend()
    bot, broker = _paper_bot(tmp_path, FakeMarket(sol, btc))
    (tmp_path / "STOP").write_text("")
    assert bot.step()["action"] == "none"
    assert broker.balances()[1] == 1000


def test_price_sanity_blocks_trading_and_gives_up(tmp_path):
    sol, btc = _uptrend()
    bot, broker = _paper_bot(tmp_path, FakeMarket(sol, btc))
    bot.market.last = float(sol.close.iloc[-1]) * 1.10   # market says +10%: data disagree
    broker.market = FakeMarket(sol, btc)                   # broker sees the other price
    for _ in range(3):
        assert bot.step()["action"] == "skip"
    assert bot.step()["reason"] == "candle already processed"  # gave up after 3 failures
    assert broker.balances()[1] == 1000


def test_circuit_breaker_flattens(tmp_path):
    sol, btc = _uptrend()
    m = FakeMarket(sol, btc)
    bot, broker = _paper_bot(tmp_path, m)
    bot.step()
    # simulate crash: next candle 70% lower
    crash = sol.copy()
    nxt = crash.index[-1] + pd.Timedelta(days=1)
    crash.loc[nxt] = crash.iloc[-1] * 0.3
    m.sol = crash
    rec = bot.step()
    assert bot.state.halted
    assert rec["action"] == "sell"
    assert broker.balances()[0] == pytest.approx(0.03)


def test_downtrend_stays_in_usdc(tmp_path):
    sol = make_ohlc(400, seed=2, drift=-0.01, vol=0.01)
    btc = make_ohlc(400, seed=3, drift=-0.005, vol=0.01, start=30000)
    bot, broker = _paper_bot(tmp_path, FakeMarket(sol, btc))
    rec = bot.step()
    assert rec["action"] == "hold" and rec["target"] == 0
    assert broker.balances() == (0.03, 1000)


def test_max_trade_cap_spreads_rebalance(tmp_path):
    sol, btc = _uptrend()
    cfg = BotConfig(state_dir=tmp_path, paper_initial_usd=1000, max_trade_usd=300)
    m = FakeMarket(sol, btc)
    broker = PaperBroker(cfg, None, m)
    bot = Bot(cfg, broker, SystemConfig(), m)
    amounts = [bot.step().get("usd_amount") for _ in range(5)]
    assert amounts[0] == 300 and amounts[1] == 300
    assert bot.step()["reason"] == "candle already processed"


class FakeRPC:
    def __init__(self, sol=1.0, usdc=100.0):
        self.sol, self.usdc, self.sent = sol, usdc, []

    def sol_balance(self, o):
        return self.sol

    def token_balance(self, o, m):
        return self.usdc

    def send_transaction(self, tx):
        self.sent.append(tx)
        return "sig123"

    def confirm(self, s):
        return True


class FakeJup:
    def __init__(self, price=150.0, impact="0.0001"):
        self.price, self.impact = price, impact

    def quote(self, i, o, amount, slippage_bps=50):
        if i == J.SOL_MINT:
            out = int(amount / 1e9 * self.price * 1e6)
        else:
            out = int(amount / 1e6 / self.price * 1e9)
        return {"inputMint": i, "outputMint": o, "inAmount": str(amount), "outAmount": str(out),
                "priceImpactPct": self.impact}

    def swap_transaction(self, q, owner):
        return "TX"


def test_live_broker_refuses_high_price_impact(tmp_path, monkeypatch):
    kp = Keypair()
    cfg = BotConfig(mode="live", state_dir=tmp_path)
    b = LiveBroker(cfg, kp, FakeRPC(), FakeJup(impact="0.02"))
    with pytest.raises(J.JupiterError, match="price impact"):
        b.swap("buy", 50, 150.0)


def test_live_broker_full_swap_path(tmp_path, monkeypatch):
    kp = Keypair()
    rpc = FakeRPC()
    monkeypatch.setattr("trader.live.bot.sign_transaction", lambda tx, k: "SIGNED:" + tx)
    b = LiveBroker(BotConfig(mode="live", state_dir=tmp_path), kp, rpc, FakeJup())
    res = b.swap("sell", 75, 150.0)
    assert res["status"] == "confirmed" and rpc.sent == ["SIGNED:TX"]
