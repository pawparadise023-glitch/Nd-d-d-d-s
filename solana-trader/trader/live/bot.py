"""The bot: once per completed daily candle, compute the target SOL exposure
with the SAME function the backtest uses, compare with the wallet, and swap
SOL<->USDC through Jupiter if needed.

Safety layers (any one of them blocks trading):
  * paper mode by default; live needs --live AND TRADER_LIVE_CONFIRM set,
  * kill switch: create the file <state_dir>/STOP to halt immediately,
  * price sanity check: Jupiter price vs. market data must agree within 3%,
  * price impact cap on every quote, slippage cap on every swap,
  * per-swap notional cap, minimum trade size, SOL reserve for network fees,
  * equity circuit breaker: below (1 - halt_drawdown) x peak -> go to USDC and halt,
  * only signs transactions where the bot wallet is the sole signer and fee payer,
  * every decision is appended to a journal (journal.csv).
"""
from __future__ import annotations

import csv
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from .. import data
from ..system import SystemConfig, target_exposure
from .jupiter import SOL_MINT, USDC_MINT, Jupiter, JupiterError, quote_price_usd, sign_transaction
from .solana_rpc import SolanaRPC

log = logging.getLogger("trader.bot")

LIVE_CONFIRM_ENV = "TRADER_LIVE_CONFIRM"
LIVE_CONFIRM_VALUE = "I_UNDERSTAND_THE_RISKS"


@dataclass
class BotConfig:
    mode: str = "paper"                 # "paper" or "live"
    state_dir: Path = Path("state")
    rpc_url: str = "https://api.mainnet-beta.solana.com"
    jupiter_api_key: str | None = None
    slippage_bps: int = 50
    max_price_impact_pct: float = 0.5
    max_price_deviation: float = 0.03
    sol_reserve: float = 0.03           # SOL never traded (network fees)
    min_trade_usd: float = 5.0
    max_trade_usd: float = 2_000.0      # per swap; larger rebalances are spread over cycles
    halt_drawdown: float = 0.50
    max_attempts_per_candle: int = 3
    paper_initial_usd: float = 1_000.0
    paper_cost_rate: float = 0.0013
    poll_seconds: int = 300


# ---------------------------------------------------------------- market data
class MarketData:
    def daily(self, symbol: str) -> pd.DataFrame:
        return data.load(symbol, "1d", refresh=True)

    def last_hour_close(self, symbol: str) -> float:
        return float(data.load(symbol, "1h", refresh=True)["close"].iloc[-1])


# --------------------------------------------------------------------- brokers
class PaperBroker:
    """Simulated wallet persisted to disk. Uses live Jupiter quotes when reachable."""

    def __init__(self, cfg: BotConfig, jupiter: Jupiter | None = None, market: MarketData | None = None):
        self.cfg = cfg
        self.jup = jupiter
        self.market = market or MarketData()
        self.path = cfg.state_dir / "paper_wallet.json"
        if self.path.exists():
            self.w = json.loads(self.path.read_text())
        else:
            self.w = {"sol": cfg.sol_reserve, "usdc": cfg.paper_initial_usd}
            self._save()

    def _save(self):
        self.path.write_text(json.dumps(self.w, indent=2))

    def balances(self) -> tuple[float, float]:
        return self.w["sol"], self.w["usdc"]

    def price(self) -> tuple[float, dict | None]:
        if self.jup is not None:
            try:
                q = self.jup.quote(SOL_MINT, USDC_MINT, 10**9, self.cfg.slippage_bps)
                return quote_price_usd(q), q
            except Exception as e:
                log.warning("Jupiter unreachable in paper mode (%s); using market data price", e)
        return self.market.last_hour_close("SOL-USD"), None

    def swap(self, side: str, usd_amount: float, price: float) -> dict:
        r = self.cfg.paper_cost_rate
        if side == "buy":
            usd_amount = min(usd_amount, self.w["usdc"])
            self.w["usdc"] -= usd_amount
            self.w["sol"] += usd_amount * (1 - r) / price
        else:
            sol = min(usd_amount / price, self.w["sol"] - self.cfg.sol_reserve)
            self.w["sol"] -= sol
            self.w["usdc"] += sol * price * (1 - r)
        self._save()
        return {"status": "filled(paper)", "signature": ""}


