# -*- coding: utf-8 -*-
"""EP013 考场内离线研究（第三轮）：标准化方式 + 执行延迟敏感性。

只用本考场开发数据。目的：决定因子合成是走「横截面z-score」还是「固定常数缩放」，
并评估 1 根 K 线执行延迟对结论的影响。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DATA = "/freqtrade/user_data/data/binance/futures"
PAIRS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "LINK", "LTC", "BCH",
         "AVAX", "DOT", "UNI", "ATOM", "NEAR", "FIL", "ETC", "TRX", "XLM", "AAVE"]
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")
FEE = 0.0006
N_POS = 20


def build_panels():
    closes, opens, funds = {}, {}, {}
    for s in PAIRS:
        d = pd.read_feather(f"{DATA}/{s}_USDT_USDT-1d-futures.feather")
        idx = pd.DatetimeIndex(d["date"])
        closes[s] = pd.Series(d["close"].values, index=idx)
        opens[s] = pd.Series(d["open"].values, index=idx)
        f = pd.read_feather(f"{DATA}/{s}_USDT_USDT-1h-funding_rate.feather")
        fr = pd.Series(f["open"].values, index=pd.DatetimeIndex(f["date"]))
        funds[s] = fr.resample("1D").sum()
    close = pd.DataFrame(closes).sort_index()
    open_ = pd.DataFrame(opens).sort_index()
    fund = pd.DataFrame(funds).reindex(close.index).fillna(0.0)
    return close, open_, fund


def cross_z(df):
    mu, sd = df.mean(axis=1), df.std(axis=1)
    return df.sub(mu, axis=0).div(sd.replace(0, np.nan), axis=0)


def simulate(score, close, open_, fund, n_long=5, n_short=5, buffer=0.15, min_hold=0, delay=0):
    """delay=0: 信号日收盘价成交；delay=1: 信号日之后第 1 天收盘价成交（更保守）。"""
    ret = close.pct_change().fillna(0.0)
    dates = score.index
    prev_long, prev_short, held = set(), set(), {}
    eq = 10000.0
    rows = []
    for i in range(1 + delay, len(dates) - 1):
        dsig, d, dnext = dates[i - 1 - delay], dates[i], dates[i + 1]
        sc = score.loc[dsig].dropna()
        if len(sc) < 2 * max(n_long, n_short):
            continue
        n = len(sc)
        rk = sc.rank(pct=True)
        want_long = set(rk[rk >= 1 - n_long / n].index)
        want_short = set(rk[rk <= n_short / n].index)
        keep_long = {p for p in prev_long
                     if (p in rk and rk[p] >= 1 - n_long / n - buffer) or held.get(p, 0) < min_hold}
        keep_short = {p for p in prev_short
                      if (p in rk and rk[p] <= n_short / n + buffer) or held.get(p, 0) < min_hold}
        new_long, new_short = want_long | keep_long, want_short | keep_short
        notional = eq / N_POS
        traded = 0.0
        for p in set(prev_long) | set(prev_short) | new_long | new_short:
            was, now = p in prev_long or p in prev_short, p in new_long or p in new_short
            if was != now:
                traded += notional
            elif was and now and ((p in prev_long) != (p in new_long)):
                traded += 2 * notional
        pnl = -traded * FEE
        # 从 d 收盘持有到 dnext 收盘
        r_next = close.loc[dnext] / close.loc[d] - 1.0
        for p in new_long:
            pnl += notional * (r_next[p] - fund.loc[dnext, p])
        for p in new_short:
            pnl += notional * (-r_next[p] + fund.loc[dnext, p])
        eq += pnl
        rows.append((dnext, pnl / 10000.0, traded / max(eq, 1), len(new_long) + len(new_short)))
        held = {p: held.get(p, 0) + 1 for p in new_long | new_short}
        prev_long, prev_short = new_long, new_short
    return pd.DataFrame(rows, columns=["date", "r", "turn", "npos"]).set_index("date")


def sharpe(x):
    return float(x.mean() / x.std() * np.sqrt(365)) if len(x) > 30 and x.std() > 0 else np.nan


def report(res, label):
    tr, va = res[res.index < TRAIN_END], res[res.index >= TRAIN_END]
    print(f"   {label:<44} TR sh={sharpe(tr.r):+.2f} ann={tr.r.mean()*365:+.3f} turn={tr.turn.mean():.3f} "
          f"| VA sh={sharpe(va.r):+.2f} ann={va.r.mean()*365:+.3f} turn={va.turn.mean():.3f}")


def main():
    close, open_, fund = build_panels()
    logc = np.log(close)
    vol20 = logc.diff().rolling(20).std() * np.sqrt(365)
    mom = logc.diff(21) / vol20
    carry = -fund.rolling(7).mean()
    rev = -logc.diff(3) / vol20

    # 常数缩放：用训练段横截面离散度
    def train_disp(df):
        sub = df[df.index < TRAIN_END]
        return float(sub.std(axis=1).median())
    km, kc, kr = train_disp(mom), train_disp(carry), train_disp(rev)
    print(f"训练段横截面离散度中位数: mom={km:.4f} carry={kc:.6f} rev={kr:.4f}")

    print("\n=== 合成方式对比（n=5/5, buffer=0.15, mh=0, delay=0）===")
    zs = cross_z(mom) + cross_z(carry)
    fixed = mom / km + carry / kc
    report(simulate(zs, close, open_, fund), "横截面z-score 合成 (mom21+carry7)")
    report(simulate(fixed, close, open_, fund), "固定常数缩放 合成 (mom21+carry7)")

    print("\n=== 执行延迟敏感性 ===")
    for delay in (0, 1, 2):
        report(simulate(zs, close, open_, fund, delay=delay), f"z-score 合成, delay={delay}天")
        report(simulate(fixed, close, open_, fund, delay=delay), f"常数缩放 合成, delay={delay}天")

    print("\n=== 权重扫描（z-score 合成, delay=1）===")
    for w in (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0):
        s = cross_z(mom) + w * cross_z(carry)
        report(simulate(s, close, open_, fund, delay=1), f"w_carry={w}")

    print("\n=== 反转权重扫描（z-score 合成, w_carry=1, delay=1）===")
    for w in (0.0, 0.25, 0.5, 1.0):
        s = cross_z(mom) + cross_z(carry) + w * cross_z(rev)
        report(simulate(s, close, open_, fund, delay=1), f"w_rev={w}")

    print("\n=== 动量/carry 窗口扫描（z-score 合成, delay=1, 1:1）===")
    for mw in (10, 15, 21, 30, 42, 63):
        m = logc.diff(mw) / vol20
        report(simulate(cross_z(m) + cross_z(carry), close, open_, fund, delay=1), f"mom{mw}")
    for cw in (3, 5, 7, 10, 14, 21):
        c = -fund.rolling(cw).mean()
        report(simulate(cross_z(mom) + cross_z(c), close, open_, fund, delay=1), f"carry{cw}")


if __name__ == "__main__":
    main()
