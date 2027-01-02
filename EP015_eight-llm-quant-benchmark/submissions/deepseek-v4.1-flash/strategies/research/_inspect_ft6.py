import freqtrade, os
root = os.path.dirname(freqtrade.__file__)
p = os.path.join(root, "optimize/backtesting.py")
lines = open(p, encoding="utf-8").read().splitlines()
for j in range(1503, 1605):
    print(f"{j+1:5d} {lines[j]}")
