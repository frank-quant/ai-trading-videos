# -*- coding: utf-8 -*-
"""ts-lab 核心工具：数据缓存、因果信号、权重构造、指标/归因/交易计数。

口径与 strategies/research/common.py 完全一致：
  - open-to-open 向量化；w[t]（t 收盘决策）于 open[t+1] 生效，持有到 open[t+2]；
  - 日频收益 = 按日汇总净 bar 收益（含 funding、手续费），无交易日补 0；
  - Sharpe = mean/std * sqrt(365)；train=[2021-01-01,2024-07-01), valid=[2024-07-01,2025-06-30)。
  - 所有信号仅用当根收盘及之前数据；不含负 shift / 全样本标准化 / 居中窗口。
"""
from __future__ import annotations

import os
import pickle
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
if RESEARCH not in sys.path:
    sys.path.insert(0, RESEARCH)
import common as C  # noqa: E402

BARS = {"30m": 48, "1h": 24, "4h": 6, "1d": 1}
CACHE = os.path.join(HERE, "cache")
os.makedirs(CACHE, exist_ok=True)
RESULT_DIR = HERE

SEGMENTS = [
    ("2021", "2021-01-01", "2022-01-01"),
    ("2022", "2022-01-01", "2023-01-01"),
    ("2023", "2023-01-01", "2024-01-01"),
    ("2024H1", "2024-01-01", "2024-07-01"),
    ("2024H2", "2024-07-01", "2025-01-01"),
    ("2025H1", "2025-01-01", "2025-06-30"),
]
SEGMENTS = [(n, pd.Timestamp(s, tz="UTC"), pd.Timestamp(e, tz="UTC")) for n, s, e in SEGMENTS]


def load(tf: str = "1d", refresh: bool = False) -> dict:
    """加载并缓存某周期面板（OHLCV + 对齐后的 funding）。"""
    path = os.path.join(CACHE, f"panel_{tf}.pkl")
    if not refresh and os.path.exists(path):
        with open(path, "rb") as fh:
            return pickle.load(fh)
    o = C.load_ohlcv(tf)
    data = {
        "tf": tf,
        "bars_per_day": BARS[tf],
        "open": o["open"], "high": o["high"], "low": o["low"],
        "close": o["close"], "volume": o["volume"],
        "funding": C.funding_at_bars(tf),   # 8h 事件对齐到 bar；与 common.evaluate 一致
    }
    with open(path, "wb") as fh:
        pickle.dump(data, fh)
    return data


# ----------------------------- 信号 ---------------------------------
def ts_mom(close: pd.DataFrame, N: int, skip: int = 0) -> pd.DataFrame:
    """N bar 时序动量（可跳过最近 skip bar）：close[t-skip]/close[t-N]-1。"""
    return close.shift(skip) / close.shift(N) - 1.0


def sign_signal(score: pd.DataFrame, deadband: float = 0.0) -> pd.DataFrame:
    """score > deadband → +1，< -deadband → -1，其余 0。"""
    s = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    s[score > deadband] = 1.0
    s[score < -deadband] = -1.0
    return s


def hysteresis_state(score: pd.DataFrame, enter: float = 0.0,
                     exit_long: float | None = None, exit_short: float | None = None,
                     allow_short: bool = True) -> pd.DataFrame:
    """带死区/滞后的时序状态机，仅用当根及之前的数据（逐列因果循环）。

    state: 1 多 / -1 空 / 0 空仓。
      - state<=0 且 score > enter        → +1（空仓开多 或 空翻多）
      - state>=0 且 score < -enter       → -1（空仓开空 或 多翻空；allow_short=False 时仅平多）
      - state==+1 且 score < exit_long   → 0
      - state==-1 且 score > -exit_short → 0
    缺省 exit_long=exit_short=0：等价于 sign(score)，始终在场。
    """
    if exit_long is None:
        exit_long = 0.0
    if exit_short is None:
        exit_short = 0.0
    out = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    arr = score.to_numpy(dtype="float64")
    res = np.zeros_like(arr)
    n, m = arr.shape
    for j in range(m):
        st = 0
        col = arr[:, j]
        o = res[:, j]
        for i in range(n):
            x = col[i]
            if np.isnan(x):
                o[i] = 0.0
                continue
            if st <= 0 and x > enter:
                st = 1
            elif st >= 0 and x < -enter and allow_short:
                st = -1
            elif st == 1 and x < exit_long:
                st = 0
            elif st == -1 and x > -exit_short:
                st = 0
            o[i] = st
    out.iloc[:, :] = res
    return out


