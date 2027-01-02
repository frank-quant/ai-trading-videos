import pandas as pd, os
p=os.path.join('strategies','research','carry_lab','stagger_detail_1d.csv')
df=pd.read_csv(p)
cols=['name','equiv_max_abs_diff_l1','equiv_after_first_pos_max_diff','equiv_corr']
print(df[cols].to_string(index=False))
