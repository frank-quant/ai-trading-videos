import os, sys, importlib, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(),'strategies','research','carry_lab'))
sys.path.insert(0, os.path.join(os.getcwd(),'strategies','research'))
import carry_lib as L
R = importlib.import_module('08_robust'); F=R.F; D=importlib.import_module('10_stagger_detail')
m=L.Market('1d')
for nm,spec in [('carry',dict(type='carry',cfg=(3,7,6))),('blend',R.BASES['BL_c3n8_a0.5'])]:
    nph = 7 if nm=='carry' else 14
    w_st=D.staggered_weights(m,spec,nph,'none',None); w_tr,_=D.trailing_smoothed(m,spec,'none',None)
    diff=(w_st-w_tr).abs().sum(axis=1)
    bad=diff[diff>1e-9]
    print(nm,'n bad days',len(bad),'first',bad.index[:8].tolist(),'last',bad.index[-5:].tolist(),'max',float(diff.max()))
    print('nonzero st days', int((w_st.abs().sum(axis=1)>0).sum()), 'first positive', w_st.index[(w_st.abs().sum(axis=1)>0)][0])
