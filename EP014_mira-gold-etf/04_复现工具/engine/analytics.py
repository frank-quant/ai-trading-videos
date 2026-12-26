"""Post-backtest statistics, group comparison, overlap baseline, and clustering engine."""
from __future__ import annotations

import csv
import json
import math
import statistics
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

from engine.config import (
    BENCHMARK_GROUP,
    BUCKET_SPECS,
    CATEGORY_BENCHMARK,
    CLUSTER_CORR_THRESHOLD,
    SEG1_END_DATE,
    SEG2_START_DATE,
    STRATEGY_ORDER,
    STRATEGY_SPEC_MAP,
)
from engine.runner import GroupStatus


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            clean_row = {}
            for k in fieldnames:
                v = row.get(k, "")
                if v is None:
                    clean_row[k] = ""
                elif isinstance(v, bool):
                    clean_row[k] = "true" if v else "false"
                else:
                    clean_row[k] = v
            writer.writerow(clean_row)


def _fmt(val: float | None, digits: int = 4) -> str | float:
    if val is None or (isinstance(val, float) and not math.isfinite(val)):
        return ""
    return round(val, digits)


def compute_gold_price_drawdown(
    prices_csv: Path, first_date: str, last_date: str
) -> dict[str, Any]:
    """Compute close-based max drawdown % of the underlying gold ETF over [first_date, last_date]."""
    price_rows = _read_csv(prices_csv)
    series = [
        (r["date"], float(r["close"]))
        for r in price_rows
        if first_date <= r["date"] <= last_date
    ]
    if not series:
        raise ValueError(
            f"No price bars in {prices_csv} between {first_date} and {last_date}"
        )

    peak_px = series[0][1]
    peak_dt = series[0][0]
    best_dd = 0.0
    best_peak_dt = peak_dt
    best_trough_dt = peak_dt
    best_peak_px = peak_px
    best_trough_px = peak_px

    for dt, px in series:
        if px > peak_px:
            peak_px = px
            peak_dt = dt
        dd = (peak_px - px) / peak_px * 100.0 if peak_px > 0 else 0.0
        if dd > best_dd:
            best_dd = dd
            best_peak_dt = peak_dt
            best_trough_dt = dt
            best_peak_px = peak_px
            best_trough_px = px

    start_px = series[0][1]
    end_px = series[-1][1]
    total_price_ret_pct = (end_px / start_px - 1.0) * 100.0 if start_px > 0 else 0.0

    # Segment mark-to-market price returns for reference
    seg1_series = [x for x in series if x[0] <= SEG1_END_DATE]
    seg2_series = [x for x in series if x[0] >= SEG2_START_DATE]
    seg1_ret = (
        (seg1_series[-1][1] / seg1_series[0][1] - 1.0) * 100.0
        if len(seg1_series) >= 1 and seg1_series[0][1] > 0
        else None
    )
    if seg1_series and seg2_series and seg1_series[-1][1] > 0:
        seg2_ret = (seg2_series[-1][1] / seg1_series[-1][1] - 1.0) * 100.0
    elif len(seg2_series) >= 1 and seg2_series[0][1] > 0:
        seg2_ret = (seg2_series[-1][1] / seg2_series[0][1] - 1.0) * 100.0
    else:
        seg2_ret = None

    return {
        "first_date": series[0][0],
        "last_date": series[-1][0],
        "bars": len(series),
        "start_close": round(start_px, 6),
        "end_close": round(end_px, 6),
        "total_price_return_pct": round(total_price_ret_pct, 4),
        "max_drawdown_pct": round(best_dd, 4),
        "peak_date": best_peak_dt,
        "peak_close": round(best_peak_px, 6),
        "trough_date": best_trough_dt,
        "trough_close": round(best_trough_px, 6),
        "seg1_price_return_pct": round(seg1_ret, 4) if seg1_ret is not None else None,
        "seg2_price_return_pct": round(seg2_ret, 4) if seg2_ret is not None else None,
    }


