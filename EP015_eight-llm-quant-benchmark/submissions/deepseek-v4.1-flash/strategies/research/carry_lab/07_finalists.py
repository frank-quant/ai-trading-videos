# -*- coding: utf-8 -*-
"""最终候选：完整指标、funding 对齐敏感性、费用敏感性、分年、多空归因、beta、block bootstrap。
并导出推荐配置的目标权重供 lead 移植核对。"""
import os
import sys
import time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C

WORK = L.WORK
TZ = "UTC"


def dt(s):
    return pd.Timestamp(s, tz=TZ)


def sh_seg(daily, a, b):
    s = daily.loc[(daily.index >= dt(a)) & (daily.index < dt(b))]
    if len(s) < 30 or s.std() == 0:
        return 0.0
    return float(s.mean() / s.std() * np.sqrt(365.0))


def ann_ret(daily, a, b):
    s = daily.loc[(daily.index >= dt(a)) & (daily.index < dt(b))]
    if len(s) == 0:
        return 0.0
    eq = (1 + s).cumprod()
    return float(eq.iloc[-1] ** (365.0 / len(s)) - 1.0)


def mdd_seg(daily, a, b):
    s = daily.loc[(daily.index >= dt(a)) & (daily.index < dt(b))]
    eq = (1 + s).cumprod()
    return float((eq / eq.cummax() - 1.0).min())


# ---------- 基线/状态构造（与 06 一致）--------------------------------------
def build_base(m, spec):
    typ = spec["type"]
    if typ == "mom":
        Ld, sk, va, every, n = spec["cfg"]
        w = L.rebalance(m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20), every_days=every,
                        n_long=n, n_short=n)
        ev = [every]
    elif typ == "carry":
        k, every, n = spec["cfg"]
        w = L.rebalance(-m.funding(k, "mean"), every_days=every, n_long=n, n_short=n)
        ev = [every]
    elif typ == "tilt":
        Ld, sk, va = spec["mom"]
        score = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20).rank(axis=1, pct=True) \
            - spec["lam"] * m.funding(spec["k"], "mean").rank(axis=1, pct=True)
        w = L.rebalance(score, every_days=spec["every"], n_long=spec["n"], n_short=spec["n"])
        ev = [spec["every"]]
    elif typ == "blend":
        Ld, sk, va, every, n = spec["mom"]
        wm = L.rebalance(m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20), every_days=every,
                         n_long=n, n_short=n)
        k, everyc, nc = spec["carry"]
        wc = L.rebalance(-m.funding(k, "mean"), every_days=everyc, n_long=nc, n_short=nc)
        a = spec["alpha"]
        w = a * wc + (1 - a) * wm
        ev = sorted(set([every, everyc]))
    else:
        raise ValueError(typ)
    dates = set()
    for every in ev:
        dates.update(m.index[every - 1::every])
    return w, pd.DatetimeIndex(sorted(dates))


