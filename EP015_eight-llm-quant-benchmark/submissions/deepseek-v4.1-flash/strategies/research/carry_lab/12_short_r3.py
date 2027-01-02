# -*- coding: utf-8 -*-
"""短周期（r2/r3）tilt 的相位×状态过滤联合测试；寻找无需相位平滑的简单稳健落地形态。"""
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
TZ = "UTC"


def sh_seg(daily, a, b):
    s = daily.loc[(daily.index >= pd.Timestamp(a, tz=TZ)) & (daily.index < pd.Timestamp(b, tz=TZ))]
    return float(s.mean() / s.std() * (365 ** 0.5)) if len(s) > 30 and s.std() > 0 else 0.0


SPECS = {
    "TILT_L20v_k7_l1.5_r3n5": dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5),
    "TILT_L14v_k5_l1.0_r3n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=1.0, every=3, n=5),
    "TILT_L14v_k5_l1.5_r3n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=1.5, every=3, n=5),
    "TILT_L14v_k5_l0.5_r2n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=0.5, every=2, n=5),
}
OVS = [("none", None), ("trend", dict(n=200, g=0.3)),
       ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5)),
       ("trend_vol", dict(n=200, g=0.3, tv=0.7, gmin=0.3)),
       ("voltarget", dict(tv=0.6, gmin=0.5)),
       ("trend_dd_vol", dict(g=0.3, tv=0.6, gmin=0.5))]


def main():
    m = L.Market("1d")
    rows = []
    for name, spec in SPECS.items():
        every = spec["every"]
        for shift in range(every):
            w0, dates = R.build_shifted(m, spec, shift=shift)
            for ovname, kw in OVS:
                if ovname == "none":
                    w = w0
                else:
                    expo, side = F.overlay(m, ovname, **kw)
                    w = F.apply_overlay(w0, dates, expo, side)
                r = C.evaluate(w, m.open, funding=m.F)
                daily = r["sim"]["daily"]
                rows.append({"name": name, "shift": shift, "overlay": ovname,
                             "kw": str(kw) if kw else "", "tr_sh": r["train"]["sharpe"],
                             "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
                             "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
                             "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
                             "to": r["turnover_per_year"], "fee_drag": r["turnover_per_year"] * C.FEE,
                             "sh_2021": sh_seg(daily, "2021-01-01", "2022-01-01"),
                             "sh_2022": sh_seg(daily, "2022-01-01", "2023-01-01"),
                             "sh_2023": sh_seg(daily, "2023-01-01", "2024-01-01"),
                             "sh_2024H1": sh_seg(daily, "2024-01-01", "2024-07-01"),
                             "sh_2024H2": sh_seg(daily, "2024-07-01", "2025-01-01"),
                             "sh_2025H1": sh_seg(daily, "2025-01-01", "2025-06-30")})
        print(f"{name} done")
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "short_r3_1d.csv"), index=False, encoding="utf-8-sig")
    df["ov2"] = df.overlay + "_" + df.kw
    g = df.groupby(["name", "ov2"]).agg(
        tr_mean=("tr_sh", "mean"), tr_min=("tr_sh", "min"), tr_max=("tr_sh", "max"),
        va_mean=("va_sh", "mean"), va_min=("va_sh", "min"), va_max=("va_sh", "max"),
        tr_mdd_worst=("tr_mdd", "min"), va_mdd_worst=("va_mdd", "min"),
        to=("to", "mean"), tr_ar=("tr_ar", "mean"), va_ar=("va_ar", "mean"),
    )
    print("\n===== r2/r3 tilt × overlay：跨相位 mean/min/max =====")
    print(g.round(2).to_string())
    cols = ["name", "shift", "overlay", "tr_sh", "va_sh", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    print("\n===== 精选（trend_vol / trend）逐相位 =====")
    sel = df[(df.overlay.isin(["trend_vol", "trend"]))]
    print(sel[cols].sort_values(["name", "overlay", "shift"]).to_string(index=False, float_format=lambda x: f"{x:.2f}"))


if __name__ == "__main__":
    main()
