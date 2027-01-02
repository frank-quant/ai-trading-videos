# -*- coding: utf-8 -*-
"""因子研究第二轮（仅开发数据，只读）：含资金费现金流的多空模拟、因子组合、
滞后带换手控制、持仓数 n、市场 beta 回归。

用法: python -I factor_combo.py <data_dev_dir>
"""
import sys
import numpy as np
import pandas as pd

DD = sys.argv[1]
PAIRS = "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE".split()
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")
FEE = 0.0006


def load_panel(field, tf="1d"):
    cols = {}
    for p in PAIRS:
        d = pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-{tf}-futures.feather")
        cols[p] = d.set_index("date")[field]
    return pd.DataFrame(cols)


close, high, low, volume, open_ = (load_panel(f) for f in ("close", "high", "low", "volume", "open"))
logret = np.log(close).diff()
ret_cc = close.pct_change()
fund = {}
for p in PAIRS:
    f = pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1h-funding_rate.feather")
    f["date"] = pd.to_datetime(f["date"], utc=True).dt.floor("D")
    fund[p] = f.groupby("date")["open"].sum()
fund = pd.DataFrame(fund).reindex(close.index).fillna(0.0)

# 开仓在 t+1 开盘（信号 t 收盘后）→ 用 open[t+1]/open[t+2] 的收益；为简化：
# 持仓矩阵 w[t] 表示“t 收盘决定、t+1 开盘建立”的仓位，对应收益 r_oo[t+1]
r_oo = open_.shift(-1) / open_ - 1        # r_oo[t] = open[t]→open[t+1]
fund_d = fund.shift(-1)                   # 同期资金费（近似）


def zs(df):
    m = df.mean(axis=1)
    s = df.std(axis=1).replace(0, np.nan)
    z = df.sub(m, axis=0).div(s, axis=0)
    return z.fillna(0.0)


F = {}
F["hi250"] = close / high.rolling(250).max()
ma30 = close.rolling(30).mean()
F["bpos30"] = (close - ma30) / (logret.rolling(30).std() * close)
ma60 = close.rolling(60).mean()
F["bpos60"] = (close - ma60) / (logret.rolling(60).std() * close)
F["range30"] = ((high - low) / close).rolling(30).mean()
F["vol30"] = logret.rolling(30).std()
F["vol60"] = logret.rolling(60).std()
F["fund7"] = fund.rolling(7).mean()
F["fund30"] = fund.rolling(30).mean()
F["maxret5"] = ret_cc.rolling(5).max()
F["mom60"] = close / close.shift(60) - 1
F["mom90"] = close / close.shift(90) - 1
F["momsk30"] = close.shift(5) / close.shift(35) - 1
# 趋势质量的另一个度量：60 日收益 / 60 日波动（风险调整动量）
F["sharpe60"] = (close / close.shift(60) - 1) / (logret.rolling(60).std() * np.sqrt(60))

SIGN = {"hi250": 1, "bpos30": 1, "bpos60": 1, "range30": -1, "vol30": -1, "vol60": -1, "fund7": -1,
        "fund30": -1, "maxret5": -1, "mom60": 1, "mom90": 1, "momsk30": 1, "sharpe60": 1}


