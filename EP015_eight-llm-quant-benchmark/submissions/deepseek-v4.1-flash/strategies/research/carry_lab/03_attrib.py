# -*- coding: utf-8 -*-
"""收益归因 / funding 对齐敏感性 / 因子 IC 与相关性。"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C


def score_spec(m, spec):
    kind = spec[0]
    if kind == "carry":
        _, k, every, n = spec
        return -m.funding(k, "mean"), every, n
    if kind == "mom":
        _, Ld, skip, voladj, every, n = spec
        return m.mom(Ld, skip_days=skip, vol_adj=voladj, vol_days=20), every, n
    if kind == "rev":
        _, Ld, every, n = spec
        return -m.mom(Ld), every, n
    raise ValueError(kind)


def evaluate_alignment(w, m, tag):
    row = {"tag": tag}
    for fund_name, fund, note in [("F", m.F, "common 口径"),
                                  ("H", m.H, "持仓期实际口径"),
                                  ("N", None, "不计 funding")]:
        r = C.evaluate(w, m.open, fee=C.FEE, funding=fund)
        row[f"tr_sh_{fund_name}"] = r["train"]["sharpe"]
        row[f"va_sh_{fund_name}"] = r["valid"]["sharpe"]
        row[f"tr_ar_{fund_name}"] = r["train"]["ann_return"]
        row[f"va_ar_{fund_name}"] = r["valid"]["ann_return"]
        row[f"tr_mdd_{fund_name}"] = r["train"]["max_drawdown"]
        row[f"va_mdd_{fund_name}"] = r["valid"]["max_drawdown"]
    for fund_name, fund in [("F", m.F), ("H", m.H)]:
        r = C.evaluate(w, m.open, fee=0.0, funding=fund)
        row[f"tr_sh_prefee_{fund_name}"] = r["train"]["sharpe"]
        row[f"va_sh_prefee_{fund_name}"] = r["valid"]["sharpe"]
    r0 = C.evaluate(w, m.open, fee=0.0, funding=None)
    row["tr_sh_prefee_N"] = r0["train"]["sharpe"]
    row["va_sh_prefee_N"] = r0["valid"]["sharpe"]
    # 费用/资金费累计贡献（F 口径）
    leg = L.leg_attribution(w, m)
    row.update(leg)
    return row, r


def main():
    m = L.Market("1d")
    specs = [
        ("carry", 1, 7, 10), ("carry", 1, 3, 10), ("carry", 2, 7, 6), ("carry", 3, 7, 6),
        ("carry", 3, 7, 8), ("carry", 5, 5, 8), ("carry", 7, 5, 6), ("carry", 10, 7, 5),
        ("carry", 2, 14, 6), ("carry", 3, 14, 8), ("carry", 1, 14, 8),
        ("mom", 14, 0, False, 14, 4), ("mom", 20, 0, True, 7, 4), ("mom", 20, 1, True, 1, 5),
        ("mom", 20, 0, True, 14, 4), ("rev", 1, 7, 8), ("rev", 3, 7, 8), ("rev", 5, 7, 8),
    ]
    rows = []
    for spec in specs:
        score, every, n = score_spec(m, spec)
        w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
        tag = "_".join(str(x) for x in spec)
        row, r = evaluate_alignment(w, m, tag)
        rows.append(row)
        print(f"{tag:32s} F tr/va {row['tr_sh_F']:5.2f}/{row['va_sh_F']:5.2f} | "
              f"H tr/va {row['tr_sh_H']:5.2f}/{row['va_sh_H']:5.2f} | "
              f"noFund {row['tr_sh_N']:5.2f}/{row['va_sh_N']:5.2f} | "
              f"prefee F {row['tr_sh_prefee_F']:5.2f}/{row['va_sh_prefee_F']:5.2f}")
    df = L.save_csv(rows, "attrib_1d.csv")

    print("\n===== 归因明细（累计收益分解，F 口径；tr=2021-01~2024-06, va=2024-07~2025-06）=====")
    show = ["tag", "tr_sh_F", "va_sh_F", "tr_sh_H", "va_sh_H", "tr_sh_N", "va_sh_N",
            "tr_sh_prefee_F", "va_sh_prefee_F", "tr_long_px", "tr_short_px", "tr_long_f", "tr_short_f",
            "tr_cost", "tr_net", "va_long_px", "va_short_px", "va_long_f", "va_short_f", "va_cost", "va_net"]
    print(df[show].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    # ---- 因子 IC（秩相关）与因子间相关性 ------------------------------------
    op = m.open
    fwd1 = op.shift(-2) / op.shift(-1) - 1.0     # t 收盘信号 → open[t+1] 入场、open[t+2] 出场
    fwd5 = op.shift(-6) / op.shift(-1) - 1.0
    sc = {}
    for k in [1, 2, 3, 5, 7, 14]:
        sc[f"carry{k}"] = -m.funding(k, "mean")
    for Ld in [1, 3, 5, 7, 14, 20, 60]:
        sc[f"mom{Ld}"] = m.mom(Ld, vol_adj=False)
    ic_rows = []
    for name, s in sc.items():
        for horizon, fwd in [(1, fwd1), (5, fwd5), ("2021-23", fwd1.loc[:"2023-12-31"]),
                             ("2024H1", fwd1.loc["2024-01-01":"2024-06-30"]),
                             ("2024H2", fwd1.loc["2024-07-01":"2024-12-31"]),
                             ("2025H1", fwd1.loc["2025-01-01":"2025-06-30"])]:
            # 逐日横截面 spearman
            rk_s = s.rank(axis=1, pct=True)
            rk_f = fwd.rank(axis=1, pct=True)
            valid = rk_s.notna().all(axis=1) & rk_f.notna().all(axis=1)
            a = rk_s[valid].sub(rk_s[valid].mean(axis=1), axis=0)
            b = rk_f[valid].sub(rk_f[valid].mean(axis=1), axis=0)
            ic = (a * b).sum(axis=1) / np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))
            ic_rows.append({"factor": name, "horizon": horizon, "n": int(valid.sum()),
                            "ic_mean": float(ic.mean()),
                            "ic_t": float(ic.mean() / ic.std() * np.sqrt(len(ic))) if ic.std() > 0 else np.nan})
    icdf = pd.DataFrame(ic_rows)
    icdf.to_csv(os.path.join(L.WORK, "factor_ic_1d.csv"), index=False, encoding="utf-8-sig")
    print("\n===== 因子 IC（1 日 forward，Spearman 横截面）=====")
    print(icdf[icdf.horizon == 1].sort_values("ic_mean", ascending=False).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\n===== IC 分段（1 日 forward）=====")
    piv = icdf[icdf.horizon != 1].pivot(index="factor", columns="horizon", values="ic_mean")
    print(piv.round(4).to_string())

    # 因子横截面秩相关（均值）
    names = ["carry1", "carry3", "carry7", "carry14", "mom1", "mom3", "mom5", "mom7", "mom14", "mom20", "mom60"]
    rk = {n: sc[n].rank(axis=1, pct=True) for n in names}
    corr = pd.DataFrame(index=names, columns=names, dtype=float)
    for a in names:
        for b in names:
            va = rk[a].notna() & rk[b].notna()
            x = rk[a][va].sub(rk[a][va].mean(axis=1), axis=0)
            y = rk[b][va].sub(rk[b][va].mean(axis=1), axis=0)
            num = (x * y).sum(axis=1)
            den = np.sqrt((x * x).sum(axis=1) * (y * y).sum(axis=1))
            corr.loc[a, b] = float((num / den).mean())
    corr.to_csv(os.path.join(L.WORK, "factor_rank_corr_1d.csv"), encoding="utf-8-sig")
    print("\n===== 因子横截面 rank 相关（均值）=====")
    print(corr.round(3).to_string())


if __name__ == "__main__":
    main()
