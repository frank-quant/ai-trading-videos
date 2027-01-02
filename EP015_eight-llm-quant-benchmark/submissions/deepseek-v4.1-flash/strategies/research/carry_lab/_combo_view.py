import pandas as pd, numpy as np, os
p = os.path.join('strategies','research','carry_lab')
A = pd.read_csv(os.path.join(p,'combo_blend_1d.csv'))
B = pd.read_csv(os.path.join(p,'combo_tilt_1d.csv'))
print('===== BLEND: mom=m14r14n4, table tr/va by carry x alpha =====')
sub = A[(A.mom=='m14r14n4')]
for carry in ['c1r7n10','c2r7n6','c3r7n6','c3r7n8','c7r5n6','c5r5n8','c2r14n6','c10r7n5']:
    ss = sub[sub.carry==carry].sort_values('alpha')
    print(f'{carry:10s}', ' | '.join(f"a{a.alpha:.1f}:{a.tr_sh:.2f}/{a.va_sh:.2f}" for a in ss.itertuples()))
print('\n===== BLEND: alpha=0.5, table by mom x carry (tr/va) =====')
sub = A[np.isclose(A.alpha,0.5)]
for mom in A.mom.unique():
    ss = sub[sub.mom==mom]
    print(f'{mom:12s}', ' | '.join(f"{a.carry}:{a.tr_sh:.2f}/{a.va_sh:.2f}" for a in ss.itertuples()))
print('\n===== BLEND: best per carry at alpha=0.5 by avg =====')
sub = A[np.isclose(A.alpha,0.5)].copy(); sub['avg']=(sub.tr_sh+sub.va_sh)/2
print(sub.sort_values('avg',ascending=False).drop_duplicates('carry')[['carry','mom','tr_sh','va_sh','avg','to','tr_mdd','va_mdd']].round(2).to_string(index=False))
print('\n===== TILT neighborhood around L14s0v k5 lam1.5 r10 n5 =====')
s = B[(B.mom=='L14s0v')&(B.k==5)&(B.lam==1.5)]
print(s.pivot_table(index='every',columns='n',values=['tr_sh','va_sh']).round(2).to_string())
print('\n-- lam x k for L14s0v r10 n5 --')
s = B[(B.mom=='L14s0v')&(B.every==10)&(B.n==5)]
print('tr/va:')
print(pd.Series({f'k{k}': ' | '.join(f"l{l.lam:.2f}:{l.tr_sh:.2f}/{l.va_sh:.2f}" for l in s[s.k==k].sort_values('lam').itertuples()) for k in sorted(s.k.unique())}).to_string())
print('\n-- every x lam for L14s0v k5 n5 --')
s = B[(B.mom=='L14s0v')&(B.k==5)&(B.n==5)]
for ev in sorted(s.every.unique()):
    ss = s[s.every==ev].sort_values('lam')
    print(f'r{ev:2d}:', ' | '.join(f"l{l.lam:.2f}:{l.tr_sh:.2f}/{l.va_sh:.2f}" for l in ss.itertuples()))
print('\n===== TILT: top 12 robust (year_pos=6) by avg =====')
B['year_pos']=(B[['sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1']]>0).sum(axis=1)
B['avg']=(B.tr_sh+B.va_sh)/2; B['min']=B[['tr_sh','va_sh']].min(axis=1)
cols=['tag','tr_sh','va_sh','avg','min','tr_ar','va_ar','tr_mdd','va_mdd','to','sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1','year_pos']
print(B[B.year_pos==6].sort_values('avg',ascending=False)[cols].head(15).round(2).to_string(index=False))
print('\n===== TILT: top 12 by min, year_pos>=5 =====')
print(B[B.year_pos>=5].sort_values('min',ascending=False)[cols].head(15).round(2).to_string(index=False))
