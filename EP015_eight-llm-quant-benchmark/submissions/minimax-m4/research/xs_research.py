# -*- coding: utf-8 -*-
"""EP013 考场内离线信号研究（仅使用本考场挂载的开发数据）。

目的：验证候选因子的横截面预测力（IC）以及组合的粗略收益特征，
以便在动用什么 Hyperopt 预算之前先定下策略家族。
注意：这是设计验证，不是最终收益结论；最终结果以 Freqtrade 回测为准。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DATA = "/freqtrade/user_data/data/binance/futures"
PAIRS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "LINK", "LTC", "BCH",
         "AVAX", "DOT", "UNI", "ATOM", "NEAR", "FIL", "ETC", "TRX", "XLM", "AAVE"]
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")
FEE = 0.0006
N_POS = 20  # freqtrade: max_open_trades


def load_ohlcv(sym, tf="1d"):
    return pd.read_feather(f"{DATA}/{sym}_USDT_USDT-{tf}-futures.feather")


def load_funding(sym):
    f = pd.read_feather(f"{DATA}/{sym}_USDT_USDT-1h-funding_rate.feather")
    return pd.Series(f["open"].values, index=pd.DatetimeIndex(f["date"]))


def build_panels():
    closes, vols, funds = {}, {}, {}
    for s in PAIRS:
        d = load_ohlcv(s, "1d")
        idx = pd.DatetimeIndex(d["date"])
        closes[s] = pd.Series(d["close"].values, index=idx)
        vols[s] = pd.Series(d["volume"].values, index=idx)
        fr = load_funding(s)
        # 每天 3 次结算，汇总成日度资金费率
        funds[s] = fr.resample("1D").sum()
    close = pd.DataFrame(closes).sort_index()
    vol = pd.DataFrame(vols).sort_index()
    fund = pd.DataFrame(funds).reindex(close.index).fillna(0.0)
    return close, vol, fund


def cross_z(df: pd.DataFrame) -> pd.DataFrame:
    """每个日期在横截面上做 z-score（只用当日横截面，因果）。"""
    mu = df.mean(axis=1)
    sd = df.std(axis=1)
    return df.sub(mu, axis=0).div(sd.replace(0, np.nan), axis=0)


def ic(factor: pd.DataFrame, fwd: pd.DataFrame) -> pd.Series:
    """每个日期的 Spearman IC。"""
    a = factor.rank(axis=1)
    b = fwd.rank(axis=1)
    a = a.sub(a.mean(axis=1), axis=0)
    b = b.sub(b.mean(axis=1), axis=0)
    num = (a * b).sum(axis=1)
    den = np.sqrt((a ** 2).sum(axis=1) * (b ** 2).sum(axis=1))
    return num / den.replace(0, np.nan)


def summarize(series: pd.Series, label: str):
    tr = series[series.index < TRAIN_END].dropna()
    va = series[series.index >= TRAIN_END].dropna()
    def stat(x):
        if len(x) < 20:
            return "n/a"
        m, sd = x.mean(), x.std()
        t = m / (sd / np.sqrt(len(x))) if sd > 0 else np.nan
        return f"mean={m:+.4f} t={t:+.2f} n={len(x)}"
    print(f"   {label:<28} TRAIN {stat(tr):<34} VALID {stat(va)}")


def simulate(score: pd.DataFrame, close: pd.DataFrame, fund: pd.DataFrame,
             n_long=5, n_short=5, buffer=0.0, min_hold=0, label=""):
    """日频再平衡的粗略仿真：每个仓位 = 权益/20，手续费与资金费都算。"""
    ret = close.pct_change().fillna(0.0)
    dates = score.index
    prev_long, prev_short = set(), set()
    hold = {}
    eq = 10000.0
    rows = []
    for i in range(1, len(dates)):
        d, dp = dates[i], dates[i - 1]
        sc = score.loc[dp].dropna()  # 决策只用前一日可得信息
        if len(sc) < 2 * max(n_long, n_short):
            continue
        rk = sc.rank(pct=True)
        want_long = set(rk[rk >= 1 - n_long / len(sc)].index)
        want_short = set(rk[rk <= n_short / len(sc)].index)
        # 滞后带 + 最短持有
        keep_long, keep_short = set(), set()
        for p in prev_long:
            if (p in rk and rk[p] >= 1 - n_long / len(sc) - buffer) or hold.get(p, 0) < min_hold:
                keep_long.add(p)
        for p in prev_short:
            if (p in rk and rk[p] <= n_short / len(sc) + buffer) or hold.get(p, 0) < min_hold:
                keep_short.add(p)
        new_long = (want_long | keep_long)
        new_short = (want_short | keep_short)
        # 每个仓位名义 = 权益 / 20
        notional = eq / N_POS
        traded = 0.0
        for p in set(prev_long) | set(prev_short) | new_long | new_short:
            was = p in prev_long or p in prev_short
            now = p in new_long or p in new_short
            if was != now:
                traded += notional
            elif was and now and ((p in prev_long) != (p in new_long)):
                traded += 2 * notional
        fee = traded * FEE
        # 持仓收益
        pnl = 0.0
        for p in new_long:
            pnl += notional * ret.loc[d, p]
            pnl -= notional * fund.loc[d, p]
        for p in new_short:
            pnl -= notional * ret.loc[d, p]
            pnl += notional * fund.loc[d, p]
        pnl -= fee
        eq += pnl
        rows.append((d, pnl / 10000.0, traded / max(eq, 1), len(new_long) + len(new_short)))
        for p in set(hold):
            hold[p] = hold.get(p, 0) + 1
        for p in new_long | new_short:
            hold[p] = 1
        prev_long, prev_short = new_long, new_short
    res = pd.DataFrame(rows, columns=["date", "r", "turn", "npos"]).set_index("date")
    def sh(x):
        if len(x) < 30 or x.std() == 0:
            return np.nan
        return float(x.mean() / x.std() * np.sqrt(365))
    tr, va = res[res.index < TRAIN_END], res[res.index >= TRAIN_END]
    print(f"   {label:<34} TRAIN sharpe={sh(tr.r):+.2f} ann={tr.r.mean()*365:+.3f} "
          f"turn/day={tr.turn.mean():.3f} | VALID sharpe={sh(va.r):+.2f} ann={va.r.mean()*365:+.3f} "
          f"turn/day={va.turn.mean():.3f} pos={res.npos.mean():.1f}")
    return res


def main():
    close, vol, fund = build_panels()
    print(f"面板: {close.shape[0]} 天 x {close.shape[1]} 币, {close.index[0].date()} ~ {close.index[-1].date()}")
    logret = np.log(close).diff()
    vol20 = logret.rolling(20).std() * np.sqrt(365)
    vol60 = logret.rolling(60).std() * np.sqrt(365)

    factors = {}
    for w in (5, 10, 21, 42, 63, 126):
        factors[f"mom{w}"] = np.log(close).diff(w)
        factors[f"ramom{w}"] = np.log(close).diff(w) / vol20
    for w in (1, 2, 3, 5, 7):
        factors[f"rev{w}"] = -np.log(close).diff(w) / vol20
    factors["lowvol20"] = -vol20
    factors["lowvol60"] = -vol60
    for w in (3, 7, 14, 30):
        factors[f"carry{w}"] = -fund.rolling(w).mean()
    factors["carry7_z"] = -cross_z(fund.rolling(7).mean())
    # 成交额（USDT）相关
    usdvol = (close * vol)
    factors["lowturn20"] = -np.log(usdvol.rolling(20).mean())

    fwd = {k: np.log(close).shift(-k) - np.log(close) for k in (1, 3, 7)}
    print("\n=== 横截面 IC（factor@t 对 未来k日收益）===")
    for name, f in factors.items():
        for k in (1, 3, 7):
            summarize(ic(f, fwd[k]), f"{name} -> fwd{k}")

    print("\n=== 组合粗略仿真（n_long=n_short=5，无滞后带）===")
    z = {k: cross_z(v) for k, v in factors.items()}
    combos = {
        "ramom21": z["ramom21"],
        "ramom42": z["ramom42"],
        "ramom63": z["ramom63"],
        "ramom21+rev3": 0.5 * z["ramom21"] + 0.5 * z["rev3"],
        "ramom21+carry7": 0.5 * z["ramom21"] + 0.5 * z["carry7"],
        "ramom42+carry7": 0.5 * z["ramom42"] + 0.5 * z["carry7"],
        "ramom21+rev3+carry7": (z["ramom21"] + z["rev3"] + z["carry7"]) / 3,
        "lowvol60": z["lowvol60"],
        "carry14": z["carry14"],
        "rev3": z["rev3"],
    }
    for name, s in combos.items():
        simulate(s, close, fund, 5, 5, 0.0, 0, name)

    print("\n=== 换手控制对比（ramom42+carry7）===")
    s = combos["ramom42+carry7"]
    for buf in (0.0, 0.15, 0.3):
        for mh in (0, 3, 7):
            simulate(s, close, fund, 5, 5, buf, mh, f"buf={buf} minhold={mh}")

    print("\n=== 宽度对比（ramom42+carry7, buf=0.15, mh=3）===")
    for n in (3, 5, 8, 10):
        simulate(s, close, fund, n, n, 0.15, 3, f"n={n}")


if __name__ == "__main__":
    main()
