# -*- coding: utf-8 -*-
"""Carry-lab: 数据边界、funding/mark 对齐口径检查。只读数据。"""
import os
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import common as C

OUT = os.path.dirname(__file__)


def main():
    print("DATA_ROOT:", C.DATA_ROOT)
    # 1) OHLCV bounds
    for tf in ["1d", "4h"]:
        o = C.load_ohlcv(tf)
        close = o["close"]
        print(f"\n[{tf}] shape={close.shape} first={close.index[0]} last={close.index[-1]}")
        print("  per-pair first/last:", close.apply(lambda s: s.first_valid_index()).min(),
              close.apply(lambda s: s.last_valid_index()).max())
        print("  nan per col max:", int(close.isna().sum().max()), "last-row closes:",
              close.iloc[-1].round(2).to_dict())

    fr = C.load_funding()
    mk = C.load_mark()
    print("\n[funding] shape=", fr.shape, "first=", fr.index[0], "last=", fr.index[-1])
    print("  unique timestamps per day sample:", fr.index[:8].tolist())
    print("  event rows per day:", fr.groupby(fr.index.floor("D")).size().value_counts().to_dict())
    print("  funding stats (8h, %):\n", (fr.describe().T[["mean", "std", "min", "max"]] * 100).round(4))
    print("  zero share:", float((fr == 0).mean().mean()))
    print("\n[mark] shape=", mk.shape, "first=", mk.index[0], "last=", mk.index[-1])

    # 2) mark timestamp alignment vs daily close
    d = C.load_ohlcv("1d")
    close1d = d["close"]
    for coin in ["BTC", "ETH"]:
        m = mk[coin]
        # compare mark at various hours around daily close boundary with daily close
        for h in ["00:00", "23:00"]:
            pass
        print(f"\n[{coin}] last 6 daily close vs mark surrounding:")
        for t in close1d.index[-4:]:
            row = {"day_close": float(close1d.at[t, coin])}
            for off in ["-2h", "-1h", "0h", "+1h"]:
                ts = t + pd.Timedelta("24h") + pd.Timedelta(off)
                row[off] = float(m.get(ts, np.nan))
            print(" ", t.date(), {k: round(v, 2) for k, v in row.items()})
        # nearest mark to daily close timestamp (assume mark ts = bar open for 1h)
        m_daily_last = m.groupby(m.index.floor("D")).last()
        m_daily_close_at = m.reindex(close1d.index + pd.Timedelta("24h"))
        for name, mm in [("daily_last(00:00 day)", m_daily_last), ("mark_at_close_ts", m_daily_close_at)]:
            common_idx = close1d.index.intersection(mm.index)
            ratio = (mm.reindex(common_idx) / close1d.loc[common_idx, coin] - 1.0).dropna()
            print(f"  {name}: n={len(ratio)} mean={ratio.mean()*1e4:.2f}bp std={ratio.std()*1e4:.2f}bp")

    # 3) funding_at_bars check
    for tf in ["1d", "4h"]:
        fa = C.funding_at_bars(tf)
        bars = C.load_panel(tf, "close").index
        print(f"\n[funding_at_bars {tf}] shape={fa.shape} nonzero rows={int((fa.abs().sum(axis=1) > 0).sum())}/{len(fa)}")
        print("  mean per bar (bp):", round(float(fa.mean().mean()) * 1e4, 4))
        print("  sample BTC:", fa["BTC"].iloc[:6].round(6).tolist())
        # expected from events
        ev = fr["BTC"]
        print("  events first 6:", ev.iloc[:6].round(6).tolist())
        # daily equity of carry for constant short BTC: sum funding
        if tf == "1d":
            print("  annualized mean funding (3 events/day) BTC:", round(float(ev.mean()) * 3 * 365 * 100, 3), "%")
        else:
            print("  annualized mean funding (3 events/day) BTC:", round(float(ev.mean()) * 3 * 365 * 100, 3), "%")

    # 4) mark vs close: basis and mark-close window
    for tf in ["1d", "4h"]:
        close = C.load_panel(tf, "close")
        step = pd.Timedelta("24h" if tf == "1d" else "4h")
        # mark at bar close timestamp, and strictly-before variant
        mk_bar_close = mk.reindex(close.index + step)
        mk_strict = mk.reindex(close.index + step - pd.Timedelta("1h"))
        print(f"\n[basis {tf}] mark avail at close:", float(mk_bar_close.notna().mean().mean()),
              "strict:", float(mk_strict.notna().mean().mean()))
        bas = mk_bar_close / close - 1.0
        print("  mark/close-1 (bp) mean/std:", round(float(bas.mean().mean()) * 1e4, 2), round(float(bas.stack().std()) * 1e4, 2))
        print("  basis quantiles bp:", (bas.stack().quantile([0.01, 0.1, 0.5, 0.9, 0.99]) * 1e4).round(2).to_dict())
        # return diff over one bar
        mr = mk_bar_close.pct_change()
        cr = close.pct_change()
        print("  corr(mark ret, close ret):", round(float(mr.corrwith(cr).mean()), 4))
        print("  beta~", round(float((mr * cr).sum().sum() / (cr * cr).sum().sum()), 4))

    # 5) per-year funding mean cross-section spread
    daily_fr = C.funding_at_bars("1d")
    print("\n[annualized mean funding by coin, %/yr]")
    ann = daily_fr.mean() * 365 * 100
    print(ann.sort_values(ascending=False).round(2).to_string())


if __name__ == "__main__":
    main()
