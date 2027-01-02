# -*- coding: utf-8 -*-
"""EP013 考场内：最终选参（综合目标函数 loss、训练段夏普、全期回撤与换手）。

规则（写入 design.md §8.1 与 run.md）：
  1. 候选必须「训练段也成立」：train_sharpe >= 0.40；
  2. 在 1 的基础上按 loss（越小越好）排序；
  3. loss 差距 < 0.02 视为并列，优先全期最大回撤更小者；
  4. 输出纯 loss 最优者作为对照，供评审直接替换。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from freqtrade.optimize.hyperopt_tools import HyperoptTools

USERDIR = Path("/freqtrade/user_data")


def load_round(round_dir: Path):
    epochs = []
    for f in sorted(round_dir.glob("*.fthypt")):
        epochs.extend(HyperoptTools.load_filtered_results(f, {})[0])
    by_loss = {}
    jl = round_dir / "hyperopt_trials.jsonl"
    if jl.exists():
        for line in jl.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                by_loss.setdefault(round(float(r.get("loss", 0)), 6), r)
    rows = []
    for ep in epochs:
        loss = float(ep.get("loss", 0))
        r = by_loss.get(round(loss, 6))
        m = ep.get("results_metrics") or {}
        row = {
            "round": round_dir.name,
            "loss": loss,
            "train": r.get("train_sharpe") if r else None,
            "valid": r.get("valid_sharpe") if r else None,
            "n_train": r.get("n_train") if r else None,
            "n_valid": r.get("n_valid") if r else None,
            "max_dd": m.get("max_drawdown_account"),
            "profit_total": m.get("profit_total"),
            "trades": m.get("total_trades"),
            "wallet_sharpe": m.get("sharpe"),
            "calmar": m.get("calmar"),
        }
        row.update(ep.get("params_dict", {}))
        rows.append(row)
    return rows


def main():
    dirs = sorted([d for d in (USERDIR / "hyperopt_results").iterdir() if d.is_dir()],
                  key=lambda p: p.name)
    rows = []
    for d in dirs:
        rows.extend(load_round(d))
    df = pd.DataFrame(rows)
    df = df[df["valid"].notna()].copy()
    params = [c for c in df.columns
              if c not in ("round", "loss", "train", "valid", "n_train", "n_valid",
                           "max_dd", "profit_total", "trades", "wallet_sharpe", "calmar")]
    cols = ["loss", "train", "valid", "n_valid", "max_dd", "profit_total", "trades",
            "wallet_sharpe", "calmar"] + params
    print(f"试验总数={len(df)}  轮次={df['round'].value_counts().to_dict()}")
    print("\n=== 纯 loss 最优 top 8（对照）===")
    print(df.nsmallest(8, "loss")[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    cand = df[df["train"] >= 0.40].copy()
    print(f"\n=== 训练段也成立的候选数={len(cand)} ===")
    if len(cand) == 0:
        print("无候选")
        return
    best = cand["loss"].min()
    near = cand[cand["loss"] <= best + 0.02]
    near = near.sort_values(["max_dd", "loss"])
    print(f"loss 最优={best:.4f}，并列区间(loss<=best+0.02)内 {len(near)} 个：")
    print(near.head(10)[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    pick = near.iloc[0]
    print("\n=== 选定 ===")
    print({k: pick[k] for k in params})
    print({k: (None if pd.isna(pick[k]) else round(float(pick[k]), 4))
           for k in ["loss", "train", "valid", "max_dd", "profit_total", "trades", "wallet_sharpe"]})
    out = {"params": {k: (int(pick[k]) if isinstance(pick[k], (int,)) else float(pick[k])) for k in params},
           "loss": float(pick["loss"]), "train_sharpe": float(pick["train"]),
           "valid_sharpe": float(pick["valid"]), "round": pick["round"]}
    (USERDIR / "research" / "selected_params.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 research/selected_params.json")


if __name__ == "__main__":
    main()
