# -*- coding: utf-8 -*-
"""稳健性补充：状态过滤器参数邻域、调仓日相位、相关性与多空腿指标。"""
import os
import sys
import time
import importlib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

F = importlib.import_module("07_finalists")
WORK = L.WORK

BASES = {
    "BL_c3n8_a0.5": dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 8), alpha=0.5),
    "BL_c3n6_a0.5": dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 6), alpha=0.5),
    "BL_m20c2_a0.5": dict(type="blend", mom=(20, 0, False, 14, 5), carry=(2, 7, 6), alpha=0.5),
    "TILT_L14v_k5_l1.5_r10n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=1.5, every=10, n=5),
    "TILT_L14v_k5_l0.75_r7n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=0.75, every=7, n=5),
}


def build_shifted(m, spec, shift=0):
    typ = spec["type"]
    ev = []
    if typ == "mom":
        Ld, sk, va, every, n = spec["cfg"]
        w = L.rebalance(m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20), every_days=every,
                        offset=(every - 1 + shift) % every, n_long=n, n_short=n)
        ev = [every]
    elif typ == "carry":
        k, every, n = spec["cfg"]
        w = L.rebalance(-m.funding(k, "mean"), every_days=every, offset=(every - 1 + shift) % every,
                        n_long=n, n_short=n)
        ev = [every]
    elif typ == "tilt":
        Ld, sk, va = spec["mom"]
        score = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20).rank(axis=1, pct=True) \
            - spec["lam"] * m.funding(spec["k"], "mean").rank(axis=1, pct=True)
        w = L.rebalance(score, every_days=spec["every"], offset=(spec["every"] - 1 + shift) % spec["every"],
                        n_long=spec["n"], n_short=spec["n"])
        ev = [spec["every"]]
    elif typ == "blend":
        Ld, sk, va, every, n = spec["mom"]
        wm = L.rebalance(m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20), every_days=every,
                         offset=(every - 1 + shift) % every, n_long=n, n_short=n)
        k, everyc, nc = spec["carry"]
        wc = L.rebalance(-m.funding(k, "mean"), every_days=everyc,
                         offset=(everyc - 1 + shift) % everyc, n_long=nc, n_short=nc)
        a = spec["alpha"]
        w = a * wc + (1 - a) * wm
        ev = sorted(set([every, everyc]))
    else:
        raise ValueError(typ)
    dates = set()
    for every in ev:
        dates.update(m.index[(every - 1 + shift) % every::every])
    return w, pd.DatetimeIndex(sorted(dates))


