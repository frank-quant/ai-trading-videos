# -*- coding: utf-8 -*-
"""EP013 考场内探查：手续费/资金费字段口径与符号约定。"""
import inspect
import json
import zipfile
from pathlib import Path

import freqtrade
import pandas as pd

ROOT = Path(freqtrade.__file__).parent


def main():
    from freqtrade.exchange import Exchange
    print("----- calculate_funding_fees -----")
    print(inspect.getsource(Exchange.calculate_funding_fees))
    from freqtrade.persistence.trade_model import Trade, LocalTrade
    print("----- set_funding_fees -----")
    print(inspect.getsource(LocalTrade.set_funding_fees))
    src = inspect.getsource(LocalTrade.calc_profit)
    print("----- calc_profit (片段) -----")
    print(src[:2500])

    zips = sorted(Path("/freqtrade/user_data/backtest_results").glob("backtest-result-*.zip"))
    with zipfile.ZipFile(zips[-1]) as z:
        names = z.namelist()
        tr = [n for n in names if n.endswith(".json") and "config" not in n][0]
        raw = json.loads(z.read(tr))
    trades = None
    for v in raw["strategy"].values():
        trades = v["trades"]
    df = pd.DataFrame(trades)
    print("----- 全部字段 -----")
    print(list(df.columns))
    print("----- 前 3 笔 -----")
    pd.set_option("display.width", 250)
    print(df.head(3).to_string())
    for col in ("fee_open", "fee_close", "funding_fees"):
        v = pd.to_numeric(df[col], errors="coerce")
        print(f"{col}: min={v.min():.4f} max={v.max():.4f} mean={v.mean():.4f} sum={v.sum():.4f}")


if __name__ == "__main__":
    main()
