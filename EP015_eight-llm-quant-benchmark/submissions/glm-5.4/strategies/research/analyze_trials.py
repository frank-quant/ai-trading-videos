# -*- coding: utf-8 -*-
"""分析 hyperopt 试验记录：各参数的边际表现、不同选参准则下的最优试验。
用法: python -I analyze_trials.py <hyperopt_results_roundN.json> [...]"""
import json, sys
import pandas as pd
pd.set_option("display.width", 220); pd.set_option("display.max_columns", 30)
dfs = []
for i, f in enumerate(sys.argv[1:], 1):
    d = json.load(open(f, encoding="utf-8"))
    t = pd.DataFrame([{**tr["params"], "train": tr["train_sharpe"], "valid": tr["valid_sharpe"],
                       "loss": -(tr["valid_sharpe"] - 0.5 * max(0, tr["train_sharpe"] - tr["valid_sharpe"])),
                       "round": i, "epoch": tr["epoch"]} for tr in d["trials"] if tr["valid_sharpe"] is not None])
    dfs.append(t)
df = pd.concat(dfs, ignore_index=True)
df["min_tv"] = df[["train", "valid"]].min(axis=1)
df["sum_tv"] = df["train"] + df["valid"]
print(f"试验数={len(df)}  train: mean={df.train.mean():.3f} sd={df.train.std():.3f} max={df.train.max():.3f} | valid: mean={df.valid.mean():.3f} sd={df.valid.std():.3f} max={df.valid.max():.3f}")
print(f"相关系数 train~valid = {df.train.corr(df.valid):.3f}")
print("\n=== 各参数取值的平均 (train, valid, min_tv, 次数) ===")
for p in ["n_side", "exit_buffer", "min_hold", "w_hi", "w_bpos", "w_fund", "bpos_window", "fund_window"]:
    g = df.groupby(p).agg(train=("train", "mean"), valid=("valid", "mean"), min_tv=("min_tv", "mean"), n=("train", "size"))
    print(f"-- {p} --"); print(g.round(3).to_string())
print("\n=== 按不同准则的前 8 名 ===")
for col in ["valid", "min_tv", "sum_tv", "train"]:
    print(f"-- top by {col} --")
    print(df.sort_values(col, ascending=False).head(8)[["round", "epoch", "n_side", "exit_buffer", "min_hold", "w_hi", "w_bpos", "w_fund", "bpos_window", "fund_window", "train", "valid"]].round(3).to_string(index=False))
