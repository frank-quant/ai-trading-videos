# -*- coding: utf-8 -*-
"""修正版因子 IC（多期限）与策略市场 beta / 分年分解。"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import carry_lib as L
import common as C


def xs_ic(score: pd.DataFrame, fwd: pd.DataFrame) -> dict:
    rk_s = score.rank(axis=1, pct=True)
    rk_f = fwd.rank(axis=1, pct=True)
    ok = rk_s.notna().all(axis=1) & rk_f.notna().all(axis=1)
    if ok.sum() < 20:
        return {"n": int(ok.sum()), "ic": np.nan, "t": np.nan}
    a = rk_s.loc[ok].to_numpy()
    b = rk_f.loc[ok].to_numpy()
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    den = np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))
    ic = (a * b).sum(axis=1) / den
    return {"n": int(ok.sum()), "ic": float(ic.mean()),
            "t": float(ic.mean() / ic.std() * np.sqrt(len(ic))) if ic.std() > 0 else np.nan,
            "pos_ratio": float((ic > 0).mean())}


def main():
    m = L.Market("1d")
    op = m.open
    # forward open-to-open returns: 信号 t 收盘 → 入场 open[t+1] → 出场 open[t+1+h]
    fwd = {}
    for h in [1, 5, 10, 14, 20, 28]:
        fwd[h] = op.shift(-(1 + h)) / op.shift(-1) - 1.0
    factors = {}
    for k in [1, 2, 3, 5, 7, 14, 21, 30]:
        factors[f"carry{k}"] = -m.funding(k, "mean")
    for Ld, sk, va in [(1, 0, False), (3, 0, False), (5, 0, False), (7, 0, False), (14, 0, False),
                       (20, 0, False), (60, 0, False), (14, 1, False), (14, 0, True), (20, 0, True)]:
        factors[f"mom{Ld}_sk{sk}{'_v' if va else ''}"] = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20)
    for name, s in factors.items():
        f = m.funding(7, "mean")
    rows = []
    for name, s in factors.items():
        for h in [1, 5, 10, 14, 20, 28]:
            r = xs_ic(s, fwd[h])
            rows.append({"factor": name, "horizon": h, **r})
    ic = pd.DataFrame(rows)
    ic.to_csv(os.path.join(L.WORK, "factor_ic_multi_1d.csv"), index=False, encoding="utf-8-sig")
    print("===== mean IC by horizon (all sample) =====")
    print(ic.pivot(index="factor", columns="horizon", values="ic").round(4).to_string())
    print("\n===== t-stat by horizon =====")
    print(ic.pivot(index="factor", columns="horizon", values="t").round(2).to_string())
    print("\n===== positive-day ratio by horizon =====")
    print(ic.pivot(index="factor", columns="horizon", values="pos_ratio").round(3).to_string())
    print("\n===== carry3 / mom14_sk1_v IC by calendar segment (horizon 14) =====")
    for name in ["carry3", "carry7", "mom14_sk1", "mom20_sk0_v"]:
        s = factors[name]
        for seg, a, b in [("2021", "2021-01-01", "2022-01-01"), ("2022", "2022-01-01", "2023-01-01"),
                          ("2023", "2023-01-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
                          ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-06-30")]:
            r = xs_ic(s.loc[a:b], fwd[14].loc[a:b])
            print(f"  {name:14s} {seg:6s} IC14={r['ic']:.4f} t={r['t']:.2f} pos={r['pos_ratio']:.2f}")

    # ---- 策略 beta / alpha 对 BTC 与等权市场（日收益）----------------------
    specs = [
        ("carry_1_7_10", ("carry", 1, 7, 10)),
        ("carry_2_7_6", ("carry", 2, 7, 6)),
        ("carry_3_7_6", ("carry", 3, 7, 6)),
        ("carry_3_7_8", ("carry", 3, 7, 8)),
        ("carry_7_5_6", ("carry", 7, 5, 6)),
        ("carry_2_14_6", ("carry", 2, 14, 6)),
        ("mom_14_0_False_14_4", ("mom", 14, 0, False, 14, 4)),
        ("mom_20_0_True_7_4", ("mom", 20, 0, True, 7, 4)),
        ("mom_20_0_True_14_4", ("mom", 20, 0, True, 14, 4)),
        ("rev_1_7_8", ("rev", 1, 7, 8)),
    ]
    daily = {}
    for tag, spec in specs:
        if spec[0] == "carry":
            _, k, every, n = spec
            score = -m.funding(k, "mean")
        elif spec[0] == "mom":
            _, Ld, sk, va, every, n = spec
            score = m.mom(Ld, skip_days=sk, vol_adj=va, vol_days=20)
        else:
            _, Ld, every, n = spec
            score = -m.mom(Ld)
        w = L.rebalance(score, every_days=every, n_long=n, n_short=n)
        r = C.evaluate(w, m.open, funding=m.F)
        daily[tag] = r["sim"]["daily"]
    ddf = pd.DataFrame(daily)
    ddf.to_csv(os.path.join(L.WORK, "strategy_daily_returns_1d.csv"), encoding="utf-8-sig")
    btc = m.close["BTC"].pct_change()
    ew = m.close.pct_change().mean(axis=1)
    ddf["BTC"] = btc
    ddf["EW"] = ew
    print("\n===== 市场 beta / alpha（日频，net=F 口径）=====")
    b_rows = []
    for tag in daily:
        for seg, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30"),
                          ("full", "2021-01-01", "2025-06-30")]:
            d = ddf.loc[a:b]
            for mkt in ["BTC", "EW"]:
                x = d[mkt].to_numpy()
                y = d[tag].to_numpy()
                ok = np.isfinite(x) & np.isfinite(y)
                x, y = x[ok], y[ok]
                beta = float(np.cov(x, y)[0, 1] / np.var(x, ddof=1))
                alpha = float((y.mean() - beta * x.mean()) * 365)
                resid = y - (y.mean() - beta * x.mean()) - beta * x
                r2 = float(1 - np.var(resid) / np.var(y)) if np.var(y) > 0 else np.nan
                b_rows.append({"tag": tag, "seg": seg, "mkt": mkt, "beta": beta,
                               "alpha_ann": alpha, "r2": r2,
                               "corr": float(np.corrcoef(x, y)[0, 1]),
                               "ann_ret": float(y.mean() * 365),
                               "ann_vol": float(y.std(ddof=1) * np.sqrt(365))})
    bdf = pd.DataFrame(b_rows)
    bdf.to_csv(os.path.join(L.WORK, "strategy_beta_1d.csv"), index=False, encoding="utf-8-sig")
    print(bdf[bdf.seg == "full"].round(3).to_string(index=False))
    print("\n===== beta on EW (train/valid) =====")
    print(bdf[bdf.mkt == "EW"].pivot(index="tag", columns="seg", values="beta").round(2).to_string())


if __name__ == "__main__":
    main()
