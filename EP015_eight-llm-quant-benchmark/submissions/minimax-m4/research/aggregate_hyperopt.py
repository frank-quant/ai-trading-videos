# -*- coding: utf-8 -*-
"""EP013 考场内：把多轮 Hyperopt 搜索完整汇总成 hyperopt_results.json。

原卷导出器 export_hyperopt.py 只读「最新一份 .fthypt」，多轮搜索会漏报前面的试验。
本脚本按轮次目录逐个读取 .fthypt 与该轮自己的 hyperopt_trials.jsonl，
用 loss 值做 join key 配对（并行安全），输出统一 schema 的全部试验。

用法（容器内）:
    python aggregate_hyperopt.py --model <模型名> [--rounds dir1 dir2 ...]
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

import numpy as np

USERDIR = "/freqtrade/user_data"


def load_round(round_dir: Path, strategy: str):
    from freqtrade.optimize.hyperopt_tools import HyperoptTools

    fts = sorted(round_dir.glob("*.fthypt"))
    if not fts:
        raise SystemExit(f"[agg] {round_dir} 里没有 .fthypt")
    epochs = []
    for f in fts:
        epochs.extend(HyperoptTools.load_filtered_results(f, {})[0])
    by_loss = {}
    jl = round_dir / "hyperopt_trials.jsonl"
    if jl.exists():
        for line in jl.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            by_loss.setdefault(round(float(r.get("loss", 0)), 6), r)
    trials, matched = [], 0
    for ep in epochs:
        r = by_loss.get(round(float(ep.get("loss", 0)), 6))
        matched += 1 if r else 0
        trials.append({
            "params": ep.get("params_dict", {}),
            "train_sharpe": r.get("train_sharpe") if r else None,
            "valid_sharpe": r.get("valid_sharpe") if r else None,
            "loss": float(ep.get("loss", 0)) if ep.get("loss") is not None else None,
            "n_train": r.get("n_train") if r else None,
            "n_valid": r.get("n_valid") if r else None,
        })
    return trials, matched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--rounds", nargs="*", default=None)
    ap.add_argument("--out", default=os.path.join(USERDIR, "hyperopt_results.json"))
    a = ap.parse_args()

    root = Path(USERDIR) / "hyperopt_results"
    if a.rounds:
        dirs = [Path(r) for r in a.rounds]
    else:
        dirs = sorted([d for d in root.iterdir() if d.is_dir()], key=lambda p: p.name)

    all_trials, report = [], []
    epoch = 0
    for d in dirs:
        trials, matched = load_round(d, a.model)
        for t in trials:
            epoch += 1
            rec = {"epoch": epoch, "round": d.name, **t}
            all_trials.append(rec)
        report.append({"round": d.name, "n_epochs": len(trials), "matched": matched})
        print(f"[agg] {d.name}: {len(trials)} trials, {matched} 配对上 train/valid")

    out = {"model": a.model, "n_epochs": len(all_trials), "trials": all_trials}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[agg] 合计 {len(all_trials)} trials -> {a.out}")
    print("[agg] 轮次明细:", json.dumps(report, ensure_ascii=False))
    vs = [t["valid_sharpe"] for t in all_trials if t["valid_sharpe"] is not None]
    if vs:
        best = max(all_trials, key=lambda t: (t["valid_sharpe"] if t["valid_sharpe"] is not None else -1e9))
        print(f"[agg] 全局最佳 valid_sharpe={best['valid_sharpe']:.4f} @epoch {best['epoch']} "
              f"({best['round']}) params={best['params']}")


if __name__ == "__main__":
    main()