def write_status_csv(out_dir: Path, statuses: list[GroupStatus]) -> Path:
    fieldnames = [
        "group",
        "category",
        "mode",
        "delivered",
        "selected_version",
        "audit_version",
        "audit_status",
        "included_in_backtest",
        "signals_path",
        "signals_sha256",
        "reason",
    ]
    rows = [
        {
            "group": s.group,
            "category": s.category,
            "mode": s.mode,
            "delivered": s.delivered,
            "selected_version": s.selected_version,
            "audit_version": s.audit_version,
            "audit_status": s.audit_status,
            "included_in_backtest": s.included_in_backtest,
            "signals_path": s.signals_path,
            "signals_sha256": s.signals_sha256,
            "reason": s.reason,
        }
        for s in statuses
    ]
    path = out_dir / "status.csv"
    _write_csv(path, fieldnames, rows)
    return path


def _summarize_trades(trades: list[dict[str, float | str]]) -> dict[str, Any]:
    count = len(trades)
    if count == 0:
        return {
            "trades": 0,
            "net_cny": 0.0,
            "avg_ret_pct": None,
            "median_ret_pct": None,
            "win_rate_pct": None,
        }
    rets = [float(t["ret_pct"]) for t in trades]
    net_sum = sum(float(t["net_cny"]) for t in trades)
    wins = sum(1 for t in trades if float(t["net_cny"]) > 0.0)
    return {
        "trades": count,
        "net_cny": net_sum,
        "avg_ret_pct": sum(rets) / count,
        "median_ret_pct": statistics.median(rets),
        "win_rate_pct": wins / count * 100.0,
    }


