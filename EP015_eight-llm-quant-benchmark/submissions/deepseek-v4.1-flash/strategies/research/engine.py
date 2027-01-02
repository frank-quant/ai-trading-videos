# -*- coding: utf-8 -*-
"""事件驱动、对齐 Freqtrade 期货回测机制的本地模拟器（研究用）。

与 common.simulate（权重法）相比，本引擎更贴近 Freqtrade：
  - 信号在 bar t 收盘确定，t+1 开盘成交；
  - 等额初始 stake（权益 * target_gross / 目标仓位数），持仓期间不调平；
  - 开/平仓双边手续费 0.06%，逐笔资金费（多头付正费率、空头收正费率）；
  - 逐笔已实现盈亏按平仓日归集 / 初始资金 10000，无交易日补 0，sqrt(365) 年化
    （与 EP004ValidLoss 同一口径）；
  - 可在同一 bar 先平后开（反手），按交易对固定顺序撮合，现金约束。
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

import common as C


def rebalance_mask(dates: pd.DatetimeIndex, interval_minutes: int,
                   anchor: str = "2021-01-01") -> pd.Series:
    """按 UTC 分钟数对齐的定期调仓掩码（anchor 为 2021-01-01 00:00 UTC）。"""
    a = pd.Timestamp(anchor, tz="UTC")
    minutes = ((dates - a).total_seconds() // 60).astype("int64")
    return pd.Series(minutes % int(interval_minutes) == 0, index=dates)


def funding_tables(tf: str = "4h") -> tuple[pd.DataFrame, pd.DataFrame]:
    """返回 (fund_bar, fund_exact)。

    fund_bar[t]  = 落在 (t - tf, t] 内所有 8h 资金费事件之和（持仓跨过该 bar 时计费）；
    fund_exact[t]= 恰好发生在 t 时刻的资金费事件（用于平仓 bar 的边界计费，
                   对齐 Freqtrade "平仓时刻若恰逢资金费时点也计入" 的行为）。
    """
    fr = C.load_funding()
    bars = C.load_panel(tf, "close").index
    step = pd.Timedelta(tf if tf != "1d" else "24h")
    bar = pd.DataFrame(0.0, index=bars, columns=fr.columns)
    exact = pd.DataFrame(0.0, index=bars, columns=fr.columns)
    ev = fr.index
    for t in bars:
        m = (ev > t - step) & (ev <= t)
        if m.any():
            bar.loc[t] = fr.loc[m].sum(axis=0).values
        if t in fr.index:
            exact.loc[t] = fr.loc[t].values
    return bar, exact


def make_xs_signals(rank: pd.DataFrame, n_long: int, n_short: int,
                    reb: pd.Series, two_phase: bool = True) -> dict:
    """由横截面排名（rank 在 t 由 <=t 信息算得）生成 FT 的 entry/exit 信号。

    两阶段调仓（two_phase=True）：
      - bar r（调仓 bar）：非目标多头/空头设 exit 信号 → 在 open[r+1] 平仓；
      - bar r+1：目标多头/空头设 enter 信号（用 r 时点的目标）→ 在 open[r+2] 开仓。
    这样平仓先于开仓，避免跨币种现金不足，目标仓位数精确、换手可控。
    """
    n = rank.shape[1]
    idx, cols = rank.index, rank.columns
    # 注意：pandas 3.0 下「tz-aware DataFrame & Series」会静默得到全 False 且极慢，
    # 这里统一用 numpy 运算后再包回 DataFrame。
    r = rank.to_numpy(dtype="float64")
    rebm = reb.reindex(idx).fillna(False).to_numpy(dtype=bool)
    tgt_l = r > (1.0 - n_long / n)
    tgt_s = r <= (n_short / n)
    reb_prev = np.roll(rebm, 1)
    reb_prev[0] = False
    if two_phase:
        tl_prev = np.roll(tgt_l, 1, axis=0)
        tl_prev[0, :] = False
        ts_prev = np.roll(tgt_s, 1, axis=0)
        ts_prev[0, :] = False
        el = tl_prev & reb_prev[:, None]
        es = ts_prev & reb_prev[:, None]
    else:
        el = tgt_l & rebm[:, None]
        es = tgt_s & rebm[:, None]
    xl = rebm[:, None] & (~tgt_l)
    xs = rebm[:, None] & (~tgt_s)
    return {k: pd.DataFrame(v, index=idx, columns=cols, dtype=bool)
            for k, v in {"enter_long": el, "enter_short": es, "exit_long": xl, "exit_short": xs}.items()}


from functools import lru_cache


def daily_signal_to_bars(daily_sig, tf: str = "4h"):
    """日线信号（index=日线日期，值在当日收盘后可知）映射到 K 线：day D 用 D-1 的日线值。

    daily_sig 可为 Series（市场级）或 DataFrame（逐币，列=币种）。
    """
    bars = C.load_panel(tf, "close").index
    use_day = bars.floor("D") - pd.Timedelta(days=1)
    if isinstance(daily_sig, pd.DataFrame):
        return pd.DataFrame({c: daily_sig[c].reindex(use_day).to_numpy() for c in daily_sig.columns},
                            index=bars)
    vals = daily_sig.reindex(use_day).to_numpy()
    return pd.Series(vals, index=bars)


@lru_cache(maxsize=32)
def tsmom_bars(tf: str = "4h", preset: str = "E2") -> pd.Series:
    """时序动量（20 币逐币）映射到 K 线，返回 +1/0/-1 的 vote 符号（因果）。"""
    close = C.load_panel("1d", "close")
    if preset == "30/5":
        target = np.sign(close.shift(5) / close.shift(30) - 1.0)
    else:  # E2: 5 个子信号多数投票
        votes = []
        for n, sk in [(28, 4), (28, 5), (28, 6), (30, 5), (32, 5)]:
            votes.append(np.sign(close.shift(sk) / close.shift(n) - 1.0))
        vote = sum(votes) / len(votes)
        target = np.sign(vote)
    return daily_signal_to_bars(target, tf)


@lru_cache(maxsize=32)
def market_vol_target(tf: str = "4h", target_vol: float = 0.35, window: int = 60) -> pd.Series:
    """市场波动率目标系数 g_t=clip(target_vol/σ̂_mkt, 0, 1)，σ̂ 为 20 币等权日收益滚动年化波动。"""
    close = C.load_panel("1d", "close")
    mkt = close.pct_change().mean(axis=1)
    sigma = mkt.rolling(window).std() * np.sqrt(365.0)
    g = (target_vol / sigma).clip(0.0, 1.0)
    return daily_signal_to_bars(g, tf).fillna(1.0)


@lru_cache(maxsize=64)
def btc_regime(tf: str = "4h", ma: int = 150, confirm: int = 3) -> pd.Series:
    """BTC 日线趋势 risk-off 状态（与策略实现一致，因果）。

    日线收盘 < MA(ma) 且连续 confirm 个交易日成立 → risk-off；
    日线 d 的状态从 d+1 00:00 UTC 起可用：4h bar 在 day D 使用截至 D-1 收盘的日线状态。
    """
    daily = C.load_panel("1d", "close")["BTC"]
    ma_s = daily.rolling(ma).mean()
    raw = (daily < ma_s).astype("float64")
    conf = (raw.rolling(confirm).sum() >= confirm - 1e-9).fillna(False)
    bars = C.load_panel(tf, "close").index
    use_day = bars.floor("D") - pd.Timedelta(days=1)
    vals = conf.reindex(use_day).to_numpy()
    return pd.Series(np.asarray(vals, dtype=bool), index=bars)


@lru_cache(maxsize=64)
def funding_roll(tf: str = "4h", window_days: int = 7) -> pd.DataFrame:
    """资金费率滚动均值面板（对齐到 K 线时间戳，因果）。

    对每根 K 线时间戳 t：取「<= t 的最近一次 8h 资金费事件」并按窗口做均值。
    因信号在 t 收盘产生，使用 t 开盘前已知的 funding 是严格因果的（保守 1 bar）。
    """
    fr = C.load_funding()
    bars = C.load_panel(tf, "close").index
    union = fr.index.union(bars)
    ff = fr.reindex(union).ffill().reindex(bars)
    bars_per_day = {"4h": 6, "1d": 1, "1h": 24, "30m": 48}.get(tf, 6)
    win = max(1, int(window_days * bars_per_day))
    return ff.rolling(win, min_periods=win).mean()


def make_hyst_signals(rank: pd.DataFrame, n_long: int, n_short: int,
                      exit_top_long: int, exit_top_short: int,
                      reb: pd.Series | None = None,
                      regime_off: pd.Series | None = None,
                      off_slots_long: int | None = None,
                      off_slots_short: int | None = None,
                      regime_reset: bool = False,
                      entry_ok_long: pd.DataFrame | None = None,
                      entry_ok_short: pd.DataFrame | None = None,
                      hold_ok_long: pd.DataFrame | None = None,
                      hold_ok_short: pd.DataFrame | None = None,
                      avoid_flip: bool = False,
                      two_phase: bool = False) -> dict:
    """滞后带 + 固定槽位状态机（信号在下一根开盘成交）。

    规则（bar t，按 rank[t] 横截面百分位，1=最强）：
      - 多头：持有中且 rank <= 1 - exit_top_long/n 则退出；空槽按 rank 从高到低补入
        rank > 1 - n_long/n 的候选，最多 n_long 个（若 keep 超过 n_long 只留 rank 最高 n_long 个）。
      - 空头对称：持有中且 rank > exit_top_short/n 则退出；空槽按 rank 从低到高补入
        rank <= n_short/n 的候选，最多 n_short 个。
      - reb 非空时只在 reb 为 True 的 bar 做退出/补仓决策（定期调仓版本）。
      - avoid_flip=True：本 bar 将退出的持仓视为 occupied，不在同 bar 反手/重入
        （对应 overlay-lab 规格 §3.1；FT 默认允许同 bar 先平后反手开）。
      - two_phase=True（配合 reb）：退出信号发在决策 bar r（open[r+1] 成交），
        新仓信号发在 bar r+1（open[r+2] 成交），天然先平后开、现金安全。
      - regime_off 为 True（risk-off）时：若 off_slots_* 给定则把该侧槽位数降为 off_slots_*；
        regime_reset=True 时在 risk-off 切换 bar 全部清仓（配合按 regime 缩放新仓位的权重模拟）。
    返回 enter_long/enter_short/exit_long/exit_short 布尔面板（t 信号 → t+1 开盘成交）。
    """
    idx, cols = rank.index, rank.columns
    n = rank.shape[1]
    r = rank.to_numpy(dtype="float64")
    T, N = r.shape
    rebm = np.ones(T, dtype=bool) if reb is None else reb.reindex(idx).fillna(False).to_numpy(dtype=bool)
    off = np.zeros(T, dtype=bool) if regime_off is None else regime_off.reindex(idx).fillna(False).to_numpy(dtype=bool)
    el = np.zeros((T, N), dtype=bool)
    es = np.zeros((T, N), dtype=bool)
    xl = np.zeros((T, N), dtype=bool)
    xs = np.zeros((T, N), dtype=bool)

    def _pan(df):
        return None if df is None else df.reindex(index=idx, columns=cols).fillna(False).to_numpy(dtype=bool)

    eokl, eoks, hokl, hoks = _pan(entry_ok_long), _pan(entry_ok_short), _pan(hold_ok_long), _pan(hold_ok_short)
    thr_el = 1.0 - n_long / n
    thr_es = n_short / n
    thr_xl = 1.0 - exit_top_long / n
    thr_xs = exit_top_short / n
    held_l: set[int] = set()
    held_s: set[int] = set()
    pending_l: list[int] = []
    pending_s: list[int] = []
    prev_off = False
    for t in range(T):
        rt = r[t]
        # ---- 两相位：上一决策 bar 的新仓在本 bar 发 enter 信号（open[t+1] 成交） ----
        if two_phase and (pending_l or pending_s):
            for j in pending_l:
                el[t, j] = True
            for j in pending_s:
                es[t, j] = True
            pending_l, pending_s = [], []
        cur_off = bool(off[t])
        reset = regime_reset and (cur_off != prev_off)
        prev_off = cur_off
        if reset:
            for j in list(held_l):
                xl[t, j] = True
            for j in list(held_s):
                xs[t, j] = True
            held_l.clear()
            held_s.clear()
            pending_l, pending_s = [], []
            continue
        if not rebm[t]:
            continue
        sl = n_long if off_slots_long is None or not cur_off else min(off_slots_long, n_long)
        ss = n_short if off_slots_short is None or not cur_off else min(off_slots_short, n_short)
        occupied = (set(held_l) | set(held_s)) if (avoid_flip or two_phase) else set()
        # ---- long ----
        keep_l = set()
        for j in held_l:
            if (rt[j] > thr_xl) and sl > 0 and (hokl is None or hokl[t, j]):
                keep_l.add(j)
        if len(keep_l) > sl:
            keep_l = set(sorted(keep_l, key=lambda j: -rt[j])[:sl])
        for j in held_l:
            if j not in keep_l:
                xl[t, j] = True
        held_l = keep_l
        if len(held_l) < sl:
            cand = [j for j in np.where(rt > thr_el)[0]
                    if j not in occupied and j not in held_l and (eokl is None or eokl[t, j])]
            cand.sort(key=lambda j: -rt[j])
            add_l = cand[: sl - len(held_l)]
            if two_phase:
                pending_l = add_l
            else:
                for j in add_l:
                    el[t, j] = True
            held_l |= set(add_l)
        # ---- short ----
        keep_s = set()
        for j in held_s:
            if (rt[j] <= thr_xs) and ss > 0 and (hoks is None or hoks[t, j]):
                keep_s.add(j)
        if len(keep_s) > ss:
            keep_s = set(sorted(keep_s, key=lambda j: rt[j])[:ss])
        for j in held_s:
            if j not in keep_s:
                xs[t, j] = True
        held_s = keep_s
        if len(held_s) < ss:
            cand = [j for j in np.where(rt <= thr_es)[0]
                    if j not in occupied and j not in held_s and (eoks is None or eoks[t, j])]
            cand.sort(key=lambda j: rt[j])
            add_s = cand[: ss - len(held_s)]
            if two_phase:
                pending_s = add_s
            else:
                for j in add_s:
                    es[t, j] = True
            held_s |= set(add_s)
        if two_phase:
            # 本 bar 的 pending 只在本 bar 发信号 → 已立即发过；上面的 pending_* 留待下一个 bar t+1 发信号
            pass
    return {k: pd.DataFrame(v, index=idx, columns=cols, dtype=bool)
            for k, v in {"enter_long": el, "enter_short": es, "exit_long": xl, "exit_short": xs}.items()}


def simulate_ft(signals: dict, open_px: pd.DataFrame, close_px: pd.DataFrame | None = None,
                funding_bar: pd.DataFrame | None = None, funding_exact: pd.DataFrame | None = None,
                fee: float = C.FEE, target_gross: float = 0.9, max_slots: int = 6,
                start_equity: float = C.CAPITAL, capital: float = C.CAPITAL,
                min_stake: float = 10.0, gross_series: pd.Series | None = None,
                stoploss_ratio: float = -0.99, ft_pair_order: bool = True,
                high_px: pd.DataFrame | None = None, low_px: pd.DataFrame | None = None) -> dict:
    """事件驱动回测。返回逐笔交易与 EP004 口径日收益。

    ft_pair_order=True 时按 Freqtrade backtest_loop 的「逐交易对：先平后开」顺序撮合
    （跨币种不再统一先平后开，现金约束与 FT 一致）；False 时先统一平仓再统一开仓。
    gross_series 为可选逐 bar 新开仓目标敞口（如 regime 降仓）。
    stoploss_ratio=-0.99 模拟 1x 下的 -99% 止损封顶（空头被逼空时限制单笔最大亏损）。
    high_px/low_px 给出时按 bar 内高低点检查止损（对齐 FT 的 K 线内触发）。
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
    hpx = high_px.reindex(index=dates, columns=cols).to_numpy(dtype="float64") if high_px is not None else None
    lpx = low_px.reindex(index=dates, columns=cols).to_numpy(dtype="float64") if low_px is not None else None
    gser = None if gross_series is None else gross_series.reindex(dates).fillna(target_gross).to_numpy(dtype="float64")

    positions: dict[str, dict] = {}
    cash = float(start_equity)
    trades = []
    realized_day = defaultdict(float)
    gross_traded_day = defaultdict(float)   # 成交名义额（开+平）按日
    equity_log = np.empty(T)
    equity_close_log = np.empty(T)

    def pos_value(p: dict, price: float) -> float:
        if p["side"] == 1:
            return p["stake"] * (price / p["entry_price"])
        return p["stake"] * (2.0 - price / p["entry_price"])

    def open_pos(col: str, side: int, t: int, equity_now: float) -> None:
        nonlocal cash
        price = px[t, order[col]]
        if not np.isfinite(price) or price <= 0:
            return
        gross_now = float(gser[t]) if gser is not None else float(target_gross)
        stake = gross_now * equity_now / max(max_slots, 1)
        stake = min(stake, max(cash, 0.0) * 0.999)
        if stake < min_stake:
            return
        efee = stake * fee
        cash -= stake + efee
        positions[col] = {"side": side, "stake": stake, "entry_price": price,
                          "entry_t": t, "entry_fee": efee, "funding": 0.0}
        gross_traded_day[dates[t].floor("D")] += stake

    def close_pos(col: str, t: int, price: float, reason: str = "signal") -> None:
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
        # 平仓时刻若恰逢资金费时点，补计该时点资金费（对齐 FT force=True 行为）
        f_exit = 0.0
        if fex[t, order[col]] != 0.0:
            f_exit = p["side"] * exit_notional * fex[t, order[col]]
            cash -= f_exit
        total_funding = p["funding"] + f_exit
        profit = pnl_price - p["entry_fee"] - xfee - total_funding
        realized_day[dates[t].floor("D")] += profit
        gross_traded_day[dates[t].floor("D")] += exit_notional
        trades.append({
            "pair": col, "side": "long" if p["side"] == 1 else "short",
            "open_date": dates[p["entry_t"]], "close_date": dates[t],
            "entry_price": p["entry_price"], "exit_price": price,
            "stake": p["stake"], "profit_abs": profit,
            "fees": p["entry_fee"] + xfee, "funding": total_funding,
            "close_reason": reason, "hold_bars": t - p["entry_t"],
        })

    def equity_at(t: int) -> float:
        eq = cash
        for col, p in positions.items():
            eq += pos_value(p, px[t, order[col]])
        return eq

    def _signal_actions(t: int) -> None:
        """在 open[t] 按 t-1 信号执行：ft_pair_order 时逐对先平后开，否则先全平再全开。"""
        if t <= 0:
            return
        if ft_pair_order:
            for col in cols:
                j = order[col]
                if col in positions:
                    side = positions[col]["side"]
                    has_exit = sig["exit_long"][t - 1, j] if side == 1 else sig["exit_short"][t - 1, j]
                    if has_exit:
                        close_pos(col, t, px[t, j], "signal")
                if col not in positions:
                    want = 1 if sig["enter_long"][t - 1, j] else (-1 if sig["enter_short"][t - 1, j] else 0)
                    if want != 0:
                        open_pos(col, want, t, equity_at(t))
        else:
            for col in cols:
                if col not in positions:
                    continue
                j = order[col]
                side = positions[col]["side"]
                has_exit = sig["exit_long"][t - 1, j] if side == 1 else sig["exit_short"][t - 1, j]
                if has_exit:
                    close_pos(col, t, px[t, j], "signal")
            for col in cols:
                if col in positions:
                    continue
                j = order[col]
                want = 1 if sig["enter_long"][t - 1, j] else (-1 if sig["enter_short"][t - 1, j] else 0)
                if want != 0:
                    open_pos(col, want, t, equity_at(t))

    def _check_intrabar_stops(t: int) -> None:
        """bar 内止损（对齐 FT 用 high/low 触发、按止损价成交；跳空按开盘价）。"""
        if hpx is None or lpx is None:
            return
        for col in list(positions.keys()):
            j = order[col]
            p = positions[col]
            o = px[t, j]
            if p["side"] == 1:
                stop_p = p["entry_price"] * (1.0 + stoploss_ratio)
                if lpx[t, j] <= stop_p:
                    fill = min(o, stop_p) if np.isfinite(o) else stop_p
                    close_pos(col, t, fill, "stop_loss")
            else:
                stop_p = p["entry_price"] * (1.0 - stoploss_ratio)
                if hpx[t, j] >= stop_p:
                    fill = max(o, stop_p) if np.isfinite(o) else stop_p
                    close_pos(col, t, fill, "stop_loss")

    for t in range(T):
        # ---- 开盘：按信号平/开仓 ----
        _signal_actions(t)
        # ---- bar 内止损 ----
        _check_intrabar_stops(t)
        # ---- 持仓期间资金费（bar t 起始时刻事件） ----
        for col, p in positions.items():
            f = fbar[t, order[col]]
            if f != 0.0:
                notional = p["stake"] * px[t, order[col]] / p["entry_price"]
                cost = p["side"] * notional * f
                p["funding"] += cost
                cash -= cost
        equity_log[t] = equity_at(t)
        eqc = cash
        for col, p in positions.items():
            eqc += pos_value(p, cpx[t, order[col]])
        equity_close_log[t] = eqc

    # ---- 期末强平（按最后一根收盘价） ----
    last = T - 1
    for col in list(positions.keys()):
        close_pos(col, last, cpx[last, order[col]], "force_close")

    # ---- 日频已实现收益（EP004 口径） ----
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
    eq = pd.Series(equity_log, index=dates)
    eq_close = pd.Series(equity_close_log, index=dates)
    eq_daily = eq_close.groupby(eq_close.index.floor("D")).last()
    trades_df = pd.DataFrame(trades)
    return {"trades": trades_df, "daily": daily, "traded": traded, "equity": eq,
            "equity_close": eq_close, "equity_daily": eq_daily,
            "final_equity": float(equity_at(T - 1) if T else start_equity),
            "n_trades": len(trades_df)}


