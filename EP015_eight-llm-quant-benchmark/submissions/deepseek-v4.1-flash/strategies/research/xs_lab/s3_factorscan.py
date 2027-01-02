# -*- coding: utf-8 -*-
"""Stage 2：单因子/复合因子大范围扫描（4h 与 1d；每日/每周/双周调仓；含 funding）。

每个候选：等权多空，n_long=n_short=4，gross=1.0，long_share=0.5，按 20 币横截面百分位排名
选 top4 / bottom4；目标权重在调仓信号 bar 收盘确定，下一 bar 开盘执行。
记录 common.evaluate 口径全部指标，供后续淘汰/稳健性分析。
"""
import os
import sys
import time
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LAB)
import xslib as X

pd.set_option("display.width", 260)
pd.set_option("display.max_columns", 80)


def clean(s):
    return s.replace([np.inf, -np.inf], np.nan)


def cs_comp(parts, mode="rank"):
    """把多个因子合成：每行横截面 rank 平均或 z 平均。"""
    if mode == "rank":
        vals = [X.cs_rank(clean(p)) for p in parts]
    else:
        vals = [X.cs_z(clean(p), 3.0) for p in parts]
    out = vals[0].copy()
    for v in vals[1:]:
        out = out.add(v, fill_value=0.0)
    return out / len(vals)


def factor_iter(tf):
    """yield (fname, family, params_dict, score)。"""
    # 1) 原始动量
    for L in [1, 2, 3, 5, 7, 10, 14, 20, 30, 45, 60, 90]:
        for s in [0, 1, 3, 7]:
            if s >= L:
                continue
            yield (f"mom_L{L}_s{s}", "mom", {"L": L, "skip": s}, clean(X.score_mom(tf, L, s)))
    # 2) 波动率调整动量
    for L in [2, 3, 5, 7, 10, 14, 20, 30, 45, 60, 90]:
        for s in [0, 1, 3, 7]:
            if s >= L:
                continue
            for vw in [20, 30, 60]:
                yield (f"momv_L{L}_s{s}_v{vw}", "momv", {"L": L, "skip": s, "volwin": vw},
                       clean(X.score_mom_vol(tf, L, s, vw)))
    # 3) ATR 调整动量
    for L in [7, 14, 20, 30, 45, 60, 90]:
        for s in [0, 1, 3]:
            if s >= L:
                continue
            for aw in [14, 30]:
                yield (f"momatr_L{L}_s{s}_a{aw}", "momatr", {"L": L, "skip": s, "atrwin": aw},
                       clean(X.score_mom_atr(tf, L, s, aw)))
    # 4) 残差动量
    for L in [10, 14, 20, 30, 45, 60]:
        for s in [0, 1, 3]:
            for bw in [30, 60]:
                for va in [False, True]:
                    yield (f"resid_L{L}_s{s}_b{bw}_va{int(va)}", "resid",
                           {"L": L, "skip": s, "beta_win": bw, "vol_adj": va},
                           clean(X.score_residual_mom(tf, L, bw, s, market="BTC", vol_adj=va)))
    # 5) 低波动 / beta
    for w in [5, 10, 20, 30, 45, 60, 90]:
        v = clean(X.score_vol(tf, w))
        yield (f"lowvol_w{w}", "lowvol", {"win": w, "sign": -1}, -v)
        yield (f"highvol_w{w}", "lowvol", {"win": w, "sign": 1}, v)
    for w in [20, 30, 60, 90]:
        for mk in ["BTC", "mean"]:
            b = clean(X.score_beta(tf, w, mk))
            yield (f"lowbeta_{mk}_w{w}", "beta", {"win": w, "market": mk, "sign": -1}, -b)
            yield (f"highbeta_{mk}_w{w}", "beta", {"win": w, "market": mk, "sign": 1}, b)
    # 6) 高低点位置
    for w in [5, 10, 20, 30, 45, 60]:
        p = clean(X.score_range_pos(tf, w))
        yield (f"range_hi_w{w}", "range", {"win": w, "sign": 1}, p)
        yield (f"range_lo_w{w}", "range", {"win": w, "sign": -1}, -p)
    # 7) 成交量变化
    for s in [1, 3, 5, 10]:
        for l in [10, 20, 30, 60]:
            if s >= l:
                continue
            v = clean(X.score_volume(tf, s, l))
            yield (f"volchg_s{s}_l{l}", "volume", {"short": s, "long": l, "sign": 1}, v)
            yield (f"volchg_neg_s{s}_l{l}", "volume", {"short": s, "long": l, "sign": -1}, -v)
    # 8) 流动性 / 成交额
    for w in [10, 20, 30, 60]:
        dv = clean(X.score_dollar_volume(tf, w))
        yield (f"dollarvol_hi_w{w}", "liquidity", {"win": w, "sign": 1}, dv)
        yield (f"dollarvol_lo_w{w}", "liquidity", {"win": w, "sign": -1}, -dv)
        am = clean(X.score_amihud(tf, w))
        yield (f"amihud_hi_w{w}", "liquidity", {"win": w, "sign": 1}, am)
        yield (f"amihud_lo_w{w}", "liquidity", {"win": w, "sign": -1}, -am)
    # 9) 偏度 / 极端收益 / 反转
    for w in [5, 10, 20, 30, 45, 60]:
        sk = clean(X.score_skew(tf, w))
        yield (f"skew_hi_w{w}", "skew", {"win": w, "sign": 1}, sk)
        yield (f"skew_lo_w{w}", "skew", {"win": w, "sign": -1}, -sk)
        mx = clean(X.score_maxret(tf, w))
        yield (f"maxret_hi_w{w}", "maxret", {"win": w, "sign": 1}, mx)
        yield (f"maxret_lo_w{w}", "maxret", {"win": w, "sign": -1}, -mx)
    for w in [1, 2, 3, 5, 7, 10]:
        rev = clean(-X.score_mom(tf, w, 0))
        yield (f"rev_w{w}", "reversal", {"win": w}, rev)
    # 10) 资金费率 carry / 动量
    for w in [1, 3, 7, 14, 30]:
        f = clean(X.score_funding(tf, w, mode="z"))  # 默认已是 -z (高 funding 低分)
        yield (f"fundcarry_w{w}", "funding", {"win": w, "sign": -1}, f)
        yield (f"fundmom_w{w}", "funding", {"win": w, "sign": 1}, -f)
    # 11) 复合因子
    def m(L, s=0, vw=20):
        return clean(X.score_mom_vol(tf, L, s, vw))
    def raw(L, s=0):
        return clean(X.score_mom(tf, L, s))
    vol30 = clean(X.score_vol(tf, 30))
    vol60 = clean(X.score_vol(tf, 60))
    carry7 = clean(X.score_funding(tf, 7, "z"))
    range20 = clean(X.score_range_pos(tf, 20))
    volchg = clean(X.score_volume(tf, 5, 30))
    resid20 = clean(X.score_residual_mom(tf, 20, 60, 0, "BTC", False))
    comps = {
        "comp_momv20_vol30": [m(20), -vol30],
        "comp_momv20_vol60": [m(20), -vol60],
        "comp_momv20_momv60": [m(20), m(60)],
        "comp_momv20_momv7": [m(20), m(7)],
        "comp_momv20_momv60_vol30": [m(20), m(60), -vol30],
        "comp_momv20_carry7": [m(20), carry7],
        "comp_momv20_rev2": [m(20), -raw(2)],
        "comp_momv20_range20": [m(20), range20],
        "comp_momv20_volchg": [m(20), volchg],
        "comp_momv20_resid20": [m(20), resid20],
        "comp_3mom": [m(7), m(20), m(60)],
        "comp_momvol_carry": [m(20), -vol30, carry7],
        "comp_lowvol_carry": [-vol30, carry7],
        "comp_resid_momv": [resid20, m(20)],
        "comp_momv20_vol30_carry7": [m(20), -vol30, carry7],
    }
    for nm, parts in comps.items():
        yield (nm + "_r", "composite", {"parts": nm, "mode": "rank"}, cs_comp(parts, "rank"))
        yield (nm + "_z", "composite", {"parts": nm, "mode": "z"}, cs_comp(parts, "z"))


