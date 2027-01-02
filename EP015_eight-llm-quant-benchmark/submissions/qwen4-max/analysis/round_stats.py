# -*- coding: utf-8 -*-
"""试验表稳健性统计：分位数、段间相关、参数平台。"""
import collections
import json
import statistics as st
import sys

path = sys.argv[1] if len(sys.argv) > 1 else r"analysis\round1_trials.json"
ts = json.load(open(path, encoding="utf-8"))
tr = [t["train_sharpe"] for t in ts]
va = [t["valid_sharpe"] for t in ts]
q_tr = st.quantiles(tr, n=10)
q_va = st.quantiles(va, n=10)
print("train 10/50/90分位:", round(q_tr[0], 3), round(q_tr[4], 3), round(q_tr[8], 3))
print("valid 10/50/90分位:", round(q_va[0], 3), round(q_va[4], 3), round(q_va[8], 3))
mt, mv = st.mean(tr), st.mean(va)
cov = sum((a - mt) * (b - mv) for a, b in zip(tr, va)) / len(tr)
print("corr(train,valid) =", round(cov / (st.pstdev(tr) * st.pstdev(va)), 3))
print("valid>3 试验数:", sum(1 for v in va if v > 3), " train>1且valid>1:",
      sum(1 for a, b in zip(tr, va) if a > 1 and b > 1))

for key in ("mom_window", "rev_window", "rev_weight", "n_long", "n_short", "min_hold"):
    g = collections.defaultdict(list)
    for t in ts:
        g[t["params"][key]].append(t["loss"])
    print(f"\n{key} -> 最优loss / 试验数:")
    for k, v in sorted(g.items()):
        print(f"  {k}: {min(v):.3f} / {len(v)}")