def overlay(m, kind, **kw):
    """返回 t 收盘可知的敞口序列 g (0..1) 或 (g, side)。"""
    btc = m.btc
    if kind == "none":
        return pd.Series(1.0, index=m.index), "both"
    if kind == "trend":
        n, g = kw.get("n", 200), kw.get("g", 0.3)
        ma = btc.rolling(n).mean()
        ab = (btc > ma).astype(float).where(ma.notna(), 1.0)
        return ab.where(ab > 0.5, g), "both"
    if kind == "voltarget":
        tv, gmin, vd = kw.get("tv", 0.6), kw.get("gmin", 0.5), kw.get("vd", 20)
        vol = btc.pct_change().rolling(vd).std() * np.sqrt(365.0)
        return (tv / vol).clip(gmin, 1.0).fillna(1.0), "both"
    if kind == "volhigh":
        v, g = kw.get("v", 0.6), kw.get("g", 0.3)
        vol = btc.pct_change().rolling(20).std() * np.sqrt(365.0)
        e = (vol < v).astype(float).where(vol.notna(), 1.0)
        return e.where(e > 0.5, g), "both"
    if kind == "trend_vol":
        n, g, tv, gmin = kw.get("n", 200), kw.get("g", 0.3), kw.get("tv", 0.6), kw.get("gmin", 0.5)
        ma = btc.rolling(n).mean()
        ab = (btc > ma).astype(float).where(ma.notna(), 1.0)
        vol = btc.pct_change().rolling(20).std() * np.sqrt(365.0)
        vt = (tv / vol).clip(gmin, 1.0).fillna(1.0)
        return pd.Series(np.minimum(ab.where(ab > 0.5, g), vt), index=m.index), "both"
    if kind == "dd":
        d, g = kw.get("d", 0.3), kw.get("g", 0.3)
        dd = btc / btc.rolling(180).max() - 1.0
        e = (dd > -d).astype(float).where(dd.notna(), 1.0)
        return e.where(e > 0.5, g), "both"
    if kind == "trend_dd_vol":
        g, tv, gmin = kw.get("g", 0.3), kw.get("tv", 0.6), kw.get("gmin", 0.5)
        d = kw.get("d", 0.30)
        ma = btc.rolling(200).mean()
        ab = pd.Series(1.0, index=m.index)
        ab[(ma.notna()) & (btc <= ma)] = g
        vol = btc.pct_change().rolling(20).std() * np.sqrt(365.0)
        vt = (tv / vol).clip(gmin, 1.0).fillna(1.0)
        dd = btc / btc.rolling(180).max() - 1.0
        ddg = pd.Series(1.0, index=m.index)
        ddg[(dd.notna()) & (dd <= -d)] = g
        return pd.Series(np.minimum(np.minimum(ab, vt), ddg), index=m.index), "both"
    raise ValueError(kind)


def apply_overlay(w, dates, expo, side="both"):
    e = expo.reindex(w.index).astype(float)
    mask = w.index.isin(dates)
    e = e.where(mask).ffill().fillna(1.0)
    return L.apply_exposure(w, e, side=side)


