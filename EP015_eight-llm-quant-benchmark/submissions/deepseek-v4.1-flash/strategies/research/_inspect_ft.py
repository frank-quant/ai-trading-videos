import freqtrade, os, subprocess, glob
root = os.path.dirname(freqtrade.__file__)
print("FREQTRADE", freqtrade.__version__, root)
for pat in ["strategy_parameters", "funding_fee", "funding_rate"]:
    print("====", pat)
    out = subprocess.run(["grep", "-rn", pat, os.path.join(root, "optimize"), os.path.join(root, "configuration"), os.path.join(root, "strategy"), os.path.join(root, "freqtradebot.py"), os.path.join(root, "wallets.py"), os.path.join(root, "exchange")], capture_output=True, text=True).stdout
    print("\n".join(out.splitlines()[:40]))
