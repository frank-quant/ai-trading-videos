import os, pandas as pd, numpy as np
p=os.path.join('strategies','research','carry_lab')
sd=pd.read_csv(os.path.join(p,'short_detail_1d.csv')).set_index('name')
st=pd.read_csv(os.path.join(p,'stagger_detail_1d.csv')).set_index('name')
fn=pd.read_csv(os.path.join(p,'finalists_1d.csv')).set_index('name')
print('--- short_detail selected ---')
names=['T20v_k7_l1.5_r3n5__smooth3__none','T20v_k7_l1.5_r3n5__smooth3__trend_vol','T14v_k5_l1.0_r3n5__smooth3__none','T14v_k5_l1.0_r3n5__smooth3__trend_vol','T20v_k7_l1.5_r3n5__phase0','T14v_k5_l1.0_r3n5__phase0']
cols=['tr_sh','va_sh','tr_ar','va_ar','tr_mdd','va_mdd','to','tr_sh_H','va_sh_H','tr_sh_noFund','va_sh_noFund','tr_sh_prefee','va_sh_prefee','sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1','sh_2022_24H1','beta_EW_full','alpha_EW_full','train_long_px','train_short_px','train_fund_net','train_cost','valid_long_px','valid_short_px','valid_fund_net','valid_cost']
print(sd.loc[names,cols].round(2).to_string())
print('\n--- stagger_detail selected ---')
names2=['S1_blend_c3n8_a0.5_trendvol','S2_blend_c3n6_a0.5_trendvol','S3_tilt_k5_l0.75_r7_trendvol','S4_tilt_k5_l1.5_r10_trendvol','S5_tilt_k5_l1.5_r10_none','S8_blend_c3n8_a0.5_none','S9_blend_c3n6_a0.5_none','S6_carry_k3r7n6_none','S7_carry_k1r7n10_none','S10_mom14r14n4_trendvol']
cols2=['tr_sh','va_sh','tr_ar','va_ar','tr_mdd','va_mdd','to','tr_sh_H','va_sh_H','tr_sh_noFund','va_sh_noFund','tr_sh_prefee','va_sh_prefee','sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1','sh_2022_24H1','beta_EW_full','alpha_EW_full','avg_gross']
print(st.loc[names2,cols2].round(2).to_string())
print('\n--- finalists selected ---')
names3=['F1_blend_m14_c3n8_a0.5','F2_blend_m14_c3n6_a0.5','F4_blend_m14_c3n6_a0.5_trendvol','F5_blend_m14_c3n8_a0.6_trendvol','F7_blend_m14_c3n8_a0.5_trendddvol','F8_tilt_L14v_k5_l1.5_r10n5','F10_tilt_L20v_k7_l1.5_r3n5','F12_mom14r14n4','F13_carry_k3r7n6','F14_carry_k1r7n10']
cols3=['tr_sh','va_sh','loss','tr_ar','va_ar','tr_mdd','va_mdd','to','tr_sh_H','va_sh_H','tr_sh_noFund','va_sh_noFund','tr_sh_prefee','va_sh_prefee','sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1','sh_2022_24H1','beta_EW_full','avg_gross']
print(fn.loc[names3,cols3].round(2).to_string())
print('\n--- finalists attribution ---')
print(fn.loc[names3,['train_long_px','train_short_px','train_fund_net','train_cost','valid_long_px','valid_short_px','valid_fund_net','valid_cost']].round(3).to_string())
