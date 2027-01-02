# -*- coding: utf-8 -*-
"""因子研究（仅开发数据，只读）：日频横截面 IC 与简单多空分组模拟。

用法: python -I factor_ic.py <data_dev_dir>
输出: 各候选因子在全样本/训练/验证段的 Rank IC 均值、IR，以及按年的稳定性；
     等权 top-n/bottom-n 多空组合（日度再平衡、含 0.06% 单边成本）的粗略夏普。
"""
import sys
import numpy as np
import pandas as pd

DD = sys.argv[1]
PAIRS = "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE".split()
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")
FEE = 0.0006


def load_panel(field):
    cols = {}
    for p in PAIRS:
        d = pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1d-futures.feather")
        cols[p] = d.set_index("date")[field]
    return pd.DataFrame(cols)


close = load_panel("close")
high = load_panel("high")
low = load_panel("low")
volume = load_panel("volume")
open_ = load_panel("open")
ret = close.pct_change()
logret = np.log(close).diff()

# funding: 8h 数据 -> 日频（按自然日求和 = 当日总资金费率）
fund = {}
for p in PAIRS:
    f = pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1h-funding_rate.feather")
    f["date"] = pd.to_datetime(f["date"], utc=True).dt.floor("D")
    fund[p] = f.groupby("date")["open"].sum()
fund = pd.DataFrame(fund).reindex(close.index).fillna(0.0)

# ---- 候选因子（全部只用 t 及以前数据）----
F = {}
for n in (7, 14, 21, 30, 60, 90):
    F[f"mom{n}"] = close / close.shift(n) - 1
for n in (7, 14, 21, 30):
    F[f"momsk{n}"] = close.shift(1) / close.shift(1 + n) - 1
for n in (1, 2, 3, 5):
    F[f"rev{n}"] = close / close.shift(n) - 1
for n in (7, 14, 30, 60):
    F[f"vol{n}"] = logret.rolling(n).std()
for n in (7, 14, 30):
    F[f"range{n}"] = ((high - low) / close).rolling(n).mean()
for n in (1, 3, 7, 14, 30):
    F[f"fund{n}"] = fund.rolling(n).mean() if n > 1 else fund
F["fundcum30"] = fund.rolling(30).sum()
for n in (7, 30):
    F[f"volshock{n}"] = np.log(volume / volume.rolling(n).mean())
F["dvol30"] = np.log((close * volume).rolling(30).mean())
F["maxret5"] = ret.rolling(5).max()
F["amihud30"] = (ret.abs() / (close * volume)).rolling(30).mean()
# 52 周高点距离
F["hi250"] = close / high.rolling(250).max()
# 布林位置
ma30 = close.rolling(30).mean()
F["bpos30"] = (close - ma30) / logret.rolling(30).std() / close
# 价格相对 BTC 的动量（残差动量近似）
F["relmom30"] = F["mom30"].sub(F["mom30"]["BTC"], axis=0)

fwd1 = close.shift(-1) / close - 1
fwd7 = close.shift(-7) / close - 1


def ic_stats(fac, fwd):
    common = fac.index.intersection(fwd.index)
    ic = pd.DataFrame(index=common, columns=["ic"], dtype=float)
    for dt in common:
        a, b = fac.loc[dt], fwd.loc[dt]
        m = a.notna() & b.notna()
        if m.sum() >= 10:
            ic.loc[dt, "ic"] = a[m].rank().corr(b[m].rank())
    ic = ic.dropna()
    tr = ic[ic.index < TRAIN_END]["ic"]
    va = ic[ic.index >= TRAIN_END]["ic"]
    yearly = ic["ic"].groupby(ic.index.year).mean()
    return (ic["ic"].mean(), ic["ic"].mean() / ic["ic"].std(), tr.mean(), tr.mean() / tr.std(),
            va.mean(), va.mean() / va.std() if va.std() > 0 else np.nan, yearly)


rows = []
for name, fac in F.items():
    for hz, fwd in (("1d", fwd1), ("7d", fwd7)):
        m, ir, tm, tir, vm, vir, yearly = ic_stats(fac, fwd)
        rows.append({"factor": name, "hz": hz, "IC_all": m, "IR_all": ir, "IC_tr": tm, "IR_tr": tir,
                     "IC_va": vm, "IR_va": vir,
                     **{str(y): round(v, 3) for y, v in yearly.items()}})
out = pd.DataFrame(rows)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 30)
print("=== Rank IC 统计（因子 t vs 收益 t→t+h）===")
print(out.sort_values("IR_all", key=lambda s: -s.abs()).round(3).to_string(index=False))

# ---- 简单多空组合模拟：等权 top-n 多 / bottom-n 空，日度再平衡，成本=换手*FEE ----


def ls_sharpe(fac, n=5, start=None, end=None, sign=1, hold=1):
    rank = fac.rank(axis=1, pct=True)
    w = pd.DataFrame(0.0, index=fac.index, columns=fac.columns)
    w[rank >= 1 - (n - 1e-9) / 20] = 1.0
    w[rank <= (n - 1e-9) / 20] = -1.0
    w = w * sign
    w = w.div(w.abs().sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    # 持有 hold 天：每 hold 天调仓一次
    if hold > 1:
        w = w.iloc[::hold].reindex(w.index).ffill()
    w_lag = w.shift(1).fillna(0.0)             # t 日权重决定 t+1 日收益
    pnl = (w_lag * fwd1.shift(-1).shift(1).fillna(0.0)).sum(axis=1)  # fwd1 at t-1 = r_t
    pnl = (w_lag * ret).sum(axis=1)
    turn = w_lag.diff().abs().sum(axis=1).fillna(0.0)
    cost = turn * FEE
    net = pnl - cost
    seg = net[(net.index >= (start or net.index[0])) & (net.index < (end or net.index[-1] + pd.Timedelta(days=1)))]
    sd = seg.std()
    shp = seg.mean() / sd * np.sqrt(365) if sd > 0 else np.nan
    return shp, seg.mean() * 365, turn.mean() * 365, seg


print("\n=== 等权多空组合（n=5, 日度再平衡, 含成本）夏普：全样本/训练/验证 ===")
rows = []
for name, fac in F.items():
    for hz in (1, 3, 5):
        s_all, r_all, t_all, _ = ls_sharpe(fac, 5, hold=hz)
        s_tr, _, _, _ = ls_sharpe(fac, 5, end=TRAIN_END, hold=hz)
        s_va, _, _, _ = ls_sharpe(fac, 5, start=TRAIN_END, hold=hz)
        rows.append({"factor": name, "hold": hz, "sharpe_all": s_all, "ret_all": r_all, "turn_yr": t_all,
                     "sharpe_tr": s_tr, "sharpe_va": s_va})
res = pd.DataFrame(rows)
print(res.round(3).to_string(index=False))
