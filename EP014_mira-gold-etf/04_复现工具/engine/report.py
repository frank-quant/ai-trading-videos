"""Pure local offline report.html generator (zero external CDN / network dependencies)."""
from __future__ import annotations

import csv
import html
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from engine.config import (
    BENCHMARK_GROUP,
    CATEGORY_BENCHMARK,
    CATEGORY_BRIEF,
    CATEGORY_CLASSIC,
    SEG1_END_DATE,
    SEG2_START_DATE,
    STRATEGY_ORDER,
)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _fmt_cny(val: float | None, signed: bool = False) -> str:
    if val is None:
        return "—"
    if signed:
        return f"{val:+,.2f}"
    return f"{val:,.2f}"


def _fmt_pct(val: float | None, digits: int = 2, signed: bool = False) -> str:
    if val is None:
        return "—"
    if signed:
        return f"{val:+.{digits}f}%"
    return f"{val:.{digits}f}%"


def _fmt_num(val: float | None, digits: int = 3) -> str:
    if val is None:
        return "—"
    return f"{val:.{digits}f}"


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def select_representative_strategies(
    metrics_rows: list[dict[str, str]],
    clusters_payload: dict[str, Any],
    override: list[str] | None = None,
) -> tuple[list[str], str]:
    """Deterministically pick 3 representative active strategies across buckets & clusters."""
    included_active = [
        r
        for r in metrics_rows
        if r["group"] != BENCHMARK_GROUP
        and r["included"] == "true"
        and (_to_int(r["exposure_days"]) or 0) > 0
    ]
    active_ids = [r["group"] for r in included_active]

    if override:
        chosen = [g for g in override if g in active_ids][:3]
        if chosen:
            return chosen, f"手动指定代表策略：{', '.join(chosen)}"

    if not included_active:
        return [], "无有效持仓策略可展示"

    cluster_of: dict[str, str] = {}
    for c in clusters_payload.get("clusters", []):
        for m in c["members"]:
            cluster_of[m] = c["cluster_id"]

    by_group = {r["group"]: r for r in included_active}
    chosen: list[str] = []
    reasons: list[str] = []

    # 1. Best net_cny active strategy in 早报灵感
    brief_active = [r for r in included_active if r["category"] == CATEGORY_BRIEF]
    if brief_active:
        best_brief = max(
            brief_active,
            key=lambda r: (_to_float(r["net_cny"]) or -1e18, _to_int(r["trade_count"]) or 0),
        )
        chosen.append(best_brief["group"])
        reasons.append(f"{best_brief['group']}（早报灵感净损益最高）")

    # 2. Best net_cny active strategy in 经典对照
    classic_active = [r for r in included_active if r["category"] == CATEGORY_CLASSIC]
    if classic_active:
        best_classic = max(
            classic_active,
            key=lambda r: (_to_float(r["net_cny"]) or -1e18, _to_int(r["trade_count"]) or 0),
        )
        if best_classic["group"] not in chosen:
            chosen.append(best_classic["group"])
            reasons.append(f"{best_classic['group']}（经典对照净损益最高）")

    # 3. Third strategy from a distinct cluster (preferring active & higher trade count / net_cny)
    used_clusters = {cluster_of.get(g) for g in chosen}
    remaining = [r for r in included_active if r["group"] not in chosen]
    diff_cluster = [r for r in remaining if cluster_of.get(r["group"]) not in used_clusters]

    while len(chosen) < 3 and remaining:
        pool = diff_cluster if diff_cluster else remaining
        pick = max(
            pool,
            key=lambda r: (
                _to_int(r["trade_count"]) or 0,
                _to_float(r["net_cny"]) or -1e18,
            ),
        )
        g = pick["group"]
        chosen.append(g)
        tag = "独立聚类代表" if diff_cluster else "其余活跃代表"
        reasons.append(f"{g}（{tag}，交易 {pick['trade_count']} 笔）")
        used_clusters.add(cluster_of.get(g))
        remaining = [r for r in remaining if r["group"] != g]
        diff_cluster = [r for r in remaining if cluster_of.get(r["group"]) not in used_clusters]

    return chosen[:3], "代表策略选取规则：" + "；".join(reasons)


def _merge_holding_intervals(bits: list[int]) -> list[tuple[int, int]]:
    """Compress binary 0/1 array into inclusive (start_idx, end_idx) intervals for crisp SVG."""
    intervals: list[tuple[int, int]] = []
    start: int | None = None
    for idx, val in enumerate(bits):
        if val and start is None:
            start = idx
        elif not val and start is not None:
            intervals.append((start, idx - 1))
            start = None
    if start is not None:
        intervals.append((start, len(bits) - 1))
    return intervals


