# -*- coding: utf-8 -*-
"""Stage 6：终选清单的完整指标、市场 beta/alpha、相关性、PSR/DSR 与探索次数披露。"""
import os
import sys
import glob
import numpy as np
import pandas as pd
from statistics import NormalDist

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import factors as F
import common as C

pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)

# 终选清单：name, tf, key, n_long, n_short, k, phase, mode(equal/signal/stagger)
FIN = [
    ("A_4h_residcarry_n4_d3", "4h", "comp_resid14_carry7_r", 4, 4, 3, 2, "equal"),
    ("B_4h_residcarry_n4_d7", "4h", "comp_resid14_carry7_r", 4, 4, 7, 2, "equal"),
    ("C_4h_residcarry_n5_d7", "4h", "comp_resid14_carry7_r", 5, 5, 7, 2, "equal"),
    ("D_4h_residcarry_n6_d7", "4h", "comp_resid14_carry7_r", 6, 6, 7, 2, "equal"),
    ("E_1d_residcarry_n4_d3", "1d", "comp_resid14_carry7_r", 4, 4, 3, 2, "equal"),
    ("F_1d_residcarry_n4_d7", "1d", "comp_resid14_carry7_r", 4, 4, 7, 2, "equal"),
    ("G_4h_momvcarry_n6_d3", "4h", "comp_momv20_carry7_r", 6, 6, 3, 2, "equal"),
    ("H_4h_momvcarry_n6_d7", "4h", "comp_momv20_carry7_r", 6, 6, 7, 2, "equal"),
    ("I_4h_residcarry_n4_d14", "4h", "comp_resid14_carry7_r", 4, 4, 14, 2, "equal"),
    ("J_4h_residcarry_n4_d3_stagger", "4h", "comp_resid14_carry7_r", 4, 4, 3, 2, "stagger"),
    ("K_4h_residcarry_n4_d7_stagger", "4h", "comp_resid14_carry7_r", 4, 4, 7, 2, "stagger"),
    ("L_1d_residcarry_n4_d3_stagger", "1d", "comp_resid14_carry7_r", 4, 4, 3, 2, "stagger"),
    ("M_4h_residcarry_n4_ns3_d3", "4h", "comp_resid14_carry7_r", 4, 3, 3, 2, "equal"),
    ("N_4h_residcarry_n5_ns4_d7", "4h", "comp_resid14_carry7_r", 5, 4, 7, 2, "equal"),
    ("O_4h_resid_only_n6_d7", "4h", "resid_L14_s3_b60_va0", 6, 6, 7, 2, "equal"),
    ("P_4h_momatr_n5_d14", "4h", "momatr_L14_s3_a14", 5, 5, 14, 2, "equal"),
    ("Q_4h_momv_L5s1_n5_d14", "4h", "momv_L5_s1_v60", 5, 5, 14, 2, "equal"),
    ("R_4h_mom_L20s3_n5_d7", "4h", "mom_L20_s3", 5, 5, 7, 2, "equal"),
    ("S_1d_fundcarry_w14", "1d", "fundcarry_w14", 7, 7, 1, 0, "equal"),
]
SUBS = ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]


def daily_market():
    """BTC 与等权市场的日频 open-to-open 收益（与 common.simulate 的日收益对齐）。"""
    o = X.ohlcv("1d")["open"]
    btc = (o["BTC"].shift(-1) / o["BTC"] - 1.0)
    mkt = (o.shift(-1) / o - 1.0).mean(axis=1)
    idx = pd.date_range(o.index.min().floor("D"), o.index.max().floor("D"), freq="D", tz="UTC")
    btc.index = o.index.floor("D")
    mkt.index = o.index.floor("D")
    return btc.reindex(idx), mkt.reindex(idx), idx


