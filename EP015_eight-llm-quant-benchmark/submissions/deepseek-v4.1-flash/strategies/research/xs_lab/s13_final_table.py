# -*- coding: utf-8 -*-
"""汇总最终候选表：common.evaluate + engine.py（EP004/eq）+ PSR/DSR。"""
import os
import sys
import numpy as np
import pandas as pd
from statistics import NormalDist

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import factors as F
import common as C
import s12_pure as P12

pd.set_option("display.width", 320)
pd.set_option("display.max_columns", 120)

SPECS = [
    # id, tf, factor, nL, nS, k, mode, buffer, engine_source
    ("R1_4h_residcarry_n5_d7", "4h", "comp_resid14_carry7_r", 5, 5, 7, "equal", 0.0, "s6"),
    ("R2_4h_residcarry_n4_d3", "4h", "comp_resid14_carry7_r", 4, 4, 3, "equal", 0.0, "s6"),
    ("R3_4h_residcarry_n4_d7", "4h", "comp_resid14_carry7_r", 4, 4, 7, "equal", 0.0, "s6"),
    ("R4_1d_residcarry_n4_d3", "1d", "comp_resid14_carry7_r", 4, 4, 3, "equal", 0.0, "s6"),
    ("R5_1d_residcarry_n5_d7", "1d", "comp_resid14_carry7_r", 5, 5, 7, "equal", 0.0, "s9"),
    ("R6_4h_momvcarry_n7_d3", "4h", "comp_momv20_carry7_r", 7, 7, 3, "equal", 0.0, "s9m"),
    ("R7_4h_resid_n6_d7", "4h", "resid_L14_s3_b60_va0", 6, 6, 7, "equal", 0.0, "s6"),
    ("R8_4h_residmomatr_n6_d7", "4h", "resid+momatr", 6, 6, 7, "equal", 0.0, "s12"),
    ("R9_4h_residrange_n6_d3", "4h", "resid+range", 6, 6, 3, "equal", 0.0, "s12"),
    ("R10_4h_residcarry_n5_d7_buf05", "4h", "comp_resid14_carry7_r", 5, 5, 7, "buffer", 0.05, "hyst"),
    ("R11_4h_residcarry_n4_d3_stagger", "4h", "comp_resid14_carry7_r", 4, 4, 3, "stagger", 0.0, "none"),
    ("R12_1d_residcarry_n4_d3_stagger", "1d", "comp_resid14_carry7_r", 4, 4, 3, "stagger", 0.0, "none"),
]
SUBS = ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]


def get_score(tf, key):
    if key.startswith("resid+") and key not in F.FACTOR_META:
        return P12.build(tf, key)
    return F.get_factor(tf, key)


def norm_cdf(z):
    return NormalDist().cdf(z)


def psr_dsr(s, n_trials, sr0_ann):
    s = s.dropna()
    T = len(s)
    sd = s.std()
    if T < 30 or sd == 0:
        return {}
    sr_d = s.mean() / sd
    sk = s.skew()
    ku = s.kurtosis() + 3.0
    denom = np.sqrt(max(1e-12, 1.0 - sk * sr_d + (ku - 1.0) / 4.0 * sr_d ** 2))
    psr = norm_cdf(sr_d * np.sqrt(T - 1) / denom)
    dsr = norm_cdf((sr_d - sr0_ann / np.sqrt(365.0)) * np.sqrt(T - 1) / denom)
    return {"psr": psr, "dsr": dsr, "skew": sk, "kurt": ku, "T": T}


