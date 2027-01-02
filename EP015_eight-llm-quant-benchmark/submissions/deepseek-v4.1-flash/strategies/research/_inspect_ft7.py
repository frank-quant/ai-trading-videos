import freqtrade, os, subprocess
root = os.path.dirname(freqtrade.__file__)
out = subprocess.run(["grep", "-rn", "set_optimized_parameters\|params_dict\|space_params\|strategy.params", os.path.join(root, "optimize"), os.path.join(root, "strategy"), os.path.join(root, "configuration")], capture_output=True, text=True).stdout
print("\n".join(out.splitlines()[:60]))
print("=== strategy __init__ ===")
p = os.path.join(root, "strategy/interface.py")
lines = open(p, encoding="utf-8").read().splitlines()
for i,l in enumerate(lines):
    if "def __init__" in l or "def __init_subclass__" in l:
        print("\n".join(f"{j+1:5d} {lines[j]}" for j in range(i, min(i+35, len(lines)))))