def _equity_seg(eq_daily: pd.Series, start, end, label: str) -> dict:
    s = eq_daily.loc[(eq_daily.index >= start) & (eq_daily.index < end)]
    if len(s) == 0:
        return {"label": label, "n_days": 0}
    prev = eq_daily.loc[eq_daily.index < start]
    eq0 = float(prev.iloc[-1]) if len(prev) else C.CAPITAL
    curve = pd.concat([pd.Series([eq0], index=[start - pd.Timedelta(days=1)]), s])
    ret = curve.pct_change().dropna()
    dd = curve / curve.cummax() - 1.0
    n = len(s)
    ann_ret = float((s.iloc[-1] / eq0) ** (365.0 / n) - 1.0)
    mean = float(ret.mean()); std = float(ret.std())
    down = ret[ret < 0].std()
    mdd = float(dd.min())
    return {
        "label": label, "n_days": int(n), "start_equity": eq0, "end_equity": float(s.iloc[-1]),
        "ann_return": ann_ret, "sharpe": float(mean / std * np.sqrt(365.0)) if std > 0 else 0.0,
        "sortino": float(mean / down * np.sqrt(365.0)) if down and down > 0 else 0.0,
        "calmar": float(ann_ret / abs(mdd)) if mdd < 0 else 0.0, "max_drawdown": mdd,
        "vol": float(std * np.sqrt(365.0)),
    }


