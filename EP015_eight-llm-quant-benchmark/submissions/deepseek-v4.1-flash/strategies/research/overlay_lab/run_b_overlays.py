# -*- coding: utf-8 -*-
"""实验B：波动率目标、市场状态缩放、回撤熔断、趋势/宽度、BTC beta 诊断。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import lab as L
import common as C

d = L.data("4h")
close = d["close"]
base_W, rank = L.baseline_weights(close, 3, 3, 1.0)
hyst_W = L.lazy_weights(rank, 3, 3, 0.10, 0, 1)
rows = []

for name, W in [("base", base_W), ("hyst_b10", hyst_W)]:
    r = L.evaluate(name, W, d=d, legs=True, extra=True)
    rows.append(r)
    print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    print("   avg gross %.3f | cost/yr tr %.1f%% va %.1f%% | fund/yr tr %.2f%% va %.2f%% | long %.1f%% short %.1f%%" % (
        C.evaluate(W, d["open"], funding=d["fund"])["sim"]["held"].abs().sum(axis=1).mean(),
        r["cost_drag_tr"] * 100, r["cost_drag_va"] * 100, r["fund_drag_tr"] * 100, r["fund_drag_va"] * 100,
        r["long_contrib_yr"] * 100, r["short_contrib_yr"] * 100))

# ---- 诊断：BTC 波动/趋势/宽度分布与基线 beta
close_d = close.groupby(close.index.floor("D")).last()
btc_r = close_d["BTC"].pct_change()
btc_vol20 = btc_r.rolling(20).std() * np.sqrt(365.0)
print("\nBTC 20d ann vol quantiles:", np.round(btc_vol20.quantile([0.1, 0.25, 0.5, 0.75, 0.9]).to_numpy(), 3))
ma200 = close_d["BTC"].rolling(200).mean()
print("BTC>MA200 fraction:", round(float((close_d["BTC"] > ma200).mean()), 3))
ma50 = close_d.rolling(50).mean()
breadth = (close_d > ma50).mean(axis=1)
print("breadth quantiles:", np.round(breadth.quantile([0.1, 0.25, 0.5, 0.75, 0.9]).to_numpy(), 3))


def beta_stats(sim, label):
    s = sim["daily"]
    out = {}
    for tag, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30")]:
        x = btc_r.copy()
        x.index = x.index.tz_convert("UTC") if x.index.tz is not None else x.index
        df = pd.concat([s.rename("s"), x.rename("b")], axis=1).loc[
            pd.Timestamp(a, tz="UTC"):pd.Timestamp(b, tz="UTC")].dropna()
        beta = float(np.cov(df["s"], df["b"])[0, 1] / np.var(df["b"], ddof=1))
        corr = float(df["s"].corr(df["b"]))
        out[tag + "_beta"] = beta
        out[tag + "_corr"] = corr
    return out


for name, W in [("base", base_W), ("hyst_b10", hyst_W)]:
    sim = C.evaluate(W, d["open"], funding=d["fund"])["sim"]
    print(name, {k: round(v, 3) for k, v in beta_stats(sim, name).items()})

# ---------------- B1: 组合层波动率目标（基于自身已实现收益，只缩不加）
print("\n== B1: 组合波动率目标（base_W / hyst_W，目标年化波动，smax=1）==")
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    gdaily = C.simulate(W, d["open"], fee=0.0, funding=None)["daily"]
    for tgt in [0.15, 0.20, 0.25, 0.30, 0.35, 0.40]:
        for lb in [20, 30, 60]:
            W2 = L.vol_target_weights(W, gdaily, tgt, lookback=lb, smin=0.25, smax=1.0)
            r = L.evaluate(f"{name}_vt{tgt:.2f}_lb{lb}", W2, d=d)
            rows.append(r)
            print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

# ---------------- B2: 市场（BTC）波动 regime 缩放
print("\n== B2: BTC 20d 波动 regime（高波降仓）==")
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    for thr in [0.45, 0.55, 0.65, 0.75, 0.85, 1.00]:
        for low in [0.3, 0.5, 0.7]:
            s = pd.Series(1.0, index=close_d.index)
            s[btc_vol20.shift(1) > thr] = low
            W2 = L.apply_daily_scale(W, s)
            r = L.evaluate(f"{name}_btcvol{thr:.2f}_x{low:.1f}", W2, d=d)
            rows.append(r)
            print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

# ---------------- B3: BTC 趋势 regime（仅缩放，不改变方向）
print("\n== B3: BTC 200d 趋势 regime 缩放 ==")
up_raw = (close_d["BTC"] > ma200)
up = up_raw.shift(1)
up_valid = ma200.shift(1).notna()
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    for s_up, s_dn in [(1.0, 0.5), (0.5, 1.0), (1.0, 0.7), (0.7, 1.0), (1.0, 0.3), (0.3, 1.0)]:
        s = pd.Series(1.0, index=close_d.index)
        s[(up == True) & up_valid] = s_up
        s[(up == False) & up_valid] = s_dn
        s = s.fillna(1.0)
        W2 = L.apply_daily_scale(W, s)
        r = L.evaluate(f"{name}_trend_up{s_up}_dn{s_dn}", W2, d=d)
        rows.append(r)
        print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

# ---------------- B4: 市场宽度 regime 缩放
print("\n== B4: 市场宽度 (20币>50dMA占比) 缩放 ==")
br = breadth.shift(1)
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    for lo in [0.20, 0.30]:
        for hi in [0.70, 0.80]:
            for low in [0.3, 0.5]:
                s = pd.Series(1.0, index=close_d.index)
                s[(br < lo) | (br > hi)] = low
                W2 = L.apply_daily_scale(W, s)
                r = L.evaluate(f"{name}_breadth{lo:.2f}-{hi:.2f}_x{low:.1f}", W2, d=d)
                rows.append(r)
                print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

# ---------------- B5: 组合回撤熔断（递归）
print("\n== B5: 组合回撤熔断 ==")
for name, W in [("base", base_W), ("hyst", hyst_W)]:
    # cooldown mode
    for th in [0.08, 0.10, 0.12, 0.15, 0.20]:
        for red in [0.0, 0.5]:
            for cd in [30, 60, 90]:
                sim = L.simulate_dynamic(W, d=d, dd_thresh=th, dd_reduce=red, dd_cooldown=cd)
                r = L.evaluate_sim(f"{name}_dd{th:.2f}_red{red:.1f}_cd{cd}", sim, d=d)
                rows.append(r)
                print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))
    # recover mode
    for th in [0.10, 0.15, 0.20]:
        for rec in [0.02, 0.05]:
            sim = L.simulate_dynamic(W, d=d, dd_thresh=th, dd_reduce=0.5, dd_recover=rec)
            r = L.evaluate_sim(f"{name}_dd{th:.2f}_rec{rec:.2f}", sim, d=d)
            rows.append(r)
            print(L.fmt(r), "| yearly:", " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L.SEGMENTS))

df = L.save(rows, "exp_b_overlays.csv")
print("\nsaved", len(df), "rows")
print("\n== top 20 by loss ==")
print(df.sort_values("loss").head(20)[["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_yr"]].to_string(index=False))
