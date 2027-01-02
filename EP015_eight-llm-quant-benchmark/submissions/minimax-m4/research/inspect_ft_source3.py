# -*- coding: utf-8 -*-
"""EP013 考场内源码探查（3）：策略参数加载与无限仓位计算。"""
import inspect
import re
from pathlib import Path

import freqtrade

ROOT = Path(freqtrade.__file__).parent


def dump(path, pattern=None, maxlines=200):
    p = ROOT / path
    if not p.exists():
        print(f"----- 缺失 {path} -----")
        return
    lines = p.read_text(encoding="utf-8").splitlines()
    print(f"----- {path} -----")
    if pattern is None:
        print("\n".join(f"{i:5d}: {l}" for i, l in enumerate(lines[:maxlines], 1)))
    else:
        n = 0
        for i, line in enumerate(lines, 1):
            if re.search(pattern, line, re.I):
                n += 1
                if n <= maxlines:
                    print(f"{i:5d}: {line}")
        print(f"  ({n} matches)")
    print()


def main():
    print("strategy 目录:", sorted(p.name for p in (ROOT / "strategy").glob("*.py")))
    print("optimize/hyperopt 目录:", sorted(p.name for p in (ROOT / "optimize" / "hyperopt").glob("*.py")))
    dump("resolvers/strategy_resolver.py", maxlines=120)
    dump("strategy/interface.py", r"param|json|_ft_", maxlines=60)
    dump("strategy/parameters.py", r"in_space|def |name", maxlines=80)

    from freqtrade.wallets import Wallets
    print("----- _calculate_unlimited_stake_amount -----")
    print(inspect.getsource(Wallets._calculate_unlimited_stake_amount))

    from freqtrade.strategy.interface import IStrategy
    print("----- IStrategy.__init__ -----")
    print(inspect.getsource(IStrategy.__init__))
    for meth in ["ft_set_special_params_from_file", "set_parameters", "_ft_load_params"]:
        if hasattr(IStrategy, meth):
            print(f"----- IStrategy.{meth} -----")
            print(inspect.getsource(getattr(IStrategy, meth)))


if __name__ == "__main__":
    main()
