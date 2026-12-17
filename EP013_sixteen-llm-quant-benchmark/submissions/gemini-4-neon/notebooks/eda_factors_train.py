# -*- coding: utf-8 -*-
"""Factor correlation & multi-factor combination analysis on TRAIN ONLY (< 2024-07-01)."""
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
    df = pd.read_feather(path)
    df["date"] = pd.to_datetime(df["date"], utc=True)
    return df.sort_values("date").reset_index(drop=True)


def xs_zscore(df):
    """Cross-sectional rank-normal or z-score (clipped to [-3, 3]), strictly row-wise."""
    mu = df.mean(axis=1)
    sd = df.std(axis=1).replace(0, np.nan)
    return df.sub(mu, axis=0).div(sd, axis=0).clip(-3.0, 3.0)


def sim_xs_with_hysteresis(fac, ret_1, funding_1, n_long=5, n_short=5, exit_buf=0.15, min_hold=6, fee=0.0006):
    """Simulate CrossSectionalBase-like portfolio with hysteresis & funding on TRAIN."""
    rk = fac.rank(axis=1, pct=True).shift(1)
    n_pairs = fac.shape[1]
    long_thr = 1.0 - n_long / n_pairs
    short_thr = n_short / n_pairs

    rk_v = rk.to_numpy()
    T, N = rk_v.shape
    pos = np.zeros((T, N), dtype=np.float64)
    held = np.zeros(N, dtype=np.int32)
    state = np.zeros(N, dtype=np.int8)  # 1 long, -1 short, 0 flat

    for t in range(T):
        r = rk_v[t]
        for j in range(N):
            rj = r[j]
            if np.isnan(rj):
                continue
            s = state[j]
            if s == 1:
                held[j] += 1
                if held[j] >= min_hold and rj < (long_thr - exit_buf):
                    state[j] = 0
                    held[j] = 0
            elif s == -1:
                held[j] += 1
                if held[j] >= min_hold and rj > (short_thr + exit_buf):
                    state[j] = 0
                    held[j] = 0
            if state[j] == 0:
                if rj >= long_thr:
                    state[j] = 1
                    held[j] = 0
                elif rj <= short_thr:
                    state[j] = -1
                    held[j] = 0
            pos[t, j] = state[j]

    pos_df = pd.DataFrame(pos / 20.0, index=fac.index, columns=fac.columns)
    to = pos_df.diff().abs().sum(axis=1)
    price_pnl = (pos_df * ret_1).sum(axis=1)
    # Funding: long pays positive funding, short receives positive funding => -pos * funding
    fund_pnl = (-pos_df * funding_1).sum(axis=1)
    net_pnl = price_pnl + fund_pnl - to * fee
    daily = net_pnl.resample("1D").sum()
    daily_p = price_pnl.resample("1D").sum()
    daily_f = fund_pnl.resample("1D").sum()
    sh = daily.mean() / (daily.std() + 1e-12) * np.sqrt(365)
    sh_no_f = (daily_p - (to * fee).resample("1D").sum()).mean() / (
        (daily_p - (to * fee).resample("1D").sum()).std() + 1e-12) * np.sqrt(365)
    ann_ret = daily.mean() * 365
    ann_to = to.resample("1D").sum().mean() * 365
    # Market beta vs equal-weight market
    mkt = ret_1.mean(axis=1).resample("1D").sum()
    beta = np.cov(daily, mkt)[0, 1] / (np.var(mkt) + 1e-12)
    return {
        "sharpe_w_fund": sh,
        "sharpe_no_fund": sh_no_f,
        "ann_ret": ann_ret,
        "fund_contrib": daily_f.mean() * 365,
        "ann_to": ann_to,
        "beta": beta,
        "daily": daily,
    }


