"""Unified CLI entrypoint for the Gold ETF backtest, analytics, and reporting pipeline."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running either via `python -m engine.pipeline` or `python engine/pipeline.py`
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from engine.analytics import compute_all_analytics
from engine.config import (
    DEFAULT_AUDIT_REVIEW,
    DEFAULT_FINAL_OUT,
    DEFAULT_INITIAL_OUT,
    DEFAULT_PRICES_CSV,
    INITIAL_CASH,
    PROJECT_ROOT,
    SHARES_PER_TRADE,
    SMOKE_INPUTS_DIR,
    SMOKE_OUT_DIR,
    SMOKE_PRICES_CSV,
    STRATEGY_ORDER,
    TIMEFRAME,
    WARMUP_OFFICIAL,
    WARMUP_SMOKE,
)
from engine.make_smoke_data import write_smoke_fixtures
from engine.report import generate_report_html
from engine.runner import load_price_dates, resolve_signals, run_backtrader
from engine.summary import generate_summary_md


def run_pipeline(
    mode: str,
    prices_csv: Path | None = None,
    strategies_root: Path | None = None,
    out_dir: Path | None = None,
    audit_review: Path | None = None,
    warmup: int | None = None,
    clean: bool = False,
    with_report: bool | None = None,
    with_summary: bool | None = None,
    rep_override: list[str] | None = None,
) -> dict[str, Path]:
    """Execute Backtrader -> analytics -> report.html / summary.md for smoke/initial/final."""
    if mode not in ("smoke", "initial", "final"):
        raise ValueError(f"Unsupported mode: {mode}")

    if mode == "smoke":
        write_smoke_fixtures()
        prices_csv = prices_csv or SMOKE_PRICES_CSV
        strategies_root = strategies_root or SMOKE_INPUTS_DIR
        out_dir = out_dir or SMOKE_OUT_DIR
        warmup = WARMUP_SMOKE if warmup is None else warmup
        if with_report is None:
            with_report = True
        if with_summary is None:
            with_summary = True
        mode_label = "假数据自测 (smoke)"
    elif mode == "initial":
        prices_csv = prices_csv or DEFAULT_PRICES_CSV
        strategies_root = strategies_root or PROJECT_ROOT
        out_dir = out_dir or DEFAULT_INITIAL_OUT
        warmup = WARMUP_OFFICIAL if warmup is None else warmup
        if with_report is None:
            with_report = True
        if with_summary is None:
            with_summary = False
        mode_label = "初测报告 (initial)"
    else:
        prices_csv = prices_csv or DEFAULT_PRICES_CSV
        strategies_root = strategies_root or PROJECT_ROOT
        out_dir = out_dir or DEFAULT_FINAL_OUT
        audit_review = audit_review or DEFAULT_AUDIT_REVIEW
        warmup = WARMUP_OFFICIAL if warmup is None else warmup
        if with_report is None:
            with_report = True
        if with_summary is None:
            with_summary = True
        mode_label = "终测报告 (final)"

    expected_dates = load_price_dates(prices_csv, warmup=warmup)
    signal_paths, statuses = resolve_signals(
        mode=mode,
        strategies_root=strategies_root,
        expected_dates=expected_dates,
        audit_review_path=audit_review,
        groups=STRATEGY_ORDER,
    )

    print(
        f"[engine] mode={mode} | warmup={warmup} | bars={len(expected_dates)} | "
        f"selected={len(signal_paths)}/{len(STRATEGY_ORDER)}"
    )
    bt_proc = run_backtrader(
        prices_csv=prices_csv,
        signal_paths=signal_paths,
        out_dir=out_dir,
        warmup=warmup,
        cash=INITIAL_CASH,
        shares=SHARES_PER_TRADE,
        timeframe=TIMEFRAME,
        clean=clean,
    )
    if bt_proc.stdout.strip():
        print("[backtrader]\n" + bt_proc.stdout.strip())

    analytics_res = compute_all_analytics(
        out_dir=out_dir,
        prices_csv=prices_csv,
        statuses=statuses,
    )

    outputs: dict[str, Path] = {
        "out_dir": out_dir,
        "status_csv": analytics_res["status_csv"],
        "strategy_metrics_csv": analytics_res["strategy_metrics_csv"],
        "group_compare_csv": analytics_res["group_compare_csv"],
        "overlap_baseline_csv": analytics_res["overlap_baseline_csv"],
        "clusters_json": analytics_res["clusters_json"],
    }

    if with_report:
        outputs["report_html"] = generate_report_html(
            out_dir=out_dir,
            prices_csv=prices_csv,
            rep_override=rep_override,
            mode_label=mode_label,
        )

    if with_summary:
        outputs["summary_md"] = generate_summary_md(
            out_dir=out_dir,
            title_suffix=mode_label,
        )

    print(f"[engine] completed -> {out_dir}")
    for key, path in outputs.items():
        if key != "out_dir":
            print(f"  - {key}: {path}")
    return outputs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="518880 Gold ETF Backtrader + Analytics + Offline Report Pipeline"
    )
    parser.add_argument(
        "mode",
        choices=["smoke", "initial", "final"],
        help="Execution mode: smoke (--warmup 1), initial (--warmup 120), final (--warmup 120 + audit/review.md)",
    )
    parser.add_argument("--prices", type=Path, default=None, help="Override prices CSV path")
    parser.add_argument(
        "--strategies-root",
        type=Path,
        default=None,
        help="Override root directory containing S01..S10 folders",
    )
    parser.add_argument("--out", type=Path, default=None, help="Override output directory")
    parser.add_argument(
        "--audit-review",
        type=Path,
        default=None,
        help="Override audit/review.md path (used in final mode)",
    )
    parser.add_argument("--warmup", type=int, default=None, help="Override warmup bar count")
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Clear a default reruns directory before running Backtrader",
    )
    parser.add_argument(
        "--no-report",
        action="store_true",
        help="Skip report.html generation",
    )
    parser.add_argument(
        "--with-summary",
        action="store_true",
        help="Force summary.md generation (default on for final and smoke)",
    )
    parser.add_argument(
        "--no-summary",
        action="store_true",
        help="Skip summary.md generation",
    )
    parser.add_argument(
        "--rep",
        type=str,
        default=None,
        help="Comma-separated 3 representative strategies for price ribbon chart (e.g. S01,S07,S08)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    with_report = False if args.no_report else None
    if args.no_summary:
        with_summary = False
    elif args.with_summary:
        with_summary = True
    else:
        with_summary = None

    rep_override = [x.strip() for x in args.rep.split(",") if x.strip()] if args.rep else None

    run_pipeline(
        mode=args.mode,
        prices_csv=args.prices,
        strategies_root=args.strategies_root,
        out_dir=args.out,
        audit_review=args.audit_review,
        warmup=args.warmup,
        clean=args.clean,
        with_report=with_report,
        with_summary=with_summary,
        rep_override=rep_override,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
