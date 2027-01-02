# -*- coding: utf-8 -*-
"""市场状态过滤器：BTC 趋势 / 已实现波动 / 市场宽度 / 全市场 funding / 回撤。
叠加在动量、carry 与组合基线上；状态仅在基线调仓日更新（与策略调仓同步，避免额外换手）。
"""
import os
import sys
import time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L

COLS = ["tag", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag",
        "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]


# ---------- 基线构建 --------------------------------------------------------
def mom_w(m, cfg):
    Ld, sk, va, every, n = cfg
    return L.rebalance(m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20), every_days=every,
                       n_long=n, n_short=n), [every]


def carry_w(m, cfg):
    k, every, n = cfg
    return L.rebalance(-m.funding(k, "mean"), every_days=every, n_long=n, n_short=n), [every]


def build_base(m, spec):
    typ = spec["type"]
    if typ == "mom":
        w, ev = mom_w(m, spec["cfg"])
    elif typ == "carry":
        w, ev = carry_w(m, spec["cfg"])
    elif typ == "tilt":
        Ld, sk, va = spec["mom"]
        lam, k, every, n = spec["lam"], spec["k"], spec["every"], spec["n"]
        score = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20).rank(axis=1, pct=True) \
            - lam * m.funding(k, "mean").rank(axis=1, pct=True)
        w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
        ev = [every]
    elif typ == "blend":
        wm, evm = mom_w(m, spec["mom"])
        wc, evc = carry_w(m, spec["carry"])
        a = spec["alpha"]
        w = a * wc + (1 - a) * wm
        ev = sorted(set(evm + evc))
    else:
        raise ValueError(typ)
    # 调仓日：每个 sleeve 的 every-1::every；blend 取并集
    idx = m.index
    dates = set()
    for every in ev:
        dates.update(idx[every - 1::every])
    dates = pd.DatetimeIndex(sorted(dates))
    return w, dates


def apply_expo(w, expo, dates, side="both"):
    e = expo.reindex(w.index).astype(float)
    mask = w.index.isin(dates)
    e = e.where(mask).ffill().fillna(1.0)
    return L.apply_exposure(w, e, side=side)