def donchian_state(high: pd.DataFrame, low: pd.DataFrame, close: pd.DataFrame,
                   n_entry: int, n_exit: int, allow_short: bool = True,
                   allow_long: bool = True) -> pd.DataFrame:
    """唐奇安通道突破状态机（收盘确认，仅用当根及之前；通道取 prior N bar，已 shift(1)）。

    多：close > 过去 n_entry bar 最高价 → 开多；close < 过去 n_exit bar 最低价 → 平多。
    空：close < 过去 n_entry bar 最低价 → 开空；close > 过去 n_exit bar 最高价 → 平空。
    多空同在时，反向突破直接反手。
    """
    up_in = high.rolling(n_entry, min_periods=n_entry).max().shift(1)
    dn_in = low.rolling(n_entry, min_periods=n_entry).min().shift(1)
    up_out = high.rolling(n_exit, min_periods=n_exit).max().shift(1)
    dn_out = low.rolling(n_exit, min_periods=n_exit).min().shift(1)
    out = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    c = close.to_numpy(dtype="float64")
    ui = up_in.to_numpy(dtype="float64"); di = dn_in.to_numpy(dtype="float64")
    uo = up_out.to_numpy(dtype="float64"); do_ = dn_out.to_numpy(dtype="float64")
    res = np.zeros_like(c)
    n, m = c.shape
    for j in range(m):
        st = 0
        for i in range(n):
            x = c[i, j]
            if np.isnan(x) or np.isnan(ui[i, j]) or np.isnan(uo[i, j]):
                res[i, j] = 0.0
                continue
            if st <= 0 and allow_long and x > ui[i, j]:
                st = 1
            elif st >= 0 and allow_short and x < di[i, j]:
                st = -1
            elif st == 1 and x < do_[i, j]:
                st = 0
            elif st == -1 and x > uo[i, j]:
                st = 0
            res[i, j] = st
    out.iloc[:, :] = res
    return out


# ----------------------------- 权重 ---------------------------------
def normalize_weights(raw: pd.DataFrame, gross: float = 1.0,
                      equal_side: bool = False) -> pd.DataFrame:
    """把带符号的 raw 分数转为组合权重。

    equal_side=False：所有活跃币 |w| 之和 = gross（Freqtrade unlimited 在 20 槽全满时的近似）。
    equal_side=True ：多头侧合计 +gross/2，空头侧合计 -gross/2（需 custom_stake）。
    """
    r = raw.fillna(0.0).astype("float64")
    if equal_side:
        lp = r.clip(lower=0.0)
        sn = (-r.clip(upper=0.0))
        ls = lp.sum(axis=1)
        ss = sn.sum(axis=1)
        wl = lp.div(ls.where(ls > 0), axis=0).fillna(0.0) * (gross * 0.5)
        ws = sn.div(ss.where(ss > 0), axis=0).fillna(0.0) * (gross * 0.5)
        return wl - ws
    tot = r.abs().sum(axis=1)
    return r.div(tot.where(tot > 0), axis=0).fillna(0.0) * gross


def equal_weights(signal: pd.DataFrame, gross: float = 1.0,
                  equal_side: bool = False) -> pd.DataFrame:
    return normalize_weights(signal, gross=gross, equal_side=equal_side)


def invvol_weights(signal: pd.DataFrame, vol: pd.DataFrame, gross: float = 1.0,
                   equal_side: bool = False) -> pd.DataFrame:
    """逆波动率（风险平价）权重：raw = signal / vol，再归一化。"""
    v = vol.reindex_like(signal).clip(lower=1e-8)
    raw = signal.fillna(0.0) / v
    return normalize_weights(raw, gross=gross, equal_side=equal_side)


