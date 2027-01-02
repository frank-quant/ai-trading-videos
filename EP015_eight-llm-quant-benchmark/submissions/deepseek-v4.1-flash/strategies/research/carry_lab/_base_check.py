import pandas as pd, numpy as np, os
p = os.path.join('strategies','research','carry_lab')
df = pd.read_csv(os.path.join(p,'base_xs_mom_1d.csv'))
df['avg'] = (df.tr_sh+df.va_sh)/2
df['min'] = df[['tr_sh','va_sh']].min(axis=1)
df['year_pos'] = (df[['sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1']]>0).sum(axis=1)
cols = ['tag','tr_sh','va_sh','avg','min','tr_ar','va_ar','tr_mdd','va_mdd','to','sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1','year_pos']
print('--- top by avg ---')
print(df.sort_values('avg',ascending=False)[cols].head(20).to_string(index=False,float_format=lambda x:f'{x:.2f}'))
print('\n--- top by min ---')
print(df.sort_values('min',ascending=False)[cols].head(12).to_string(index=False,float_format=lambda x:f'{x:.2f}'))
print('\n--- selected mom configs detail ---')
for tag in ['mom14_sk0_v0_r14_n4','mom14_sk0_v1_r14_n4','mom14_sk1_v1_r14_n5','mom20_sk0_v1_r14_n4','mom20_sk0_v1_r7_n4','mom20_sk1_v1_r10_n4','mom20_sk0_v1_r3_n4','mom14_sk0_v0_r7_n4','mom10_sk0_v1_r14_n5','mom30_sk0_v0_r14_n5']:
    r = df[df.tag==tag]
    if len(r): print(r[cols].to_string(index=False,header=(tag=='mom14_sk0_v0_r14_n4'),float_format=lambda x:f'{x:.2f}'))
