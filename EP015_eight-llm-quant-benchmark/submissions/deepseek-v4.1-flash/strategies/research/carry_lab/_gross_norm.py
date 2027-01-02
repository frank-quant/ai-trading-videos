import os, sys, importlib, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(),'strategies','research','carry_lab'))
sys.path.insert(0, os.path.join(os.getcwd(),'strategies','research'))
import carry_lib as L, common as C
R = importlib.import_module('08_robust'); F=R.F; D=importlib.import_module('10_stagger_detail'); S=importlib.import_module('13_short_detail')
p='strategies/research/carry_lab'
fd = pd.read_csv(os.path.join(p,'finalists_1d.csv'))
print('single-phase avg_gross/avg_positions/max_weight:')
print(fd[['name','avg_gross','avg_positions','max_weight','to']].to_string(index=False,float_format=lambda x:f'{x:.3f}'))
# normalize staggered to gross 1 and evaluate
m = L.Market('1d')
def norm(w):
    g = w.abs().sum(axis=1).replace(0,np.nan)
    return w.div(g, axis=0).fillna(0.0)
tv=('trend_vol', dict(n=200,g=0.3,tv=0.6,gmin=0.5))
cases={
 'S1':('S1_blend_c3n8_a0.5_trendvol', R.BASES['BL_c3n8_a0.5'],14,tv),
 'S2':('S2_blend_c3n6_a0.5_trendvol', R.BASES['BL_c3n6_a0.5'],14,tv),
 'S3':('S3_tilt_k5_l0.75_r7_trendvol', R.BASES['TILT_L14v_k5_l0.75_r7n5'],7,tv),
 'S4':('S4_tilt_k5_l1.5_r10_trendvol', R.BASES['TILT_L14v_k5_l1.5_r10n5'],10,tv),
 'T20s3_none':('T20smooth3none', dict(type='tilt',mom=(20,0,True),k=7,lam=1.5,every=3,n=5),3,None),
 'T20s3_tv':('T20smooth3tv', dict(type='tilt',mom=(20,0,True),k=7,lam=1.5,every=3,n=5),3,tv),
 'T14s3_none':('T14smooth3none', dict(type='tilt',mom=(14,0,True),k=5,lam=1.0,every=3,n=5),3,None),
}
rows=[]
for k,(name,spec,nph,ov) in cases.items():
    w = D.staggered_weights(m,spec,nph, ov[0], ov[1]) if ov else D.staggered_weights(m,spec,nph,'none',None)
    g=w.abs().sum(axis=1)
    wn = norm(w)
    r0=C.evaluate(w,m.open,funding=m.F); r1=C.evaluate(wn,m.open,funding=m.F)
    rows.append({'case':name,'gross':float(g.mean()),'tr0':r0['train']['sharpe'],'va0':r0['valid']['sharpe'],
                 'ar0':r0['train']['ann_return'],'var0':r0['valid']['ann_return'],'mdd0':r0['train']['max_drawdown'],'mddv0':r0['valid']['max_drawdown'],'to0':r0['turnover_per_year'],
                 'tr1':r1['train']['sharpe'],'va1':r1['valid']['sharpe'],'ar1':r1['train']['ann_return'],'var1':r1['valid']['ann_return'],'mdd1':r1['train']['max_drawdown'],'mddv1':r1['valid']['max_drawdown'],'to1':r1['turnover_per_year']})
df=pd.DataFrame(rows)
df.to_csv(os.path.join(p,'gross_normalized_check.csv'),index=False,encoding='utf-8-sig')
print('\nstaggered raw vs normalized to gross=1:')
print(df.round(3).to_string(index=False))
