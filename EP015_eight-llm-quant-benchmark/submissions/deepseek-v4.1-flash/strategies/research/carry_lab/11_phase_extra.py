# -*- coding: utf-8 -*-
"""补充：短周期调仓（r1/r2/r3）与纯 carry 的相位敏感性；看能否不用相位平滑也稳健。"""
import os
import sys
import importlib
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

R = importlib.import_module("08_robust")
WORK = L.WORK

SPECS = {
    "TILT_L20v_k7_l1.5_r3n5": dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5),
    "TILT_L14v_k5_l1.0_r3n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=1.0, every=3, n=5),
    "TILT_L14v_k5_l1.5_r3n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=1.5, every=3, n=5),
    "TILT_L14v_k5_l0.75_r7n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=0.75, every=7, n=5),
    "TILT_L14v_k5_l0.75_r1n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=0.75, every=1, n=5),
    "TILT_L14v_k5_l1.5_r1n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=1.5, every=1, n=5),
    "TILT_L14v_k5_l0.5_r2n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=0.5, every=2, n=5),
    "MOM_m14_r3n4": dict(type="mom", cfg=(14, 0, False, 3, 4)),
    "MOM_m14_r7n4": dict(type="mom", cfg=(14, 0, False, 7, 4)),
    "CARRY_k3_r7n6": dict(type="carry", cfg=(3, 7, 6)),
    "CARRY_k1_r7n10": dict(type="carry", cfg=(1, 7, 10)),
    "CARRY_k3_r3n6": dict(type="carry", cfg=(3, 3, 6)),
}


def main():
    m = L.Market("1d")
    rows = []
    for name, spec in SPECS.items():
        every = spec["every"] if spec["type"] == "tilt" else spec["cfg"][3] if spec["type"] == "mom" else spec["cfg"][1]
        for shift in range(every):
            w, dates = R.build_shifted(m, spec, shift=shift)
            r = C.evaluate(w, m.open, funding=m.F)
            rows.append({"name": name, "every": every, "shift": shift,
                         "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"],
                         "loss": r["loss"], "tr_mdd": r["train"]["max_drawdown"],
                         "va_mdd": r["valid"]["max_drawdown"], "to": r["turnover_per_year"],
                         "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"]})
        print(f"{name} done")
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "phase_extra_1d.csv"), index=False, encoding="utf-8-sig")
    print("\n===== 每个配置跨相位：mean/min/max =====")
    g = df.groupby("name").agg(every=("every", "first"),
                               tr_mean=("tr_sh", "mean"), tr_min=("tr_sh", "min"), tr_max=("tr_sh", "max"),
                               va_mean=("va_sh", "mean"), va_min=("va_sh", "min"), va_max=("va_sh", "max"),
                               to=("to", "mean"), tr_mdd_min=("tr_mdd", "min"), va_mdd_min=("va_mdd", "min"))
    print(g.round(2).to_string())
    print("\n===== 逐相位 =====")
    print(df.pivot(index="name", columns="shift", values="tr_sh").round(2).to_string())
    print(df.pivot(index="name", columns="shift", values="va_sh").round(2).to_string())


if __name__ == "__main__":
    main()
