# -*- coding: utf-8 -*-
"""明星候选的收益归因、费用/funding 敏感性与波动率目标测试。"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C

pd.set_option("display.width", 300)


def build(tf, N, skip, rule, side="net", sizing="eq", vol_target=None, vt_lb=60):
    data = T.load(tf)
    bpd = data["bars_per_day"]
    close = data["close"]
    sig = T.sign_signal(T.ts_mom(close, N * bpd, skip * bpd))
    es = side == "eqside"
    if sizing == "eq":
        w0 = T.equal_weights(sig, 1.0, equal_side=es)
    else:
        win = int(sizing[2:]) * bpd
        w0 = T.invvol_weights(sig, T.random_vol(close, win), 1.0, equal_side=es)
    if vol_target is None:
        return T.rebalance(w0, rule), data
    return T.vol_target_weights(w0, data, target=vol_target, lookback=vt_lb, rule=rule), data


def report(name, w, data):
    b = T.basic(w, data)
    a = T.attribution(b, data)
    sens = T.fee_funding_sensitivity(w, data)
    print(f"\n================ {name} ================")
    print(f"train: Sh {b['tr_sh']:.3f} AR {b['tr_ar']*100:.1f}% MDD {b['tr_mdd']*100:.1f}% vol {b['tr_vol']*100:.1f}% Sortino {b['tr_sortino']:.2f}")
    print(f"valid: Sh {b['va_sh']:.3f} AR {b['va_ar']*100:.1f}% MDD {b['va_mdd']*100:.1f}% vol {b['va_vol']*100:.1f}% Sortino {b['va_sortino']:.2f} | loss {b['loss']:.3f}")
    print(f"turnover/yr {b['to_year']:.1f} | trades proxy train {b['n_tr']} valid {b['n_va']} | avg gross {b['avg_gross']:.3f} long {b['avg_long']:.3f} short {b['avg_short']:.3f} net {b['avg_net']:.3f}")
    print("yearly Sh: " + " ".join(f"{s}:{b['sh_'+s]:+.2f}" for s, _, _ in T.SEGMENTS))
    print("yearly AR: " + " ".join(f"{s}:{b['ar_'+s]*100:+.1f}%" for s, _, _ in T.SEGMENTS))
    print(f"fee/funding: net tr/va {sens['tr_sh_net']:.3f}/{sens['va_sh_net']:.3f} | fee=0(funding on) {sens['tr_sh_nofee']:.3f}/{sens['va_sh_nofee']:.3f} | funding=0(fee on) {sens['tr_sh_nofund']:.3f}/{sens['va_sh_nofund']:.3f} | gross {sens['tr_sh_gross']:.3f}/{sens['va_sh_gross']:.3f}")
    print(f"cost ann: funding drag tr {a['funding_drag_tr']*100:.2f}% va {a['funding_drag_va']*100:.2f}% | fee drag tr {a['fee_drag_tr']*100:.2f}% va {a['fee_drag_va']*100:.2f}%")
    print(f"legs (valid): long Sh {a['long_va_sh']:.2f} ann {a['long_va_ann']*100:+.1f}% | short Sh {a['short_va_sh']:.2f} ann {a['short_va_ann']*100:+.1f}%")
    print(f"legs (train): long Sh {a['long_tr_sh']:.2f} ann {a['long_tr_ann']*100:+.1f}% | short Sh {a['short_tr_sh']:.2f} ann {a['short_tr_ann']*100:+.1f}%")
    return b, a


def main():
    cfgs = [
        ("1d 30/5 weekly net eq", dict(tf="1d", N=30, skip=5, rule="weekly", side="net", sizing="eq")),
        ("1d 30/5 weekly net iv60", dict(tf="1d", N=30, skip=5, rule="weekly", side="net", sizing="iv60")),
        ("1d 30/5 weekly eqside eq", dict(tf="1d", N=30, skip=5, rule="weekly", side="eqside", sizing="eq")),
        ("1d 30/3 weekly net eq", dict(tf="1d", N=30, skip=3, rule="weekly", side="net", sizing="eq")),
        ("1d 30/5 daily net eq", dict(tf="1d", N=30, skip=5, rule="daily", side="net", sizing="eq")),
        ("1d 30/5 monthly net eq", dict(tf="1d", N=30, skip=5, rule="monthly", side="net", sizing="eq")),
        ("4h 60/1 bar net iv30", dict(tf="4h", N=60, skip=1, rule="bar", side="net", sizing="iv30")),
    ]
    for name, kw in cfgs:
        w, data = build(**kw)
        report(name, w, data)

    # 波动率目标扫描（对 1d 30/5 weekly net eq）
    print("\n\n================ vol target grid: 1d 30/5 weekly net eq ================")
    rows = []
    for tgt in [0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.60, 0.80]:
        for lb in [30, 60, 90]:
            w, data = build(tf="1d", N=30, skip=5, rule="weekly", sizing="eq", vol_target=tgt, vt_lb=lb)
            b = T.basic(w, data)
            rows.append({"target": tgt, "lb": lb, "tr_sh": b["tr_sh"], "va_sh": b["va_sh"], "loss": b["loss"],
                         "tr_ar": b["tr_ar"], "va_ar": b["va_ar"], "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"],
                         "to": b["to_year"], "avg_gross": b["avg_gross"],
                         "sh_2024H2": b["sh_2024H2"], "sh_2025H1": b["sh_2025H1"]})
    df = pd.DataFrame(rows)
    print(df.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    df.to_csv(os.path.join(T.RESULT_DIR, "voltarget_1d_30_5.csv"), index=False)


if __name__ == "__main__":
    main()