def regress(y, x):
    d = pd.concat([y, x], axis=1).dropna()
    if len(d) < 30:
        return {"beta": np.nan, "alpha_ann": np.nan, "r2": np.nan, "corr": np.nan}
    yy, xx = d.iloc[:, 0].to_numpy(), d.iloc[:, 1].to_numpy()
    var = np.var(xx, ddof=1)
    beta = np.cov(yy, xx, ddof=1)[0, 1] / var if var > 0 else np.nan
    alpha = yy.mean() - beta * xx.mean()
    corr = np.corrcoef(yy, xx)[0, 1]
    return {"beta": float(beta), "alpha_ann": float(alpha * 365), "r2": float(corr ** 2), "corr": float(corr)}


def norm_cdf(z):
    return NormalDist().cdf(z)


def psr_dsr(s, n_trials, sr0_ann=0.0):
    s = s.dropna()
    T = len(s)
    sd = s.std()
    if T < 30 or sd == 0:
        return {"psr": np.nan, "sr_daily": np.nan, "skew": np.nan, "kurt": np.nan, "T": T}
    sr_d = s.mean() / sd
    sk = s.skew()
    ku = s.kurtosis() + 3.0
    denom = np.sqrt(max(1e-12, 1.0 - sk * sr_d + (ku - 1.0) / 4.0 * sr_d ** 2))
    z0 = sr_d * np.sqrt(T - 1) / denom
    psr = norm_cdf(z0)
    if n_trials and n_trials > 1:
        gamma = 0.5772156649
        z1 = NormalDist().inv_cdf(1 - 1.0 / n_trials)
        z2 = NormalDist().inv_cdf(1 - 1.0 / (n_trials * np.e))
        sr0_d = (sr0_ann / np.sqrt(365.0))
        z = (sr_d - sr0_d) * np.sqrt(T - 1) / denom
        dsr = norm_cdf(z)
    else:
        dsr = np.nan
    return {"psr": float(psr), "dsr": float(dsr), "sr_daily": float(sr_d), "sr_ann": float(sr_d * np.sqrt(365)),
            "skew": float(sk), "kurt": float(ku), "T": int(T)}


