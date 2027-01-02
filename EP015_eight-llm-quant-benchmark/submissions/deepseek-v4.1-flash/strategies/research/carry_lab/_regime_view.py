import pandas as pd, numpy as np, os
p = os.path.join('strategies','research','carry_lab')
agg = pd.read_csv(os.path.join(p,'regime_filter_summary.csv'))
print('===== top 30 by d_va =====')
print(agg.head(30).round(3).to_string(index=False))
df = pd.read_csv(os.path.join(p,'regime_1d.csv'))
base = df[df.family=='base'].set_index('base')
sel = ['voltarget_0.4_min0.3','voltarget_0.6_min0.5','voltarget_0.8_min0.3','vol_high0.6_low0.3','vol_high0.8_low0.3',
       'trend_ma200_low0.3_both','trend_ma200_low0.5_both','trend_ma200_AND_voltarget06','trend_ma100_low0.3_both',
       'btcdd_gt-0.3_low0.3','btcdd_gt-0.4_low0.3','fund_low_lt0.0_low0.3','breadth_ma50_thr0.4_low0.5',
       'trend_ma200_low0.5_short','fund_high_gt0.8_low0.3']
for col in ['tr_sh','va_sh','to']:
    piv = df[df.filt.isin(sel)].pivot(index='base', columns='filt', values=col)[sel]
    bl = base[col]
    piv.insert(0,'BASE',bl)
    print(f'\n===== {col} =====')
    print(piv.round(2).to_string())
