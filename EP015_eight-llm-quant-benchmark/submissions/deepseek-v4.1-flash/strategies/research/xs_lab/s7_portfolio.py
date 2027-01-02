# -*- coding: utf-8 -*-
"""Stage 5：组合构造（加权方案、多空不对称、nL/nS）、exit_buffer/min_hold 换手控制。"""
import os
import sys
import time
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import factors as F

pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)

KEY = "comp_resid14_carry7_r"
SUBS = ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]


def add_scores(df):
    df["pos_year"] = sum((df[f"sh_{p}"] > 0).astype(int) for p in SUBS)
    df["min_tv"] = df[["tr_sh", "va_sh"]].min(axis=1)
    df["robust"] = df["min_tv"] + 0.1 * df["pos_year"]
    return df


def main():
    t0 = time.time()
    # ---------- A. 校验 stateful(buffer=0,min_hold=0) 与静态调仓一致 ----------
    print("=== A. stateful vs static check ===")
    for tf, n, k in [("1d", 4, 3), ("4h", 4, 7), ("1d", 4, 1)]:
        sc = F.get_factor(tf, KEY)
        rk = X.cs_rank(sc)
        tgt = X.target_weights(rk, n, n, 1.0, 0.5, "equal")
        w_static = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=2 % k))
        w_h = X.stateful_weights(sc, tf, n, n, every_days=k, phase=2 % k, buffer=0.0, min_hold_days=0.0)
        rs = X.evaluate(w_static, tf)
        rh = X.evaluate(w_h, tf)
        print(f"{tf} n{n} d{k}: static tr/va {rs['train']['sharpe']:.3f}/{rs['valid']['sharpe']:.3f} "
              f"stateful {rh['train']['sharpe']:.3f}/{rh['valid']['sharpe']:.3f} "
              f"TO {rs['turnover_per_year']:.1f}/{rh['turnover_per_year']:.1f}")
        print("  max abs weight diff:", float((w_static - w_h).abs().max().max()))

    # ---------- B. 加权方案 / 多空不对称 ----------
    print("\n=== B. weighting / long-share / nL-nS ===", flush=True)
    rows = []
    bases = [("1d", 4, 3), ("1d", 4, 7), ("4h", 4, 3), ("4h", 4, 7), ("4h", 6, 7)]
    for tf, n, k in bases:
        sc = F.get_factor(tf, KEY)
        rk = X.cs_rank(sc)
        vol = X.score_vol(tf, 30)
        phase = 2 % k
        # 1) weighting schemes
        for wt, wscore in [("equal", None), ("rank", None), ("signal", sc), ("vol", vol)]:
            tgt = X.target_weights(rk, n, n, 1.0, 0.5, wt, score=wscore)
            w = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=phase))
            res = X.evaluate(w, tf)
            row = X.flatten(res, f"{tf}_{KEY}_n{n}_d{k}_{wt}")
            row.update({"tf": tf, "n": n, "k": k, "weighting": wt, "long_share": 0.5,
                        "n_long": n, "n_short": n, "ls_mode": "equal_side"})
            rows.append(row)
        # 2) long_share asymmetry (nL=nS=n)
        for ls in [0.4, 0.6, 0.7]:
            tgt = X.target_weights(rk, n, n, 1.0, ls, "equal")
            w = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=phase))
            res = X.evaluate(w, tf)
            row = X.flatten(res, f"{tf}_{KEY}_n{n}_d{k}_ls{ls}")
            row.update({"tf": tf, "n": n, "k": k, "weighting": "equal", "long_share": ls,
                        "n_long": n, "n_short": n, "ls_mode": "equal_side"})
            rows.append(row)
        # 3) nL != nS：equal_side(多空各50%) 与 per_slot(每仓等权)
        for nl, ns in [(4, 3), (5, 4), (6, 4), (5, 3), (6, 3), (4, 2)]:
            for mode, ls in [("equal_side", 0.5), ("per_slot", nl / (nl + ns))]:
                tgt = X.target_weights(rk, nl, ns, 1.0, ls, "equal")
                w = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=phase))
                res = X.evaluate(w, tf)
                row = X.flatten(res, f"{tf}_{KEY}_nl{nl}_ns{ns}_d{k}_{mode}")
                row.update({"tf": tf, "n": n, "k": k, "weighting": "equal", "long_share": ls,
                            "n_long": nl, "n_short": ns, "ls_mode": mode})
                rows.append(row)
        # 4) staggered (phase 平均) 等权基准
        tgt = X.target_weights(rk, n, n, 1.0, 0.5, "equal")
        wst = X.apply_schedule_staggered(tgt, tf, k)
        res = X.evaluate(wst, tf)
        row = X.flatten(res, f"{tf}_{KEY}_n{n}_d{k}_stagger")
        row.update({"tf": tf, "n": n, "k": k, "weighting": "equal", "long_share": 0.5,
                    "n_long": n, "n_short": n, "ls_mode": "stagger"})
        rows.append(row)
        print(f"{tf} n{n} d{k} done, t={time.time()-t0:.0f}s", flush=True)
    adf = add_scores(pd.DataFrame(rows))
    adf.to_csv(os.path.join(LAB, "s7_asym.csv"), index=False)
    cols = ["name", "tr_sh", "va_sh", "loss", "to", "avg_net", "sh_2021", "sh_2025H1", "L_sh_va", "S_sh_va", "pos_year"]
    print("--- weights equal baseline ---")
    print(adf[(adf["ls_mode"] == "equal_side") & (adf["weighting"] == "equal")][["name", "tr_sh", "va_sh", "to"]].round(2).to_string(index=False))
    print("--- weighting schemes ---")
    print(adf[adf["weighting"].isin(["rank", "signal", "vol"])][["name", "tr_sh", "va_sh", "to", "L_sh_va", "S_sh_va"]].round(2).to_string(index=False))
    print("--- top 15 by robust ---")
    print(adf.sort_values("robust", ascending=False).head(15)[cols].round(2).to_string(index=False))

    # ---------- C. exit_buffer / min_hold ----------
    print("\n=== C. exit_buffer / min_hold ===", flush=True)
    hrows = []
    for tf, n, k in [("1d", 4, 1), ("1d", 4, 3), ("1d", 4, 7), ("4h", 4, 1), ("4h", 4, 3), ("4h", 4, 7), ("4h", 6, 7)]:
        sc = F.get_factor(tf, KEY)
        for buf in [0.0, 0.05, 0.1, 0.15, 0.2]:
            for mh in [0, 3, 7, 14]:
                try:
                    w = X.stateful_weights(sc, tf, n, n, every_days=k, phase=2 % k,
                                           buffer=buf, min_hold_days=float(mh))
                    res = X.evaluate(w, tf)
                    row = X.flatten(res, f"{tf}_{KEY}_n{n}_d{k}_b{buf}_mh{mh}")
                    row.update({"tf": tf, "n": n, "k": k, "buffer": buf, "min_hold": mh})
                    hrows.append(row)
                except Exception as e:
                    print("ERROR", tf, n, k, buf, mh, e)
        print(f"hyst {tf} n{n} d{k} done, t={time.time()-t0:.0f}s", flush=True)
    hdf = add_scores(pd.DataFrame(hrows))
    hdf.to_csv(os.path.join(LAB, "s7_hyst.csv"), index=False)
    print("--- hyst top 25 by robust ---")
    print(hdf.sort_values("robust", ascending=False).head(25)[["name", "tr_sh", "va_sh", "loss", "to", "sh_2021", "sh_2022", "sh_2023",
          "sh_2024H1", "sh_2024H2", "sh_2025H1", "pos_year"]].round(2).to_string(index=False))
    print("--- hyst best per (tf,n,k) by robust ---")
    print(hdf.sort_values("robust", ascending=False).drop_duplicates(["tf", "n", "k"])[
        ["tf", "n", "k", "buffer", "min_hold", "tr_sh", "va_sh", "to", "pos_year"]].round(2).to_string(index=False))
    print("total elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
