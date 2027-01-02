# -*- coding: utf-8 -*-
"""EP013 考场内诊断：对比两套阈值下的进场/出场信号数量与持仓数量。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from freqtrade.configuration import Configuration
from freqtrade.resolvers import StrategyResolver

DATA = "/freqtrade/user_data/data/binance/futures"
PAIRS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "LINK", "LTC", "BCH",
         "AVAX", "DOT", "UNI", "ATOM", "NEAR", "FIL", "ETC", "TRX", "XLM", "AAVE"]


def main():
    config = Configuration.from_files(["/freqtrade/user_data/config.json"])
    config["strategy"] = "XSCarryMomentum"
    strat = StrategyResolver.load_strategy(config)

    # 面板：直接用单币因子拼装（与策略内部一致）
    panels = {}
    for s in PAIRS:
        pair = f"{s}/USDT:USDT"
        d = pd.read_feather(f"{DATA}/{s}_USDT_USDT-4h-futures.feather")
        f = strat.factor_parts(d, pair)
        f.index = pd.DatetimeIndex(d["date"])
        panels[pair] = f
    idx = pd.DatetimeIndex(sorted(set().union(*[set(f.index) for f in panels.values()])))
    mom = pd.DataFrame({p: f["mom"].reindex(idx) for p, f in panels.items()}, index=idx)
    car = pd.DataFrame({p: f["carry"].reindex(idx) for p, f in panels.items()}, index=idx)
    print("NaN 比例 mom:", float(mom.isna().mean().mean()), " carry:", float(car.isna().mean().mean()))
    for name, pan in (("mom", mom), ("carry", car)):
        bad = pan.isna().sum()
        print(f"{name} 各币 NaN 数:", bad[bad > 0].to_dict())
        print(f"{name} 首个全非NaN日期:", pan.dropna().index.min())

    def cross_z(df):
        mu, sd = df.mean(axis=1), df.std(axis=1)
        return df.sub(mu, axis=0).div(sd.replace(0, np.nan), axis=0).clip(-3, 3)

    score = cross_z(mom) + float(strat.w_carry.value) * cross_z(car)
    ranks = score.rank(axis=1, pct=True).shift(1)
    gate = pd.Index(ranks.index).hour == 0
    n = 20
    k = 5
    for label, (lt, st) in {"脚手架(0.75/0.25)": (1 - k / n, k / n),
                            "对称(0.775/0.275)": ((n - k + 0.5) / n, (k + 0.5) / n)}.items():
        ent_l = (ranks >= lt) & gate[:, None]
        ent_s = (ranks <= st) & gate[:, None]
        ex_l = (ranks < lt - 0.15) & gate[:, None]
        ex_s = (ranks > st + 0.15) & gate[:, None]
        valid = ranks.notna().all(axis=1)
        print(f"\n[{label}] 有效日期数={int(valid.sum())}")
        print(f"  进场信号总数: 多={int(ent_l.sum().sum())} 空={int(ent_s.sum().sum())}")
        print(f"  出场信号总数: 多={int(ex_l.sum().sum())} 空={int(ex_s.sum().sum())}")
        print(f"  每日平均进场: 多={ent_l.sum(axis=1).mean():.2f} 空={ent_s.sum(axis=1).mean():.2f}")
        print(f"  每日平均在榜(多/空): {(ranks >= lt).sum(axis=1).mean():.2f} / "
              f"{(ranks <= st).sum(axis=1).mean():.2f}")
        # 排名分布：每个币进入前5的频率
        top = (ranks >= lt)
        print("  进入多头榜频率最高的币:", top.mean().nlargest(3).round(3).to_dict())


if __name__ == "__main__":
    main()
