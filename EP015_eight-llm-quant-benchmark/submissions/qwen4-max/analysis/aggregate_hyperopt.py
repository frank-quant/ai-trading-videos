# -*- coding: utf-8 -*-
"""多轮 Hyperopt 完整汇总（宿主机运行，无需 freqtrade）。

提供的 export_hyperopt.py 只读最新一份 .fthypt；本脚本汇总全部轮次。
数据源：analysis/roundN_trials.json —— 由 analyze_round.py 流式解析各轮
.fthypt(JSONL) 并与该轮 hyperopt_trials.jsonl 按 loss 值 1:1 配对生成
（与官方导出器同口径），原始件归档于 hyperopt_results/roundN/。

输出规定 schema：model / n_epochs / trials[{epoch, params, train_sharpe,
valid_sharpe}]，另附 loss / round / source 溯源字段与 rounds 汇总。

用法: python analysis/aggregate_hyperopt.py --model <名称> [--out hyperopt_results.json]
"""
import argparse
import glob
import json
import os
import re


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", default="hyperopt_results.json")
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join("analysis", "round*_trials.json")),
                   key=lambda p: int(re.search(r"round(\d+)", p).group(1)))
    if not files:
        raise SystemExit("没有 analysis/roundN_trials.json")

    trials = []
    rounds = []
    offset = 0
    for fp in files:
        rnd = int(re.search(r"round(\d+)", fp).group(1))
        ts = json.load(open(fp, encoding="utf-8"))
        matched = sum(1 for t in ts if t["train_sharpe"] is not None
                      or t["valid_sharpe"] is not None)
        src_dir = os.path.join("hyperopt_results", f"round{rnd}")
        fthypts = [os.path.basename(x) for x in glob.glob(os.path.join(src_dir, "*.fthypt"))]
        for t in ts:
            trials.append({
                "epoch": offset + t["epoch"],
                "params": t["params"],
                "train_sharpe": t["train_sharpe"],
                "valid_sharpe": t["valid_sharpe"],
                "loss": t["loss"],
                "round": rnd,
                "source": f"hyperopt_results/round{rnd}/" + (fthypts[0] if fthypts else "?"),
            })
        rounds.append({"round": rnd, "epochs": len(ts), "matched": matched,
                       "trials_file": fp, "fthypt": fthypts})
        offset += len(ts)
        print(f"round{rnd}: {len(ts)} epochs, matched={matched}")

    result = {"model": a.model, "n_epochs": len(trials), "trials": trials, "rounds": rounds}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(f"总计 {len(trials)} trials -> {a.out}")
    scored = [t for t in trials if t["valid_sharpe"] is not None]
    if scored:
        best = min(scored, key=lambda t: t["loss"])
        print(f"最小loss={best['loss']} @总epoch{best['epoch']} round{best['round']} "
              f"train={best['train_sharpe']} valid={best['valid_sharpe']}")


if __name__ == "__main__":
    main()
