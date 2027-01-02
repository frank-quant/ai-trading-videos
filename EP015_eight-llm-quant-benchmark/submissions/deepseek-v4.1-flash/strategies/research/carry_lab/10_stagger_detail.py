# -*- coding: utf-8 -*-
"""相位平滑（staggered）推荐的完整指标 + 与“日频目标权重 N 日移动平均”的等价性验证 + 权重导出。"""
import os
import sys
import time
import importlib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

R = importlib.import_module("08_robust")
F = R.F
WORK = L.WORK
TZ = "UTC"


def dt(s):
    return pd.Timestamp(s, tz=TZ)


def sh_seg(daily, a, b):
    s = daily.loc[(daily.index >= dt(a)) & (daily.index < dt(b))]
    return float(s.mean() / s.std() * np.sqrt(365.0)) if len(s) > 30 and s.std() > 0 else 0.0


def block_boot(daily, block=14, n=1500, seed=42):
    x = np.asarray(daily, dtype=float)
    T = len(x)
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(T / block))
    starts = rng.integers(0, T, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % T
    samp = x[idx.reshape(n, -1)][:, :T]
    sr = samp.mean(1) / samp.std(1, ddof=1) * np.sqrt(365.0)
    return float(sr.mean()), float(np.quantile(sr, 0.025)), float(np.quantile(sr, 0.975)), float((sr > 0).mean())


def leg_series(w, m, fund):
    held = w.shift(1).fillna(0.0)
    px = m.open
    ret = px.pct_change().shift(-1)
    ret = ret.where(px.notna().shift(-1) & px.notna())
    f = fund.reindex(index=held.index, columns=held.columns).fillna(0.0)
    cost = held.diff().fillna(0.0).abs().sum(axis=1) * C.FEE
    return {
        "long_px": (held.clip(lower=0) * ret).sum(axis=1).fillna(0).groupby(held.index.floor("D")).sum(),
        "short_px": (held.clip(upper=0) * ret).sum(axis=1).fillna(0).groupby(held.index.floor("D")).sum(),
        "fund_net": (-(held * f).sum(axis=1)).groupby(held.index.floor("D")).sum(),
        "cost": cost.groupby(held.index.floor("D")).sum(),
    }


def beta_alpha(daily, bench, a, b):
    d = pd.concat([daily.rename("s"), bench.rename("b")], axis=1).loc[a:b].dropna()
    beta = float(np.cov(d.b, d.s)[0, 1] / np.var(d.b, ddof=1))
    alpha = float((d.s.mean() - beta * d.b.mean()) * 365)
    resid = d.s - d.s.mean() - beta * (d.b - d.b.mean())
    return beta, alpha, float(1 - resid.var() / d.s.var())


# 推荐配置：base spec, 相位窗口, overlay
RECS = {
    "S1_blend_c3n8_a0.5_trendvol": (R.BASES["BL_c3n8_a0.5"], 14, ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))),
    "S2_blend_c3n6_a0.5_trendvol": (R.BASES["BL_c3n6_a0.5"], 14, ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))),
    "S3_tilt_k5_l0.75_r7_trendvol": (R.BASES["TILT_L14v_k5_l0.75_r7n5"], 7, ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))),
    "S4_tilt_k5_l1.5_r10_trendvol": (R.BASES["TILT_L14v_k5_l1.5_r10n5"], 10, ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))),
    "S5_tilt_k5_l1.5_r10_none": (R.BASES["TILT_L14v_k5_l1.5_r10n5"], 10, ("none", None)),
    "S6_carry_k3r7n6_none": (dict(type="carry", cfg=(3, 7, 6)), 7, ("none", None)),
    "S7_carry_k1r7n10_none": (dict(type="carry", cfg=(1, 7, 10)), 7, ("none", None)),
    "S8_blend_c3n8_a0.5_none": (R.BASES["BL_c3n8_a0.5"], 14, ("none", None)),
    "S9_blend_c3n6_a0.5_none": (R.BASES["BL_c3n6_a0.5"], 14, ("none", None)),
    "S10_mom14r14n4_trendvol": (dict(type="mom", cfg=(14, 0, False, 14, 4)), 14, ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))),
}


def staggered_weights(m, spec, nphase, ovname, kw, n_expected=None):
    phase_w = []
    for s in range(nphase):
        w, dates = R.build_shifted(m, spec, shift=s)
        if ovname != "none":
            expo, side = F.overlay(m, ovname, **kw)
            w = F.apply_overlay(w, dates, expo, side)
        phase_w.append(w)
    # 若 n_expected 给出（如 blend 的 14 相），对应每个相位贡献 1/n_expected；
    # 否则用实际相位个数
    denom = n_expected if n_expected is not None else nphase
    return sum(phase_w) / denom


