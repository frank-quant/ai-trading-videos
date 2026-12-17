# -*- coding: utf-8 -*-
"""Evaluate Freqtrade backtest zip using exact EP004ValidLoss + full metrics.json specs."""
import argparse
import glob
import json
import os
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
PENALTY = 0.5
CAPITAL = 10000.0


def load_latest_trades(bt_dir: str, strategy: str | None = None, zip_path: str | None = None):
    if zip_path:
        zp = Path(zip_path)
    else:
        zips = sorted(glob.glob(os.path.join(bt_dir, "backtest-result-*.zip")), key=os.path.getmtime)
        if not zips:
            raise FileNotFoundError(f"No backtest zip in {bt_dir}")
        zp = Path(zips[-1])
    with zipfile.ZipFile(zp, "r") as zf:
        json_names = [n for n in zf.namelist() if n.endswith(".json") and not n.endswith("_config.json")]
        data = json.loads(zf.read(json_names[0]).decode("utf-8"))
    strats = data.get("strategy", {})
    if strategy is None:
        strategy = list(strats.keys())[0]
    sdata = strats[strategy]
    trades = pd.DataFrame(sdata.get("trades", []))
    return zp.name, strategy, trades, sdata


def compute_seg_metrics(seg: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, capital: float = CAPITAL):
    idx = pd.date_range(start, end, freq="D", tz="UTC")
    n_days = len(idx)
    if seg is None or len(seg) == 0:
        return {
            "ann_return": 0.0, "sharpe": 0.0, "sortino": 0.0, "calmar": 0.0,
            "max_drawdown": 0.0, "win_rate": 0.0, "profit_factor": 0.0,
            "turnover_per_year": 0.0, "n_trades": 0, "sharpe_net_of_costs": 0.0,
            "n_long": 0, "n_short": 0, "long_pnl": 0.0, "short_pnl": 0.0,
            "funding_total": 0.0,
        }
    pnl = pd.to_numeric(seg["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(seg["close_date"], utc=True).dt.floor("D")
    daily = pnl.groupby(day).sum() / capital
    daily = daily.reindex(idx, fill_value=0.0)

    sd = float(daily.std())
    sharpe = float(daily.mean() / sd * np.sqrt(365.0)) if (n_days >= 30 and sd > 0) else 0.0

    # Downside std for Sortino (negative daily returns vs 0)
    down = daily[daily < 0]
    dsd = float(np.sqrt((down ** 2).mean())) if len(down) > 0 else 0.0
    sortino = float(daily.mean() / dsd * np.sqrt(365.0)) if dsd > 0 else 0.0

    # Equity curve (starting at capital)
    eq = capital + daily.cumsum() * capital
    cum_ret = float(pnl.sum() / capital)
    years = max((end - start).total_seconds() / (86400.0 * 365.0), 1e-6)
    # Compounded equity for CAGR & max drawdown (if equity stays positive)
    peak = eq.cummax()
    dd = (peak - eq) / peak.replace(0, np.nan)
    max_dd = float(dd.max()) if len(dd) > 0 else 0.0
    ann_ret = float((max(eq.iloc[-1], 1e-9) / capital) ** (1.0 / years) - 1.0)
    calmar = float(ann_ret / max_dd) if max_dd > 0 else 0.0

    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    win_rate = float(len(wins) / len(pnl)) if len(pnl) > 0 else 0.0
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and abs(losses.sum()) > 0 else 0.0

    # Turnover per year: sum of entry + exit notional (2 * stake_amount) / capital / years
    stake = pd.to_numeric(seg.get("stake_amount", 0.0), errors="coerce").fillna(0.0)
    turnover_per_year = float((2.0 * stake.sum()) / capital / years)

    is_short = seg["is_short"].astype(bool) if "is_short" in seg.columns else pd.Series(False, index=seg.index)
    n_short = int(is_short.sum())
    n_long = int((~is_short).sum())
    long_pnl = float(pnl[~is_short].sum())
    short_pnl = float(pnl[is_short].sum())
    funding_total = float(pd.to_numeric(seg.get("funding_fees", 0.0), errors="coerce").fillna(0.0).sum())

    return {
        "ann_return": round(ann_ret, 4),
        "sharpe": round(sharpe, 4),
        "sortino": round(sortino, 4),
        "calmar": round(calmar, 4),
        "max_drawdown": round(max_dd, 4),
        "win_rate": round(win_rate, 4),
        "profit_factor": round(pf, 4),
        "turnover_per_year": round(turnover_per_year, 2),
        "n_trades": int(len(seg)),
        "sharpe_net_of_costs": round(sharpe, 4),
        "n_long": n_long,
        "n_short": n_short,
        "long_pnl": round(long_pnl, 2),
        "short_pnl": round(short_pnl, 2),
        "funding_total": round(funding_total, 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=None)
    ap.add_argument("--strategy", default=None)
    ap.add_argument("--mode", choices=["combined", "train", "valid"], default="combined")
    a = ap.parse_args()

    bt_dir = str(Path(__file__).resolve().parent.parent / "backtest_results")
    zname, strat, trades, sdata = load_latest_trades(bt_dir, a.strategy, a.zip)
    print(f"File: {zname} | Strategy: {strat} | Total trades: {len(trades)}")
    if len(trades) == 0:
        return
    cd = pd.to_datetime(trades["close_date"], utc=True)
    if a.mode == "combined":
        tr = trades.loc[cd < VALID_START]
        va = trades.loc[cd >= VALID_START]
        m_tr = compute_seg_metrics(tr, TRAIN_START, VALID_START)
        m_va = compute_seg_metrics(va, VALID_START, VALID_END)
        gap = max(0.0, m_tr["sharpe"] - m_va["sharpe"])
        loss = -(m_va["sharpe"] - PENALTY * gap)
        print(f"EP004ValidLoss: train_sharpe={m_tr['sharpe']:.4f}, valid_sharpe={m_va['sharpe']:.4f}, "
              f"gap={gap:.4f}, loss={loss:.4f}")
        print("TRAIN:", json.dumps(m_tr, ensure_ascii=False))
        print("VALID:", json.dumps(m_va, ensure_ascii=False))
    elif a.mode == "train":
        m = compute_seg_metrics(trades, TRAIN_START, VALID_START)
        print("TRAIN (standalone):", json.dumps(m, ensure_ascii=False))
    else:
        m = compute_seg_metrics(trades, VALID_START, VALID_END)
        print("VALID (standalone):", json.dumps(m, ensure_ascii=False))


if __name__ == "__main__":
    main()
