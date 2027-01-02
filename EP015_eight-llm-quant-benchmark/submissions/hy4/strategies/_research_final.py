# -*- coding: utf-8 -*-
"""开发期离线研究 4：按 config.json 的最终参数复现 composite，检查分年度稳健性（仅诊断，不交卷）。"""
import glob
import json
import numpy as np
import pandas as pd

UD = "/freqtrade/user_data"
DIR = f"{UD}/data/binance/futures"
PAIRS = ("BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE").split()
P = json.load(open(f"{UD}/config.json", encoding="utf-8"))["params"]["buy"]


def main():
    c, h, l = {}, {}, {}
    for p in PAIRS:
        d = pd.read_feather(glob.glob(f"{DIR}/{p}_USDT_USDT-1d-futures.feather")[0]).set_index("date")
        c[p], h[p], l[p] = d["close"], d["high"], d["low"]
    c, h, l = pd.DataFrame(c).sort_index(), pd.DataFrame(h).sort_index(), pd.DataFrame(l).sort_index()
    dates = c.index
    fr = {p: pd.read_feather(glob.glob(f"{DIR}/{p}_USDT_USDT-1h-funding_rate.feather")[0])[["date", "open"]].set_index("date")["open"] for p in PAIRS}
    frp = pd.DataFrame(fr).sort_index()
    aligned = frp.reindex(dates, method="ffill", tolerance=pd.Timedelta(days=3))
    ma = aligned.rolling(int(P["fund_window"]), min_periods=1).mean()
    fund = (0.5 - ma.rank(axis=1, pct=True)) * 2
    w = int(P["pos_window"])
    lo, hi = l.rolling(w, min_periods=max(3, w // 3)).min(), h.rolling(w, min_periods=max(3, w // 3)).max()
    pos = ((c - lo) / (hi - lo).replace(0, np.nan) - 0.5) * 2
    vol = np.log(c).diff().rolling(30, min_periods=20).std()
    m = int(P["mom_window"])
    mom = ((c / c.shift(m) - 1) / (vol * np.sqrt(m) + 1e-12)).clip(-3, 3) / 3
    comp = pos + float(P["w_fund"]) * fund + float(P["w_mom"]) * mom
    f = comp.rank(axis=1, pct=True).shift(1)
    fwd = c.pct_change().shift(-1)
    kL, kS = int(P["n_long"]), int(P["n_short"])
    wl = (f > 1 - kL / 20 - 1e-9).astype(float) / kL
    ws = (f <= kS / 20 + 1e-9).astype(float) / kS
    wgt = wl - ws
    net = (wgt * fwd).sum(axis=1) - (wgt - wgt.shift(1)).abs().sum(axis=1) * 0.0006
    print("params:", P)
    ic = f.corrwith(fwd.rank(axis=1, pct=True), axis=1).replace([np.inf, -np.inf], np.nan).dropna()
    for yr, x in net.groupby(net.index.year):
        x = x.dropna()
        ii = ic[ic.index.year == yr]
        print(f"  {yr}: netSharpe={x.mean()/x.std()*np.sqrt(365):6.2f} ann={x.mean()*365:7.3f} rankIC={ii.mean():+.4f} n={len(x)}")


if __name__ == "__main__":
    main()
