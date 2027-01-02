# -*- coding: utf-8 -*-
"""汇总多轮 hyperopt 的官方导出（export_hyperopt.py 逐轮输出）为交卷用 hyperopt_results.json。
字段遵循 GOAL.md：model / n_epochs / trials[{epoch, params, train_sharpe, valid_sharpe}]，
并额外记录每次试验的来源轮次与 loss，便于独立核验。不编造任何指标：train/valid 原样取自官方导出。
用法: python -I aggregate_hyperopt.py <model> <out.json> <round1.json> <round2.json> ...
"""
import json, sys
model, out = sys.argv[1], sys.argv[2]
sources = [
    {"round": 1, "epochs": 300, "export": "hyperopt_results/round1/hyperopt_results_round1.json",
     "raw_fthypt": "hyperopt_results/round1/strategy_XsTrendCarry_2026-12-31_07-55-01.fthypt",
     "raw_jsonl": "hyperopt_results/round1/hyperopt_trials.jsonl",
     "search_space": "n_side[3,6] exit_buffer[0,0.20] min_hold[0,3] w_hi/w_bpos/w_fund{0.5,1,1.5,2} bpos_window{20,30,45,60} fund_window{3,5,7,14}"},
    {"round": 2, "epochs": 200, "export": "hyperopt_results/round2/hyperopt_results_round2.json",
     "raw_fthypt": "hyperopt_results/round2/strategy_XsTrendCarry_2026-12-31_08-02-56.fthypt",
     "raw_jsonl": "hyperopt_results/round2/hyperopt_trials.jsonl",
     "search_space": "n_side[3,4] exit_buffer[0.06,0.16] min_hold[0,3] w_hi{1.5,2} w_bpos/w_fund{0.5,1} bpos_window{20,30,45,60} fund_window{5,7,14}"},
]
trials, n = [], 0
for src, path in zip(sources, sys.argv[3:]):
    d = json.load(open(path, encoding="utf-8"))
    assert d["n_epochs"] == len(d["trials"]) == src["epochs"], (path, d["n_epochs"], len(d["trials"]))
    for tr in d["trials"]:
        n += 1
        ts, vs = tr["train_sharpe"], tr["valid_sharpe"]
        loss = None if (ts is None or vs is None) else round(-(vs - 0.5 * max(0.0, ts - vs)), 6)
        trials.append({"epoch": n, "params": tr["params"], "train_sharpe": ts, "valid_sharpe": vs,
                       "loss": loss, "round": src["round"], "epoch_in_round": tr["epoch"]})
sel = {"round": 2, "epoch_in_round": 56, "epoch": next(t["epoch"] for t in trials if t["round"] == 2 and t["epoch_in_round"] == 56)}
sel["params"] = next(t["params"] for t in trials if t["epoch"] == sel["epoch"])
sel["train_sharpe"] = next(t["train_sharpe"] for t in trials if t["epoch"] == sel["epoch"])
sel["valid_sharpe"] = next(t["valid_sharpe"] for t in trials if t["epoch"] == sel["epoch"])
sel["note"] = ("最终参数不是 loss 最优试验，而是按“2 参数邻域内 (train+valid)/2 均值最高”的稳健准则选出（见 design.md）。"
               "两轮共 500 次试验全部记录在此，loss 最优为第 2 轮验证夏普 2.68（训练仅 0.34，视为对验证段过拟合而弃用）。")
res = {"model": model, "n_epochs": n, "trials": trials, "rounds": sources, "selected_trial": sel,
       "objective": "loss = -(valid_sharpe - 0.5*max(0, train_sharpe - valid_sharpe))  (EP004ValidLoss, seed=42, -j 20)"}
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"写出 {out}: n_epochs={n}, 有 train/valid 的试验={sum(1 for t in trials if t['valid_sharpe'] is not None)}")
print("selected:", json.dumps(sel, ensure_ascii=False))
