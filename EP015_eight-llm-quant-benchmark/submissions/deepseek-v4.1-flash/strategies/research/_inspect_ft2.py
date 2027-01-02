import freqtrade, os, subprocess
root = os.path.dirname(freqtrade.__file__)
def show(rel, start, end):
    p = os.path.join(root, rel)
    lines = open(p, encoding="utf-8").read().splitlines()
    print(f"\n===== {rel}:{start}-{end} =====")
    for i in range(start-1, min(end, len(lines))):
        print(f"{i+1:5d} {lines[i]}")
show("optimize/backtesting.py", 395, 470)
show("optimize/backtesting.py", 795, 830)
show("optimize/backtesting.py", 970, 1035)
print("\n=== strategy_parameters grep ===")
out = subprocess.run(["grep", "-rn", "strategy_parameters", root], capture_output=True, text=True).stdout
print("\n".join(out.splitlines()[:30]))
print("\n=== funds / funding config grep ===")
out = subprocess.run(["grep", "-rn", "-i", "funding", os.path.join(root, "configuration")], capture_output=True, text=True).stdout
print("\n".join(out.splitlines()[:40]))
