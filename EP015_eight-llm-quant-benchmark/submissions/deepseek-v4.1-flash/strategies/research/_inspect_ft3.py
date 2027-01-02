import freqtrade, os, subprocess
root = os.path.dirname(freqtrade.__file__)
def grep(pat, sub="", n=30):
    out = subprocess.run(["grep", "-rn", pat, os.path.join(root, sub)], capture_output=True, text=True).stdout
    print(f"\n=== {pat} in {sub} ===")
    print("\n".join(out.splitlines()[:n]))
grep("custom_stake_amount", "optimize")
grep("_calculate_unlimited_stake_amount", "")
grep("def _get_stake_amount", "optimize")
grep("stake_amount == \"unlimited\"", "")
grep("def calculate_funding_fees", "exchange")
grep("def get_trade_stake_amount", "")