def _build_price_ribbon_svg(
    dates: list[str],
    closes: list[float],
    rep_groups: list[str],
    holdings_map: dict[str, list[int]],
    metrics_by_group: dict[str, dict[str, str]],
    cluster_of: dict[str, str],
    gold_dd: dict[str, Any],
) -> str:
    """Build aligned inline SVG: Gold ETF close price chart + 3 strategy holding ribbons."""
    n = len(dates)
    if n < 2:
        return "<p class='muted'>数据不足，无法绘制走势图。</p>"

    svg_w = 1040
    pad_l = 128
    pad_r = 26
    pad_t = 24
    price_h = 250
    gap_after_price = 34
    ribbon_h = 34
    ribbon_gap = 14
    pad_b = 34

    num_ribbons = len(rep_groups)
    total_h = (
        pad_t
        + price_h
        + gap_after_price
        + num_ribbons * ribbon_h
        + max(0, num_ribbons - 1) * ribbon_gap
        + pad_b
    )
    plot_w = svg_w - pad_l - pad_r

    def x_at(idx: int) -> float:
        return pad_l + (idx / (n - 1)) * plot_w

    min_c = min(closes)
    max_c = max(closes)
    span_c = max(max_c - min_c, 1e-6)
    y_lo = min_c - span_c * 0.06
    y_hi = max_c + span_c * 0.08

    def y_at(price: float) -> float:
        return pad_t + price_h - ((price - y_lo) / (y_hi - y_lo)) * price_h

    # Gridlines (5 horizontal levels)
    grid_parts: list[str] = []
    for i in range(5):
        frac = i / 4.0
        val = y_lo + (y_hi - y_lo) * (1.0 - frac)
        yy = pad_t + frac * price_h
        grid_parts.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{svg_w - pad_r}" y2="{yy:.1f}" '
            f'stroke="#e5e7eb" stroke-dasharray="3,3" stroke-width="1"/>'
        )
        grid_parts.append(
            f'<text x="{pad_l - 10}" y="{yy + 4:.1f}" text-anchor="end" '
            f'font-size="11" fill="#64748b">{val:.3f}</text>'
        )

    # Max drawdown shaded span on price panel
    dd_shade = ""
    peak_dt = gold_dd.get("peak_date")
    trough_dt = gold_dd.get("trough_date")
    if peak_dt in dates and trough_dt in dates and peak_dt != trough_dt:
        p_idx = dates.index(peak_dt)
        t_idx = dates.index(trough_dt)
        x1 = x_at(min(p_idx, t_idx))
        x2 = x_at(max(p_idx, t_idx))
        dd_shade = (
            f'<rect x="{x1:.1f}" y="{pad_t}" width="{max(2.0, x2 - x1):.1f}" '
            f'height="{price_h}" fill="#dc2626" fill-opacity="0.08"/>'
            f'<text x="{(x1 + x2) / 2:.1f}" y="{pad_t + 14}" text-anchor="middle" '
            f'font-size="10.5" fill="#b91c1c">金价最大回撤 -{gold_dd["max_drawdown_pct"]:.2f}%</text>'
        )

    # 2024 / 2025 segment divider
    seg_line = ""
    seg2_indices = [i for i, d in enumerate(dates) if d >= SEG2_START_DATE]
    if seg2_indices and seg2_indices[0] > 0:
        sx = x_at(seg2_indices[0])
        seg_line = (
            f'<line x1="{sx:.1f}" y1="{pad_t}" x2="{sx:.1f}" y2="{total_h - pad_b}" '
            f'stroke="#94a3b8" stroke-dasharray="5,4" stroke-width="1.2"/>'
            f'<text x="{sx + 5:.1f}" y="{pad_t + 28}" font-size="10.5" fill="#475569">2025–2026 分段</text>'
        )

    # Price polyline & area polygon
    pts = [f"{x_at(i):.1f},{y_at(closes[i]):.1f}" for i in range(n)]
    poly_str = " ".join(pts)
    area_str = f"{x_at(0):.1f},{pad_t + price_h:.1f} {poly_str} {x_at(n - 1):.1f},{pad_t + price_h:.1f}"

    # X-axis ticks (up to 7 evenly spaced ticks)
    tick_count = min(7, n)
    tick_indices = sorted(
        {int(round(i * (n - 1) / max(1, tick_count - 1))) for i in range(tick_count)}
    )
    axis_y = pad_t + price_h + 16
    x_ticks: list[str] = []
    for ti in tick_indices:
        tx = x_at(ti)
        x_ticks.append(
            f'<line x1="{tx:.1f}" y1="{pad_t + price_h}" x2="{tx:.1f}" y2="{pad_t + price_h + 4}" stroke="#94a3b8"/>'
        )
        x_ticks.append(
            f'<text x="{tx:.1f}" y="{axis_y}" text-anchor="middle" font-size="10.5" fill="#64748b">{dates[ti]}</text>'
        )

    # Strategy holding ribbons
    ribbon_colors = ["#0f766e", "#1d4ed8", "#b45309"]
    ribbon_parts: list[str] = []
    base_y = pad_t + price_h + gap_after_price
    bar_w_min = max(1.5, plot_w / max(1, n))

    for r_idx, g in enumerate(rep_groups):
        ry = base_y + r_idx * (ribbon_h + ribbon_gap)
        color = ribbon_colors[r_idx % len(ribbon_colors)]
        m = metrics_by_group.get(g, {})
        cat = m.get("category", "")
        exp_pct = m.get("exposure_pct", "0")
        net_val = _to_float(m.get("net_cny"))
        cid = cluster_of.get(g, "")

        # Track background
        ribbon_parts.append(
            f'<rect x="{pad_l}" y="{ry}" width="{plot_w}" height="{ribbon_h}" '
            f'rx="4" fill="#f1f5f9" stroke="#e2e8f0" stroke-width="1"/>'
        )
        # Left label block
        ribbon_parts.append(
            f'<text x="{pad_l - 10}" y="{ry + 14}" text-anchor="end" font-size="12" '
            f'font-weight="700" fill="#0f172a">{_esc(g)} ({_esc(cid)})</text>'
        )
        ribbon_parts.append(
            f'<text x="{pad_l - 10}" y="{ry + 28}" text-anchor="end" font-size="10" '
            f'fill="#64748b">{_esc(cat)} · 持仓{exp_pct}%</text>'
        )

        # Merged holding blocks
        bits = holdings_map.get(g, [0] * n)
        intervals = _merge_holding_intervals(bits)
        for s_i, e_i in intervals:
            rx1 = x_at(s_i)
            rx2 = x_at(e_i)
            rw = max(bar_w_min, rx2 - rx1 + (plot_w / max(1, n - 1)) * 0.6)
            if rx1 + rw > svg_w - pad_r:
                rw = max(1.0, (svg_w - pad_r) - rx1)
            ribbon_parts.append(
                f'<rect x="{rx1:.1f}" y="{ry + 3}" width="{rw:.1f}" height="{ribbon_h - 6}" '
                f'rx="2" fill="{color}" fill-opacity="0.82"/>'
            )

        # Right-side inline net PnL tag inside track corner
        net_str = f"净损益 {_fmt_cny(net_val, signed=True)} 元 · {m.get('trade_count', '0')} 笔"
        ribbon_parts.append(
            f'<text x="{svg_w - pad_r - 6}" y="{ry + 21}" text-anchor="end" font-size="10" '
            f'font-weight="600" fill="#1e293b" paint-order="stroke" stroke="#ffffff" stroke-width="3">{_esc(net_str)}</text>'
        )

    svg = f"""
    <div class="svg-wrap" id="price-ribbon-wrap">
      <svg id="price-ribbon-svg" viewBox="0 0 {svg_w} {total_h}" width="100%" role="img" aria-label="金价走势与代表策略持仓色带">
        <defs>
          <linearGradient id="goldAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#c9961a" stop-opacity="0.28"/>
            <stop offset="100%" stop-color="#c9961a" stop-opacity="0.02"/>
          </linearGradient>
        </defs>
        <rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{price_h}" fill="#ffffff" stroke="#e2e8f0"/>
        {''.join(grid_parts)}
        {dd_shade}
        <polygon points="{area_str}" fill="url(#goldAreaGrad)"/>
        <polyline points="{poly_str}" fill="none" stroke="#b47b08" stroke-width="1.8" stroke-linejoin="round"/>
        {seg_line}
        {''.join(x_ticks)}
        <text x="{pad_l + 8}" y="{pad_t + 15}" font-size="11.5" font-weight="600" fill="#92400e">518880 收盘价（元）</text>
        {''.join(ribbon_parts)}
        <line id="svg-crosshair" x1="0" y1="{pad_t}" x2="0" y2="{total_h - pad_b}" stroke="#0f172a" stroke-width="1" stroke-dasharray="3,2" visibility="hidden"/>
        <circle id="svg-dot" cx="0" cy="0" r="4" fill="#b47b08" stroke="#ffffff" stroke-width="1.5" visibility="hidden"/>
        <rect id="svg-hit" x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{total_h - pad_t - pad_b}" fill="transparent" style="cursor:crosshair"/>
      </svg>
      <div class="chart-tooltip" id="chart-tooltip">将鼠标移至走势图上方，查看每日收盘价与 3 个代表策略的实际持仓状态。</div>
    </div>
    """
    return svg


