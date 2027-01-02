# -*- coding: utf-8 -*-
"""开发期离线研究 2：按因子分位数看前瞻收益，检验单调性/极端性，并粗测组合成本后夏普。"""
import glob
import numpy as np
import pandas as pd

DIR = "/freqtrade/user_data/data/binance/futures"
PAIRS = ("BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE").split()


def load():
    return {p: pd.read_feather(glob.glob(f"{DIR}/{p}_USDT_USDT-1d-futures.feather")[0]).set_index("date")
            for p in PAIRS}


def panel(d, col="close"):
    return pd.DataFrame({p: v[col] for p, v in d.items()}).sort_index()


def evaluate(fac, fwd, dates, name, k=5, cost=0.0006):
    """top-k / bottom-k 等权多空，按日计算换手成本（单边 6bp，仓位权重 1/k）。"""
    f = fac.rank(axis=1, pct=True).shift(1)
    w = (f > 1 - k / 20 - 1e-9).astype(float) - (f <= k / 20 + 1e-9).astype(float)
    w = w / max(k, 1)
    gross = (w * fwd).sum(axis=1)
    turn = (w - w.shift(1)).abs().sum(axis=1)      # 单边换手（权重计）
    net = gross - turn * cost
    te = pd.Timestamp("2024-07-01", tz="UTC")
    out = []
    for seg, mask in (("train", dates < te), ("valid", dates >= te)):
        x = net[mask].dropna()
        g = gross[mask].dropna()
        sh = x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else 0
        cst = (gross - net)[mask].mean() * 365
        out.append(f"{name:16s} {seg:5s} netSharpe={sh:6.2f} grossSharpe={(g.mean()/g.std()*np.sqrt(365)):6.2f} annNet={x.mean()*365:7.3f} annCost={cst:7.3f} dailyTurn={turn[mask].mean():.3f}")
    print("\n".join(out))


def main():
    d = load()
    c, h, l, v = panel(d), panel(d, "high"), panel(d, "low"), panel(d, "volume")
    dates = c.index
    lr = np.log(c).diff()
    vol = lr.rolling(30, min_periods=20).std()
    fwd = c.pct_change().shift(-1)
    te = pd.Timestamp("2024-07-01", tz="UTC")

    fac = {}
    fac["pos20"] = (c - l.rolling(20, min_periods=10).min()) / (h.rolling(20, min_periods=10).max() - l.rolling(20, min_periods=10).min()).replace(0, np.nan)
    fac["pos60"] = (c - l.rolling(60, min_periods=30).min()) / (h.rolling(60, min_periods=30).max() - l.rolling(60, min_periods=30).min()).replace(0, np.nan)
    fac["mom14"] = (c / c.shift(14) - 1).div(vol * np.sqrt(14))
    fac["mom30"] = (c / c.shift(30) - 1).div(vol * np.sqrt(30))
    fac["rev3"] = -(c / c.shift(3) - 1).div(vol * np.sqrt(3))
    fac["lowvol"] = -vol
    fac["volz"] = -(np.log(v.rolling(30, min_periods=20).mean())).sub(
        np.log(v.rolling(30, min_periods=20).mean()).mean(axis=1), axis=0)
    fr = {}
    for p in PAIRS:
        x = pd.read_feather(glob.glob(f"{DIR}/{p}_USDT_USDT-1h-funding_rate.feather")[0])[["date", "open"]].set_index("date")["open"]
        fr[p] = x
    frd = pd.DataFrame(fr).sort_index().reindex(dates, method="ffill", tolerance=pd.Timedelta(days=2))
    fac["fund3"] = -frd.rolling(3, min_periods=1).mean()
    fac["fund7"] = -frd.rolling(7, min_periods=1).mean()

    print("=== 因子分5档后的次日均收益（年化，train / valid）===")
    for name, f in fac.items():
        q = f.rank(axis=1, pct=True).shift(1)
        line = [f"{name:9s}"]
        for seg, mask in (("T", dates < te), ("V", dates >= te)):
            buckets = []
            for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.001)):
                m = ((q > lo) & (q <= hi)).loc[mask]
                buckets.append(float(np.nansum((fwd.loc[mask] * m).to_numpy()) / max(m.to_numpy().sum(), 1) * 365))
            line.append(seg + ":" + " ".join(f"{x:+.2f}" for x in buckets))
        print("  ".join(line))

    print("\n=== 单因子 top5/bottom5 净成本夏普 ===")
    for name, f in fac.items():
        evaluate(f, fwd, dates, name)

    print("\n=== 简单等权复合 ===")
    def rk(x): return x.rank(axis=1, pct=True)
    combos = {
        "pos+fund": .5 * rk(fac["pos20"]) + .5 * rk(fac["fund3"]),
        "pos+mom": .5 * rk(fac["pos20"]) + .5 * rk(fac["mom14"]),
        "pos+fund+mom": .4 * rk(fac["pos20"]) + .3 * rk(fac["fund3"]) + .3 * rk(fac["mom14"]),
        "all4": .35 * rk(fac["pos20"]) + .25 * rk(fac["fund3"]) + .25 * rk(fac["mom14"]) + .15 * rk(fac["lowvol"]),
        "pos60+fund7": .5 * rk(fac["pos60"]) + .5 * rk(fac["fund7"]),
    }
    for name, f in combos.items():
        evaluate(f, fwd, dates, name)


if __name__ == "__main__":
    main()