def run_analysis(tf="4h"):
    print(f"\n================ ANALYSIS tf={tf} (TRAIN ONLY) ================")
    closes, highs, lows, vols, fundings = {}, {}, {}, {}, {}
    for p in PAIRS:
        d = load_df(p, tf, "futures")
        d = d[d["date"] < TRAIN_END].set_index("date")
        closes[p], highs[p], lows[p], vols[p] = d["close"], d["high"], d["low"], d["volume"]
        fr = load_df(p, "1h", "funding_rate")
        fr = fr[fr["date"] < TRAIN_END].set_index("date")["open"]
        fundings[p] = fr.resample("4h" if tf == "4h" else "1D").sum()

    C = pd.DataFrame(closes).sort_index()
    H = pd.DataFrame(highs).sort_index()
    L = pd.DataFrame(lows).sort_index()
    V = pd.DataFrame(vols).sort_index()
    F = pd.DataFrame(fundings).reindex(C.index).fillna(0.0)
    ret_1 = C.pct_change()
    bpd = 6 if tf == "4h" else 1

    # Core distinct factors
    vol_14d = ret_1.rolling(14 * bpd).std()
    mom_21d = C.pct_change(21 * bpd)
    sharpe_mom_21d = mom_21d / (vol_14d * np.sqrt(21 * bpd) + 1e-9)
    hh_21d = H.rolling(21 * bpd).max()
    ll_21d = L.rolling(21 * bpd).min()
    donch_21d = (C - ll_21d) / (hh_21d - ll_21d + 1e-9)
    neg_fund_7d = -F.rolling(7 * bpd).sum()
    neg_fund_14d = -F.rolling(14 * bpd).sum()
    low_vol = -vol_14d
    # Trend smoothness / efficiency ratio (Kaufman ER * sign(ret))
    abs_chg = C.diff(14 * bpd)
    path_len = C.diff().abs().rolling(14 * bpd).sum()
    er_14d = abs_chg / (path_len + 1e-9)

    facs = {
        "mom_21d": mom_21d,
        "sharpe_mom_21d": sharpe_mom_21d,
        "donch_21d": donch_21d,
        "er_14d": er_14d,
        "neg_fund_7d": neg_fund_7d,
        "neg_fund_14d": neg_fund_14d,
        "low_vol": low_vol,
    }

    mh = 6 if tf == "4h" else 2
    dailies = {}
    print(f"{'Factor':22s} | {'Sh(+Fund)':>9s} | {'Sh(NoF)':>7s} | {'AnnRet':>7s} | {'Fund/yr':>7s} | {'TO/yr':>6s} | {'Beta':>6s}")
    print("-" * 80)
    for name, f in facs.items():
        r = sim_xs_with_hysteresis(f, ret_1, F, n_long=5, n_short=5, exit_buf=0.15, min_hold=mh)
        dailies[name] = r["daily"]
        print(f"{name:22s} | {r['sharpe_w_fund']:9.3f} | {r['sharpe_no_fund']:7.3f} | {r['ann_ret']:7.3f} | "
              f"{r['fund_contrib']:7.3f} | {r['ann_to']:6.1f} | {r['beta']:6.3f}")

    # Test combinations (rank-blended or z-score blended)
    combos = {
        "combo_mom_fund": 0.6 * xs_zscore(mom_21d) + 0.4 * xs_zscore(neg_fund_7d),
        "combo_donch_fund": 0.6 * xs_zscore(donch_21d) + 0.4 * xs_zscore(neg_fund_7d),
        "combo_shmom_fund": 0.6 * xs_zscore(sharpe_mom_21d) + 0.4 * xs_zscore(neg_fund_7d),
        "combo_er_fund": 0.6 * xs_zscore(er_14d) + 0.4 * xs_zscore(neg_fund_7d),
        "combo_3fac_m_d_f": 0.35 * xs_zscore(mom_21d) + 0.30 * xs_zscore(donch_21d) + 0.35 * xs_zscore(neg_fund_7d),
        "combo_3fac_s_d_f": 0.35 * xs_zscore(sharpe_mom_21d) + 0.30 * xs_zscore(donch_21d) + 0.35 * xs_zscore(neg_fund_7d),
        "combo_4fac_m_d_f_lv": 0.30 * xs_zscore(mom_21d) + 0.25 * xs_zscore(donch_21d) + 0.35 * xs_zscore(neg_fund_7d) + 0.10 * xs_zscore(low_vol),
    }
    print("-" * 80)
    for name, f in combos.items():
        r = sim_xs_with_hysteresis(f, ret_1, F, n_long=5, n_short=5, exit_buf=0.15, min_hold=mh)
        dailies[name] = r["daily"]
        print(f"{name:22s} | {r['sharpe_w_fund']:9.3f} | {r['sharpe_no_fund']:7.3f} | {r['ann_ret']:7.3f} | "
              f"{r['fund_contrib']:7.3f} | {r['ann_to']:6.1f} | {r['beta']:6.3f}")

    # Print daily PnL correlation matrix of base factors
    print("\nDaily PnL Correlation (base factors):")
    corr = pd.DataFrame({k: dailies[k] for k in ["mom_21d", "donch_21d", "er_14d", "neg_fund_7d", "low_vol"]}).corr()
    print(corr.round(3).to_string())


if __name__ == "__main__":
    run_analysis("4h")
    run_analysis("1d")
