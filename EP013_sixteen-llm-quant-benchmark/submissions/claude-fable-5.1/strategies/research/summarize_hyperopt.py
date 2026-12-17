# -*- coding: utf-8 -*-
"""汇总【全部】Hyperopt 搜索（多轮）：读取 hyperopt_results/ 及其归档子目录中的每一份 .fthypt 与配套的 hyperopt_trials.jsonl，
按 loss 值配对 train/valid sharpe（与 export_hyperopt.py 同样的 join 规则），输出 hyperopt_results.json（规定 schema，trials 连续编号）
并打印按 loss 排序的前 N 条。宿主机运行：python -I strategies/research/summarize_hyperopt.py --model <name>
.fthypt 为 jsonlines（每行一个 epoch，含 params_dict / loss / results_metrics 等）。"""
import argparse, glob, json, os, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read_jsonl(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "hyperopt_results.json"))
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args()
    # 搜索轮次：hyperopt_results/<run_dir>/ 下各有一份 .fthypt + hyperopt_trials.jsonl（归档），
    # 以及 hyperopt_results/*.fthypt + 根目录 hyperopt_trials.jsonl（最新一轮，未归档）
    runs = []
    for d in sorted(glob.glob(os.path.join(ROOT, "hyperopt_results", "run*"))):
        fts = sorted(glob.glob(os.path.join(d, "*.fthypt")))
        jl = os.path.join(d, "hyperopt_trials.jsonl")
        for ft in fts:
            runs.append((os.path.basename(d), ft, jl))
    for ft in sorted(glob.glob(os.path.join(ROOT, "hyperopt_results", "*.fthypt")), key=os.path.getmtime):
        runs.append(("latest", ft, os.path.join(ROOT, "hyperopt_trials.jsonl")))
    trials = []
    sources = []
    k = 0
    for run_name, ft, jl in runs:
        epochs = read_jsonl(ft)
        by_loss = {}
        if os.path.exists(jl):
            for r in read_jsonl(jl):
                by_loss.setdefault(round(float(r.get("loss", 0)), 6), r)
        matched = 0
        for i, ep in enumerate(epochs):
            k += 1
            r = by_loss.get(round(float(ep.get("loss", 0)), 6))
            rec = {"epoch": k, "run": run_name, "run_epoch": i + 1, "params": ep.get("params_dict", {}),
                   "loss": ep.get("loss"),
                   "train_sharpe": r.get("train_sharpe") if r else None,
                   "valid_sharpe": r.get("valid_sharpe") if r else None,
                   "n_train": r.get("n_train") if r else None, "n_valid": r.get("n_valid") if r else None}
            matched += 1 if r else 0
            trials.append(rec)
        sources.append({"run": run_name, "fthypt": os.path.relpath(ft, ROOT), "trials_jsonl": os.path.relpath(jl, ROOT),
                        "n_epochs": len(epochs), "n_matched": matched})
    out = {"model": a.model, "n_epochs": len(trials), "sources": sources, "trials": trials}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"[summarize] runs={len(sources)} total_epochs={len(trials)} -> {a.out}")
    for s in sources:
        print("  ", s)
    good = [t for t in trials if t["loss"] is not None]
    good.sort(key=lambda t: t["loss"])
    print(f"\n按 loss 排序前 {a.top}：")
    for t in good[: a.top]:
        print(f"  #{t['epoch']:4d} loss={t['loss']:8.4f} trainSR={t['train_sharpe']} validSR={t['valid_sharpe']} nT={t['n_train']} nV={t['n_valid']} params={t['params']}")


if __name__ == "__main__":
    main()
