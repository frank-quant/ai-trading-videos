# -*- coding: utf-8 -*-
"""EP013 考场内源码探查（2）：参数加载机制、仓位计算、hyperopt 参数设置。"""
import inspect
import re
from pathlib import Path

import freqtrade

ROOT = Path(freqtrade.__file__).parent


def show(pattern, path, maxlines=60):
    p = ROOT / path
    if not p.exists():
        print(f"----- 缺失 {path} -----")
        return
    lines = p.read_text(encoding="utf-8").splitlines()
    print(f"----- {path} :: /{pattern}/ -----")
    n = 0
    for i, line in enumerate(lines, 1):
        if re.search(pattern, line, re.I):
            n += 1
            if n <= maxlines:
                print(f"{i:5d}: {line}")
    print(f"  ({n} matches)\n")


def main():
    print("optimize 目录:", sorted(p.name for p in (ROOT / "optimize").glob("*.py")))
    show("def _set_params|def _get_params_dict", "optimize/hyperopt_optimizer.py")
    show("def _set_params|def _get_params_dict", "optimize/hyperopt/hyperopt_optimizer.py")
    show("params_dict|def _set_params", "optimize/hyperopt_tools.py")
    show("json|_ft_params|def load_parameters_from_file", "strategy/hyper_strategy.py")
    show("params|parameters", "resolvers/strategy_resolver.py")

    from freqtrade.wallets import Wallets
    print("----- get_trade_stake_amount 全文 -----")
    print(inspect.getsource(Wallets.get_trade_stake_amount))

    from freqtrade.strategy.interface import IStrategy
    print("----- custom_stake_amount 签名 -----")
    print(inspect.signature(IStrategy.custom_stake_amount))
    print("----- adjust_trade_position / adjust_entry_price 签名 -----")
    print(inspect.signature(IStrategy.adjust_trade_position))

    from freqtrade.strategy.parameters import IntParameter, BaseParameter
    print("----- BaseParameter 描述符 -----")
    print("has __set__:", hasattr(BaseParameter, "__set__"), "has __get__:", hasattr(BaseParameter, "__get__"))
    print(inspect.getsource(BaseParameter))

    from freqtrade.optimize.backtesting import Backtesting
    src = inspect.getsource(Backtesting._get_stake_amount) if hasattr(Backtesting, "_get_stake_amount") else ""
    print("----- backtesting stake amount 逻辑 -----")
    print(src[:4000])


if __name__ == "__main__":
    main()
