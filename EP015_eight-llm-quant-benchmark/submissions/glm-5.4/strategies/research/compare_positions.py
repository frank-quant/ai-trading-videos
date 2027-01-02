# -*- coding: utf-8 -*-
"""对比研究模拟与 Freqtrade 实际持仓的异同：分年度夏普、每日持仓数、多空数。只读开发数据。
用法: python -I compare_positions.py <data_dev_dir> <backtest.zip>"""
import json, sys, zipfile
import numpy as np, pandas as pd
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")
DD, ZP = sys.argv[1], sys.argv[2]
CAP=10000.0; START=pd.Timestamp("2021-01-01",tz="UTC"); TRAIN_END=pd.Timestamp("2024-07-01",tz="UTC"); VALID_END=pd.Timestamp("2025-06-30",tz="UTC")
PAIRS = "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE".split()
def lp(f):
    return pd.DataFrame({p: pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1d-futures.feather").set_index("date")[f] for p in PAIRS})
close, high, open_ = lp("close"), lp("high"), lp("open"); logret=np.log(close).diff()
fund = pd.DataFrame({p: pd.read_feather(f"{DD}/binance/futures/{p}_USDT_USDT-1h-funding_rate.feather").assign(date=lambda d: pd.to_datetime(d["date"],utc=True).dt.floor("D")).groupby("date")["open"].mean() for p in PAIRS}).reindex(close.index)
def zs(df): return df.sub(df.mean(axis=1),axis=0).div(df.std(axis=1).replace(0,np.nan),axis=0).fillna(0)
score = (zs(close/high.rolling(250,min_periods=60).max()) + zs((close-close.rolling(30).mean())/(logret.rolling(30).std()*close)) - zs(fund.rolling(7,min_periods=1).mean()))/3
rank = score.rank(axis=1, pct=True)
def sim_pos(rank, n=5, buf=0.15, strict=True):
    li = 1-(n-1)/20 if strict else 1-n/20+1e-9   # strict: 恰好前 n
    lo, si, so = li-buf, n/20+1e-9, n/20+buf
    W=np.zeros(rank.shape); cur=np.zeros(20); rv=rank.to_numpy()
    for t in range(1,len(rank)):
        if not np.isfinite(rv[t]).all(): cur[:]=0; W[t]=0; continue
        r=rv[t]
        for i in range(20):
            if cur[i]>0 and r[i]<lo: cur[i]=0
            elif cur[i]<0 and r[i]>so: cur[i]=0
            if cur[i]==0 and r[i]>li: cur[i]=1
            elif cur[i]==0 and r[i]<=si: cur[i]=-1
        W[t]=cur
    return pd.DataFrame(W,index=rank.index,columns=rank.columns)
simW = sim_pos(rank).shift(1).fillna(0)
# Freqtrade 持仓
z=zipfile.ZipFile(ZP); name=[n for n in z.namelist() if n.endswith(".json") and "config" not in n and "meta" not in n][0]
tr=pd.DataFrame(list(json.loads(z.read(name))["strategy"].values())[0]["trades"]); tr=tr[~tr["is_open"].astype(bool)].copy()
tr["open_date"]=pd.to_datetime(tr["open_date"],utc=True); tr["close_date"]=pd.to_datetime(tr["close_date"],utc=True)
idx=pd.date_range(START, VALID_END-pd.Timedelta(days=1),freq="D",tz="UTC")
ftW=pd.DataFrame(0.0,index=idx,columns=PAIRS)
for _,t in tr.iterrows():
    d=idx[(idx>=t["open_date"].normalize())&(idx<t["close_date"].normalize())]
    ftW.loc[d,t["pair"].split("/")[0]] = -1 if t["is_short"] else 1
common = idx[(idx>=pd.Timestamp("2021-03-02",tz="UTC"))]
s, f = simW.loc[common], ftW.loc[common]
agree = (s.to_numpy()==f.to_numpy()).mean()
print(f"逐日逐币持仓一致比例: {agree:.3f}")
print(f"模拟持仓数: 多{s[s>0].sum().sum()/len(s):.2f} 空{s[s<0].sum().sum()/len(s):.2f}   Freqtrade: 多{f[f>0].sum().sum()/len(f):.2f} 空{f[f<0].sum().sum()/len(f):.2f}")
# 分年度夏普（模拟，含成本）
r_oo=open_.shift(-1)/open_-1; fund_d=fund.shift(-1)
def leg_normalize(W):
    out=pd.DataFrame(0.0,index=W.index,columns=W.columns); m=W>0; out[m]=(W[m].div((W>0).sum(axis=1).replace(0,np.nan),axis=0)*0.5)[m]
    m=W<0; out[m]=(W[m].div((W<0).sum(axis=1).replace(0,np.nan),axis=0)*0.5)[m]; return out
sw=leg_normalize(simW)
pnl=(sw*r_oo).sum(axis=1)-(sw*fund_d).sum(axis=1)-sw.diff().abs().sum(axis=1).fillna(0)*0.0006
for y in (2021,2022,2023,2024,2025):
    a=pnl[pnl.index.year==y]; b=s[s.index.year==y]; c=f[f.index.year==y]
    print(f"{y}: 模拟夏普={a.mean()/a.std()*np.sqrt(365):5.2f}  一致比例={(b.to_numpy()==c.to_numpy()).mean():.3f}")
# 多空腿分别的年化收益（模拟）
for nm,m in (("多腿",sw>0),("空腿",sw<0)):
    leg=(sw*r_oo).where(m,0).sum(axis=1).mean()*365
    print(f"模拟 {nm} 年化收益={leg:.3f}")
# Freqtrade 分腿
tr["yr"]=tr["close_date"].dt.year
print(tr.groupby(["yr","is_short"]).agg(n=("profit_abs","size"), pnl=("profit_abs","sum"), fund=("funding_fees","sum"), stake=("stake_amount","mean")).round(0).to_string())
