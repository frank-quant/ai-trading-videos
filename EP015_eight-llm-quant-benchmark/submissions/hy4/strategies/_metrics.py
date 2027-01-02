# -*- coding: utf-8 -*-
"""开发期辅助：从 backtest_results/*.zip 的逐笔导出计算指标（口径与 EP004ValidLoss 一致）。
用法: python _metrics.py <zip> [train|valid|all] [--json out.json]
"""
import argparse
import glob
import json
import zipfile

import numpy as np
import pandas as pd

CAP = 10000.0
TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC")
VALID_START = pd.Timestamp("2024-07-01", tz="UTC")
VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
FEE = 0.0006


def load_trades(path):
    if path.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            name = [n for n in z.namelist() if n.endswith(".json") and "_config" not in n][0]
            data = json.loads(z.read(name))
        trades = data["strategy"][list(data["strategy"].keys())[0]]["trades"]
    else:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        trades = d["strategy"][list(d["strategy"].keys())[0]]["trades"]
    df = pd.DataFrame(trades)
    df["close_date"] = pd.to_datetime(df["close_date"], utc=True)
    df["open_date"] = pd.to_datetime(df["open_date"], utc=True)
    return df


def daily_series(df, start, end):
    pnl = pd.to_numeric(df["profit_abs"], errors="coerce").fillna(0.0)
    day = df["close_date"].dt.floor("D")
    daily = pnl.groupby(day).sum() / CAP
    idx = pd.date_range(start, end, freq="D", tz="UTC")
    return daily.reindex(idx, fill_value=0.0)


def metrics(df, start, end):
    seg = df[(df["close_date"] >= start) & (df["close_date"] < end)]
    d = daily_series(seg, start, end)
    sd = float(d.std())
    sh = float(d.mean() / sd * np.sqrt(365)) if sd > 0 else 0.0
    downside = float(np.sqrt(np.mean(np.minimum(d.to_numpy(), 0.0) ** 2)))
    sortino = float(d.mean() / downside * np.sqrt(365)) if downside > 0 else 0.0
    cum = (1 + d).cumprod()
    mdd = float((cum / cum.cummax() - 1).min())
    ann = float(d.mean() * 365)
    wins = seg["profit_abs"] > 0
    pos = float(seg.loc[wins, "profit_abs"].sum())
    neg = float(-seg.loc[~wins, "profit_abs"].sum())
    pf = pos / neg if neg > 0 else float("inf")
    years = (end - start).days / 365.25
    turn = float(2 * seg["stake_amount"].sum() / CAP / years)
    out = {
        "ann_return": round(ann, 6), "sharpe": round(sh, 6),
        "sortino": round(sortino, 6), "calmar": round(ann / abs(mdd), 6) if mdd < 0 else 0.0,
        "max_drawdown": round(mdd, 6), "win_rate": round(float(wins.mean()), 6),
        "profit_factor": round(pf, 6), "turnover_per_year": round(turn, 6),
        "n_trades": int(len(seg)), "sharpe_net_of_costs": round(sh, 6),
    }
    return out, seg, d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip", nargs="?", default=None)
    ap.add_argument("seg", nargs="?", default="all", choices=["train", "valid", "all"])
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    z = a.zip or sorted(glob.glob("/freqtrade/user_data/backtest_results/*.zip"))[-1]
    df = load_trades(z)
    print(f"file={z}  total_trades={len(df)}")
    res = {}
    for seg, (s, e) in (("train", (TRAIN_START, VALID_START)), ("valid", (VALID_START, VALID_END))):
        m, sdf, d = metrics(df, s, e)
        res[seg] = m
        nlong = int((~sdf["is_short"]).sum())
        nshort = int(sdf["is_short"].sum())
        pnl_long = float(sdf.loc[~sdf["is_short"], "profit_abs"].sum())
        pnl_short = float(sdf.loc[sdf["is_short"], "profit_abs"].sum())
        print(f"--- {seg} ---")
        print(json.dumps(m, ensure_ascii=False, indent=2))
        print(f"long/short trades={nlong}/{nshort}  long_pnl={pnl_long:.1f} short_pnl={pnl_short:.1f}")
        print(f"avg_duration_days={(sdf['close_date']-sdf['open_date']).dt.total_seconds().mean()/86400:.2f}")
        print("exit_reasons:", sdf["exit_reason"].value_counts().to_dict())
        loss = -(m["sharpe"] - 0.5 * max(0, res["train"]["sharpe"] - m["sharpe"])) if seg == "valid" else None
    ts, vs = res["train"]["sharpe"], res["valid"]["sharpe"]
    print(f"EP004 loss = {-(vs - 0.5*max(0, ts-vs)):.4f}  (train_sharpe={ts}, valid_sharpe={vs})")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
