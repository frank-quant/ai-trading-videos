import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research', 'carry_lab'))
import carry_lib as L
m4 = L.Market('4h')
score = m4.mom(20, skip_days=1, vol_adj=True, vol_days=20)
print('score non-nan rows:', int(score.notna().any(axis=1).sum()), 'first valid', score.dropna(how='all').index[0])
idx = score.index; every=6; offset=5
mask = np.zeros(len(idx), dtype=bool); mask[offset::every]=True
print('mask count', mask.sum(), 'first mask idx', np.where(mask)[0][:5])
s = score.copy(); s.loc[~mask] = np.nan
print('s non-nan rows:', int(s.notna().any(axis=1).sum()))
w = L.weights_from_score(s, 4, 4)
print('w nonzero rows:', int((w.abs().sum(axis=1)>0).sum()))
wf = w.ffill().fillna(0.0)
print('wf nonzero rows:', int((wf.abs().sum(axis=1)>0).sum()), 'mean gross', float(wf.abs().sum(axis=1).mean()))
# check a specific range
print(wf.iloc[131:140].abs().sum(axis=1).round(3).to_string())