def rebalance(w: pd.DataFrame, rule: str = "daily") -> pd.DataFrame:
    """按日历采样目标权重并持有到下次调仓。

    rule:
      bar      每根 bar 调仓（决策当根收盘、下一根开盘执行）
      daily    每日 00:00 UTC bar 决策
      weekly   = weekly0，周一 00:00 UTC bar 决策
      weekly0..weekly6  指定星期几（0=周一）00:00 UTC bar 决策
      monthly  每月 1 日 00:00 UTC bar 决策
      k2/k3/k5/k10/k14/k21  每 k 个自然日（00:00 UTC bar）调仓一次
    """
    if rule == "bar":
        return w.fillna(0.0)
    idx = w.index
    if rule == "daily":
        is_reb = (idx.hour == 0) & (idx.minute == 0)
    elif rule == "weekly":
        is_reb = (idx.dayofweek == 0) & (idx.hour == 0) & (idx.minute == 0)
    elif rule.startswith("weekly") and rule[len("weekly"):].isdigit():
        wd = int(rule[len("weekly"):])
        is_reb = (idx.dayofweek == wd) & (idx.hour == 0) & (idx.minute == 0)
    elif rule == "monthly":
        is_reb = (idx.day == 1) & (idx.hour == 0) & (idx.minute == 0)
    elif rule.startswith("k") and rule[1:].isdigit():
        k = int(rule[1:])
        days = idx.floor("D")
        uniq = pd.DatetimeIndex(sorted(days.unique()))
        day_pos = uniq.get_indexer(days)
        is_reb = ((day_pos % k) == 0) & (idx.hour == 0) & (idx.minute == 0)
    else:
        raise ValueError(rule)
    is_reb = np.asarray(is_reb)
    out = w.copy()
    out.loc[~is_reb, :] = np.nan
    return out.ffill().fillna(0.0)


