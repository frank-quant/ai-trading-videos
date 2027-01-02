import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research', 'carry_lab'))
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research'))
import carry_lib as L, common as C
m4 = L.Market('4h')
score = m4.mom(20, skip_days=1, vol_adj=True, vol_days=20)
w = L.rebalance(score, every_days=1, n_long=4, n_short=4)
print('mean gross exposure:', float(w.abs().sum(axis=1).mean()))
print(w.iloc[120:132].round(3).to_string())
# turnover by bar
held = w.shift(1); delta = held.diff().fillna(0)
to = delta.abs().sum(axis=1)
print('turnover by bar around day:', to.iloc[120:132].round(3).tolist())
print('mean |dw| per bar:', float(to.mean()), 'sum per day:', float(to.groupby(to.index.floor('D')).sum().mean()))
print('nonzero turnover bars per day:', to[to>1e-9].groupby(to[to>1e-9].index.floor('D')).size().value_counts().head())
# compare close4h to 1d
c1 = C.load_panel('1d','close'); c4 = m4.close
print('BTC 4h 20:00 vs 1d close max diff:', float((c4[c4.index.hour==20].set_axis(c4.index[c4.index.hour==20].floor('D'))['BTC'] - c1['BTC']).abs().max()))
# equal-weight universe daily vol
ew4 = c4.pct_change().mean(axis=1); ew1 = c1.pct_change().mean(axis=1)
print('EW daily vol 4h-agg:', float(ew4.groupby(ew4.index.floor('D')).sum().std()), '1d:', float(ew1.std()))
# bar returns stats
print('4h bar ret std:', float(c4.pct_change().stack().std()), '1d bar ret std:', float(c1.pct_change().stack().std()))
# check 4h open vs previous close
op = m4.open
print('open[t]/close[t-1]-1 std (4h):', float((op/ c4.shift(1)-1).stack().std()))
print('open[t]/close[t-1]-1 mean (4h):', float((op/ c4.shift(1)-1).stack().mean()))
# 4h daily close-to-close vs 1d
d4 = c4.groupby(c4.index.floor('D')).last().pct_change(); d1 = c1.pct_change()
print('daily close-to-close corr:', float(d4.stack().corr(d1.stack())))
print('daily close-to-close std:', float(d4.stack().std()), float(d1.stack().std()))
