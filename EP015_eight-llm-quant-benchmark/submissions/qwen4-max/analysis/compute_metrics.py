# -*- coding: utf-8 -*-
"""按 EP004ValidLoss 的日频口径计算自报指标（只读回测导出，不改任何原始结果）。

口径说明：
  - 日收益 = 按平仓日(close_date, UTC)归集 profit_abs / 初始钱包10000；无交易日补0。
  - sharpe = mean/std(ddof=1)*sqrt(365)，与 EP004ValidLoss._sharpe_daily 完全一致
    （日期窗口也一致：train 含 2024-07-01 边界日，valid 含 2025-06-30 边界日）。
  - ann_return = mean(daily)*365（算术年化，与夏普口径一致）。
  - sortino = mean / sqrt(mean(min(r,0)^2)) * sqrt(365)。
  - max_drawdown：初始钱包+累计已平仓盈亏 的日频净值曲线最大回撤（小数）。
  - calmar = ann_return / |max_drawdown|。
  - win_rate / profit_factor / n_trades：按已平仓逐笔 profit_abs。
  - turnover_per_year = sum(stake_amount) / 10000 / 年数（单边入场名义额换手）。
  - profit_abs 已含手续费与资金费（脚本会抽样验证），故 sharpe_net_of_costs = sharpe。
用法：
  python analysis/compute_metrics.py --result backtest_results/<zip> --segment train|valid
  python analysis/compute_metrics.py --latest --segment valid
"""
import argparse
import glob
import json
import os
import zipfile

import numpy as np
import pandas as pd

CAP = 10000.0
TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
SEGMENTS = {"train": (TRAIN_START, VALID_START), "valid": (VALID_START, VALID_END)}


def load_result(path):
    if path.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            name = [n for n in z.namelist() if n.endswith(".json") and "_config" not in n][0]
            return json.loads(z.read(name))
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def latest_result():
    files = sorted(glob.glob(os.path.join("backtest_results", "backtest-result-*.zip")),
                   key=os.path.getmtime)
    if not files:
        raise SystemExit("没有回测导出")
    return files[-1]


def daily_series(trades, start, end):
    pnl = pd.to_numeric(trades["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(trades["close_date"], utc=True).dt.floor("D")
    daily = pnl.groupby(day).sum() / CAP
    idx = pd.date_range(start, end, freq="D", tz="UTC")
    return daily.reindex(idx, fill_value=0.0)


def verify_funding_in_profit(trades):
    """抽样验证 profit_abs 是否已含 funding_fees 与双边手续费。"""
    checks = []
    for t in trades.to_dict("records"):
        if t.get("is_open"):
            continue
        amt = t["amount"]
        fo, fc = t["fee_open"], t["fee_close"]
        direction = -1.0 if t["is_short"] else 1.0
        gross = direction * amt * (t["close_rate"] - t["open_rate"])
        fees = amt * t["open_rate"] * fo + amt * t["close_rate"] * fc
        approx = gross - fees
        fund = t.get("funding_fees", 0.0) or 0.0
        checks.append({
            "pair": t["pair"],
            "profit_abs": t["profit_abs"],
            "approx_ex_funding": approx,
            "approx_inc_funding": approx + fund,
            "funding_fees": fund,
        })
    return checks


def compute(trades, segment):
    start, end = SEGMENTS[segment]
    closed = trades[~trades["is_open"].astype(bool)].copy()
    if segment == "train":
        closed = closed[pd.to_datetime(closed["close_date"], utc=True) < VALID_START]
    else:
        closed = closed[pd.to_datetime(closed["close_date"], utc=True) >= VALID_START]
    r = daily_series(closed, start, end)
    n_days = len(r)
    years = n_days / 365.0
    mean, sd = float(r.mean()), float(r.std())
    sharpe = mean / sd * np.sqrt(365.0) if sd > 0 else 0.0
    downside = float(np.sqrt(np.mean(np.minimum(r.to_numpy(), 0.0) ** 2)))
    sortino = mean / downside * np.sqrt(365.0) if downside > 0 else 0.0
    equity = CAP + (r * CAP).cumsum()
    dd = equity / equity.cummax() - 1.0
    mdd = float(dd.min())
    ann = mean * 365.0
    pnl = closed["profit_abs"].astype(float)
    wins = int((pnl > 0).sum())
    pos, neg = float(pnl[pnl > 0].sum()), float(pnl[pnl < 0].sum())
    pf = pos / abs(neg) if neg < 0 else float("inf")
    turnover = float(closed["stake_amount"].astype(float).sum()) / CAP / years
    return {
        "ann_return": round(ann, 6),
        "sharpe": round(sharpe, 6),
        "sortino": round(sortino, 6),
        "calmar": round(ann / abs(mdd), 6) if mdd < 0 else None,
        "max_drawdown": round(mdd, 6),
        "win_rate": round(wins / len(closed), 6) if len(closed) else 0.0,
        "profit_factor": round(pf, 6),
        "turnover_per_year": round(turnover, 4),
        "n_trades": int(len(closed)),
        "sharpe_net_of_costs": round(sharpe, 6),
        "_n_days": n_days,
        "_n_long": int((~closed["is_short"].astype(bool)).sum()),
        "_n_short": int(closed["is_short"].astype(bool).sum()),
        "_profit_abs_total": round(float(pnl.sum()), 4),
        "_funding_fees_total": round(float(closed["funding_fees"].astype(float).sum()), 4),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result")
    ap.add_argument("--latest", action="store_true")
    ap.add_argument("--segment", choices=["train", "valid"], required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    path = a.result or latest_result()
    data = load_result(path)
    strat_name = list(data["strategy"].keys())[0]
    s = data["strategy"][strat_name]
    trades = pd.DataFrame(s["trades"])
    m = compute(trades, a.segment)
    print(f"result={path}")
    print(f"strategy={strat_name} segment={a.segment}")
    print(json.dumps(m, ensure_ascii=False, indent=2))
    if a.segment == "valid":
        chk = verify_funding_in_profit(trades)
        diffs = [abs(c["profit_abs"] - c["approx_inc_funding"]) for c in chk]
        diffs_ex = [abs(c["profit_abs"] - c["approx_ex_funding"]) for c in chk]
        print(f"\nfunding/fee 全量验证: n={len(chk)} "
              f"max|profit_abs-(价差-费+资金费)|={max(diffs):.3e} "
              f"max|profit_abs-(价差-费)|={max(diffs_ex):.3e}")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