class LiveBroker:
    def __init__(self, cfg: BotConfig, keypair, rpc: SolanaRPC, jupiter: Jupiter):
        self.cfg, self.kp, self.rpc, self.jup = cfg, keypair, rpc, jupiter
        self.owner = str(keypair.pubkey())

    def balances(self) -> tuple[float, float]:
        return self.rpc.sol_balance(self.owner), self.rpc.token_balance(self.owner, USDC_MINT)

    def price(self) -> tuple[float, dict]:
        q = self.jup.quote(SOL_MINT, USDC_MINT, 10**9, self.cfg.slippage_bps)
        return quote_price_usd(q), q

    def swap(self, side: str, usd_amount: float, price: float) -> dict:
        if side == "buy":
            q = self.jup.quote(USDC_MINT, SOL_MINT, int(usd_amount * 1e6), self.cfg.slippage_bps)
        else:
            q = self.jup.quote(SOL_MINT, USDC_MINT, int(usd_amount / price * 1e9), self.cfg.slippage_bps)
        impact = abs(float(q.get("priceImpactPct", 0) or 0)) * 100
        if impact > self.cfg.max_price_impact_pct:
            raise JupiterError(f"price impact {impact:.3f}% > cap {self.cfg.max_price_impact_pct}%")
        qp = quote_price_usd(q)
        if abs(qp / price - 1) > self.cfg.max_price_deviation:
            raise JupiterError(f"swap quote price {qp:.4f} too far from reference {price:.4f}")
        tx = self.jup.swap_transaction(q, self.owner)
        sig = self.rpc.send_transaction(sign_transaction(tx, self.kp))
        ok = self.rpc.confirm(sig)
        return {"status": "confirmed" if ok else "unconfirmed", "signature": sig, "quote_price": qp,
                "price_impact_pct": impact}


# ------------------------------------------------------------------------ bot
@dataclass
class BotState:
    last_candle: str = ""
    pending: bool = False   # True: re-run this candle (failed swap or capped rebalance)
    failures: int = 0
    peak_equity: float = 0.0
    halted: bool = False
    halt_reason: str = ""
    history: list = field(default_factory=list)