def trailing_smoothed(m, spec, ovname, kw):
    """简化实现：逐日算 raw 目标权重（含 regime 缩放），再做 N 日尾随平均。"""
    typ = spec["type"]
    expo = pd.Series(1.0, index=m.index)
    if ovname != "none":
        expo, side = F.overlay(m, ovname, **kw)
    def raw(score, n_l, n_s, gross_each=0.5):
        return L.weights_from_score(score, n_l, n_s, gross_each, gross_each).mul(expo, axis=0)
    if typ == "mom":
        Ld, sk, va, every, n = spec["cfg"]
        wraw = raw(m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20), n, n)
        return wraw.rolling(every, min_periods=every).mean().fillna(0.0), every
    if typ == "carry":
        k, every, n = spec["cfg"]
        wraw = raw(-m.funding(k, "mean"), n, n)
        return wraw.rolling(every, min_periods=every).mean().fillna(0.0), every
    if typ == "tilt":
        Ld, sk, va = spec["mom"]
        score = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20).rank(axis=1, pct=True) \
            - spec["lam"] * m.funding(spec["k"], "mean").rank(axis=1, pct=True)
        wraw = raw(score, spec["n"], spec["n"])
        return wraw.rolling(spec["every"], min_periods=spec["every"]).mean().fillna(0.0), spec["every"]
    if typ == "blend":
        Ld, sk, va, every, n = spec["mom"]
        wm = raw(m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20), n, n).rolling(every, min_periods=every).mean().fillna(0.0)
        k, everyc, nc = spec["carry"]
        wc = raw(-m.funding(k, "mean"), nc, nc).rolling(everyc, min_periods=everyc).mean().fillna(0.0)
        a = spec["alpha"]
        return a * wc + (1 - a) * wm, max(every, everyc)
    raise ValueError(typ)


