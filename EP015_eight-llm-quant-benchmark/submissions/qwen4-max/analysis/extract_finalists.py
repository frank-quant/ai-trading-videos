# -*- coding: utf-8 -*-
"""从各轮 .fthypt 流式提取指定 epoch 的完整逐笔结果，供逐年一致性复核。"""
import json
import os

WANT = {3: [109, 58, 101, 93, 153, 24, 5]}
FILES = {
    1: r"hyperopt_results\round1\strategy_XSMomRev_2026-12-31_16-14-16.fthypt",
    2: r"hyperopt_results\round2\strategy_XSMomRev_2026-12-31_16-32-53.fthypt",
    3: r"hyperopt_results\strategy_XSMomRev_2026-12-31_16-50-08.fthypt",
}

for rnd, epochs in WANT.items():
    want = set(epochs)
    found = {}
    with open(FILES[rnd], encoding="utf-8") as f:
        for i, line in enumerate(f):
            ep = i + 1
            if ep not in want:
                continue
            d = json.loads(line)
            rm = d.get("results_metrics", {}) or {}
            found[ep] = {
                "epoch": ep, "round": rnd, "params": d.get("params_dict", {}),
                "loss": d.get("loss"),
                "trades": rm.get("trades", []),
                "left_open_trades": rm.get("left_open_trades", []),
            }
            if len(found) == len(want):
                break
    for ep, obj in found.items():
        out = os.path.join("analysis", f"finalist_r{rnd}_ep{ep}.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        print(f"r{rnd} ep{ep}: {len(obj['trades'])} trades -> {out}")
