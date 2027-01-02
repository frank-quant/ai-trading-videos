import pandas as pd, os
p=os.path.join('strategies','research','carry_lab')
m=pd.read_csv(os.path.join(p,'report_main_configs.csv'))
print(m[m.id.isin(['T20','T20g','T14','S1','S3','S4','F4','F8','F10','F13'])][['id','tr_sh','va_sh','tr_ar','va_ar','tr_mdd','va_mdd','to','tr_sh_prefee','va_sh_prefee','year_pos','avg_gross']].round(2).to_string(index=False))
print('\nrows:',len(m),'ids:',m.id.tolist())
