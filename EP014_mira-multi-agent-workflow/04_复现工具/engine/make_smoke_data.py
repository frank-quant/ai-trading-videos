"""Generate synthetic OHLCV bars (spanning 2024 & 2025) and fake signals in engine/smoke_test/."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from engine.config import SMOKE_INPUTS_DIR, SMOKE_PRICES_CSV

# 20 synthetic trading days: 1 warmup bar (2024-12-16) + 19 test bars spanning 2024 & 2025.
# Includes a mid-period drawdown and a 2025 rally to exercise all metrics and chart overlays.
SYNTHETIC_BARS: list[tuple[str, float, float, float, float, float]] = [
    ("2024-12-16", 5.800, 5.840, 5.780, 5.820, 125000.5),  # warmup bar
    ("2024-12-17", 5.830, 5.910, 5.810, 5.900, 132400.2),  # idx 0 (test start)
    ("2024-12-18", 5.910, 5.990, 5.890, 5.970, 141200.8),  # idx 1
    ("2024-12-19", 5.960, 6.030, 5.940, 6.020, 155100.0),  # idx 2 (local peak)
    ("2024-12-20", 6.000, 6.010, 5.860, 5.880, 168900.4),  # idx 3 (pullback)
    ("2024-12-23", 5.860, 5.890, 5.730, 5.760, 179300.6),  # idx 4
    ("2024-12-24", 5.740, 5.770, 5.640, 5.660, 192450.1),  # idx 5 (trough -> ~6% dd)
    ("2024-12-25", 5.680, 5.780, 5.670, 5.750, 148200.3),  # idx 6 (rebound)
    ("2024-12-26", 5.760, 5.860, 5.750, 5.840, 151800.7),  # idx 7
    ("2024-12-27", 5.850, 5.940, 5.830, 5.920, 160300.9),  # idx 8
    ("2024-12-30", 5.930, 5.980, 5.900, 5.960, 144700.5),  # idx 9
    ("2024-12-31", 5.950, 6.020, 5.930, 6.000, 139600.0),  # idx 10 (end of 2024)
    ("2025-01-02", 6.020, 6.130, 6.010, 6.110, 188400.2),  # idx 11 (2025 rally start)
    ("2025-01-03", 6.120, 6.240, 6.100, 6.220, 210500.6),  # idx 12
    ("2025-01-06", 6.210, 6.260, 6.140, 6.160, 195300.4),  # idx 13
    ("2025-01-07", 6.170, 6.310, 6.160, 6.290, 204100.8),  # idx 14
    ("2025-01-08", 6.300, 6.420, 6.280, 6.400, 223800.1),  # idx 15
    ("2025-01-09", 6.390, 6.480, 6.350, 6.460, 219400.3),  # idx 16
    ("2025-01-10", 6.440, 6.460, 6.330, 6.360, 185900.7),  # idx 17
    ("2025-01-13", 6.350, 6.400, 6.310, 6.380, 174200.5),  # idx 18 (last bar)
]

# 19 test-bar target vectors (indices 0..18). Last two bars (idx 17, 18) MUST be 0.
# Remember actual holding on bar t is target[t-1] (shifted by 1 bar due to next-open fill).
# Carefully designed scenarios:
# - S01, S02, S03: transitive chain where r(S01, S02) >= 0.50, r(S02, S03) >= 0.50, r(S01, S03) < 0.50
# - S04: active across both 2024 & 2025
# - S05: active only in 2025 (single-segment rally)
# - S06: all 0s (zero-trade / zero-exposure boundary test)
# - S07 & S09: classic pair with r >= 0.50
# - S08: mean-reversion dipping-buy pattern (low/negative overlap with trend)
# - S10: alternating calendar-style pattern
SYNTHETIC_TARGETS_V1: dict[str, list[int]] = {
    "S01": [1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "S02": [0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0],
    "S03": [0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0],
    "S04": [1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 0, 1, 1, 1, 0, 0],
    "S05": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 0, 0],
    "S06": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "S07": [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0],
    "S08": [0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0],
    "S09": [0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0],
    "S10": [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0],
}

# Synthetic v2 for S02 to test final-mode audit/review.md v2 version picking
SYNTHETIC_S02_V2: list[int] = [0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0]


def write_smoke_fixtures(base_dir: Path = SMOKE_INPUTS_DIR) -> dict[str, Path]:
    base_dir.mkdir(parents=True, exist_ok=True)
    prices_path = base_dir / "prices.csv"
    with prices_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "high", "low", "close", "volume"])
        w.writerows(SYNTHETIC_BARS)

    test_dates = [b[0] for b in SYNTHETIC_BARS[1:]]

    for group, targets in SYNTHETIC_TARGETS_V1.items():
        assert len(targets) == len(test_dates)
        assert targets[-1] == 0 and targets[-2] == 0
        sig_path = base_dir / group / "v1" / "signals.csv"
        sig_path.parent.mkdir(parents=True, exist_ok=True)
        with sig_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["date", "target"])
            for dt, tgt in zip(test_dates, targets):
                w.writerow([dt, tgt])

    # Write S02/v2/signals.csv for final-mode simulation test
    s02_v2_path = base_dir / "S02" / "v2" / "signals.csv"
    s02_v2_path.parent.mkdir(parents=True, exist_ok=True)
    with s02_v2_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "target"])
        for dt, tgt in zip(test_dates, SYNTHETIC_S02_V2):
            w.writerow([dt, tgt])

    # Write synthetic audit_review.md inside smoke_test/inputs/ to verify final-mode parser
    audit_path = base_dir / "audit_review.md"
    audit_path.write_text(
        "\n".join(
            [
                "# 模拟审核汇总（仅用于 engine/smoke_test 自测）",
                "",
                "| 编号 | 审查版本 | 状态 | 备注 |",
                "|---|---|---|---|",
                "| S01 | v1 | 通过 | 截断复算一致 |",
                "| S02 | v2 | 通过 | v2 修复后复验通过 |",
                "| S03 | v1 | 通过 | 逻辑清晰无未来函数 |",
                "| S04 | v1 | 通过 | 正常通过 |",
                "| S05 | v1 | 通过 | 正常通过 |",
                "| S06 | v1 | 待修 | 全程零开仓待策略组确认 |",
                "| S07 | v1 | 通过 | 正常通过 |",
                "| S08 | v1 | 通过 | 正常通过 |",
                "| S09 | v1 | 通过 | 正常通过 |",
                "| S10 | — | 缺交 | 模拟缺交场景 |",
                "",
                "## 明细说明",
                "仅用于验证 engine/runner.py 对 audit/review.md 顶部汇总表的解析逻辑。",
                "",
            ]
        ),
        encoding="utf-8",
    )

    return {
        "prices_csv": prices_path,
        "audit_review": audit_path,
        "s02_v2": s02_v2_path,
    }


if __name__ == "__main__":
    res = write_smoke_fixtures()
    print(f"Smoke fixtures created in {SMOKE_INPUTS_DIR}:")
    for k, p in res.items():
        print(f"  - {k}: {p}")
