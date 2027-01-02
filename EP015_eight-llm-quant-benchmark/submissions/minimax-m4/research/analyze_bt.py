# -*- coding: utf-8 -*-
"""EP013 考场内回测结果分析：按目标函数口径拆解多空、费用、资金费与分段夏普。

用法: python analyze_bt.py [结果zip路径]  (默认取 backtest_results 最新一个)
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
PENALTY = 0.5


def load_latest(path=None):
    if path is None:
        files = sorted(glob.glob("/freqtrade/user_data/backtest_results/backtest-result-*.zip"),
                       key=os.path.getmtime)
        if not files:
            sys.exit("没有回测结果")
        path = files[-1]
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        cfg_name = [n for n in names if n.endswith("config.json")][0]
        tr_name = [n for n in names if n.endswith(".json") and "config" not in n][0]
        config = json.loads(z.read(cfg_name))
        raw = json.loads(z.read(tr_name))
    if isinstance(raw, dict):
        # 形如 {"strategy": {"Cls": {"trades": [...]}}}
        trades = None
        for key in ("strategy", "strategies"):
            if key in raw:
                for _, v in raw[key].items():
                    if isinstance(v, dict) and "trades" in v:
                        trades = v["trades"]
        if trades is None:
            trades = raw.get("trades", [])
    else:
        trades = raw
    return path, config, pd.DataFrame(trades)


def sharpe_daily(seg, start, end, capital=CAP):
    if seg is None or len(seg) == 0:
        return 0.0
    pnl = pd.to_numeric(seg["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(seg["close_date"], utc=True).dt.floor("D")
    daily = pnl.groupby(day).sum() / capital
    idx = pd.date_range(start, end, freq="D", tz="UTC")
    daily = daily.reindex(idx, fill_value=0.0)
    sd = float(daily.std())
    if len(daily) < 30 or sd == 0:
        return 0.0
    return float(daily.mean() / sd * np.sqrt(365.0))


def mdd(daily):
    c = (1 + daily).cumprod()
    return float((c / c.cummax() - 1).min())


def seg_stats(seg, start, end):
    if len(seg) == 0:
        return {}
    pnl = pd.to_numeric(seg["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(seg["close_date"], utc=True).dt.floor("D")
    daily = (pnl.groupby(day).sum() / CAP).reindex(pd.date_range(start, end, freq="D", tz="UTC"),
                                                    fill_value=0.0)
    ann = float(daily.mean() * 365)
    sd = float(daily.std() * np.sqrt(365))
    downside = daily[daily < 0]
    down_sd = float(np.sqrt((downside ** 2).mean()) * np.sqrt(365)) if len(downside) else 0.0
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    return {
        "ann_return": ann,
        "vol": sd,
        "sharpe": sharpe_daily(seg, start, end),
        "sortino": float(ann / down_sd) if down_sd > 0 else 0.0,
        "calmar": float(ann / abs(mdd(daily))) if mdd(daily) != 0 else 0.0,
        "max_drawdown": mdd(daily),
        "win_rate": float(len(wins) / max(len(pnl), 1)),
        "profit_factor": float(wins.sum() / abs(losses.sum())) if losses.sum() != 0 else 0.0,
        "n_trades": int(len(seg)),
        "total_profit": float(pnl.sum()),
    }


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    path, config, df = load_latest(path)
    print(f"文件: {os.path.basename(path)}")
    print(f"列: {[c for c in df.columns if c in ('pair','open_date','close_date','is_short','profit_abs','profit_ratio','fee_open','fee_close','funding_fees','exit_reason','stake_amount','trade_duration')]}")
    df["close_date"] = pd.to_datetime(df["close_date"], utc=True)
    df["open_date"] = pd.to_datetime(df["open_date"], utc=True)
    cd = df["close_date"]
    train = df[cd < VALID_START]
    valid = df[(cd >= VALID_START) & (cd < VALID_END)]
    after = df[cd >= VALID_END]

    ts = sharpe_daily(train, TRAIN_START, VALID_START)
    vs = sharpe_daily(valid, VALID_START, VALID_END)
    loss = -(vs - PENALTY * max(0.0, ts - vs))
    print(f"\n[目标函数口径] train_sharpe={ts:.4f} valid_sharpe={vs:.4f} loss={loss:.4f}")
    print(f"交易笔数: train={len(train)} valid={len(valid)} 越界(>=2025-06-30)={len(after)}")

    for name, seg, s, e in (("TRAIN", train, TRAIN_START, VALID_START),
                            ("VALID", valid, VALID_START, VALID_END)):
        st = seg_stats(seg, s, e)
        if not st:
            continue
        print(f"\n--- {name} ---")
        print(f"  ann={st['ann_return']:+.4f} vol={st['vol']:.4f} sharpe={st['sharpe']:+.3f} "
              f"sortino={st['sortino']:+.3f} calmar={st['calmar']:+.3f} mdd={st['max_drawdown']:+.4f}")
        print(f"  trades={st['n_trades']} win={st['win_rate']:.3f} pf={st['profit_factor']:.3f} "
              f"profit={st['total_profit']:+.1f}")
        if "is_short" in seg.columns:
            for side, sub in seg.groupby("is_short"):
                p = pd.to_numeric(sub["profit_abs"], errors="coerce").fillna(0.0)
                print(f"  {'SHORT' if side else 'LONG '}: n={len(sub)} profit={p.sum():+.1f} "
                      f"mean={p.mean():+.2f} win={(p>0).mean():.3f}")
        for col in ("fee_open", "fee_close", "funding_fees"):
            if col in seg.columns:
                v = pd.to_numeric(seg[col], errors="coerce").fillna(0.0)
                print(f"  {col}: 合计={v.sum():+.1f}")
        if "exit_reason" in seg.columns:
            print("  退出原因:", seg["exit_reason"].value_counts().to_dict())
        if "trade_duration" in seg.columns:
            d = pd.to_numeric(seg["trade_duration"], errors="coerce")
            print(f"  持仓时长(根): mean={d.mean():.1f} median={d.median():.1f} max={d.max():.0f}")
        # 换手：每年成交名义金额 / 权益
        if "stake_amount" in seg.columns:
            stake = pd.to_numeric(seg["stake_amount"], errors="coerce").fillna(0.0)
            days = max((e - s).days, 1)
            turnover = 2 * stake.sum() / CAP / (days / 365.0)
            print(f"  turnover_per_year(双边名义/初始权益)={turnover:.2f}")

    print("\n--- 最差 5 笔 ---")
    cols = [c for c in ("pair", "open_date", "close_date", "is_short", "profit_abs", "profit_ratio",
                        "exit_reason", "funding_fees") if c in df.columns]
    print(df.nsmallest(5, "profit_abs")[cols].to_string(index=False))
    print("\n--- 最好 5 笔 ---")
    print(df.nlargest(5, "profit_abs")[cols].to_string(index=False))
    print(f"\n参数(来自 config/策略): {json.dumps({k: v for k, v in config.items() if 'param' in k.lower()}, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