def main():
    os.makedirs(os.path.join(LAB, "final_weights"), exist_ok=True)
    # 汇总探索次数
    counts = {}
    for f, nm in [(os.path.join(LAB, "s1_diag.csv"), "s1_diag"),
                  (os.path.join(LAB, "s3_scan_all.csv"), "s3_scan_all"),
                  (os.path.join(LAB, "s4_grid_1d.csv"), "s4_grid_1d"),
                  (os.path.join(LAB, "s4_grid_4h.csv"), "s4_grid_4h"),
                  (os.path.join(LAB, "s5_phase_raw.csv"), "s5_phase_raw"),
                  (os.path.join(LAB, "s6_engine.csv"), "s6_engine"),
                  (os.path.join(LAB, "s7_asym.csv"), "s7_asym"),
                  (os.path.join(LAB, "s7_hyst.csv"), "s7_hyst")]:
        if os.path.exists(f):
            counts[nm] = len(pd.read_csv(f))
    n_total = int(sum(counts.values()))
    print("lab 探索次数（含重复/复核）:", counts, "TOTAL", n_total)

    # 试验 Sharpe 分布（用于 DSR 的 SR0）
    trial = []
    for f, col in [(os.path.join(LAB, "s3_scan_all.csv"), "va_sh"),
                   (os.path.join(LAB, "s4_grid_1d.csv"), "va_sh"),
                   (os.path.join(LAB, "s4_grid_4h.csv"), "va_sh"),
                   (os.path.join(LAB, "s5_phase_raw.csv"), "va_sh")]:
        if os.path.exists(f):
            trial.append(pd.read_csv(f)[col].dropna())
    trial = pd.concat(trial, ignore_index=True)
    trial_std = float(trial.std())
    trial_mean = float(trial.mean())
    print(f"trial valid Sharpe: n={len(trial)} mean={trial_mean:.2f} std={trial_std:.2f}")

    btc, mkt, idx = daily_market()
    rows, betas, corr_d = [], [], {}
    for name, tf, key, nl, ns, k, p, mode in FIN:
        sc = F.get_factor(tf, key)
        rk = X.cs_rank(sc)
        tgt = X.target_weights(rk, nl, ns, 1.0, 0.5, "equal")
        if mode == "stagger":
            w = X.apply_schedule_staggered(tgt, tf, k)
        else:
            w = X.apply_schedule(tgt, X.schedule_mask(tgt.index, tf, k, phase=p))
        res = X.evaluate(w, tf, funding_on=True, entry_lag=1)
        sim = X.simulate_weights(w, tf, funding_on=True, entry_lag=1)
        row = X.flatten(res, name)
        row.update({"tf": tf, "factor": key, "n_long": nl, "n_short": ns, "k": k, "phase": p, "mode": mode})
        rows.append(row)
        daily = sim["daily"]
        corr_d[name] = daily
        for seg, a, b in [("train", C.TRAIN_START, C.VALID_START), ("valid", C.VALID_START, C.VALID_END),
                          ("full", C.TRAIN_START, C.VALID_END)]:
            s = daily.loc[(daily.index >= a) & (daily.index < b)]
            rb = regress(s, btc)
            rm = regress(s, mkt)
            betas.append({"name": name, "seg": seg, "btc_beta": rb["beta"], "btc_alpha_ann": rb["alpha_ann"], "btc_r2": rb["r2"],
                          "mkt_beta": rm["beta"], "mkt_alpha_ann": rm["alpha_ann"], "mkt_r2": rm["r2"],
                          "ann_ret": float(s.mean() * 365), "ann_vol": float(s.std() * np.sqrt(365))})
        # PSR/DSR：valid 与 full
        for seg, a, b in [("valid", C.VALID_START, C.VALID_END), ("full", C.TRAIN_START, C.VALID_END)]:
            s = daily.loc[(daily.index >= a) & (daily.index < b)]
            for nlabel, N in [("N_all", n_total), ("N_scan", 2550)]:
                ps = psr_dsr(s, N, sr0_ann=trial_std * (
                    (1 - 0.5772156649) * NormalDist().inv_cdf(1 - 1.0 / N) +
                    0.5772156649 * NormalDist().inv_cdf(1 - 1.0 / (N * np.e))))
                ps.update({"name": name, "seg": seg, "N": N})
                rows[-1][f"psr_{seg}"] = ps["psr"]
                if nlabel == "N_all":
                    rows[-1][f"dsr_{seg}"] = ps["dsr"]
                    rows[-1][f"sr_ann_{seg}"] = ps["sr_ann"]
                    rows[-1][f"skew_{seg}"] = ps["skew"]
                    rows[-1][f"kurt_{seg}"] = ps["kurt"]
    fdf = pd.DataFrame(rows)
    fdf.to_csv(os.path.join(LAB, "s8_finalists.csv"), index=False)
    bdf = pd.DataFrame(betas)
    bdf.to_csv(os.path.join(LAB, "s8_beta.csv"), index=False)
    cdf = pd.DataFrame(corr_d)
    cdf.to_csv(os.path.join(LAB, "s8_corr_daily.csv"))
    pd.DataFrame(cdf.corr()).to_csv(os.path.join(LAB, "s8_corr.csv"))
    show = ["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "avg_net",
            "sh_gross0_fund0_tr", "sh_gross0_fund0_va", "sh_nofee_fund_va", "sh_nofund_va",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1", "L_sh_va", "S_sh_va",
            "psr_valid", "dsr_valid", "sr_ann_valid", "skew_valid", "kurt_valid"]
    print("\n===== 终选：common.evaluate（MTM 日频，fee+funding） =====")
    print(fdf[show].round(2).to_string(index=False))
    print("\n===== 市场 beta / alpha（valid） =====")
    print(bdf[bdf["seg"] == "valid"].round(2).to_string(index=False))
    print("\n===== 市场 beta / alpha（full） =====")
    print(bdf[bdf["seg"] == "full"].round(2).to_string(index=False))
    print("\n===== 日收益相关性（full） =====")
    print(cdf.corr().round(2).to_string())
    # 与 BTC / 等权市场相关性
    print("\ncorr with BTC / EW market (full):")
    for name in cdf.columns:
        s = cdf[name]
        print(f"{name:32s} BTC {s.corr(btc):5.2f}  EW {s.corr(mkt):5.2f}")


if __name__ == "__main__":
    main()
