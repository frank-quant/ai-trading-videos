# -*- coding: utf-8 -*-
"""EP013 考场内离线研究（第四轮）：等名义 vs 反波动率仓位（风险平价）。

只用本考场开发数据。目的：决定是否值得为仓位加一层波动率倒数加权。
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


def build():
    closes, funds = {}, {}
    for s in PAIRS:
        d = pd.read_feather(f"{DATA}/{s}_USDT_USDT-1d-futures.feather")
        closes[s] = pd.Series(d["close"].values, index=pd.DatetimeIndex(d["date"]))
        f = pd.read_feather(f"{DATA}/{s}_USDT_USDT-1h-funding_rate.feather")
        fr = pd.Series(f["open"].values, index=pd.DatetimeIndex(f["date"]))
        funds[s] = fr.resample("1D").sum()
    close = pd.DataFrame(closes).sort_index()
    fund = pd.DataFrame(funds).reindex(close.index).fillna(0.0)
    return close, fund


def cross_z(df):
    mu, sd = df.mean(axis=1), df.std(axis=1)
    return df.sub(mu, axis=0).div(sd.replace(0, np.nan), axis=0).clip(-3, 3)


def simulate(score, close, fund, vol, n_pos=5, buffer=0.15, delay=1, inv_vol=False):
    ret = close.pct_change().fillna(0.0)
    dates = score.index
    prev_long, prev_short, held = set(), set(), {}
    eq = 10000.0
    rows = []
    for i in range(1 + delay, len(dates) - 1):
        dsig, d, dnext = dates[i - 1 - delay], dates[i], dates[i + 1]
        sc = score.loc[dsig].dropna()
        if len(sc) < 2 * n_pos:
            continue
        n = len(sc)
        rk = sc.rank(pct=True)
        want_long = set(rk[rk >= 1 - n_pos / n].index)
        want_short = set(rk[rk <= n_pos / n].index)
        keep_long = {p for p in prev_long if (p in rk and rk[p] >= 1 - n_pos / n - buffer) or held.get(p, 0) < 0}
        keep_short = {p for p in prev_short if (p in rk and rk[p] <= n_pos / n + buffer) or held.get(p, 0) < 0}
        new_long, new_short = want_long | keep_long, want_short | keep_short
        base = eq / N_POS
        w = {p: 1.0 for p in new_long | new_short}
        if inv_vol:
            iv = (1.0 / vol.loc[dsig]).clip(lower=1e-6)
            iv = iv / iv.mean()          # 归一化：全体 20 币的平均权重 = 1
            w = {p: float(np.clip(iv.get(p, 1.0), 0.5, 1.5)) for p in w}
        traded = 0.0
        for p in set(prev_long) | set(prev_short) | new_long | new_short:
            was, now = p in prev_long or p in prev_short, p in new_long or p in new_short
            ww = w.get(p, 1.0)
            if was != now:
                traded += base * ww
            elif was and now and ((p in prev_long) != (p in new_long)):
                traded += 2 * base * ww
        pnl = -traded * FEE
        r_next = close.loc[dnext] / close.loc[d] - 1.0
        for p in new_long:
            pnl += base * w[p] * (r_next[p] - fund.loc[dnext, p])
        for p in new_short:
            pnl += base * w[p] * (-r_next[p] + fund.loc[dnext, p])
        eq += pnl
        rows.append((dnext, pnl / 10000.0, traded / max(eq, 1), len(new_long) + len(new_short)))
        held = {p: held.get(p, 0) + 1 for p in new_long | new_short}
        prev_long, prev_short = new_long, new_short
    return pd.DataFrame(rows, columns=["date", "r", "turn", "npos"]).set_index("date")


def sharpe(x):
    return float(x.mean() / x.std() * np.sqrt(365)) if len(x) > 30 and x.std() > 0 else np.nan


def mdd(x):
    c = (1 + x).cumprod()
    return float((c / c.cummax() - 1).min())


def report(res, label):
    tr, va = res[res.index < TRAIN_END], res[res.index >= TRAIN_END]
    print(f"   {label:<34} TR sh={sharpe(tr.r):+.2f} ann={tr.r.mean()*365:+.3f} mdd={mdd(tr.r):+.3f} "
          f"| VA sh={sharpe(va.r):+.2f} ann={va.r.mean()*365:+.3f} mdd={mdd(va.r):+.3f}")


def main():
    close, fund = build()
    logc = np.log(close)
    vol20 = logc.diff().rolling(20).std() * np.sqrt(365)
    mom = logc.diff(21) / vol20
    carry = -fund.rolling(7).mean()
    for w_c in (0.5, 1.0, 2.0):
        score = cross_z(mom) + w_c * cross_z(carry)
        for inv in (False, True):
            for delay in (0, 1):
                report(simulate(score, close, fund, vol20, 5, 0.15, delay, inv),
                       f"w_carry={w_c} inv_vol={inv} delay={delay}")


if __name__ == "__main__":
    main()
