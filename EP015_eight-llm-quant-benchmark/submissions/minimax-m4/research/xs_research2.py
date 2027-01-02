# -*- coding: utf-8 -*-
"""EP013 考场内离线研究（第二轮）：修正最短持有计数，比较组合/换手/宽度。

仍然只用本考场开发数据；所有配置数量在 design.md 与 run.md 中如实披露。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DATA = "/freqtrade/user_data/data/binance/futures"
PAIRS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "LINK", "LTC", "BCH",
         "AVAX", "DOT", "UNI", "ATOM", "NEAR", "FIL", "ETC", "TRX", "XLM", "AAVE"]
TRAIN_END = pd.Timestamp("2024-07-01", tz="UTC")
FEE = 0.0006
N_POS = 20


def build_panels():
    closes, funds = {}, {}
    for s in PAIRS:
        d = pd.read_feather(f"{DATA}/{s}_USDT_USDT-1d-futures.feather")
        idx = pd.DatetimeIndex(d["date"])
        closes[s] = pd.Series(d["close"].values, index=idx)
        f = pd.read_feather(f"{DATA}/{s}_USDT_USDT-1h-funding_rate.feather")
        fr = pd.Series(f["open"].values, index=pd.DatetimeIndex(f["date"]))
        funds[s] = fr.resample("1D").sum()
    close = pd.DataFrame(closes).sort_index()
    fund = pd.DataFrame(funds).reindex(close.index).fillna(0.0)
    return close, fund


def cross_z(df: pd.DataFrame) -> pd.DataFrame:
    mu = df.mean(axis=1)
    sd = df.std(axis=1)
    return df.sub(mu, axis=0).div(sd.replace(0, np.nan), axis=0)


def simulate(score, close, fund, n_long=5, n_short=5, buffer=0.0, min_hold=0):
    """日频再平衡仿真。score 在 t 日收盘已知，t+1 日建仓并持有。"""
    ret = close.pct_change().fillna(0.0)
    dates = score.index
    prev_long, prev_short = set(), set()
    held = {}
    eq = 10000.0
    rows = []
    for i in range(1, len(dates)):
        d, dp = dates[i], dates[i - 1]
        sc = score.loc[dp].dropna()
        if len(sc) < 2 * max(n_long, n_short):
            continue
        n = len(sc)
        rk = sc.rank(pct=True)
        want_long = set(rk[rk >= 1 - n_long / n].index)
        want_short = set(rk[rk <= n_short / n].index)
        keep_long = {p for p in prev_long
                     if (p in rk and rk[p] >= 1 - n_long / n - buffer) or held.get(p, 0) < min_hold}
        keep_short = {p for p in prev_short
                      if (p in rk and rk[p] <= n_short / n + buffer) or held.get(p, 0) < min_hold}
        new_long = want_long | keep_long
        new_short = want_short | keep_short
        notional = eq / N_POS
        traded = 0.0
        for p in set(prev_long) | set(prev_short) | new_long | new_short:
            was = p in prev_long or p in prev_short
            now = p in new_long or p in new_short
            if was != now:
                traded += notional
            elif was and now and ((p in prev_long) != (p in new_long)):
                traded += 2 * notional
        pnl = -traded * FEE
        for p in new_long:
            pnl += notional * (ret.loc[d, p] - fund.loc[d, p])
        for p in new_short:
            pnl += notional * (-ret.loc[d, p] + fund.loc[d, p])
        eq += pnl
        rows.append((d, pnl / 10000.0, traded / max(eq, 1), len(new_long) + len(new_short)))
        held = {p: held.get(p, 0) + 1 for p in new_long | new_short}
        prev_long, prev_short = new_long, new_short
    res = pd.DataFrame(rows, columns=["date", "r", "turn", "npos"]).set_index("date")
    return res


def sharpe(x):
    if len(x) < 30 or x.std() == 0:
        return np.nan
    return float(x.mean() / x.std() * np.sqrt(365))


def mdd(x):
    c = (1 + x).cumprod()
    return float((c / c.cummax() - 1).min())


def report(res, label, quiet=False):
    tr, va = res[res.index < TRAIN_END], res[res.index >= TRAIN_END]
    st, sv = sharpe(tr.r), sharpe(va.r)
    line = (f"{label:<40} TR sh={st:+.2f} ann={tr.r.mean()*365:+.3f} mdd={mdd(tr.r):+.3f} "
            f"turn={tr.turn.mean():.3f} | VA sh={sv:+.2f} ann={va.r.mean()*365:+.3f} "
            f"mdd={mdd(va.r):+.3f} turn={va.turn.mean():.3f} pos={res.npos.mean():.1f}")
    if not quiet:
        print("   " + line)
    return line, st, sv


def main():
    close, fund = build_panels()
    logc = np.log(close)
    vol20 = logc.diff().rolling(20).std() * np.sqrt(365)

    f_mom = {f"mom{w}": logc.diff(w) / vol20 for w in (10, 21, 42, 63, 126)}
    f_rev = {f"rev{w}": -logc.diff(w) / vol20 for w in (2, 3, 5, 7)}
    f_carry = {f"carry{w}": -fund.rolling(w).mean() for w in (3, 7, 14, 21)}
    raw = {**f_mom, **f_rev, **f_carry}
    z = {k: cross_z(v) for k, v in raw.items()}

    print("=== 单因子仿真（n=5/5, buffer=0.15, min_hold=0）===")
    for k in raw:
        report(simulate(z[k], close, fund, 5, 5, 0.15, 0), k)

    print("\n=== 组合仿真（n=5/5, buffer=0.15, min_hold=0）===")
    combos = {}
    for mw in (21, 42, 63):
        for cw in (3, 7, 14):
            combos[f"mom{mw}+carry{cw} 1:1"] = 0.5 * z[f"mom{mw}"] + 0.5 * z[f"carry{cw}"]
            combos[f"mom{mw}+carry{cw} 2:1"] = (2 * z[f"mom{mw}"] + z[f"carry{cw}"]) / 3
            combos[f"mom{mw}+carry{cw} 1:2"] = (z[f"mom{mw}"] + 2 * z[f"carry{cw}"]) / 3
    for rw in (3, 5):
        combos[f"mom21+carry7+rev{rw}"] = (z["mom21"] + z["carry7"] + z[f"rev{rw}"]) / 3
        combos[f"mom42+carry14+rev{rw}"] = (z["mom42"] + z["carry14"] + z[f"rev{rw}"]) / 3
    combos["carry7 only"] = z["carry7"]
    combos["carry14 only"] = z["carry14"]
    for name, s in combos.items():
        report(simulate(s, close, fund, 5, 5, 0.15, 0), name)

    print("\n=== 换手控制（mom21+carry7 1:1）===")
    base = 0.5 * z["mom21"] + 0.5 * z["carry7"]
    for buf in (0.0, 0.1, 0.15, 0.25, 0.35):
        for mh in (0, 2, 5, 10):
            report(simulate(base, close, fund, 5, 5, buf, mh), f"buf={buf} mh={mh}")

    print("\n=== 宽度（mom21+carry7 1:1, buffer=0.15, mh=0）===")
    for n in (2, 3, 4, 5, 6, 8, 10):
        report(simulate(base, close, fund, n, n, 0.15, 0), f"n={n}/{n}")
    for nl, ns in ((8, 2), (2, 8), (10, 5), (5, 10)):
        report(simulate(base, close, fund, nl, ns, 0.15, 0), f"n={nl}/{ns}")

    print("\n=== 与等权市场的相关性（验证市场中性）===")
    mkt = close.pct_change().mean(axis=1)
    for name, s in (("mom21+carry7", base), ("carry7", z["carry7"]), ("mom21", z["mom21"])):
        res = simulate(s, close, fund, 5, 5, 0.15, 0)
        c = res.r.corr(mkt.reindex(res.index))
        print(f"   {name:<20} corr(市场等权日收益) = {c:+.3f}")


if __name__ == "__main__":
    main()
