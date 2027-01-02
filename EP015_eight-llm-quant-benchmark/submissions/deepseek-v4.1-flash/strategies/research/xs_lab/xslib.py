# -*- coding: utf-8 -*-
"""xs_lab 研究库：20 币横截面因子、组合构造与含 funding 的向量化评估。

口径：
  - 信号只用到 bar t 收盘及之前；weight[t] 在 open[t+1] 成交（common.simulate 默认）；
  - 费用 fee=0.0006 按 |Δweight| 计；funding 按 common.funding_at_bars（8h 事件，归到
    (t-step, t] 的 bar，多头付正、空头收正）；
  - 指标用 common.seg_metrics（日频已实现/盯市 PnL，无交易日补 0，sqrt365 年化）。
所有写文件只落在 strategies/research/xs_lab/。
"""
from __future__ import annotations

import os
import sys
import time
import json
import numpy as np
import pandas as pd

LAB = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(LAB)
if RESEARCH not in sys.path:
    sys.path.insert(0, RESEARCH)

import common as C  # noqa: E402

PER_DAY = {"4h": 6, "1d": 1, "1h": 24, "30m": 48}
_DATE_CACHE: dict = {}
_FUND_CACHE: dict = {}
_OHLCV_CACHE: dict = {}

SUBPERIODS = [
    ("2021", "2021-01-01", "2022-01-01"),
    ("2022", "2022-01-01", "2023-01-01"),
    ("2023", "2023-01-01", "2024-01-01"),
    ("2024H1", "2024-01-01", "2024-07-01"),
    ("2024H2", "2024-07-01", "2025-01-01"),
    ("2025H1", "2025-01-01", "2025-06-30"),
]


def ohlcv(tf: str = "4h") -> dict:
    if tf not in _OHLCV_CACHE:
        _OHLCV_CACHE[tf] = C.load_ohlcv(tf)
    return _OHLCV_CACHE[tf]


def funding(tf: str = "4h") -> pd.DataFrame:
    """funding_at_bars 的缓存（parquet 落在 xs_lab/.cache）。"""
    if tf in _FUND_CACHE:
        return _FUND_CACHE[tf]
    cdir = os.path.join(LAB, ".cache")
    os.makedirs(cdir, exist_ok=True)
    path = os.path.join(cdir, f"funding_{tf}.parquet")
    if os.path.exists(path):
        f = pd.read_parquet(path)
        f.index = pd.to_datetime(f.index, utc=True)
    else:
        f = C.funding_at_bars(tf)
        f.to_parquet(path)
    _FUND_CACHE[tf] = f
    return f


def dates(tf: str) -> pd.DatetimeIndex:
    return ohlcv(tf)["open"].index


def funding_exact(tf: str = "4h") -> pd.DataFrame:
    """恰好发生在 bar 时刻的资金费事件（engine.py 平仓边界用）。"""
    cdir = os.path.join(LAB, ".cache")
    os.makedirs(cdir, exist_ok=True)
    path = os.path.join(cdir, f"funding_exact_{tf}.parquet")
    if os.path.exists(path):
        f = pd.read_parquet(path)
        f.index = pd.to_datetime(f.index, utc=True)
    else:
        fr = C.load_funding()
        f = fr.reindex(dates(tf)).fillna(0.0)
        f.to_parquet(path)
    return f


# ----------------------------------------------------------------------------
# 信号/因子构造（均严格因果：只用 t 及之前收盘）
# ----------------------------------------------------------------------------
def score_mom(tf: str, Ldays: float, skipdays: float = 0.0) -> pd.DataFrame:
    close = ohlcv(tf)["close"]
    per = PER_DAY[tf]
    L = max(1, int(round(Ldays * per)))
    s = max(0, int(round(skipdays * per)))
    return close.shift(s) / close.shift(s + L) - 1.0