def main():
    m = L.Market("1d")
    btc_ret = m.close["BTC"].pct_change()
    ew_ret = m.close.pct_change().mean(axis=1)
    t0 = time.time()
    rows = []
    yearly = []
    fees = []
    boots = []
    daily_store = {}
    for name, (spec, nphase, (ovname, kw)) in RECS.items():
        w = staggered_weights(m, spec, nphase, ovname, kw)
        r = C.evaluate(w, m.open, fee=C.FEE, funding=m.F)
        daily = r["sim"]["daily"]
        daily_store[name] = daily
        rH = C.evaluate(w, m.open, fee=C.FEE, funding=m.H)
        rNF = C.evaluate(w, m.open, fee=C.FEE, funding=None)
        rPF = C.evaluate(w, m.open, fee=0.0, funding=m.F)
        rPFH = C.evaluate(w, m.open, fee=0.0, funding=m.H)
        row = {"name": name,
               "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
               "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
               "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
               "tr_sortino": r["train"]["sortino"], "va_sortino": r["valid"]["sortino"],
               "tr_calmar": r["train"]["calmar"], "va_calmar": r["valid"]["calmar"],
               "to": r["turnover_per_year"], "fee_drag": r["turnover_per_year"] * C.FEE,
               "tr_sh_H": rH["train"]["sharpe"], "va_sh_H": rH["valid"]["sharpe"],
               "tr_sh_noFund": rNF["train"]["sharpe"], "va_sh_noFund": rNF["valid"]["sharpe"],
               "tr_sh_prefee": rPF["train"]["sharpe"], "va_sh_prefee": rPF["valid"]["sharpe"],
               "tr_sh_prefee_H": rPFH["train"]["sharpe"], "va_sh_prefee_H": rPFH["valid"]["sharpe"],
               "avg_positions": float((w.abs() > 1e-12).sum(axis=1).mean()),
               "avg_gross": float(w.abs().sum(axis=1).mean()),
               "max_weight": float(w.abs().max().max())}
        for nm, a, b in L.PERIODS:
            row[f"sh_{nm}"] = sh_seg(daily, a, b)
            yearly.append({"name": name, "period": nm, "sharpe": sh_seg(daily, a, b)})
        row["sh_2022_24H1"] = sh_seg(daily, "2022-01-01", "2024-07-01")
        row["sh_full"] = sh_seg(daily, "2021-01-01", "2025-06-30")
        for mkt, bench in [("BTC", btc_ret), ("EW", ew_ret)]:
            for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30"),
                              ("full", "2021-01-01", "2025-06-30")]:
                be, al, r2 = beta_alpha(daily, bench, a, b)
                row[f"beta_{mkt}_{seg}"] = be
                row[f"alpha_{mkt}_{seg}"] = al
                row[f"r2_{mkt}_{seg}"] = r2
        for fee in [0.0, 0.0003, 0.0006, 0.0010, 0.0015, 0.0025]:
            rr = C.evaluate(w, m.open, fee=fee, funding=m.F)
            fees.append({"name": name, "fee_side_bps": fee * 1e4, "tr_sh": rr["train"]["sharpe"],
                         "va_sh": rr["valid"]["sharpe"], "tr_ar": rr["train"]["ann_return"],
                         "va_ar": rr["valid"]["ann_return"]})
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30"),
                          ("full", "2021-01-01", "2025-06-30")]:
            s = daily.loc[(daily.index >= dt(a)) & (daily.index < dt(b))]
            mu, lo, hi, pos = block_boot(s, block=14, n=1500, seed=42)
            boots.append({"name": name, "seg": seg, "boot_mean": mu, "ci95_lo": lo, "ci95_hi": hi,
                          "p_positive": pos})
        legs = leg_series(w, m, m.F)
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30")]:
            for col in ["long_px", "short_px", "fund_net", "cost"]:
                row[f"{seg}_{col}"] = float(legs[col].loc[a:b].sum())
        rows.append(row)
        if name in ("S1_blend_c3n8_a0.5_trendvol", "S2_blend_c3n6_a0.5_trendvol",
                    "S3_tilt_k5_l0.75_r7_trendvol", "S6_carry_k3r7n6_none"):
            w.to_csv(os.path.join(WORK, f"weights_{name}.csv"), encoding="utf-8-sig")
        # 等价性验证：尾随均值实现 vs 相位分批
        w2, _ = trailing_smoothed(m, spec, ovname, kw)
        common_idx = w.index.intersection(w2.index)
        pos = w.loc[common_idx].abs().sum(axis=1) > 1e-12
        diff = (w.loc[common_idx] - w2.loc[common_idx]).abs().sum(axis=1)
        row["equiv_max_abs_diff_l1"] = float(diff.max())
        row["equiv_after_first_pos_max_diff"] = float(diff[pos].max()) if pos.any() else np.nan
        row["equiv_corr"] = float(w.loc[common_idx].stack().corr(w2.loc[common_idx].stack()))
        print(f"{name:36s} tr {row['tr_sh']:5.2f} va {row['va_sh']:5.2f} AR {row['tr_ar']*100:5.1f}/{row['va_ar']*100:5.1f}% "
              f"MDD {row['tr_mdd']*100:5.1f}/{row['va_mdd']*100:5.1f}% TO {row['to']:4.1f} "
              f"| equiv maxdiff {row['equiv_max_abs_diff_l1']:.1e} ({time.time()-t0:.1f}s)")

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "stagger_detail_1d.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(yearly).to_csv(os.path.join(WORK, "stagger_detail_yearly.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(fees).to_csv(os.path.join(WORK, "stagger_detail_feesens.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(boots).to_csv(os.path.join(WORK, "stagger_detail_bootstrap.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(daily_store).to_csv(os.path.join(WORK, "stagger_detail_daily.csv"), encoding="utf-8-sig")

    cols = ["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag",
            "tr_sh_H", "va_sh_H", "tr_sh_noFund", "va_sh_noFund", "tr_sh_prefee", "va_sh_prefee",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1", "sh_2022_24H1",
            "beta_EW_full", "alpha_EW_full", "avg_positions", "max_weight"]
    print("\n===== STAGGERED DETAIL =====")
    print(df[cols].to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    print("\n===== 归因 =====")
    print(df[["name", "train_long_px", "train_short_px", "train_fund_net", "train_cost",
              "valid_long_px", "valid_short_px", "valid_fund_net", "valid_cost"]].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== 分年 Sharpe =====")
    print(pd.DataFrame(yearly).pivot(index="name", columns="period", values="sharpe").round(2).to_string())
    print("\n===== 费用敏感 valid Sharpe =====")
    print(pd.DataFrame(fees).pivot(index="name", columns="fee_side_bps", values="va_sh").round(2).to_string())
    print("\n===== bootstrap =====")
    print(pd.DataFrame(boots).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
