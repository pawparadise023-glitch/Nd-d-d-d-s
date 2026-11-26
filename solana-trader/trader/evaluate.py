"""Full evaluation of the frozen system. Writes reports/RESULTATS.md and results.json.

Protocol:
  * DEV period  : everything before LOCKBOX_START. All design choices were made here.
  * LOCKBOX     : LOCKBOX_START -> today. Never used for design; evaluated once at the end.
  * Walk-forward: parameters re-chosen every 6 months on the previous 2 years only.
  * Robustness  : other assets, higher costs, late execution, neighbouring parameters,
                  block bootstrap, deflated Sharpe ratio.
"""
from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest as BT
from . import data
from . import metrics as M
from .features import bars_per_year
from .strategies.rules import TrendEnsemble, risk_overlay
from .system import SystemConfig, target_exposure
from .validation import bootstrap_returns

LOCKBOX_START = pd.Timestamp("2026-05-26", tz="UTC")
REPORT_DIR = Path(__file__).resolve().parent.parent / "reports"
# Configurations looked at during development (rules, ML variants, ensemble grid,
# risk variants, timeframes). Used to deflate the Sharpe ratio.
N_TRIALS_DEV = 250


def _bt(df, tgt, costs=BT.CostModel(), band=0.10):
    return BT.run(df, tgt.reindex(df.index).fillna(0.0), costs, rebalance_band=band)


def _row(name, res=None, eq=None):
    m = M.summarize_result(res) if res is not None else M.summarize(eq)
    return {"name": name, **m}


def _table(rows, cols):
    head = "| " + " | ".join(c for c, _ in cols) + " |\n|" + "---|" * len(cols) + "\n"
    body = ""
    for r in rows:
        cells = []
        for _, (k, f) in cols:
            v = r.get(k, "")
            cells.append(f.format(v) if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)) else str(v or "-"))
        body += "| " + " | ".join(cells) + " |\n"
    return head + body


COLS = [
    ("Test", ("name", "{}")),
    ("Période", ("start", "{}")),
    ("Fin", ("end", "{}")),
    ("Rendement", ("total_return", "{:+.1%}")),
    ("CAGR", ("cagr", "{:+.1%}")),
    ("Sharpe", ("sharpe", "{:.2f}")),
    ("Max DD", ("max_drawdown", "{:.1%}")),
    ("Trades", ("trades", "{}")),
    ("% gagnants", ("win_rate", "{:.0%}")),
    ("Profit factor", ("profit_factor", "{:.2f}")),
    ("Temps investi", ("time_in_market", "{:.0%}")),
    ("Frais/an", ("cost_per_year", "{:.2%}")),
]


def walk_forward_system(sol, btc, cfg: SystemConfig, train_days=730, test_days=182, start=None):
    """Re-select (scale, btc_filter) every `test_days` using only the previous `train_days`."""
    grid = [(s, b) for s in TrendEnsemble.grid["scale"] for b in TrendEnsemble.grid["btc_filter"]]
    tg_all = {g: target_exposure(sol, btc, replace(cfg, scale=g[0], btc_filter=g[1])) for g in grid}
    out = pd.Series(np.nan, sol.index)
    chosen = []
    t = sol.index.searchsorted(start) if start is not None else train_days
    while t < len(sol):
        tr = sol.iloc[max(0, t - train_days):t]
        best, bg = -np.inf, grid[0]
        for g in grid:
            r = _bt(tr, tg_all[g].loc[tr.index])
            s = M.sharpe(r.returns, bars_per_year(tr.index)) + 0.5 * M.max_drawdown(r.equity)
            if s > best:
                best, bg = s, g
        end = min(t + test_days, len(sol))
        out.iloc[t:end] = tg_all[bg].iloc[t:end].to_numpy()
        chosen.append({"from": sol.index[t].strftime("%Y-%m-%d"), "scale": bg[0], "btc_filter": bg[1]})
        t = end
    return out, chosen, len(grid)


