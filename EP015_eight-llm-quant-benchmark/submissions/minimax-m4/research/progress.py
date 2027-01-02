# -*- coding: utf-8 -*-
"""EP013 考场内：hyperopt 进度与当前最优（只看已完成的 jsonl 记录）。"""
import json
import sys
from pathlib import Path

import numpy as np

p = Path("/freqtrade/user_data/hyperopt_trials.jsonl")
rows = []
for line in p.read_text(encoding="utf-8").splitlines():
    if line.strip():
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
n = len(rows)
vs = [r["valid_sharpe"] for r in rows if r.get("valid_sharpe") is not None]
ts = [r["train_sharpe"] for r in rows if r.get("train_sharpe") is not None]
loss = [r["loss"] for r in rows if r.get("loss") is not None]
print(f"累计试验={n}  (本轮={n - 20})")
if vs:
    bi = int(np.argmax(vs))
    print(f"当前最佳 valid_sharpe={vs[bi]:.4f}  对应 train={ts[bi] if bi < len(ts) else '?'}")
    print(f"valid>1.5: {sum(1 for v in vs if v > 1.5)}  valid>2.0: {sum(1 for v in vs if v > 2.0)}  "
          f"valid<1.0: {sum(1 for v in vs if v < 1.0)}")
    print(f"best loss={min(loss):.4f}  loss<=-1.6688(默认基线): {sum(1 for x in loss if x <= -1.6688)}")
