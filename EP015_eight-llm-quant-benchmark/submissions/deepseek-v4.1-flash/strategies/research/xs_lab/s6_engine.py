# -*- coding: utf-8 -*-
"""Stage 4：engine.py 事件驱动复核（逐笔已实现 PnL，含 fee/funding；1ph 与 2ph）。

对每个候选/相位输出：
  EP004 已实现日频 Sharpe（loss 口径）、权益盯市 Sharpe（eqSh）、年化收益、MDD、换手、
  逐笔多空交易数与盈亏、funding/fees 合计；并给分年度 EP004 Sharpe。
"""
import os
import sys
import time
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X
import factors as F
import common as C
import engine as E

pd.set_option("display.width", 300)
pd.set_option("display.max_columns", 100)

# (tf, key, n, k, phases)
CANDS = [
    ("1d", "comp_resid14_carry7_r", 4, 3, [0, 1, 2]),
    ("4h", "comp_resid14_carry7_r", 4, 3, [0, 1, 2]),
    ("4h", "comp_resid14_carry7_r", 4, 7, [0, 1, 2, 3, 4, 5, 6]),
    ("4h", "comp_resid14_carry7_r", 6, 7, [0, 1, 2, 3, 4, 5, 6]),
    ("4h", "comp_resid14_carry7_r", 5, 7, [0, 1, 2, 3, 4, 5, 6]),
    ("1d", "comp_resid14_carry7_r", 4, 7, [0, 1, 2, 3, 4, 5, 6]),
    ("1d", "comp_resid14_carry7_r", 4, 1, [0]),
    ("4h", "comp_resid14_carry7_r", 4, 1, [0]),
    ("4h", "comp_momv20_carry7_r", 6, 3, [0, 1, 2]),
    ("4h", "comp_momv20_carry7_r", 5, 3, [0, 1, 2]),
    ("1d", "comp_momv20_carry7_r", 6, 3, [0, 1, 2]),
    ("4h", "comp_momv20_carry7_r", 6, 14, [2]),
    ("4h", "comp_resid14_carry7_r", 6, 14, [2]),
    ("1d", "comp_resid14_carry7_r", 4, 14, [2]),
    ("4h", "resid_L14_s3_b60_va0", 6, 7, [0, 1, 2, 3, 4, 5, 6]),
    ("4h", "mom_L20_s3", 5, 7, [0, 1, 2, 3, 4, 5, 6]),
    ("4h", "momv_L5_s1_v60", 5, 14, [2]),
    ("1d", "mom_L14_s3", 5, 14, [2]),
    ("4h", "momatr_L14_s3_a14", 5, 14, [2]),
]
SUBS = ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"]


def main():
    t0 = time.time()
    fbt, fet = X.funding("4h"), X.funding_exact("4h")
    fb1, fe1 = X.funding("1d"), X.funding_exact("1d")
    rows = []
    for tf, key, n, k, phases in CANDS:
        score = F.get_factor(tf, key)
        rk = X.cs_rank(score)
        oo = X.ohlcv(tf)
        for p in phases:
            reb = X.schedule_mask(rk.index, tf, k, phase=p)
            for two in [False, True]:
                sim = E.run_xs(rk, oo["open"], oo["close"], n, n,
                               interval_minutes=1440 * k, two_phase=two, target_gross=0.9,
                               fund_bar=fbt if tf == "4h" else fb1,
                               fund_exact=fet if tf == "4h" else fe1, reb=reb)
                r = E.eval_ft(sim)
                row = {
                    "tf": tf, "factor": key, "n": n, "k": k, "phase": p, "two_phase": int(two),
                    "ep_tr": r["train"].get("ep004_sharpe", np.nan), "ep_va": r["valid"].get("ep004_sharpe", np.nan),
                    "eq_tr": r["train"]["sharpe"], "eq_va": r["valid"]["sharpe"],
                    "loss": r["loss"],
                    "ar_tr": r["train"]["ann_return"], "ar_va": r["valid"]["ann_return"],
                    "mdd_tr": r["train"]["max_drawdown"], "mdd_va": r["valid"]["max_drawdown"],
                    "to_tr": r["train"].get("turnover_per_year", np.nan),
                    "to_va": r["valid"].get("turnover_per_year", np.nan),
                    "n_train": r.get("n_train", 0), "n_valid": r.get("n_valid", 0),
                    "long_n_va": r["valid"].get("long_n", 0), "short_n_va": r["valid"].get("short_n", 0),
                    "long_pnl_va": r["valid"].get("long_pnl", np.nan), "short_pnl_va": r["valid"].get("short_pnl", np.nan),
                    "long_pnl_tr": r["train"].get("long_pnl", np.nan), "short_pnl_tr": r["train"].get("short_pnl", np.nan),
                    "fees_va": r["valid"].get("fees_total", np.nan), "fund_va": r["valid"].get("funding_total", np.nan),
                    "fees_tr": r["train"].get("fees_total", np.nan), "fund_tr": r["train"].get("funding_total", np.nan),
                }
                for name, a, b in X.SUBPERIODS:
                    a, b = pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC")
                    m = C.seg_metrics(sim["daily"], a, b)
                    row[f"epsh_{name}"] = m.get("sharpe", 0.0)
                    me = E._equity_seg(sim["equity_daily"], a, b, name)
                    row[f"eqsh_{name}"] = me.get("sharpe", 0.0)
                rows.append(row)
            print(f"{tf}_{key}_n{n}_d{k}_p{p} done, t={time.time()-t0:.0f}s", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(LAB, "s6_engine.csv"), index=False)
    # 汇总（跨相位中位数）
    grp = df.groupby(["tf", "factor", "n", "k", "two_phase"]).agg(
        ep_tr_med=("ep_tr", "median"), ep_va_med=("ep_va", "median"),
        ep_tr_min=("ep_tr", "min"), ep_va_min=("ep_va", "min"),
        ep_tr_max=("ep_tr", "max"), ep_va_max=("ep_va", "max"),
        eq_tr_med=("eq_tr", "median"), eq_va_med=("eq_va", "median"),
        ar_va_med=("ar_va", "median"), mdd_va_med=("mdd_va", "median"),
        to_med=("to_va", "median"), n_valid_med=("n_valid", "median"),
        long_pnl_va=("long_pnl_va", "median"), short_pnl_va=("short_pnl_va", "median"),
    ).reset_index()
    grp.to_csv(os.path.join(LAB, "s6_engine_summary.csv"), index=False)
    print("\n===== engine 汇总（跨相位中位数；ep=EP004已实现Sharpe；eq=权益盯市Sharpe） =====")
    print(grp.sort_values("ep_va_med", ascending=False).round(2).to_string(index=False))
    print("\n===== 仅 2ph 明细 =====")
    print(df[df["two_phase"] == 1][["tf", "factor", "n", "k", "phase", "ep_tr", "ep_va", "eq_tr", "eq_va",
          "ar_va", "mdd_va", "to_va", "n_valid", "long_pnl_va", "short_pnl_va", "fees_va", "fund_va"]].round(2).to_string(index=False))
    print("elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
