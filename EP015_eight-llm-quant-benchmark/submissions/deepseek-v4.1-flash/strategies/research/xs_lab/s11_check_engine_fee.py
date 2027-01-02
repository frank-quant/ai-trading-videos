# -*- coding: utf-8 -*-
"""核对 engine 的 stake/fees/funding 量级。"""
import os, sys
LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import numpy as np
import pandas as pd
import xslib as X
import factors as F
import engine as E

for tf, n, k, p in [("1d", 4, 3, 0), ("4h", 4, 3, 0)]:
    rk = X.cs_rank(F.get_factor(tf, "comp_resid14_carry7_r"))
    oo = X.ohlcv(tf)
    fb, fe = X.funding(tf), X.funding_exact(tf)
    reb = X.schedule_mask(rk.index, tf, k, phase=p)
    sim = E.run_xs(rk, oo["open"], oo["close"], n, n, interval_minutes=1440 * k,
                   two_phase=False, target_gross=0.9, fund_bar=fb, fund_exact=fe, reb=reb)
    tr = sim["trades"]
    va = tr[pd.to_datetime(tr["close_date"], utc=True) >= pd.Timestamp("2024-07-01", tz="UTC")]
    print(f"\n=== {tf} n{n} k{k} p{p}: trades total {len(tr)}, valid {len(va)}")
    print("stake describe:\n", tr["stake"].describe().round(1).to_string())
    print("valid stake median", round(va["stake"].median(), 1), "sum fees", round(va["fees"].sum(), 1),
          "sum funding", round(va["funding"].sum(), 1), "sum profit", round(va["profit_abs"].sum(), 1))
    print("valid trades head:\n", va[["pair", "side", "open_date", "close_date", "entry_price", "exit_price", "stake", "profit_abs", "fees", "funding"]].head(4).to_string(index=False))
    print("equity final", round(sim["final_equity"], 1), "avg daily eq", round(sim["equity_daily"].mean(), 1))
    # common funding over valid
    sc = F.get_factor(tf, "comp_resid14_carry7_r"); rk2 = X.cs_rank(sc)
    tgt = X.target_weights(rk2, n, n, 1.0, 0.5, "equal")
    w = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=p))
    r = X.evaluate(w, tf)
    print("common: fund_yr", round(r["fund_yr"] if "fund_yr" in r else r["fcost_per_year"], 3),
          "cost_yr", round(r["cost_per_year"], 3), "gross_yr", round(r["gross_per_year"], 3), "TO", round(r["turnover_per_year"], 1))
    # direct engine fund vs common funding series
    simc = X.simulate_weights(w, tf)
    m = (simc["daily"].index >= pd.Timestamp("2024-07-01", tz="UTC")) & (simc["daily"].index < pd.Timestamp("2025-06-30", tz="UTC"))
    print("common valid cumulative fund", round(float(simc["daily_fcost"][m].sum() * 10000), 1),
          "cost", round(float(simc["daily_cost"][m].sum() * 10000), 1),
          "gross", round(float(simc["daily_grossonly"][m].sum() * 10000), 1))
