"""Signal discovery, audit/review.md parsing, pre-validation, and Backtrader invocation."""
from __future__ import annotations

import csv
import hashlib
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from engine.config import (
    BACKTEST_PYTHON,
    BACKTEST_SCRIPT,
    INITIAL_CASH,
    PROJECT_ROOT,
    SHARES_PER_TRADE,
    STRATEGY_ORDER,
    STRATEGY_SPEC_MAP,
    TIMEFRAME,
)


@dataclass
class AuditEntry:
    group: str
    audit_version: str
    audit_status: str
    audit_note: str


@dataclass
class GroupStatus:
    group: str
    category: str
    mode: str
    delivered: bool
    selected_version: str
    audit_version: str
    audit_status: str
    included_in_backtest: bool
    signals_path: str
    signals_sha256: str
    reason: str


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_price_dates(prices_csv: Path, warmup: int) -> list[str]:
    """Read and validate price CSV dates matching run_bt.py rules; return test dates."""
    if not prices_csv.exists():
        raise FileNotFoundError(f"Prices CSV not found: {prices_csv}")
    with prices_csv.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if warmup < 1 or len(rows) < warmup + 2:
        raise ValueError(
            f"Need at least warmup({warmup}) + 2 bars in {prices_csv}, got {len(rows)}"
        )
    expected_cols = ["date", "open", "high", "low", "close", "volume"]
    labels: list[str] = []
    for idx, row in enumerate(rows):
        if list(row.keys()) != expected_cols:
            raise ValueError(f"Wrong OHLCV schema in {prices_csv}: {list(row.keys())}")
        dt_str = row["date"]
        datetime.strptime(dt_str, "%Y-%m-%d")
        o, h, l, c, v = (float(row[k]) for k in expected_cols[1:])
        if not (0 < l <= min(o, c) <= max(o, c) <= h and v > 0 and math.isfinite(h) and math.isfinite(v)):
            raise ValueError(f"Bad OHLCV bar at row {idx + 2} ({dt_str}) in {prices_csv}")
        labels.append(dt_str)
    if labels != sorted(set(labels)):
        raise ValueError(f"Duplicated or unordered dates in {prices_csv}")
    return labels[warmup:]


def validate_signals_file(signals_csv: Path, expected_dates: list[str]) -> tuple[bool, str]:
    """Pre-validate a signals.csv against run_bt.py schema, date alignment, and final-2-bar flat rule."""
    if not signals_csv.exists():
        return False, f"文件不存在: {signals_csv}"
    try:
        with signals_csv.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != ["date", "target"]:
                return False, f"表头不符(期望 date,target，实际 {reader.fieldnames})"
            rows = list(reader)
    except Exception as exc:
        return False, f"读取失败: {exc}"

    if len(rows) != len(expected_dates):
        return False, f"行数不符(期望 {len(expected_dates)}，实际 {len(rows)})"

    dates = [r["date"] for r in rows]
    if dates != expected_dates:
        for i, (got, exp) in enumerate(zip(dates, expected_dates)):
            if got != exp:
                return False, f"第 {i + 1} 行日期不符(期望 {exp}，实际 {got})"
        return False, "日期序列不匹配"

    for i, r in enumerate(rows):
        if r["target"] not in ("0", "1"):
            return False, f"第 {i + 1} 行({r['date']}) target 非 0/1: {r['target']!r}"

    if len(rows) >= 2 and (rows[-1]["target"] != "0" or rows[-2]["target"] != "0"):
        return (
            False,
            f"期末两日未清仓为 0: {rows[-2]['date']}={rows[-2]['target']}, "
            f"{rows[-1]['date']}={rows[-1]['target']}",
        )

    return True, "OK"


def _clean_cell(text: str) -> str:
    s = text.strip()
    if len(s) >= 2 and s[0] == "`" and s[-1] == "`":
        s = s[1:-1].strip()
    return s


