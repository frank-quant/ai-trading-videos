# -*- coding: utf-8 -*-
"""候选参数集的邻域稳定性：统计与之仅差 0-2 个参数的试验的两段表现。
用法: python -I neighborhood.py <round1.json> <round2.json>"""
import json, sys, itertools
import numpy as np, pandas as pd
pd.set_option("display.width", 220)
dfs=[]
for i,f in enumerate(sys.argv[1:],1):
    d=json.load(open(f,encoding="utf-8"))
    dfs.append(pd.DataFrame([{**tr["params"],"train":tr["train_sharpe"],"valid":tr["valid_sharpe"],"round":i,"epoch":tr["epoch"]} for tr in d["trials"] if tr["valid_sharpe"] is not None]))
df=pd.concat(dfs,ignore_index=True)
P=["n_side","exit_buffer","min_hold","w_hi","w_bpos","w_fund","bpos_window","fund_window"]
df["pool"]=(3.5*df.train+df.valid)/4.5      # 按样本长度加权的两段平均
df["eqw"]=(df.train+df.valid)/2
df["min_tv"]=df[["train","valid"]].min(axis=1)
cands = {
 "A(round1#216)": dict(n_side=3,exit_buffer=0.09,min_hold=2,w_hi=2.0,w_bpos=0.5,w_fund=0.5,bpos_window=60,fund_window=7),
 "B(round2#180)": dict(n_side=3,exit_buffer=0.06,min_hold=3,w_hi=2.0,w_bpos=0.5,w_fund=0.5,bpos_window=60,fund_window=7),
 "C(round2#90)":  dict(n_side=3,exit_buffer=0.06,min_hold=0,w_hi=1.5,w_bpos=0.5,w_fund=0.5,bpos_window=30,fund_window=7),
 "D(round1#74)":  dict(n_side=3,exit_buffer=0.09,min_hold=3,w_hi=2.0,w_bpos=0.5,w_fund=0.5,bpos_window=30,fund_window=5),
 "E(round1#105)": dict(n_side=3,exit_buffer=0.17,min_hold=0,w_hi=0.5,w_bpos=1.0,w_fund=2.0,bpos_window=20,fund_window=5),
 "F(round2#56)":  dict(n_side=3,exit_buffer=0.09,min_hold=2,w_hi=1.5,w_bpos=0.5,w_fund=0.5,bpos_window=30,fund_window=7),
 "G(round2#68)":  dict(n_side=3,exit_buffer=0.13,min_hold=3,w_hi=1.5,w_bpos=1.0,w_fund=0.5,bpos_window=30,fund_window=7),
 "H(mid)":        dict(n_side=3,exit_buffer=0.08,min_hold=2,w_hi=1.5,w_bpos=0.5,w_fund=0.5,bpos_window=30,fund_window=7),
}
for name,c in cands.items():
    dist=np.zeros(len(df),dtype=int)
    for p in P: dist+=(df[p].to_numpy()!=c[p]).astype(int)
    exact=df[dist==0]
    for k in (0,1,2):
        s=df[dist<=k]
        print(f"{name:15s} 差<={k}个参数: n={len(s):3d}  train={s.train.mean():.3f}  valid={s.valid.mean():.3f}  pool={s.pool.mean():.3f}  eq={s.eqw.mean():.3f}  min_tv={s.min_tv.mean():.3f}")
    if len(exact): print(f"{'':15s}   精确匹配: {exact[['round','epoch','train','valid']].to_string(index=False)}")
    print()
