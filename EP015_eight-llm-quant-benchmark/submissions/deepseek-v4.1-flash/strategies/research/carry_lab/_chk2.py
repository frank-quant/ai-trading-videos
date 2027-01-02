import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research'))
import common as C
mk = C.load_mark(); print(mk.index[:3], mk.index[-3:], mk.shape)
close = C.load_panel('1d', 'close')
idx = close.index + pd.Timedelta('24h') - pd.Timedelta('1h')
print(idx[:3], idx[-3:])
x = mk.reindex(idx)
print(x.notna().mean().mean(), x.head(2))
print('overlap', len(mk.index.intersection(idx)))
# funding notna counts per day
fr = C.load_funding()
nn = fr.notna().sum(axis=1)
print('non-nan per timestamp value counts:', nn.value_counts().to_dict())
print('total non-nan events per coin:', fr.notna().sum().to_dict())
dd = fr.notna().groupby(fr.index.floor('D')).sum()
print('days coin has !=3 events:', (dd!=3).sum().to_dict())
for c in ['BTC','SOL','ETH']:
    days = dd.index[(dd[c]!=3)]
    print(c, 'n days !=3:', len(days), days[:6].tolist())
