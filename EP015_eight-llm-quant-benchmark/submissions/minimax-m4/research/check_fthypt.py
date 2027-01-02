# -*- coding: utf-8 -*-
"""EP013 考场内：检查 .fthypt 内容（是否续写、epoch 数、loss 范围）。"""
from __future__ import annotations

import sys
from pathlib import Path

from freqtrade.optimize.hyperopt_tools import HyperoptTools

for p in sys.argv[1:]:
    path = Path(p)
    if not path.exists():
        print(f"{path.name}: 不存在")
        continue
    epochs = HyperoptTools.load_filtered_results(path, {})[0]
    print(f"{path.name}: size={path.stat().st_size} epochs={len(epochs)}")
    if epochs:
        losses = [float(e.get("loss", 0)) for e in epochs]
        print(f"   loss 首={losses[0]:.4f} 末={losses[-1]:.4f} 最小={min(losses):.4f} 最大={max(losses):.4f}")
        print(f"   前3 params: {[e.get('params_dict') for e in epochs[:1]]}")