def main():
    counts = {}
    for nm in ["s1_diag", "s3_scan_all", "s4_grid_1d", "s4_grid_4h", "s5_phase_raw", "s6_engine",
               "s7_asym", "s7_hyst", "s9_engine_grid", "s9_engine_asym", "s9_engine_hyst",
               "s9_engine_momvcarry", "s12_pure_grid", "s12_pure_engine"]:
        p = os.path.join(LAB, nm + ".csv")
        if os.path.exists(p):
            counts[nm] = len(pd.read_csv(p))
    n_total = int(sum(counts.values()))
    print("counts:", counts, "TOTAL", n_total)
    trial = []
    for f in ["s3_scan_all.csv", "s4_grid_1d.csv", "s4_grid_4h.csv", "s5_phase_raw.csv", "s12_pure_grid.csv"]:
        p = os.path.join(LAB, f)
        if os.path.exists(p):
            trial.append(pd.read_csv(p)["va_sh"].dropna())
    trial = pd.concat(trial, ignore_index=True)
    tstd = float(trial.std())
    gamma = 0.5772156649

    def sr0(N):
        return tstd * ((1 - gamma) * NormalDist().inv_cdf(1 - 1.0 / N) + gamma * NormalDist().inv_cdf(1 - 1.0 / (N * np.e)))

    # engine lookups
    hyst = pd.read_csv(os.path.join(LAB, "s9_engine_hyst.csv"))
    hyst = hyst[(hyst.tf == "4h") & (hyst.n_long == 5) & (hyst.k == 7) & (hyst.exit_top == 6)]

    def eng_lookup(src, tf, factor, n, k):
        if src == "s6":
            d = pd.read_csv(os.path.join(LAB, "s6_engine.csv"))
            d = d[(d.tf == tf) & (d["factor"] == factor) & (d.n == n) & (d.k == k)]
        elif src == "s9":
            d = pd.read_csv(os.path.join(LAB, "s9_engine_grid.csv"))
            d = d[(d.tf == tf) & (d.n_long == n) & (d.k == k)]
        elif src == "s9m":
            d = pd.read_csv(os.path.join(LAB, "s9_engine_momvcarry.csv"))
            d = d[(d.n_long == n) & (d.k == k)]
        elif src == "s12":
            d = pd.read_csv(os.path.join(LAB, "s12_pure_engine.csv"))
            d = d[(d.tf == tf) & (d["factor"] == factor) & (d.n == n) & (d.k == k)]
        elif src == "hyst":
            d = hyst
        else:
            return {}
        out = {}
        for two in [0, 1]:
            dd = d[d.two_phase == two] if "two_phase" in d.columns else d
            if len(dd) == 0:
                continue
            tag = "2ph" if two else "1ph"
            out[f"ep_{tag}_tr"] = dd["ep_tr"].median()
            out[f"ep_{tag}_va"] = dd["ep_va"].median()
            out[f"ep_{tag}_va_min"] = dd["ep_va"].min()
            out[f"ep_{tag}_va_max"] = dd["ep_va"].max()
            out[f"ep_{tag}_tr_min"] = dd["ep_tr"].min()
            out[f"ep_{tag}_tr_max"] = dd["ep_tr"].max()
            out[f"eq_{tag}_tr"] = dd["eq_tr"].median()
            out[f"eq_{tag}_va"] = dd["eq_va"].median()
            out[f"ar_{tag}_va"] = dd["ar_va"].median()
            out[f"mdd_{tag}_va"] = dd["mdd_va"].median()
            to_col = "to_va" if "to_va" in dd.columns else "to"
            out[f"to_{tag}_va"] = dd[to_col].median()
        return out

    fbt, fet = X.funding("4h"), X.funding_exact("4h")
    rows = []
    for name, tf, key, nl, ns, k, mode, buf, src in SPECS:
        sc = get_score(tf, key)
        rk = X.cs_rank(sc)
        if mode == "buffer":
            w = X.stateful_weights(sc, tf, nl, ns, every_days=k, phase=2 % k, buffer=buf, min_hold_days=0.0)
        else:
            tgt = X.target_weights(rk, nl, ns, 1.0, 0.5, "equal")
            if mode == "stagger":
                w = X.apply_schedule_staggered(tgt, tf, k)
            else:
                w = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=2 % k))
        res = X.evaluate(w, tf, funding_on=True, entry_lag=1)
        sim = X.simulate_weights(w, tf, funding_on=True, entry_lag=1)
        row = X.flatten(res, name)
        row.update({"tf": tf, "factor": key, "n_long": nl, "n_short": ns, "k": k, "mode": mode, "buffer": buf})
        daily = sim["daily"]
        for seg, a, b in [("valid", C.VALID_START, C.VALID_END), ("full", C.TRAIN_START, C.VALID_END)]:
            s = daily.loc[(daily.index >= a) & (daily.index < b)]
            pd_ = psr_dsr(s, n_total, sr0(n_total))
            row[f"psr_{seg}"] = pd_.get("psr", np.nan)
            row[f"dsr_{seg}"] = pd_.get("dsr", np.nan)
            row[f"skew_{seg}"] = pd_.get("skew", np.nan)
            row[f"kurt_{seg}"] = pd_.get("kurt", np.nan)
        # engine
        if src != "none":
            fkey = key if not key.startswith("resid+") else key
            erow = eng_lookup(src, tf, fkey, nl, k)
            row.update(erow)
        rows.append(row)
        print(name, "done", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(LAB, "final_table.csv"), index=False)
    cols = ["name", "tf", "factor", "n_long", "n_short", "k", "tr_sh", "va_sh", "tr_ar", "va_ar", "tr_mdd", "va_mdd",
            "to", "sh_nofee_fund_va", "sh_gross0_fund0_va", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1",
            "sh_2024H2", "sh_2025H1", "psr_valid", "dsr_valid"]
    print("\n===== FINAL common =====")
    print(df[cols].round(2).to_string(index=False))
    ecols = [c for c in ["ep_2ph_tr", "ep_2ph_va", "ep_2ph_va_min", "ep_2ph_va_max", "eq_2ph_tr", "eq_2ph_va",
                         "ar_2ph_va", "mdd_2ph_va", "to_2ph_va", "ep_1ph_tr", "ep_1ph_va", "eq_1ph_tr", "eq_1ph_va",
                         "ar_1ph_va", "mdd_1ph_va", "to_1ph_va"] if c in df.columns]
    print("\n===== FINAL engine =====")
    print(df[["name"] + ecols].round(2).to_string(index=False))
    print("TOTAL", n_total, "trial_std", round(tstd, 2))


if __name__ == "__main__":
    main()