def simulate(score, n=5, buf=0.1, hold=0, start=None, end=None, vol_scale=False):
    """score 越大越看多。滞后带：进入需 rank>=1-n/20，退出需 rank<1-n/20-buf。"""
    rank = score.rank(axis=1, pct=True)
    long_in, long_out = 1 - n / 20 + 1e-9, 1 - n / 20 - buf
    short_in, short_out = n / 20 - 1e-9, n / 20 + buf
    W = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    held = pd.DataFrame(0, index=score.index, columns=score.columns)
    cur = np.zeros(len(PAIRS))
    age = np.zeros(len(PAIRS))
    valid = score.notna().all(axis=1).to_numpy()
    for t in range(1, len(score)):
        r = rank.iloc[t].to_numpy()
        if not np.isfinite(r).all():
            W.iloc[t] = 0.0
            cur[:] = 0
            age[:] = 0
            continue
        for i in range(len(PAIRS)):
            can_exit = age[i] >= hold
            if cur[i] > 0:
                if can_exit and r[i] < long_out:
                    cur[i] = 0
            elif cur[i] < 0:
                if can_exit and r[i] > short_out:
                    cur[i] = 0
            if cur[i] == 0 and r[i] >= long_in:
                cur[i] = 1
            elif cur[i] == 0 and r[i] <= short_in:
                cur[i] = -1
            age[i] = age[i] + 1 if cur[i] != 0 else 0
        W.iloc[t] = cur
    # 权重：t 日决定 → t+1 日持有；每个仓位等权 1/(2n)（多空各 n 个，总名义=1）
    wl = W.replace(0, np.nan)
    if vol_scale:
        iv = 1.0 / logret.rolling(30).std()
        iv = iv.div(iv.mean(axis=1), axis=0).clip(0.5, 2.0)
        wl = wl * iv
    wl = wl.fillna(0.0)
    nl = (wl > 0).sum(axis=1).replace(0, np.nan)
    ns = (wl < 0).sum(axis=1).replace(0, np.nan)
    w = wl.copy()
    w[w > 0] = (wl[wl > 0]).div(nl, axis=0)[wl > 0] * 0.5
    w[w < 0] = (wl[wl < 0]).div(ns, axis=0)[wl < 0] * 0.5
    w = w.fillna(0.0)
    w = w.shift(1).fillna(0.0)                 # t-1 收盘决定，t 开盘建立
    gross = w.abs().sum(axis=1)
    pos = w.reindex(r_oo.index).fillna(0.0)
    pnl = (pos * r_oo).sum(axis=1) + (-(pos * fund_d).sum(axis=1))
    turn = pos.diff().abs().sum(axis=1).fillna(0.0)
    # 换手按名义计：初始建仓也算
    cost = turn * FEE
    net = pnl - cost
    mkt = r_oo.mean(axis=1)
    sel = (net.index >= (start or net.index[0])) & (net.index < (end or net.index[-1] + pd.Timedelta(days=1)))
    seg, mk, g = net[sel], mkt[sel], gross[sel]
    sd = seg.std()
    shp = seg.mean() / sd * np.sqrt(365) if sd > 0 else np.nan
    b = np.polyfit(mk.fillna(0), seg, 1)
    resid = seg - b[0] * mk.fillna(0)
    return {"sharpe": shp, "ret": seg.mean() * 365, "beta": b[0], "alpha": resid.mean() * 365,
            "turn": turn[sel].mean() * 365, "gross": g.mean(), "seg": seg}


def report(name, score, **kw):
    a = simulate(score, **kw)
    tr = simulate(score, end=TRAIN_END, **kw)
    va = simulate(score, start=TRAIN_END, **kw)
    yrs = {y: v.mean() / v.std() * np.sqrt(365) for y, v in a["seg"].groupby(a["seg"].index.year)}
    print(f"{name:34s} S_all={a['sharpe']:6.2f} S_tr={tr['sharpe']:6.2f} S_va={va['sharpe']:6.2f} "
          f"ret={a['ret']:6.3f} beta={a['beta']:6.3f} alpha={a['alpha']:6.3f} turn={a['turn']:5.1f} "
          f"yr=" + " ".join(f"{v:5.2f}" for v in yrs.values()))


pd.set_option("display.width", 250)
print("=== 单因子（n=5, buf=0.1, 含资金费）===")
for k, f in F.items():
    report(k, zs(f) * SIGN[k])

print("\n=== 组合因子（等权 z 之和）===")
combos = {
    "hi250": ["hi250"],
    "hi250+vol30": ["hi250", "vol30"],
    "hi250+bpos30": ["hi250", "bpos30"],
    "hi250+vol30+fund7": ["hi250", "vol30", "fund7"],
    "hi250+bpos30+vol30": ["hi250", "bpos30", "vol30"],
    "hi250+bpos30+fund7": ["hi250", "bpos30", "fund7"],
    "hi250+bpos30+vol30+fund7": ["hi250", "bpos30", "vol30", "fund7"],
    "hi250+bpos30+vol30+maxret5": ["hi250", "bpos30", "vol30", "maxret5"],
    "hi250+vol30+maxret5+fund7": ["hi250", "vol30", "maxret5", "fund7"],
    "bpos30+vol30": ["bpos30", "vol30"],
    "bpos60+vol30": ["bpos60", "vol30"],
    "hi250+sharpe60": ["hi250", "sharpe60"],
    "hi250+sharpe60+vol30": ["hi250", "sharpe60", "vol30"],
    "hi250+sharpe60+fund7": ["hi250", "sharpe60", "fund7"],
    "hi250+sharpe60+vol30+fund7": ["hi250", "sharpe60", "vol30", "fund7"],
    "hi250+momsk30": ["hi250", "momsk30"],
    "hi250+momsk30+vol30": ["hi250", "momsk30", "vol30"],
}
for name, ks in combos.items():
    sc = sum(zs(F[k]) * SIGN[k] for k in ks) / len(ks)
    report(name, sc, n=5, buf=0.1)

print("\n=== 参数敏感性：hi250+bpos30+vol30+fund7 ===")
sc = sum(zs(F[k]) * SIGN[k] for k in ("hi250", "bpos30", "vol30", "fund7")) / 4
for n in (3, 4, 5, 6, 7):
    for buf in (0.0, 0.1, 0.2, 0.3):
        report(f"n={n} buf={buf}", sc, n=n, buf=buf)
print("-- hold / vol_scale --")
for hold in (0, 2, 4):
    report(f"hold={hold}", sc, n=5, buf=0.1, hold=hold)
report("vol_scale", sc, n=5, buf=0.1, vol_scale=True)
