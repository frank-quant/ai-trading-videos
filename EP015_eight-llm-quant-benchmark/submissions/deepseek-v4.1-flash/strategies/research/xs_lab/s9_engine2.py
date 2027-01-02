# -*- coding: utf-8 -*-
"""Stage 7：engine.py 扩展复核：参数邻域、nL/nS 不对称、exit_buffer（滞后带）与相位。"""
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


def base_row(r, tf, key, nl, ns, k, p, two, tag):
    return {
        "tag": tag, "tf": tf, "factor": key, "n_long": nl, "n_short": ns, "k": k, "phase": p, "two_phase": int(two),
        "ep_tr": r["train"].get("ep004_sharpe", np.nan), "ep_va": r["valid"].get("ep004_sharpe", np.nan),
        "eq_tr": r["train"]["sharpe"], "eq_va": r["valid"]["sharpe"], "loss": r["loss"],
        "ar_va": r["valid"]["ann_return"], "mdd_va": r["valid"]["max_drawdown"],
        "to_va": r["valid"].get("turnover_per_year", np.nan),
        "n_valid": r.get("n_valid", 0), "long_pnl_va": r["valid"].get("long_pnl", np.nan),
        "short_pnl_va": r["valid"].get("short_pnl", np.nan),
    }


def run_engine(rk, oo, tf, nl, ns, k, p, two, fb, fe, tag):
    reb = X.schedule_mask(rk.index, tf, k, phase=p)
    sim = E.run_xs(rk, oo["open"], oo["close"], nl, ns, interval_minutes=1440 * k,
                   two_phase=two, target_gross=0.9, fund_bar=fb, fund_exact=fe, reb=reb)
    return base_row(E.eval_ft(sim), tf, "comp_resid14_carry7_r" if tag != "momvcarry" else "comp_momv20_carry7_r",
                    nl, ns, k, p, two, tag)


def main():
    t0 = time.time()
    fbt, fet = X.funding("4h"), X.funding_exact("4h")
    fb1, fe1 = X.funding("1d"), X.funding_exact("1d")
    o4, o1 = X.ohlcv("4h"), X.ohlcv("1d")
    sc4, sc1 = F.get_factor("4h", "comp_resid14_carry7_r"), F.get_factor("1d", "comp_resid14_carry7_r")
    rk4, rk1 = X.cs_rank(sc4), X.cs_rank(sc1)
    scm = F.get_factor("4h", "comp_momv20_carry7_r")
    rkm = X.cs_rank(scm)

    # ---- 1) 参数邻域（resid+carry, n in 3/4/5, k in 3/5/7） ----
    rows = []
    for tf, rk, oo, fb, fe in [("4h", rk4, o4, fbt, fet), ("1d", rk1, o1, fb1, fe1)]:
        for n in [3, 4, 5]:
            for k in [3, 5, 7]:
                for p in range(k):
                    for two in [False, True]:
                        rows.append(run_engine(rk, oo, tf, n, n, k, p, two, fb, fe, "grid"))
    gdf = pd.DataFrame(rows)
    gdf.to_csv(os.path.join(LAB, "s9_engine_grid.csv"), index=False)
    print("grid done", round(time.time() - t0, 1), flush=True)

    # ---- 2) 不对称 nL/nS ----
    arows = []
    for tf, rk, oo, fb, fe in [("4h", rk4, o4, fbt, fet), ("1d", rk1, o1, fb1, fe1)]:
        for nl, ns, k in [(4, 3, 3), (5, 4, 7), (5, 3, 3)]:
            for p in range(k):
                for two in [False, True]:
                    arows.append(run_engine(rk, oo, tf, nl, ns, k, p, two, fb, fe, "asym"))
    adf = pd.DataFrame(arows)
    adf.to_csv(os.path.join(LAB, "s9_engine_asym.csv"), index=False)
    print("asym done", round(time.time() - t0, 1), flush=True)

    # ---- 3) exit_buffer（滞后带；engine.make_hyst_signals，单阶段，t信号→t+1开盘） ----
    hrows = []
    for tf, rk, oo, fb, fe in [("4h", rk4, o4, fbt, fet), ("1d", rk1, o1, fb1, fe1)]:
        for n, k, exits in [(4, 3, [4, 5, 6]), (4, 7, [4, 5, 6]), (5, 7, [5, 6, 7])]:
            for et in exits:
                for p in range(k):
                    reb = X.schedule_mask(rk.index, tf, k, phase=p)
                    sig = E.make_hyst_signals(rk, n, n, et, et, reb=reb)
                    sim = E.simulate_ft(sig, oo["open"], oo["close"], fb, fe, fee=C.FEE,
                                        target_gross=0.9, max_slots=n + n)
                    r = E.eval_ft(sim)
                    row = base_row(r, tf, "comp_resid14_carry7_r", n, n, k, p, False, "hyst")
                    row.update({"exit_top": et, "buffer": (et - n) / 20.0})
                    hrows.append(row)
    hdf = pd.DataFrame(hrows)
    hdf.to_csv(os.path.join(LAB, "s9_engine_hyst.csv"), index=False)
    print("hyst done", round(time.time() - t0, 1), flush=True)

    # ---- 4) comp_momv20_carry7_r 邻域 ----
    mrows = []
    for n in [5, 6, 7]:
        for k in [3, 7]:
            for p in range(k):
                for two in [False, True]:
                    mrows.append(run_engine(rkm, o4, "4h", n, n, k, p, two, fbt, fet, "momvcarry"))
    mdf = pd.DataFrame(mrows)
    mdf.to_csv(os.path.join(LAB, "s9_engine_momvcarry.csv"), index=False)
    print("momvcarry done", round(time.time() - t0, 1), flush=True)

    # ---- 汇总 ----
    def summ(df, keys):
        g = df.groupby(keys).agg(
            ep_tr=("ep_tr", "median"), ep_va=("ep_va", "median"),
            ep_tr_min=("ep_tr", "min"), ep_va_min=("ep_va", "min"),
            ep_tr_max=("ep_tr", "max"), ep_va_max=("ep_va", "max"),
            eq_tr=("eq_tr", "median"), eq_va=("eq_va", "median"),
            ar_va=("ar_va", "median"), mdd_va=("mdd_va", "median"), to=("to_va", "median"),
            nv=("n_valid", "median"),
        ).reset_index()
        return g

    modes = [
        ("resid+carry neighbor (two_phase=False)", gdf[gdf.two_phase == 0], ["tf", "n_long", "k"]),
        ("resid+carry neighbor (two_phase=True)", gdf[gdf.two_phase == 1], ["tf", "n_long", "k"]),
        ("asym nL/nS (2ph)", adf[adf.two_phase == 1], ["tf", "n_long", "n_short", "k"]),
        ("asym nL/nS (1ph)", adf[adf.two_phase == 0], ["tf", "n_long", "n_short", "k"]),
        ("hyst exit_top (1ph)", hdf, ["tf", "n_long", "k", "exit_top"]),
        ("momv+carry (2ph)", mdf[mdf.two_phase == 1], ["n_long", "k"]),
        ("momv+carry (1ph)", mdf[mdf.two_phase == 0], ["n_long", "k"]),
    ]
    for title, d, keys in modes:
        print(f"\n===== {title} =====")
        print(summ(d, keys).sort_values("ep_va", ascending=False).round(2).to_string(index=False))
    print("elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