def main():
    t0 = time.time()
    all_rows = []
    for tf in ["1d", "4h"]:
        rows = []
        nf = 0
        for fname, family, params, score in factor_iter(tf):
            nf += 1
            score = score.replace([np.inf, -np.inf], np.nan)
            rk = X.cs_rank(score)
            tgt = X.target_weights(rk, 4, 4, gross=1.0, long_share=0.5, weighting="equal")
            for k in [1, 7, 14]:
                mask = X.schedule_mask(tgt.index, tf, k)
                w = X.apply_schedule(tgt, mask)
                res = X.evaluate(w, tf, funding_on=True, entry_lag=1)
                row = X.flatten(res, f"{tf}_{fname}_d{k}")
                row.update({"tf": tf, "family": family, "factor": fname, "reb_days": k,
                            "n_long": 4, "n_short": 4, "weighting": "equal"})
                row.update({f"p_{a}": b for a, b in params.items() if not isinstance(b, (list, dict))})
                rows.append(row)
            if nf % 40 == 0:
                print(f"[{tf}] {nf} factors, {len(rows)} configs, elapsed {time.time()-t0:.0f}s", flush=True)
        df = pd.DataFrame(rows)
        df["pos_year"] = sum((df[f"sh_{p}"] > 0).astype(int) for p in ["2021", "2022", "2023", "2024H1", "2024H2", "2025H1"])
        df["min_tv"] = df[["tr_sh", "va_sh"]].min(axis=1)
        df["robust"] = df["min_tv"] + 0.1 * df["pos_year"]
        df.to_csv(os.path.join(LAB, f"s3_scan_{tf}.csv"), index=False)
        all_rows.append(df)
        print(f"\n===== {tf}: {nf} factors / {len(df)} configs =====", flush=True)
        show_cols = ["name", "family", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "va_mdd", "to",
                     "sh_gross0_fund0_va", "sh_nofee_fund_va", "sh_2021", "sh_2022", "sh_2023",
                     "sh_2024H1", "sh_2024H2", "sh_2025H1", "L_sh_va", "S_sh_va"]
        top = df.sort_values("loss").head(30)
        print("--- top 30 by EP004 loss ---")
        print(top[show_cols].round(2).to_string(index=False))
        print("--- top 15 by valid Sharpe ---")
        print(df.sort_values("va_sh", ascending=False).head(15)[show_cols].round(2).to_string(index=False))
        print("--- top 20 by robust (min(train,valid)+0.1*positive years) ---")
        print(df.sort_values("robust", ascending=False).head(20)[show_cols + ["pos_year"]].round(2).to_string(index=False))
        print("--- family best (by max min_tv) ---")
        fam = df.sort_values("min_tv", ascending=False).drop_duplicates("family")
        print(fam[["family", "name", "tr_sh", "va_sh", "loss", "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1", "to"]].round(2).to_string(index=False))
        print(f"elapsed {time.time()-t0:.0f}s\n", flush=True)
    full = pd.concat(all_rows, ignore_index=True)
    full.to_csv(os.path.join(LAB, "s3_scan_all.csv"), index=False)
    print("TOTAL configs evaluated:", len(full), "elapsed", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
