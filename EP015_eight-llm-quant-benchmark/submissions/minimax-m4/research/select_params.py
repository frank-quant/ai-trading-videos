# -*- coding: utf-8 -*-
"""EP013 考场内：选参辅助——在 hyperopt 试验上做「平台 vs 尖峰」稳健性评估。

单纯取 loss 最小的试验会被「赢家诅咒」抬高（900 次试验里的最大值天然偏高）。
本脚本对每个试验计算它在【归一化参数空间】中 K 近邻的平均 loss，
用于识别「周围一圈也都不错」的参数点（平台），而不是孤立尖峰。

仅作选参参考；最终选择规则与理由写入 run.md。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path("/freqtrade/user_data/hyperopt_results.json")


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    data = json.loads(src.read_text(encoding="utf-8"))
    rows = []
    for t in data["trials"]:
        if t.get("valid_sharpe") is None or t.get("loss") is None:
            continue
        r = {"epoch": t["epoch"], "round": t.get("round"), "loss": t["loss"],
             "train": t["train_sharpe"], "valid": t["valid_sharpe"],
             "n_train": t.get("n_train"), "n_valid": t.get("n_valid")}
        r.update(t.get("params") or {})
        rows.append(r)
    df = pd.DataFrame(rows)
    params = [c for c in df.columns
              if c not in ("epoch", "round", "loss", "train", "valid", "n_train", "n_valid")]
    X = df[params].astype("float64")
    # 归一化到 [0,1]；类别型（gate_bars）同样线性归一
    rng = (X.max() - X.min()).replace(0, 1.0)
    Xn = ((X - X.min()) / rng).to_numpy()
    loss = df["loss"].to_numpy()
    n = len(df)
    nb_loss = np.zeros(n)
    for i in range(n):
        d = np.sqrt(((Xn - Xn[i]) ** 2).sum(axis=1))
        idx = np.argsort(d)[1:k + 1]
        nb_loss[i] = loss[idx].mean()
    df["nb_loss"] = nb_loss
    df["nb_gain"] = df["nb_loss"] - df["loss"]

    print(f"试验数={n}  近邻 K={k}")
    print("\n=== 按 loss 最小的 12 个 ===")
    print(df.nsmallest(12, "loss")[["epoch", "loss", "train", "valid", "nb_loss"] + params].to_string(index=False))
    print("\n=== 按邻域平均 loss 最小的 12 个（平台型）===")
    print(df.nsmallest(12, "nb_loss")[["epoch", "loss", "train", "valid", "nb_loss"] + params].to_string(index=False))
    print("\n=== 尖峰程度：loss 最小者的邻域平均 loss ===")
    best = df.loc[df["loss"].idxmin()]
    print(f"  best epoch={int(best['epoch'])} loss={best['loss']:.4f} nb_loss={best['nb_loss']:.4f} "
          f"train={best['train']:.3f} valid={best['valid']:.3f}")
    print("\n=== train 与 valid 都过的候选（train>=0.5 且 valid>=1.5）按 loss 排序 ===")
    cand = df[(df["train"] >= 0.5) & (df["valid"] >= 1.5)]
    print(f"  候选数={len(cand)}")
    if len(cand):
        print(cand.nsmallest(12, "loss")[["epoch", "loss", "train", "valid", "nb_loss"] + params].to_string(index=False))


if __name__ == "__main__":
    main()
