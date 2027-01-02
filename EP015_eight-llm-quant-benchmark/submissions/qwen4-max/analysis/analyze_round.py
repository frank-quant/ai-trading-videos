# -*- coding: utf-8 -*-
"""流式解析 .fthypt(JSONL)，与 hyperopt_trials.jsonl 按 loss 配对，输出紧凑试验表。

用法:
  python analysis/analyze_round.py --fthypt hyperopt_results/xxx.fthypt \
      --jsonl hyperopt_trials.jsonl --out analysis/round1_trials.json
"""
import argparse
import json


KEEP_METRICS = ("total_trades", "profit_total_abs", "profit_total", "sharpe", "sortino",
                "calmar", "max_drawdown_account", "profit_factor", "winrate",
                "trade_count_long", "trade_count_short", "holding_avg_s", "cagr")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fthypt", required=True)
    ap.add_argument("--jsonl", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    by_loss = {}
    with open(a.jsonl, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            by_loss.setdefault(round(float(r.get("loss", 0)), 6), r)

    trials = []
    with open(a.fthypt, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if not line.strip():
                continue
            ep = json.loads(line)
            loss = round(float(ep.get("loss", 0)), 6)
            r = by_loss.get(loss)
            rm = ep.get("results_metrics", {}) or {}
            rec = {
                "epoch": i + 1,
                "params": ep.get("params_dict", {}),
                "loss": loss,
                "train_sharpe": r.get("train_sharpe") if r else None,
                "valid_sharpe": r.get("valid_sharpe") if r else None,
                "n_train": r.get("n_train") if r else None,
                "n_valid": r.get("n_valid") if r else None,
                "metrics": {k: rm.get(k) for k in KEEP_METRICS if k in rm},
            }
            trials.append(rec)
    matched = sum(1 for t in trials if t["train_sharpe"] is not None or t["valid_sharpe"] is not None)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(trials, f, ensure_ascii=False, indent=1)
    print(f"epochs={len(trials)} matched={matched} -> {a.out}")

    scored = [t for t in trials if t["valid_sharpe"] is not None]
    print("\n== 按 loss 最优前10 ==")
    for t in sorted(scored, key=lambda x: x["loss"])[:10]:
        print(f"ep{t['epoch']:>4} loss={t['loss']:.4f} train={t['train_sharpe']:.3f} "
              f"valid={t['valid_sharpe']:.3f} params={t['params']}")
    print("\n== train_sharpe 最高前10 ==")
    for t in sorted(scored, key=lambda x: -(x["train_sharpe"] or -9))[:10]:
        print(f"ep{t['epoch']:>4} loss={t['loss']:.4f} train={t['train_sharpe']:.3f} "
              f"valid={t['valid_sharpe']:.3f} params={t['params']}")
    print("\n== 双段均>1 且 loss 最优前10 ==")
    both = [t for t in scored if (t["train_sharpe"] or 0) > 1.0 and (t["valid_sharpe"] or 0) > 1.0]
    for t in sorted(both, key=lambda x: x["loss"])[:10]:
        print(f"ep{t['epoch']:>4} loss={t['loss']:.4f} train={t['train_sharpe']:.3f} "
              f"valid={t['valid_sharpe']:.3f} params={t['params']}")
    print(f"\n双段均>1 的试验数: {len(both)} / {len(scored)}")


if __name__ == "__main__":
    main()
