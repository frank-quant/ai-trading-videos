import freqtrade, os
root = os.path.dirname(freqtrade.__file__)
p = os.path.join(root, "optimize/backtesting.py")
lines = open(p, encoding="utf-8").read().splitlines()
for i, l in enumerate(lines):
    if "def backtest" in l or "def _get_ohlcv_as_lists" in l or "def _check_for_trade_entry" in l or "def _enter_trade" in l:
        print(i+1, l)
# print the main loop region
import re
idx = [i for i,l in enumerate(lines) if "for pair in self.available_pairs" in l or "for i, pair in enumerate" in l]
print("loops at", [i+1 for i in idx])
for start in [i for i,l in enumerate(lines) if "def backtest(" in l]:
    print("\n".join(f"{j+1:5d} {lines[j]}" for j in range(start, min(start+190, len(lines)))))
