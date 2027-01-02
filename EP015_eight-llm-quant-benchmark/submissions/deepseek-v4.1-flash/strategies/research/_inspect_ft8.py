import freqtrade, os
root = os.path.dirname(freqtrade.__file__)
p = os.path.join(root, "optimize/backtesting.py")
lines = open(p, encoding="utf-8").read().splitlines()
for i,l in enumerate(lines):
    if "def _get_price" in l or "def _get_entry_price" in l or "def _get_exit_price" in l or "def _get_order_filled" in l or "def _is_direction_long" in l:
        print("\n".join(f"{j+1:5d} {lines[j]}" for j in range(i, min(i+55, len(lines)))))
        print("-----")
