# -*- coding: utf-8 -*-
"""EP013 考场内：按最终规则（train>=0.60）列出候选，并与 9 个设计变体合并排序。"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

SRC = Path("/freqtrade/user_data/hyperopt_results.json")
VARIANTS = [
    ("default", 0.8039, 1.9869, {"mom_window": 126, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}),
    ("v2_gate3", 0.8832, 1.9843, {"mom_window": 126, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 3}),
    ("v1_gate1", 0.8358, 1.8449, {"mom_window": 126, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 1}),
    ("v3_mom90", 0.7185, 2.1732, {"mom_window": 90, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}),
    ("v4_gate3_mom90", 0.7043, 2.0718, {"mom_window": 90, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 3}),
    ("v5_mom60", 0.4623, 1.0795, {"mom_window": 60, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}),
    ("v6_mom75", 0.6371, 1.3886, {"mom_window": 75, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}),
    ("v7_mom105", 0.7024, 1.8866, {"mom_window": 105, "carry_window": 42, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}),
    ("v8_mom90_carry30", 0.7853, 1.6924, {"mom_window": 90, "carry_window": 30, "w_carry": 1.0, "n_pos": 5, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}),
    ("v9_mom90_npos6", 0.6165, 1.7939, {"mom_window": 90, "carry_window": 42, "w_carry": 1.0, "n_pos": 6, "exit_buffer": 0.15, "min_hold": 6, "gate_bars": 6}),
]


def main():
    data = json.loads(SRC.read_text(encoding="utf-8"))
    rows = []
    for t in data["trials"]:
        if t.get("valid_sharpe") is None:
            continue
        r = {"src": f"hyperopt#{t['epoch']}", "train": t["train_sharpe"], "valid": t["valid_sharpe"],
             "loss": t["loss"]}
        r.update(t.get("params") or {})
        rows.append(r)
    for name, tr, va, p in VARIANTS:
        r = {"src": "variant:" + name, "train": tr, "valid": va, "loss": -(va - 0.5 * max(0.0, tr - va))}
        r.update(p)
        rows.append(r)
    df = pd.DataFrame(rows)
    params = ["mom_window", "carry_window", "w_carry", "n_pos", "exit_buffer", "min_hold", "gate_bars"]
    print(f"候选池总数={len(df)}")
    for floor in (0.40, 0.50, 0.60, 0.70):
        c = df[df["train"] >= floor].copy()
        if not len(c):
            continue
        best = c["loss"].min()
        near = c[c["loss"] <= best + 0.15].sort_values("train", ascending=False)
        print(f"\n=== train>={floor:.2f}: 候选={len(c)} 最优loss={best:.4f} ===")
        print(c.nsmallest(5, "loss")[["src", "loss", "train", "valid"] + params].to_string(
            index=False, float_format=lambda x: f"{x:.4f}"))
        print(f"  -- loss 在最优 +0.15 内且 train 最高者（规则第4条）: {near.iloc[0]['src']} "
              f"loss={near.iloc[0]['loss']:.4f} train={near.iloc[0]['train']:.4f} valid={near.iloc[0]['valid']:.4f}")


if __name__ == "__main__":
    main()