def _safe_mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _safe_median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def compute_all_analytics(
    out_dir: Path,
    prices_csv: Path,
    statuses: list[GroupStatus],
) -> dict[str, Any]:
    """Generate status.csv, strategy_metrics.csv, group_compare.csv, overlap_baseline.csv, clusters.json."""
    run_info = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
    summary_rows = _read_csv(out_dir / "summary.csv")
    trade_rows = _read_csv(out_dir / "trades.csv")
    equity_rows = _read_csv(out_dir / "equity.csv")
    bt_overlap_rows = _read_csv(out_dir / "overlap.csv")

    cash = float(run_info["cash"])
    total_bars = int(run_info["bars"])
    first_date = str(run_info["first"])
    last_date = str(run_info["last"])

    # 1. Write status.csv
    status_path = write_status_csv(out_dir, statuses)
    status_by_group = {s.group: s for s in statuses}

    # Gold price drawdown over exact test window
    gold_dd = compute_gold_price_drawdown(prices_csv, first_date, last_date)

    # Index summary.csv
    summary_map = {r["group"]: r for r in summary_rows}

    # Index trades.csv with per-trade return %
    trades_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in trade_rows:
        shares = int(r["shares"])
        entry_px = float(r["entry_px"])
        net_cny = float(r["net_cny"])
        fees_cny = float(r["fees_cny"])
        notional = shares * entry_px
        ret_pct = (net_cny / notional * 100.0) if notional > 0 else 0.0
        trades_by_group[r["group"]].append(
            {
                "buy_signal": r["buy_signal"],
                "entry_bar": r["entry_bar"],
                "shares": shares,
                "entry_px": entry_px,
                "sell_signal": r["sell_signal"],
                "exit_bar": r["exit_bar"],
                "exit_px": float(r["exit_px"]),
                "fees_cny": fees_cny,
                "net_cny": net_cny,
                "ret_pct": ret_pct,
            }
        )

    # Index daily 0/1 actual holding from equity.csv
    holdings_by_group: dict[str, dict[str, int]] = defaultdict(dict)
    dates_order: list[str] = []
    seen_dates: set[str] = set()
    for r in equity_rows:
        g = r["group"]
        dt = r["date"]
        held = 1 if int(r["shares"]) > 0 else 0
        holdings_by_group[g][dt] = held
        if dt not in seen_dates:
            seen_dates.add(dt)
            dates_order.append(dt)
    dates_order.sort()
    if len(dates_order) != total_bars:
        raise ValueError(
            f"equity.csv unique dates ({len(dates_order)}) != run.json bars ({total_bars})"
        )

    # 2. Build strategy_metrics.csv
    metric_rows: list[dict[str, Any]] = []
    metric_by_group: dict[str, dict[str, Any]] = {}

    ordered_entities = list(STRATEGY_ORDER) + [BENCHMARK_GROUP]
    for group in ordered_entities:
        if group == BENCHMARK_GROUP:
            category = CATEGORY_BENCHMARK
            bucket_id = "benchmark_hold"
            included = BENCHMARK_GROUP in summary_map
            version = summary_map[BENCHMARK_GROUP]["version"] if included else ""
            audit_status = "基准"
        else:
            spec = STRATEGY_SPEC_MAP[group]
            st = status_by_group.get(group)
            category = spec.category
            bucket_id = spec.bucket_id
            included = group in summary_map
            version = summary_map[group]["version"] if included else (st.selected_version if st else "")
            audit_status = st.audit_status if st else ""

        if not included:
            row = {
                "group": group,
                "category": category,
                "bucket_id": bucket_id,
                "version": version,
                "audit_status": audit_status,
                "included": False,
                "net_cny": None,
                "total_return_pct": None,
                "fees_cny": None,
                "max_drawdown_pct": None,
                "gold_price_max_drawdown_pct": None,
                "avg_trade_return_pct": None,
                "median_trade_return_pct": None,
                "win_rate_pct": None,
                "trade_count": None,
                "exposure_days": None,
                "exposure_pct": None,
                "seg_2014_2024_trades": None,
                "seg_2014_2024_net_cny": None,
                "seg_2014_2024_avg_ret_pct": None,
                "seg_2014_2024_win_rate_pct": None,
                "seg_2025_2026_trades": None,
                "seg_2025_2026_net_cny": None,
                "seg_2025_2026_avg_ret_pct": None,
                "seg_2025_2026_win_rate_pct": None,
            }
            metric_rows.append(row)
            metric_by_group[group] = row
            continue

        srow = summary_map[group]
        net_cny = float(srow["net_cny"])
        fees_cny = float(srow["fees_cny"])
        max_dd_pct = float(srow["max_drawdown_pct"])
        closed = int(srow["closed"])

        g_trades = trades_by_group.get(group, [])
        if len(g_trades) != closed:
            raise ValueError(
                f"Trade count mismatch for {group}: summary={closed}, trades.csv={len(g_trades)}"
            )

        all_stats = _summarize_trades(g_trades)
        seg1_trades = [t for t in g_trades if str(t["entry_bar"]) <= SEG1_END_DATE]
        seg2_trades = [t for t in g_trades if str(t["entry_bar"]) >= SEG2_START_DATE]

        if len(seg1_trades) + len(seg2_trades) != closed:
            raise ValueError(f"Segment trade split mismatch for {group}")
        seg_net_sum = sum(float(t["net_cny"]) for t in seg1_trades) + sum(
            float(t["net_cny"]) for t in seg2_trades
        )
        if abs(seg_net_sum - net_cny) > 0.05:
            raise ValueError(
                f"Segment net_cny sum ({seg_net_sum}) != summary net_cny ({net_cny}) for {group}"
            )

        seg1_stats = _summarize_trades(seg1_trades)
        seg2_stats = _summarize_trades(seg2_trades)

        g_hold_map = holdings_by_group.get(group, {})
        if len(g_hold_map) != total_bars:
            raise ValueError(
                f"Holding series length mismatch for {group}: {len(g_hold_map)} != {total_bars}"
            )
        exposure_days = sum(g_hold_map.values())
        exposure_pct = exposure_days / total_bars * 100.0 if total_bars > 0 else 0.0

        row = {
            "group": group,
            "category": category,
            "bucket_id": bucket_id,
            "version": version,
            "audit_status": audit_status,
            "included": True,
            "net_cny": _fmt(net_cny, 2),
            "total_return_pct": _fmt(net_cny / cash * 100.0, 4),
            "fees_cny": _fmt(fees_cny, 2),
            "max_drawdown_pct": _fmt(max_dd_pct, 4),
            "gold_price_max_drawdown_pct": _fmt(gold_dd["max_drawdown_pct"], 4)
            if group == BENCHMARK_GROUP
            else None,
            "avg_trade_return_pct": _fmt(all_stats["avg_ret_pct"], 4),
            "median_trade_return_pct": _fmt(all_stats["median_ret_pct"], 4),
            "win_rate_pct": _fmt(all_stats["win_rate_pct"], 2),
            "trade_count": closed,
            "exposure_days": exposure_days,
            "exposure_pct": _fmt(exposure_pct, 2),
            "seg_2014_2024_trades": seg1_stats["trades"],
            "seg_2014_2024_net_cny": _fmt(seg1_stats["net_cny"], 2),
            "seg_2014_2024_avg_ret_pct": _fmt(seg1_stats["avg_ret_pct"], 4),
            "seg_2014_2024_win_rate_pct": _fmt(seg1_stats["win_rate_pct"], 2),
            "seg_2025_2026_trades": seg2_stats["trades"],
            "seg_2025_2026_net_cny": _fmt(seg2_stats["net_cny"], 2),
            "seg_2025_2026_avg_ret_pct": _fmt(seg2_stats["avg_ret_pct"], 4),
            "seg_2025_2026_win_rate_pct": _fmt(seg2_stats["win_rate_pct"], 2),
        }
        metric_rows.append(row)
        metric_by_group[group] = row

    strategy_metrics_fields = [
        "group",
        "category",
        "bucket_id",
        "version",
        "audit_status",
        "included",
        "net_cny",
        "total_return_pct",
        "fees_cny",
        "max_drawdown_pct",
        "gold_price_max_drawdown_pct",
        "avg_trade_return_pct",
        "median_trade_return_pct",
        "win_rate_pct",
        "trade_count",
        "exposure_days",
        "exposure_pct",
        "seg_2014_2024_trades",
        "seg_2014_2024_net_cny",
        "seg_2014_2024_avg_ret_pct",
        "seg_2014_2024_win_rate_pct",
        "seg_2025_2026_trades",
        "seg_2025_2026_net_cny",
        "seg_2025_2026_avg_ret_pct",
        "seg_2025_2026_win_rate_pct",
    ]
    strategy_metrics_path = out_dir / "strategy_metrics.csv"
    _write_csv(strategy_metrics_path, strategy_metrics_fields, metric_rows)

    # 3. Build group_compare.csv
    hold_net = float(metric_by_group[BENCHMARK_GROUP]["net_cny"]) if metric_by_group[BENCHMARK_GROUP]["included"] else None
    group_compare_rows: list[dict[str, Any]] = []
    for bucket_id, bucket_name, members in BUCKET_SPECS:
        inc_rows = [metric_by_group[m] for m in members if m in metric_by_group and metric_by_group[m]["included"]]
        active_rows = [r for r in inc_rows if (r["trade_count"] or 0) > 0]

        nets = [float(r["net_cny"]) for r in inc_rows]
        fees = [float(r["fees_cny"]) for r in inc_rows]
        dds = [float(r["max_drawdown_pct"]) for r in inc_rows]
        exps = [float(r["exposure_pct"]) for r in inc_rows]
        trade_counts = [int(r["trade_count"]) for r in inc_rows]

        avg_rets = [float(r["avg_trade_return_pct"]) for r in active_rows if r["avg_trade_return_pct"] not in (None, "")]
        win_rates = [float(r["win_rate_pct"]) for r in active_rows if r["win_rate_pct"] not in (None, "")]

        # Pooled trade return across all trades in this bucket
        bucket_all_trades = [t for m in members if metric_by_group[m]["included"] for t in trades_by_group.get(m, [])]
        pooled_stats = _summarize_trades(bucket_all_trades)

        seg1_nets = [float(r["seg_2014_2024_net_cny"]) for r in inc_rows]
        seg1_counts = [int(r["seg_2014_2024_trades"]) for r in inc_rows]
        seg1_avgs = [float(r["seg_2014_2024_avg_ret_pct"]) for r in inc_rows if r["seg_2014_2024_avg_ret_pct"] not in (None, "")]

        seg2_nets = [float(r["seg_2025_2026_net_cny"]) for r in inc_rows]
        seg2_counts = [int(r["seg_2025_2026_trades"]) for r in inc_rows]
        seg2_avgs = [float(r["seg_2025_2026_avg_ret_pct"]) for r in inc_rows if r["seg_2025_2026_avg_ret_pct"] not in (None, "")]

        pos_count = sum(1 for x in nets if x > 0)
        beat_hold = sum(1 for x in nets if hold_net is not None and x > hold_net) if bucket_id != "benchmark_hold" else 0

        group_compare_rows.append(
            {
                "bucket_id": bucket_id,
                "bucket_name": bucket_name,
                "members": ",".join(members),
                "total_members": len(members),
                "included_members": len(inc_rows),
                "active_members": len(active_rows),
                "avg_net_cny": _fmt(_safe_mean(nets), 2),
                "median_net_cny": _fmt(_safe_median(nets), 2),
                "min_net_cny": _fmt(min(nets), 2) if nets else None,
                "max_net_cny": _fmt(max(nets), 2) if nets else None,
                "avg_fees_cny": _fmt(_safe_mean(fees), 2),
                "avg_max_drawdown_pct": _fmt(_safe_mean(dds), 4),
                "max_max_drawdown_pct": _fmt(max(dds), 4) if dds else None,
                "gold_price_max_drawdown_pct": _fmt(gold_dd["max_drawdown_pct"], 4)
                if bucket_id == "benchmark_hold"
                else None,
                "avg_trade_return_pct": _fmt(_safe_mean(avg_rets), 4),
                "pooled_trade_return_pct": _fmt(pooled_stats["avg_ret_pct"], 4),
                "avg_win_rate_pct": _fmt(_safe_mean(win_rates), 2),
                "avg_trade_count": _fmt(_safe_mean([float(x) for x in trade_counts]), 2),
                "total_trade_count": sum(trade_counts),
                "avg_exposure_pct": _fmt(_safe_mean(exps), 2),
                "avg_seg_2014_2024_net_cny": _fmt(_safe_mean(seg1_nets), 2),
                "avg_seg_2014_2024_trades": _fmt(_safe_mean([float(x) for x in seg1_counts]), 2),
                "total_seg_2014_2024_trades": sum(seg1_counts),
                "avg_seg_2014_2024_avg_ret_pct": _fmt(_safe_mean(seg1_avgs), 4),
                "avg_seg_2025_2026_net_cny": _fmt(_safe_mean(seg2_nets), 2),
                "avg_seg_2025_2026_trades": _fmt(_safe_mean([float(x) for x in seg2_counts]), 2),
                "total_seg_2025_2026_trades": sum(seg2_counts),
                "avg_seg_2025_2026_avg_ret_pct": _fmt(_safe_mean(seg2_avgs), 4),
                "positive_net_count": pos_count,
                "beat_hold_count": beat_hold if bucket_id != "benchmark_hold" else None,
            }
        )

    group_compare_fields = [
        "bucket_id",
        "bucket_name",
        "members",
        "total_members",
        "included_members",
        "active_members",
        "avg_net_cny",
        "median_net_cny",
        "min_net_cny",
        "max_net_cny",
        "avg_fees_cny",
        "avg_max_drawdown_pct",
        "max_max_drawdown_pct",
        "gold_price_max_drawdown_pct",
        "avg_trade_return_pct",
        "pooled_trade_return_pct",
        "avg_win_rate_pct",
        "avg_trade_count",
        "total_trade_count",
        "avg_exposure_pct",
        "avg_seg_2014_2024_net_cny",
        "avg_seg_2014_2024_trades",
        "total_seg_2014_2024_trades",
        "avg_seg_2014_2024_avg_ret_pct",
        "avg_seg_2025_2026_net_cny",
        "avg_seg_2025_2026_trades",
        "total_seg_2025_2026_trades",
        "avg_seg_2025_2026_avg_ret_pct",
        "positive_net_count",
        "beat_hold_count",
    ]
    group_compare_path = out_dir / "group_compare.csv"
    _write_csv(group_compare_path, group_compare_fields, group_compare_rows)

    # 4. Build overlap_baseline.csv (with cross-check against run_bt.py overlap.csv)
    included_strategies = [g for g in STRATEGY_ORDER if g in summary_map]
    bt_overlap_lookup: dict[tuple[str, str], tuple[int, int]] = {}
    for r in bt_overlap_rows:
        pair = tuple(sorted((r["left"], r["right"])))
        bt_overlap_lookup[pair] = (int(r["intersection"]), int(r["union"]))

    vectors: dict[str, list[int]] = {
        g: [holdings_by_group[g][dt] for dt in dates_order] for g in included_strategies
    }
    exposure_days_map: dict[str, int] = {g: sum(vec) for g, vec in vectors.items()}

    overlap_rows: list[dict[str, Any]] = []
    pair_lookup: dict[tuple[str, str], dict[str, Any]] = {}

    for left, right in combinations(included_strategies, 2):
        va = vectors[left]
        vb = vectors[right]
        days_a = exposure_days_map[left]
        days_b = exposure_days_map[right]
        p_a = days_a / total_bars if total_bars > 0 else 0.0
        p_b = days_b / total_bars if total_bars > 0 else 0.0

        inter = sum(1 for a, b in zip(va, vb) if a and b)
        union = days_a + days_b - inter

        # Sanity cross-check with Backtrader's overlap.csv
        bt_pair = bt_overlap_lookup.get(tuple(sorted((left, right))))
        if bt_pair is not None and bt_pair != (inter, union):
            raise ValueError(
                f"Overlap mismatch vs run_bt.py for ({left},{right}): "
                f"computed=({inter},{union}), run_bt={bt_pair}"
            )

        edge_notes: list[str] = []
        if days_a == 0 and days_b == 0:
            edge_notes.append("both_zero_exposure")
        else:
            if days_a == 0:
                edge_notes.append("zero_exposure_left")
            elif days_a == total_bars:
                edge_notes.append("full_exposure_left")
            if days_b == 0:
                edge_notes.append("zero_exposure_right")
            elif days_b == total_bars:
                edge_notes.append("full_exposure_right")

        actual_overlap: float | None = (inter / union) if union > 0 else None
        rand_denom = p_a + p_b - p_a * p_b
        random_overlap: float | None = (p_a * p_b / rand_denom) if rand_denom > 0 else None
        overlap_diff: float | None = (
            actual_overlap - random_overlap
            if (actual_overlap is not None and random_overlap is not None)
            else None
        )

        # Binary Pearson correlation r
        if 0 < days_a < total_bars and 0 < days_b < total_bars:
            p_ab = inter / total_bars
            cov = p_ab - p_a * p_b
            denom = math.sqrt(p_a * (1.0 - p_a) * p_b * (1.0 - p_b))
            if denom > 0:
                pearson_r: float | None = max(-1.0, min(1.0, cov / denom))
            else:
                pearson_r = None
        else:
            pearson_r = None

        meets_thresh = (pearson_r is not None) and (pearson_r >= CLUSTER_CORR_THRESHOLD)

        rec = {
            "left": left,
            "right": right,
            "total_bars": total_bars,
            "days_left": days_a,
            "days_right": days_b,
            "p_left": _fmt(p_a, 6),
            "p_right": _fmt(p_b, 6),
            "intersection_days": inter,
            "union_days": union,
            "actual_overlap": _fmt(actual_overlap, 6),
            "random_overlap": _fmt(random_overlap, 6),
            "overlap_diff": _fmt(overlap_diff, 6),
            "pearson_r": _fmt(pearson_r, 6),
            "meets_cluster_threshold": meets_thresh,
            "edge_case": ";".join(edge_notes),
        }
        overlap_rows.append(rec)
        pair_lookup[(left, right)] = {
            "left": left,
            "right": right,
            "days_left": days_a,
            "days_right": days_b,
            "intersection_days": inter,
            "union_days": union,
            "actual_overlap": actual_overlap,
            "random_overlap": random_overlap,
            "overlap_diff": overlap_diff,
            "pearson_r": pearson_r,
            "meets_cluster_threshold": meets_thresh,
            "edge_case": ";".join(edge_notes),
        }

    overlap_fields = [
        "left",
        "right",
        "total_bars",
        "days_left",
        "days_right",
        "p_left",
        "p_right",
        "intersection_days",
        "union_days",
        "actual_overlap",
        "random_overlap",
        "overlap_diff",
        "pearson_r",
        "meets_cluster_threshold",
        "edge_case",
    ]
    overlap_path = out_dir / "overlap_baseline.csv"
    _write_csv(overlap_path, overlap_fields, overlap_rows)

    # 5. Build clusters.json via transitive closure (connected components) on r >= 0.50
    parent: dict[str, str] = {g: g for g in included_strategies}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union_nodes(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if STRATEGY_ORDER.index(ra) < STRATEGY_ORDER.index(rb):
                parent[rb] = ra
            else:
                parent[ra] = rb

    zero_exposure_strategies = [g for g in included_strategies if exposure_days_map[g] == 0]
    full_exposure_strategies = [g for g in included_strategies if exposure_days_map[g] == total_bars]
    active_strategies = [
        g for g in included_strategies if 0 < exposure_days_map[g] < total_bars
    ]

    edges_above: list[dict[str, Any]] = []
    for (left, right), pdata in pair_lookup.items():
        if pdata["meets_cluster_threshold"]:
            union_nodes(left, right)
            edges_above.append(
                {
                    "left": left,
                    "right": right,
                    "pearson_r": round(pdata["pearson_r"], 6),
                    "actual_overlap": round(pdata["actual_overlap"], 6)
                    if pdata["actual_overlap"] is not None
                    else None,
                    "random_overlap": round(pdata["random_overlap"], 6)
                    if pdata["random_overlap"] is not None
                    else None,
                    "overlap_diff": round(pdata["overlap_diff"], 6)
                    if pdata["overlap_diff"] is not None
                    else None,
                }
            )

    comp_map: dict[str, list[str]] = defaultdict(list)
    for g in included_strategies:
        comp_map[find(g)].append(g)

    raw_clusters: list[dict[str, Any]] = []
    for members in comp_map.values():
        members_sorted = sorted(members, key=lambda x: STRATEGY_ORDER.index(x))
        if len(members_sorted) == 1 and exposure_days_map[members_sorted[0]] == 0:
            ctype = "zero_exposure"
        elif len(members_sorted) == 1 and exposure_days_map[members_sorted[0]] == total_bars:
            ctype = "constant_exposure"
        else:
            ctype = "active"

        internal_edges: list[dict[str, Any]] = []
        transitive_only: list[dict[str, Any]] = []
        internal_rs: list[float] = []
        for a, b in combinations(members_sorted, 2):
            pdata = pair_lookup[(a, b)]
            r_val = pdata["pearson_r"]
            if r_val is not None:
                internal_rs.append(r_val)
            edge_obj = {
                "left": a,
                "right": b,
                "pearson_r": round(r_val, 6) if r_val is not None else None,
                "actual_overlap": round(pdata["actual_overlap"], 6)
                if pdata["actual_overlap"] is not None
                else None,
                "direct_link": bool(pdata["meets_cluster_threshold"]),
            }
            if pdata["meets_cluster_threshold"]:
                internal_edges.append(edge_obj)
            else:
                transitive_only.append(edge_obj)

        raw_clusters.append(
            {
                "cluster_type": ctype,
                "size": len(members_sorted),
                "members": members_sorted,
                "member_categories": {
                    m: STRATEGY_SPEC_MAP[m].category for m in members_sorted
                },
                "internal_direct_edges": internal_edges,
                "transitive_only_pairs": transitive_only,
                "min_internal_r": round(min(internal_rs), 6) if internal_rs else None,
                "max_internal_r": round(max(internal_rs), 6) if internal_rs else None,
                "mean_internal_r": round(sum(internal_rs) / len(internal_rs), 6)
                if internal_rs
                else None,
            }
        )

    # Deterministic cluster ordering: active clusters first (size desc, then first member asc), then zero/constant
    type_rank = {"active": 0, "constant_exposure": 1, "zero_exposure": 2}
    raw_clusters.sort(
        key=lambda c: (
            type_rank[c["cluster_type"]],
            -c["size"],
            STRATEGY_ORDER.index(c["members"][0]),
        )
    )

    clusters_list: list[dict[str, Any]] = []
    for idx, c in enumerate(raw_clusters, start=1):
        c_with_id = {"cluster_id": f"C{idx}", **c}
        clusters_list.append(c_with_id)

    # Identify highest / lowest overlap & correlation among active pairs
    active_pairs = [
        p
        for p in pair_lookup.values()
        if p["days_left"] > 0 and p["days_right"] > 0 and p["actual_overlap"] is not None
    ]
    highest_overlap_pair = (
        max(active_pairs, key=lambda p: (p["actual_overlap"], p["pearson_r"] or -2.0))
        if active_pairs
        else None
    )
    lowest_overlap_pair = (
        min(active_pairs, key=lambda p: (p["actual_overlap"], p["pearson_r"] or 2.0))
        if active_pairs
        else None
    )

    active_corr_pairs = [p for p in active_pairs if p["pearson_r"] is not None]
    highest_corr_pair = (
        max(active_corr_pairs, key=lambda p: p["pearson_r"]) if active_corr_pairs else None
    )
    lowest_corr_pair = (
        min(active_corr_pairs, key=lambda p: p["pearson_r"]) if active_corr_pairs else None
    )

    def _brief_pair(p: dict[str, Any] | None) -> dict[str, Any] | None:
        if p is None:
            return None
        return {
            "left": p["left"],
            "right": p["right"],
            "actual_overlap": round(p["actual_overlap"], 6)
            if p["actual_overlap"] is not None
            else None,
            "random_overlap": round(p["random_overlap"], 6)
            if p["random_overlap"] is not None
            else None,
            "overlap_diff": round(p["overlap_diff"], 6)
            if p["overlap_diff"] is not None
            else None,
            "pearson_r": round(p["pearson_r"], 6) if p["pearson_r"] is not None else None,
            "intersection_days": p["intersection_days"],
            "union_days": p["union_days"],
        }

    clusters_payload = {
        "threshold": CLUSTER_CORR_THRESHOLD,
        "method": "connected_components_transitive_closure_on_daily_01_holding_pearson_r",
        "zero_exposure_rule": "strategies_with_zero_exposure_each_form_a_separate_singleton_cluster",
        "total_bars": total_bars,
        "first_date": first_date,
        "last_date": last_date,
        "total_strategies": len(included_strategies),
        "active_strategies": len(active_strategies),
        "zero_exposure_strategies": zero_exposure_strategies,
        "full_exposure_strategies": full_exposure_strategies,
        "total_clusters": len(clusters_list),
        "active_clusters": sum(1 for c in clusters_list if c["cluster_type"] == "active"),
        "zero_exposure_clusters": sum(
            1 for c in clusters_list if c["cluster_type"] == "zero_exposure"
        ),
        "edges_above_threshold_count": len(edges_above),
        "edges_above_threshold": edges_above,
        "highest_overlap_pair": _brief_pair(highest_overlap_pair),
        "lowest_overlap_pair": _brief_pair(lowest_overlap_pair),
        "highest_corr_pair": _brief_pair(highest_corr_pair),
        "lowest_corr_pair": _brief_pair(lowest_corr_pair),
        "clusters": clusters_list,
        "gold_price_benchmark": gold_dd,
    }

    clusters_path = out_dir / "clusters.json"
    clusters_path.write_text(
        json.dumps(clusters_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return {
        "status_csv": status_path,
        "strategy_metrics_csv": strategy_metrics_path,
        "group_compare_csv": group_compare_path,
        "overlap_baseline_csv": overlap_path,
        "clusters_json": clusters_path,
        "gold_price_benchmark": gold_dd,
        "clusters_payload": clusters_payload,
    }
