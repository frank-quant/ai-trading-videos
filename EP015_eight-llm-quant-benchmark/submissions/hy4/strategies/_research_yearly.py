# -*- coding: utf-8 -*-
"""开发期离线研究 3：因子的分年度表现，判断是否存在状态依赖。"""
import glob
import numpy as np
import pandas as pd

DIR = "/freqtrade/user_data/data/binance/futures"
PAIRS = ("BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE").split()


def load():
    return {p: pd.read_feather(glob.glob(f"{DIR}/{p}_USDT_USDT-1d-futures.feather")[0]).set_index("date") for p in PAIRS}


def panel(d, col="close"):
    return pd.DataFrame({p: v[col] for p, v in d.items()}).sort_index()


def rk(x):
    return x.rank(axis=1, pct=True)


def yearly(score, fwd, label, k=5, cost=0.0006):
    f = score.rank(axis=1, pct=True).shift(1)
    w = (f > 1 - k / 20 - 1e-9).astype(float) - (f <= k / 20 + 1e-9).astype(float)
    w = w / k
    net = (w * fwd).sum(axis=1) - (w - w.shift(1)).abs().sum(axis=1) * cost
    print(f"--- {label} ---")
    for yr, x in net.groupby(net.index.year):
        x = x.dropna()
        sh = x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else 0
        print(f"  {yr}: netSharpe={sh:6.2f} ann={x.mean()*365:7.3f} n={len(x)}")


def main():
    d = load()
    c, h, l = panel(d), panel(d, "high"), panel(d, "low")
    fwd = c.pct_change().shift(-1)
    lr = np.log(c).diff()
    vol = lr.rolling(30, min_periods=20).std()
    pos20 = (c - l.rolling(20, min_periods=10).min()) / (h.rolling(20, min_periods=10).max() - l.rolling(20, min_periods=10).min()).replace(0, np.nan)
    pos60 = (c - l.rolling(60, min_periods=30).min()) / (h.rolling(60, min_periods=30).max() - l.rolling(60, min_periods=30).min()).replace(0, np.nan)
    mom14 = (c / c.shift(14) - 1).div(vol * np.sqrt(14))
    mom30 = (c / c.shift(30) - 1).div(vol * np.sqrt(30))
    rev3 = -(c / c.shift(3) - 1).div(vol * np.sqrt(3))
    lowvol = -vol
    fr = {p: pd.read_feather(glob.glob(f"{DIR}/{p}_USDT_USDT-1h-funding_rate.feather")[0])[["date", "open"]].set_index("date")["open"] for p in PAIRS}
    frd = pd.DataFrame(fr).sort_index().reindex(c.index, method="ffill", tolerance=pd.Timedelta(days=2))
    fund7 = -frd.rolling(7, min_periods=1).mean()

    for label, s in {
        "pos20": rk(pos20), "pos60": rk(pos60), "fund7": rk(fund7),
        "mom14": rk(mom14), "mom30": rk(mom30), "rev3": rk(rev3),
        "lowvol": rk(lowvol),
        "pos60+fund7": .5 * rk(pos60) + .5 * rk(fund7),
        "pos20+fund7": .5 * rk(pos20) + .5 * rk(fund7),
        "pos60+mom30": .5 * rk(pos60) + .5 * rk(mom30),
        "pos60+fund7+mom30": .4 * rk(pos60) + .3 * rk(fund7) + .3 * rk(mom30),
        "pos60+fund7+rev3": .4 * rk(pos60) + .3 * rk(fund7) + .3 * rk(rev3),
        "pos60+fund7+lowvol": .4 * rk(pos60) + .3 * rk(fund7) + .3 * rk(lowvol),
        "pos20+fund7+mom30": .4 * rk(pos20) + .3 * rk(fund7) + .3 * rk(mom30),
        "pos20+fund7+mom14": .4 * rk(pos20) + .3 * rk(fund7) + .3 * rk(mom14),
        "pos20+mom30": .5 * rk(pos20) + .5 * rk(mom30),
        "pos20+mom30+fund7": .34 * rk(pos20) + .33 * rk(fund7) + .33 * rk(mom30),
        "pos20+fund7(0.65/0.35)": .65 * rk(pos20) + .35 * rk(fund7),
        "pos20+fund7+pos60": .35 * rk(pos20) + .35 * rk(fund7) + .3 * rk(pos60),
    }.items():
        yearly(s, fwd, label)


if __name__ == "__main__":
    main()
