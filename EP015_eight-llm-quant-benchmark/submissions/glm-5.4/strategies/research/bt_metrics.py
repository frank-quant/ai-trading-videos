# -*- coding: utf-8 -*-
"""读取 Freqtrade 回测导出（zip），按目标函数口径拆分 TRAIN / VALIDATION 并计算 metrics.json 所需指标。

用法: python -I bt_metrics.py <backtest.zip> [--json]
口径:
  - 日收益 = 按平仓日(close_date)归集的 profit_abs / 初始钱包 10000；无交易日补 0；sqrt(365) 年化
    （与 hyperopts/EP004ValidLoss.py 完全一致）
  - sharpe            : 手续费前（profit_abs + 开平仓手续费），含资金费现金流
  - sharpe_net_of_costs: 手续费后（即 Freqtrade 的 profit_abs），含资金费现金流 —— 与目标函数一致
  - ann_return        : 区间内 profit_abs 合计 / 初始钱包 / 年数（单利口径，与目标函数分母一致）
  - max_drawdown      : 已实现权益曲线（初始钱包 + 累计 profit_abs）的最大回撤
  - turnover_per_year : 全年双边成交名义 / 平均钱包余额
"""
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


def load_trades(zpath):
    z = zipfile.ZipFile(zpath)
    name = [n for n in z.namelist() if n.endswith(".json") and "config" not in n and "meta" not in n][0]
    d = json.loads(z.read(name))
    strat = list(d["strategy"].values())[0]
    t = pd.DataFrame(strat["trades"])
    t = t[~t["is_open"].astype(bool)].copy()
    for c in ("open_date", "close_date"):
        t[c] = pd.to_datetime(t[c], utc=True)
    return t, strat, z


def sharpe_daily(seg, start, end, col):
    day = seg["close_date"].dt.floor("D")
    daily = seg.groupby(day)[col].sum() / CAP
    idx = pd.date_range(start, end, freq="D", tz="UTC")
    daily = daily.reindex(idx, fill_value=0.0)
    sd = float(daily.std())
    if len(daily) < 30 or sd == 0:
        return 0.0, daily
    return float(daily.mean() / sd * np.sqrt(365.0)), daily


def seg_metrics(t, start, end, start_equity=CAP):
    seg = t[(t["close_date"] >= start) & (t["close_date"] < end)]
    years = (end - start).days / 365.0
    sh_gross, _ = sharpe_daily(seg, start, end, "pnl_gross")
    sh_net, daily = sharpe_daily(seg, start, end, "profit_abs")
    down = daily[daily < 0]
    sortino = float(daily.mean() / np.sqrt((down ** 2).mean()) * np.sqrt(365)) if len(down) and (down ** 2).mean() > 0 else 0.0
    ann_ret = float(seg["profit_abs"].sum() / start_equity / years)   # 区间起始权益口径
    eq = start_equity + daily.cumsum() * CAP
    dd = (eq / eq.cummax() - 1.0).min() if len(eq) else 0.0
    calmar = float(ann_ret / abs(dd)) if dd < 0 else 0.0
    wins = seg[seg["profit_abs"] > 0]
    losses = seg[seg["profit_abs"] < 0]
    pf = float(wins["profit_abs"].sum() / -losses["profit_abs"].sum()) if len(losses) and losses["profit_abs"].sum() < 0 else float("inf")
    # 钱包余额近似：初始资金 + 截至各平仓日的累计盈亏
    ts = seg.sort_values("close_date")
    avg_wallet = float((start_equity + (ts["profit_abs"].cumsum().shift(1).fillna(0.0))).mean())
    vol = float((ts["amount"] * ts["open_rate"] + ts["amount"] * ts["close_rate"]).sum())
    return {
        "ann_return": ann_ret, "sharpe": sh_gross, "sortino": sortino, "calmar": calmar,
        "max_drawdown": float(dd), "win_rate": float(len(wins) / len(seg)) if len(seg) else 0.0,
        "profit_factor": pf, "turnover_per_year": float(vol / avg_wallet / years) if avg_wallet > 0 else 0.0,
        "n_trades": int(len(seg)), "sharpe_net_of_costs": sh_net,
        "n_long": int((~seg["is_short"].astype(bool)).sum()), "n_short": int(seg["is_short"].astype(bool).sum()),
        "pnl_net": float(seg["profit_abs"].sum()), "funding_fees": float(seg["funding_fees"].sum()),
        "fees": float(seg["fees"].sum()),
    }


def main():
    path = sys.argv[1]
    if path == "latest":
        fs = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "..", "backtest_results", "*.zip")),
                    key=os.path.getmtime)
        path = fs[-1]
    t, strat, z = load_trades(path)
    t["fees"] = t["amount"] * t["open_rate"] * t["fee_open"] + t["amount"] * t["close_rate"] * t["fee_close"]
    t["pnl_gross"] = t["profit_abs"] + t["fees"]
    tr = seg_metrics(t, TRAIN_START, VALID_START, CAP)
    va = seg_metrics(t, VALID_START, VALID_END, CAP + tr["pnl_net"])
    full = seg_metrics(t, TRAIN_START, VALID_END, CAP)
    out = {"file": os.path.basename(path), "train": tr, "valid": va, "all": full}
    if "--json" in sys.argv:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return
    def fmt(m):
        return (f"n={m['n_trades']:5d} (L{m['n_long']}/S{m['n_short']}) ret={m['ann_return']:7.3f} "
                f"sharpe_gross={m['sharpe']:6.3f} sharpe_net={m['sharpe_net_of_costs']:6.3f} sortino={m['sortino']:6.2f} "
                f"calmar={m['calmar']:6.2f} mdd={m['max_drawdown']:7.3f} win={m['win_rate']:.3f} pf={m['profit_factor']:.2f} "
                f"turn={m['turnover_per_year']:6.1f} pnl={m['pnl_net']:9.1f} fund={m['funding_fees']:8.1f} fees={m['fees']:8.1f}")
    print(f"文件: {out['file']}")
    print("TRAIN ", fmt(tr))
    print("VALID ", fmt(va))
    print("ALL   ", fmt(full))
    loss = -(va["sharpe_net_of_costs"] - 0.5 * max(0.0, tr["sharpe_net_of_costs"] - va["sharpe_net_of_costs"]))
    print(f"EP004 loss = {loss:.4f}   (valid={va['sharpe_net_of_costs']:.4f}, train={tr['sharpe_net_of_costs']:.4f})")
    ex = t.groupby("exit_reason").agg(n=("profit_abs", "size"), pnl=("profit_abs", "sum"))
    print(ex.round(1).to_string())
    ls = t.groupby("is_short").agg(n=("profit_abs", "size"), pnl=("profit_abs", "sum"), fund=("funding_fees", "sum"))
    print(ls.round(1).to_string())


if __name__ == "__main__":
    main()
