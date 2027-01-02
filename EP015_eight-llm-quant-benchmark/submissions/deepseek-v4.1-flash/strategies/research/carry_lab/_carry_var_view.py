import pandas as pd, os
p=os.path.join('strategies','research','carry_lab')
df=pd.read_csv(os.path.join(p,'carry_pure_1d.csv'))
df['avg']=(df.tr_sh+df.va_sh)/2
print('family counts:', df.family.value_counts().to_dict())
for fam in ['carry_var','carry_trim']:
    sub=df[df.family==fam].sort_values('avg',ascending=False)
    print(f'\n{fam} top 8 by avg:')
    print(sub[['tag','tr_sh','va_sh','avg','to','sh_2021','sh_2022','sh_2023','sh_2024H1','sh_2024H2','sh_2025H1']].head(8).round(2).to_string(index=False))
# change variants comparison
print('\nfchange mean by name:')
print(df[df.tag.str.startswith('fchange')].assign(nm=df.tag.str.split('_r').str[0]).groupby('nm')[['tr_sh','va_sh']].mean().round(2).to_string())
