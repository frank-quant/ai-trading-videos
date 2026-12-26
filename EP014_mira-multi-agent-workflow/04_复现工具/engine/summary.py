"""Data-driven one-page summary.md generator (reads strictly from CSV/JSON outputs)."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from engine.config import BENCHMARK_GROUP, CATEGORY_BRIEF, CATEGORY_CLASSIC


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _f(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _i(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _cny(val: float | None, signed: bool = True) -> str:
    if val is None:
        return "—"
    return f"{val:+,.2f} 元" if signed else f"{val:,.2f} 元"


def _pct(val: float | None, digits: int = 2, signed: bool = False) -> str:
    if val is None:
        return "—"
    return f"{val:+.{digits}f}%" if signed else f"{val:.{digits}f}%"


def generate_summary_md(out_dir: Path, title_suffix: str = "终测总结") -> Path:
    """Generate a concise, strictly data-grounded summary.md answering RULES.md's 3 questions."""
    run_info = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
    clusters = json.loads((out_dir / "clusters.json").read_text(encoding="utf-8"))
    status_rows = _read_csv(out_dir / "status.csv")
    metrics_rows = _read_csv(out_dir / "strategy_metrics.csv")
    gc_rows = _read_csv(out_dir / "group_compare.csv")

    gc_map = {r["bucket_id"]: r for r in gc_rows}
    metrics_map = {r["group"]: r for r in metrics_rows}
    gold_dd = clusters["gold_price_benchmark"]

    included_strats = [
        r for r in metrics_rows if r["group"] != BENCHMARK_GROUP and r["included"] == "true"
    ]
    excluded_strats = [r for r in status_rows if r["included_in_backtest"] != "true"]
    hold_row = metrics_map.get(BENCHMARK_GROUP, {})

    brief_gc = gc_map.get("brief_inspired", {})
    classic_gc = gc_map.get("classic_control", {})
    hold_gc = gc_map.get("benchmark_hold", {})

    # Classify strategies for Q1 (who works across both periods vs relies on 2025-2026 rally)
    both_seg_positive: list[str] = []
    rally_dependent: list[str] = []
    negative_or_zero: list[str] = []

    for r in sorted(included_strats, key=lambda x: _f(x["net_cny"]) or -1e18, reverse=True):
        g = r["group"]
        cat = r["category"]
        net = _f(r["net_cny"]) or 0.0
        trades = _i(r["trade_count"]) or 0
        s1_net = _f(r["seg_2014_2024_net_cny"]) or 0.0
        s2_net = _f(r["seg_2025_2026_net_cny"]) or 0.0
        s1_tr = _i(r["seg_2014_2024_trades"]) or 0
        s2_tr = _i(r["seg_2025_2026_trades"]) or 0
        avg_ret = _f(r["avg_trade_return_pct"])
        wr = _f(r["win_rate_pct"])

        tag = (
            f"**{g}**（{cat}，净损益 {_cny(net)}，单笔均 {_pct(avg_ret, 2, True)}，"
            f"胜率 {_pct(wr, 1)}，共 {trades} 笔；14–24段 {_cny(s1_net)}/{s1_tr}笔，25–26段 {_cny(s2_net)}/{s2_tr}笔）"
        )
        if trades == 0 or net <= 0:
            negative_or_zero.append(tag)
        elif s1_net > 0 and s2_net > 0:
            both_seg_positive.append(tag)
        elif s2_net > 0 and (s1_net <= 0 or s2_net / max(net, 1e-9) >= 0.70):
            rally_dependent.append(tag)
        else:
            both_seg_positive.append(tag)

    # Question 3: Keep for OOS validation vs Discard
    keep_list: list[str] = []
    watch_list: list[str] = []
    drop_list: list[str] = []

    for r in sorted(included_strats, key=lambda x: _f(x["net_cny"]) or -1e18, reverse=True):
        g = r["group"]
        cat = r["category"]
        net = _f(r["net_cny"]) or 0.0
        trades = _i(r["trade_count"]) or 0
        avg_ret = _f(r["avg_trade_return_pct"])
        s1_net = _f(r["seg_2014_2024_net_cny"]) or 0.0
        s2_net = _f(r["seg_2025_2026_net_cny"]) or 0.0
        sample_note = f"样本偏少（仅 {trades} 笔）" if trades < 10 else f"共 {trades} 笔"

        if trades == 0:
            drop_list.append(f"**{g}**（{cat}，全程 0 笔交易未触发信号）")
        elif net <= 0 or (avg_ret is not None and avg_ret <= 0):
            drop_list.append(
                f"**{g}**（{cat}，净损益 {_cny(net)}、单笔均 {_pct(avg_ret, 2, True)}，{sample_note}，费用后无正向优势）"
            )
        elif trades >= 10 and s1_net > 0 and s2_net >= 0:
            keep_list.append(
                f"**{g}**（{cat}，净损益 {_cny(net)}、单笔均 {_pct(avg_ret, 2, True)}，{sample_note}，两段均未失灵）"
            )
        else:
            watch_list.append(
                f"**{g}**（{cat}，净损益 {_cny(net)}、单笔均 {_pct(avg_ret, 2, True)}，{sample_note}；14–24段 {_cny(s1_net)}，25–26段 {_cny(s2_net)}）"
            )

    # Cluster summary text
    cluster_lines: list[str] = []
    for c in clusters["clusters"]:
        members_str = "、".join(c["members"])
        if c["cluster_type"] == "zero_exposure":
            cluster_lines.append(f"- **{c['cluster_id']}**：{members_str}（零持仓，按规则单独成类）")
        elif c["size"] == 1:
            cluster_lines.append(f"- **{c['cluster_id']}**：{members_str}（独立活跃策略，与其余组 r < {clusters['threshold']:.2f}）")
        else:
            direct_desc = "；".join(
                f"{e['left']}-{e['right']} r={e['pearson_r']:.3f}"
                for e in c["internal_direct_edges"]
            )
            trans_desc = (
                "；传递归并："
                + "、".join(f"{e['left']}-{e['right']}" for e in c["transitive_only_pairs"])
                if c["transitive_only_pairs"]
                else ""
            )
            cluster_lines.append(
                f"- **{c['cluster_id']}**（{c['size']} 组）：{members_str}（{direct_desc}{trans_desc}）"
            )

    hi_ov = clusters.get("highest_overlap_pair")
    lo_ov = clusters.get("lowest_overlap_pair")
    hi_ov_str = (
        f"**{hi_ov['left']}–{hi_ov['right']}**（真实重合度 {hi_ov['actual_overlap']*100:.1f}%，随机基线 {hi_ov['random_overlap']*100:.1f}%，超额 {(hi_ov['overlap_diff']*100):+.1f}%，r={hi_ov['pearson_r']:.3f}）"
        if hi_ov and hi_ov.get("pearson_r") is not None
        else "无"
    )
    lo_ov_str = (
        f"**{lo_ov['left']}–{lo_ov['right']}**（真实重合度 {lo_ov['actual_overlap']*100:.1f}%，随机基线 {lo_ov['random_overlap']*100:.1f}%，超额 {(lo_ov['overlap_diff']*100):+.1f}%，r={lo_ov['pearson_r']:.3f}）"
        if lo_ov and lo_ov.get("pearson_r") is not None
        else "无"
    )

    excluded_line = (
        "；未纳入组别：" + "、".join(f"{r['group']}({r['audit_status']})" for r in excluded_strats)
        if excluded_strats
        else "（全部 10 组均已纳入）"
    )

    lines: list[str] = [
        f"# 518880 黄金 ETF 量化研究一页总结（{title_suffix}）",
        "",
        f"> **研究口径**：区间 `{run_info['first']}` 至 `{run_info['last']}`（{run_info['bars']} 个交易日），"
        f"本金 {float(run_info['cash']):,.0f} 元、每次固定买 {int(run_info['shares']):,} 份、双边万三最低 5 元、零滑点。"
        f"参与策略 {len(included_strats)}/10 组{excluded_line}。**注：全部历史数据均已用于本次研究，未留样本外。**",
        "",
        "## 1. 早报灵感（S01–S06） vs 经典对照（S07–S10） vs 买入持有（Hold）",
        "",
        "| 分组 | 纳入/活跃 | 组均净损益 | 组均账户回撤 | 金价自身最大回撤 | 单笔均收益% | 组均胜率 | 均交易笔数 | 2014–2024 均净利(总笔) | 2025–2026 均净利(总笔) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| 早报灵感组 (S01–S06) | {brief_gc.get('included_members',0)}/{brief_gc.get('active_members',0)} | {_cny(_f(brief_gc.get('avg_net_cny')))} | {_pct(_f(brief_gc.get('avg_max_drawdown_pct')))} | — | {_pct(_f(brief_gc.get('avg_trade_return_pct')), 2, True)} | {_pct(_f(brief_gc.get('avg_win_rate_pct')), 1)} | {brief_gc.get('avg_trade_count','—')} | {_cny(_f(brief_gc.get('avg_seg_2014_2024_net_cny')))} ({brief_gc.get('total_seg_2014_2024_trades',0)}) | {_cny(_f(brief_gc.get('avg_seg_2025_2026_net_cny')))} ({brief_gc.get('total_seg_2025_2026_trades',0)}) |",
        f"| 经典对照组 (S07–S10) | {classic_gc.get('included_members',0)}/{classic_gc.get('active_members',0)} | {_cny(_f(classic_gc.get('avg_net_cny')))} | {_pct(_f(classic_gc.get('avg_max_drawdown_pct')))} | — | {_pct(_f(classic_gc.get('avg_trade_return_pct')), 2, True)} | {_pct(_f(classic_gc.get('avg_win_rate_pct')), 1)} | {classic_gc.get('avg_trade_count','—')} | {_cny(_f(classic_gc.get('avg_seg_2014_2024_net_cny')))} ({classic_gc.get('total_seg_2014_2024_trades',0)}) | {_cny(_f(classic_gc.get('avg_seg_2025_2026_net_cny')))} ({classic_gc.get('total_seg_2025_2026_trades',0)}) |",
        f"| 买入持有 (Hold) | 1/1 | {_cny(_f(hold_row.get('net_cny')))} | {_pct(_f(hold_row.get('max_drawdown_pct')))} | **{_pct(gold_dd['max_drawdown_pct'])}** | {_pct(_f(hold_row.get('avg_trade_return_pct')), 2, True)} | {_pct(_f(hold_row.get('win_rate_pct')), 1)} | {hold_row.get('trade_count','1')} | {_cny(_f(hold_row.get('seg_2014_2024_net_cny')))} ({hold_row.get('seg_2014_2024_trades',1)}) | {_cny(_f(hold_row.get('seg_2025_2026_net_cny')))} ({hold_row.get('seg_2025_2026_trades',0)}) |",
        "",
        f"- **基准提示**：Hold 账户最大回撤 {_pct(_f(hold_row.get('max_drawdown_pct')))}，同期 518880 金价自身最大回撤 **{_pct(gold_dd['max_drawdown_pct'])}**（`{gold_dd['peak_date']}` 至 `{gold_dd['trough_date']}`），区间价格涨幅 {_pct(gold_dd['total_price_return_pct'], 2, True)}。",
        f"- **跨段稳健/正向表现**：{'；'.join(both_seg_positive) if both_seg_positive else '无'}。",
        f"- **主要依赖 2025–2026 单段行情**：{'；'.join(rally_dependent) if rally_dependent else '无'}。",
        f"- **净利为负或未开仓**：{'；'.join(negative_or_zero) if negative_or_zero else '无'}。",
        "",
        f"## 2. 持仓重合度与去重归类（固定阈值 r ≥ {clusters['threshold']:.2f}）",
        "",
        f"- **归类结论**：参与回测的 {clusters['total_strategies']} 个策略按 {clusters['total_bars']} 日 0/1 实际持仓相关系数 `r ≥ {clusters['threshold']:.2f}` 传递闭包归类后，**真正归为 {clusters['total_clusters']} 种**（其中活跃聚类 {clusters['active_clusters']} 种，零持仓单列 {clusters['zero_exposure_clusters']} 种；跨策略达到阈值的直接连边共 {clusters['edges_above_threshold_count']} 条）。",
        f"- **持仓重合度最高**：{hi_ov_str}。",
        f"- **持仓重合度最低**：{lo_ov_str}（仅说明持仓时点重合度最低，不将其过度解读为“逻辑最独立”）。",
        *cluster_lines,
        "",
        "## 3. 后续决策：样本外验证 vs 直接放弃",
        "",
        "- **建议继续样本外验证**：" + ("；".join(keep_list) + "。" if keep_list else "当前尚无同时满足样本量 ≥ 10 笔且跨段稳健正向的策略。"),
        "- **谨慎观察（样本偏少或高度依赖单段行情）**：" + ("；".join(watch_list) + "。" if watch_list else "无。"),
        "- **建议直接放弃**：" + ("；".join(drop_list) + "。" if drop_list else "无。"),
        "- **风险声明**：上述结论基于全部历史数据回测得出，**未保留样本外区间**；交易笔数较少（< 10 笔）的策略统计显著性有限，切勿直接按历史净损益外推实盘表现。",
        "",
    ]

    out_path = out_dir / "summary.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
