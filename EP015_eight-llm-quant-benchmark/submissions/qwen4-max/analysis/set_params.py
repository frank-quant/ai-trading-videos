# -*- coding: utf-8 -*-
"""把指定试验的 buy 参数写入策略参数文件（freqtrade 自动加载），用于独立复核。

用法: python analysis/set_params.py --trials analysis/round1_trials.json --epoch 465
写入前若已有参数文件，先备份到 analysis/param_backup_<时间戳>.json。
"""
import argparse
import json
import os
import shutil
import time
from datetime import datetime, timezone

STRAT = "XSMomRev"
PARAM_FILE = os.path.join("strategies", f"{STRAT}.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", required=True)
    ap.add_argument("--epoch", type=int, required=True)
    a = ap.parse_args()
    trials = json.load(open(a.trials, encoding="utf-8"))
    t = [x for x in trials if x["epoch"] == a.epoch]
    if not t:
        raise SystemExit(f"epoch {a.epoch} 不存在")
    t = t[0]
    if os.path.exists(PARAM_FILE):
        bak = os.path.join("analysis", f"param_backup_{time.strftime('%Y%m%dT%H%M%S')}.json")
        shutil.copy2(PARAM_FILE, bak)
        print(f"已备份旧参数文件 -> {bak}")
    doc = {
        "strategy_name": STRAT,
        "params": {
            "roi": {"0": 100},
            "stoploss": {"stoploss": -0.99},
            "trailing": {"trailing_stop": False, "trailing_stop_positive": None,
                         "trailing_stop_positive_offset": 0.0,
                         "trailing_only_offset_is_reached": False},
            "max_open_trades": {"max_open_trades": 20},
            "buy": t["params"],
        },
        "ft_stratparam_v": 1,
        "export_time": datetime.now(timezone.utc).isoformat(),
    }
    with open(PARAM_FILE, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print(f"已写入 {PARAM_FILE}: epoch={a.epoch} loss={t['loss']} "
          f"train={t['train_sharpe']} valid={t['valid_sharpe']}")
    print(json.dumps(t["params"], ensure_ascii=False))


if __name__ == "__main__":
    main()
