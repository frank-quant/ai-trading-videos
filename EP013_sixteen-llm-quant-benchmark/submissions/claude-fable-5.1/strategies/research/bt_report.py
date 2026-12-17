# -*- coding: utf-8 -*-
"""读取 freqtrade 回测 zip，按 EP004ValidLoss 的口径（平仓日归集 profit_abs / 初始资金，无交易日补 0，sqrt(365) 年化）
计算 TRAIN / VALID 指标，并打印多空笔数、换手等。用法：python -I bt_report.py [zip路径|最新]"""
import sys, zipfile, json, glob, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRAIN_START = pd.Timestamp("2021-01-01", tz="UTC"); VALID_START = pd.Timestamp("2024-07-01", tz="UTC"); VALID_END = pd.Timestamp("2025-06-30", tz="UTC")
CAP = 10000.0

def load(zpath):
    with zipfile.ZipFile(zpath) as zf:
        name = [n for n in zf.namelist() if n.endswith(".json") and "config" not in n][0]
        data = json.loads(zf.read(name))
    strat = list(data["strategy"].keys())[0]
    s = data["strategy"][strat]
    trades = pd.DataFrame(s["trades"])
    return strat, s, trades

def daily_series(tr, start, end):
    if len(tr) == 0:
        return pd.Series(0.0, index=pd.date_range(start, end, freq="D", tz="UTC"))
    pnl = pd.to_numeric(tr["profit_abs"], errors="coerce").fillna(0.0)
    day = pd.to_datetime(tr["close_date"], utc=True).dt.floor("D")
    d = pnl.groupby(day).sum() / CAP
    idx = pd.date_range(start, end, freq="D", tz="UTC")
    return d.reindex(idx, fill_value=0.0)

def sharpe(d):
    sd = d.std()
    return 0.0 if len(d) < 30 or sd == 0 else float(d.mean() / sd * np.sqrt(365))

def metrics(tr, start, end, label):
    d = daily_series(tr, start, end)
    n_days = len(d)
    years = n_days / 365.0
    total_ret = d.sum()                               # 以初始资金为分母的简单累计收益（与 loss 口径一致）
    ann_return = total_ret / years
    sr = sharpe(d)
    neg = d[d < 0]
    dd_denom = float(np.sqrt((neg ** 2).sum() / n_days)) if len(neg) else 0.0
    sortino = float(d.mean() / dd_denom * np.sqrt(365)) if dd_denom > 0 else 0.0
    eq = d.cumsum()
    mdd = float((eq - eq.cummax()).min())            # 以初始资金为分母的最大回撤（负数，取绝对值报告）
    calmar = float(ann_return / abs(mdd)) if mdd < 0 else 0.0
    n = len(tr)
    wins = int((tr["profit_abs"] > 0).sum()) if n else 0
    gp = float(tr.loc[tr["profit_abs"] > 0, "profit_abs"].sum()) if n else 0.0
    gl = float(-tr.loc[tr["profit_abs"] < 0, "profit_abs"].sum()) if n else 0.0
    pf = gp / gl if gl > 0 else float("inf")
    # 换手：成交名义（开+平）/ 初始资金 / 年
    notional = float((tr["stake_amount"] * 2).sum()) if n else 0.0
    turnover = notional / CAP / years
    n_long = int((tr["is_short"] == False).sum()) if n else 0
    n_short = int((tr["is_short"] == True).sum()) if n else 0
    out = dict(ann_return=round(float(ann_return), 4), sharpe=round(sr, 4), sortino=round(sortino, 4), calmar=round(calmar, 4),
               max_drawdown=round(abs(mdd), 4), win_rate=round(wins / n, 4) if n else 0.0, profit_factor=round(pf, 4) if np.isfinite(pf) else None,
               turnover_per_year=round(turnover, 2), n_trades=n, sharpe_net_of_costs=round(sr, 4),
               _n_long=n_long, _n_short=n_short, _days=n_days,
               _fees=round(float(tr["fee_open"].mul(tr["stake_amount"]).sum() + tr["fee_close"].mul(tr["stake_amount"]).sum()), 2) if n else 0.0,
               _funding=round(float(tr["funding_fees"].sum()), 2) if n and "funding_fees" in tr else None,
               _long_pnl=round(float(tr.loc[tr["is_short"] == False, "profit_abs"].sum()), 2) if n else 0.0,
               _short_pnl=round(float(tr.loc[tr["is_short"] == True, "profit_abs"].sum()), 2) if n else 0.0,
               _exit_reasons=tr["exit_reason"].value_counts().to_dict() if n else {})
    print(f"[{label}] " + json.dumps(out, ensure_ascii=False))
    return out

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "latest"
    if arg == "latest":
        zpath = sorted(glob.glob(os.path.join(ROOT, "backtest_results", "*.zip")), key=os.path.getmtime)[-1]
    elif arg.endswith(".zip"):
        zpath = arg
    else:   # 按策略名找最新一份（读 .meta.json）
        cands = []
        for m in glob.glob(os.path.join(ROOT, "backtest_results", "*.meta.json")):
            meta = json.load(open(m, encoding="utf-8"))
            if arg in meta:
                cands.append(m.replace(".meta.json", ".zip"))
        zpath = sorted(cands, key=os.path.getmtime)[-1]
    strat, s, tr = load(zpath)
    print("zip:", os.path.basename(zpath), "strategy:", strat, "timerange:", s.get("timerange"), "backtest:", s.get("backtest_start"), "->", s.get("backtest_end"))
    print("freqtrade stats: total_trades", s.get("total_trades"), "profit_total", round(s.get("profit_total", 0), 4), "sharpe(ft)", round(s.get("sharpe", 0), 3),
          "max_dd(acct)", round(s.get("max_drawdown_account", 0), 4), "final_balance", round(s.get("final_balance", 0), 2), "trades_per_day", s.get("trades_per_day"))
    if len(tr):
        cd = pd.to_datetime(tr["close_date"], utc=True)
        bt_start = pd.Timestamp(s["backtest_start"], tz="UTC"); bt_end = pd.Timestamp(s["backtest_end"], tz="UTC")
        if bt_start < VALID_START:
            m_tr = metrics(tr[cd < VALID_START], TRAIN_START, VALID_START, "TRAIN(按平仓日归集; 日历=EP004 date_range 2021-01-01..2024-07-01 含两端, 无交易日补零)")
        if bt_end > VALID_START:
            m_va = metrics(tr[cd >= VALID_START], VALID_START, VALID_END, "VALID(按平仓日归集; 日历=EP004 date_range 2024-07-01..2025-06-30 含两端, 无交易日补零)")
        if bt_start < VALID_START and bt_end > VALID_START:
            ts, vs = m_tr["sharpe"], m_va["sharpe"]
            print("EP004 loss =", round(-(vs - 0.5 * max(0, ts - vs)), 4))
        print("avg holding hours:", round(float(tr["trade_duration"].mean() / 60), 1), "| avg stake:", round(float(tr["stake_amount"].mean()), 1),
              "| open-trade dist by pair (top):", tr["pair"].value_counts().head(5).to_dict())
    else:
        print("NO TRADES")
