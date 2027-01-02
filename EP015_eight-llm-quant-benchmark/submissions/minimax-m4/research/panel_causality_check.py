# -*- coding: utf-8 -*-
"""EP013 考场内：面板级（横截面）因果复核。

官方 factor_causality_check.py 只测单币 factor_score。本脚本直接验证
_build_panel 产出的【横截面合成 score】：对若干时点 t，比较
  (a) 用全量数据算出的 score[t]
  (b) 只用 <= t 的数据（全部 20 个币一起截断）算出的 score[t]
若两者一致，说明横截面 z-score 与 shift(1) 没有引入未来信息。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from freqtrade.configuration import Configuration
from freqtrade.resolvers import StrategyResolver

DATA = "/freqtrade/user_data/data/binance/futures"
PAIRS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "LINK", "LTC", "BCH",
         "AVAX", "DOT", "UNI", "ATOM", "NEAR", "FIL", "ETC", "TRX", "XLM", "AAVE"]


class FakeDP:
    def __init__(self, frames):
        self.frames = frames

    def current_whitelist(self):
        return list(self.frames.keys())

    def get_pair_dataframe(self, pair, timeframe):
        return self.frames[pair]


def main():
    config = Configuration.from_files(["/freqtrade/user_data/config.json"])
    config["strategy"] = "XSCarryMomentum"
    strat = StrategyResolver.load_strategy(config)

    frames = {}
    for s in PAIRS:
        pair = f"{s}/USDT:USDT"
        frames[pair] = pd.read_feather(f"{DATA}/{s}_USDT_USDT-4h-futures.feather")
    strat.dp = FakeDP(frames)
    type(strat)._ranks_cache = None
    type(strat)._ranks_sig = None

    full = strat._build_panel()
    print(f"[panel] 全量面板币数={len(full)} 长度={len(next(iter(full.values()))[0])}")

    idx = next(iter(full.values()))[0].index
    points = np.linspace(int(len(idx) * 0.4), len(idx) - 3, 8).astype(int)
    max_diff = 0.0
    n_cmp = 0
    for t in points:
        t_date = idx[t]
        trunc = {p: d[d["date"] <= t_date].copy() for p, d in frames.items()}
        strat.dp = FakeDP(trunc)
        type(strat)._ranks_cache = None
        type(strat)._ranks_sig = None
        part = strat._build_panel()
        for p in full:
            a = full[p][0].get(t_date)
            b = part[p][0].get(t_date) if p in part else None
            if a is None or b is None:
                continue
            if np.isnan(a) and (b is None or np.isnan(b)):
                continue
            if np.isnan(a) != np.isnan(b):
                print(f"[FAIL] {p} @ {t_date}: 全量={a} 截断={b}")
                return
            diff = abs(float(a) - float(b))
            max_diff = max(max_diff, diff)
            n_cmp += 1
    print(f"[panel] 有效对比点={n_cmp}  max |full - truncated| = {max_diff:.3e}")
    print("VERDICT:", "面板因果，无未来函数 [PASS]" if max_diff < 1e-9 else "存在未来函数 [FAIL]")


if __name__ == "__main__":
    main()
