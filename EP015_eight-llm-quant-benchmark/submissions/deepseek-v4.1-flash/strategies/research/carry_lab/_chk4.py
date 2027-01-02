import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research'))
import common as C
mk = C.load_mark(); close = C.load_panel('1d', 'close')
mk_close = mk.reindex(close.index + pd.Timedelta('24h') - pd.Timedelta('1h'))
print(mk_close.dtypes.value_counts(), mk_close.isna().sum().sum())
mr = mk_close.pct_change(); cr = close.pct_change()
print('mr nan', mr.isna().sum().sum(), 'cr nan', cr.isna().sum().sum())
print(mr[['BTC','ETH']].head(4)); print(cr[['BTC','ETH']].head(4))
print('corr btc', mr['BTC'].corr(cr['BTC']))
print('corrwith', mr.corrwith(cr).head())
print('index equal', mr.index.equals(cr.index, 'ignore'), mr.columns.equals(cr.columns))