def generate_report_html(
    out_dir: Path,
    prices_csv: Path,
    rep_override: list[str] | None = None,
    mode_label: str = "终测报告",
) -> Path:
    """Render 100% offline report.html strictly from out_dir artifacts and prices_csv."""
    run_info = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
    clusters = json.loads((out_dir / "clusters.json").read_text(encoding="utf-8"))
    status_rows = _read_csv(out_dir / "status.csv")
    metrics_rows = _read_csv(out_dir / "strategy_metrics.csv")
    group_compare_rows = _read_csv(out_dir / "group_compare.csv")
    overlap_rows = _read_csv(out_dir / "overlap_baseline.csv")
    equity_rows = _read_csv(out_dir / "equity.csv")
    price_rows = _read_csv(prices_csv)

    first_date = str(run_info["first"])
    last_date = str(run_info["last"])
    total_bars = int(run_info["bars"])
    cash = float(run_info["cash"])
    shares = int(run_info["shares"])
    gold_dd = clusters["gold_price_benchmark"]

    metrics_by_group = {r["group"]: r for r in metrics_rows}
    cluster_of: dict[str, str] = {}
    for c in clusters["clusters"]:
        for m in c["members"]:
            cluster_of[m] = c["cluster_id"]

    # Price series over test window
    test_prices = [r for r in price_rows if first_date <= r["date"] <= last_date]
    dates = [r["date"] for r in test_prices]
    closes = [float(r["close"]) for r in test_prices]

    # Daily 0/1 holdings per strategy
    holdings_dict: dict[str, dict[str, int]] = defaultdict(dict)
    for r in equity_rows:
        holdings_dict[r["group"]][r["date"]] = 1 if int(r["shares"]) > 0 else 0
    holdings_lists: dict[str, list[int]] = {
        g: [holdings_dict[g].get(dt, 0) for dt in dates] for g in holdings_dict
    }

    # Representative 3 strategies
    rep_groups, rep_reason = select_representative_strategies(
        metrics_rows, clusters, override=rep_override
    )

    # KPI summary calculations
    included_strats = [
        r for r in metrics_rows if r["group"] != BENCHMARK_GROUP and r["included"] == "true"
    ]
    excluded_statuses = [r for r in status_rows if r["included_in_backtest"] != "true"]
    hold_row = metrics_by_group.get(BENCHMARK_GROUP, {})
    hold_net = _to_float(hold_row.get("net_cny"))
    hold_dd = _to_float(hold_row.get("max_drawdown_pct"))
    best_strat = (
        max(included_strats, key=lambda r: _to_float(r["net_cny"]) or -1e18)
        if included_strats
        else None
    )

    # Module 1A: Group compare rows HTML
    gc_html_rows: list[str] = []
    for gc in group_compare_rows:
        is_hold = gc["bucket_id"] == "benchmark_hold"
        gold_dd_cell = (
            f"<strong>{_fmt_pct(_to_float(gc['gold_price_max_drawdown_pct']), 2)}</strong>"
            if is_hold
            else "—"
        )
        row_cls = "row-hold" if is_hold else ""
        gc_html_rows.append(
            f"""
            <tr class="{row_cls}">
              <td><strong>{_esc(gc['bucket_name'])}</strong></td>
              <td class="num">{_esc(gc['included_members'])}/{_esc(gc['total_members'])} (活跃 {_esc(gc['active_members'])})</td>
              <td class="num {_pnl_cls(_to_float(gc['avg_net_cny']))}">{_fmt_cny(_to_float(gc['avg_net_cny']), signed=True)}</td>
              <td class="num">{_fmt_cny(_to_float(gc['median_net_cny']), signed=True)}</td>
              <td class="num">{_fmt_cny(_to_float(gc['avg_fees_cny']))}</td>
              <td class="num">{_fmt_pct(_to_float(gc['avg_max_drawdown_pct']), 2)}</td>
              <td class="num">{gold_dd_cell}</td>
              <td class="num {_pnl_cls(_to_float(gc['avg_trade_return_pct']))}">{_fmt_pct(_to_float(gc['avg_trade_return_pct']), 2, signed=True)}</td>
              <td class="num">{_fmt_pct(_to_float(gc['avg_win_rate_pct']), 1)}</td>
              <td class="num">{_esc(gc['avg_trade_count'])} (总 {_esc(gc['total_trade_count'])})</td>
              <td class="num">{_fmt_cny(_to_float(gc['avg_seg_2014_2024_net_cny']), signed=True)} / {_esc(gc['total_seg_2014_2024_trades'])}笔</td>
              <td class="num">{_fmt_cny(_to_float(gc['avg_seg_2025_2026_net_cny']), signed=True)} / {_esc(gc['total_seg_2025_2026_trades'])}笔</td>
            </tr>
            """
        )

    # Module 1B: Full strategy metrics table
    strat_html_rows: list[str] = []
    for r in metrics_rows:
        g = r["group"]
        cat = r["category"]
        inc = r["included"] == "true"
        is_hold = g == BENCHMARK_GROUP
        badge_cls = (
            "badge-hold"
            if is_hold
            else ("badge-brief" if cat == CATEGORY_BRIEF else "badge-classic")
        )
        row_cls = "row-hold" if is_hold else ("" if inc else "row-excluded")
        cid = cluster_of.get(g, "—") if (inc and not is_hold) else ("基准" if is_hold else "未纳入")

        net_v = _to_float(r["net_cny"])
        avg_ret_v = _to_float(r["avg_trade_return_pct"])
        seg1_net = _to_float(r["seg_2014_2024_net_cny"])
        seg2_net = _to_float(r["seg_2025_2026_net_cny"])
        seg1_avg = _to_float(r["seg_2014_2024_avg_ret_pct"])
        seg2_avg = _to_float(r["seg_2025_2026_avg_ret_pct"])

        dd_cell = _fmt_pct(_to_float(r["max_drawdown_pct"]), 2)
        if is_hold:
            gdd_cell = (
                f'<span class="gold-dd-tag">{_fmt_pct(_to_float(r["gold_price_max_drawdown_pct"]), 2)}'
                f'<small>({_esc(gold_dd["peak_date"])}→{_esc(gold_dd["trough_date"])})</small></span>'
            )
        else:
            gdd_cell = "—"

        seg1_cell = (
            f'<span class="{_pnl_cls(seg1_net)}">{_fmt_cny(seg1_net, signed=True)}</span>'
            f'<br><small class="muted">均 {_fmt_pct(seg1_avg, 2, signed=True)} · {r["seg_2014_2024_trades"]}笔</small>'
            if inc
            else "—"
        )
        seg2_cell = (
            f'<span class="{_pnl_cls(seg2_net)}">{_fmt_cny(seg2_net, signed=True)}</span>'
            f'<br><small class="muted">均 {_fmt_pct(seg2_avg, 2, signed=True)} · {r["seg_2025_2026_trades"]}笔</small>'
            if inc
            else "—"
        )

        strat_html_rows.append(
            f"""
            <tr class="{row_cls}" data-bucket="{_esc(r['bucket_id'])}"
                data-net="{net_v if net_v is not None else -1e18}"
                data-avgret="{avg_ret_v if avg_ret_v is not None else -1e18}"
                data-trades="{_to_int(r['trade_count']) if inc else -1}">
              <td><strong>{_esc(g)}</strong></td>
              <td><span class="badge {badge_cls}">{_esc(cat)}</span></td>
              <td>{_esc(r['version'] or '—')} <small class="muted">{_esc(r['audit_status'])}</small></td>
              <td class="num"><span class="cluster-pill">{_esc(cid)}</span></td>
              <td class="num {_pnl_cls(net_v)}"><strong>{_fmt_cny(net_v, signed=True)}</strong></td>
              <td class="num">{_fmt_cny(_to_float(r['fees_cny']))}</td>
              <td class="num">{dd_cell}</td>
              <td class="num">{gdd_cell}</td>
              <td class="num {_pnl_cls(avg_ret_v)}">{_fmt_pct(avg_ret_v, 2, signed=True)}</td>
              <td class="num">{_fmt_pct(_to_float(r['win_rate_pct']), 1)}</td>
              <td class="num">{_esc(r['trade_count'] if inc else '—')}</td>
              <td class="num">{_fmt_pct(_to_float(r['exposure_pct']), 1)}</td>
              <td class="num">{seg1_cell}</td>
              <td class="num">{seg2_cell}</td>
            </tr>
            """
        )

    excluded_notice_html = ""
    if excluded_statuses:
        ex_items = "".join(
            f"<li><strong>{_esc(s['group'])}</strong>（{_esc(s['category'])}）：{_esc(s['reason'])}</li>"
            for s in excluded_statuses
        )
        excluded_notice_html = f"""
        <div class="callout callout-warn">
          <strong>未纳入本次回测的策略（{len(excluded_statuses)} 组）：</strong>
          <ul>{ex_items}</ul>
        </div>
        """

    # Module 2: 10x10 Overlap Matrix Data & Clusters
    included_ids = [g for g in STRATEGY_ORDER if g in metrics_by_group and metrics_by_group[g]["included"] == "true"]
    pair_map: dict[str, dict[str, Any]] = {}
    for row in overlap_rows:
        a, b = row["left"], row["right"]
        payload = {
            "left": a,
            "right": b,
            "days_left": _to_int(row["days_left"]),
            "days_right": _to_int(row["days_right"]),
            "inter": _to_int(row["intersection_days"]),
            "union": _to_int(row["union_days"]),
            "actual": _to_float(row["actual_overlap"]),
            "random": _to_float(row["random_overlap"]),
            "diff": _to_float(row["overlap_diff"]),
            "r": _to_float(row["pearson_r"]),
            "meets": row["meets_cluster_threshold"] == "true",
            "edge": row["edge_case"],
        }
        pair_map[f"{a}|{b}"] = payload
        pair_map[f"{b}|{a}"] = {**payload, "left": b, "right": a, "days_left": payload["days_right"], "days_right": payload["days_left"]}

    # Random baseline comparison table (sorted by actual_overlap desc, top 15 + all meets_cluster_threshold)
    parsed_pairs = [
        {
            "left": row["left"],
            "right": row["right"],
            "actual": _to_float(row["actual_overlap"]),
            "random": _to_float(row["random_overlap"]),
            "diff": _to_float(row["overlap_diff"]),
            "r": _to_float(row["pearson_r"]),
            "inter": _to_int(row["intersection_days"]),
            "union": _to_int(row["union_days"]),
            "meets": row["meets_cluster_threshold"] == "true",
            "edge": row["edge_case"],
        }
        for row in overlap_rows
    ]
    valid_pairs = [p for p in parsed_pairs if p["actual"] is not None]
    valid_pairs.sort(key=lambda p: (p["actual"], p["r"] if p["r"] is not None else -2.0), reverse=True)

    # Show top 12 pairs (and ensure lowest active pair is also visible if > 12)
    display_pairs = valid_pairs[:12]
    if len(valid_pairs) > 12 and valid_pairs[-1] not in display_pairs:
        display_pairs.append(valid_pairs[-1])

    baseline_rows_html: list[str] = []
    for p in display_pairs:
        act_pct = p["actual"] * 100.0 if p["actual"] is not None else 0.0
        rnd_pct = p["random"] * 100.0 if p["random"] is not None else 0.0
        thresh_badge = '<span class="badge badge-gold">r ≥ 0.50</span>' if p["meets"] else ""
        baseline_rows_html.append(
            f"""
            <tr class="{'row-linked' if p['meets'] else ''}">
              <td><strong>{_esc(p['left'])} – {_esc(p['right'])}</strong> {thresh_badge}</td>
              <td class="num">{p['inter']} / {p['union']}</td>
              <td class="num"><strong>{_fmt_pct(act_pct, 1)}</strong></td>
              <td class="num">{_fmt_pct(rnd_pct, 1)}</td>
              <td class="num {_pnl_cls(p['diff'])}">{_fmt_pct(p['diff'] * 100.0 if p['diff'] is not None else None, 1, signed=True)}</td>
              <td class="num"><strong>{_fmt_num(p['r'], 3)}</strong></td>
              <td>
                <div class="bar-compare" title="实心=真实重合度，灰线=随机基线">
                  <div class="bar-actual" style="width:{min(100.0, max(0.0, act_pct)):.1f}%"></div>
                  <div class="bar-random-mark" style="left:{min(100.0, max(0.0, rnd_pct)):.1f}%"></div>
                </div>
              </td>
            </tr>
            """
        )

    # Cluster cards HTML
    cluster_cards_html: list[str] = []
    for c in clusters["clusters"]:
        ctype_label = {
            "active": "活跃聚类",
            "zero_exposure": "零持仓单列",
            "constant_exposure": "全持仓单列",
        }.get(c["cluster_type"], c["cluster_type"])
        member_chips = []
        for m in c["members"]:
            cat = c["member_categories"].get(m, "")
            cls = "chip-brief" if cat == CATEGORY_BRIEF else "chip-classic"
            member_chips.append(f'<span class="chip {cls}">{_esc(m)} · {_esc(cat)}</span>')

        edge_lines = []
        for e in c["internal_direct_edges"]:
            edge_lines.append(
                f"{e['left']}-{e['right']} (r={e['pearson_r']:.3f}, 重合={e['actual_overlap']*100:.1f}%)"
            )
        for e in c["transitive_only_pairs"]:
            r_txt = f"{e['pearson_r']:.3f}" if e["pearson_r"] is not None else "N/A"
            edge_lines.append(
                f"{e['left']}-{e['right']} [传递归并, r={r_txt}]"
            )
        edges_text = "；".join(edge_lines) if edge_lines else ("未曾开仓，按规则单独成类" if c["cluster_type"] == "zero_exposure" else "独立策略，与其余组 r < 0.50")

        cluster_cards_html.append(
            f"""
            <div class="cluster-card {'cluster-zero' if c['cluster_type'] == 'zero_exposure' else ''}">
              <div class="cluster-head">
                <span class="cluster-id">{_esc(c['cluster_id'])}</span>
                <span class="cluster-meta">{_esc(ctype_label)} · {c['size']} 组</span>
              </div>
              <div class="cluster-chips">{''.join(member_chips)}</div>
              <div class="cluster-edges">{_esc(edges_text)}</div>
            </div>
            """
        )

    hi_ov = clusters.get("highest_overlap_pair")
    lo_ov = clusters.get("lowest_overlap_pair")
    hi_ov_txt = (
        f"{hi_ov['left']}–{hi_ov['right']}（真实重合 {hi_ov['actual_overlap']*100:.1f}%，随机基线 {hi_ov['random_overlap']*100:.1f}%，r={hi_ov['pearson_r']:.3f}）"
        if hi_ov and hi_ov.get("pearson_r") is not None
        else "—"
    )
    lo_ov_txt = (
        f"{lo_ov['left']}–{lo_ov['right']}（真实重合 {lo_ov['actual_overlap']*100:.1f}%，随机基线 {lo_ov['random_overlap']*100:.1f}%，r={lo_ov['pearson_r']:.3f}）"
        if lo_ov and lo_ov.get("pearson_r") is not None
        else "—"
    )

    # Module 3: Price + 3 strategy holding ribbons SVG
    svg_chart_html = _build_price_ribbon_svg(
        dates=dates,
        closes=closes,
        rep_groups=rep_groups,
        holdings_map=holdings_lists,
        metrics_by_group=metrics_by_group,
        cluster_of=cluster_of,
        gold_dd=gold_dd,
    )

    # Compact offline JSON payload for interactive heatmap & price crosshair
    client_data = {
        "included_ids": included_ids,
        "categories": {g: metrics_by_group[g]["category"] for g in included_ids},
        "exposures": {g: _to_float(metrics_by_group[g]["exposure_pct"]) for g in included_ids},
        "pairs": pair_map,
        "threshold": clusters["threshold"],
        "chart": {
            "dates": dates,
            "closes": [round(x, 4) for x in closes],
            "rep_groups": rep_groups,
            "rep_bits": {g: "".join(str(b) for b in holdings_lists.get(g, [0] * len(dates))) for g in rep_groups},
            "pad_l": 128,
            "pad_r": 26,
            "pad_t": 24,
            "price_h": 250,
            "svg_w": 1040,
        },
    }
    client_json = json.dumps(client_data, ensure_ascii=False).replace("</", "<\\/")

    best_strat_str = (
        f"{best_strat['group']} ({_fmt_cny(_to_float(best_strat['net_cny']), signed=True)} 元)"
        if best_strat
        else "—"
    )
    best_strat_sub = (
        f"{best_strat['category']} · 单笔均 {_fmt_pct(_to_float(best_strat['avg_trade_return_pct']), 2, signed=True)} · {best_strat['trade_count']} 笔"
        if best_strat
        else ""
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>518880 黄金 ETF 量化策略研究报告（{_esc(mode_label)}）</title>
<style>
  :root {{
    --bg: #f8fafc;
    --surface: #ffffff;
    --ink: #0f172a;
    --muted: #64748b;
    --border: #e2e8f0;
    --gold: #b47b08;
    --gold-soft: #fef3c7;
    --brief: #0f766e;
    --brief-soft: #ccfbf1;
    --classic: #1d4ed8;
    --classic-soft: #dbeafe;
    --pos: #15803d;
    --neg: #b91c1c;
    --warn-bg: #fffbeb;
    --warn-bd: #f59e0b;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    font-size: 14px;
    line-height: 1.55;
  }}
  .page {{
    max-width: 1220px;
    margin: 0 auto;
    padding: 24px 20px 48px;
  }}
  .hero {{
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 65%, #33270d 100%);
    color: #f8fafc;
    border-radius: 14px;
    padding: 24px 28px;
    margin-bottom: 20px;
    box-shadow: 0 6px 20px rgba(15, 23, 42, 0.12);
  }}
  .hero h1 {{
    margin: 0 0 8px;
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.01em;
  }}
  .hero-meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px 18px;
    font-size: 12.5px;
    color: #cbd5e1;
  }}
  .hero-meta span strong {{ color: #fde68a; font-weight: 600; }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(215px, 1fr));
    gap: 14px;
    margin-bottom: 22px;
  }}
  .kpi-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 15px 18px;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  }}
  .kpi-label {{ font-size: 12px; color: var(--muted); margin-bottom: 4px; }}
  .kpi-val {{ font-size: 21px; font-weight: 700; color: var(--ink); }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
  .section {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 20px 22px;
    margin-bottom: 22px;
    box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
  }}
  .section-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 10px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 10px;
    margin-bottom: 14px;
  }}
  .section-head h2 {{ margin: 0; font-size: 18px; font-weight: 700; }}
  .section-sub {{ font-size: 12.5px; color: var(--muted); }}
  h3 {{ margin: 18px 0 10px; font-size: 15px; font-weight: 700; color: #1e293b; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }}
  th, td {{
    padding: 8px 9px;
    border-bottom: 1px solid var(--border);
    text-align: left;
    white-space: nowrap;
  }}
  th {{
    background: #f1f5f9;
    color: #334155;
    font-weight: 600;
    font-size: 12px;
  }}
  th.sortable {{ cursor: pointer; user-select: none; }}
  th.sortable:hover {{ background: #e2e8f0; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  tbody tr:hover {{ background: #f8fafc; }}
  tr.row-hold {{ background: #fffbeb; }}
  tr.row-hold:hover {{ background: #fef3c7; }}
  tr.row-excluded {{ opacity: 0.58; background: #f8fafc; }}
  tr.row-linked {{ background: #fefce8; }}
  .pos {{ color: var(--pos); }}
  .neg {{ color: var(--neg); }}
  .muted {{ color: var(--muted); }}
  .badge {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
  }}
  .badge-brief {{ background: var(--brief-soft); color: var(--brief); }}
  .badge-classic {{ background: var(--classic-soft); color: var(--classic); }}
  .badge-hold {{ background: var(--gold-soft); color: #92400e; }}
  .badge-gold {{ background: #fde68a; color: #78350f; margin-left: 4px; }}
  .cluster-pill {{
    display: inline-block;
    padding: 1px 7px;
    border-radius: 6px;
    background: #e2e8f0;
    color: #1e293b;
    font-size: 11.5px;
    font-weight: 600;
  }}
  .gold-dd-tag {{ color: #92400e; font-weight: 700; }}
  .gold-dd-tag small {{ display: block; font-weight: 400; color: var(--muted); font-size: 11px; }}
  .toolbar {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-bottom: 10px;
  }}
  .btn {{
    border: 1px solid #cbd5e1;
    background: #ffffff;
    color: #334155;
    padding: 5px 12px;
    border-radius: 8px;
    font-size: 12.5px;
    cursor: pointer;
    font-weight: 500;
  }}
  .btn.active {{
    background: #0f172a;
    color: #ffffff;
    border-color: #0f172a;
  }}
  .callout {{
    border-radius: 10px;
    padding: 12px 15px;
    margin-top: 12px;
    font-size: 12.8px;
  }}
  .callout-warn {{
    background: var(--warn-bg);
    border-left: 4px solid var(--warn-bd);
  }}
  .callout-info {{
    background: #f0f9ff;
    border-left: 4px solid #0284c7;
  }}
  .callout ul {{ margin: 6px 0 0 18px; padding: 0; }}
  .mod2-grid {{
    display: grid;
    grid-template-columns: minmax(340px, 1.15fr) minmax(300px, 1fr);
    gap: 20px;
    align-items: start;
  }}
  @media (max-width: 960px) {{
    .mod2-grid {{ grid-template-columns: 1fr; }}
  }}
  .heatmap-table {{
    width: auto;
    border-collapse: separate;
    border-spacing: 3px;
    font-size: 11.5px;
  }}
  .heatmap-table th {{
    background: transparent;
    border: none;
    padding: 4px 6px;
    text-align: center;
    font-weight: 700;
  }}
  .hm-cell {{
    width: 46px;
    height: 36px;
    text-align: center;
    vertical-align: middle;
    border-radius: 5px;
    border: 1px solid rgba(15, 23, 42, 0.08);
    cursor: pointer;
    font-variant-numeric: tabular-nums;
    font-weight: 600;
    transition: transform 0.08s ease;
    padding: 0;
  }}
  .hm-cell:hover {{ transform: scale(1.06); z-index: 2; position: relative; }}
  .hm-diag {{ background: #e2e8f0; color: #475569; cursor: default; }}
  .hm-linked {{ box-shadow: inset 0 0 0 2px #b45309; }}
  .hm-inspect {{
    margin-top: 10px;
    padding: 10px 12px;
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 12.5px;
    min-height: 44px;
  }}
  .cluster-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
    gap: 10px;
    margin-top: 10px;
  }}
  .cluster-card {{
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 11px 13px;
    background: #ffffff;
  }}
  .cluster-zero {{ background: #f8fafc; border-style: dashed; }}
  .cluster-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 7px;
  }}
  .cluster-id {{ font-weight: 800; font-size: 14px; color: #0f172a; }}
  .cluster-meta {{ font-size: 11.5px; color: var(--muted); }}
  .cluster-chips {{ display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 7px; }}
  .chip {{
    font-size: 11.5px;
    padding: 2px 7px;
    border-radius: 6px;
    font-weight: 600;
  }}
  .chip-brief {{ background: var(--brief-soft); color: var(--brief); }}
  .chip-classic {{ background: var(--classic-soft); color: var(--classic); }}
  .cluster-edges {{ font-size: 11.5px; color: var(--muted); line-height: 1.45; }}
  .bar-compare {{
    position: relative;
    width: 110px;
    height: 12px;
    background: #e2e8f0;
    border-radius: 6px;
    overflow: visible;
  }}
  .bar-actual {{
    height: 100%;
    background: #0f766e;
    border-radius: 6px;
  }}
  .bar-random-mark {{
    position: absolute;
    top: -3px;
    bottom: -3px;
    width: 2.5px;
    background: #dc2626;
    border-radius: 2px;
  }}
  .svg-wrap {{
    width: 100%;
    overflow-x: auto;
  }}
  .chart-tooltip {{
    margin-top: 8px;
    padding: 9px 13px;
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 12.8px;
    color: #1e293b;
  }}
  .footer {{
    text-align: center;
    font-size: 12px;
    color: var(--muted);
    margin-top: 16px;
  }}
</style>
</head>
<body>
<div class="page">
  <header class="hero">
    <h1>518880 黄金 ETF 量化策略研究报告 · {_esc(mode_label)}</h1>
    <div class="hero-meta">
      <span>回测区间：<strong>{_esc(first_date)} 至 {_esc(last_date)}</strong>（{total_bars} 个交易日）</span>
      <span>固定参数：<strong>本金 {cash:,.0f} 元 / 每次 {shares:,} 份 / 双边万三最低 5 元 / 零滑点</strong></span>
      <span>引擎：<strong>{_esc(run_info.get('engine', 'Backtrader'))}</strong></span>
      <span>聚类阈值：<strong>r ≥ {clusters['threshold']:.2f}（固定预设）</strong></span>
    </div>
  </header>

  <section class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">参与回测策略</div>
      <div class="kpi-val">{len(included_strats)} / {len(STRATEGY_ORDER)} 组</div>
      <div class="kpi-sub">活跃开仓 {clusters['active_strategies']} 组 · 零持仓 {len(clusters['zero_exposure_strategies'])} 组</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">表现最佳策略</div>
      <div class="kpi-val">{_esc(best_strat_str)}</div>
      <div class="kpi-sub">{_esc(best_strat_sub)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">买入持有 (Hold) 基准</div>
      <div class="kpi-val">{_fmt_cny(hold_net, signed=True)} 元</div>
      <div class="kpi-sub">账户最大回撤 {_fmt_pct(hold_dd, 2)} · 金价自身最大回撤 {_fmt_pct(gold_dd['max_drawdown_pct'], 2)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">去重归类总数 (r ≥ {clusters['threshold']:.2f})</div>
      <div class="kpi-val">{clusters['total_clusters']} 种</div>
      <div class="kpi-sub">活跃聚类 {clusters['active_clusters']} 种 · 零持仓单列 {clusters['zero_exposure_clusters']} 种</div>
    </div>
  </section>

  <!-- Module 1 -->
  <section class="section">
    <div class="section-head">
      <h2>一、10 组策略与买入持有 (Hold) 指标对比</h2>
      <div class="section-sub">早报灵感（S01–S06） vs 经典对照（S07–S10） vs Hold · 分段按实际买入日（entry_bar）拆分</div>
    </div>

    <h3>1.1 分组汇总对比（group_compare.csv）</h3>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>分组</th>
            <th class="num">纳入/总数</th>
            <th class="num">组均净损益(元)</th>
            <th class="num">中位净损益(元)</th>
            <th class="num">组均费用(元)</th>
            <th class="num">组均账户回撤</th>
            <th class="num">金价自身最大回撤</th>
            <th class="num">单笔均收益%</th>
            <th class="num">组均胜率</th>
            <th class="num">均交易次数</th>
            <th class="num">2014–2024 均净利/总笔数</th>
            <th class="num">2025–2026 均净利/总笔数</th>
          </tr>
        </thead>
        <tbody>
          {''.join(gc_html_rows)}
        </tbody>
      </table>
    </div>

    <h3>1.2 各组与 Hold 明细对比（strategy_metrics.csv）</h3>
    <div class="toolbar">
      <button class="btn active" data-filter="all">全部显示</button>
      <button class="btn" data-filter="brief_inspired">早报灵感 (S01–S06)</button>
      <button class="btn" data-filter="classic_control">经典对照 (S07–S10)</button>
      <span class="muted" style="margin-left:auto;font-size:12px;">点击表头「净损益」「单笔均收益%」「交易次数」可本地排序</span>
    </div>
    <div class="table-wrap">
      <table id="metrics-table">
        <thead>
          <tr>
            <th>编号</th>
            <th>分类</th>
            <th>版本/状态</th>
            <th class="num">归类</th>
            <th class="num sortable" data-sort="net">净损益(元) ⇅</th>
            <th class="num">费用(元)</th>
            <th class="num">账户最大回撤</th>
            <th class="num">金价自身最大回撤</th>
            <th class="num sortable" data-sort="avgret">单笔均收益% ⇅</th>
            <th class="num">胜率</th>
            <th class="num sortable" data-sort="trades">交易次数 ⇅</th>
            <th class="num">持仓占比</th>
            <th class="num">2014–2024（买入日）</th>
            <th class="num">2025–2026（买入日）</th>
          </tr>
        </thead>
        <tbody>
          {''.join(strat_html_rows)}
        </tbody>
      </table>
    </div>
    <div class="callout callout-info">
      <strong>口径说明：</strong>固定每次买 {shares:,} 份，后期金价抬升会放大单笔绝对金额，故须结合「单笔均收益%」「胜率」「交易次数」及 2014–2024 / 2025–2026 分段综合评估。
      Hold 为首日买入持有至末日，按买入日拆分其 1 笔交易全部归入首段；参考标的价格区间涨跌幅：全区间 {_fmt_pct(gold_dd['total_price_return_pct'], 2, signed=True)}，2014–2024 {_fmt_pct(gold_dd['seg1_price_return_pct'], 2, signed=True)}，2025–2026 {_fmt_pct(gold_dd['seg2_price_return_pct'], 2, signed=True)}。全历史均已使用，未留样本外。
    </div>
    {excluded_notice_html}
  </section>

  <!-- Module 2 -->
  <section class="section">
    <div class="section-head">
      <h2>二、持仓重合度热力图、随机基线与 r ≥ {clusters['threshold']:.2f} 归类</h2>
      <div class="section-sub">基于 {total_bars} 日 0/1 实际持仓矩阵 · 传递闭包连通分量归类（A像B、B像C 则三者归为一种）</div>
    </div>

    <div class="mod2-grid">
      <div>
        <div class="toolbar">
          <button class="btn active" data-hm="actual">真实重合度</button>
          <button class="btn" data-hm="diff">超额重合 (真实−随机)</button>
          <button class="btn" data-hm="r">皮尔逊 r</button>
        </div>
        <div class="table-wrap" id="heatmap-container"></div>
        <div class="hm-inspect" id="hm-inspect">点击或悬停矩阵任意单元格，查看真实重合度、随机基线与相关系数 r 明细（橙色边框表示 r ≥ {clusters['threshold']:.2f}）。</div>
      </div>

      <div>
        <h3 style="margin-top:0;">2.1 归类结果：共 {clusters['total_clusters']} 种（r ≥ {clusters['threshold']:.2f}）</h3>
        <div class="callout callout-info" style="margin-top:0;margin-bottom:10px;">
          <div><strong>持仓重合度最高：</strong>{_esc(hi_ov_txt)}</div>
          <div><strong>持仓重合度最低：</strong>{_esc(lo_ov_txt)}</div>
          <div class="muted" style="font-size:11.5px;margin-top:3px;">注：仅客观描述持仓重合度高低，不将最低重合度过度解读为“逻辑最独立”；零持仓策略按规则单独成类。</div>
        </div>
        <div class="cluster-grid">
          {''.join(cluster_cards_html)}
        </div>
      </div>
    </div>

    <h3>2.2 随机基线对比（overlap_baseline.csv 关键配对，红线 = 随机基线 pA·pB/(pA+pB−pA·pB)）</h3>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>策略对</th>
            <th class="num">共持 / 任一持天数</th>
            <th class="num">真实重合度</th>
            <th class="num">随机重合度</th>
            <th class="num">差值(真实−随机)</th>
            <th class="num">皮尔逊 r</th>
            <th>真实 vs 随机基线</th>
          </tr>
        </thead>
        <tbody>
          {''.join(baseline_rows_html) if baseline_rows_html else '<tr><td colspan="7" class="muted">无有效策略配对</td></tr>'}
        </tbody>
      </table>
    </div>
  </section>

  <!-- Module 3 -->
  <section class="section">
    <div class="section-head">
      <h2>三、金价走势与 3 个最具代表性策略持仓色带</h2>
      <div class="section-sub">{_esc(rep_reason)}</div>
    </div>
    {svg_chart_html}
  </section>

  <footer class="footer">
    纯本地离线报告（零外网 CDN）· 数据来源：run_bt.py 回测结果与 engine 统计文件 · 全历史研究无样本外留出
  </footer>
</div>

<script>
(function() {{
  const DATA = {client_json};

  // --- Module 1: Table filtering & sorting ---
  const tbody = document.querySelector('#metrics-table tbody');
  const filterBtns = document.querySelectorAll('[data-filter]');
  filterBtns.forEach(btn => {{
    btn.addEventListener('click', () => {{
      filterBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const f = btn.dataset.filter;
      Array.from(tbody.rows).forEach(tr => {{
        const b = tr.dataset.bucket;
        tr.style.display = (f === 'all' || b === f || b === 'benchmark_hold') ? '' : 'none';
      }});
    }});
  }});

  let sortState = {{ key: null, dir: -1 }};
  document.querySelectorAll('#metrics-table th.sortable').forEach(th => {{
    th.addEventListener('click', () => {{
      const key = th.dataset.sort;
      sortState.dir = (sortState.key === key) ? -sortState.dir : -1;
      sortState.key = key;
      const rows = Array.from(tbody.rows);
      const holdRows = rows.filter(r => r.dataset.bucket === 'benchmark_hold');
      const stratRows = rows.filter(r => r.dataset.bucket !== 'benchmark_hold');
      stratRows.sort((a, b) => (parseFloat(a.dataset[key]) - parseFloat(b.dataset[key])) * sortState.dir);
      [...stratRows, ...holdRows].forEach(r => tbody.appendChild(r));
    }});
  }});

  // --- Module 2: 10x10 Heatmap ---
  let hmMode = 'actual';
  const hmContainer = document.getElementById('heatmap-container');
  const hmInspect = document.getElementById('hm-inspect');

  function colorFor(mode, val) {{
    if (val === null || val === undefined) return {{ bg: '#f1f5f9', fg: '#94a3b8' }};
    if (mode === 'actual') {{
      const t = Math.max(0, Math.min(1, val));
      const r = Math.round(240 - t * 225);
      const g = Math.round(253 - t * 135);
      const b = Math.round(250 - t * 140);
      return {{ bg: `rgb(${{r}},${{g}},${{b}})`, fg: t > 0.55 ? '#ffffff' : '#0f172a' }};
    }}
    if (mode === 'diff') {{
      const t = Math.max(-0.5, Math.min(0.5, val)) / 0.5;
      if (t >= 0) {{
        const r = Math.round(248 - t * 210);
        const g = Math.round(250 - t * 110);
        const b = Math.round(252 - t * 150);
        return {{ bg: `rgb(${{r}},${{g}},${{b}})`, fg: t > 0.65 ? '#ffffff' : '#0f172a' }};
      }} else {{
        const a = -t;
        const r = Math.round(254 - a * 30);
        const g = Math.round(242 - a * 150);
        const b = Math.round(242 - a * 150);
        return {{ bg: `rgb(${{r}},${{g}},${{b}})`, fg: a > 0.65 ? '#ffffff' : '#0f172a' }};
      }}
    }}
    // pearson r
    const t = Math.max(-1, Math.min(1, val));
    if (t >= 0) {{
      const r = Math.round(254 - t * 74);
      const g = Math.round(249 - t * 126);
      const b = Math.round(195 - t * 187);
      return {{ bg: `rgb(${{r}},${{g}},${{b}})`, fg: t > 0.62 ? '#ffffff' : '#0f172a' }};
    }} else {{
      const a = -t;
      const r = Math.round(239 - a * 180);
      const g = Math.round(246 - a * 120);
      const b = Math.round(255 - a * 40);
      return {{ bg: `rgb(${{r}},${{g}},${{b}})`, fg: a > 0.65 ? '#ffffff' : '#0f172a' }};
    }}
  }}

  function fmtCell(mode, val) {{
    if (val === null || val === undefined) return '—';
    if (mode === 'r') return val.toFixed(2);
    if (mode === 'diff') return (val >= 0 ? '+' : '') + (val * 100).toFixed(0) + '%';
    return (val * 100).toFixed(0) + '%';
  }}

  function inspectPair(a, b) {{
    const p = DATA.pairs[a + '|' + b];
    if (!p) return;
    const act = p.actual !== null ? (p.actual * 100).toFixed(2) + '%' : 'N/A';
    const rnd = p.random !== null ? (p.random * 100).toFixed(2) + '%' : 'N/A';
    const dif = p.diff !== null ? ((p.diff >= 0 ? '+' : '') + (p.diff * 100).toFixed(2) + '%') : 'N/A';
    const rv = p.r !== null ? p.r.toFixed(4) : 'N/A（恒定持仓）';
    const tag = p.meets ? '<span class="badge badge-gold">r ≥ ' + DATA.threshold.toFixed(2) + ' 同类边</span>' : '';
    hmInspect.innerHTML =
      `<strong>${{a}}（${{DATA.categories[a]}}） × ${{b}}（${{DATA.categories[b]}}）</strong> ${{tag}}<br>` +
      `共持 / 任一持：<strong>${{p.inter}} / ${{p.union}}</strong> 天 · 真实重合度 <strong>${{act}}</strong> · 随机基线 <strong>${{rnd}}</strong> · 差值 <strong>${{dif}}</strong> · 皮尔逊 r = <strong>${{rv}}</strong>`;
  }}

  function renderHeatmap() {{
    const ids = DATA.included_ids;
    let html = '<table class="heatmap-table"><thead><tr><th></th>';
    ids.forEach(id => {{ html += `<th>${{id}}</th>`; }});
    html += '</tr></thead><tbody>';
    ids.forEach(rId => {{
      html += `<tr><th>${{rId}}</th>`;
      ids.forEach(cId => {{
        if (rId === cId) {{
          const exp = DATA.exposures[rId];
          html += `<td class="hm-cell hm-diag" title="${{rId}} 持仓占比 ${{exp !== null ? exp.toFixed(1) + '%' : '—'}}">${{exp !== null ? exp.toFixed(0) + '%' : '—'}}</td>`;
        }} else {{
          const p = DATA.pairs[rId + '|' + cId];
          const val = p ? p[hmMode] : null;
          const col = colorFor(hmMode, val);
          const linked = p && p.meets ? ' hm-linked' : '';
          html += `<td class="hm-cell${{linked}}" data-a="${{rId}}" data-b="${{cId}}" style="background:${{col.bg}};color:${{col.fg}}">${{fmtCell(hmMode, val)}}</td>`;
        }}
      }});
      html += '</tr>';
    }});
    html += '</tbody></table>';
    hmContainer.innerHTML = html;
    hmContainer.querySelectorAll('.hm-cell[data-a]').forEach(td => {{
      td.addEventListener('mouseenter', () => inspectPair(td.dataset.a, td.dataset.b));
      td.addEventListener('click', () => inspectPair(td.dataset.a, td.dataset.b));
    }});
  }}

  document.querySelectorAll('[data-hm]').forEach(btn => {{
    btn.addEventListener('click', () => {{
      document.querySelectorAll('[data-hm]').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      hmMode = btn.dataset.hm;
      renderHeatmap();
    }});
  }});
  renderHeatmap();

  // --- Module 3: Offline SVG Crosshair ---
  const svg = document.getElementById('price-ribbon-svg');
  const hit = document.getElementById('svg-hit');
  const crosshair = document.getElementById('svg-crosshair');
  const dot = document.getElementById('svg-dot');
  const tooltip = document.getElementById('chart-tooltip');
  const C = DATA.chart;
  if (svg && hit && C.dates.length >= 2) {{
    const minC = Math.min(...C.closes);
    const maxC = Math.max(...C.closes);
    const spanC = Math.max(maxC - minC, 1e-6);
    const yLo = minC - spanC * 0.06;
    const yHi = maxC + spanC * 0.08;
    const plotW = C.svg_w - C.pad_l - C.pad_r;
    const n = C.dates.length;

    hit.addEventListener('mousemove', (ev) => {{
      const rect = svg.getBoundingClientRect();
      const svgX = (ev.clientX - rect.left) / rect.width * C.svg_w;
      const ratio = Math.max(0, Math.min(1, (svgX - C.pad_l) / plotW));
      const idx = Math.round(ratio * (n - 1));
      const cx = C.pad_l + (idx / (n - 1)) * plotW;
      const px = C.closes[idx];
      const cy = C.pad_t + C.price_h - ((px - yLo) / (yHi - yLo)) * C.price_h;
      crosshair.setAttribute('x1', cx.toFixed(1));
      crosshair.setAttribute('x2', cx.toFixed(1));
      crosshair.setAttribute('visibility', 'visible');
      dot.setAttribute('cx', cx.toFixed(1));
      dot.setAttribute('cy', cy.toFixed(1));
      dot.setAttribute('visibility', 'visible');

      const states = C.rep_groups.map(g => {{
        const held = (C.rep_bits[g] && C.rep_bits[g][idx] === '1');
        return `<strong>${{g}}</strong>: <span class="${{held ? 'pos' : 'muted'}}">${{held ? '持仓' : '空仓'}}</span>`;
      }}).join(' &nbsp;|&nbsp; ');
      tooltip.innerHTML = `日期：<strong>${{C.dates[idx]}}</strong> &nbsp;|&nbsp; 518880 收盘价：<strong>${{px.toFixed(4)}}</strong> 元 &nbsp;|&nbsp; ${{states}}`;
    }});
    hit.addEventListener('mouseleave', () => {{
      crosshair.setAttribute('visibility', 'hidden');
      dot.setAttribute('visibility', 'hidden');
    }});
  }}
}})();
</script>
</body>
</html>
"""

    report_path = out_dir / "report.html"
    report_path.write_text(html_doc, encoding="utf-8")
    return report_path


def _pnl_cls(val: float | None) -> str:
    if val is None:
        return ""
    if val > 0:
        return "pos"
    if val < 0:
        return "neg"
    return ""
