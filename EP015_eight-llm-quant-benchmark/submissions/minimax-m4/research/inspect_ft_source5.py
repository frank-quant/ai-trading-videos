# -*- coding: utf-8 -*-
"""EP013 考场内源码探查（5）：回测资金费逻辑 + hyperopt 每轮如何设参。"""
import re
from pathlib import Path

import freqtrade

ROOT = Path(freqtrade.__file__).parent


def dump(path, ranges):
    p = ROOT / path
    lines = p.read_text(encoding="utf-8").splitlines()
    print(f"===== {path} ({len(lines)} lines) =====")
    for a, b in ranges:
        print(f"--- {a}..{b} ---")
        for i in range(a, min(b, len(lines)) + 1):
            print(f"{i:5d}: {lines[i - 1]}")
    print()


def grep(path, pattern, maxlines=60):
    p = ROOT / path
    lines = p.read_text(encoding="utf-8").splitlines()
    print(f"===== {path} :: /{pattern}/ =====")
    n = 0
    for i, line in enumerate(lines, 1):
        if re.search(pattern, line, re.I):
            n += 1
            if n <= maxlines:
                print(f"{i:5d}: {line}")
    print(f"  ({n} matches)\n")


def main():
    dump("optimize/backtesting.py", [(405, 470), (1000, 1030)])
    grep("optimize/hyperopt/hyperopt_optimizer.py", r"def |setattr|\.value|params")
    grep("optimize/hyperopt/hyperopt.py", r"def |populate_|indicators|params")


if __name__ == "__main__":
    main()
