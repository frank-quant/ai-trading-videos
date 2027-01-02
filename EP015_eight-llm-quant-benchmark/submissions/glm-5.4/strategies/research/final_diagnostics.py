# -*- coding: utf-8 -*-
"""最终策略诊断：分年度已实现夏普、分年度多空盈亏、MTM PnL 对等权市场的回归（beta/alpha）。只读开发数据。
用法: python -I final_diagnostics.py <data_dev_dir> <backtest.zip>"""
import json, sys, zipfile
import numpy as np, pandas as pd
DD, ZP = sys.argv[1], sys.argv[2]
PAIRS = "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE".split()
z = zipfile.ZipFile(ZP); name = [n for n in z.namelist() if n.endswith(".json") and "config" not in n and "meta" not in n][0]
t = pd.DataFrame(list(json.loads(z.read(name))["strategy"].values())[0]["trades"]); t = t[~t["is_open"].astype(bool)].copy()
t["close_date"] = pd.to_datetime(t["close_date"], utc=True); t["open_date"] = pd.to_datetime(t["open_date"], utc=True); t["yr"] = t["close_date"].dt.year
# 逐日 MTM（复用 mtm_from_trades 的逻辑：这里直接 import 执行太重，改为按平仓日近似 + 用 MTM 脚本的输出单列）
close = pd.DataFrame({p: pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1d-futures.feather").set_index("date")["close"] for p in PAIRS})
mkt = close.pct_change().mean(axis=1)
print("=== 分年度（按平仓日归集，含手续费与资金费）===")
for y, g in t.groupby("yr"):
    day = g.groupby(g["close_date"].dt.floor("D"))["profit_abs"].sum() / 10000
    idx = pd.date_range(day.index.min(), day.index.max(), freq="D", tz="UTC"); d = day.reindex(idx, fill_value=0.0)
    L = g[~g["is_short"].astype(bool)]; S = g[g["is_short"].astype(bool)]
    print(f"{y}: 已实现夏普={d.mean()/d.std()*np.sqrt(365):5.2f}  笔数={len(g):4d}(多{len(L)}/空{len(S)})  多盈亏={L.profit_abs.sum():8.1f}  空盈亏={S.profit_abs.sum():8.1f}  "
          f"空单资金费={S.funding_fees.sum():7.1f}  多单资金费={L.funding_fees.sum():7.1f}  平均持仓={g.trade_duration.mean():.1f}天")
print(f"全样本: 多{len(t[~t.is_short.astype(bool)])} 空{len(t[t.is_short.astype(bool)])}  多盈亏={t[~t.is_short.astype(bool)].profit_abs.sum():.1f} 空盈亏={t[t.is_short.astype(bool)].profit_abs.sum():.1f} "
      f"资金费合计={t.funding_fees.sum():.1f}  平均持仓={t.trade_duration.mean():.1f}天 中位={t.trade_duration.median():.0f}天")
# 净敞口：逐日多头数-空头数
idx = pd.date_range(t.open_date.min().normalize(), t.close_date.max().normalize(), freq="D", tz="UTC")
net = pd.Series(0.0, index=idx); gross = pd.Series(0.0, index=idx)
for _, r in t.iterrows():
    d = idx[(idx >= r.open_date.normalize()) & (idx < r.close_date.normalize())]
    net.loc[d] += r.stake_amount * (-1 if r.is_short else 1); gross.loc[d] += r.stake_amount
# 用钱包余额近似权益：初始 + 累计已实现
cum = t.sort_values("close_date"); eq = pd.Series(10000.0, index=idx)
for d in idx:
    eq.loc[d] = 10000 + cum[cum.close_date < d].profit_abs.sum()
print(f"逐日净敞口/权益: 均值={((net/eq).mean()):+.3f}  标准差={(net/eq).std():.3f}  | 总敞口/权益: 均值={(gross/eq).mean():.3f} 最大={(gross/eq).max():.3f}")