def main():
    m = L.Market("1d")
    t0 = time.time()

    # ---------- A. overlay neighborhood ------------------------------------
    grid = []
    for n in [100, 150, 200, 250]:
        for g in [0.2, 0.3, 0.4, 0.5]:
            grid.append(("trend", dict(n=n, g=g)))
            for tv in [0.5, 0.6, 0.7]:
                for gmin in [0.3, 0.5]:
                    grid.append(("trend_vol", dict(n=n, g=g, tv=tv, gmin=gmin)))
    for d in [0.20, 0.25, 0.30, 0.35, 0.40]:
        for g in [0.3, 0.5]:
            grid.append(("dd", dict(d=d, g=g)))
    for v in [0.5, 0.6, 0.7, 0.8]:
        for g in [0.3, 0.5]:
            grid.append(("volhigh", dict(v=v, g=g)))
    for tv in [0.4, 0.5, 0.6, 0.7, 0.8]:
        for gmin in [0.3, 0.5]:
            grid.append(("voltarget", dict(tv=tv, gmin=gmin)))
    for n in [150, 200, 250]:
        for g in [0.2, 0.3, 0.4]:
            for tv in [0.5, 0.6, 0.7]:
                for d in [0.25, 0.30, 0.35]:
                    grid.append(("trend_dd_vol", dict(g=g, tv=tv, gmin=0.5)))
    print(f"overlay grid size {len(grid)}; bases {len(BASES)}")

    rows = []
    for bname, spec in BASES.items():
        w0, dates = F.build_base(m, spec)
        r0 = C.evaluate(w0, m.open, funding=m.F)
        base = {"base": bname, "overlay": "none", "params": "", "tr_sh": r0["train"]["sharpe"],
                "va_sh": r0["valid"]["sharpe"], "tr_mdd": r0["train"]["max_drawdown"],
                "va_mdd": r0["valid"]["max_drawdown"], "to": r0["turnover_per_year"],
                "tr_ar": r0["train"]["ann_return"], "va_ar": r0["valid"]["ann_return"]}
        rows.append(base)
        for kind, kw in grid:
            expo, side = F.overlay(m, kind, **kw)
            w = F.apply_overlay(w0, dates, expo, side)
            r = C.evaluate(w, m.open, funding=m.F)
            rows.append({"base": bname, "overlay": kind, "params": str(kw),
                         "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"],
                         "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
                         "to": r["turnover_per_year"], "tr_ar": r["train"]["ann_return"],
                         "va_ar": r["valid"]["ann_return"]})
        print(f"[A] {bname} done {time.time()-t0:.1f}s")
    A = pd.DataFrame(rows)
    A.to_csv(os.path.join(WORK, "robust_overlay_grid.csv"), index=False, encoding="utf-8-sig")
    # 对每个 base 汇总每种 overlay 的最优（按 train/valid 平均）和参数范围
    print("\n===== overlay 参数邻域：每 base 每 overlay 的最优（按 tr/va 平均）=====")
    summ = []
    for bname in BASES:
        sub = A[A.base == bname]
        b = sub[sub.overlay == "none"].iloc[0]
        for kind in ["trend", "trend_vol", "dd", "volhigh", "voltarget", "trend_dd_vol"]:
            ss = sub[sub.overlay == kind].copy()
            ss["avg"] = (ss.tr_sh + ss.va_sh) / 2
            best = ss.sort_values("avg", ascending=False).iloc[0]
            summ.append({"base": bname, "overlay": kind, "best_tr": best.tr_sh, "best_va": best.va_sh,
                         "best_tr_mdd": best.tr_mdd, "best_va_mdd": best.va_mdd, "best_to": best.to,
                         "best_params": best.params,
                         "med_tr": ss.tr_sh.median(), "med_va": ss.va_sh.median(),
                         "q25_va": ss.va_sh.quantile(0.25), "q75_va": ss.va_sh.quantile(0.75),
                         "base_tr": b.tr_sh, "base_va": b.va_sh, "base_tr_mdd": b.tr_mdd,
                         "base_va_mdd": b.va_mdd, "base_to": b.to})
    S = pd.DataFrame(summ)
    S.to_csv(os.path.join(WORK, "robust_overlay_summary.csv"), index=False, encoding="utf-8-sig")
    print(S.round(2).to_string(index=False))

    # ---------- B. rebalance weekday phase sensitivity ---------------------
    prows = []
    for bname, spec in BASES.items():
        for shift in range(0, 7):
            w, dates = build_shifted(m, spec, shift=shift)
            r = C.evaluate(w, m.open, funding=m.F)
            prows.append({"base": bname, "shift_days": shift, "tr_sh": r["train"]["sharpe"],
                          "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
                          "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
                          "to": r["turnover_per_year"]})
    P = pd.DataFrame(prows)
    P.to_csv(os.path.join(WORK, "robust_rebal_phase.csv"), index=False, encoding="utf-8-sig")
    print("\n===== 调仓日相位（shift 0..6 天）敏感性 =====")
    print(P.pivot(index="base", columns="shift_days", values="tr_sh").round(2).to_string())
    print(P.pivot(index="base", columns="shift_days", values="va_sh").round(2).to_string())
    print(P.groupby("base")[["tr_sh", "va_sh", "to"]].agg(["mean", "min", "max"]).round(2).to_string())

    # ---------- C. overlay 对最优 base 的相位联合敏感性（仅 trend_vol / trend_dd_vol）----
    prows2 = []
    for bname in ["BL_c3n8_a0.5", "BL_c3n6_a0.5", "TILT_L14v_k5_l1.5_r10n5"]:
        spec = BASES[bname]
        for shift in [0, 1, 2, 3, 4]:
            w, dates = build_shifted(m, spec, shift=shift)
            for kind, kw in [("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5)),
                             ("trend_dd_vol", dict(g=0.3, tv=0.6, gmin=0.5))]:
                expo, side = F.overlay(m, kind, **kw)
                ww = F.apply_overlay(w, dates, expo, side)
                r = C.evaluate(ww, m.open, funding=m.F)
                prows2.append({"base": bname, "shift": shift, "overlay": kind,
                               "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"],
                               "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
                               "to": r["turnover_per_year"]})
    P2 = pd.DataFrame(prows2)
    P2.to_csv(os.path.join(WORK, "robust_overlay_phase.csv"), index=False, encoding="utf-8-sig")
    print("\n===== overlay + 调仓相位联合（shift 0..4）=====")
    print(P2.groupby(["base", "overlay"])[["tr_sh", "va_sh", "to"]].agg(["mean", "min", "max"]).round(2).to_string())

    # ---------- D. 相关性 / 多空腿 Sharpe ----------------------------------
    ddf = pd.read_csv(os.path.join(WORK, "finalists_daily_returns.csv"), index_col=0, parse_dates=True)
    pick = ["F1_blend_m14_c3n8_a0.5", "F2_blend_m14_c3n6_a0.5", "F3_blend_m20_c2n6_a0.5",
            "F4_blend_m14_c3n6_a0.5_trendvol", "F7_blend_m14_c3n8_a0.5_trendddvol",
            "F8_tilt_L14v_k5_l1.5_r10n5", "F11_tilt_L14v_k5_l1.5_r10n5_trendvol",
            "F12_mom14r14n4", "F13_carry_k3r7n6"]
    ddf = ddf[ddf.index >= "2021-01-01"]
    corr = ddf[pick].corr()
    corr.to_csv(os.path.join(WORK, "finalists_corr.csv"), encoding="utf-8-sig")
    print("\n===== 最终候选日收益相关（全样本）=====")
    print(corr.round(2).to_string())
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
