# -*- coding: utf-8 -*-
"""overlay_lab -> engine.py 桥接：hyst 状态机信号面板、regime 处理、扩展撮合与指标。

engine.py 口径（lead 提供）：
  - 信号在 bar t 收盘确定，t+1 开盘成交；先平后开；
  - 每笔 stake = target_gross * equity / max_slots，持仓期间不调平；
  - 逐笔已实现盈亏按平仓日归集 / 10000，EP004 日频 sqrt365；
  - 含 funding_bar/funding_exact 与 6bps×2。
本文件只写 overlay_lab，不修改 engine.py。
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent))
import common as C
import engine as E

BARS_PER_DAY = {"4h": 6, "1d": 1}
WARMUP = {"4h": 120, "1d": 20}


# ------------------------------------------------------------------ regime
def btc_regime_off(close: pd.DataFrame, tf: str = "4h", ma: int = 150,
                   confirm: int = 1) -> tuple[pd.Series, pd.Series]:
    """返回 (risk_off, valid) 两个按 bar 索引的 bool Series。

    risk_off[t] 为 True ⇔ 截至 t 所在日之前的 BTC 日线收盘连续 confirm 日低于
    MA(ma)（严格呈下降确认；confirm=1 即前一日收盘低于 MA）。
    只用前一交易日及更早的日线收盘，映射到该日所有 4h bar；无未来信息。
    """
    close_d = close.groupby(close.index.floor("D")).last()
    btc = close_d["BTC"]
    ma_s = btc.rolling(ma).mean()
    above = btc > ma_s
    valid_d = ma_s.notna()
    dn = above.rolling(confirm).max().shift(1) == 0
    valid_d = valid_d.shift(1) & (above.rolling(confirm).count().shift(1) >= confirm)
    dn = dn & valid_d
    bars = close.index
    off = pd.Series(dn.reindex(bars.floor("D")).fillna(False).to_numpy(dtype=bool), index=bars)
    valid = pd.Series(valid_d.reindex(bars.floor("D")).fillna(False).to_numpy(dtype=bool), index=bars)
    return off, valid


def btc_vol_high(close: pd.DataFrame, tf: str = "4h", thr: float = 0.75,
                 lookback: int = 20) -> pd.Series:
    close_d = close.groupby(close.index.floor("D")).last()
    v = close_d["BTC"].pct_change().rolling(lookback).std().shift(1) * np.sqrt(365.0)
    high_d = v > thr
    bars = close.index
    return pd.Series(high_d.reindex(bars.floor("D")).fillna(False).to_numpy(dtype=bool), index=bars)


# ------------------------------------------------------------------ 信号状态机
def hyst_signals(rank: pd.DataFrame, n_long: int = 3, n_short: int = 3,
                 hold_long: int | None = None, hold_short: int | None = None,
                 min_hold: int = 0, k: int = 1, phase: int = 0,
                 start: int | None = None, two_phase: bool = False,
                 risk_off: pd.Series | None = None, risk_mode: str = "none",
                 risk_slots: int = 1,
                 short_allow: pd.Series | None = None,
                 short_force_exit: bool = True,
                 long_allow: pd.Series | None = None,
                 long_force_exit: bool = True) -> dict:
    """hyst 槽位状态机 → engine 的 entry/exit 信号面板（bool，index=bar 日期，columns=20 币）。

    入场/退出判定（每个调仓 bar t 收盘，用 rank[t]）：
      - 多头：已持有且 rank > 1 - hold_long/N 或 age < min_hold 则保留；否则退出；
              空缺席位用 rank > 1 - n_long/N 且当前未持有的标的按 rank 从高到低补足；
      - 空头对称（rank <= hold_short/N 保留；rank <= n_short/N 入场，按 rank 从低到高补足）；
      - 同一 bar 退出与进入：单相位时都发在 bar t → open[t+1] 先平后开（engine 内置先平后开）；
        两相位时退出发在 bar t（open[t+1]），进入发在 bar t+1（open[t+2]）。
    risk_off（bool Series，收盘 t 已知）与 risk_mode：
      - none: 不做 regime 动作（用于另外用 stake_mult 缩放）；
      - block: risk-off 时不发新开仓信号，旧仓按 hyst 正常退出（"只平不开/暂停开新仓"）；
      - close: risk-off 时所有持仓发退出信号、且不开新仓（"清仓+暂停"）；
      - reduce_slots: risk-off 时每侧最多保留 risk_slots 个仓位（按 rank 保留最好的），
        并对超出部分发退出信号；总敞口 ≈ (2*risk_slots/6)*target_gross。
    short_allow / long_allow（bool Series，收盘 t 已知）：
      - allow=False 时该侧不发新开仓；force_exit=True 时该侧持仓全部退出（用于空头腿条件规则）。
    """
    if hold_long is None:
        hold_long = n_long
    if hold_short is None:
        hold_short = n_short
    if start is None:
        start = WARMUP.get("4h", 120)
    R = rank.to_numpy(dtype="float64")
    idx, cols = rank.index, rank.columns
    T, N = R.shape
    sig = {k_: np.zeros((T, N), dtype=bool) for k_ in
           ["enter_long", "enter_short", "exit_long", "exit_short"]}
    ro = (pd.Series(False, index=idx) if risk_off is None
          else risk_off.reindex(idx).fillna(False)).to_numpy(dtype=bool)
    al = (pd.Series(True, index=idx) if long_allow is None
          else long_allow.reindex(idx).fillna(True)).to_numpy(dtype=bool)
    as_ = (pd.Series(True, index=idx) if short_allow is None
           else short_allow.reindex(idx).fillna(True)).to_numpy(dtype=bool)
    if k <= 1:
        dec = np.arange(T) >= start
    else:
        dec = (np.arange(T) >= start) & (np.arange(T) % k == phase % k)
    long_entry_thr = 1.0 - n_long / N
    long_keep_thr = 1.0 - hold_long / N
    short_entry_thr = n_short / N
    short_keep_thr = hold_short / N

    held_long: set[int] = set()
    held_short: set[int] = set()
    entry_bar: dict[int, int] = {}
    pending = None
    for t in range(T):
        # 两相位：在 t 发出上一决策 bar 的入场信号（执行于 open[t+1]）
        if pending is not None and pending["emit_t"] == t:
            for j in pending["new_l"]:
                sig["enter_long"][t, j] = True
                held_long.add(j)
                entry_bar[j] = pending["entry_bar"]
            for j in pending["new_s"]:
                sig["enter_short"][t, j] = True
                held_short.add(j)
                entry_bar[j] = pending["entry_bar"]
            pending = None
        if not dec[t]:
            continue
        ri = R[t]
        mode = risk_mode if (risk_mode != "none" and ro[t]) else "none"
        long_on, short_on = bool(al[t]), bool(as_[t])
        cap_l, cap_s = n_long, n_short
        block_new_l = block_new_s = False
        if mode == "close":
            block_new_l = block_new_s = True
            cap_l = cap_s = 0
        elif mode == "block":
            block_new_l = block_new_s = True
        elif mode == "reduce_slots":
            cap_l = cap_s = int(risk_slots)
        if not long_on:
            if long_force_exit:
                block_new_l = True
                cap_l = 0
            else:
                block_new_l = True
        if not short_on:
            if short_force_exit:
                block_new_s = True
                cap_s = 0
            else:
                block_new_s = True
        hl = list(held_long)
        hs = list(held_short)
        age = lambda j: t - entry_bar.get(j, -10**9) + 1
        # 正常 hyst 保留
        if mode in ("close",):
            keep_l: list[int] = []
            keep_s: list[int] = []
        else:
            keep_l = [j for j in hl if (np.isfinite(ri[j]) and ri[j] > long_keep_thr + 1e-12)
                      or (age(j) < min_hold)]
            keep_s = [j for j in hs if (np.isfinite(ri[j]) and ri[j] <= short_keep_thr + 1e-12)
                      or (age(j) < min_hold)]
        if not long_on and long_force_exit:
            keep_l = []
        if not short_on and short_force_exit:
            keep_s = []
        # 风控槽位上限：保留该侧排名最好的 cap 个
        if mode == "reduce_slots":
            keep_l = sorted(keep_l, key=lambda j: (-ri[j] if np.isfinite(ri[j]) else 1e9))[:cap_l]
            keep_s = sorted(keep_s, key=lambda j: (ri[j] if np.isfinite(ri[j]) else 1e9))[:cap_s]
        if len(keep_l) > cap_l:
            keep_l = sorted(keep_l, key=lambda j: (-ri[j] if np.isfinite(ri[j]) else 1e9))[:cap_l]
        if len(keep_s) > cap_s:
            keep_s = sorted(keep_s, key=lambda j: (ri[j] if np.isfinite(ri[j]) else 1e9))[:cap_s]
        # 退出信号
        for j in hl:
            if j not in keep_l:
                sig["exit_long"][t, j] = True
                entry_bar.pop(j, None)
        for j in hs:
            if j not in keep_s:
                sig["exit_short"][t, j] = True
                entry_bar.pop(j, None)
        # 新开仓候选（排除当前仍持有的全部标的；已退出者下一 bar 才可再入）
        occupied = set(hl) | set(hs)
        new_l: list[int] = []
        new_s: list[int] = []
        slots_l = cap_l - len(keep_l)
        slots_s = cap_s - len(keep_s)
        if slots_l > 0 and not block_new_l:
            cand = [j for j in range(N) if j not in occupied and np.isfinite(ri[j])
                    and ri[j] > long_entry_thr + 1e-12]
            cand.sort(key=lambda j: -ri[j])
            new_l = cand[:slots_l]
        if slots_s > 0 and not block_new_s:
            cand = [j for j in range(N) if j not in occupied and np.isfinite(ri[j])
                    and ri[j] <= short_entry_thr + 1e-12]
            cand.sort(key=lambda j: ri[j])
            new_s = cand[:slots_s]
        if two_phase:
            held_long, held_short = set(keep_l), set(keep_s)
            if t + 1 < T:
                pending = {"emit_t": t + 1, "new_l": new_l, "new_s": new_s, "entry_bar": t + 2}
        else:
            for j in new_l:
                sig["enter_long"][t, j] = True
                entry_bar[j] = t + 1
            for j in new_s:
                sig["enter_short"][t, j] = True
                entry_bar[j] = t + 1
            held_long, held_short = set(keep_l) | set(new_l), set(keep_s) | set(new_s)
    return {k_: pd.DataFrame(v, index=idx, columns=cols, dtype=bool) for k_, v in sig.items()}


# ------------------------------------------------------------------ 扩展撮合（仅新增 stake 缩放）
def simulate_ft_ext(signals: dict, open_px: pd.DataFrame, close_px: pd.DataFrame | None = None,
                    funding_bar: pd.DataFrame | None = None, funding_exact: pd.DataFrame | None = None,
                    fee: float = C.FEE, target_gross: float = 0.9, max_slots: int = 6,
                    start_equity: float = C.CAPITAL, capital: float = C.CAPITAL,
                    min_stake: float = 10.0, stake_mult: pd.Series | None = None,
                    short_stake_mult: pd.Series | None = None) -> dict:
    """与 engine.simulate_ft 相同，唯一新增：新开仓 stake 按 bar t 的乘数缩放。

    stake_mult[t] 在 bar t 收盘已知；信号 at bar t → 执行于 open[t+1]；
    开仓于 open[t+1] 时使用 stake_mult[t]。旧仓不缩放（对应 FT custom_stake_amount）。
    """
    cols = list(open_px.columns)
    order = {c: i for i, c in enumerate(cols)}
    dates = open_px.index
    T = len(dates)
    px = open_px.to_numpy(dtype="float64")
    cpx = (close_px if close_px is not None else open_px).to_numpy(dtype="float64")
    sig = {k: signals[k].reindex(index=dates, columns=cols).fillna(0).to_numpy(dtype=bool)
           for k in ["enter_long", "enter_short", "exit_long", "exit_short"]}
    fbar = funding_bar.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype="float64") if funding_bar is not None else np.zeros((T, len(cols)))
    fex = funding_exact.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype="float64") if funding_exact is not None else np.zeros((T, len(cols)))
    sm = (pd.Series(1.0, index=dates) if stake_mult is None
          else stake_mult.reindex(dates).fillna(1.0)).to_numpy(dtype="float64")
    ssm = (pd.Series(1.0, index=dates) if short_stake_mult is None
           else short_stake_mult.reindex(dates).fillna(1.0)).to_numpy(dtype="float64")

    positions: dict[str, dict] = {}
    cash = float(start_equity)
    trades = []
    realized_day = defaultdict(float)
    gross_traded_day = defaultdict(float)
    equity_log = np.empty(T)
    shortfall = 0

    def pos_value(p, price):
        if p["side"] == 1:
            return p["stake"] * (price / p["entry_price"])
        return p["stake"] * (2.0 - price / p["entry_price"])

    def open_pos(col, side, t, equity_now, mult=1.0):
        nonlocal cash, shortfall
        price = px[t, order[col]]
        if not np.isfinite(price) or price <= 0:
            return
        stake = target_gross * mult * equity_now / max(max_slots, 1)
        want = stake
        stake = min(want, max(cash, 0.0) * 0.999)
        if stake < min_stake:
            return
        if stake < want * 0.98:
            shortfall += 1
        efee = stake * fee
        cash -= stake + efee
        positions[col] = {"side": side, "stake": stake, "entry_price": price,
                          "entry_t": t, "entry_fee": efee, "funding": 0.0}
        gross_traded_day[dates[t].floor("D")] += stake

    def close_pos(col, t, price, reason="signal"):
        nonlocal cash
        p = positions.pop(col)
        ratio = price / p["entry_price"]
        if p["side"] == 1:
            pnl_price = p["stake"] * (ratio - 1.0)
            exit_notional = p["stake"] * ratio
            xfee = exit_notional * fee
            cash += p["stake"] * ratio - xfee
        else:
            pnl_price = p["stake"] * (1.0 - ratio)
            exit_notional = p["stake"] * ratio
            xfee = exit_notional * fee
            cash += p["stake"] + pnl_price - xfee
        f_exit = 0.0
        if fex[t, order[col]] != 0.0:
            f_exit = p["side"] * exit_notional * fex[t, order[col]]
            cash -= f_exit
        total_funding = p["funding"] + f_exit
        profit = pnl_price - p["entry_fee"] - xfee - total_funding
        realized_day[dates[t].floor("D")] += profit
        gross_traded_day[dates[t].floor("D")] += exit_notional
        trades.append({"pair": col, "side": "long" if p["side"] == 1 else "short",
                       "open_date": dates[p["entry_t"]], "close_date": dates[t],
                       "entry_price": p["entry_price"], "exit_price": price,
                       "stake": p["stake"], "profit_abs": profit,
                       "fees": p["entry_fee"] + xfee, "funding": total_funding,
                       "close_reason": reason, "hold_bars": t - p["entry_t"]})

    def equity_at(t):
        eq = cash
        for col, p in positions.items():
            eq += pos_value(p, px[t, order[col]])
        return eq

    for t in range(T):
        if t > 0:
            for col in cols:
                if col not in positions:
                    continue
                side = positions[col]["side"]
                has_exit = sig["exit_long"][t - 1, order[col]] if side == 1 else sig["exit_short"][t - 1, order[col]]
                if has_exit:
                    close_pos(col, t, px[t, order[col]], "signal")
            for col in cols:
                if col in positions:
                    continue
                want = 1 if sig["enter_long"][t - 1, order[col]] else (-1 if sig["enter_short"][t - 1, order[col]] else 0)
                if want != 0:
                    mult = sm[t - 1] * (ssm[t - 1] if want == -1 else 1.0)
                    open_pos(col, want, t, equity_at(t), mult)
        for col, p in positions.items():
            f = fbar[t, order[col]]
            if f != 0.0:
                notional = p["stake"] * px[t, order[col]] / p["entry_price"]
                cost = p["side"] * notional * f
                p["funding"] += cost
                cash -= cost
        equity_log[t] = equity_at(t)
    last = T - 1
    for col in list(positions.keys()):
        close_pos(col, last, cpx[last, order[col]], "force_close")
    idx = pd.date_range(dates[0].floor("D"), dates[-1].floor("D"), freq="D", tz="UTC")
    day_pnl = pd.Series(0.0, index=idx)
    for d, v in realized_day.items():
        if d in day_pnl.index:
            day_pnl.loc[d] += v
    daily = day_pnl / capital
    traded = pd.Series(0.0, index=idx)
    for d, v in gross_traded_day.items():
        if d in traded.index:
            traded.loc[d] += v
    trades_df = pd.DataFrame(trades)
    return {"trades": trades_df, "daily": daily, "traded": traded,
            "equity": pd.Series(equity_log, index=dates),
            "final_equity": float(equity_at(T - 1) if T else start_equity),
            "n_trades": len(trades_df), "shortfall": shortfall}


# ------------------------------------------------------------------ 指标汇总
def _yearly(daily: pd.Series):
    out = {}
    for tag, a, b in L_SEGMENTS:
        s = daily.loc[(daily.index >= pd.Timestamp(a, tz="UTC")) & (daily.index < pd.Timestamp(b, tz="UTC"))]
        if len(s) < 30 or s.std() == 0:
            out["sh_" + tag] = 0.0
            out["mdd_" + tag] = 0.0
            continue
        out["sh_" + tag] = float(s.mean() / s.std() * np.sqrt(365.0))
        eq = (1 + s).cumprod()
        out["mdd_" + tag] = float((eq / eq.cummax() - 1).min())
    return out


L_SEGMENTS = [("2021", "2021-01-01", "2022-01-01"), ("2022", "2022-01-01", "2023-01-01"),
              ("2023", "2023-01-01", "2024-01-01"), ("2024H1", "2024-01-01", "2024-07-01"),
              ("2024H2", "2024-07-01", "2025-01-01"), ("2025H1", "2025-01-01", "2025-06-30")]


def summarize(sim: dict, label: str, target_gross: float = 0.9, max_slots: int = 6,
              btc_daily: pd.Series | None = None,
              gross_series: pd.Series | None = None) -> dict:
    """汇总 engine 结果：EP004 已实现日频口径 + 逐 bar 盯市权益口径。"""
    r = E.eval_ft(sim, label)
    daily = sim["daily"]
    tdf = sim["trades"]
    tr, va = r["train"], r["valid"]
    row = {"name": label,
           "tr_sh": tr.get("ep004_sharpe", 0.0), "va_sh": va.get("ep004_sharpe", 0.0), "loss": r["loss"],
           "tr_eqsh": tr["sharpe"], "va_eqsh": va["sharpe"],
           "tr_ar": tr["ann_return"], "va_ar": va["ann_return"],
           "tr_mdd": tr["max_drawdown"], "va_mdd": va["max_drawdown"],
           "tr_calmar": tr["calmar"], "va_calmar": va["calmar"],
           "tr_vol": tr["vol"], "va_vol": va["vol"],
           "tr_sortino": tr["sortino"], "va_sortino": va["sortino"],
           "n_trades": r["n_trades"], "n_train": r.get("n_train", 0), "n_valid": r.get("n_valid", 0),
           "long_n_valid": va.get("long_n", 0), "short_n_valid": va.get("short_n", 0),
           "long_pnl_valid": va.get("long_pnl", 0.0), "short_pnl_valid": va.get("short_pnl", 0.0),
           "long_pnl_train": tr.get("long_pnl", 0.0), "short_pnl_train": tr.get("short_pnl", 0.0),
           "win_rate_valid": va.get("win_rate", 0.0), "pf_valid": va.get("profit_factor", 0.0),
           "to_tr": tr.get("turnover_per_year", 0.0), "to_va": va.get("turnover_per_year", 0.0),
           "to_yr": r["turnover_per_year"]}
    # 分年度：EP004 日频 Sharpe + 盯市权益 Sharpe/MDD
    eqd = sim["equity_daily"]
    for tag, a, b in L_SEGMENTS:
        s = daily.loc[(daily.index >= pd.Timestamp(a, tz="UTC")) & (daily.index < pd.Timestamp(b, tz="UTC"))]
        row["sh_" + tag] = (float(s.mean() / s.std() * np.sqrt(365.0))
                            if len(s) > 30 and s.std() > 0 else 0.0)
        es = E._equity_seg(eqd, pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"), tag)
        row["eqsh_" + tag] = es.get("sharpe", 0.0)
        row["mdd_" + tag] = es.get("max_drawdown", 0.0)
    # 分年度多空已实现盈亏
    if len(tdf):
        cd = pd.to_datetime(tdf["close_date"], utc=True)
        for tag, a, b in L_SEGMENTS:
            m = (cd >= pd.Timestamp(a, tz="UTC")) & (cd < pd.Timestamp(b, tz="UTC"))
            seg = tdf[m]
            row["long_pnl_" + tag] = float(seg.loc[seg["side"] == "long", "profit_abs"].sum())
            row["short_pnl_" + tag] = float(seg.loc[seg["side"] == "short", "profit_abs"].sum())
        # 现金不足检测：入场 stake / 理论 stake（近似：用该 bar 记录权益）
        eq = sim["equity"]
        eidx = eq.index.get_indexer(pd.to_datetime(tdf["open_date"], utc=True))
        eq_at = eq.to_numpy()[eidx]
        if gross_series is not None:
            gser = gross_series.reindex(open_px_index := sim["equity"].index).fillna(target_gross).to_numpy()
            gross_at = gser[eidx]
        else:
            gross_at = np.full(len(tdf), target_gross)
        desired = gross_at / max_slots * eq_at
        ratio = (tdf["stake"].to_numpy() / desired)
        row["stake_ratio_min"] = float(np.nanmin(ratio)) if len(ratio) else np.nan
        row["stake_below_95pct"] = int((ratio < 0.95).sum())
        row["funding_total"] = float(tdf["funding"].sum())
        row["fees_total"] = float(tdf["fees"].sum())
        # 平均持仓数与平均名义敞口（按入场 stake 近似，不含浮盈）
        dates = sim["equity"].index
        e = dates.get_indexer(pd.to_datetime(tdf["open_date"], utc=True))
        x = dates.get_indexer(pd.to_datetime(tdf["close_date"], utc=True))
        cnt = np.zeros(len(dates)); expo = np.zeros(len(dates))
        for i in range(len(tdf)):
            if e[i] >= 0 and x[i] > e[i]:
                cnt[e[i]:x[i]] += 1
                expo[e[i]:x[i]] += float(tdf["stake"].iloc[i])
        row["avg_positions"] = float(cnt.mean())
        row["avg_gross_expo"] = float(np.mean(expo / np.maximum(eq.to_numpy(), 1e-9)))
        row["pct_time_full6"] = float((cnt >= 5.5).mean())
    if btc_daily is not None:
        eq_ret = eqd.pct_change()
        df = pd.concat([eq_ret.rename("s"), btc_daily.rename("b")], axis=1)
        for tag, a, b in [("train", "2021-01-01", "2024-07-01"), ("valid", "2024-07-01", "2025-06-30")]:
            x = df.loc[pd.Timestamp(a, tz="UTC"):pd.Timestamp(b, tz="UTC")].dropna()
            row["beta_" + tag] = float(np.cov(x["s"], x["b"])[0, 1] / np.var(x["b"], ddof=1)) if len(x) > 10 else np.nan
    return row


def fmt_row(r: dict) -> str:
    return (f"{r['name']:>38s} | EP004 Sh {r['tr_sh']:5.2f}/{r['va_sh']:5.2f} loss {r['loss']:5.2f} "
            f"| eqSh {r['tr_eqsh']:5.2f}/{r['va_eqsh']:5.2f} AR {r['tr_ar']*100:5.1f}/{r['va_ar']*100:5.1f}% "
            f"MDD {r['tr_mdd']*100:5.1f}/{r['va_mdd']*100:5.1f}% | n {r['n_train']}/{r['n_valid']} TO {r['to_yr']:5.1f} | "
            + " ".join(f"{r['sh_'+t]:.2f}" for t, _, _ in L_SEGMENTS))