def parse_audit_review(review_path: Path) -> dict[str, AuditEntry]:
    """Parse the top summary table of audit/review.md per RULES.md Section 5."""
    if not review_path.exists():
        raise FileNotFoundError(f"Audit review file not found: {review_path}")

    lines = review_path.read_text(encoding="utf-8-sig").splitlines()
    header_idx: int | None = None
    col_indices: dict[str, int] = {}

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            continue
        cells = [_clean_cell(c) for c in stripped.strip("|").split("|")]
        if "编号" in cells and "审查版本" in cells and "状态" in cells:
            header_idx = idx
            for c_idx, name in enumerate(cells):
                col_indices[name] = c_idx
            break

    if header_idx is None:
        raise ValueError(f"Could not find top summary table (编号/审查版本/状态) in {review_path}")

    entries: dict[str, AuditEntry] = {}
    sep_pattern = re.compile(r"^[\s|:\-]+$")

    for line in lines[header_idx + 1 :]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            if entries:
                break
            continue
        if sep_pattern.match(stripped):
            continue
        cells = [_clean_cell(c) for c in stripped.strip("|").split("|")]
        if len(cells) < 3:
            continue
        group = cells[col_indices["编号"]]
        if not re.fullmatch(r"S\d{2}", group):
            continue
        if group in entries:
            raise ValueError(f"Duplicate group {group} in top summary table of {review_path}")
        version = cells[col_indices["审查版本"]] if col_indices["审查版本"] < len(cells) else ""
        status = cells[col_indices["状态"]] if col_indices["状态"] < len(cells) else ""
        note_col = col_indices.get("备注")
        note = cells[note_col] if (note_col is not None and note_col < len(cells)) else ""
        entries[group] = AuditEntry(
            group=group,
            audit_version=version,
            audit_status=status,
            audit_note=note,
        )

    return entries


def _rel_display(path: Path, base_dir: Path) -> str:
    try:
        return path.resolve().relative_to(base_dir.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def resolve_signals(
    mode: str,
    strategies_root: Path,
    expected_dates: list[str],
    audit_review_path: Path | None = None,
    groups: Iterable[str] = STRATEGY_ORDER,
    strict_final: bool = True,
) -> tuple[list[Path], list[GroupStatus]]:
    """Resolve participating signal files and full status ledger for smoke/initial/final."""
    if mode not in ("smoke", "initial", "final"):
        raise ValueError(f"Unsupported mode: {mode}")

    audit_map: dict[str, AuditEntry] = {}
    if mode == "final":
        if audit_review_path is None:
            raise ValueError("final mode requires audit_review_path")
        audit_map = parse_audit_review(audit_review_path)
    elif audit_review_path is not None and audit_review_path.exists():
        audit_map = parse_audit_review(audit_review_path)

    selected_paths: list[Path] = []
    statuses: list[GroupStatus] = []

    for group in groups:
        spec = STRATEGY_SPEC_MAP.get(group)
        category = spec.category if spec else "未分类"
        audit_entry = audit_map.get(group)

        if mode == "final":
            if audit_entry is None:
                statuses.append(
                    GroupStatus(
                        group=group,
                        category=category,
                        mode=mode,
                        delivered=False,
                        selected_version="",
                        audit_version="",
                        audit_status="未记录",
                        included_in_backtest=False,
                        signals_path="",
                        signals_sha256="",
                        reason="audit/review.md 顶部汇总表未列出该组",
                    )
                )
                continue

            if audit_entry.audit_status != "通过":
                reason_tail = f"（{audit_entry.audit_note}）" if audit_entry.audit_note else ""
                delivered = (strategies_root / group / "v1" / "signals.csv").exists() or (
                    strategies_root / group / "v2" / "signals.csv"
                ).exists()
                statuses.append(
                    GroupStatus(
                        group=group,
                        category=category,
                        mode=mode,
                        delivered=delivered,
                        selected_version="",
                        audit_version=audit_entry.audit_version,
                        audit_status=audit_entry.audit_status,
                        included_in_backtest=False,
                        signals_path="",
                        signals_sha256="",
                        reason=f"审核未通过：{audit_entry.audit_status}{reason_tail}",
                    )
                )
                continue

            version = audit_entry.audit_version
            if version not in ("v1", "v2"):
                msg = f"{group} 审核状态为「通过」，但审查版本非法：{version!r}"
                if strict_final:
                    raise ValueError(msg)
                statuses.append(
                    GroupStatus(
                        group=group,
                        category=category,
                        mode=mode,
                        delivered=False,
                        selected_version="",
                        audit_version=version,
                        audit_status=audit_entry.audit_status,
                        included_in_backtest=False,
                        signals_path="",
                        signals_sha256="",
                        reason=msg,
                    )
                )
                continue

            sig_path = strategies_root / group / version / "signals.csv"
            ok, val_msg = validate_signals_file(sig_path, expected_dates)
            if not ok:
                msg = f"{group}/{version} 审核通过但信号校验失败：{val_msg}"
                if strict_final:
                    raise ValueError(msg)
                statuses.append(
                    GroupStatus(
                        group=group,
                        category=category,
                        mode=mode,
                        delivered=sig_path.exists(),
                        selected_version=version,
                        audit_version=version,
                        audit_status=audit_entry.audit_status,
                        included_in_backtest=False,
                        signals_path=_rel_display(sig_path, strategies_root) if sig_path.exists() else "",
                        signals_sha256=sha256_file(sig_path) if sig_path.exists() else "",
                        reason=msg,
                    )
                )
                continue

            selected_paths.append(sig_path)
            note_suffix = f"；备注：{audit_entry.audit_note}" if audit_entry.audit_note else ""
            statuses.append(
                GroupStatus(
                    group=group,
                    category=category,
                    mode=mode,
                    delivered=True,
                    selected_version=version,
                    audit_version=version,
                    audit_status=audit_entry.audit_status,
                    included_in_backtest=True,
                    signals_path=_rel_display(sig_path, strategies_root),
                    signals_sha256=sha256_file(sig_path),
                    reason=f"审核通过({version})纳入终测{note_suffix}",
                )
            )
        else:
            # smoke or initial: pick v1 (or v2 only if explicitly smoke-testing with audit_review)
            version = "v1"
            sig_path = strategies_root / group / version / "signals.csv"
            if not sig_path.exists():
                statuses.append(
                    GroupStatus(
                        group=group,
                        category=category,
                        mode=mode,
                        delivered=False,
                        selected_version="",
                        audit_version=audit_entry.audit_version if audit_entry else "",
                        audit_status=audit_entry.audit_status if audit_entry else "待审核",
                        included_in_backtest=False,
                        signals_path="",
                        signals_sha256="",
                        reason=f"缺交：未找到 {group}/{version}/signals.csv",
                    )
                )
                continue

            ok, val_msg = validate_signals_file(sig_path, expected_dates)
            if not ok:
                statuses.append(
                    GroupStatus(
                        group=group,
                        category=category,
                        mode=mode,
                        delivered=True,
                        selected_version=version,
                        audit_version=audit_entry.audit_version if audit_entry else "",
                        audit_status=audit_entry.audit_status if audit_entry else "待审核",
                        included_in_backtest=False,
                        signals_path=_rel_display(sig_path, strategies_root),
                        signals_sha256=sha256_file(sig_path),
                        reason=f"信号校验未通过：{val_msg}",
                    )
                )
                continue

            selected_paths.append(sig_path)
            mode_label = "假数据自测" if mode == "smoke" else "初测"
            statuses.append(
                GroupStatus(
                    group=group,
                    category=category,
                    mode=mode,
                    delivered=True,
                    selected_version=version,
                    audit_version=audit_entry.audit_version if audit_entry else "",
                    audit_status=audit_entry.audit_status if audit_entry else "待审核",
                    included_in_backtest=True,
                    signals_path=_rel_display(sig_path, strategies_root),
                    signals_sha256=sha256_file(sig_path),
                    reason=f"已交付且校验通过，纳入{mode_label}",
                )
            )

    return selected_paths, statuses


def prepare_empty_output_dir(out_dir: Path, clean: bool = False) -> None:
    """Ensure output directory is empty before invoking run_bt.py."""
    if out_dir.exists():
        has_contents = any(out_dir.iterdir())
        if has_contents:
            if not clean:
                raise FileExistsError(
                    f"Output directory is not empty: {out_dir}. Pass --clean to clear it first."
                )
            if out_dir.resolve() not in {(PROJECT_ROOT / "reruns" / mode) for mode in ("smoke", "initial", "final")} or out_dir.is_symlink():
                raise ValueError("--clean is only supported for default reruns directories")
            shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)


