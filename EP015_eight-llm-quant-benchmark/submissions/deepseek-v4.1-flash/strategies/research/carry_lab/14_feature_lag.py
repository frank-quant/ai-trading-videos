# -*- coding: utf-8 -*-
"""实现口径敏感性：资金费信号特征改用“截至 bar 起点（T-1 日）已发生事件”的公共 funding 面板 F，
即比主研究再保守滞后 1 个交易日；检验推荐配置是否仍成立。"""
import os
import sys
import importlib
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

R = importlib.import_module("08_robust")
F = R.F
WORK = L.WORK


class MLag(L.Market):
    """funding 特征用 F（截至 bar 起点）而非 H（截至 bar 收盘）。"""
    def funding(self, days, agg="mean"):
        w = max(1, int(round(days * self.bpd)))
        h = self.F
        if agg == "mean":
            return h.rolling(w, min_periods=w).sum() / days
        if agg == "sum":
            return h.rolling(w, min_periods=w).sum()
        if agg == "max":
            return h.rolling(w, min_periods=w).max()
        if agg == "min":
            return h.rolling(w, min_periods=w).min()
        if agg == "std":
            return h.rolling(w, min_periods=w).std()
        raise ValueError(agg)


def weights_case(m, spec, nphase, overlay=None):
    ws = []
    for s in range(nphase):
        w, dates = R.build_shifted(m, spec, shift=s)
        if overlay is not None:
            ovname, kw = overlay
            expo, side = F.overlay(m, ovname, **kw)
            w = F.apply_overlay(w, dates, expo, side)
        ws.append(w)
    return sum(ws) / len(ws)


def main():
    m0 = L.Market("1d")
    m1 = MLag("1d")
    tv = ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))
    cases = {
        "S1_blend_c3n8_a0.5_trendvol": (R.BASES["BL_c3n8_a0.5"], 14, tv),
        "S2_blend_c3n6_a0.5_trendvol": (R.BASES["BL_c3n6_a0.5"], 14, tv),
        "S3_tilt_k5_l0.75_r7_trendvol": (R.BASES["TILT_L14v_k5_l0.75_r7n5"], 7, tv),
        "S4_tilt_k5_l1.5_r10_trendvol": (R.BASES["TILT_L14v_k5_l1.5_r10n5"], 10, tv),
        "S8_blend_c3n8_a0.5_none": (R.BASES["BL_c3n8_a0.5"], 14, None),
        "S9_blend_c3n6_a0.5_none": (R.BASES["BL_c3n6_a0.5"], 14, None),
        "S6_carry_k3r7n6_none": (dict(type="carry", cfg=(3, 7, 6)), 7, None),
        "S7_carry_k1r7n10_none": (dict(type="carry", cfg=(1, 7, 10)), 7, None),
    }
    # r3 tilt 3 日相位平滑
    for nm, spec, nph in [("T20v_k7_l1.5_r3_smooth3_none", dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5), 3),
                          ("T20v_k7_l1.5_r3_smooth3_trend_vol", dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5), 3),
                          ("T14v_k5_l1.0_r3_smooth3_none", dict(type="tilt", mom=(14, 0, True), k=5, lam=1.0, every=3, n=5), 3),
                          ("T14v_k5_l1.0_r3_smooth3_trend_vol", dict(type="tilt", mom=(14, 0, True), k=5, lam=1.0, every=3, n=5), 3)]:
        cases[nm] = (spec, nph, tv if nm.endswith("trend_vol") else None)

    rows = []
    for name, (spec, nphase, ov) in cases.items():
        out = {"name": name}
        for tag, m in [("H", m0), ("Flag", m1)]:
            w = weights_case(m, spec, nphase, ov)
            r = C.evaluate(w, m.open, funding=m.F)
            out[f"tr_{tag}"] = r["train"]["sharpe"]
            out[f"va_{tag}"] = r["valid"]["sharpe"]
            out[f"tr_ar_{tag}"] = r["train"]["ann_return"]
            out[f"va_ar_{tag}"] = r["valid"]["ann_return"]
            out[f"to_{tag}"] = r["turnover_per_year"]
        rows.append(out)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "feature_lag_sensitivity.csv"), index=False, encoding="utf-8-sig")
    print(df.round(2).to_string(index=False))
    print("\nΔ(tr,va) = F特征 - H特征:")
    df["d_tr"] = df.tr_Flag - df.tr_H
    df["d_va"] = df.va_Flag - df.va_H
    print(df[["name", "tr_H", "va_H", "tr_Flag", "va_Flag", "d_tr", "d_va"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
