# -*- coding: utf-8 -*-
"""汇总所有 Hyperopt 搜索的原始 .fthypt 与 hyperopt_trials.jsonl，生成完整 hyperopt_results.json。
用法(容器内): python strategies/_aggregate_hyperopt.py --model <名称> --out <路径>
每轮搜索的 jsonl 放在对应 .fthypt 同目录（或该目录的 hyperopt_trials.jsonl），按 loss 值配对。
"""
import argparse
import glob
import json
import os
from pathlib import Path

from freqtrade.optimize.hyperopt_tools import HyperoptTools

UD = "/freqtrade/user_data"


def jsonl_for(fthypt: Path):
    stem = fthypt.stem
    cands = [fthypt.with_suffix(".jsonl"), fthypt.parent / "hyperopt_trials.jsonl",
             Path(UD) / f"{stem}.jsonl", Path(UD) / "hyperopt_trials.jsonl"]
    for p in cands:
        if p.is_file():
            return p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", default=f"{UD}/hyperopt_results.json")
    a = ap.parse_args()
    files = sorted(glob.glob(f"{UD}/hyperopt_results/**/*.fthypt", recursive=True),
                   key=lambda p: os.path.getmtime(p))
    trials, sources = [], []
    for f in files:
        path = Path(f)
        epochs = HyperoptTools.load_filtered_results(path, {})[0]
        by_loss = {}
        jl = jsonl_for(path)
        if jl:
            for line in jl.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                    by_loss.setdefault(round(float(r.get("loss", 0)), 6), r)
                except Exception:
                    continue
        matched = 0
        for ep in epochs:
            r = by_loss.get(round(float(ep.get("loss", 0)), 6))
            if r:
                matched += 1
            trials.append({"epoch": len(trials) + 1,
                           "params": ep.get("params_dict", {}),
                           "train_sharpe": r.get("train_sharpe") if r else None,
                           "valid_sharpe": r.get("valid_sharpe") if r else None})
        sources.append({"fthypt": str(path), "jsonl": str(jl) if jl else None,
                        "n_epochs": len(epochs), "matched": matched})
        print(f"[agg] {path.name}: {len(epochs)} epochs, {matched} matched, jsonl={jl}")
    out = {"model": a.model, "n_epochs": len(trials), "trials": trials}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path(f"{UD}/hyperopt_results/_aggregation_sources.json").write_text(
        json.dumps(sources, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[agg] total={len(trials)} -> {a.out}")
    good = [t for t in trials if t["valid_sharpe"] is not None]
    good.sort(key=lambda t: -t["valid_sharpe"])
    for t in good[:15]:
        print(f"  ep{t['epoch']:4d} ts={t['train_sharpe']} vs={t['valid_sharpe']} {t['params']}")


if __name__ == "__main__":
    main()