def main(refresh: bool = True) -> dict:
    REPORT_DIR.mkdir(exist_ok=True)
    cfg = SystemConfig()
    costs = BT.CostModel()
    sol = data.load("SOL-USD", "1d", refresh=refresh)
    btc = data.load("BTC-USD", "1d", refresh=refresh)
    eth = data.load("ETH-USD", "1d", refresh=refresh)
    sol_h = data.load("SOL-USD", "1h", refresh=refresh)
    btc_h = data.load("BTC-USD", "1h", refresh=refresh)
    tgt = target_exposure(sol, btc, cfg)
    R: dict = {"config": cfg.as_dict(), "costs": {"fee_bps": costs.fee_bps, "slippage_bps": costs.slippage_bps,
                                                  "network_usd": costs.network_usd}}

    dev = sol[sol.index < LOCKBOX_START]
    lock = sol[sol.index >= LOCKBOX_START]
    warm = 130  # longest lookback (128 days) must be warm before trading
    full = sol.iloc[warm:]

    main_rows = []
    res_full = _bt(full, tgt)
    main_rows += [_row("Bot - historique complet", res_full), _row("Buy & hold SOL", eq=M.buy_and_hold(full))]
    res_dev = _bt(dev.iloc[warm:], tgt)
    main_rows += [_row("Bot - période de dev", res_dev), _row("Buy & hold (dev)", eq=M.buy_and_hold(dev.iloc[warm:]))]
    res_lock = _bt(lock, tgt)
    main_rows += [_row("Bot - COFFRE-FORT (jamais vu)", res_lock), _row("Buy & hold (coffre-fort)", eq=M.buy_and_hold(lock))]
    R["main"] = main_rows

    # Recent windows (the 2021 mania dominates the full-history numbers)
    win_rows = []
    for label, start in [("Depuis août 2022 (après le krach)", "2022-08-18"), ("Depuis janv. 2024", "2024-01-01"),
                         ("12 derniers mois", (sol.index[-1] - pd.Timedelta(days=365)).strftime("%Y-%m-%d"))]:
        d = sol[sol.index >= pd.Timestamp(start, tz="UTC")]
        win_rows += [_row(f"Bot - {label}", _bt(d, tgt)), _row("  buy & hold", eq=M.buy_and_hold(d))]
    R["windows"] = win_rows

    # Yearly breakdown
    years = []
    eq = res_full.equity
    bh = full["close"]
    for y in sorted(set(full.index.year)):
        e = eq[eq.index.year == y]
        b = bh[bh.index.year == y]
        prev_e = eq[eq.index.year < y]
        prev_b = bh[bh.index.year < y]
        e0 = prev_e.iloc[-1] if len(prev_e) else res_full.initial
        b0 = prev_b.iloc[-1] if len(prev_b) else full["open"].iloc[0]
        years.append({"year": int(y), "bot": e.iloc[-1] / e0 - 1, "buy_hold": b.iloc[-1] / b0 - 1,
                      "bot_mdd": M.max_drawdown(e), "bh_mdd": M.max_drawdown(b)})
    R["years"] = years

    # Walk-forward
    wf_tgt, chosen, n_grid = walk_forward_system(sol, btc, cfg, start=sol.index[warm + 730])
    first = wf_tgt.first_valid_index()
    res_wf = _bt(sol.loc[first:], wf_tgt.loc[first:])
    R["walk_forward"] = {"row": _row("Walk-forward (params ré-optimisés tous les 6 mois)", res_wf),
                         "bh": _row("Buy & hold (même période)", eq=M.buy_and_hold(sol.loc[first:])),
                         "fixed": _row("Système figé (même période)", _bt(sol.loc[first:], tgt)),
                         "chosen": chosen}

    # Robustness: other assets (same rules, untouched)
    rob = []
    for name, df, b in [("ETH (mêmes règles)", eth, btc), ("BTC (mêmes règles, sans filtre)", btc, None)]:
        d = df.iloc[warm:]
        t = target_exposure(df, b, cfg)
        rob += [_row(name, _bt(d, t)), _row(f"  buy & hold {name.split()[0]}", eq=M.buy_and_hold(d))]
    # Costs x2, x3
    for k in (2, 3):
        c = BT.CostModel(costs.fee_bps * k, costs.slippage_bps * k, costs.network_usd * k)
        rob.append(_row(f"SOL frais x{k} ({c.rate*1e4:.0f} pb/ordre)", _bt(full, tgt, c)))
    # Execution one day late
    rob.append(_row("SOL exécution 1 jour en retard", _bt(full, tgt.shift(1))))
    # Intraday decisions (4h bars), only 2y of data
    s4, b4 = data.resample(sol_h, "4h"), data.resample(btc_h, "4h")
    t4 = target_exposure(s4, b4, cfg)
    d4 = s4.iloc[6 * 130:]
    rob += [_row("SOL décisions toutes les 4h", _bt(d4, t4)), _row("  buy & hold (même période)", eq=M.buy_and_hold(d4))]
    R["robustness"] = rob

    # Parameter neighbourhood
    neigh = []
    variants = {
        "scale": [0.5, 0.75, 1.0, 1.5, 2.0],
        "btc_filter": [0.0, 0.5, 1.0],
        "vol_target": [None, 0.7, 0.9, 1.2],
        "atr_mult": [None, 3.0, 4.0, 6.0, 8.0],
        "rebalance_band": [0.05, 0.10, 0.20],
    }
    for k, vals in variants.items():
        for v in vals:
            c = replace(cfg, **{k: v})
            r = _bt(full, target_exposure(sol, btc, c), band=c.rebalance_band)
            m = M.summarize_result(r)
            neigh.append({"param": k, "value": v, "sharpe": m["sharpe"], "cagr": m["cagr"],
                          "max_drawdown": m["max_drawdown"], "default": v == getattr(cfg, k)})
    R["neighbourhood"] = neigh

    # Statistics
    r_full = res_full.returns.iloc[1:]
    bpy = bars_per_year(full.index)
    trial_sr_std = 0.5 / math.sqrt(bpy)  # spread of annual Sharpe across dev trials ~0.5
    R["stats"] = {
        "psr_full": M.probabilistic_sharpe(r_full),
        "dsr_full": M.deflated_sharpe(r_full, N_TRIALS_DEV, trial_sr_std),
        "n_trials": N_TRIALS_DEV,
        "psr_lockbox": M.probabilistic_sharpe(res_lock.returns.iloc[1:]),
        "bootstrap_full": bootstrap_returns(r_full, block=20, n=2000),
        "bootstrap_1y": bootstrap_1y(r_full),
        "bootstrap_1y_recent": bootstrap_1y(_bt(sol[sol.index >= pd.Timestamp("2022-08-18", tz="UTC")], tgt).returns.iloc[1:]),
    }
    R["today"] = {"date": sol.index[-1].strftime("%Y-%m-%d"), "target": float(tgt.iloc[-1]),
                  "price": float(sol["close"].iloc[-1])}
    eq_df = pd.DataFrame({"bot": res_full.equity, "buy_hold": M.buy_and_hold(full).iloc[1:].to_numpy(),
                          "exposure": res_full.exposure})
    eq_df.to_csv(REPORT_DIR / "equity_sol_daily.csv")
    res_full.trades.to_csv(REPORT_DIR / "trades_sol_daily.csv", index=False)
    (REPORT_DIR / "results.json").write_text(json.dumps(R, indent=2, default=str))
    (REPORT_DIR / "RESULTATS.md").write_text(render(R))
    return R