def eval_ft(sim: dict, label: str = "") -> dict:
    """train/valid 指标：EP004 已实现日频 Sharpe 用于 loss；收益/回撤用逐 bar 盯市权益曲线。"""
    daily = sim["daily"]
    tr = _equity_seg(sim["equity_daily"], C.TRAIN_START, C.VALID_START, "train")
    va = _equity_seg(sim["equity_daily"], C.VALID_START, C.VALID_END, "valid")
    tr["ep004_sharpe"] = C.seg_metrics(daily, C.TRAIN_START, C.VALID_START)["sharpe"]
    va["ep004_sharpe"] = C.seg_metrics(daily, C.VALID_START, C.VALID_END)["sharpe"]
    gap = max(0.0, tr["ep004_sharpe"] - va["ep004_sharpe"])
    loss = -(va["ep004_sharpe"] - 0.5 * gap)
    tdf = sim["trades"]
    out = {"label": label, "train": tr, "valid": va, "loss": loss, "n_trades": sim["n_trades"]}
    if len(tdf):
        cd = pd.to_datetime(tdf["close_date"], utc=True)
        tr_t = tdf[cd < C.VALID_START]
        va_t = tdf[cd >= C.VALID_START]
        out["n_train"] = int(len(tr_t))
        out["n_valid"] = int(len(va_t))
        for nm, seg in [("train", tr_t), ("valid", va_t)]:
            w = seg["profit_abs"] > 0
            out[nm]["win_rate"] = float(w.mean()) if len(seg) else 0.0
            gp = seg.loc[seg["profit_abs"] > 0, "profit_abs"].sum()
            gl = -seg.loc[seg["profit_abs"] < 0, "profit_abs"].sum()
            out[nm]["profit_factor"] = float(gp / gl) if gl > 0 else (999.0 if gp > 0 else 0.0)
            out[nm]["n_trades"] = int(len(seg))
            out[nm]["long_n"] = int((seg["side"] == "long").sum())
            out[nm]["short_n"] = int((seg["side"] == "short").sum())
            out[nm]["long_pnl"] = float(seg.loc[seg["side"] == "long", "profit_abs"].sum())
            out[nm]["short_pnl"] = float(seg.loc[seg["side"] == "short", "profit_abs"].sum())
            out[nm]["funding_total"] = float(seg["funding"].sum())
            out[nm]["fees_total"] = float(seg["fees"].sum())
    # 年化换手：区间成交名义额（开+平）/ 区间平均权益 / 年数
    trd = sim["traded"]
    eqd = sim["equity_daily"]
    for nm, s, e in [("train", C.TRAIN_START, C.VALID_START), ("valid", C.VALID_START, C.VALID_END)]:
        m = (trd.index >= s) & (trd.index < e)
        eqseg = eqd.loc[(eqd.index >= s) & (eqd.index < e)]
        avg_eq = float(eqseg.mean()) if len(eqseg) else C.CAPITAL
        yrs = (e - s).days / 365.0
        out[nm]["turnover_per_year"] = float(trd[m].sum() / avg_eq / yrs)
    out["turnover_per_year"] = float(trd.sum() / eqd.mean() / ((C.VALID_END - C.TRAIN_START).days / 365.0))
    return out


