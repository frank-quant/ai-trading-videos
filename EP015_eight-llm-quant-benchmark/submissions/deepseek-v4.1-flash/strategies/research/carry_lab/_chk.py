import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research'))
import common as C
fr = C.load_funding(); mk = C.load_mark()
# duplicate timestamps / event spacing
d = fr.groupby(fr.index.floor('D')).size()
print('days with !=3 events:'); print(d[d != 3])
for day in d[d != 3].index[:10]:
    sub = fr[fr.index.floor('D') == day]
    print(day, sub.index.strftime('%H:%M').tolist(), sub['BTC'].round(5).tolist())
# same timestamp duplicate across columns?
print('duplicate index count:', fr.index.duplicated().sum())
# hourly funding timeline around a day with 12
day = d[d != 3].index[0]
raw = pd.read_feather(os.path.join(C.DATA_ROOT, 'BTC_USDT_USDT-1h-funding_rate.feather'))
raw['date'] = pd.to_datetime(raw['date'], utc=True)
print(raw.set_index('date').loc[str(day.date())].to_string())
# mark alignment strict
for tf, step, lag in [('1d', pd.Timedelta('24h'), pd.Timedelta('1h')), ('4h', pd.Timedelta('4h'), pd.Timedelta('1h'))]:
    close = C.load_panel(tf, 'close')
    mk_close = mk.reindex(close.index + step - lag)
    mr = mk_close.pct_change(); cr = close.pct_change()
    basis = mk_close / close - 1.0
    print(f'\n{tf} mark avail={mk_close.notna().mean().mean():.4f}  corr(mark ret, close ret)={mr.corrwith(cr).mean():.4f}  beta={float((mr*cr).sum().sum()/(cr*cr).sum().sum()):.4f}')
    print('basis bp mean/std/q01/q50/q99:', round(float(basis.stack().mean())*1e4,2), round(float(basis.stack().std())*1e4,2), (basis.stack().quantile([0.01,0.5,0.99])*1e4).round(1).to_dict())
    # cross-sectional corr of basis with next-period return sign?
    fwd = close.shift(-1) / close - 1.0
    xs_corr = basis.corrwith(fwd, axis=1)
    print('mean xs corr(basis_t, fwd_return):', round(float(xs_corr.mean()), 4), 't-stat~', round(float(xs_corr.mean()/xs_corr.std()*np.sqrt(len(xs_corr))), 2))
