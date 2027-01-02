# -*- coding: utf-8 -*-
"""EP013 考场内源码探查：确认回测是否计资金费、参数加载机制、仓位计算方式。"""
import inspect
import re
from pathlib import Path

import freqtrade


def show(pattern, path, maxlines=80):
    p = Path(freqtrade.__file__).parent / path
    txt = p.read_text(encoding="utf-8")
    lines = txt.splitlines()
    print(f"----- {path} :: /{pattern}/ -----")
    n = 0
    for i, line in enumerate(lines, 1):
        if re.search(pattern, line, re.I):
            n += 1
            if n <= maxlines:
                print(f"{i:5d}: {line}")
    print(f"  ({n} matches)")
    print()


def main():
    print("freqtrade at", freqtrade.__file__)
    show("funding", "optimize/backtesting.py")
    show("def _set_params|def _get_params_dict|params_dict", "optimize/hyperopt_optimizer.py")
    show("json|params", "strategy/hyper_strategy.py")
    show("def get_trade_stake_amount", "wallets.py")

    from freqtrade.wallets import Wallets
    print("----- get_trade_stake_amount 全文 -----")
    print(inspect.getsource(Wallets.get_trade_stake_amount))
    print("----- IStrategy.custom_stake_amount 签名 -----")
    from freqtrade.strategy.interface import IStrategy
    print(inspect.signature(IStrategy.custom_stake_amount))
    print("----- BaseParameter 描述符检查 -----")
    from freqtrade.strategy.parameters import IntParameter
    print("has __set__:", hasattr(IntParameter, "__set__"), "has __get__:", hasattr(IntParameter, "__get__"))
    print(inspect.getsource(IntParameter.__init__))


if __name__ == "__main__":
    main()