def fmt_ft(r: dict) -> str:
    tr, va = r["train"], r["valid"]
    return (f"{r.get('label',''):>28s} | EP004 Sh tr {tr.get('ep004_sharpe',0):5.2f} va {va.get('ep004_sharpe',0):5.2f} loss {r['loss']:5.2f} "
            f"| eqSh tr {tr['sharpe']:5.2f} va {va['sharpe']:5.2f} | AR tr {tr['ann_return']*100:5.1f}% va {va['ann_return']*100:5.1f}% "
            f"| MDD tr {tr['max_drawdown']*100:5.1f}% va {va['max_drawdown']*100:5.1f}% "
            f"| n {r.get('n_train','?')}/{r.get('n_valid','?')} TO tr {tr.get('turnover_per_year',0):.0f} va {va.get('turnover_per_year',0):.0f}")


def run_xs(rank: pd.DataFrame, open_px: pd.DataFrame, close_px: pd.DataFrame,
           n_long: int, n_short: int, interval_minutes: int, two_phase: bool = True,
           target_gross: float = 0.9, fee: float = C.FEE,
           fund_bar: pd.DataFrame | None = None, fund_exact: pd.DataFrame | None = None,
           reb: pd.Series | None = None) -> dict:
    """横截面定期调仓策略的完整模拟入口。"""
    if reb is None:
        reb = rebalance_mask(open_px.index, interval_minutes)
    signals = make_xs_signals(rank, n_long, n_short, reb, two_phase=two_phase)
    sim = simulate_ft(signals, open_px, close_px, fund_bar, fund_exact, fee=fee,
                      target_gross=target_gross, max_slots=n_long + n_short)
    return sim