def score_mom_vol(tf: str, Ldays: float, skipdays: float = 0.0,
                  vol_days: float = 20.0, vol_mode: str = "std") -> pd.DataFrame:
    """风险调整动量：mom / rolling vol（vol_days 日内收益标准差，含 t）。"""
    per = PER_DAY[tf]
    close = ohlcv(tf)["close"]
    r = close.pct_change()
    vd = max(2, int(round(vol_days * per)))
    if vol_mode == "std":
        v = r.rolling(vd, min_periods=max(2, vd // 2)).std()
    elif vol_mode == "mad":
        v = r.rolling(vd, min_periods=max(2, vd // 2)).apply(
            lambda x: np.mean(np.abs(x - np.mean(x))), raw=True)
    elif vol_mode == "down":
        v = r.clip(upper=0).rolling(vd, min_periods=max(2, vd // 2)).std()
    else:
        raise ValueError(vol_mode)
    return score_mom(tf, Ldays, skipdays) / v.replace(0.0, np.nan)


def score_vol(tf: str, win_days: float = 30.0) -> pd.DataFrame:
    """滚动波动率水平（高=高波动）。"""
    close = ohlcv(tf)["close"]
    vd = max(2, int(round(win_days * PER_DAY[tf])))
    return close.pct_change().rolling(vd, min_periods=max(2, vd // 2)).std()


def score_atr(tf: str, win_days: float = 14.0) -> pd.DataFrame:
    """ATR%：真实波幅均值 / close。"""
    o = ohlcv(tf)
    per = PER_DAY[tf]
    w = max(2, int(round(win_days * per)))
    prev = o["close"].shift(1)
    tr = pd.concat([(o["high"] - o["low"]).abs(),
                    (o["high"] - prev).abs(),
                    (o["low"] - prev).abs()]).groupby(level=0).max()
    tr = tr.reindex(o["close"].index)
    return tr.rolling(w, min_periods=max(2, w // 2)).mean() / o["close"]


def score_mom_atr(tf: str, Ldays: float, skipdays: float = 0.0,
                  atr_days: float = 14.0) -> pd.DataFrame:
    """ATR 风险调整动量：mom / ATR%。"""
    return score_mom(tf, Ldays, skipdays) / score_atr(tf, atr_days).replace(0.0, np.nan)


def score_beta(tf: str, win_days: float = 60.0, market: str = "mean") -> pd.DataFrame:
    """滚动 beta：对 BTC（market='BTC'）或等权市场（market='mean'）的日/bar 收益回归。"""
    close = ohlcv(tf)["close"]
    r = close.pct_change()
    rm = r["BTC"] if market == "BTC" else r.mean(axis=1)
    vd = max(5, int(round(win_days * PER_DAY[tf])))
    cov = r.rolling(vd, min_periods=vd // 2).cov(rm)
    var = rm.rolling(vd, min_periods=vd // 2).var()
    return cov.div(var.replace(0.0, np.nan), axis=0)


def score_residual_mom(tf: str, Ldays: float = 20.0, beta_days: float = 60.0,
                       skipdays: float = 0.0, market: str = "BTC",
                       vol_adj: bool = False) -> pd.DataFrame:
    """残差动量：对 BTC/市场收益滚动 beta，再累加 lookback 内的残差收益。"""
    close = ohlcv(tf)["close"]
    per = PER_DAY[tf]
    r = close.pct_change()
    rm = r["BTC"] if market == "BTC" else r.mean(axis=1)
    beta = score_beta(tf, beta_days, market=market).shift(1)  # 用 t-1 已知 beta
    resid = r.sub(beta.mul(rm, axis=0))
    L = max(1, int(round(Ldays * per)))
    s = max(0, int(round(skipdays * per)))
    out = resid.shift(s).rolling(L, min_periods=max(2, int(L * 0.7))).sum()
    if vol_adj:
        v = resid.rolling(L, min_periods=max(2, int(L * 0.5))).std()
        out = out / v.replace(0.0, np.nan)
    return out


def score_range_pos(tf: str, win_days: float = 20.0) -> pd.DataFrame:
    """近期高低点位置：(close - rolling low)/(rolling high - rolling low)，高=靠近高点。"""
    o = ohlcv(tf)
    per = PER_DAY[tf]
    w = max(2, int(round(win_days * per)))
    lo = o["low"].rolling(w, min_periods=w // 2).min()
    hi = o["high"].rolling(w, min_periods=w // 2).max()
    return (o["close"] - lo) / (hi - lo).replace(0.0, np.nan)


def score_volume(tf: str, short_days: float = 5.0, long_days: float = 30.0) -> pd.DataFrame:
    """成交量变化：log(近期均量/长期均量)。"""
    vol = ohlcv(tf)["volume"]
    per = PER_DAY[tf]
    s = max(1, int(round(short_days * per)))
    l = max(2, int(round(long_days * per)))
    a = vol.rolling(s, min_periods=max(1, s // 2)).mean()
    b = vol.rolling(l, min_periods=max(2, l // 2)).mean()
    return np.log(a / b.replace(0.0, np.nan))


def score_dollar_volume(tf: str, win_days: float = 20.0) -> pd.DataFrame:
    close = ohlcv(tf)["close"]
    vol = ohlcv(tf)["volume"]
    return (close * vol).rolling(max(2, int(round(win_days * PER_DAY[tf])))).mean()


def score_amihud(tf: str, win_days: float = 20.0) -> pd.DataFrame:
    o = ohlcv(tf)
    r = o["close"].pct_change().abs()
    dv = (o["close"] * o["volume"]).replace(0.0, np.nan)
    ill = (r / dv)
    return ill.rolling(max(2, int(round(win_days * PER_DAY[tf]))), min_periods=5).mean()


def score_skew(tf: str, win_days: float = 20.0) -> pd.DataFrame:
    close = ohlcv(tf)["close"]
    vd = max(5, int(round(win_days * PER_DAY[tf])))
    return close.pct_change().rolling(vd, min_periods=vd // 2).skew()


def score_maxret(tf: str, win_days: float = 20.0) -> pd.DataFrame:
    close = ohlcv(tf)["close"]
    vd = max(5, int(round(win_days * PER_DAY[tf])))
    return close.pct_change().rolling(vd, min_periods=vd // 2).max()


def score_funding(tf: str, win_days: float = 7.0, mode: str = "z") -> pd.DataFrame:
    """资金费率因子：过去 win_days 的累计 funding。默认取负 → 高 funding 币给低分（做空收息）。
    注意：funding 数据在 bar t 的 funding_at_bars 已包含 (t-step,t] 事件，可直接用；
    为了防未来，评分用 t 及之前已发生的累计值（shift 0，事件在 t 时刻已知）。"""
    f = funding(tf)
    per = PER_DAY[tf]
    w = max(1, int(round(win_days * per)))
    cum = f.rolling(w, min_periods=max(1, w // 2)).sum()
    if mode == "z":
        # 横截面 z（仅同一行内标准化，因果）
        z = cum.sub(cum.mean(axis=1), axis=0).div(cum.std(axis=1).replace(0.0, np.nan), axis=0)
        return -z
    return -cum


def cs_rank(score: pd.DataFrame) -> pd.DataFrame:
    return score.rank(axis=1, pct=True)


def cs_z(score: pd.DataFrame, clip: float = 3.0) -> pd.DataFrame:
    """逐行横截面 z-score（只用同一时点横截面，因果），clip 防极值。"""
    z = score.sub(score.mean(axis=1), axis=0).div(score.std(axis=1).replace(0.0, np.nan), axis=0)
    return z.clip(-clip, clip)


def cs_rank_centered(score: pd.DataFrame) -> pd.DataFrame:
    """百分位排名中心化到 [-0.5, 0.5]。"""
    return score.rank(axis=1, pct=True) - 0.5


# ----------------------------------------------------------------------------
# 组合权重
# ----------------------------------------------------------------------------
def target_weights(rank: pd.DataFrame, n_long: int, n_short: int, gross: float = 1.0,
                   long_share: float = 0.5, weighting: str = "equal",
                   score: pd.DataFrame | None = None,
                   max_weight_mult: float = 3.0) -> pd.DataFrame:
    """在 rank 上选 top n_long / bottom n_short 并赋目标权重（每行内）。

    weighting:
      equal      —— 每侧等权；
      rank       —— 侧内按排名线性递增（越极端权重越大，均值=等权）；
      signal     —— 侧内按 |score|（需传入 score，已对齐）归一化，单币上限 max_weight_mult×等权；
      vol        —— 需传 score=波动率（越低权重越大，1/vol 归一化），单币上限 max_weight_mult×等权。
    返回 index=rank.index 的目标权重（未做调仓频率处理）。
    """
    n = rank.shape[1]
    w = pd.DataFrame(0.0, index=rank.index, columns=rank.columns)
    thr_l = 1.0 - n_long / n
    thr_s = n_short / n
    sel_l = rank > (thr_l + 1e-12)
    sel_s = rank <= (thr_s + 1e-12)
    lg, sg = gross * long_share, gross * (1.0 - long_share)
    if weighting == "equal":
        wl = pd.DataFrame(lg / n_long, index=rank.index, columns=rank.columns).where(sel_l, 0.0)
        ws = pd.DataFrame(-sg / n_short, index=rank.index, columns=rank.columns).where(sel_s, 0.0)
        return wl + ws
    if weighting == "rank":
        # 在选中的 top n_long 中，按 (rank - thr_l)/(1-thr_l) 归一化 (0,1]
        # 对 20 币等权离散排名：最低入选者→1，最高→n，均值 (n+1)/2
        rel_l = (rank - thr_l) / (1.0 - thr_l)
        rel_s = (thr_s - rank) / max(thr_s, 1e-9)
        sum_l = rel_l.where(sel_l).sum(axis=1).replace(0.0, np.nan)
        sum_s = rel_s.where(sel_s).sum(axis=1).replace(0.0, np.nan)
        wl = rel_l.where(sel_l, 0.0).div(sum_l, axis=0) * lg
        ws = -rel_s.where(sel_s, 0.0).div(sum_s, axis=0) * sg
        return wl.add(ws, fill_value=0.0)
    if weighting in ("signal", "vol"):
        if score is None:
            raise ValueError("signal/vol weighting needs score")
        if weighting == "vol":
            mag = (1.0 / score.replace(0.0, np.nan)).clip(upper=1e9)
        else:
            mag = score.abs()
        # 侧内归一化；单币权重上限 max_weight_mult × 等权（迭代封顶再归一）
        wl = mag.where(sel_l)
        ws = mag.where(sel_s)
        wl = wl.div(wl.sum(axis=1).replace(0.0, np.nan), axis=0)
        ws = ws.div(ws.sum(axis=1).replace(0.0, np.nan), axis=0)
        cap_l = max_weight_mult / n_long
        cap_s = max_weight_mult / n_short
        for _ in range(5):
            wl = wl.clip(upper=cap_l)
            wl = wl.div(wl.sum(axis=1).replace(0.0, np.nan), axis=0)
            ws = ws.clip(upper=cap_s)
            ws = ws.div(ws.sum(axis=1).replace(0.0, np.nan), axis=0)
        wl = wl.fillna(0.0) * lg
        ws = ws.fillna(0.0) * sg
        return wl.add(-ws, fill_value=0.0)
    raise ValueError(weighting)


def schedule_mask(index: pd.DatetimeIndex, tf: str, every_days: int = 1,
                  phase: int | None = None, anchor: str = "2021-01-01") -> pd.Series:
    """定期调仓的“信号 bar”掩码。信号 bar 收盘决策，下一 bar 开盘执行。

    - 4h：取每天最后一根（20:00 UTC，收盘=次日00:00），下一 bar=次日00:00 开盘；
      every_days=7 时默认 phase=2 → 周日 20:00 信号，周一 00:00 执行。
    - 1d：bar 日期 d 的收盘=次日 00:00，信号 bar 为 d；默认 phase=2（周日）→ 周一开盘执行。
    - 1h：取 23:00 bar；phase 默认 2。
    every_days=1 时每天调仓（4h 即每日 00:00 UTC 调仓；不是每 4h）。
    """
    a = pd.Timestamp(anchor, tz="UTC")
    dd = index.floor("D")
    off = ((dd - a).days).to_numpy()
    if phase is None:
        phase = 2 if every_days >= 7 else 0
    day_hit = (off % int(every_days)) == int(phase)
    if tf == "4h":
        hit = day_hit & (index.hour == 20) & (index.minute == 0)
    elif tf == "1h":
        hit = day_hit & (index.hour == 23)
    elif tf == "1d":
        hit = day_hit
    else:
        raise ValueError(tf)
    return pd.Series(hit, index=index)


def apply_schedule(tgt: pd.DataFrame, mask: pd.Series) -> pd.DataFrame:
    """只保留调仓信号 bar 上的目标权重，其余 bar 用前值填充（持有到下次调仓）。"""
    m = mask.reindex(tgt.index).fillna(False).astype(bool)
    cond = np.repeat(m.to_numpy()[:, None], tgt.shape[1], axis=1)
    out = tgt.where(cond, np.nan)
    out = out.ffill().fillna(0.0)
    return out


def apply_schedule_staggered(tgt: pd.DataFrame, tf: str, every_days: int,
                             phases: list[int] | None = None) -> pd.DataFrame:
    """把资金均分成 every_days 个 sleeve，每个交易日在不同 phase 上滚动调仓。

    等价于对 phase=0..k-1 的单 phase 目标权重取平均；消除“调仓日是星期几/哪一周”的相位彩票，
    同时平均换手与单 phase 相同（每个 sleeve 仍每 k 日全换一次）。
    """
    k = int(every_days)
    if phases is None:
        phases = list(range(k))
    acc = None
    for p in phases:
        w = apply_schedule(tgt, schedule_mask(tgt.index, tf, k, phase=p % k))
        acc = w if acc is None else acc + w
    return acc / len(phases)


def stateful_weights(score: pd.DataFrame, tf: str, n_long: int, n_short: int,
                     every_days: int = 1, phase: int | None = None,
                     buffer: float = 0.0, min_hold_days: float = 0.0,
                     gross: float = 1.0, long_share: float = 0.5,
                     weighting: str = "equal", weight_score: pd.DataFrame | None = None,
                     max_weight_mult: float = 3.0,
                     exit_mode: str = "replace") -> pd.DataFrame:
    """带 exit_buffer / min_hold 的状态化调仓（在调仓信号 bar 上更新目标持仓）。

    规则（每个调仓信号 bar i，用 i 收盘可知的 rank）：
      - 已有 long 保留条件：rank >= long_thr - buffer 或 持有天数 < min_hold_days；
      - 已有 short 保留条件：rank <= short_thr + buffer 或 持有天数 < min_hold_days；
      - 空槽从当前排名最优（多）/最差（空）且未被占用的币中补齐到 n_long / n_short；
      - 补仓候选排除仍持有的反向仓位；数量不足时按实际数量等比例分配该侧总敞口
        （与组合总敞口一致；normalize=True）。
    返回所有 bar 的权重（持有到下次调仓）。
    """
    n = score.shape[1]
    cols = list(score.columns)
    rank_all = score.rank(axis=1, pct=True)
    mask = schedule_mask(score.index, tf, every_days, phase)
    reb_idx = np.where(mask.to_numpy())[0]
    per = PER_DAY[tf]
    long_thr = 1.0 - n_long / n
    short_thr = n_short / n
    mh_bars = max(0, int(round(min_hold_days * per)))

    out = np.full((len(score), n), np.nan, dtype=float)
    cur_long: dict[str, int] = {}
    cur_short: dict[str, int] = {}
    prev_row = np.zeros(n, dtype=float)
    for i in reb_idx:
        r = rank_all.iloc[i].to_numpy()
        # 1) keep sets
        keep_l = []
        for c, t0 in cur_long.items():
            j = cols.index(c)
            age = i - t0
            if (r[j] >= long_thr - buffer - 1e-12) or (age < mh_bars):
                keep_l.append(c)
        keep_s = []
        for c, t0 in cur_short.items():
            j = cols.index(c)
            age = i - t0
            if (r[j] <= short_thr + buffer + 1e-12) or (age < mh_bars):
                keep_s.append(c)
        # 2) fill slots
        order_l = np.argsort(-r, kind="stable")
        order_s = np.argsort(r, kind="stable")
        new_l = list(keep_l)
        forbidden_l = set(keep_s) | set(cur_short.keys())
        for j in order_l:
            if len(new_l) >= n_long:
                break
            c = cols[j]
            if c in new_l or c in forbidden_l:
                continue
            new_l.append(c)
        new_s = list(keep_s)
        forbidden_s = set(new_l) | set(cur_long.keys())
        for j in order_s:
            if len(new_s) >= n_short:
                break
            c = cols[j]
            if c in new_s or c in forbidden_s:
                continue
            new_s.append(c)
        # 3) assign weights
        row = np.zeros(n)
        if len(new_l) > 0:
            lg = gross * long_share
            if weighting == "equal" or weight_score is None:
                wl = np.full(len(new_l), lg / len(new_l))
            else:
                ws_vals = weight_score.iloc[i][new_l].to_numpy(dtype=float)
                if weighting == "vol":
                    mag = 1.0 / np.where(ws_vals > 0, ws_vals, np.nan)
                else:
                    mag = np.abs(ws_vals)
                mag = np.nan_to_num(mag, nan=0.0)
                if mag.sum() <= 0:
                    wl = np.full(len(new_l), lg / len(new_l))
                else:
                    wl = lg * mag / mag.sum()
                    cap = max_weight_mult * lg / len(new_l)
                    # 迭代封顶后归一
                    for _ in range(3):
                        wl = np.minimum(wl, cap)
                        wl = wl / wl.sum() * lg
            for c, wt in zip(new_l, wl):
                row[cols.index(c)] = wt
        if len(new_s) > 0:
            sg = gross * (1.0 - long_share)
            if weighting == "equal" or weight_score is None:
                wsv = np.full(len(new_s), -sg / len(new_s))
            else:
                ws_vals = weight_score.iloc[i][new_s].to_numpy(dtype=float)
                if weighting == "vol":
                    mag = 1.0 / np.where(ws_vals > 0, ws_vals, np.nan)
                else:
                    mag = np.abs(ws_vals)
                mag = np.nan_to_num(mag, nan=0.0)
                if mag.sum() <= 0:
                    wsv = np.full(len(new_s), -sg / len(new_s))
                else:
                    mag = mag / mag.sum()
                    cap = max_weight_mult * sg / len(new_s)
                    for _ in range(3):
                        mag = np.minimum(mag, cap)
                        mag = mag / mag.sum()
                    wsv = -sg * mag
            for c, wt in zip(new_s, wsv):
                row[cols.index(c)] = wt
        out[i] = row
        # update state
        new_long = {}
        for c in new_l:
            new_long[c] = cur_long[c] if c in cur_long else i
        new_short = {}
        for c in new_s:
            new_short[c] = cur_short[c] if c in cur_short else i
        cur_long, cur_short = new_long, new_short
        prev_row = row
    # forward fill between rebalance bars（调仓 bar 上的目标 0 也要保留为 0，不能当缺失）
    out_df = pd.DataFrame(out, index=score.index, columns=cols)
    return out_df.ffill().fillna(0.0)


# ----------------------------------------------------------------------------
# 模拟与评估
# ----------------------------------------------------------------------------
def _simulate_components(weights: pd.DataFrame, open_px: pd.DataFrame, fee: float = C.FEE,
                         funding: pd.DataFrame | None = None, entry_lag: int = 1) -> dict:
    w = weights.reindex(index=open_px.index, columns=open_px.columns).fillna(0.0)
    px = open_px.copy()
    held = w.shift(entry_lag).fillna(0.0)
    ret = px.pct_change().shift(-1)
    ret = ret.where(px.notna().shift(-1) & px.notna())
    gross_each = held * ret
    gross_pnl = gross_each.sum(axis=1, min_count=1).fillna(0.0)
    delta = held.diff().fillna(held.iloc[0] if len(held) else 0.0)
    cost_each = delta.abs() * fee
    cost = cost_each.sum(axis=1)
    fcost_each = pd.DataFrame(0.0, index=held.index, columns=held.columns)
    fcost = pd.Series(0.0, index=held.index)
    if funding is not None:
        f = funding.reindex(index=held.index, columns=held.columns).fillna(0.0)
        fcost_each = held * f
        fcost = fcost_each.sum(axis=1)
    net = gross_pnl - cost - fcost
    day = net.groupby(net.index.floor("D")).sum()
    idx = pd.date_range(net.index.min().floor("D"), net.index.max().floor("D"), freq="D", tz="UTC")
    daily = day.reindex(idx, fill_value=0.0)
    out = {
        "bar_pnl": net, "daily": daily, "held": held, "gross_each": gross_each,
        "cost": cost, "cost_each": cost_each, "fcost": fcost, "fcost_each": fcost_each,
        "turnover": delta.abs().sum(axis=1), "delta": delta,
    }
    for name, series in [("gross", gross_pnl), ("cost", cost), ("fcost", fcost),
                         ("net", net), ("net_nofee", gross_pnl - fcost),
                         ("net_nofund", gross_pnl - cost), ("grossonly", gross_pnl)]:
        d = series.groupby(series.index.floor("D")).sum().reindex(idx, fill_value=0.0)
        out[f"daily_{name}"] = d
    leg_long_daily = (gross_each.where(held > 0, 0.0)).sum(axis=1) - cost_each.where(held > 0, 0.0).sum(axis=1) - fcost_each.where(held > 0, 0.0).sum(axis=1)
    leg_short_daily = (gross_each.where(held < 0, 0.0)).sum(axis=1) - cost_each.where(held < 0, 0.0).sum(axis=1) - fcost_each.where(held < 0, 0.0).sum(axis=1)
    out["daily_long"] = leg_long_daily.groupby(leg_long_daily.index.floor("D")).sum().reindex(idx, fill_value=0.0)
    out["daily_short"] = leg_short_daily.groupby(leg_short_daily.index.floor("D")).sum().reindex(idx, fill_value=0.0)
    return out


def simulate_weights(weights: pd.DataFrame, tf: str = "4h", fee: float = C.FEE,
                     funding_on: bool = True, entry_lag: int = 1) -> dict:
    o = ohlcv(tf)
    f = funding(tf) if funding_on else None
    return _simulate_components(weights, o["open"], fee=fee, funding=f, entry_lag=entry_lag)


def _sharpe(s: pd.Series):
    if len(s) < 30 or s.std() == 0 or not np.isfinite(s.std()):
        return 0.0
    return float(s.mean() / s.std() * np.sqrt(365.0))


def _ret_ann(s: pd.Series):
    if len(s) == 0:
        return 0.0
    eq = (1.0 + s).cumprod()
    return float(max(eq.iloc[-1], 1e-12) ** (365.0 / len(s)) - 1.0)


def summarize(sim: dict, weights: pd.DataFrame | None = None) -> dict:
    """train/valid 指标（common.seg_metrics 口径）+ 分年度 + 费用/funding 分解 + 多空腿。"""
    daily = sim["daily"]
    tr = C.seg_metrics(daily, C.TRAIN_START, C.VALID_START, "train")
    va = C.seg_metrics(daily, C.VALID_START, C.VALID_END, "valid")
    gap = max(0.0, tr["sharpe"] - va["sharpe"])
    loss = -(va["sharpe"] - 0.5 * gap)
    out = {"train": tr, "valid": va, "loss": loss}
    # 年化换手（common 口径：日均 Σ|Δw| ×365，全样本 train+valid）
    yr = (daily.index >= C.TRAIN_START) & (daily.index < C.VALID_END)
    turn_daily = sim["turnover"].groupby(sim["turnover"].index.floor("D")).sum().reindex(daily.index, fill_value=0.0)
    out["turnover_per_year"] = float(turn_daily[yr].mean() * 365.0) if yr.any() else 0.0
    # 全期年化费用、funding、gross
    n_years = float(yr.sum()) / 365.0
    for k in ["cost", "fcost"]:
        d = sim[f"daily_{k}"]
        out[f"{k}_per_year"] = float(d[yr].sum() / n_years) if n_years > 0 else 0.0
    out["gross_per_year"] = float(sim["daily_grossonly"][yr].sum() / n_years) if n_years > 0 else 0.0
    # 分年度 Sharpe / 收益 / MDD
    for name, a, b in SUBPERIODS:
        s = daily.loc[(daily.index >= pd.Timestamp(a, tz="UTC")) & (daily.index < pd.Timestamp(b, tz="UTC"))]
        m = C.seg_metrics(daily, pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"), name)
        out[f"sh_{name}"] = m.get("sharpe", 0.0)
        out[f"ar_{name}"] = m.get("ann_return", 0.0)
        out[f"mdd_{name}"] = m.get("max_drawdown", 0.0)
    # 费用前后 & funding 前后
    for key, series in [("sh_gross_fee0_fund0", "daily_grossonly"),
                        ("sh_nofee_withfund", "daily_net_nofee"),
                        ("sh_nofund_withfee", "daily_net_nofund")]:
        d = sim[series]
        for seg, a, b in [("train", C.TRAIN_START, C.VALID_START), ("valid", C.VALID_START, C.VALID_END)]:
            s = d.loc[(d.index >= a) & (d.index < b)]
            out[f"{key}_{seg}"] = _sharpe(s)
    # 多空腿
    for leg, key in [("long", "daily_long"), ("short", "daily_short")]:
        d = sim[key]
        for seg, a, b in [("train", C.TRAIN_START, C.VALID_START), ("valid", C.VALID_START, C.VALID_END)]:
            s = d.loc[(d.index >= a) & (d.index < b)]
            out[f"{leg}_sh_{seg}"] = _sharpe(s)
            out[f"{leg}_contrib_{seg}"] = float(s.sum() * 365.0 / len(s)) if len(s) else 0.0
        for pname, a, b in SUBPERIODS:
            s = d.loc[(d.index >= pd.Timestamp(a, tz="UTC")) & (d.index < pd.Timestamp(b, tz="UTC"))]
            out[f"{leg}_sh_{pname}"] = _sharpe(s)
    # 敞口
    held = sim["held"]
    gross = held.abs().sum(axis=1)
    yr_bar = (held.index >= C.TRAIN_START) & (held.index < C.VALID_END)
    out["avg_gross"] = float(gross[yr_bar].mean()) if yr_bar.any() else 0.0
    out["avg_net"] = float(held.sum(axis=1)[yr_bar].mean()) if yr_bar.any() else 0.0
    return out


def evaluate(weights: pd.DataFrame, tf: str = "4h", fee: float = C.FEE,
             funding_on: bool = True, entry_lag: int = 1, want_sim: bool = False):
    sim = simulate_weights(weights, tf, fee=fee, funding_on=funding_on, entry_lag=entry_lag)
    res = summarize(sim)
    if want_sim:
        res["_sim"] = sim
    return res


def verify_common(weights: pd.DataFrame, tf: str = "4h", fee: float = C.FEE,
                  funding_on: bool = True) -> bool:
    """校验自研模拟与 common.evaluate 完全一致（数值误差 < 1e-10）。"""
    r1 = evaluate(weights, tf, fee=fee, funding_on=funding_on)
    o = ohlcv(tf)
    r2 = C.evaluate(weights, o["open"], fee=fee, funding=funding(tf) if funding_on else None)
    ok = True
    for seg in ["train", "valid"]:
        for k in ["sharpe", "ann_return", "max_drawdown"]:
            if abs(r1[seg][k] - r2[seg][k]) > 1e-9:
                ok = False
    if abs(r1["loss"] - r2["loss"]) > 1e-9:
        ok = False
    if abs(r1["turnover_per_year"] - r2["turnover_per_year"]) > 1e-6:
        ok = False
    return ok


def flatten(res: dict, name: str = "", params: dict | None = None) -> dict:
    """把 evaluate 的结果压平成一行，便于 CSV 记录。"""
    row = {"name": name}
    if params:
        row.update(params)
    row.update({
        "loss": res["loss"],
        "tr_sh": res["train"]["sharpe"], "tr_ar": res["train"]["ann_return"], "tr_mdd": res["train"]["max_drawdown"],
        "va_sh": res["valid"]["sharpe"], "va_ar": res["valid"]["ann_return"], "va_mdd": res["valid"]["max_drawdown"],
        "to": res["turnover_per_year"], "fee_yr": res["cost_per_year"], "fund_yr": res["fcost_per_year"],
        "gross_yr": res["gross_per_year"],
        "sh_gross0_fund0_tr": res["sh_gross_fee0_fund0_train"], "sh_gross0_fund0_va": res["sh_gross_fee0_fund0_valid"],
        "sh_nofee_fund_tr": res["sh_nofee_withfund_train"], "sh_nofee_fund_va": res["sh_nofee_withfund_valid"],
        "sh_nofund_tr": res["sh_nofund_withfee_train"], "sh_nofund_va": res["sh_nofund_withfee_valid"],
        "avg_gross": res["avg_gross"], "avg_net": res["avg_net"],
    })
    for name2, _, _ in SUBPERIODS:
        row[f"sh_{name2}"] = res[f"sh_{name2}"]
        row[f"ar_{name2}"] = res[f"ar_{name2}"]
    row.update({
        "L_sh_tr": res["long_sh_train"], "L_sh_va": res["long_sh_valid"],
        "S_sh_tr": res["short_sh_train"], "S_sh_va": res["short_sh_valid"],
        "L_contrib_va": res["long_contrib_valid"], "S_contrib_va": res["short_contrib_valid"],
    })
    for pname, _, _ in SUBPERIODS:
        row[f"L_sh_{pname}"] = res[f"long_sh_{pname}"]
        row[f"S_sh_{pname}"] = res[f"short_sh_{pname}"]
    return row
