# -*- coding: utf-8 -*-
"""纯 OHLCV 复合因子（不依赖 funding 数据做信号）：残差动量 + 动量/ATR/低波/区间等。"""
import os
import sys
import time
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import factors as F
import common as C
import engine as E

pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)
SUBS = ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]


def clean(s):
    return s.replace([np.inf, -np.inf], np.nan)


def comp(parts):
    vals = [X.cs_rank(clean(p)) for p in parts]
    out = vals[0].copy()
    for v in vals[1:]:
        out = out.add(v, fill_value=0.0)
    return out / len(vals)


def build(tf, key):
    resid = clean(X.score_residual_mom(tf, 14, 60, 3, "BTC", False))
    momv20 = clean(X.score_mom_vol(tf, 20, 0, 20))
    mom14 = clean(X.score_mom(tf, 14, 3))
    mom20 = clean(X.score_mom(tf, 20, 3))
    momatr = clean(X.score_mom_atr(tf, 14, 3, 14))
    lowvol = clean(-X.score_vol(tf, 30))
    lowatr = clean(-X.score_atr(tf, 14))
    rng = clean(X.score_range_pos(tf, 20))
    tab = {
        "resid": resid,
        "momv20": momv20,
        "resid+momv20": comp([resid, momv20]),
        "resid+mom14": comp([resid, mom14]),
        "resid+mom20": comp([resid, mom20]),
        "resid+momatr": comp([resid, momatr]),
        "resid+lowvol": comp([resid, lowvol]),
        "resid+lowatr": comp([resid, lowatr]),
        "resid+momv20+lowvol": comp([resid, momv20, lowvol]),
        "resid+momv20+lowatr": comp([resid, momv20, lowatr]),
        "momv20+lowvol": comp([momv20, lowvol]),
        "resid+range": comp([resid, rng]),
    }
    return tab[key]


def add_scores(df):
    df["pos_year"] = sum((df[f"sh_{p}"] > 0).astype(int) for p in SUBS)
    df["min_tv"] = df[["tr_sh", "va_sh"]].min(axis=1)
    df["robust"] = df["min_tv"] + 0.1 * df["pos_year"]
    return df


def main():
    t0 = time.time()
    keys = ["resid", "momv20", "resid+momv20", "resid+mom14", "resid+mom20", "resid+momatr",
            "resid+lowvol", "resid+lowatr", "resid+momv20+lowvol", "resid+momv20+lowatr", "momv20+lowvol", "resid+range"]
    rows = []
    for tf in ["4h", "1d"]:
        for key in keys:
            sc = build(tf, key)
            rk = X.cs_rank(sc)
            for n in [3, 4, 5, 6]:
                tgt = X.target_weights(rk, n, n, 1.0, 0.5, "equal")
                for k in [3, 5, 7]:
                    w = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=2 % k))
                    res = X.evaluate(w, tf, funding_on=True, entry_lag=1)
                    row = X.flatten(res, f"{tf}_{key}_n{n}_d{k}")
                    row.update({"tf": tf, "factor": key, "n": n, "k": k})
                    rows.append(row)
        print(tf, "common done", round(time.time() - t0, 1), flush=True)
    df = add_scores(pd.DataFrame(rows))
    df.to_csv(os.path.join(LAB, "s12_pure_grid.csv"), index=False)
    cols = ["name", "tr_sh", "va_sh", "loss", "to", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1",
            "sh_2024H2", "sh_2025H1", "pos_year"]
    print("--- top 25 robust pure-OHLCV ---")
    print(df.sort_values("robust", ascending=False).head(25)[cols].round(2).to_string(index=False))
    print("--- best per factor ---")
    print(df.sort_values("robust", ascending=False).drop_duplicates(["tf", "factor"])[
        ["tf", "factor", "n", "k", "tr_sh", "va_sh", "to", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1",
         "sh_2024H2", "sh_2025H1", "pos_year"]].round(2).to_string(index=False))

    # engine 复核 top 8 per tf by robust
    print("\n=== engine 2ph 复核（top 4 per tf by robust, 全部相位） ===", flush=True)
    fbt, fet = X.funding("4h"), X.funding_exact("4h")
    fb1, fe1 = X.funding("1d"), X.funding_exact("1d")
    erows = []
    for tf in ["4h", "1d"]:
        sub = df[df["tf"] == tf].sort_values("robust", ascending=False).drop_duplicates(["factor"]).head(6)
        oo = X.ohlcv(tf)
        for _, srow in sub.iterrows():
            key, n, k = srow["factor"], int(srow["n"]), int(srow["k"])
            rk = X.cs_rank(build(tf, key))
            for p in range(k):
                for two in [False, True]:
                    reb = X.schedule_mask(rk.index, tf, k, phase=p)
                    sim = E.run_xs(rk, oo["open"], oo["close"], n, n, interval_minutes=1440 * k,
                                   two_phase=two, target_gross=0.9,
                                   fund_bar=fbt if tf == "4h" else fb1, fund_exact=fet if tf == "4h" else fe1, reb=reb)
                    r = E.eval_ft(sim)
                    erows.append({"tf": tf, "factor": key, "n": n, "k": k, "phase": p, "two_phase": int(two),
                                  "ep_tr": r["train"].get("ep004_sharpe", np.nan), "ep_va": r["valid"].get("ep004_sharpe", np.nan),
                                  "eq_tr": r["train"]["sharpe"], "eq_va": r["valid"]["sharpe"],
                                  "ar_va": r["valid"]["ann_return"], "mdd_va": r["valid"]["max_drawdown"],
                                  "to": r["valid"].get("turnover_per_year", np.nan), "loss": r["loss"]})
            print(tf, key, n, k, "done", round(time.time() - t0, 0), flush=True)
    edf = pd.DataFrame(erows)
    edf.to_csv(os.path.join(LAB, "s12_pure_engine.csv"), index=False)
    g = edf.groupby(["tf", "factor", "n", "k", "two_phase"]).agg(
        ep_tr=("ep_tr", "median"), ep_va=("ep_va", "median"), ep_tr_min=("ep_tr", "min"), ep_va_min=("ep_va", "min"),
        ep_va_max=("ep_va", "max"), eq_tr=("eq_tr", "median"), eq_va=("eq_va", "median"),
        ar_va=("ar_va", "median"), mdd_va=("mdd_va", "median"), to=("to", "median")).reset_index()
    g.to_csv(os.path.join(LAB, "s12_pure_engine_summary.csv"), index=False)
    print("=== pure engine summary (2ph) ===")
    print(g[g.two_phase == 1].sort_values("ep_va", ascending=False).round(2).to_string(index=False))
    print("=== pure engine summary (1ph) ===")
    print(g[g.two_phase == 0].sort_values("ep_va", ascending=False).round(2).to_string(index=False))
    print("elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
