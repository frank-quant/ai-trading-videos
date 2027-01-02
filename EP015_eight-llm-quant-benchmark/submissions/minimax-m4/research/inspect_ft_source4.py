# -*- coding: utf-8 -*-
"""EP013 考场内源码探查（4）：hyper.py 参数机制与 parameters.py 全文。"""
from pathlib import Path

import freqtrade

ROOT = Path(freqtrade.__file__).parent


def dump(path, start=1, end=100000):
    p = ROOT / path
    lines = p.read_text(encoding="utf-8").splitlines()
    print(f"----- {path} ({len(lines)} lines) -----")
    for i, line in enumerate(lines[start - 1:end], start):
        print(f"{i:5d}: {line}")
    print()


def main():
    dump("strategy/hyper.py")
    dump("strategy/parameters.py", 1, 140)


if __name__ == "__main__":
    main()
