# -*- coding: utf-8 -*-
"""最终候选汇总：MTM(common.evaluate) + 平仓日逐笔近似 + 成本/多空归因 + 分年。"""
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_core as T
import common as C

pd.set_option("display.width", 400)
pd.set_option("display.max_columns", 80)


def build_vt_weights(kind, N=30, skip=5, target=0.25, lb=60, rule="weekly"):
    data = T.load("1d")
    close = data["close"]
    sig = T.sign_signal(T.ts_mom(close, N, skip))
    w0 = T.equal_weights(sig, 1.0)
    if kind == "self":
        g = T.vol_target_g(w0, data, target=target, lookback=lb, rule=rule)
    else:
        ret = close.pct_change()
        if kind == "btc":
            v = ret["BTC"].rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
        elif kind == "market":
            v = ret.mean(axis=1).rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
        elif kind == "avgvol":
            v = (ret.rolling(lb, min_periods=max(10, lb // 2)).std() * np.sqrt(365.0)).mean(axis=1).shift(1)
        else:
            raise ValueError(kind)
        g = (target / v.clip(lower=1e-6)).clip(0.0, 1.0)
        g = pd.Series(g.reindex(data["open"].index.floor("D")).fillna(1.0).to_numpy(), index=w0.index)
    sig_reb = T.rebalance(sig, rule)
    return T.entry_scaled_weights(sig_reb, g, per_asset=0.05), data


def build_tsmom(N=30, skip=5, rule="weekly", sizing="eq"):
    data = T.load("1d")
    close = data["close"]
    sig = T.sign_signal(T.ts_mom(close, N, skip))
    if sizing == "eq":
        w0 = T.equal_weights(sig, 1.0)
    else:
        w0 = T.invvol_weights(sig, T.random_vol(close, int(sizing[2:])), 1.0)
    return T.rebalance(w0, rule), data


def build_4h_tsmom(N=60, skip=1, rule="bar", sizing="iv30"):
    data = T.load("4h")
    close = data["close"]
    sig = T.sign_signal(T.ts_mom(close, N * 6, skip * 6))
    if sizing == "eq":
        w0 = T.equal_weights(sig, 1.0)
    else:
        w0 = T.invvol_weights(sig, T.random_vol(close, 30 * 6), 1.0)
    return T.rebalance(w0, rule), data


def build_donchian(tf="4h", n_entry=60, n_exit=10, rule="daily"):
    data = T.load(tf)
    bpd = data["bars_per_day"]
    st = T.donchian_state(data["high"], data["low"], data["close"], n_entry * bpd, n_exit * bpd)
    if rule != "daily":
        st = T.rebalance(st, rule)
    return T.equal_weights(st, 1.0), data


def build_tsmom_atr_stop(s=6.0, atr_win=14, N=30, skip=5):
    # 复用 exp7 的规则
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from exp7_stops import tsmom_stop_weights
    data = T.load("1d")
    w, _ = tsmom_stop_weights(data, N=N, skip=skip, rule="weekly", stop_type="atr_trail", atr_win=atr_win, atr_k=s)
    return T.equal_weights(w, 1.0), data


def build_ensemble(pairs, vt=None):
    """多窗口 TSMOM 多数投票；vt=(kind,target,lb) 时叠加入场缩放波动目标。"""
    data = T.load("1d")
    close = data["close"]
    vote = sum(np.sign(T.ts_mom(close, n, s)) for n, s in pairs) / len(pairs)
    sig = T.sign_signal(vote)
    w0 = T.equal_weights(sig, 1.0)
    if vt is None:
        return T.rebalance(w0, "weekly"), data
    kind, target, lb = vt
    if kind == "self":
        g = T.vol_target_g(w0, data, target=target, lookback=lb, rule="weekly")
    else:
        ret = close.pct_change()
        if kind == "market":
            v = ret.mean(axis=1).rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
        elif kind == "btc":
            v = ret["BTC"].rolling(lb, min_periods=max(10, lb // 2)).std().shift(1) * np.sqrt(365.0)
        else:
            raise ValueError(kind)
        g = (target / v.clip(lower=1e-6)).clip(0.0, 1.0)
        g = pd.Series(g.reindex(data["open"].index.floor("D")).fillna(1.0).to_numpy(), index=w0.index)
    sig_reb = T.rebalance(sig, "weekly")
    return T.entry_scaled_weights(sig_reb, g, per_asset=0.05), data


def summarize(key, label, family, tf, formula, w, data):
    b = T.basic(w, data)
    a = T.attribution(b, data)
    tm = T.trade_metrics(w, data, compound=True)
    tfx = T.trade_metrics(w, data, compound=False)
    sens = T.fee_funding_sensitivity(w, data)
    trades = tm["_trades"]
    cd = trades["close_date"]
    m_tr = (cd >= C.TRAIN_START) & (cd < C.VALID_START)
    m_va = (cd >= C.VALID_START) & (cd < C.VALID_END)
    row = {
        "key": key, "label": label, "family": family, "tf": tf, "formula": formula,
        "tr_sh": b["tr_sh"], "va_sh": b["va_sh"], "loss": b["loss"],
        "tr_ar": b["tr_ar"], "va_ar": b["va_ar"], "tr_mdd": b["tr_mdd"], "va_mdd": b["va_mdd"],
        "tr_vol": b["tr_vol"], "va_vol": b["va_vol"],
        "tr_sortino": b["tr_sortino"], "va_sortino": b["va_sortino"],
        "tr_calmar": b["tr_calmar"], "va_calmar": b["va_calmar"],
        "to": b["to_year"], "avg_gross": b["avg_gross"], "avg_long": b["avg_long"], "avg_short": b["avg_short"],
        "avg_net": b["avg_net"],
        "n_tr": tm["n_tr_close"], "n_va": tm["n_va_close"], "n_out": tm["n_out_close"],
        "n_long_va": int(((trades["dir"] == 1) & m_va).sum()),
        "n_short_va": int(((trades["dir"] == -1) & m_va).sum()),
        "n_long_tr": int(((trades["dir"] == 1) & m_tr).sum()),
        "n_short_tr": int(((trades["dir"] == -1) & m_tr).sum()),
        "win_close": tm["win_rate_close"], "avg_pnl_bp": tm["avg_trade_pnl_bp"],
        "hold_bars": float(trades["hold_bars"].mean()) if len(trades) else np.nan,
        "tr_sh_close": tm["tr_sh_close"], "va_sh_close": tm["va_sh_close"], "loss_close": tm["loss_close"],
        "tr_sh_close_fix": tfx["tr_sh_close"], "va_sh_close_fix": tfx["va_sh_close"],
        "tr_ar_close": tm["tr_ar_close"], "va_ar_close": tm["va_ar_close"],
        "tr_mdd_close": tm["tr_mdd_close"], "va_mdd_close": tm["va_mdd_close"],
        "tr_sh_nofee": sens["tr_sh_nofee"], "va_sh_nofee": sens["va_sh_nofee"],
        "tr_sh_nofund": sens["tr_sh_nofund"], "va_sh_nofund": sens["va_sh_nofund"],
        "tr_sh_gross": sens["tr_sh_gross"], "va_sh_gross": sens["va_sh_gross"],
        "funding_drag_tr": a["funding_drag_tr"], "funding_drag_va": a["funding_drag_va"],
        "fee_drag_tr": a["fee_drag_tr"], "fee_drag_va": a["fee_drag_va"],
        "long_tr_sh": a["long_tr_sh"], "short_tr_sh": a["short_tr_sh"],
        "long_va_sh": a["long_va_sh"], "short_va_sh": a["short_va_sh"],
        "long_tr_ann": a["long_tr_ann"], "short_tr_ann": a["short_tr_ann"],
        "long_va_ann": a["long_va_ann"], "short_va_ann": a["short_va_ann"],
    }
    for name, _, _ in T.SEGMENTS:
        row[f"sh_{name}"] = b[f"sh_{name}"]
        row[f"shc_{name}"] = tm[f"shc_{name}"]
    return row


def main():
    t0 = time.time()
    cands = [
        ("R1", "1d TSMOM 30/5 周度 净敞口 等权（核心基线）", "TSMOM基础", "1d",
         "s_i=sign(close[t-5]/close[t-30]-1); 周一收盘决策，周二开盘等权 ±1/20；gross≈0.98",
         build_tsmom(30, 5, "weekly", "eq")),
        ("R2", "1d TSMOM 28/5 周度 净敞口 等权（均衡中心）", "TSMOM基础", "1d",
         "s_i=sign(close[t-5]/close[t-28]-1); 周度等权 ±1/20",
         build_tsmom(28, 5, "weekly", "eq")),
        ("R3", "1d TSMOM 30/5 周度 净敞口 逆波动60d", "TSMOM逆波动", "1d",
         "s_i=sign(close[t-5]/close[t-30]-1); w_i=s_i/σ_i,60d / Σ|s_j/σ_j| ×1.0",
         build_tsmom(30, 5, "weekly", "iv60")),
        ("R4", "1d TSMOM 30/3 周度 净敞口 等权（保守）", "TSMOM基础", "1d",
         "s_i=sign(close[t-3]/close[t-30]-1); 周度等权 ±1/20",
         build_tsmom(30, 3, "weekly", "eq")),
        ("R5", "1d TSMOM 32/5 周度 净敞口 等权（激进）", "TSMOM基础", "1d",
         "s_i=sign(close[t-5]/close[t-32]-1); 周度等权 ±1/20",
         build_tsmom(32, 5, "weekly", "eq")),
        ("R6", "1d TSMOM 30/5 周度 + 自身波动目标20%/60d（入场缩放，稳健版）", "TSMOM+VT", "1d",
         "基础同R1；g_t=clip(0.20/σ̂_t,0,1)，σ̂_t=策略自身过去60d日净收益年化波动(shift1)；开仓时 stake=0.05·g_t·equity",
         build_vt_weights("self", 30, 5, 0.20, 60)),
        ("R7", "1d TSMOM 30/5 周度 + 市场波动目标35%/60d（入场缩放）", "TSMOM+VT", "1d",
         "基础同R1；g_t=clip(0.35/σ̂_mkt,t,0,1)，σ̂_mkt=20币等权市场日收益60d年化波动(shift1)；开仓 stake=0.05·g_t·equity",
         build_vt_weights("market", 30, 5, 0.35, 60)),
        ("R8", "1d TSMOM 30/5 周度 + BTC波动目标30%/30d（入场缩放）", "TSMOM+VT", "1d",
         "基础同R1；g_t=clip(0.30/σ̂_BTC,t,0,1)，σ̂_BTC=BTC日收益30d年化波动(shift1)；开仓 stake=0.05·g_t·equity",
         build_vt_weights("btc", 30, 5, 0.30, 30)),
        ("R9", "4h TSMOM 60/1 每4h 净敞口 逆波动30d", "TSMOM-4h", "4h",
         "s_i=sign(close[t-6]/close[t-360]-1)（60d、跳过1d）；每4h等权逆波动(30d) 归一 gross=1",
         build_4h_tsmom(60, 1, "bar", "iv30")),
        ("R10", "4h 唐奇安 60/10 日频 净敞口 等权", "Donchian", "4h",
         "多: close>max(high,60d).shift(1); 空: close<min(low,60d).shift(1); 反向10d通道平仓; 活跃币等权 gross=1",
         build_donchian("4h", 60, 10, "daily")),
        ("R11", "1d 唐奇安 60/10 日频 净敞口 等权", "Donchian", "1d",
         "多: close>max(high,60d).shift(1); 空: close<min(low,60d).shift(1); 反向10d通道平仓; 活跃币等权 gross=1",
         build_donchian("1d", 60, 10, "daily")),
        ("R12", "1d TSMOM 30/5 周度 + 6×ATR14 移动止损", "TSMOM+ATR止损", "1d",
         "基础同R1；持仓期收盘价自最高/最低收盘回撤>6×ATR14 则次日开盘平仓，下一调仓日同向信号再入场",
         build_tsmom_atr_stop(6.0)),
        ("R13", "1d TSMOM 30/5 周度 + 自身波动目标25%/60d（入场缩放，进取版）", "TSMOM+VT", "1d",
         "基础同R1；g_t=clip(0.25/σ̂_t,0,1)，σ̂_t=策略自身过去60d日净收益年化波动(shift1)；开仓 stake=0.05·g_t·equity",
         build_vt_weights("self", 30, 5, 0.25, 60)),
        ("R14", "1d TSMOM 多窗口多数投票 E2（28/4,28/5,28/6,30/5,32/5）周度净敞口等权", "TSMOM集成", "1d",
         "s_i=sign(mean_k sign(close[t-skip_k]/close[t-N_k]-1)), 5 个子信号等权投票；周度等权 ±1/20",
         build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)])),
        ("R15", "E2 多数投票 + 市场波动目标35%/60d（入场缩放）", "TSMOM集成+VT", "1d",
         "信号同R14；g_t=clip(0.35/σ̂_mkt,t,0,1)，σ̂_mkt=20币等权市场日收益60d年化波动(shift1)；开仓 stake=0.05·g_t·equity",
         build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)], vt=("market", 0.35, 60))),
        ("R16", "E2 多数投票 + 自身波动目标20%/60d（入场缩放）", "TSMOM集成+VT", "1d",
         "信号同R14；g_t=clip(0.20/σ̂_t,0,1)，σ̂_t=策略自身过去60d日净收益年化波动(shift1)；开仓 stake=0.05·g_t·equity",
         build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)], vt=("self", 0.20, 60))),
        ("R17", "E2 多数投票 + BTC波动目标30%/30d（入场缩放）", "TSMOM集成+VT", "1d",
         "信号同R14；g_t=clip(0.30/σ̂_BTC,t,0,1)，σ̂_BTC=BTC日收益30d年化波动(shift1)；开仓 stake=0.05·g_t·equity",
         build_ensemble([(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)], vt=("btc", 0.30, 30))),
    ]
    rows = []
    for key, label, family, tf, formula, (w, data) in cands:
        rows.append(summarize(key, label, family, tf, formula, w, data))
        print(f"{key} done {time.time()-t0:.1f}s", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(T.RESULT_DIR, "final_candidates.csv"), index=False)

    main_cols = ["key", "label", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd",
                 "to", "avg_gross", "n_tr", "n_va", "n_long_tr", "n_short_tr", "n_long_va", "n_short_va"]
    print("\n===== MAIN (common.evaluate, MTM, fee=0.0006, funding included) =====")
    print(df[main_cols].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    yrs = ["sh_2021", "sh_2022", "sh_2023", "sh_2024H1", "sh_2024H2", "sh_2025H1"]
    print("\n===== YEARLY MTM SHARPE =====")
    print(df[["key"] + yrs].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    yrs_c = ["shc_2021", "shc_2022", "shc_2023", "shc_2024H1", "shc_2024H2", "shc_2025H1"]
    print("\n===== YEARLY CLOSE-DATE SHARPE (逐笔近似) =====")
    print(df[["key"] + yrs_c].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    sup = ["key", "tr_sh_close", "va_sh_close", "loss_close", "tr_sh_close_fix", "va_sh_close_fix",
           "tr_sh_nofee", "va_sh_nofee", "tr_sh_nofund", "va_sh_nofund", "tr_sh_gross", "va_sh_gross",
           "funding_drag_tr", "funding_drag_va", "fee_drag_tr", "fee_drag_va"]
    print("\n===== CLOSE-DATE & COST SENSITIVITY =====")
    print(df[sup].to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    ls = ["key", "long_tr_sh", "short_tr_sh", "long_va_sh", "short_va_sh", "long_tr_ann", "short_tr_ann",
          "long_va_ann", "short_va_ann", "win_close", "hold_bars", "tr_vol", "va_vol"]
    print("\n===== LONG/SHORT ATTRIBUTION =====")
    print(df[ls].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    # save compact markdown-style tables for report
    with open(os.path.join(T.RESULT_DIR, "final_tables.md"), "w", encoding="utf-8") as fh:
        fh.write("### Main\n" + df[main_cols].to_markdown(index=False, floatfmt=".3f") + "\n\n")
        fh.write("### Yearly MTM\n" + df[["key"] + yrs].to_markdown(index=False, floatfmt=".3f") + "\n\n")
        fh.write("### Yearly close\n" + df[["key"] + yrs_c].to_markdown(index=False, floatfmt=".3f") + "\n\n")
        fh.write("### Cost & close\n" + df[sup].to_markdown(index=False, floatfmt=".3f") + "\n\n")
        fh.write("### LS\n" + df[ls].to_markdown(index=False, floatfmt=".3f") + "\n\n")
    print(f"\ntotal {time.time()-t0:.1f}s; saved final_candidates.csv / final_tables.md")


if __name__ == "__main__":
    main()
