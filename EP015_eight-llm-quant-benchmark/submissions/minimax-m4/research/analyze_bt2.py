# -*- coding: utf-8 -*-
"""EP013 考场内回测结果分析 v2：多空拆分、逐年、真实手续费、市场暴露（beta）。"""
from __future__ import annotations

import glob
import json
import os
import sys
import zipfile

import numpy as np
import pandas as pd

DATA = "/freqtrade/user_data/data/binance/futures"
PAIRS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "LINK", "LTC", "BCH",
         "AVAX", "DOT", "UNI", "ATOM", "NEAR", "FIL", "ETC", "TRX", "XLM", "AAVE"]
TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
CAP = 10000.0
PENALTY = 0.5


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


def market_daily():
    """20 币等权日收益（4h 聚合），用于估计市场暴露。"""
    closes = {}
    for s in PAIRS:
        d = pd.read_feather(f"{DATA}/{s}_USDT_USDT-4h-futures.feather")
        closes[s] = pd.Series(d["close"].values, index=pd.DatetimeIndex(d["date"]))
    px = pd.DataFrame(closes).sort_index()
    ret = px.pct_change().resample("1D").sum()
    return ret.mean(axis=1)


def sharpe_daily(seg, start, end, capital=CAP):
    if seg is None or len(seg) == 0:
        return 0.0
    pnl = pd.to_numeric(seg["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(seg["close_date"], utc=True).dt.floor("D")
    daily = pnl.groupby(day).sum() / capital
    daily = daily.reindex(pd.date_range(start, end, freq="D", tz="UTC"), fill_value=0.0)
    sd = float(daily.std())
    if len(daily) < 30 or sd == 0:
        return 0.0
    return float(daily.mean() / sd * np.sqrt(365.0))


def daily_series(seg, start, end):
    pnl = pd.to_numeric(seg["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(seg["close_date"], utc=True).dt.floor("D")
    return (pnl.groupby(day).sum() / CAP).reindex(pd.date_range(start, end, freq="D", tz="UTC"),
                                                 fill_value=0.0)


def fee_amount(seg):
    """真实手续费金额 = 费率 * (开仓成本 + 平仓成本)。"""
    tot = 0.0
    for _, r in seg.iterrows():
        orders = r.get("orders")
        if isinstance(orders, str):
            orders = json.loads(orders)
        if not orders:
            continue
        for o in orders:
            tot += float(o.get("cost", 0.0)) * float(r.get("fee_open", 0.0))
    return tot


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    path, config, df = load(path)
    print(f"文件: {os.path.basename(path)}")
    df["close_date"] = pd.to_datetime(df["close_date"], utc=True)
    df["open_date"] = pd.to_datetime(df["open_date"], utc=True)
    cd = df["close_date"]
    train = df[cd < VALID_START]
    valid = df[(cd >= VALID_START) & (cd < VALID_END)]
    ts = sharpe_daily(train, TRAIN_START, VALID_START)
    vs = sharpe_daily(valid, VALID_START, VALID_END)
    print(f"[目标函数口径] train_sharpe={ts:.4f} valid_sharpe={vs:.4f} "
          f"loss={-(vs - PENALTY * max(0.0, ts - vs)):.4f}  n_train={len(train)} n_valid={len(valid)}")

    mkt = market_daily()
    for name, seg, s, e in (("TRAIN", train, TRAIN_START, VALID_START),
                            ("VALID", valid, VALID_START, VALID_END)):
        if len(seg) == 0:
            continue
        d = daily_series(seg, s, e)
        m = mkt.reindex(d.index).fillna(0.0)
        beta = float(np.cov(d, m)[0, 1] / np.var(m)) if np.var(m) > 0 else 0.0
        corr = float(d.corr(m))
        dd = d[d < 0]
        down = float(np.sqrt((dd ** 2).mean()) * np.sqrt(365)) if len(dd) else 0.0
        ann = float(d.mean() * 365)
        cum = (1 + d).cumprod()
        mdd = float((cum / cum.cummax() - 1).min())
        fees = fee_amount(seg)
        fund = pd.to_numeric(seg["funding_fees"], errors="coerce").fillna(0.0).sum()
        stake = pd.to_numeric(seg["stake_amount"], errors="coerce").fillna(0.0)
        years = max((e - s).days / 365.0, 1e-9)
        turn = 2 * stake.sum() / CAP / years
        print(f"\n--- {name} ({years:.2f} 年) ---")
        print(f"  ann={ann:+.4f} vol={float(d.std()*np.sqrt(365)):.4f} sharpe={sharpe_daily(seg,s,e):+.3f} "
              f"sortino={ann/down if down else 0:+.3f} calmar={ann/abs(mdd) if mdd else 0:+.3f} mdd={mdd:+.4f}")
        print(f"  trades={len(seg)} win={(seg['profit_abs']>0).mean():.3f} "
              f"pf={seg.loc[seg.profit_abs>0,'profit_abs'].sum()/abs(seg.loc[seg.profit_abs<0,'profit_abs'].sum()):.3f} "
              f"profit={seg['profit_abs'].sum():+.1f}")
        print(f"  手续费={fees:.1f} 资金费净收入={fund:+.1f} turnover/年={turn:.2f}")
        print(f"  市场暴露: beta={beta:+.3f} corr={corr:+.3f} "
              f"(市场beta*市场年化收益≈{beta*float(m.mean()*365):+.4f})")
        for side, sub in seg.groupby("is_short"):
            p = pd.to_numeric(sub["profit_abs"], errors="coerce").fillna(0.0)
            print(f"  {'SHORT' if side else 'LONG '}: n={len(sub)} profit={p.sum():+.1f} "
                  f"mean={p.mean():+.2f} win={(p>0).mean():.3f} 最差={p.min():+.1f}")

    print("\n--- 逐年（多空）---")
    df["year"] = df["close_date"].dt.year
    piv = df.pivot_table(index="year", columns="is_short", values="profit_abs",
                         aggfunc=["count", "sum"])
    print(piv.to_string())

    print("\n--- 最差 8 笔 ---")
    cols = [c for c in ("pair", "open_date", "close_date", "is_short", "profit_abs", "profit_ratio",
                        "exit_reason", "funding_fees") if c in df.columns]
    print(df.nsmallest(8, "profit_abs")[cols].to_string(index=False))


if __name__ == "__main__":
    main()