def random_vol(close: pd.DataFrame, win: int) -> pd.DataFrame:
    """已实现波动率（bar 收益滚动标准差）；仅用当根及之前。"""
    return close.pct_change().rolling(win, min_periods=max(5, win // 3)).std()


def vol_target_g(w0: pd.DataFrame, data: dict, target: float = 0.30,
                 lookback: int = 60, rule: str = "weekly",
                 max_scale: float = 1.0, fee: float = C.FEE) -> pd.Series:
    """因果波动率目标系数 g[t]（只降杠杆、不加杠杆），按 bar 索引返回。

    用未缩放策略按 rule 调仓后的日频净收益，取截至 t-1 日的滚动年化波动 σ̂[t]
    （shift(1)，决策时已知），g[t]=clip(target/σ̂[t], 0, max_scale)。
    """
    w_reb = rebalance(w0, rule)
    sim = C.simulate(w_reb, data["open"], fee=fee, funding=data["funding"])
    daily = sim["daily"]
    roll = daily.rolling(lookback, min_periods=max(10, lookback // 2)).std().shift(1)
    vol = roll * np.sqrt(365.0)
    g = (target / vol).clip(lower=0.0, upper=max_scale)
    # 预热期（波动估计尚不可得）按满仓 g=1，避免无谓的空仓；一旦可得即按目标波动缩放
    g = g.reindex(data["open"].index.floor("D")).fillna(1.0)
    return pd.Series(g.to_numpy(), index=w0.index)


def vol_target_weights(w0: pd.DataFrame, data: dict, target: float = 0.30,
                       lookback: int = 60, rule: str = "weekly",
                       max_scale: float = 1.0, fee: float = C.FEE) -> pd.DataFrame:
    """组合波动率目标 overlay：在调仓日采样 w0*g 并持有（需要能调整存量仓位）。"""
    gbar = vol_target_g(w0, data, target=target, lookback=lookback, rule=rule,
                        max_scale=max_scale, fee=fee)
    return rebalance(w0.mul(gbar, axis=0), rule)


def entry_scaled_weights(signal_reb: pd.DataFrame, g: pd.Series,
                         per_asset: float = 0.05) -> pd.DataFrame:
    """入场时波动率缩放（可用 custom_stake_amount 近似实现，存量仓位不调）。

    signal_reb 为已按调仓规则采样持有的 ±1/0 信号；仅当某币符号变化时，按决策时 g
    重新定仓位（每币 per_asset*g）；符号不变则维持入场时仓位，不随 g 缩放。
    """
    sig = np.sign(signal_reb.fillna(0.0))
    gv = g.reindex(sig.index).fillna(0.0).to_numpy(dtype="float64")
    s = sig.to_numpy(dtype="float64")
    n, m = s.shape
    w = np.zeros_like(s)
    cur = np.zeros(m)
    prev = np.zeros(m)
    for i in range(n):
        for j in range(m):
            if s[i, j] != prev[j]:
                cur[j] = s[i, j] * per_asset * (gv[i] if s[i, j] != 0 else 0.0)
            w[i, j] = cur[j]
        prev = s[i, :]
    return pd.DataFrame(w, index=sig.index, columns=sig.columns)


# ----------------------------- 指标 ---------------------------------
def _turnover_year(sim, daily) -> float:
    turn_daily = sim["turnover"].groupby(sim["turnover"].index.floor("D")).sum().reindex(daily.index, fill_value=0.0)
    yr = (daily.index >= C.TRAIN_START) & (daily.index < C.VALID_END)
    return float(turn_daily[yr].mean() * 365.0)


def trade_proxy(w: pd.DataFrame, tf: str) -> tuple[int, int]:
    """按模拟持仓统计"平仓次数"（近似 Freqtrade 成交笔数）：train / valid。

    每个 bar 持仓符号变化（含反向/平仓）计一次平仓；区间末仍持有的仓位按期末平仓计。
    """
    held = w.shift(1).fillna(0.0)
    sgn = np.sign(held)
    prev = sgn.shift(1).fillna(0.0)
    closes = (sgn != prev) & (prev != 0)
    idx = closes.index
    m_tr = (idx >= C.TRAIN_START) & (idx < C.VALID_START)
    m_va = (idx >= C.VALID_START) & (idx < C.VALID_END)
    n_tr = int(closes[m_tr].sum().sum())
    n_va = int(closes[m_va].sum().sum())
    last = sgn[m_va]
    if len(last):
        n_va += int((last.iloc[-1] != 0).sum())
    return n_tr, n_va


def basic(w: pd.DataFrame, data: dict, fee: float = C.FEE, funding_on: bool = True) -> dict:
    """一次 common.evaluate + 逐年 Sharpe + 敞口 + 交易计数。"""
    tf = data["tf"]
    funding = data["funding"] if funding_on else None
    r = C.evaluate(w, data["open"], fee=fee, funding=funding)
    tr, va = r["train"], r["valid"]
    daily = r["sim"]["daily"]
    held = r["sim"]["held"]
    row = {
        "tf": tf, "tr_sh": tr["sharpe"], "va_sh": va["sharpe"], "loss": r["loss"],
        "gap": max(0.0, tr["sharpe"] - va["sharpe"]),
        "tr_ar": tr["ann_return"], "va_ar": va["ann_return"],
        "tr_mdd": tr["max_drawdown"], "va_mdd": va["max_drawdown"],
        "tr_vol": tr["vol"], "va_vol": va["vol"],
        "tr_calmar": tr["calmar"], "va_calmar": va["calmar"],
        "tr_sortino": tr["sortino"], "va_sortino": va["sortino"],
        "to_year": r["turnover_per_year"],
    }
    for name, s, e in SEGMENTS:
        row[f"sh_{name}"] = C.seg_metrics(daily, s, e)["sharpe"]
    for name, s, e in SEGMENTS:
        row[f"ar_{name}"] = C.seg_metrics(daily, s, e)["ann_return"]
    row["avg_gross"] = float(held.abs().sum(axis=1).mean())
    row["avg_long"] = float(held.clip(lower=0).sum(axis=1).mean())
    row["avg_short"] = float((-held.clip(upper=0)).sum(axis=1).mean())
    row["avg_net"] = float(held.sum(axis=1).mean())
    ntr, nva = trade_proxy(w, tf)
    row["n_tr"], row["n_va"] = ntr, nva
    row["_daily"] = daily
    row["_sim"] = r["sim"]
    row["_r"] = r
    row["_funding_on"] = funding_on
    row["_fee"] = fee
    return row


def attribution(row: dict, data: dict, fee: float | None = None) -> dict:
    """把净收益拆为 多腿/空腿 的 价格、funding、手续费，并给出 train/valid 分段贡献。"""
    if fee is None:
        fee = row["_fee"]
    sim = row["_sim"]
    held = sim["held"]
    open_px = data["open"]
    ret = open_px.pct_change().shift(-1)
    ret = ret.where(open_px.notna().shift(-1) & open_px.notna()).fillna(0.0)
    f = data["funding"].reindex(index=held.index, columns=held.columns).fillna(0.0)
    hl = held.clip(lower=0.0)
    hs = held.clip(upper=0.0)
    gl = (hl * ret).sum(axis=1)
    gs = (hs * ret).sum(axis=1)
    fl = (hl * f).sum(axis=1)
    fs = (hs * f).sum(axis=1)
    dl = hl.diff()
    dl.iloc[0] = hl.iloc[0]
    ds = hs.diff()
    ds.iloc[0] = hs.iloc[0]
    cl = dl.abs().sum(axis=1) * fee
    cs = ds.abs().sum(axis=1) * fee
    parts = {
        "long_price": gl, "short_price": gs,
        "long_funding": fl, "short_funding": fs,
        "long_fee": cl, "short_fee": cs,
    }
    daily_parts = {}
    idx = sim["daily"].index
    out = {}
    for k, v in parts.items():
        d = v.groupby(v.index.floor("D")).sum().reindex(idx, fill_value=0.0)
        daily_parts[k] = d
        out[f"ann_{k}"] = float(d.mean() * 365.0)
    for leg in ["long", "short"]:
        net = daily_parts[f"{leg}_price"] - daily_parts[f"{leg}_funding"] - daily_parts[f"{leg}_fee"]
        daily_parts[f"{leg}_net"] = net
        for lbl, s, e in [("tr", C.TRAIN_START, C.VALID_START), ("va", C.VALID_START, C.VALID_END),
                          ("all", C.TRAIN_START, C.VALID_END)]:
            x = net.loc[(net.index >= s) & (net.index < e)]
            out[f"{leg}_{lbl}_sh"] = float(x.mean() / x.std() * np.sqrt(365.0)) if x.std() > 0 else 0.0
            out[f"{leg}_{lbl}_ann"] = float(x.mean() * 365.0)
    # 总成本年化（正=拖累）
    out["funding_drag_all"] = float((daily_parts["long_funding"] + daily_parts["short_funding"]).mean() * 365.0)
    out["fee_drag_all"] = float((daily_parts["long_fee"] + daily_parts["short_fee"]).mean() * 365.0)
    for lbl, s, e in [("tr", C.TRAIN_START, C.VALID_START), ("va", C.VALID_START, C.VALID_END)]:
        m = (idx >= s) & (idx < e)
        out[f"funding_drag_{lbl}"] = float((daily_parts["long_funding"] + daily_parts["short_funding"])[m].mean() * 365.0)
        out[f"fee_drag_{lbl}"] = float((daily_parts["long_fee"] + daily_parts["short_fee"])[m].mean() * 365.0)
    out["_daily_parts"] = daily_parts
    return out


def fee_funding_sensitivity(w: pd.DataFrame, data: dict) -> dict:
    """费用/funding 敏感性：净(fee+funding) / 仅扣funding(fee=0) / 仅扣fee(funding=0) / 毛(fee=0,funding=0)。"""
    out = {}
    for key, fee, fon in [
        ("net", C.FEE, True),
        ("nofee", 0.0, True),
        ("nofund", C.FEE, False),
        ("gross", 0.0, False),
    ]:
        b = basic(w, data, fee=fee, funding_on=fon)
        out[f"tr_sh_{key}"] = b["tr_sh"]
        out[f"va_sh_{key}"] = b["va_sh"]
        out[f"tr_ar_{key}"] = b["tr_ar"]
        out[f"va_ar_{key}"] = b["va_ar"]
    return out


def trade_sim(w: pd.DataFrame, data: dict, fee: float = C.FEE,
              funding_on: bool = True, capital: float = C.CAPITAL,
              compound: bool = True) -> dict:
    """逐笔还原：按持仓符号变化开/平仓，仓位在入场时定死（对应 Freqtrade 无中途调仓）。

    - 入场：sign(w[t-1]) 变化后的 open[t]；出场：sign 变化后的 open[t']（期末按最后 bar close 平）。
    - 单笔单价收益 r = 方向*(exit/entry-1) - 2*fee - 方向*Σfunding。
    - compound=False：权重 wt 为固定资金占比，pnl = wt*r*capital（无复利）。
    - compound=True ：入场时 stake = wt * 当前已实现权益，pnl 以 USDT 计并累入权益
      （近似 Freqtrade stake_amount=unlimited 下的复利；日收益 = pnl_usdt/capital）。
    - 平仓日按平仓 bar 时间戳归集（Freqtrade close_date 口径）。
    返回 {"trades", "daily_close_pnl", "n_trades"}；daily_close_pnl 为相对初始资金的日收益。
    """
    held = w.shift(1).fillna(0.0)
    idx = held.index
    h = held.to_numpy(dtype="float64")
    op = data["open"].to_numpy(dtype="float64")
    cl = data["close"].to_numpy(dtype="float64")
    n, m = h.shape
    f = data["funding"].reindex(index=held.index, columns=held.columns).fillna(0.0).to_numpy(dtype="float64") if funding_on else np.zeros((n, m))
    s = np.sign(h)
    ev = []
    for j in range(m):
        col = s[:, j]
        i = 0
        while i < n:
            if col[i] == 0:
                i += 1
                continue
            a = i
            d = col[i]
            while i < n and col[i] == d:
                i += 1
            b = i
            wt = abs(h[a, j])
            entry = op[a, j]
            if b < n:
                exit_px = op[b, j]
                exit_time = idx[b]
                fund = float(f[a:b, j].sum())
            else:
                exit_px = cl[n - 1, j]
                exit_time = idx[n - 1]
                fund = float(f[a:n, j].sum())
            gross_r = d * (exit_px / entry - 1.0)
            fees_r = 2.0 * fee
            fund_r = d * fund
            r = gross_r - fees_r - fund_r
            ev.append((idx[a], exit_time, r, gross_r, fees_r, fund_r, wt, j, d, b - a))
    trades = pd.DataFrame(ev, columns=["entry_time", "close_date", "r", "gross_r", "fees_r", "fund_r",
                                       "wt", "asset", "dir", "hold_bars"])
    if len(trades) == 0:
        return {"trades": trades, "daily_close_pnl": pd.Series(dtype="float64"), "n_trades": 0,
                "final_equity": capital}
    if compound:
        events = [(t, 1, i) for i, t in enumerate(trades["entry_time"])]
        events += [(t, 0, i) for i, t in enumerate(trades["close_date"])]
        events.sort(key=lambda x: (x[0], x[1]))
        equity = capital
        stake = np.zeros(len(trades))
        pnl = np.zeros(len(trades))
        for _, kind, i in events:
            if kind == 1:
                stake[i] = trades.at[i, "wt"] * equity
            else:
                p = stake[i] * trades.at[i, "r"]
                pnl[i] = p
                equity += p
        trades["pnl"] = pnl
        trades["stake"] = stake
        trades["gross"] = stake * trades["gross_r"]
        trades["fees"] = stake * trades["fees_r"]
        trades["funding_cost"] = stake * trades["fund_r"]
        final_equity = equity
    else:
        trades["stake"] = trades["wt"] * capital
        trades["pnl"] = trades["stake"] * trades["r"]
        trades["gross"] = trades["stake"] * trades["gross_r"]
        trades["fees"] = trades["stake"] * trades["fees_r"]
        trades["funding_cost"] = trades["stake"] * trades["fund_r"]
        final_equity = capital + trades["pnl"].sum()
    daily_close = trades.groupby(trades["close_date"].dt.floor("D"))["pnl"].sum() / capital
    return {"trades": trades, "daily_close_pnl": daily_close, "n_trades": int(len(trades)),
            "final_equity": float(final_equity)}


def trade_metrics(w: pd.DataFrame, data: dict, fee: float = C.FEE,
                  funding_on: bool = True, capital: float = C.CAPITAL,
                  compound: bool = True) -> dict:
    """按 EP004 平仓日归集口径计算 train/valid Sharpe、loss、逐笔贡献。"""
    ts = trade_sim(w, data, fee=fee, funding_on=funding_on, capital=capital, compound=compound)
    trades = ts["trades"]
    idx = pd.date_range(data["open"].index.min().floor("D"), data["open"].index.max().floor("D"),
                        freq="D", tz="UTC")
    daily = ts["daily_close_pnl"].reindex(idx, fill_value=0.0)
    # EP004 口径 Sharpe：日收益 = 平仓 PnL / 初始资金（固定分母，无交易日补 0）
    tr = C.seg_metrics(daily, C.TRAIN_START, C.VALID_START)
    va = C.seg_metrics(daily, C.VALID_START, C.VALID_END)
    gap = max(0.0, tr["sharpe"] - va["sharpe"])
    # 逐笔复利/已实现权益曲线（仅平仓日变动）：用于年化收益/MDD
    daily_usdt = daily * capital
    equity = capital + daily_usdt.cumsum()
    eq_ret = equity / equity.shift(1).fillna(capital) - 1.0
    tr_eq = C.seg_metrics(eq_ret, C.TRAIN_START, C.VALID_START)
    va_eq = C.seg_metrics(eq_ret, C.VALID_START, C.VALID_END)
    out = {
        "tr_sh_close": tr["sharpe"], "va_sh_close": va["sharpe"],
        "tr_ar_close": tr_eq["ann_return"], "va_ar_close": va_eq["ann_return"],
        "tr_mdd_close": tr_eq["max_drawdown"], "va_mdd_close": va_eq["max_drawdown"],
        "loss_close": -(va["sharpe"] - 0.5 * gap),
        "final_equity": ts["final_equity"],
    }
    cd = trades["close_date"]
    out["n_tr_close"] = int(((cd >= C.TRAIN_START) & (cd < C.VALID_START)).sum())
    out["n_va_close"] = int(((cd >= C.VALID_START) & (cd < C.VALID_END)).sum())
    out["n_out_close"] = int((cd >= C.VALID_END).sum())
    for name, s, e in SEGMENTS:
        out[f"shc_{name}"] = C.seg_metrics(daily, s, e)["sharpe"]
    # long / short leg close-PnL attribution
    if len(trades):
        for dlab, dval in [("long", 1), ("short", -1)]:
            sub = trades[trades["dir"] == dval]
            dl = sub.groupby(sub["close_date"].dt.floor("D"))["pnl"].sum().reindex(idx, fill_value=0.0) / capital
            for lbl, s, e in [("tr", C.TRAIN_START, C.VALID_START), ("va", C.VALID_START, C.VALID_END)]:
                x = dl.loc[(dl.index >= s) & (dl.index < e)]
                out[f"{dlab}_{lbl}_sh_close"] = float(x.mean() / x.std() * np.sqrt(365.0)) if x.std() > 0 else 0.0
                out[f"{dlab}_{lbl}_ann_close"] = float(x.mean() * 365.0)
        out["pnl_ann_close"] = float(trades["pnl"].sum() / capital / len(daily) * 365.0)
    out["win_rate_close"] = float((trades["pnl"] > 0).mean()) if len(trades) else 0.0
    out["avg_trade_pnl_bp"] = float(trades["pnl"].mean() * 1e4) if len(trades) else 0.0
    out["_daily_close"] = daily
    out["_trades"] = trades
    return out


def concat_rows(rows: list[dict], keep: str = "") -> pd.DataFrame:
    """把 basic() 结果整理成可存 CSV 的 DataFrame（剔除以 _ 开头的对象列）。"""
    recs = []
    for r in rows:
        recs.append({k: v for k, v in r.items() if not k.startswith("_")})
    df = pd.DataFrame(recs)
    if keep:
        cols = [c for c in keep.split(",") if c in df.columns] + [c for c in df.columns if c not in keep.split(",")]
        df = df[cols]
    return df


def top_table(df: pd.DataFrame, sort: str = "loss", n: int = 20,
              cols: list[str] | None = None) -> str:
    if cols is None:
        cols = ["tf", "tr_sh", "va_sh", "loss", "tr_ar", "va_ar", "tr_mdd", "va_mdd", "to_year", "n_va"]
    cols = [c for c in cols if c in df.columns]
    return df.sort_values(sort).head(n)[cols].to_string(index=False, float_format=lambda x: f"{x:.3f}")
