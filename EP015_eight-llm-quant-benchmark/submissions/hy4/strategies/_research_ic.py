# -*- coding: utf-8 -*-
"""开发期离线因子研究（只用考场挂载的 TRAIN/VALID 行情，不参与交卷）。
计算横截面候选因子的 rank-IC / 简化多空组合表现，用于确定策略家族与参数范围。
"""
import glob
import numpy as np
import pandas as pd

DIR = "/freqtrade/user_data/data/binance/futures"
PAIRS = ("BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE").split()
TF = "1d"


def load(tf=TF):
    out = {}
    for p in PAIRS:
        f = glob.glob(f"{DIR}/{p}_USDT_USDT-{tf}-futures.feather")[0]
        d = pd.read_feather(f).set_index("date")
        out[p] = d
    return out


def panel(d, col="close"):
    return pd.DataFrame({p: v[col] for p, v in d.items()}).sort_index()


def zs(x):
    return x.sub(x.mean(axis=1), axis=0).div(x.std(axis=1).replace(0, np.nan), axis=0)


def rank(x):
    return x.rank(axis=1, pct=True)


def main():
    d = load()
    c = panel(d)
    v = panel(d, "volume")
    h = panel(d, "high")
    l = panel(d, "low")
    r = c.pct_change()
    lr = np.log(c).diff()
    vol = lr.rolling(30, min_periods=20).std()
    dates = c.index
    train_end = pd.Timestamp("2024-07-01", tz="UTC")

    fwd = r.shift(-1)                     # t+1 的 close-to-close 收益（近似持有1天）
    fwd5 = c.shift(-5) / c - 1

    factors = {}
    for n in (3, 7, 14, 30, 60, 90):
        factors[f"mom{n}"] = (c / c.shift(n) - 1).div(vol * np.sqrt(n))
        factors[f"rawmom{n}"] = c / c.shift(n) - 1
    for s in (1, 2, 3, 5):
        factors[f"rev{s}"] = -(c / c.shift(s) - 1).div(vol * np.sqrt(s))
    factors["lowvol"] = -vol
    factors["volz"] = -zs(np.log(v.rolling(30, min_periods=20).mean()))
    factors["pos20"] = (c - l.rolling(20, min_periods=10).min()) / (
        h.rolling(20, min_periods=10).max() - l.rolling(20, min_periods=10).min()).replace(0, np.nan)
    factors["ma20"] = c / c.rolling(20, min_periods=10).mean() - 1
    factors["illiq"] = -zs(np.log1p(v * c))
    # 资金费率：8h 采样，只向过去对齐（asof backward）
    fr = {}
    for p in PAIRS:
        f = glob.glob(f"{DIR}/{p}_USDT_USDT-1h-funding_rate.feather")[0]
        x = pd.read_feather(f)[["date", "open"]].set_index("date")["open"]
        fr[p] = x
    frp = pd.DataFrame(fr).sort_index()
    frd = frp.reindex(dates, method="ffill", tolerance=pd.Timedelta(days=2))
    for k in (1, 3, 7):
        factors[f"fund{k}"] = -frd.rolling(k, min_periods=1).mean()

    print("=== rank-IC against next-day return (mean / ICIR) ===")
    rows = []
    for name, fac in factors.items():
        f = rank(fac).shift(1)
        for label, y in (("d1", fwd), ("d5", fwd5)):
            for seg, mask in (("train", dates < train_end), ("valid", dates >= train_end)):
                x = f.loc[mask]
                yy = rank(y.loc[mask])
                ic = x.corrwith(yy, axis=1).replace([np.inf, -np.inf], np.nan).dropna()
                rows.append((name, label, seg, ic.mean(), ic.mean() / ic.std() if ic.std() > 0 else 0))
    res = pd.DataFrame(rows, columns=["factor", "horizon", "seg", "ic", "icir"])
    for seg in ("train", "valid"):
        print(f"--- {seg} d1 (sorted by ic) ---")
        print(res[(res.seg == seg) & (res.horizon == "d1")].drop(columns=["horizon", "seg"])
              .sort_values("ic", ascending=False).to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    print("=== 简化等权多空组合（top5/bottom5，日频调仓、忽略成本）年化夏普 ===")
    for name in ("mom14", "mom30", "mom60", "rev1", "rev3", "lowvol", "fund3", "pos20", "illiq"):
        f = rank(factors[name]).shift(1)
        w = (f >= 0.75).astype(float) - (f <= 0.25).astype(float)
        pnl = (w * fwd).sum(axis=1) / w.abs().sum(axis=1).replace(0, np.nan)
        for seg, mask in (("train", dates < train_end), ("valid", dates >= train_end)):
            x = pnl[mask].dropna()
            sh = x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else 0
            print(f"{name:10s} {seg:5s} sharpe={sh:6.2f} annret={x.mean()*365:7.3f} n={len(x)}")


if __name__ == "__main__":
    main()
