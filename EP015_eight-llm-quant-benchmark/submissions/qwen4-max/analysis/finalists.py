# -*- coding: utf-8 -*-
"""跨轮次筛选稳健决赛选手：train>=1.0 且 valid>=1.0，按 loss 排序；
标注多空差、反转权重，供逐年一致性复核。"""
import glob
import json

pool = []
for fp in sorted(glob.glob(r"analysis\round*_trials.json")):
    rnd = int(fp.split("round")[1].split("_")[0])
    for t in json.load(open(fp, encoding="utf-8")):
        if t["train_sharpe"] is None or t["valid_sharpe"] is None:
            continue
        t["round"] = rnd
        pool.append(t)

robust = [t for t in pool if t["train_sharpe"] >= 1.0 and t["valid_sharpe"] >= 1.0]
robust.sort(key=lambda t: t["loss"])
print(f"双段>=1 候选: {len(robust)} / {len(pool)}")
print("\n== 全部双段>=1，按loss排序 ==")
for t in robust:
    p = t["params"]
    print(f"r{t['round']} ep{t['epoch']:>4} loss={t['loss']:.3f} "
          f"train={t['train_sharpe']:.3f} valid={t['valid_sharpe']:.3f} "
          f"gap={t['valid_sharpe']-t['train_sharpe']:+.2f} "
          f"n={p['n_long']}/{p['n_short']} rev_w={p['rev_weight']:.2f} "
          f"mom={p['mom_window']} vol={p['vol_window']} rev={p['rev_window']} "
          f"buf={p['exit_buffer']} hold={p['min_hold']}")

print("\n== 附加约束: |n_long-n_short|<=2 且 train>=1.1 ==")
bal = [t for t in robust if abs(t["params"]["n_long"] - t["params"]["n_short"]) <= 2
       and t["train_sharpe"] >= 1.1]
for t in bal:
    p = t["params"]
    print(f"r{t['round']} ep{t['epoch']:>4} loss={t['loss']:.3f} "
          f"train={t['train_sharpe']:.3f} valid={t['valid_sharpe']:.3f} "
          f"n={p['n_long']}/{p['n_short']} rev_w={p['rev_weight']:.2f} params={p}")
