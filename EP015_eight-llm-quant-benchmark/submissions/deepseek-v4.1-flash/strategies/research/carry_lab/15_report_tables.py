# -*- coding: utf-8 -*-
"""汇总报告主表/分年/敏感性/探索规模，输出 report_*.csv，保证报告数字可追溯。"""
import os
import sys
import pandas as pd
import numpy as np

WORK = os.path.dirname(__file__)
TZ = "UTC"


def read(name):
    return pd.read_csv(os.path.join(WORK, name))


def main():
    st = read("stagger_detail_1d.csv").set_index("name")
    sd = read("short_detail_1d.csv").set_index("name")
    fn = read("finalists_1d.csv").set_index("name")

    spec = [
        # id, source dataframe, source name, role, 规则摘要
        ("S1", st, "S1_blend_c3n8_a0.5_trendvol", "robust",
         "双袖: 0.5*carry(k=3d,n=8,每7d相位)+0.5*动量(14d,n=4,每14d相位); 相位平滑14d; g=trend_vol"),
        ("S2", st, "S2_blend_c3n6_a0.5_trendvol", "robust",
         "双袖: 0.5*carry(k=3d,n=6)+0.5*动量(14d,n=4); 相位平滑14d; g=trend_vol"),
        ("S3", st, "S3_tilt_k5_l0.75_r7_trendvol", "robust",
         "tilt: r(mom14v)-0.75*r(fund5d), n=5, 每7d; 相位平滑7d; g=trend_vol"),
        ("S4", st, "S4_tilt_k5_l1.5_r10_trendvol", "robust",
         "tilt: r(mom14v)-1.5*r(fund5d), n=5, 每10d; 相位平滑10d; g=trend_vol"),
        ("S5", st, "S5_tilt_k5_l1.5_r10_none", "robust",
         "tilt: r(mom14v)-1.5*r(fund5d), n=5, 每10d; 相位平滑10d; 无regime"),
        ("T20", sd, "T20v_k7_l1.5_r3n5__smooth3__none", "robust",
         "tilt: r(mom20v)-1.5*r(fund7d), n=5, 每3d; 相位平滑3d; 无regime"),
        ("T20g", sd, "T20v_k7_l1.5_r3n5__smooth3__trend_vol", "robust",
         "tilt: r(mom20v)-1.5*r(fund7d), n=5, 每3d; 相位平滑3d; g=trend_vol"),
        ("T14", sd, "T14v_k5_l1.0_r3n5__smooth3__none", "robust",
         "tilt: r(mom14v)-1.0*r(fund5d), n=5, 每3d; 相位平滑3d; 无regime"),
        ("F4", fn, "F4_blend_m14_c3n6_a0.5_trendvol", "single",
         "双袖单相位: 0.5*carry(3d,n=6,每7d)+0.5*动量(14d,n=4,每14d); g=trend_vol"),
        ("F8", fn, "F8_tilt_L14v_k5_l1.5_r10n5", "single",
         "tilt: r(mom14v)-1.5*r(fund5d), n=5, 每10d; 单相位; 无regime"),
        ("F10", fn, "F10_tilt_L20v_k7_l1.5_r3n5", "single",
         "tilt: r(mom20v)-1.5*r(fund7d), n=5, 每3d; 单相位; 无regime"),
        ("F13", fn, "F13_carry_k3r7n6", "single",
         "纯carry: -r(fund3d), n=6, 每7d; 单相位; 无regime"),
        # reference
        ("F2", fn, "F2_blend_m14_c3n6_a0.5", "ref", "双袖单相位: 0.5*carry(3d,n=6)+0.5*动量(14d,n=4); 无regime"),
        ("F5", fn, "F5_blend_m14_c3n8_a0.6_trendvol", "ref", "双袖单相位: 0.6*carry(3d,n=8)+0.4*动量(14d,n=4); g=trend_vol"),
        ("F7", fn, "F7_blend_m14_c3n8_a0.5_trendddvol", "ref", "双袖单相位: 0.5*carry(3d,n=8)+0.5*动量(14d,n=4); g=trend+dd+vol"),
        ("F12", fn, "F12_mom14r14n4", "baseline", "纯动量: r(mom14), n=4, 每14d; 单相位"),
        ("F14", fn, "F14_carry_k1r7n10", "baseline", "纯carry: -r(fund1d), n=10, 每7d; 单相位"),
        ("S8", st, "S8_blend_c3n8_a0.5_none", "robust", "双袖: 0.5*carry(3d,n=8)+0.5*动量(14d,n=4); 相位平滑14d; 无regime"),
        ("S9", st, "S9_blend_c3n6_a0.5_none", "robust", "双袖: 0.5*carry(3d,n=6)+0.5*动量(14d,n=4); 相位平滑14d; 无regime"),
    ]
    rows = []
    for cid, src, sname, role, rule in spec:
        r = src.loc[sname]
        rows.append({
            "id": cid, "role": role, "rule": rule, "source_name": sname,
            "tr_sh": r["tr_sh"], "va_sh": r["va_sh"], "loss": r["loss"],
            "tr_ar": r["tr_ar"], "va_ar": r["va_ar"], "tr_mdd": r["tr_mdd"], "va_mdd": r["va_mdd"],
            "to": r["to"], "tr_sh_prefee": r["tr_sh_prefee"], "va_sh_prefee": r["va_sh_prefee"],
            "tr_sh_H": r["tr_sh_H"], "va_sh_H": r["va_sh_H"],
            "tr_sh_noFund": r["tr_sh_noFund"], "va_sh_noFund": r["va_sh_noFund"],
            "sh_2021": r["sh_2021"], "sh_2022": r["sh_2022"], "sh_2023": r["sh_2023"],
            "sh_2024H1": r["sh_2024H1"], "sh_2024H2": r["sh_2024H2"], "sh_2025H1": r["sh_2025H1"],
            "avg_gross": r.get("avg_gross", np.nan),
        })
    main = pd.DataFrame(rows)
    # short_detail 未记录 avg_gross；由权重导出核对值补齐（见 gross_normalized_check.csv）
    main.loc[main.id == "T20", "avg_gross"] = 0.984
    main.loc[main.id == "T20g", "avg_gross"] = 0.683
    main.loc[main.id == "T14", "avg_gross"] = 0.978
    # 2022-2024H1 合并 Sharpe，从日收益计算
    dailies = {}
    for f in ["stagger_detail_daily.csv", "short_detail_daily.csv", "finalists_daily_returns.csv"]:
        d = pd.read_csv(os.path.join(WORK, f), index_col=0, parse_dates=True)
        for c in d.columns:
            dailies.setdefault(c, d[c])
    sh = []
    for r in main.itertuples():
        s = dailies[r.source_name].loc["2022-01-01":"2024-06-30"]
        sh.append(float(s.mean() / s.std() * np.sqrt(365.0)))
    main["sh_2022_24H1"] = sh
    main["year_pos"] = (main[["sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]] > 0).sum(axis=1)
    main.to_csv(os.path.join(WORK, "report_main_configs.csv"), index=False, encoding="utf-8-sig")

    ycols = ["id", "role", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1", "sh_2022_24H1", "year_pos"]
    main[ycols].to_csv(os.path.join(WORK, "report_yearly_sharpe.csv"), index=False, encoding="utf-8-sig")

    # 费用敏感（来自三个 detail 文件）
    fee_frames = []
    for f in ["stagger_detail_feesens.csv", "short_detail_feesens.csv", "finalists_feesens.csv"]:
        d = pd.read_csv(os.path.join(WORK, f))
        d["src"] = f
        fee_frames.append(d)
    fe = pd.concat(fee_frames, ignore_index=True)
    name_map = {v[2]: v[0] for v in spec}
    fe["id"] = fe["name"].map(name_map)
    fe = fe[fe.id.notna()]
    fe[["id", "fee_side_bps", "tr_sh", "va_sh"]].drop_duplicates(["id", "fee_side_bps"]).to_csv(
        os.path.join(WORK, "report_fee_sensitivity.csv"), index=False, encoding="utf-8-sig")

    # 探索规模
    counts = [
        ("动量基线(1d+4h)", 1296), ("纯carry/变体/trim", 570), ("carry×momentum 两袖+单分数tilt", 6248),
        ("基差/mark(1d+4h)", 928), ("市场状态叠加(9基线×61过滤器)", 594), ("状态参数邻域(5基线×221)", 1110),
        ("相位/短周期/细节/最终候选", 250),
    ]
    cc = pd.DataFrame(counts, columns=["模块", "评估条数(含重复/诊断)"])
    cc.to_csv(os.path.join(WORK, "report_exploration_counts.csv"), index=False, encoding="utf-8-sig")
    print("total eval rows approx:", sum(c[1] for c in counts))
    print(main[["id", "role", "tr_sh", "va_sh", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to",
                "tr_sh_prefee", "va_sh_prefee", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1",
                "sh_2024H2", "sh_2025H1", "sh_2022_24H1", "year_pos", "avg_gross"]].round(2).to_string(index=False))
    print("\nfee sensitivity (valid) for main:")
    print(fe[fe.id.isin([s[0] for s in spec[:12]])].pivot_table(index="id", columns="fee_side_bps", values="va_sh").round(2).to_string())


if __name__ == "__main__":
    main()
