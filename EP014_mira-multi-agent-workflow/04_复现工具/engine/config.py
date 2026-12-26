"""Fixed configuration and metadata for the Gold ETF quant engine."""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = PROJECT_ROOT / "engine"
BACKTEST_DIR = PROJECT_ROOT
BACKTEST_PYTHON = Path(sys.executable)
BACKTEST_SCRIPT = BACKTEST_DIR / "run_bt.py"

DEFAULT_PRICES_CSV = PROJECT_ROOT / "data" / "518880_daily.csv"
DEFAULT_AUDIT_REVIEW = PROJECT_ROOT.parent / "03_执行结果/03_审核与修订/独立审核.md"

RERUNS = PROJECT_ROOT / "reruns"
DEFAULT_INITIAL_OUT = RERUNS / "initial"
DEFAULT_FINAL_OUT = RERUNS / "final"
SMOKE_DIR = RERUNS / "smoke_test"
SMOKE_INPUTS_DIR = SMOKE_DIR / "inputs"
SMOKE_PRICES_CSV = SMOKE_INPUTS_DIR / "prices.csv"
SMOKE_OUT_DIR = RERUNS / "smoke"

# Fixed Backtrader parameters per RULES.md Section 4
TIMEFRAME = "1d"
INITIAL_CASH = 200000.0
SHARES_PER_TRADE = 10000
WARMUP_OFFICIAL = 120
WARMUP_SMOKE = 1

# Fixed clustering correlation threshold per RULES.md Section 4 (never tuned post-hoc)
CLUSTER_CORR_THRESHOLD = 0.50

# Period split boundary (by buy fill date `entry_bar`)
SEG1_LABEL = "2014-2024"
SEG1_END_DATE = "2024-12-31"
SEG2_LABEL = "2025-2026"
SEG2_START_DATE = "2025-01-01"

BENCHMARK_GROUP = "Hold"
CATEGORY_BRIEF = "早报灵感"
CATEGORY_CLASSIC = "经典对照"
CATEGORY_BENCHMARK = "买入持有"


@dataclass(frozen=True)
class StrategySpec:
    group: str
    category: str
    bucket_id: str
    default_label: str


STRATEGY_SPECS: tuple[StrategySpec, ...] = (
    StrategySpec("S01", CATEGORY_BRIEF, "brief_inspired", "早报灵感 S01"),
    StrategySpec("S02", CATEGORY_BRIEF, "brief_inspired", "早报灵感 S02"),
    StrategySpec("S03", CATEGORY_BRIEF, "brief_inspired", "早报灵感 S03"),
    StrategySpec("S04", CATEGORY_BRIEF, "brief_inspired", "早报灵感 S04"),
    StrategySpec("S05", CATEGORY_BRIEF, "brief_inspired", "早报灵感 S05"),
    StrategySpec("S06", CATEGORY_BRIEF, "brief_inspired", "早报灵感 S06"),
    StrategySpec("S07", CATEGORY_CLASSIC, "classic_control", "双均线趋势跟随"),
    StrategySpec("S08", CATEGORY_CLASSIC, "classic_control", "布林带均值回归"),
    StrategySpec("S09", CATEGORY_CLASSIC, "classic_control", "假跌破反转"),
    StrategySpec("S10", CATEGORY_CLASSIC, "classic_control", "日历与时段效应"),
)

STRATEGY_SPEC_MAP: dict[str, StrategySpec] = {s.group: s for s in STRATEGY_SPECS}
STRATEGY_ORDER: list[str] = [s.group for s in STRATEGY_SPECS]

BUCKET_SPECS: tuple[tuple[str, str, list[str]], ...] = (
    ("brief_inspired", "早报灵感组 (S01-S06)", ["S01", "S02", "S03", "S04", "S05", "S06"]),
    ("classic_control", "经典对照组 (S07-S10)", ["S07", "S08", "S09", "S10"]),
    ("benchmark_hold", "买入持有 (Hold)", [BENCHMARK_GROUP]),
)
