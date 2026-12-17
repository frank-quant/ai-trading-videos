# -*- coding: utf-8 -*-
import json
import numpy as np

d = json.load(open("hyperopt_results.json", encoding="utf-8"))
trials = [t for t in d["trials"] if t["train_sharpe"] is not None and t["valid_sharpe"] is not None]

for t in trials:
    tr, va = t["train_sharpe"], t["valid_sharpe"]
    t["loss"] = -(va - 0.5 * max(0.0, tr - va))
    t["min_sh"] = min(tr, va)
    t["mean_sh"] = 0.5 * (tr + va)

print(f"Total valid trials: {len(trials)}")
print(f"Median train_sharpe: {np.median([t['train_sharpe'] for t in trials]):.3f}, "
      f"Median valid_sharpe: {np.median([t['valid_sharpe'] for t in trials]):.3f}")
print(f"Pct trials with train>1.0 & valid>1.0: "
      f"{100*sum(1 for t in trials if t['train_sharpe']>1.0 and t['valid_sharpe']>1.0)/len(trials):.1f}%")

print("\n=== TOP 20 BY EP004 LOSS ===")
for t in sorted(trials, key=lambda x: x["loss"])[:20]:
    print(f"ep={t['epoch']:3d} | tr={t['train_sharpe']:6.3f} | va={t['valid_sharpe']:6.3f} | "
          f"loss={t['loss']:7.3f} | {t['params']}")

print("\n=== TOP 15 BY MIN(TRAIN, VALID) ===")
for t in sorted(trials, key=lambda x: -x["min_sh"])[:15]:
    print(f"ep={t['epoch']:3d} | tr={t['train_sharpe']:6.3f} | va={t['valid_sharpe']:6.3f} | "
          f"min={t['min_sh']:6.3f} | loss={t['loss']:7.3f} | {t['params']}")
