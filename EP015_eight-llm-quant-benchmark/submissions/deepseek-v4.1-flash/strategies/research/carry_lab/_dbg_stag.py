import os, sys, importlib, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(),'strategies','research','carry_lab'))
sys.path.insert(0, os.path.join(os.getcwd(),'strategies','research'))
import carry_lib as L
R = importlib.import_module('08_robust'); F = R.F; D = importlib.import_module('10_stagger_detail')
m = L.Market('1d')
spec = dict(type='carry', cfg=(3,7,6))
w_st = D.staggered_weights(m, spec, 7, 'none', None)
w_tr, _ = D.trailing_smoothed(m, spec, 'none', None)
idx = m.index
for t in [50, 100, 200, 500, 1000]:
    a = w_st.iloc[t]; b = w_tr.iloc[t]
    print('t',t, idx[t].date(), 'L1 diff', round(float((a-b).abs().sum()),4), 'gross st', round(float(a.abs().sum()),3), 'gross tr', round(float(b.abs().sum()),3))
    if t==100:
        print('st pos:', {c:round(v,3) for c,v in a.items() if abs(v)>1e-9})
        print('tr pos:', {c:round(v,3) for c,v in b.items() if abs(v)>1e-9})
# targets each of last 7 days
score = -m.funding(3,'mean')
raw = L.weights_from_score(score, 6, 6, 0.5, 0.5)
print('\nraw last 7 days at t=100:')
for t in range(94,101):
    print(t, idx[t].date(), {c:round(v,3) for c,v in raw.iloc[t].items() if abs(v)>1e-9})
print('raw mean:', {c: round(v,3) for c,v in raw.iloc[94:101].mean(axis=0).items() if abs(v)>1e-9})
