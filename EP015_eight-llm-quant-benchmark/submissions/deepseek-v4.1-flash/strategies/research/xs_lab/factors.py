# -*- coding: utf-8 -*-
"""xs_lab 候选因子库（经济含义 + 精确公式），用于 Stage 3+ 深挖。

所有因子在 bar t 收盘时只用 <=t 数据；返回 index=bar 时间、columns=20 币的看多分数。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import xslib as X


def clean(s):
    return s.replace([np.inf, -np.inf], np.nan)


def _comp(parts, mode="rank"):
    if mode == "rank":
        vals = [X.cs_rank(clean(p)) for p in parts]
    else:
        vals = [X.cs_z(clean(p), 3.0) for p in parts]
    out = vals[0].copy()
    for v in vals[1:]:
        out = out.add(v, fill_value=0.0)
    return out / len(vals)


# key -> (family, 说明/公式)
FACTOR_META = {
    "resid_L14_s3_b60_va0": ("resid", "60日BTC-beta残差动量：残差 r_i-beta*r_BTC 的 [t-17,t-3] 累计; beta用过去60日滚动"),
    "resid_L14_s3_b30_va0": ("resid", "同上，beta窗口30日"),
    "resid_L20_s3_b60_va0": ("resid", "60日beta残差动量，L=20d, skip=3d"),
    "resid_L20_s1_b60_va0": ("resid", "60日beta残差动量，L=20d, skip=1d"),
    "resid_L14_s0_b60_va0": ("resid", "60日beta残差动量，L=14d, skip=0"),
    "mom_L14_s3": ("mom", "14日价格动量，skip最近3日：close[t-3]/close[t-17]-1"),
    "mom_L20_s3": ("mom", "20日价格动量，skip最近3日：close[t-3]/close[t-23]-1"),
    "momv_L14_s3_v60": ("momv", "14日动量(skip3) / 60日收益标准差（日频波动用1d/4h bar收益滚动）"),
    "momv_L14_s3_v30": ("momv", "14日动量(skip3) / 30日波动"),
    "momv_L5_s1_v60": ("momv", "5日动量(skip1) / 60日波动"),
    "momv_L5_s1_v30": ("momv", "5日动量(skip1) / 30日波动"),
    "momv_L20_s3_v60": ("momv", "20日动量(skip3) / 60日波动"),
    "momatr_L14_s3_a14": ("momatr", "14日动量(skip3) / 14日ATR%"),
    "momatr_L14_s3_a30": ("momatr", "14日动量(skip3) / 30日ATR%"),
    "lowbeta_BTC_w90": ("beta", "-过去90日对BTC滚动beta（低beta给高分）"),
    "lowvol_w30": ("lowvol", "-过去30日波动率（低波动给高分）"),
    "fundcarry_w3": ("funding", "-过去3日累计资金费率横截面z（高funding给低分=做空收息）"),
    "fundcarry_w7": ("funding", "-过去7日累计资金费率横截面z"),
    "fundcarry_w14": ("funding", "-过去14日累计资金费率横截面z"),
    "comp_momv20_carry7_r": ("composite", "rank平均：momv(L20,s0,v20) + fundcarry(w7)"),
    "comp_momv20_carry7_z": ("composite", "z平均(clip3)：momv(L20,s0,v20) + fundcarry(w7)"),
    "comp_resid14_carry7_r": ("composite", "rank平均：resid(L14,s3,b60,va0) + fundcarry(w7)"),
    "comp_resid14_lowvol_r": ("composite", "rank平均：resid(L14,s3,b60,va0) + lowvol(w30)"),
}


def get_factor(tf, key):
    if key == "resid_L14_s3_b60_va0":
        return clean(X.score_residual_mom(tf, 14, 60, 3, "BTC", False))
    if key == "resid_L14_s3_b30_va0":
        return clean(X.score_residual_mom(tf, 14, 30, 3, "BTC", False))
    if key == "resid_L20_s3_b60_va0":
        return clean(X.score_residual_mom(tf, 20, 60, 3, "BTC", False))
    if key == "resid_L20_s1_b60_va0":
        return clean(X.score_residual_mom(tf, 20, 60, 1, "BTC", False))
    if key == "resid_L14_s0_b60_va0":
        return clean(X.score_residual_mom(tf, 14, 60, 0, "BTC", False))
    if key == "mom_L14_s3":
        return clean(X.score_mom(tf, 14, 3))
    if key == "mom_L20_s3":
        return clean(X.score_mom(tf, 20, 3))
    if key == "momv_L14_s3_v60":
        return clean(X.score_mom_vol(tf, 14, 3, 60))
    if key == "momv_L14_s3_v30":
        return clean(X.score_mom_vol(tf, 14, 3, 30))
    if key == "momv_L5_s1_v60":
        return clean(X.score_mom_vol(tf, 5, 1, 60))
    if key == "momv_L5_s1_v30":
        return clean(X.score_mom_vol(tf, 5, 1, 30))
    if key == "momv_L20_s3_v60":
        return clean(X.score_mom_vol(tf, 20, 3, 60))
    if key == "momatr_L14_s3_a14":
        return clean(X.score_mom_atr(tf, 14, 3, 14))
    if key == "momatr_L14_s3_a30":
        return clean(X.score_mom_atr(tf, 14, 3, 30))
    if key == "lowbeta_BTC_w90":
        return clean(-X.score_beta(tf, 90, "BTC"))
    if key == "lowvol_w30":
        return clean(-X.score_vol(tf, 30))
    if key == "fundcarry_w3":
        return clean(X.score_funding(tf, 3, "z"))
    if key == "fundcarry_w7":
        return clean(X.score_funding(tf, 7, "z"))
    if key == "fundcarry_w14":
        return clean(X.score_funding(tf, 14, "z"))
    if key == "comp_momv20_carry7_r":
        return _comp([X.score_mom_vol(tf, 20, 0, 20), X.score_funding(tf, 7, "z")], "rank")
    if key == "comp_momv20_carry7_z":
        return _comp([X.score_mom_vol(tf, 20, 0, 20), X.score_funding(tf, 7, "z")], "z")
    if key == "comp_resid14_carry7_r":
        return _comp([X.score_residual_mom(tf, 14, 60, 3, "BTC", False), X.score_funding(tf, 7, "z")], "rank")
    if key == "comp_resid14_lowvol_r":
        return _comp([X.score_residual_mom(tf, 14, 60, 3, "BTC", False), X.score_vol(tf, 30)], "rank")
    raise KeyError(key)


GRID_KEYS = [
    "resid_L14_s3_b60_va0", "resid_L14_s3_b30_va0", "resid_L20_s3_b60_va0",
    "resid_L20_s1_b60_va0", "resid_L14_s0_b60_va0",
    "mom_L14_s3", "mom_L20_s3",
    "momv_L14_s3_v60", "momv_L14_s3_v30", "momv_L5_s1_v60", "momv_L5_s1_v30", "momv_L20_s3_v60",
    "momatr_L14_s3_a14", "momatr_L14_s3_a30",
    "lowbeta_BTC_w90", "lowvol_w30",
    "fundcarry_w3", "fundcarry_w7", "fundcarry_w14",
    "comp_momv20_carry7_r", "comp_momv20_carry7_z",
    "comp_resid14_carry7_r", "comp_resid14_lowvol_r",
]
