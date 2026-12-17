# -*- coding: utf-8 -*-
"""Exploratory data analysis on TRAIN period only (< 2024-07-01 UTC)."""
import glob
import os
import numpy as np
import pandas as pd

DATADIR = "/freqtrade/user_data/data/binance/futures"
PAIRS = [f"{s}/USDT:USDT" for s in (
    "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE"
).split()]
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")


def fn(pair):
    return pair.replace("/", "_").replace(":", "_")


def load_df(pair, tf, kind="futures"):
    path = f"{DATADIR}/{fn(pair)}-{tf}-{kind}.feather"
    if not os.path.exists(path):
        return None
    df = pd.read_feather(path)
    df["date"] = pd.to_datetime(df["date"], utc=True)
    return df.sort_values("date").reset_index(drop=True)


def check_data_ranges():
    print("=== DATA RANGES ===")
    for tf, kind in [("30m", "futures"), ("1h", "futures"), ("4h", "futures"), ("1d", "futures"),
                     ("1h", "funding_rate"), ("1h", "mark")]:
        mins, maxs, counts = [], [], []
        for p in PAIRS:
            d = load_df(p, tf, kind)
            if d is not None and len(d) > 0:
                mins.append(d["date"].min())
                maxs.append(d["date"].max())
                counts.append(len(d))
        print(f"{tf:3s} {kind:12s}: n_pairs={len(counts)}, min_start={min(mins)}, max_start={max(mins)}, "
              f"min_end={min(maxs)}, max_end={max(maxs)}, min_rows={min(counts)}")
    # Inspect sample columns of funding_rate and mark
    fr = load_df("BTC/USDT:USDT", "1h", "funding_rate")
    mk = load_df("BTC/USDT:USDT", "1h", "mark")
    print("\nFunding rate cols:", list(fr.columns))
    print(fr[fr["open"] != 0].head(5))
    print("\nMark cols:", list(mk.columns))
    print(mk.head(3))


def eval_xs_factors(tf="4h"):
    print(f"\n=== CROSS-SECTIONAL FACTOR DIAGNOSTICS (TRAIN ONLY, tf={tf}) ===")
    closes, highs, lows, vols, opens = {}, {}, {}, {}, {}
    fundings = {}
    for p in PAIRS:
        d = load_df(p, tf, "futures")
        d = d[d["date"] < TRAIN_END].set_index("date")
        closes[p] = d["close"]
        highs[p] = d["high"]
        lows[p] = d["low"]
        vols[p] = d["volume"]
        opens[p] = d["open"]

        fr = load_df(p, "1h", "funding_rate")
        fr = fr[fr["date"] < TRAIN_END].set_index("date")["open"]
        # Resample funding rate to tf by summing non-zero funding rates within each bar
        # Note: sum of funding rates up to bar close is causal
        if tf == "4h":
            fundings[p] = fr.resample("4h").sum()
        elif tf == "1d":
            fundings[p] = fr.resample("1D").sum()
        elif tf == "1h":
            fundings[p] = fr

    C = pd.DataFrame(closes).sort_index()
    H = pd.DataFrame(highs).sort_index()
    L = pd.DataFrame(lows).sort_index()
    V = pd.DataFrame(vols).sort_index()
    F = pd.DataFrame(fundings).reindex(C.index).fillna(0.0)

    bars_per_day = {"1h": 24, "4h": 6, "1d": 1}[tf]
    fwd_ret = C.pct_change().shift(-1)  # next-bar return (used ONLY to evaluate causal factor at t)
    # Wait: in Freqtrade CrossSectionalBase, signal is shifted by 1, so factor[t] predicts return from t+1 open to t+2 open (approx fwd_ret[t+1])
    # Let's check both shift(-1) (immediate next bar) and shift(-2) (1-bar execution delay)
    ret_1 = C.pct_change()
    vol_7d = ret_1.rolling(7 * bars_per_day).std()
    vol_14d = ret_1.rolling(14 * bars_per_day).std()
    vol_30d = ret_1.rolling(30 * bars_per_day).std()

    factors = {}
    # Momentum / Reversal horizons in days
    for d_days in [1, 2, 3, 5, 7, 14, 21, 30, 60]:
        w = d_days * bars_per_day
        mom = C.pct_change(w)
        factors[f"mom_{d_days}d"] = mom
        factors[f"rev_{d_days}d"] = -mom
        if d_days >= 3:
            factors[f"sharpe_mom_{d_days}d"] = mom / (vol_14d * np.sqrt(w) + 1e-9)

    # Skip-1d momentum (momentum minus short-term reversal)
    for d_days in [7, 14, 21, 30]:
        w = d_days * bars_per_day
        w1 = 1 * bars_per_day
        factors[f"mom_{d_days}d_skip1d"] = C.shift(w1) / C.shift(w) - 1.0

    # Breakout / Range position
    for d_days in [7, 14, 30]:
        w = d_days * bars_per_day
        hh = H.rolling(w).max()
        ll = L.rolling(w).min()
        factors[f"donchian_pos_{d_days}d"] = (C - ll) / (hh - ll + 1e-9)

    # Funding carry (negative cumulative funding = long low funding, short high funding)
    for d_days in [1, 3, 7, 14, 30]:
        w = d_days * bars_per_day
        f_sum = F.rolling(w).sum()
        factors[f"neg_fund_{d_days}d"] = -f_sum
        factors[f"pos_fund_{d_days}d"] = f_sum

    # Low volatility
    factors["low_vol_14d"] = -vol_14d
    factors["low_vol_30d"] = -vol_30d

    # Residual momentum vs BTC
    btc_ret = ret_1["BTC/USDT:USDT"]
    for d_days in [7, 14, 30]:
        w = d_days * bars_per_day
        # Simple excess return over equal-weight market
        mkt = C.pct_change(w).mean(axis=1)
        factors[f"excess_mom_{d_days}d"] = C.pct_change(w).sub(mkt, axis=0)

    # Volume surge * sign(ret)
    dv = C * V
    dv_ratio = dv / (dv.rolling(14 * bars_per_day).mean() + 1e-9)
    factors["vol_weighted_mom_7d"] = C.pct_change(7 * bars_per_day) * np.log1p(dv_ratio.rolling(3 * bars_per_day).mean())

    # Evaluate each factor with simple long-top-5 / short-bottom-5 portfolio (gross & net of 12bps fee)
    # Using shift(1) to match CrossSectionalBase causality: position at t uses factor at t-1, earns ret_1 at t
    rows = []
    for name, fac in factors.items():
        rk = fac.rank(axis=1, pct=True).shift(1)
        pos = pd.DataFrame(0.0, index=C.index, columns=C.columns)
        pos[rk >= 0.75] = 1.0 / 5.0
        pos[rk <= 0.25] = -1.0 / 5.0
        # 50% long, 50% short => total gross 1.0 (0.5 each side)
        pos = pos * 0.5
        turnover = pos.diff().abs().sum(axis=1)
        gross_pnl = (pos * ret_1).sum(axis=1)
        net_pnl = gross_pnl - turnover * 0.0006  # 6 bps per side on notional traded
        # Aggregate to daily
        daily_g = gross_pnl.resample("1D").sum()
        daily_n = net_pnl.resample("1D").sum()
        sh_g = daily_g.mean() / (daily_g.std() + 1e-12) * np.sqrt(365)
        sh_n = daily_n.mean() / (daily_n.std() + 1e-12) * np.sqrt(365)
        ann_to = turnover.resample("1D").sum().mean() * 365
        rows.append((name, sh_g, sh_n, ann_to))

    res = pd.DataFrame(rows, columns=["factor", "gross_sharpe", "net_sharpe", "ann_turnover"])
    res = res.sort_values("net_sharpe", ascending=False)
    print(res.head(15).to_string(index=False))
    print("...")
    print(res.tail(5).to_string(index=False))


