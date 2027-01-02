import freqtrade, os
root = os.path.dirname(freqtrade.__file__)
def show(rel, start, end):
    p = os.path.join(root, rel)
    lines = open(p, encoding="utf-8").read().splitlines()
    print(f"\n===== {rel}:{start}-{end} =====")
    for i in range(start-1, min(end, len(lines))):
        print(f"{i+1:5d} {lines[i]}")
show("wallets.py", 315, 405)
show("optimize/backtesting.py", 1060, 1125)
show("exchange/exchange.py", 3940, 3995)