def run_backtrader(
    prices_csv: Path,
    signal_paths: list[Path],
    out_dir: Path,
    warmup: int,
    cash: float = INITIAL_CASH,
    shares: int = SHARES_PER_TRADE,
    timeframe: str = TIMEFRAME,
    clean: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run the bundled backtest script with the current interpreter."""
    if not signal_paths:
        raise ValueError("No valid signal files to backtest.")
    if not BACKTEST_PYTHON.exists():
        raise FileNotFoundError(f"Backtrader Python not found: {BACKTEST_PYTHON}")
    if not BACKTEST_SCRIPT.exists():
        raise FileNotFoundError(f"Backtrader script not found: {BACKTEST_SCRIPT}")

    prepare_empty_output_dir(out_dir, clean=clean)

    cmd = [
        str(BACKTEST_PYTHON),
        "-X",
        "utf8",
        str(BACKTEST_SCRIPT),
        str(prices_csv),
        *[str(p) for p in signal_paths],
        "--timeframe",
        timeframe,
        "--cash",
        str(int(cash) if float(cash).is_integer() else cash),
        "--shares",
        str(shares),
        "--warmup",
        str(warmup),
        "--out",
        str(out_dir),
    ]

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"run_bt.py failed with exit code {result.returncode}\n"
            f"Command: {' '.join(cmd)}\n"
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )
    return result
