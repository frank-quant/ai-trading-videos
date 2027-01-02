# -*- coding: utf-8 -*-
"""overlay_lab 研究工具：基线信号、换手/仓位叠加、日频评估。

口径与 strategies/research/common.py 完全一致：
  - weights[t] 为 t 收盘后决定的目标权重，于 open[t+1] 调仓；
  - 日收益按 bar 收盘时刻 floor('D') 汇总，以初始资金 10000 为分母，年化 sqrt(365)；
  - 含每侧 0.06% 手续费与资金费（funding_at_bars 对齐）。
本文件只读开发数据，不修改 common.py。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent))
import common as C

SEGMENTS = [
    ("2021", "2021-01-01", "2022-01-01"),
    ("2022", "2022-01-01", "2023-01-01"),
    ("2023", "2023-01-01", "2024-01-01"),
    ("2024H1", "2024-01-01", "2024-07-01"),
    ("2024H2", "2024-07-01", "2025-01-01"),
    ("2025H1", "2025-01-01", "2025-06-30"),
]
WARMUP = 120  # 4h bars: max(84 momentum, 120 vol) -> 首根有效信号在 index 120

_STATE: dict = {}


def data(tf: str = "4h") -> dict:
    """一次加载：OHLCV、funding（common 对齐）、funding_alt（按持仓区间对齐）。"""
    if tf not in _STATE:
        o = C.load_ohlcv(tf)
        f = C.funding_at_bars(tf)
        # 事件在 (t, t+4h] 内发生 → 应计给 bar t 持有的仓位（bar t 收益在 t+4h 实现）
        f_alt = f.shift(-1).fillna(0.0)
        close = o["close"]
        ret = o["open"].pct_change().shift(-1)
        ret = ret.where(o["open"].notna().shift(-1) & o["open"].notna())
        _STATE[tf] = {
            "o": o, "open": o["open"], "high": o["high"], "low": o["low"],
            "close": close, "volume": o["volume"], "fund": f, "fund_alt": f_alt,
            "ret": ret,
        }
    return _STATE[tf]


# ---------------------------------------------------------------- 信号与权重
def xs_score(close: pd.DataFrame, L: int = 84, vol_win: int = 120,
             skip: int = 0) -> pd.DataFrame:
    r = close.pct_change()
    vol = r.rolling(vol_win).std()
    mom = close.shift(skip) / close.shift(L) - 1.0
    return mom / vol


def baseline_weights(close: pd.DataFrame, n_long: int = 3, n_short: int = 3,
                     gross: float = 1.0, L: int = 84, vol_win: int = 120,
                     skip: int = 0, rank: pd.DataFrame | None = None):
    if rank is None:
        score = xs_score(close, L=L, vol_win=vol_win, skip=skip)
        rank = C.xs_rank(score)
    w = C.weights_from_rank(rank, n_long, n_short, gross=gross)
    return w, rank


def side_weights(rank_long: pd.DataFrame, rank_short: pd.DataFrame,
                 n_long: int = 3, n_short: int = 3, long_share: float = 0.5,
                 gross: float = 1.0, exclude_overlap: bool = True) -> pd.DataFrame:
    """分别用两张排名表构建多/空腿。

    rank_long: 越高越偏多（选 top n_long）；rank_short: 越高越偏空（选 top n_short）。
    多腿总名义 = gross*long_share，空腿总名义 = gross*(1-long_share)。
    exclude_overlap=True 时，已选为多头的标的不再进入空头（净敞口更干净）。
    """
    n = rank_long.shape[1]
    w = pd.DataFrame(0.0, index=rank_long.index, columns=rank_long.columns)
    if n_long > 0:
        w = w.mask(rank_long > (1.0 - n_long / n + 1e-12), gross * long_share / n_long)
    if n_short > 0:
        sel = rank_short > (1.0 - n_short / n + 1e-12)
        if exclude_overlap:
            sel = sel & ~(w > 0)
        w = w.mask(sel, -gross * (1.0 - long_share) / n_short)
    return w


def rebalance_mask(index: pd.DatetimeIndex, k: int, start: int = WARMUP,
                   phase: int | None = None) -> np.ndarray:
    """每 k 根 bar 调一次；决策 bar 满足 i % k == phase。

    默认 phase=k-1：k 为 6 的倍数时执行在 00:00 UTC（决策在 20:00 bar 收盘）。
    """
    if phase is None:
        phase = k - 1
    i = np.arange(len(index))
    return (i >= start) & (i % k == phase % k)


def apply_rebalance(W: pd.DataFrame, k: int, start: int = WARMUP,
                    phase: int | None = None) -> pd.DataFrame:
    """只在调仓 bar 更新目标权重，其余 bar 沿用上次目标（=持续持有）。"""
    if k <= 1:
        return W.copy()
    mask = rebalance_mask(W.index, k, start=start, phase=phase)
    out = pd.DataFrame(np.nan, index=W.index, columns=W.columns)
    out.loc[mask] = W.loc[mask]
    return out.ffill().fillna(0.0)


def lazy_weights(rank: pd.DataFrame, n_long: int = 3, n_short: int = 3,
                 buffer: float = 0.0, min_hold: int = 0, k: int = 1,
                 gross: float = 1.0, start: int = WARMUP,
                 max_hold: int = 0, phase: int | None = None,
                 allow_long: pd.Series | None = None,
                 allow_short: pd.Series | None = None,
                 force_exit_blocked: bool = True) -> pd.DataFrame:
    """滞后带 + 最短持有 + 定时调仓的状态机（每日/每 k bar 只在调仓时换股）。

    - 进入：排名进入 top n_long / bottom n_short；
    - 保留：已持有且排名仍在 top(n_long + buffer*n) / bottom(n_short + buffer*n) 内，
            或持有不足 min_hold 根；否则让出席位；
    - 补位：空缺席位按排名从高到低/低到高用通过入场阈值的新标的填满；
    - 每只权重固定为 gross*0.5/n_side；被保留的滞后仓位与新股等权。
    """
    R = rank.to_numpy(dtype=float)
    n, m = R.shape
    mask = rebalance_mask(rank.index, k, start=start, phase=phase) if k > 1 else (np.arange(n) >= start)
    long_thr = 1.0 - n_long / m
    short_thr = n_short / m
    long_keep = long_thr - buffer
    short_keep = short_thr + buffer
    w_long = gross * 0.5 / n_long
    w_short = -gross * 0.5 / n_short
    out = np.zeros((n, m))
    cur = np.zeros(m)          # 当前持有（bar i 期间），来自上一次目标
    entry = np.full(m, -10**9)  # 入场 bar index
    al_arr = None if allow_long is None else np.asarray(allow_long.reindex(rank.index).fillna(True), dtype=bool)
    as_arr = None if allow_short is None else np.asarray(allow_short.reindex(rank.index).fillna(True), dtype=bool)
    for i in range(n):
        if mask[i] and np.isfinite(R[i]).sum() >= max(n_long, n_short):
            ri = R[i]
            al = True if al_arr is None else bool(al_arr[i])
            as_ = True if as_arr is None else bool(as_arr[i])
            held_long = cur > 0
            held_short = cur < 0
            new = np.zeros(m)
            keep_long = np.zeros(m, dtype=bool)
            keep_short = np.zeros(m, dtype=bool)
            age = i - entry + 1
            # 保留：在滞后带内，或未满 min_hold
            for j in range(m):
                if held_long[j]:
                    if (np.isfinite(ri[j]) and ri[j] > long_keep) or (age[j] < min_hold):
                        keep_long[j] = True
                elif held_short[j]:
                    if (np.isfinite(ri[j]) and ri[j] <= short_keep + 1e-12) or (age[j] < min_hold):
                        keep_short[j] = True
            if not al and force_exit_blocked:
                keep_long[:] = False
            if not as_ and force_exit_blocked:
                keep_short[:] = False
            # max_hold 强制换手（可选）
            if max_hold > 0:
                keep_long &= age <= max_hold
                keep_short &= age <= max_hold
            held_any = held_long | held_short
            # 多头补位：未持有、排名过入场阈值、按排名降序
            slots_l = n_long - int(keep_long.sum())
            if al and slots_l > 0:
                cand = [j for j in range(m) if (not held_any[j]) and np.isfinite(ri[j])
                        and ri[j] > long_thr + 1e-12]
                cand.sort(key=lambda j: -ri[j])
                for j in cand[:slots_l]:
                    keep_long[j] = True
            slots_s = n_short - int(keep_short.sum())
            if as_ and slots_s > 0:
                cand = [j for j in range(m) if (not held_any[j]) and np.isfinite(ri[j])
                        and ri[j] <= short_thr + 1e-12]
                cand.sort(key=lambda j: ri[j])
                for j in cand[:slots_s]:
                    keep_short[j] = True
            new[keep_long] = w_long
            new[keep_short] = w_short
            # 记录新入场 bar（本 bar 决策，open[i+1] 成交 → 首个持有 bar 为 i+1）
            for j in range(m):
                if new[j] != 0 and cur[j] == 0:
                    entry[j] = i + 1
                elif new[j] == 0:
                    entry[j] = -10**9
                elif np.sign(new[j]) != np.sign(cur[j]):
                    entry[j] = i + 1
            cur = new
        out[i] = cur
    return pd.DataFrame(out, index=rank.index, columns=rank.columns)


# ---------------------------------------------------------------- 评估
def _daily_from_bar(bar: pd.Series) -> pd.Series:
    return bar.groupby(bar.index.floor("D")).sum()


def _sharpe(daily: pd.Series, start, end) -> float:
    s = daily.loc[(daily.index >= pd.Timestamp(start, tz="UTC")) & (daily.index < pd.Timestamp(end, tz="UTC"))]
    if len(s) < 30 or s.std() == 0 or not np.isfinite(s.std()):
        return 0.0
    return float(s.mean() / s.std() * np.sqrt(365.0))


def _mdd(daily: pd.Series, start, end) -> float:
    s = daily.loc[(daily.index >= pd.Timestamp(start, tz="UTC")) & (daily.index < pd.Timestamp(end, tz="UTC"))]
    if len(s) == 0:
        return 0.0
    eq = (1.0 + s).cumprod()
    return float((eq / eq.cummax() - 1.0).min())


def _legs(sim: dict, d: dict, funding: str = "common") -> dict:
    """多空两腿净贡献拆分（按权重符号分配 funding 与费用）。"""
    held = sim["held"]
    ret = d["ret"].reindex(index=held.index, columns=held.columns).fillna(0.0)
    f = d["fund"] if funding == "common" else d["fund_alt"]
    fund = f.reindex(index=held.index, columns=held.columns).fillna(0.0)
    fcost = held * fund
    prev = held.shift(1).fillna(0.0)
    delta = (held - prev).abs() * C.FEE
    # 费用按成交前后两腿的暴露占比分摊（平仓/开仓都归入对应腿）
    exp_long = held.clip(lower=0) + prev.clip(lower=0)
    exp_short = -(held.clip(upper=0) + prev.clip(upper=0))
    exp_tot = (exp_long + exp_short).replace(0, np.nan)
    cost_long = delta * (exp_long / exp_tot).fillna(0.0)
    cost_short = delta * (exp_short / exp_tot).fillna(0.0)
    long_g = _daily_from_bar((held.clip(lower=0) * ret).sum(axis=1))
    short_g = _daily_from_bar((held.clip(upper=0) * ret).sum(axis=1))
    # charge funding: long pays positive (negative contribution), short receives
    lf = _daily_from_bar((held.clip(lower=0) * fund).sum(axis=1))
    sf = _daily_from_bar((held.clip(upper=0) * fund).sum(axis=1))
    lc = _daily_from_bar(cost_long.sum(axis=1))
    sc = _daily_from_bar(cost_short.sum(axis=1))
    long_net = long_g - lf - lc
    short_net = short_g - sf - sc
    res = {}
    for tag, s in [("long", long_net), ("short", short_net)]:
        res[tag + "_contrib_yr"] = float(s.mean() * 365.0)
        res[tag + "_sh_train"] = _sharpe(s, "2021-01-01", "2024-07-01")
        res[tag + "_sh_valid"] = _sharpe(s, "2024-07-01", "2025-06-30")
    net_exp = held.sum(axis=1)
    res["net_exp_avg"] = float(net_exp.mean())
    res["net_exp_abs_avg"] = float(net_exp.abs().mean())
    return res


def _row_from_sim(name: str, sim: dict, d: dict, fee: float, funding: str,
                  yearly: bool = True, legs: bool = False) -> dict:
    daily = sim["daily"]
    tr = C.seg_metrics(daily, C.TRAIN_START, C.VALID_START, "train")
    va = C.seg_metrics(daily, C.VALID_START, C.VALID_END, "valid")
    gap = max(0.0, tr["sharpe"] - va["sharpe"])
    loss = -(va["sharpe"] - 0.5 * gap)
    yr = (daily.index >= C.TRAIN_START) & (daily.index < C.VALID_END)
    turn_daily = sim["turnover"].groupby(sim["turnover"].index.floor("D")).sum().reindex(daily.index, fill_value=0.0)
    to_year = float(turn_daily[yr].mean() * 365.0)
    row = {
        "name": name, "fee": fee, "funding": funding,
        "tr_sh": tr["sharpe"], "va_sh": va["sharpe"], "loss": loss,
        "tr_ar": tr["ann_return"], "va_ar": va["ann_return"],
        "tr_mdd": tr["max_drawdown"], "va_mdd": va["max_drawdown"],
        "tr_calmar": tr["calmar"], "va_calmar": va["calmar"],
        "tr_vol": tr["vol"], "va_vol": va["vol"],
        "tr_sortino": tr["sortino"], "va_sortino": va["sortino"],
        "to_yr": to_year,
    }
    if yearly:
        for tag, a, b in SEGMENTS:
            row["sh_" + tag] = _sharpe(daily, a, b)
            row["mdd_" + tag] = _mdd(daily, a, b)
    # 成本/资金费拖累（全样本与分段，年化，占初始资金比例）
    day = sim["cost"].index.floor("D")
    cost_d = sim["cost"].groupby(day).sum()
    fund_d = sim["funding"].groupby(day).sum()
    idx = pd.date_range(daily.index.min(), daily.index.max(), freq="D", tz="UTC")
    cost_d = cost_d.reindex(idx, fill_value=0.0)
    fund_d = fund_d.reindex(idx, fill_value=0.0)
    row["cost_drag_tr"] = float(cost_d.loc["2021-01-01":"2024-06-30"].mean() * 365)
    row["cost_drag_va"] = float(cost_d.loc["2024-07-01":"2025-06-29"].mean() * 365)
    row["fund_drag_tr"] = float(fund_d.loc["2021-01-01":"2024-06-30"].mean() * 365)
    row["fund_drag_va"] = float(fund_d.loc["2024-07-01":"2025-06-29"].mean() * 365)
    row["gross_ar_tr"] = float(sim["gross"].groupby(day).sum().reindex(idx, fill_value=0.0).loc["2021-01-01":"2024-06-30"].mean() * 365)
    row["gross_ar_va"] = float(sim["gross"].groupby(day).sum().reindex(idx, fill_value=0.0).loc["2024-07-01":"2025-06-29"].mean() * 365)
    if legs:
        row.update(_legs(sim, d, funding))
    return row


def evaluate(name: str, W: pd.DataFrame, fee: float = C.FEE, funding: str = "common",
             d: dict | None = None, yearly: bool = True, legs: bool = False,
             extra: bool = False) -> dict:
    """标准评估：返回一行指标（train/valid/分年度/换手/成本）。"""
    d = d or data()
    f = d["fund"] if funding == "common" else d["fund_alt"]
    r = C.evaluate(W, d["open"], fee=fee, funding=f)
    sim = r["sim"]
    row = _row_from_sim(name, sim, d, fee, funding, yearly=yearly, legs=legs)
    if extra:
        # fee=0（仍计 funding）与 fee=0/funding=0
        r_nf = C.evaluate(W, d["open"], fee=0.0, funding=f)
        row["tr_sh_nf"] = r_nf["train"]["sharpe"]
        row["va_sh_nf"] = r_nf["valid"]["sharpe"]
        r_g = C.evaluate(W, d["open"], fee=0.0, funding=None)
        row["tr_sh_gross"] = r_g["train"]["sharpe"]
        row["va_sh_gross"] = r_g["valid"]["sharpe"]
        row["tr_ar_nf"] = r_nf["train"]["ann_return"]
        row["va_ar_nf"] = r_nf["valid"]["ann_return"]
    return row


def evaluate_sim(name: str, sim: dict, fee: float = C.FEE, funding: str = "common",
                 d: dict | None = None, yearly: bool = True, legs: bool = False) -> dict:
    d = d or data()
    return _row_from_sim(name, sim, d, fee, funding, yearly=yearly, legs=legs)


# ---------------------------------------------------------------- 组合叠加：波动率目标 / 回撤熔断
def apply_daily_scale(base_W: pd.DataFrame, s_day: pd.Series,
                      decision_mask: np.ndarray | None = None) -> pd.DataFrame:
    """把日频缩放系数 s_day（按日 floor 索引、已滞后）只作用于调仓 bar，其余 bar ffill。"""
    bars = base_W.index
    mask = np.ones(len(bars), dtype=bool) if decision_mask is None else decision_mask
    S = pd.Series(np.nan, index=bars)
    S.loc[mask] = s_day.reindex(bars.floor("D")[mask]).to_numpy()
    S = S.ffill().fillna(1.0)
    return base_W.mul(S, axis=0)


def vol_target_weights(base_W: pd.DataFrame, base_daily: pd.Series, target: float,
                       lookback: int = 30, smin: float = 0.25, smax: float = 1.0,
                       decision_mask: np.ndarray | None = None) -> pd.DataFrame:
    """按策略自身已实现年化波动反向缩放总敞口（只缩不加，smax<=1 以守 1x）。

    base_daily 为未缩放基线的日收益（可为毛收益，纯外生）；在 bar t 决策时仅用
    严格早于 floor(t) 的完整交易日，故无未来信息。
    """
    hist = base_daily.rolling(lookback, min_periods=max(10, lookback // 2)).std().shift(1) * np.sqrt(365.0)
    s_day = (target / hist).clip(smin, smax)
    s_day = s_day.where(hist.notna(), 1.0).fillna(1.0)
    return apply_daily_scale(base_W, s_day, decision_mask)


def simulate_dynamic(base_W: pd.DataFrame, d: dict | None = None, fee: float = C.FEE,
                     funding: str = "common", decision_mask: np.ndarray | None = None,
                     vol_target: float | None = None, vol_lookback: int = 30,
                     vol_min: float = 0.25, vol_max: float = 1.0,
                     dd_thresh: float | None = None, dd_reduce: float = 0.0,
                     dd_recover: float | None = None, dd_cooldown: int = 0,
                     dd_warmup_days: int = 30) -> dict:
    """逐 bar 递归模拟：波动率目标（基于策略已实现收益）+ 组合回撤熔断。

    dd_thresh: 回撤超过该比例（如 0.12）触发；dd_cooldown>0 时降仓/空仓 N 根 bar
    后恢复并重置 peak；否则用 dd_recover（如 0.05）表示回撤修复到 -5% 以内才恢复。
    """
    d = d or data()
    bars = base_W.index
    cols = base_W.columns
    open_px = d["open"].reindex(index=bars, columns=cols)
    ret = d["ret"].reindex(index=bars, columns=cols).fillna(0.0).to_numpy()
    f = (d["fund"] if funding == "common" else d["fund_alt"]).reindex(index=bars, columns=cols).fillna(0.0).to_numpy()
    B = base_W.to_numpy(dtype=float)
    n, m = B.shape
    mask = (np.arange(n) >= WARMUP) if decision_mask is None else decision_mask
    held = np.zeros(m)
    prev = np.zeros(m)
    out_held = np.zeros((n, m))
    net = np.zeros(n); gross = np.zeros(n); cost = np.zeros(n); fcost = np.zeros(n)
    eq = 1.0; peak = 1.0
    risk_off = False
    cooldown = 0
    day_pnl: dict = {}
    daily_done: list = []
    scale_cur = 1.0
    start_bar = int(np.argmax(mask))
    for i in range(n):
        g = float(held @ ret[i])
        delta = held - prev
        c = float(np.abs(delta).sum() * fee)
        fc = float(held @ f[i])
        ni = g - c - fc
        out_held[i] = held
        net[i] = ni; gross[i] = g; cost[i] = c; fcost[i] = fc
        eq *= (1.0 + ni)
        if eq > peak:
            peak = eq
        dd = eq / peak - 1.0
        # 日收益：bar i 的收益在收盘(i+4h)实现；此处按 floor(i) 归日，与 common 一致
        dkey = bars[i].floor("D")
        day_pnl[dkey] = day_pnl.get(dkey, 0.0) + ni
        if i == n - 1 or bars[i].floor("D") != bars[i + 1].floor("D"):
            daily_done.append(day_pnl[dkey])
        target = held
        if mask[i] and i >= start_bar:
            s_vol = 1.0
            if vol_target is not None:
                if len(daily_done) >= max(10, vol_lookback // 2):
                    sig = float(np.std(daily_done[-vol_lookback:], ddof=1)) * np.sqrt(365.0)
                    s_vol = float(np.clip(vol_target / sig, vol_min, vol_max)) if sig > 0 else 1.0
            s_dd = 1.0
            if dd_thresh is not None:
                if dd <= -dd_thresh and not risk_off:
                    risk_off = True
                    cooldown = dd_cooldown
                if risk_off:
                    if dd_cooldown > 0:
                        if cooldown <= 0:
                            risk_off = False
                            peak = eq  # 重置高水位，避免立即再次触发
                            s_dd = 1.0
                        else:
                            s_dd = dd_reduce
                            cooldown -= 1
                    else:
                        if dd >= -dd_recover:
                            risk_off = False
                            s_dd = 1.0
                        else:
                            s_dd = dd_reduce
            scale_cur = min(s_vol, s_dd)
            target = B[i] * scale_cur
        prev = held
        held = target.copy()
    daily = pd.Series(day_pnl).sort_index()
    idx = pd.date_range(daily.index.min(), daily.index.max(), freq="D", tz="UTC")
    daily = daily.reindex(idx, fill_value=0.0)
    held_df = pd.DataFrame(out_held, index=bars, columns=cols)
    return {
        "bar_pnl": pd.Series(net, index=bars), "daily": daily,
        "held": held_df, "gross": pd.Series(gross, index=bars),
        "cost": pd.Series(cost, index=bars), "funding": pd.Series(fcost, index=bars),
        "turnover": pd.Series(np.abs(np.diff(np.vstack([np.zeros(m), out_held]), axis=0)).sum(axis=1), index=bars),
    }


def fmt(row: dict) -> str:
    return (f"{row['name']:>44s} | tr Sh {row['tr_sh']:5.2f} AR {row['tr_ar']*100:6.1f}% MDD {row['tr_mdd']*100:6.1f}% "
            f"| va Sh {row['va_sh']:5.2f} AR {row['va_ar']*100:6.1f}% MDD {row['va_mdd']*100:6.1f}% "
            f"| loss {row['loss']:5.2f} TO {row['to_yr']:5.0f}")


def save(rows, filename: str) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    df.to_csv(LAB / "results" / filename, index=False)
    return df
