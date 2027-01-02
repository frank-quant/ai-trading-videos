import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research'))
import common as C
mk = C.load_mark()
for tf, step, lag in [('1d', pd.Timedelta('24h'), pd.Timedelta('1h')), ('4h', pd.Timedelta('4h'), pd.Timedelta('1h'))]:
    close = C.load_panel(tf, 'close')
    mk_close = mk.reindex(close.index + step - lag)
    mr = mk_close.pct_change(); cr = close.pct_change()
    basis = mk_close / close - 1.0
    print(tf, 'avail', float(mk_close.notna().mean().mean()))
    print('corr', mr.corrwith(cr).round(3).to_dict())
    print('beta', round(float((mr*cr).sum().sum()/(cr*cr).sum().sum()), 4))
    print('basis bp mean/std/q01/q50/q99:', round(float(basis.stack().mean())*1e4,2), round(float(basis.stack().std())*1e4,2), (basis.stack().quantile([0.01,0.5,0.99])*1e4).round(1).to_dict())
    fwd = close.shift(-1) / close - 1.0
    xs_corr = basis.corrwith(fwd, axis=1)
    print('mean xs corr(basis_t, fwd):', round(float(xs_corr.mean()), 4), 't~', round(float(xs_corr.mean()/xs_corr.std()*np.sqrt(len(xs_corr))), 2))
    xs_corr2 = mr.corrwith(fwd, axis=1)
    print('mean xs corr(markret_t, fwd):', round(float(xs_corr2.mean()), 4), 't~', round(float(xs_corr2.mean()/xs_corr2.std()*np.sqrt(len(xs_corr2))), 2))
# SOL raw funding file
raw = pd.read_feather(os.path.join(C.DATA_ROOT, 'SOL_USDT_USDT-1h-funding_rate.feather'))
raw['date'] = pd.to_datetime(raw['date'], utc=True)
sub = raw.set_index('date').loc['2022-11-08':'2022-11-20']
print('\nSOL raw funding rows:', len(sub), 'non-null open:', sub['open'].notna().sum())
print(sub[sub['open'].notna()][['open']].to_string())