def block_bootstrap_sharpe(daily, block=14, n=2000, seed=42):
    x = np.asarray(daily, dtype=float)
    T = len(x)
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(T / block))
    starts = rng.integers(0, T, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % T
    samp = x[idx.reshape(n, -1)][:, :T]
    mu = samp.mean(1)
    sd = samp.std(1, ddof=1)
    sr = mu / sd * np.sqrt(365.0)
    return float(sr.mean()), float(np.quantile(sr, 0.025)), float(np.quantile(sr, 0.975)), float((sr > 0).mean())


def leg_series(w, m, fund):
    """返回 long/short 价格与 funding 腿的逐日贡献（net of fee 分解为 px + funding - cost）。"""
    held = w.shift(1).fillna(0.0)
    px = m.open.copy()
    ret = px.pct_change().shift(-1)
    ret = ret.where(px.notna().shift(-1) & px.notna())
    long_px = (held.clip(lower=0) * ret).sum(axis=1).fillna(0)
    short_px = (held.clip(upper=0) * ret).sum(axis=1).fillna(0)
    f = fund.reindex(index=held.index, columns=held.columns).fillna(0.0)
    # 净 funding 贡献 = -held*f（正=收到）
    fund_net = -(held * f).sum(axis=1)
    long_fund = -(held.clip(lower=0) * f).sum(axis=1)
    short_fund = -(held.clip(upper=0) * f).sum(axis=1)
    cost = held.diff().fillna(held.iloc[0] if len(held) else 0.0).abs().sum(axis=1) * C.FEE
    day = lambda s: s.groupby(s.index.floor("D")).sum()
    return {"long_px": day(long_px), "short_px": day(short_px), "fund_net": day(fund_net),
            "long_fund": day(long_fund), "short_fund": day(short_fund), "cost": day(cost)}


def beta_alpha(daily, bench, a, b):
    d = pd.concat([daily.rename("s"), bench.rename("b")], axis=1).loc[a:b].dropna()
    if len(d) < 30:
        return np.nan, np.nan, np.nan
    beta = float(np.cov(d.b, d.s)[0, 1] / np.var(d.b, ddof=1))
    alpha = float((d.s.mean() - beta * d.b.mean()) * 365)
    resid = d.s - d.s.mean() - beta * (d.b - d.b.mean())
    r2 = float(1 - resid.var() / d.s.var())
    return beta, alpha, r2


def main():
    m = L.Market("1d")
    btc_ret = m.close["BTC"].pct_change()
    ew_ret = m.close.pct_change().mean(axis=1)

    FIN = {
        # name: (base spec, overlay kwargs)
        "F1_blend_m14_c3n8_a0.5": (dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 8), alpha=0.5), None),
        "F2_blend_m14_c3n6_a0.5": (dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 6), alpha=0.5), None),
        "F3_blend_m20_c2n6_a0.5": (dict(type="blend", mom=(20, 0, False, 14, 5), carry=(2, 7, 6), alpha=0.5), None),
        "F4_blend_m14_c3n6_a0.5_trendvol": (dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 6), alpha=0.5),
                                            dict(kind="trend_vol", n=200, g=0.3, tv=0.6, gmin=0.5)),
        "F5_blend_m14_c3n8_a0.6_trendvol": (dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 8), alpha=0.6),
                                            dict(kind="trend_vol", n=200, g=0.3, tv=0.6, gmin=0.5)),
        "F6_blend_m14_c3n8_a0.5_dd": (dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 8), alpha=0.5),
                                      dict(kind="dd", d=0.30, g=0.3)),
        "F7_blend_m14_c3n8_a0.5_trendddvol": (dict(type="blend", mom=(14, 0, False, 14, 4), carry=(3, 7, 8), alpha=0.5),
                                              dict(kind="trend_dd_vol", g=0.3, tv=0.6, gmin=0.5)),
        "F8_tilt_L14v_k5_l1.5_r10n5": (dict(type="tilt", mom=(14, 0, True), k=5, lam=1.5, every=10, n=5), None),
        "F9_tilt_L14v_k5_l0.75_r7n5": (dict(type="tilt", mom=(14, 0, True), k=5, lam=0.75, every=7, n=5), None),
        "F10_tilt_L20v_k7_l1.5_r3n5": (dict(type="tilt", mom=(20, 0, True), k=7, lam=1.5, every=3, n=5), None),
        "F11_tilt_L14v_k5_l1.5_r10n5_trendvol": (dict(type="tilt", mom=(14, 0, True), k=5, lam=1.5, every=10, n=5),
                                                  dict(kind="trend_vol", n=200, g=0.3, tv=0.6, gmin=0.5)),
        "F12_mom14r14n4": (dict(type="mom", cfg=(14, 0, False, 14, 4)), None),
        "F13_carry_k3r7n6": (dict(type="carry", cfg=(3, 7, 6)), None),
        "F14_carry_k1r7n10": (dict(type="carry", cfg=(1, 7, 10)), None),
    }

    rows = []
    yearly = []
    fees = []
    boot = []
    daily_store = {}
    weights_rec = {}
    t0 = time.time()
    for name, (spec, ov) in FIN.items():
        w, dates = build_base(m, spec)
        if ov is not None:
            expo, side = overlay(m, **ov)
            w = apply_overlay(w, dates, expo, side)
        r = C.evaluate(w, m.open, fee=C.FEE, funding=m.F)
        daily = r["sim"]["daily"]
        daily_store[name] = daily
        rH = C.evaluate(w, m.open, fee=C.FEE, funding=m.H)
        rNF = C.evaluate(w, m.open, fee=C.FEE, funding=None)
        rPF = C.evaluate(w, m.open, fee=0.0, funding=m.F)
        rPFH = C.evaluate(w, m.open, fee=0.0, funding=m.H)
        rPFNF = C.evaluate(w, m.open, fee=0.0, funding=None)
        row = {
            "name": name,
            "tr_sh": r["train"]["sharpe"], "va_sh": r["valid"]["sharpe"], "loss": r["loss"],
            "tr_ar": r["train"]["ann_return"], "va_ar": r["valid"]["ann_return"],
            "tr_mdd": r["train"]["max_drawdown"], "va_mdd": r["valid"]["max_drawdown"],
            "tr_sortino": r["train"]["sortino"], "va_sortino": r["valid"]["sortino"],
            "tr_calmar": r["train"]["calmar"], "va_calmar": r["valid"]["calmar"],
            "to": r["turnover_per_year"], "fee_drag": r["turnover_per_year"] * C.FEE,
            "tr_sh_H": rH["train"]["sharpe"], "va_sh_H": rH["valid"]["sharpe"],
            "tr_sh_noFund": rNF["train"]["sharpe"], "va_sh_noFund": rNF["valid"]["sharpe"],
            "tr_sh_prefee": rPF["train"]["sharpe"], "va_sh_prefee": rPF["valid"]["sharpe"],
            "tr_sh_prefee_H": rPFH["train"]["sharpe"], "va_sh_prefee_H": rPFH["valid"]["sharpe"],
            "tr_sh_prefee_noFund": rPFNF["train"]["sharpe"], "va_sh_prefee_noFund": rPFNF["valid"]["sharpe"],
            "tr_ar_prefee": rPF["train"]["ann_return"], "va_ar_prefee": rPF["valid"]["ann_return"],
            "tr_mdd_prefee": rPF["train"]["max_drawdown"], "va_mdd_prefee": rPF["valid"]["max_drawdown"],
            "sh_2021": sh_seg(daily, "2021-01-01", "2022-01-01"),
            "sh_2022": sh_seg(daily, "2022-01-01", "2023-01-01"),
            "sh_2023": sh_seg(daily, "2023-01-01", "2024-01-01"),
            "sh_2024H1": sh_seg(daily, "2024-01-01", "2024-07-01"),
            "sh_2024H2": sh_seg(daily, "2024-07-01", "2025-01-01"),
            "sh_2025H1": sh_seg(daily, "2025-01-01", "2025-06-30"),
            "sh_2022_24H1": sh_seg(daily, "2022-01-01", "2024-07-01"),
            "ret_2022": ann_ret(daily, "2022-01-01", "2023-01-01"),
            "mdd_2022": mdd_seg(daily, "2022-01-01", "2023-01-01"),
            "sh_full": sh_seg(daily, "2021-01-01", "2025-06-30"),
            "ret_full": ann_ret(daily, "2021-01-01", "2025-06-30"),
            "mdd_full": mdd_seg(daily, "2021-01-01", "2025-06-30"),
            "avg_positions": float((w.abs() > 1e-12).sum(axis=1).mean()),
            "avg_gross": float(w.abs().sum(axis=1).mean()),
            "max_weight": float(w.abs().max().max()),
        }
        # beta/alpha
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30"),
                          ("full", "2021-01-01", "2025-06-30")]:
            for mkt, bench in [("BTC", btc_ret), ("EW", ew_ret)]:
                be, al, r2 = beta_alpha(daily, bench, a, b)
                row[f"beta_{mkt}_{seg}"] = be
                row[f"alpha_{mkt}_{seg}"] = al
                row[f"r2_{mkt}_{seg}"] = r2
        # 分年
        for nm, a, b in L.PERIODS:
            yearly.append({"name": name, "period": nm,
                           "sharpe": sh_seg(daily, a, b), "ann_ret": ann_ret(daily, a, b),
                           "mdd": mdd_seg(daily, a, b)})
        # 费用敏感（每侧 fee）
        for fee in [0.0, 0.0003, 0.0006, 0.0010, 0.0015, 0.0025]:
            rr = C.evaluate(w, m.open, fee=fee, funding=m.F)
            fees.append({"name": name, "fee_side_bps": fee * 1e4,
                         "tr_sh": rr["train"]["sharpe"], "va_sh": rr["valid"]["sharpe"],
                         "tr_ar": rr["train"]["ann_return"], "va_ar": rr["valid"]["ann_return"],
                         "loss": rr["loss"]})
        # bootstrap
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30"),
                          ("full", "2021-01-01", "2025-06-30")]:
            s = daily.loc[(daily.index >= dt(a)) & (daily.index < dt(b))]
            mu, lo, hi, pos = block_bootstrap_sharpe(s, block=14, n=2000, seed=42)
            boot.append({"name": name, "seg": seg, "boot_mean": mu, "ci95_lo": lo, "ci95_hi": hi,
                         "p_positive": pos, "n_days": len(s)})
        # 归因（F 口径，逐日腿）
        legs = leg_series(w, m, m.F)
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30")]:
            for col in ["long_px", "short_px", "long_fund", "short_fund", "fund_net", "cost"]:
                row[f"{seg}_{col}"] = float(legs[col].loc[a:b].sum())
            row[f"{seg}_net_legacy"] = float(r["sim"]["bar_pnl"].loc[a:b].sum())
        rows.append(row)
        if name.startswith(("F1_", "F2_", "F4_", "F8_", "F11_")):
            weights_rec[name] = w
        print(f"{name:42s} tr {row['tr_sh']:5.2f} va {row['va_sh']:5.2f} | H {row['tr_sh_H']:5.2f}/{row['va_sh_H']:5.2f} | "
              f"prefee {row['tr_sh_prefee']:5.2f}/{row['va_sh_prefee']:5.2f} | AR {row['tr_ar']*100:5.1f}/{row['va_ar']*100:5.1f}% "
              f"MDD {row['tr_mdd']*100:5.1f}/{row['va_mdd']*100:5.1f}% TO {row['to']:4.1f} betaEW {row['beta_EW_full']:+.2f}  ({time.time()-t0:.1f}s)")

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(WORK, "finalists_1d.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(yearly).to_csv(os.path.join(WORK, "finalists_yearly.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(fees).to_csv(os.path.join(WORK, "finalists_feesens.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(boot).to_csv(os.path.join(WORK, "finalists_bootstrap.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(daily_store).to_csv(os.path.join(WORK, "finalists_daily_returns.csv"), encoding="utf-8-sig")
    for k, w in weights_rec.items():
        w.to_csv(os.path.join(WORK, f"weights_{k}.csv"), encoding="utf-8-sig")

    cols = ["name", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to", "fee_drag",
            "tr_sh_H", "va_sh_H", "tr_sh_noFund", "va_sh_noFund", "tr_sh_prefee", "va_sh_prefee",
            "sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1", "sh_2022_24H1",
            "beta_EW_full", "alpha_EW_full"]
    print("\n===== FINALISTS TABLE (F 口径；prefee=零交易费但含 funding) =====")
    print(df[cols].to_string(index=False, float_format=lambda x: f"{x:.2f}"))
    print("\n===== 分年 Sharpe =====")
    print(pd.DataFrame(yearly).pivot(index="name", columns="period", values="sharpe").round(2).to_string())
    print("\n===== 分年 收益 / MDD =====")
    ydf = pd.DataFrame(yearly)
    print("ann_ret:")
    print(ydf.pivot(index="name", columns="period", values="ann_ret").round(2).to_string())
    print("mdd:")
    print(ydf.pivot(index="name", columns="period", values="mdd").round(2).to_string())
    print("\n===== 费用敏感（每侧 bps → train/valid Sharpe）=====")
    fdf = pd.DataFrame(fees)
    print(fdf.pivot(index="name", columns="fee_side_bps", values="tr_sh").round(2).to_string())
    print(fdf.pivot(index="name", columns="fee_side_bps", values="va_sh").round(2).to_string())
    print("\n===== 归因（累计贡献，tr/va）=====")
    ac = ["name", "train_long_px", "train_short_px", "train_long_fund", "train_short_fund",
          "train_fund_net", "train_cost", "train_net_legacy",
          "valid_long_px", "valid_short_px", "valid_long_fund", "valid_short_fund",
          "valid_fund_net", "valid_cost", "valid_net_legacy"]
    print(df[ac].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print("\n===== bootstrap 95% CI =====")
    print(pd.DataFrame(boot).to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    print(f"\ntotal {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
