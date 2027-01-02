# -*- coding: utf-8 -*-
"""EP013 考场内：由联合回测结果生成 metrics.json（口径与 EP004ValidLoss 一致）。

口径说明（写入 run.md）：
  * 联合回测（20210101-20250630），按【平仓日】拆成 TRAIN / VALIDATION 两段；
  * 每日收益 = 当日平仓交易的 profit_abs 之和 / 初始钱包 10000，无交易日补 0；
  * 年化夏普 = mean/std * sqrt(365)（与目标函数完全一致）；
  * max_drawdown / calmar / sortino 用同一条日收益曲线的复利净值计算；
  * 手续费与资金费都已计入（freqtrade 期货回测默认结算资金费），故 sharpe 与
    sharpe_net_of_costs 相同。
"""
from __future__ import annotations

import glob
import json
import os
import sys
import zipfile

import numpy as np
import pandas as pd

TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
CAP = 10000.0


def load(path=None):
    if path is None:
        files = sorted(glob.glob("/freqtrade/user_data/backtest_results/backtest-result-*.zip"),
                       key=os.path.getmtime)
        path = files[-1]
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        cfg = [n for n in names if n.endswith("config.json")][0]
        tr = [n for n in names if n.endswith(".json") and "config" not in n][0]
        config = json.loads(z.read(cfg))
        raw = json.loads(z.read(tr))
    trades = None
    for v in raw.get("strategy", {}).values():
        trades = v["trades"]
    return path, config, pd.DataFrame(trades)


def fee_amount(seg):
    tot = 0.0
    for _, r in seg.iterrows():
        orders = r.get("orders")
        if isinstance(orders, str):
            orders = json.loads(orders)
        if not orders:
            continue
        rate = float(r.get("fee_open", 0.0))
        for o in orders:
            tot += float(o.get("cost", 0.0)) * rate
    return tot


def seg_metrics(seg, start, end):
    pnl = pd.to_numeric(seg["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(seg["close_date"], utc=True).dt.floor("D")
    daily = (pnl.groupby(day).sum() / CAP).reindex(pd.date_range(start, end, freq="D", tz="UTC"),
                                                    fill_value=0.0)
    sd = float(daily.std())
    mean = float(daily.mean())
    ann = mean * 365.0
    sharpe = float(mean / sd * np.sqrt(365.0)) if sd > 0 and len(daily) >= 30 else 0.0
    dd = daily[daily < 0]
    down = float(np.sqrt((dd ** 2).mean()) * np.sqrt(365.0)) if len(dd) else 0.0
    sortino = float(ann / down) if down > 0 else 0.0
    curve = (1.0 + daily).cumprod()
    mdd = float((curve / curve.cummax() - 1).min())
    calmar = float(ann / abs(mdd)) if mdd else 0.0
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    years = max((end - start).days / 365.0, 1e-9)
    stake = pd.to_numeric(seg["stake_amount"], errors="coerce").fillna(0.0)
    turnover = float(2 * stake.sum() / CAP / years)
    return {
        "ann_return": round(ann, 6),
        "sharpe": round(sharpe, 6),
        "sortino": round(sortino, 6),
        "calmar": round(calmar, 6),
        "max_drawdown": round(mdd, 6),
        "win_rate": round(float(len(wins) / max(len(pnl), 1)), 6),
        "profit_factor": round(float(wins.sum() / abs(losses.sum())), 6) if losses.sum() else 0.0,
        "turnover_per_year": round(turnover, 4),
        "n_trades": int(len(seg)),
        "sharpe_net_of_costs": round(sharpe, 6),
    }


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    out = sys.argv[2] if len(sys.argv) > 2 else "/freqtrade/user_data/metrics.json"
    meta_path = "/freqtrade/user_data/research/metrics_meta.json"
    meta = json.loads(open(meta_path, encoding="utf-8").read()) if os.path.exists(meta_path) else {}
    path, config, df = load(path)
    df["close_date"] = pd.to_datetime(df["close_date"], utc=True)
    cd = df["close_date"]
    train = df[cd < VALID_START]
    valid = df[(cd >= VALID_START) & (cd < VALID_END)]
    metrics = {
        "model": meta.get("model", "unknown"),
        "seed": 42,
        "factors": meta.get("factors", []),
        "timeframe": meta.get("timeframe", "4h"),
        "epochs_used": meta.get("epochs_used", 0),
        "strategy_family": meta.get("strategy_family", ""),
        "turnover_control": meta.get("turnover_control", None),
        "fee_bps": 6,
        "slippage_bps": 0,
        "funding_included": True,
        "train": seg_metrics(train, TRAIN_START, VALID_START),
        "valid": seg_metrics(valid, VALID_START, VALID_END),
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    print(f"[metrics] 源文件: {os.path.basename(path)} -> {out}")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print(f"[metrics] TRAIN 手续费={fee_amount(train):.1f} 资金费={train['funding_fees'].sum():+.1f}")
    print(f"[metrics] VALID 手续费={fee_amount(valid):.1f} 资金费={valid['funding_fees'].sum():+.1f}")


if __name__ == "__main__":
    main()