def bootstrap_1y(r: pd.Series, n: int = 4000, block: int = 20, seed: int = 1) -> dict:
    """Distribution of ONE year of returns, resampled from the bot's history in 20-day blocks."""
    rng = np.random.default_rng(seed)
    a = r.to_numpy()
    out = np.empty(n)
    mdd = np.empty(n)
    for k in range(n):
        idx = np.concatenate([np.arange(s, s + block) % len(a) for s in rng.integers(0, len(a), 365 // block + 1)])[:365]
        p = np.cumprod(1 + a[idx])
        out[k] = p[-1] - 1
        mdd[k] = (p / np.maximum.accumulate(p) - 1).min()
    return {"p_loss": float((out < 0).mean()), "p05": float(np.percentile(out, 5)),
            "p50": float(np.percentile(out, 50)), "p95": float(np.percentile(out, 95)),
            "mdd_p50": float(np.percentile(mdd, 50)), "mdd_p05": float(np.percentile(mdd, 5))}


def render(R: dict) -> str:
    s = R["stats"]
    md = ["# Résultats des backtests — SOL Trend Guardian\n",
          f"_Généré le {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC. Capital de départ simulé : 10 000 $. "
          f"Coûts : {R['costs']['fee_bps']:.0f} pb de frais + {R['costs']['slippage_bps']:.0f} pb de slippage par ordre "
          f"+ {R['costs']['network_usd']} $ de frais réseau._\n",
          "## 1. Résultat principal (SOL/USDC, décisions journalières)\n",
          _table(R["main"], COLS),
          "\n### Fenêtres récentes (sans la bulle de 2021)\n",
          _table(R["windows"], COLS),
          "\n## 2. Année par année\n",
          "| Année | Bot | Buy & hold | Pire baisse bot | Pire baisse B&H |\n|---|---|---|---|---|\n"]
    for y in R["years"]:
        md.append(f"| {y['year']} | {y['bot']:+.0%} | {y['buy_hold']:+.0%} | {y['bot_mdd']:.0%} | {y['bh_mdd']:.0%} |\n")
    wf = R["walk_forward"]
    md += ["\n## 3. Walk-forward (paramètres choisis uniquement avec le passé)\n",
           _table([wf["row"], wf["fixed"], wf["bh"]], COLS),
           "\nParamètres choisis à chaque étape : " +
           ", ".join(f"{c['from']} → scale {c['scale']}, filtre BTC {c['btc_filter']}" for c in wf["chosen"]) + "\n",
           "\n## 4. Robustesse\n", _table(R["robustness"], COLS),
           "\n### Sensibilité aux paramètres (historique complet SOL)\n",
           "| Paramètre | Valeur | Sharpe | CAGR | Max DD |\n|---|---|---|---|---|\n"]
    for n in R["neighbourhood"]:
        mark = " **(défaut)**" if n["default"] else ""
        md.append(f"| {n['param']} | {n['value']}{mark} | {n['sharpe']:.2f} | {n['cagr']:+.1%} | {n['max_drawdown']:.1%} |\n")
    b1 = s["bootstrap_1y"]
    md += ["\n## 5. Statistiques\n",
           f"- Probabilité que le Sharpe réel soit > 0 (PSR) : **{s['psr_full']:.1%}**\n",
           f"- Sharpe « dégonflé » pour {s['n_trials']} configurations essayées pendant le dev (DSR) : **{s['dsr_full']:.1%}**\n",
           f"- PSR sur le coffre-fort seul (6 mois, peu de données) : {s['psr_lockbox']:.1%}\n",
           f"- Simulation d'**une année** (bootstrap par blocs de 20 jours) : probabilité de perte {b1['p_loss']:.0%}, "
           f"médiane {b1['p50']:+.0%}, 5 % pire cas {b1['p05']:+.0%}, 5 % meilleur cas {b1['p95']:+.0%}, "
           f"pire baisse médiane {b1['mdd_p50']:.0%} (5 % pire cas {b1['mdd_p05']:.0%}) — optimiste car inclut 2021\n",
           f"- Même simulation à partir des seules données depuis août 2022 : probabilité de perte {s['bootstrap_1y_recent']['p_loss']:.0%}, "
           f"médiane {s['bootstrap_1y_recent']['p50']:+.0%}, 5 % pire cas {s['bootstrap_1y_recent']['p05']:+.0%}, "
           f"5 % meilleur cas {s['bootstrap_1y_recent']['p95']:+.0%}\n",
           f"\n## 6. Signal du jour\n\nBougie du {R['today']['date']} (SOL {R['today']['price']:.2f} $) : "
           f"exposition cible **{R['today']['target']:.0%}** en SOL, le reste en USDC.\n"]
    return "".join(md)


if __name__ == "__main__":
    main()
