import os, pandas as pd, numpy as np, glob
p = os.path.join('strategies','research','carry_lab')
# 1) exploration counts
files = ['base_xs_mom_1d.csv','base_xs_mom_4h.csv','carry_pure_1d.csv','combo_blend_1d.csv','combo_tilt_1d.csv',
         'basis_1d.csv','basis_4h.csv','regime_1d.csv','robust_overlay_grid.csv','phase_extra_1d.csv',
         'short_r3_1d.csv','stagger_1d.csv','finalists_1d.csv','stagger_detail_1d.csv','short_detail_1d.csv',
         'combo_blend_1d.csv']
tot=0
for f in files:
    fp=os.path.join(p,f)
    if os.path.exists(fp):
        n=len(pd.read_csv(fp)); print(f'{f:34s} {n:5d}')
        tot+=n
print('sum rows (some overlaps):', tot)
# unique rough
print('\nfiles in carry_lab:')
for f in sorted(os.listdir(p)):
    if f.endswith('.csv'): print(' ', f)
# 2) weights exposure stats
for wf in ['weights_S1_blend_c3n8_a0.5_trendvol.csv','weights_S3_tilt_k5_l0.75_r7_trendvol.csv',
           'weights_S4_tilt_k5_l1.5_r10_trendvol.csv','weights_T20v_k7_l1.5_r3n5__smooth3__none.csv',
           'weights_T20v_k7_l1.5_r3n5__phase0.csv','weights_S6_carry_k3r7n6_none.csv']:
    fp=os.path.join(p,wf)
    if not os.path.exists(fp):
        print('MISSING', wf); continue
    w=pd.read_csv(fp,index_col=0,parse_dates=True)
    pos=w.clip(lower=0).sum(axis=1); neg=-w.clip(upper=0).sum(axis=1)
    print(f'\n{wf}: rows={len(w)} nonzero={(w.abs().sum(axis=1)>1e-12).sum()} first={(w.abs().sum(axis=1)>1e-12).idxmax().date()}')
    print(f'  avg long gross={pos.mean():.3f} avg short gross={neg.mean():.3f} avg net={(pos-neg).mean():.3f} max weight={w.abs().max().max():.3f}; n long/day {float((w>0).sum(axis=1).mean()):.1f}, n short/day {float((w<0).sum(axis=1).mean()):.1f}')