class Bot:
    def __init__(self, cfg: BotConfig, broker, system: SystemConfig = SystemConfig(),
                 market: MarketData | None = None):
        self.cfg, self.broker, self.system = cfg, broker, system
        self.market = market or MarketData()
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = cfg.state_dir / "state.json"
        self.journal_path = cfg.state_dir / "journal.csv"
        self.state = BotState(**json.loads(self.state_path.read_text())) if self.state_path.exists() else BotState()

    def _save(self):
        self.state.history = self.state.history[-50:]
        self.state_path.write_text(json.dumps(asdict(self.state), indent=2, default=str))

    def _journal(self, rec: dict):
        new = not self.journal_path.exists()
        cols = ["time", "mode", "candle", "action", "reason", "target", "current", "price",
                "equity", "usd_amount", "status", "signature"]
        with self.journal_path.open("a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow(rec)

    def kill_switch(self) -> bool:
        return (self.cfg.state_dir / "STOP").exists()

    def step(self) -> dict:
        now = pd.Timestamp.now(tz="UTC")
        rec = {"time": now.isoformat(timespec="seconds"), "mode": self.cfg.mode, "action": "none"}
        if self.kill_switch():
            rec.update(reason="kill switch file STOP present")
            return rec

        sol_d = self.market.daily("SOL-USD")
        btc_d = self.market.daily("BTC-USD")
        candle = sol_d.index[-1].strftime("%Y-%m-%d")
        rec["candle"] = candle
        if candle == self.state.last_candle and not self.state.pending:
            rec.update(reason="candle already processed")
            return rec
        if candle != self.state.last_candle:
            self.state.last_candle, self.state.failures = candle, 0

        target = float(target_exposure(sol_d, btc_d, self.system).iloc[-1])
        price, _ = self.broker.price()
        ref = self.market.last_hour_close("SOL-USD")
        if abs(price / ref - 1) > self.cfg.max_price_deviation:
            rec.update(action="skip", reason=f"price sanity: execution {price:.3f} vs market {ref:.3f}")
            self._failed(rec)
            return rec

        sol, usdc = self.broker.balances()
        tradable_sol = max(0.0, sol - self.cfg.sol_reserve)
        equity = usdc + tradable_sol * price
        cur = tradable_sol * price / equity if equity > 0 else 0.0
        self.state.peak_equity = max(self.state.peak_equity, equity)
        rec.update(target=round(target, 4), current=round(cur, 4), price=round(price, 4), equity=round(equity, 2))

        if self.state.halted or equity < self.state.peak_equity * (1 - self.cfg.halt_drawdown):
            if not self.state.halted:
                self.state.halted = True
                self.state.halt_reason = f"equity {equity:.2f} < {1 - self.cfg.halt_drawdown:.0%} of peak {self.state.peak_equity:.2f}"
                log.error("CIRCUIT BREAKER: %s", self.state.halt_reason)
            target = 0.0
            rec["reason"] = "circuit breaker: halted, flattening (edit state.json to resume)"

        flat_to_long = cur < 0.01 and target > 0
        long_to_flat = cur >= 0.01 and target == 0
        if not (flat_to_long or long_to_flat or abs(target - cur) > self.system.rebalance_band):
            rec.update(action="hold", reason=rec.get("reason", "within rebalance band"))
            self.state.pending = False
            self._finish(rec)
            return rec

        delta = target * equity - tradable_sol * price
        side = "buy" if delta > 0 else "sell"
        usd = min(abs(delta), self.cfg.max_trade_usd)
        if side == "buy":
            usd = min(usd, usdc)
        if usd < self.cfg.min_trade_usd:
            rec.update(action="hold", reason=f"trade ${usd:.2f} below minimum")
            self.state.pending = False
            self._finish(rec)
            return rec

        rec.update(action=side, usd_amount=round(usd, 2), reason=rec.get("reason", "rebalance"))
        try:
            res = self.broker.swap(side, usd, price)
            rec.update(status=res["status"], signature=res.get("signature", ""))
            if res["status"] in ("confirmed", "filled(paper)"):
                # Swap cap hit: keep rebalancing on the next polls.
                self.state.pending = usd < abs(delta) - self.cfg.min_trade_usd
                self.state.failures = 0
                self._finish(rec)
            else:  # sent but not confirmed in time: balances will be re-read next poll
                self._failed(rec)
        except Exception as e:  # never crash the loop on one bad swap
            rec.update(status=f"error: {type(e).__name__}: {e}"[:300])
            log.exception("swap failed")
            self._failed(rec)
        return rec

    def _failed(self, rec):
        self.state.failures += 1
        self.state.pending = self.state.failures < self.cfg.max_attempts_per_candle
        if not self.state.pending:
            rec["reason"] = f"{rec.get('reason', '')}; giving up on this candle after {self.state.failures} failures"
        self._finish(rec)

    def _finish(self, rec):
        self.state.history.append({k: rec.get(k) for k in ("time", "candle", "action", "target", "status")})
        self._save()
        self._journal(rec)

    def run_forever(self):
        log.info("bot started in %s mode, state in %s", self.cfg.mode, self.cfg.state_dir)
        while True:
            try:
                rec = self.step()
                if rec.get("action") not in (None, "none"):
                    log.info("%s", rec)
            except Exception:
                log.exception("step failed; retrying next poll")
            time.sleep(self.cfg.poll_seconds)
