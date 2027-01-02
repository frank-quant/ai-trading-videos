# -*- coding: utf-8 -*-
"""EP013 考场内：检查「先验默认点」在搜索空间中的邻居表现（平台 vs 尖峰）。"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT = {"mom_window": 126, "carry_window": 42, "w_carry": 1.0, "n_pos": 5,
           "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}
RANGES = {"mom_window": (60, 300), "carry_window": (12, 120), "w_carry": (0.0, 3.0),
          "n_pos": (2, 8), "exit_buffer": (0.0, 0.4), "min_hold": (0, 36),
          "gate_bars": (1, 6)}


def main():
    src = Path("/freqtrade/user_data/hyperopt_results.json")
    data = json.loads(src.read_text(encoding="utf-8"))
    rows = []
    for t in data["trials"]:
        if t.get("valid_sharpe") is None:
            continue
        r = {"epoch": t["epoch"], "loss": t["loss"], "train": t["train_sharpe"],
             "valid": t["valid_sharpe"], "n_valid": t.get("n_valid")}
        r.update(t.get("params") or {})
        rows.append(r)
    df = pd.DataFrame(rows)
    keys = list(DEFAULT)
    d = np.array([(DEFAULT[k] - RANGES[k][0]) / (RANGES[k][1] - RANGES[k][0]) for k in keys])
    X = np.column_stack([(df[k].astype(float) - RANGES[k][0]) / (RANGES[k][1] - RANGES[k][0])
                         for k in keys])
    df["dist"] = np.sqrt(((X - d) ** 2).sum(axis=1))
    print(f"试验数={len(df)}  默认点 loss=-1.9869 train=0.8039 valid=1.9869")
    print("\n=== 离默认点最近的 12 个试验 ===")
    cols = ["epoch", "dist", "loss", "train", "valid"] + keys
    print(df.nsmallest(12, "dist")[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\n=== 邻居平均（dist<=0.25）===")
    nb = df[df["dist"] <= 0.25]
    if len(nb):
        print(f"  n={len(nb)} mean_train={nb['train'].mean():+.3f} mean_valid={nb['valid'].mean():+.3f} "
              f"best_loss={nb['loss'].min():+.3f}")
    print("\n=== train>=0.75 的试验（全空间）===")
    hi = df[df["train"] >= 0.75]
    print(f"  n={len(hi)}")
    if len(hi):
        print(hi.nsmallest(10, "loss")[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\n=== valid>=2.0 的试验 ===")
    hv = df[df["valid"] >= 2.0]
    print(f"  n={len(hv)}  mean_train={hv['train'].mean():+.3f}" if len(hv) else "  n=0")
    if len(hv):
        print(hv.nsmallest(10, "loss")[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))


if __name__ == "__main__":
    main()