def main():
    m = L.Market("1d")
    t0 = time.time()
    r = m.regime(ma_days=50, vol_days=20, breadth_ma=50, fund_days=7, dd_days=180)
    btc = m.btc

    bases = {
        "B1_blend_a06_c3n8": {"type": "blend", "mom": (14, 0, False, 14, 4), "carry": (3, 7, 8), "alpha": 0.6},
        "B2_blend_a05_c3n6": {"type": "blend", "mom": (14, 0, False, 14, 4), "carry": (3, 7, 6), "alpha": 0.5},
        "B3_blend_m20_c2n6": {"type": "blend", "mom": (20, 0, False, 14, 5), "carry": (2, 7, 6), "alpha": 0.5},
        "B4_tilt_v_k5_l15": {"type": "tilt", "mom": (14, 0, True), "k": 5, "lam": 1.5, "every": 10, "n": 5},
        "B5_tilt_k3_l2_r7n4": {"type": "tilt", "mom": (14, 0, False), "k": 3, "lam": 2.0, "every": 7, "n": 4},
        "B6_mom14r14n4": {"type": "mom", "cfg": (14, 0, False, 14, 4)},
        "B7_carry3r7n6": {"type": "carry", "cfg": (3, 7, 6)},
        "B8_carry1r7n10": {"type": "carry", "cfg": (1, 7, 10)},
        "B9_carry7r5n6": {"type": "carry", "cfg": (7, 5, 6)},
    }
    W = {}
    D = {}
    for name, spec in bases.items():
        W[name], D[name] = build_base(m, spec)

    # ---------- 状态过滤器集合 ---------------------------------------------
    filters = []   # (fname, expo Series, side)

    def add(fname, expo, side="both"):
        filters.append((fname, expo.astype(float), side))

    for n in [50, 100, 200]:
        ab = (btc > r[f"ma{n}"]).astype(float).where(r[f"ma{n}"].notna(), 1.0)
        for g in [0.0, 0.3, 0.5]:
            add(f"trend_ma{n}_low{g}_both", ab.where(ab > 0.5, g), "both")
            add(f"trend_ma{n}_low{g}_long", ab.where(ab > 0.5, g), "long")
            add(f"trend_ma{n}_low{g}_short", ab.where(ab > 0.5, g), "short")
    # 波动状态
    vol = r["btc_vol"]
    for tv in [0.4, 0.6, 0.8]:
        for gmin in [0.3, 0.5]:
            e = (tv / vol).clip(lower=gmin, upper=1.0).fillna(1.0)
            add(f"voltarget_{tv}_min{gmin}", e, "both")
    for v in [0.6, 0.8, 1.0]:
        for g in [0.3, 0.5]:
            e = (vol < v).astype(float).where(vol.notna(), 1.0)
            add(f"vol_high{v}_low{g}", e.where(e > 0.5, g), "both")
    # 宽度
    for ma in [20, 50]:
        ma_panel = m.close.rolling(ma).mean()
        br = (m.close > ma_panel).mean(axis=1)
        br = br.where(ma_panel.notna().any(axis=1))
        for thr in [0.3, 0.4, 0.5]:
            for g in [0.3, 0.5]:
                e = (br > thr).astype(float).where(br.notna(), 1.0)
                add(f"breadth_ma{ma}_thr{thr}_low{g}", e.where(e > 0.5, g), "both")
    # 全市场 funding 水平（年化，7 日均值）
    fm = r["fund_mean"]
    for thr in [0.3, 0.5, 0.8]:
        e = (fm < thr).astype(float).where(fm.notna(), 1.0)
        add(f"fund_high_gt{thr}_low0.3", e.where(e > 0.5, 0.3), "both")
        add(f"fund_high_gt{thr}_long0.3", e.where(e > 0.5, 0.3), "long")
    for thr in [-0.05, 0.0, 0.05]:
        e = (fm > thr).astype(float).where(fm.notna(), 1.0)
        add(f"fund_low_lt{thr}_low0.3", e.where(e > 0.5, 0.3), "both")
    # BTC 回撤
    for d in [0.2, 0.3, 0.4]:
        dd = r["btc_dd"]
        e = (dd > -d).astype(float).where(dd.notna(), 1.0)
        add(f"btcdd_gt-{d}_low0.3", e.where(e > 0.5, 0.3), "both")
    # 组合：趋势 & 波动（更防守）
    vt = (0.6 / vol).clip(lower=0.3, upper=1.0).fillna(1.0)
    for n in [100, 200]:
        ab = (btc > r[f"ma{n}"]).astype(float).where(r[f"ma{n}"].notna(), 1.0)
        e = pd.Series(np.minimum(ab.where(ab > 0.5, 0.3), vt), index=m.index)
        add(f"trend_ma{n}_AND_voltarget06", e, "both")
    print(f"filters: {len(filters)}; bases: {len(W)}; time {time.time()-t0:.1f}s")

    rows = []
    for bname, w in W.items():
        rows.append(L.base_row(w, m, "BASE_" + bname, family="base", base=bname, filt="none", side="none"))
        for fname, expo, side in filters:
            w2 = apply_expo(w, expo, D[bname], side=side)
            rows.append(L.base_row(w2, m, f"{bname}__{fname}", family="regime", base=bname,
                                   filt=fname, side=side))
        print(f"{bname} done {time.time()-t0:.1f}s")
    df = L.save_csv(rows, "regime_1d.csv")
    base = df[df.family == "base"].set_index("base")
    reg = df[df.family == "regime"].copy()
    for col in ["tr_sh", "va_sh", "loss", "to"]:
        reg[f"d_{col}"] = reg[col].values - base.loc[reg["base"], col].values
    agg = reg.groupby("filt").agg(
        tr_sh=("tr_sh", "mean"), va_sh=("va_sh", "mean"), d_tr=("d_tr_sh", "mean"), d_va=("d_va_sh", "mean"),
        tr_min=("d_tr_sh", "min"), va_min=("d_va_sh", "min"), n_base=("base", "nunique"),
        mean_to=("to", "mean"),
    ).sort_values("d_va", ascending=False)
    agg.to_csv(os.path.join(L.WORK, "regime_filter_summary.csv"), encoding="utf-8-sig")
    print("\n===== 过滤器跨基线平均 dSharpe（按 d_valid 排序，top 25）=====")
    print(agg.head(25).round(3).to_string())
    print("\n===== 过滤器跨基线平均 dSharpe（按 d_train 排序，top 25）=====")
    print(agg.sort_values("d_tr", ascending=False).head(25).round(3).to_string())
    for bname in W:
        sub = reg[reg.base == bname].sort_values("loss")
        print(f"\n===== {bname} baseline tr/va {base.loc[bname,'tr_sh']:.2f}/{base.loc[bname,'va_sh']:.2f} | top 8 filters by loss =====")
        print(sub[["filt", "tr_sh", "va_sh", "loss", "tr_mdd", "va_mdd", "to"]].head(8).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