def eval_ts_trends(tf="4h"):
    print(f"\n=== TIME-SERIES TREND DIAGNOSTICS (TRAIN ONLY, tf={tf}) ===")
    closes, highs, lows = {}, {}, {}
    for p in PAIRS:
        d = load_df(p, tf, "futures")
        d = d[d["date"] < TRAIN_END].set_index("date")
        closes[p] = d["close"]
        highs[p] = d["high"]
        lows[p] = d["low"]
    C = pd.DataFrame(closes).sort_index()
    H = pd.DataFrame(highs).sort_index()
    L = pd.DataFrame(lows).sort_index()
    ret_1 = C.pct_change()
    bars_per_day = {"1h": 24, "4h": 6, "1d": 1}[tf]

    rows = []
    for d_days in [3, 5, 7, 10, 14, 20, 30, 45, 60]:
        w = d_days * bars_per_day
        # Simple TSMOM sign
        sig = np.sign(C.pct_change(w)).shift(1).fillna(0.0)
        # Equal weight 1/20
        pos = sig / 20.0
        to = pos.diff().abs().sum(axis=1)
        g = (pos * ret_1).sum(axis=1)
        n = g - to * 0.0006
        dg, dn = g.resample("1D").sum(), n.resample("1D").sum()
        sh_g = dg.mean() / (dg.std() + 1e-12) * np.sqrt(365)
        sh_n = dn.mean() / (dn.std() + 1e-12) * np.sqrt(365)
        # Also long-only vs short-only contribution
        gl = (pos.clip(lower=0) * ret_1).sum(axis=1).resample("1D").sum().sum()
        gs = (pos.clip(upper=0) * ret_1).sum(axis=1).resample("1D").sum().sum()
        rows.append((f"tsmom_{d_days}d", sh_g, sh_n, to.resample("1D").sum().mean() * 365, gl, gs))

        # EMA crossover (fast=w/3, slow=w)
        ef = C.ewm(span=max(2, w // 3), adjust=False).mean()
        es = C.ewm(span=w, adjust=False).mean()
        sig_e = np.sign(ef - es).shift(1).fillna(0.0)
        pos_e = sig_e / 20.0
        to_e = pos_e.diff().abs().sum(axis=1)
        ge = (pos_e * ret_1).sum(axis=1)
        ne = ge - to_e * 0.0006
        dge, dne = ge.resample("1D").sum(), ne.resample("1D").sum()
        sh_ge = dge.mean() / (dge.std() + 1e-12) * np.sqrt(365)
        sh_ne = dne.mean() / (dne.std() + 1e-12) * np.sqrt(365)
        gle = (pos_e.clip(lower=0) * ret_1).sum(axis=1).resample("1D").sum().sum()
        gse = (pos_e.clip(upper=0) * ret_1).sum(axis=1).resample("1D").sum().sum()
        rows.append((f"ema_cross_{d_days}d", sh_ge, sh_ne, to_e.resample("1D").sum().mean() * 365, gle, gse))

    res = pd.DataFrame(rows, columns=["strategy", "gross_sharpe", "net_sharpe", "ann_turnover", "long_pnl", "short_pnl"])
    print(res.sort_values("net_sharpe", ascending=False).head(15).to_string(index=False))


if __name__ == "__main__":
    check_data_ranges()
    eval_xs_factors("4h")
    eval_xs_factors("1d")
    eval_ts_trends("4h")
    eval_ts_trends("1d")
