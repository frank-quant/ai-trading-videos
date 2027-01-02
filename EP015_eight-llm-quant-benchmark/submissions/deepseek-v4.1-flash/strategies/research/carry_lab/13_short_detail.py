# -*- coding: utf-8 -*-
"""r2/r3 短周期 tilt 的详细指标（逐相位 + 3 日相位平滑版本）。"""
import os
import sys
import importlib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

R = importlib.import_module("08_robust")
F = R.F
D = importlib.import_module("10_stagger_detail")
WORK = L.WORK
TZ = "UTC"


def sh(daily, a, b):
    s = daily.loc[(daily.index >= pd.Timestamp(a, tz=TZ)) & (daily.index < pd.Timestamp(b, tz=TZ))]
    return float(s.mean() / s.std() * (365 ** 0.5)) if len(s) > 30 and s.std() > 0 else 0.0


def weights_case(m, spec, shifts, overlay=None):
    ws = []
    for s in shifts:
        w, dates = R.build_shifted(m, spec, shift=s)
        if overlay is not None:
            ovname, kw = overlay
            expo, side = F.overlay(m, ovname, **kw)
            w = F.apply_overlay(w, dates, expo, side)
        ws.append(w)
    return sum(ws) / len(ws)


def main():
    m = L.Market("1d")
    btc_ret = m.close["BTC"].pct_change()
    ew_ret = m.close.pct_change().mean(axis=1)
    cases = {}
    specs = {
        "T20v_k7_l1.5_r3n5": dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5),
        "T14v_k5_l1.0_r3n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=1.0, every=3, n=5),
        "T14v_k5_l0.5_r2n5": dict(type="tilt", mom=(14, 0, True), k=5, lam=0.5, every=2, n=5),
    }
    tv = ("trend_vol", dict(n=200, g=0.3, tv=0.6, gmin=0.5))
    for nm, spec in specs.items():
        every = spec["every"]
        for shf in range(every):
            cases[f"{nm}__phase{shf}"] = weights_case(m, spec, [shf], None)
        cases[f"{nm}__smooth{every}__none"] = weights_case(m, spec, list(range(every)), None)
        cases[f"{nm}__smooth{every}__trend_vol"] = weights_case(m, spec, list(range(every)), tv)

    rows, yearly, fees, boots = [], [], [], []
    daily_store = {}
    for name, w in cases.items():
        r = C.evaluate(w, m.open, fee=C.FEE, funding=m.F)
        daily = r["sim"]["daily"]
        daily_store[name] = daily
        rH = C.evaluate(w, m.open, funding=m.H)
        rNF = C.evaluate(w, m.open, funding=None)
        rPF = C.evaluate(w, m.open, fee=0.0, funding=m.F)
        row = {"name": name,
               "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
               "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
               "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
               "to": r["turnover_per_year"], "fee_drag": r["turnover_per_year"] * C.FEE,
               "tr_sh_H": rH["train"]["sharpe"], "va_sh_H": rH["valid"]["sharpe"],
               "tr_sh_noFund": rNF["train"]["sharpe"], "va_sh_noFund": rNF["valid"]["sharpe"],
               "tr_sh_prefee": rPF["train"]["sharpe"], "va_sh_prefee": rPF["valid"]["sharpe"]}
        for nm, a, b in L.PERIODS:
            v = sh(daily, a, b)
            row[f"sh_{nm}"] = v
            yearly.append({"name": name, "period": nm, "sharpe": v})
        row["sh_2022_24H1"] = sh(daily, "2022-01-01", "2024-07-01")
        for mkt, bench in [("BTC", btc_ret), ("EW", ew_ret)]:
            for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30"),
                              ("full", "2021-01-01", "2025-06-30")]:
                be, al, r2 = D.beta_alpha(daily, bench, a, b)
                row[f"beta_{mkt}_{seg}"] = be
                row[f"alpha_{mkt}_{seg}"] = al
        for fee in [0.0, 0.0003, 0.0006, 0.0010, 0.0015, 0.0025]:
            rr = C.evaluate(w, m.open, fee=fee, funding=m.F)
            fees.append({"name": name, "fee_side_bps": fee * 1e4, "tr_sh": rr["train"]["sharpe"],
                         "va_sh": rr["valid"]["sharpe"]})
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30"),
                          ("full", "2021-01-01", "2025-06-30")]:
            s = daily.loc[(daily.index >= pd.Timestamp(a, tz=TZ)) & (daily.index < pd.Timestamp(b, tz=TZ))]
            mu, lo, hi, pos = D.block_boot(s, block=14, n=1500, seed=42)
            boots.append({"name": name, "seg": seg, "boot_mean": mu, "ci95_lo": lo, "ci95_hi": hi, "p_positive": pos})
        legs = D.leg_series(w, m, m.F)
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30")]:
            for col in ["long_px", "short_px", "fund_net", "cost"]:
                row[f"{seg}_{col}"] = float(legs[col].loc[a:b].sum())
        row["avg_positions"] = float((w.abs() > 1e-12).sum(axis=1).mean())
        rows.append(row)
        if name.endswith("__phase0") or "smooth" in name and name.startswith("T20v"):
            w.to_csv(os.path.join(WORK, f"weights_{name}.csv"), encoding="utf-8-sig")
        print(f"{name:38s} tr {row['tr_sh']:5.2f} va {row['va_sh']:5.2f} AR {row['tr_ar']*100:5.1f}/{row['va_ar']*100:5.1f}% MDD {row['tr_mdd']*100:5.1f}/{row['va_mdd']*100:5.1f}% TO {row['to']:5.1f}")
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "short_detail_1d.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(yearly).to_csv(os.path.join(WORK, "short_detail_yearly.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(fees).to_csv(os.path.join(WORK, "short_detail_feesens.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(boots).to_csv(os.path.join(WORK, "short_detail_bootstrap.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(daily_store).to_csv(os.path.join(WORK, "short_detail_daily.csv"), encoding="utf-8-sig")
    cols = ["name", "tr_sh", "va_sh", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "tr_sh_H", "va_sh_H",
            "tr_sh_noFund", "va_sh_noFund", "tr_sh_prefee", "va_sh_prefee", "sh_2021", "sh_2022", "sh_2023",
            "sh_2024H1", "sh_2024H2", "sh_2025H1", "sh_2022_24H1", "beta_EW_full"]
    print("\n===== SHORT DETAIL =====")
    print(df[cols].to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    print("\n===== 分年 Sharpe =====")
    print(pd.DataFrame(yearly).pivot(index="name", columns="period", values="sharpe").round(2).to_string())
    print("\n===== 费用敏感 valid =====")
    print(pd.DataFrame(fees).pivot(index="name", columns="fee_side_bps", values="va_sh").round(2).to_string())
    print("\n===== bootstrap =====")
    b = pd.DataFrame(boots)
    print(b[b.seg != "full"].to_string(index=False, float_format=lambda x: f"{x:.2f}"))


if __name__ == "__main__":
    main()
