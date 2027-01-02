import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research'))
import common as C
mk = C.load_mark()
for tf, step, lag in [('1d', pd.Timedelta('24h'), pd.Timedelta('1h')), ('4h', pd.Timedelta('4h'), pd.Timedelta('1h'))]:
    close = C.load_panel(tf, 'close')
    mk_close = mk.reindex(close.index + step - lag); mk_close.index = close.index
    mr = mk_close.pct_change(); cr = close.pct_change()
    basis = mk_close / close - 1.0
    print(f'\n{tf} mark avail={mk_close.notna().mean().mean():.4f}  corr(mark ret, close ret)={mr.corrwith(cr).mean():.4f}  beta={float((mr*cr).sum().sum()/(cr*cr).sum().sum()):.4f}')
    print('basis bp mean/std/q01/q50/q99:', round(float(basis.stack().mean())*1e4,2), round(float(basis.stack().std())*1e4,2), (basis.stack().quantile([0.01,0.5,0.99])*1e4).round(1).to_dict())
    fwd = close.shift(-1) / close - 1.0
    for nm, sig in [('basis', basis), ('markret', mr), ('closeret', cr), ('mark-close ret', mr-cr)]:
        c = sig.corrwith(fwd, axis=1)
        print(f'  mean xs corr({nm}_t, fwd): {c.mean():.4f}  t~ {c.mean()/c.std()*np.sqrt(len(c)):.2f}')
    # demeaned basis as premium: close/mark - 1
    prem = close / mk_close - 1.0
    c = prem.corrwith(fwd, axis=1)
    print(f'  premium(close/mark-1) xs corr fwd: {c.mean():.4f} t~{c.mean()/c.std()*np.sqrt(len(c)):.2f}')
