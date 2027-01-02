# -*- coding: utf-8 -*-
"""EP013 考场内：分析聚合后的 hyperopt_results.json（参数重要性、top 试验、稳定性）。"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path("/freqtrade/user_data/hyperopt_results.json")


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC
    data = json.loads(src.read_text(encoding="utf-8"))
    trials = data["trials"]
    print(f"模型={data['model']} 试验总数={data['n_epochs']}")
    rows = []
    for t in trials:
        r = {"epoch": t["epoch"], "round": t.get("round"), "loss": t.get("loss"),
             "train": t.get("train_sharpe"), "valid": t.get("valid_sharpe"),
             "n_train": t.get("n_train"), "n_valid": t.get("n_valid")}
        for k, v in (t.get("params") or {}).items():
            r[k] = v
        rows.append(r)
    df = pd.DataFrame(rows)
    df = df[df["valid"].notna()].copy()
    print(f"有 train/valid 的试验={len(df)}")
    print("\n=== 按 round 统计 ===")
    print(df.groupby("round").agg(n=("loss", "size"), best_loss=("loss", "min"),
                                  best_valid=("valid", "max"), mean_train=("train", "mean"),
                                  mean_valid=("valid", "mean")).to_string())

    print("\n=== 全局 top 15（按 loss）===")
    cols = ["epoch", "round", "loss", "train", "valid", "n_train", "n_valid"] + \
           [c for c in df.columns if c not in ("epoch", "round", "loss", "train", "valid", "n_train", "n_valid")]
    print(df.nsmallest(15, "loss")[cols].to_string(index=False))

    print("\n=== 有效夏普分布 ===")
    print(df[["train", "valid"]].describe().round(3).to_string())
    print(f"valid>1.5 的试验数: {(df['valid'] > 1.5).sum()} / {len(df)}")
    print(f"train>0.8 且 valid>1.5 的试验数: {((df['train'] > 0.8) & (df['valid'] > 1.5)).sum()}")

    params = [c for c in df.columns if c not in ("epoch", "round", "loss", "train", "valid", "n_train", "n_valid")]
    print("\n=== 参数与 loss / valid 的秩相关（Spearman）===")
    for p in params:
        if df[p].nunique() <= 1:
            continue
        c1 = df[p].corr(df["loss"], method="spearman")
        c2 = df[p].corr(df["valid"], method="spearman")
        c3 = df[p].corr(df["train"], method="spearman")
        print(f"  {p:<14} vs loss={c1:+.3f}  vs valid={c2:+.3f}  vs train={c3:+.3f}")

    print("\n=== top 10% 试验的参数分布（按 loss）===")
    top = df.nsmallest(max(10, len(df) // 10), "loss")
    for p in params:
        if top[p].nunique() <= 1:
            print(f"  {p:<14} 唯一值 {top[p].iloc[0]}")
            continue
        vc = top[p].value_counts().head(5).to_dict()
        print(f"  {p:<14} min={top[p].min()} max={top[p].max()} mean={top[p].mean():.3f} 分布={vc}")

    print("\n=== gate_bars 分组表现 ===")
    if "gate_bars" in df.columns:
        print(df.groupby("gate_bars").agg(n=("loss", "size"), mean_valid=("valid", "mean"),
                                          max_valid=("valid", "max"), mean_train=("train", "mean"),
                                          best_loss=("loss", "min")).round(3).to_string())
    print("\n=== n_pos 分组表现 ===")
    if "n_pos" in df.columns:
        print(df.groupby("n_pos").agg(n=("loss", "size"), mean_valid=("valid", "mean"),
                                      max_valid=("valid", "max"), mean_train=("train", "mean"),
                                      best_loss=("loss", "min")).round(3).to_string())


if __name__ == "__main__":
    main()
