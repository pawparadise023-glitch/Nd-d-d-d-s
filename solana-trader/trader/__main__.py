"""Command line: python -m trader <command>

  fetch                 download / update market data
  backtest              backtest the system on one asset
  evaluate              full evaluation, writes reports/RESULTATS.md
  signal                today's target exposure
  run [--live] [--once] run the bot (paper trading unless --live)
  balance               show the live wallet balances
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

import pandas as pd


def _load_env(path=Path(".env")):
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main(argv=None):
    _load_env()
    p = argparse.ArgumentParser(prog="trader")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch")
    b = sub.add_parser("backtest")
    b.add_argument("--asset", default="SOL-USD")
    b.add_argument("--start")
    b.add_argument("--end")
    b.add_argument("--capital", type=float, default=10_000)
    sub.add_parser("evaluate")
    sub.add_parser("signal")
    r = sub.add_parser("run")
    r.add_argument("--live", action="store_true", help="trade real funds (needs TRADER_LIVE_CONFIRM)")
    r.add_argument("--once", action="store_true", help="single step then exit (for cron)")
    r.add_argument("--state-dir", default="state")
    r.add_argument("--max-trade-usd", type=float, default=2_000)
    r.add_argument("--max-exposure", type=float, default=1.0, help="cap on fraction of the wallet in SOL")
    r.add_argument("--paper-capital", type=float, default=1_000)
    sub.add_parser("balance")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from . import data
    if a.cmd == "fetch":
        for s in ("SOL-USD", "BTC-USD", "ETH-USD"):
            for i in ("1d", "1h"):
                df = data.load(s, i, refresh=True)
                print(f"{s} {i}: {len(df)} bars {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d %H:%M}")
        return 0

    if a.cmd == "backtest":
        from . import backtest as BT, metrics as M
        from .system import target_exposure
        df = data.load(a.asset, "1d", refresh=True)
        btc = data.load("BTC-USD", "1d", refresh=True) if a.asset != "BTC-USD" else None
        tgt = target_exposure(df, btc)
        d = df.iloc[130:]
        if a.start:
            d = d[d.index >= pd.Timestamp(a.start, tz="UTC")]
        if a.end:
            d = d[d.index <= pd.Timestamp(a.end, tz="UTC")]
        res = BT.run(d, tgt.reindex(d.index), initial=a.capital)
        print(f"\n{a.asset} — bot\n" + M.fmt(M.summarize_result(res)))
        print(f"\n{a.asset} — buy & hold\n" + M.fmt(M.summarize(M.buy_and_hold(d, a.capital))))
        return 0

    if a.cmd == "evaluate":
        from .evaluate import REPORT_DIR, main as ev
        ev()
        print((REPORT_DIR / "RESULTATS.md").read_text())
        return 0

    if a.cmd == "signal":
        from .system import target_exposure
        sol, btc = data.load("SOL-USD", "1d", refresh=True), data.load("BTC-USD", "1d", refresh=True)
        t = target_exposure(sol, btc)
        print(f"Candle {sol.index[-1]:%Y-%m-%d}  SOL close {sol.close.iloc[-1]:.2f}$  target exposure {t.iloc[-1]:.0%}")
        print("Last 10 days:", " ".join(f"{x:.0%}" for x in t.iloc[-10:]))
        return 0

    from dataclasses import replace
    from .live.bot import LIVE_CONFIRM_ENV, LIVE_CONFIRM_VALUE, Bot, BotConfig, LiveBroker, PaperBroker
    from .live.jupiter import Jupiter
    from .live.solana_rpc import SolanaRPC
    from .live.wallet import load_keypair
    from .system import SystemConfig

    rpc_url = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
    jup = Jupiter(api_key=os.environ.get("JUPITER_API_KEY") or None)

    if a.cmd == "balance":
        from .live.jupiter import quote_price_usd, SOL_MINT, USDC_MINT
        kp = load_keypair()
        rpc = SolanaRPC(rpc_url)
        owner = str(kp.pubkey())
        sol, usdc = rpc.sol_balance(owner), rpc.token_balance(owner, USDC_MINT)
        px = quote_price_usd(jup.quote(SOL_MINT, USDC_MINT, 10**9))
        print(f"Wallet {owner}\n  SOL  {sol:.6f}  (~{sol*px:.2f} $)\n  USDC {usdc:.2f}\n  Total ~{usdc+sol*px:.2f} $")
        return 0

    cfg = BotConfig(mode="live" if a.live else "paper", state_dir=Path(a.state_dir), rpc_url=rpc_url,
                    max_trade_usd=a.max_trade_usd, paper_initial_usd=a.paper_capital)
    system = replace(SystemConfig(), max_exposure=a.max_exposure)
    if a.live:
        if os.environ.get(LIVE_CONFIRM_ENV) != LIVE_CONFIRM_VALUE:
            print(f"Live trading refused: set {LIVE_CONFIRM_ENV}={LIVE_CONFIRM_VALUE} to confirm.", file=sys.stderr)
            return 2
        kp = load_keypair()
        broker = LiveBroker(cfg, kp, SolanaRPC(rpc_url), jup)
        logging.warning("LIVE MODE — wallet %s", kp.pubkey())
    else:
        cfg.state_dir = cfg.state_dir / "paper"
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        broker = PaperBroker(cfg, jup)
    bot = Bot(cfg, broker, system)
    if a.once:
        print(bot.step())
        return 0
    bot.run_forever()


if __name__ == "__main__":
    sys.exit(main())
