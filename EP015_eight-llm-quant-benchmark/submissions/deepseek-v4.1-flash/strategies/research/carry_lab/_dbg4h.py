import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research', 'carry_lab'))
sys.path.insert(0, os.path.join(os.getcwd(), 'strategies', 'research'))
import carry_lib as L, common as C
m1 = L.Market('1d'); m4 = L.Market('4h')
for n in [3,4]:
    score1 = m1.mom(20, skip_days=1, vol_adj=True, vol_days=20)
    w1 = L.rebalance(score1, every_days=1, n_long=n, n_short=n)
    r1 = L.evaluate_full(w1, m1)
    score4 = m4.mom(20, skip_days=1, vol_adj=True, vol_days=20)
    w4 = L.rebalance(score4, every_days=1, n_long=n, n_short=n)
    r4 = L.evaluate_full(w4, m4)
    print(f'n={n} 1d: tr {r1["tr_sh"]:.3f} va {r1["va_sh"]:.3f} to {r1["to"]:.0f} | 4h: tr {r4["tr_sh"]:.3f} va {r4["va_sh"]:.3f} to {r4["to"]:.0f}')
# weights comparison at daily boundaries
w4d = w4.groupby(w4.index.floor('D')).last().reindex(w1.index)
print('weight diff mean abs:', float((w4d - w1).abs().mean().mean()), 'corr:', float(w4d.stack().corr(w1.stack())))
# manual: 4h without funding / without fee
for fee, fund in [(C.FEE, m4.F), (0.0, m4.F), (C.FEE, None), (0.0, None)]:
    r = C.evaluate(w4, m4.open, fee=fee, funding=fund)
    print(f'4h fee={fee} funding={"Y" if fund is not None else "N"}: tr {r["train"]["sharpe"]:.3f} ar {r["train"]["ann_return"]:.3f} va {r["valid"]["sharpe"]:.3f}')
for fee, fund in [(C.FEE, m1.F), (0.0, m1.F), (C.FEE, None)]:
    r = C.evaluate(w1, m1.open, fee=fee, funding=fund)
    print(f'1d fee={fee} funding={"Y" if fund is not None else "N"}: tr {r["train"]["sharpe"]:.3f} ar {r["train"]["ann_return"]:.3f} va {r["valid"]["sharpe"]:.3f}')
# compare 1d and 4h daily pnl for same config
sim1 = C.evaluate(w1, m1.open, funding=m1.F)['sim']
sim4 = C.evaluate(w4, m4.open, funding=m4.F)['sim']
d1 = sim1['daily']; d4 = sim4['daily']
print('daily corr:', float(d1.corr(d4)), 'n:', len(d1), len(d4))
print('1d daily stats: mean %.5f std %.5f' % (d1.mean(), d1.std()))
print('4h daily stats: mean %.5f std %.5f' % (d4.mean(), d4.std()))
print('gross-only 4h mean/std:', float(sim4['gross'].groupby(sim4['gross'].index.floor('D')).sum().mean()), float(sim4['gross'].groupby(sim4['gross'].index.floor('D')).sum().std()))
print('cost 4h mean/day:', float(sim4['cost'].mean()*6), 'funding mean/day:', float(sim4['funding'].mean()*6))
print('gross-only 1d mean/std:', float(sim1['gross'].groupby(sim1['gross'].index.floor('D')).sum().mean()), float(sim1['gross'].groupby(sim1['gross'].index.floor('D')).sum().std()))
print('cost 1d mean/day:', float(sim1['cost'].mean()), 'funding mean/day:', float(sim1['funding'].mean()))
