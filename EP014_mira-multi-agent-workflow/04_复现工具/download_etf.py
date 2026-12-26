#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Download 518880.SH daily bars and the SSE trade calendar from Tushare Pro.

Implements RULES.md section 1 (data):
  * fund_daily  -> data/raw/fund_daily.csv
  * trade_cal   -> data/raw/trade_cal.csv
  * cleaned     -> data/518880_daily.csv  (date,open,high,low,close,volume)
  * every row count / check result / SHA-256 of the three CSVs -> data/download.log

Security rules honoured here:
  * TUSHARE_TOKEN is read at runtime from the environment (never hard-coded).
  * The token value is never printed, never logged, never written to a file and is
    redacted from any message that could echo it.  Request payloads / request objects
    are never printed, even on errors.
"""

from __future__ import annotations

import csv
import hashlib
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

API_URL = "https://api.tushare.pro"
TS_CODE = "518880.SH"
START_DATE = "20130729"   # inclusive
END_DATE = "20261130"     # inclusive

# Rows requested per API call.  Data is additionally sliced by calendar year, so a
# single chunk holds at most ~250 rows.  Paging continues while a full page comes
# back, and the result is finally cross-checked against the trade calendar, so a
# silent server-side row cap (1000 / 2000) can never truncate the history.
REQUEST_PAGE = 1000
MAX_PAGES_PER_CHUNK = 200

EXPECTED_ROWS = 3243
EXPECTED_FIRST_DATE = "2013-07-29"
EXPECTED_LAST_DATE = "2026-11-30"
WARMUP_BARS = 120
EXPECTED_SIGNAL_START = "2014-01-23"
EXPECTED_SIGNAL_ROWS = 3123

BASE_DIR = Path(__file__).resolve().parent / "data"
RAW_DIR = BASE_DIR / "raw"
FUND_RAW = RAW_DIR / "fund_daily.csv"
CAL_RAW = RAW_DIR / "trade_cal.csv"
DAILY_OUT = BASE_DIR / "518880_daily.csv"
LOG_PATH = BASE_DIR / "download.log"

FUND_FIELDS = ["ts_code", "trade_date", "open", "high", "low", "close", "vol"]
CAL_FIELDS = ["exchange", "cal_date", "is_open"]
OUT_FIELDS = ["date", "open", "high", "low", "close", "volume"]

TOKEN = os.environ.get("TUSHARE_TOKEN") or ""


def _redact(text: object) -> str:
    """Strip the token value out of any text before it can reach stdout/logs."""
    s = str(text)
    if TOKEN:
        s = s.replace(TOKEN, "[REDACTED]")
    return s


def _year_chunks(start: str, end: str):
    """Split YYYYMMDD range into per-calendar-year inclusive slices."""
    for year in range(int(start[:4]), int(end[:4]) + 1):
        lo = max(start, f"{year}0101")
        hi = min(end, f"{year}1231")
        if lo <= hi:
            yield str(year), lo, hi


def _post(api_name: str, params: dict, fields: list[str], label: str) -> list[dict]:
    """One Tushare call.  Returns rows as dicts; never echoes the token or payload."""
    payload = {
        "api_name": api_name,
        "token": TOKEN,
        "params": params,
        "fields": fields,
    }
    try:
        resp = requests.post(API_URL, json=payload, timeout=90)
    except requests.RequestException as exc:
        # Only the exception class name is reported; the request body is never echoed.
        raise RuntimeError(
            f"请求失败 api={api_name} [{label}] offset={params.get('offset')}: "
            f"{type(exc).__name__}"
        ) from None
    if resp.status_code != 200:
        raise RuntimeError(
            f"HTTP {resp.status_code} api={api_name} [{label}] offset={params.get('offset')}"
        )
    try:
        doc = resp.json()
    except ValueError:
        raise RuntimeError(
            f"响应不是 JSON api={api_name} [{label}] offset={params.get('offset')}"
        ) from None
    code = doc.get("code")
    if code != 0:
        raise RuntimeError(
            f"接口返回错误 api={api_name} [{label}] code={code}: "
            f"{_redact(doc.get('msg', ''))}"
        )
    block = doc.get("data") or {}
    names = block.get("fields") or []
    items = block.get("items") or []
    if not items:
        return []
    missing = [f for f in fields if f not in names]
    if missing:
        raise RuntimeError(
            f"返回缺少字段 api={api_name} [{label}]: {','.join(missing)}"
        )
    return [dict(zip(names, item)) for item in items]


def fetch_range(api_name: str, base_params: dict, fields: list[str], date_field: str) -> list[dict]:
    """Fetch [START_DATE, END_DATE] via per-year chunks *and* offset paging."""
    rows: list[dict] = []
    for year, lo, hi in _year_chunks(START_DATE, END_DATE):
        params = dict(base_params)
        params["start_date"] = lo
        params["end_date"] = hi
        offset = 0
        pages = 0
        chunk_rows: list[dict] = []
        while True:
            page_params = dict(params)
            page_params["limit"] = REQUEST_PAGE
            page_params["offset"] = offset
            label = f"{year} {lo}-{hi}"
            got = _post(api_name, page_params, fields, label)
            if not got:
                break
            chunk_rows.extend(got)
            pages += 1
            offset += len(got)
            if len(got) < REQUEST_PAGE:
                break
            if pages >= MAX_PAGES_PER_CHUNK:
                raise RuntimeError(
                    f"分页超过保护上限 api={api_name} [{label}] rows={offset}"
                )
            time.sleep(0.15)
        # keep only rows whose date really falls inside the requested slice
        kept = [r for r in chunk_rows if lo <= str(r[date_field]) <= hi]
        print(f"  {api_name} {year}: {len(kept)} rows ({pages} request(s))", flush=True)
        rows.extend(kept)
    return rows


def dedupe_sorted(rows: list[dict], key: str, label: str) -> list[dict]:
    """Deduplicate by date, refuse conflicting duplicates, return date-ascending rows."""
    by_key: dict[str, dict] = {}
    conflicts = []
    for r in rows:
        k = str(r[key])
        if k in by_key:
            if by_key[k] != r:
                conflicts.append(k)
            continue
        by_key[k] = r
    if conflicts:
        raise RuntimeError(
            f"{label} 同一日期出现不一致重复行: {','.join(sorted(conflicts)[:10])}"
        )
    return [by_key[k] for k in sorted(by_key)]


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(fields)
        for r in rows:
            writer.writerow(["" if r.get(f) is None else str(r.get(f)) for f in fields])


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def to_iso(yyyymmdd: str, label: str) -> str:
    s = str(yyyymmdd).strip()
    if len(s) != 8 or not s.isdigit():
        raise RuntimeError(f"{label} 日期格式异常: {s!r}")
    datetime.strptime(s, "%Y%m%d")
    return f"{s[0:4]}-{s[4:6]}-{s[6:8]}"


def parse_number(raw: str, label: str):
    """Strict float parse: empty / NaN / inf are rejected."""
    s = str(raw).strip()
    if s == "":
        raise ValueError(f"{label} 为空")
    v = float(s)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError(f"{label} 非有限数: {s!r}")
    return v


class CheckBook:
    def __init__(self):
        self.items = []  # (name, ok, detail)

    def add(self, name: str, ok: bool, detail: str):
        self.items.append((name, bool(ok), detail))
        return bool(ok)

    @property
    def failed(self):
        return [x for x in self.items if not x[1]]


def main() -> int:
    print("== 518880.SH Tushare download ==", flush=True)
    if not TOKEN:
        print("错误: 环境变量 TUSHARE_TOKEN 未设置，脚本退出。", flush=True)
        return 2
    if TOKEN:
        print("Token 已从环境变量 TUSHARE_TOKEN 读取 (值不输出)。", flush=True)

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/4] 拉取 trade_cal (SSE, is_open=1) ...", flush=True)
    cal_rows = fetch_range(
        "trade_cal",
        {"exchange": "SSE", "is_open": "1"},
        CAL_FIELDS,
        "cal_date",
    )
    cal_rows = dedupe_sorted(cal_rows, "cal_date", "trade_cal")
    write_csv(CAL_RAW, CAL_FIELDS, cal_rows)

    print("[2/4] 拉取 fund_daily (518880.SH) ...", flush=True)
    fund_rows = fetch_range(
        "fund_daily",
        {"ts_code": TS_CODE},
        FUND_FIELDS,
        "trade_date",
    )
    fund_rows = dedupe_sorted(fund_rows, "trade_date", "fund_daily")
    write_csv(FUND_RAW, FUND_FIELDS, fund_rows)

    # ---- build cleaned table (dates YYYY-MM-DD, volume = raw vol string, sorted) ----
    daily = []
    for r in fund_rows:
        daily.append(
            {
                "date": to_iso(r["trade_date"], "fund_daily.trade_date"),
                "open": str(r["open"]),
                "high": str(r["high"]),
                "low": str(r["low"]),
                "close": str(r["close"]),
                "volume": str(r["vol"]),  # 原值字符串，单位手，绝不取整
                "_vol_raw": str(r["vol"]),
            }
        )
    daily.sort(key=lambda r: r["date"])

    cal_dates = [to_iso(r["cal_date"], "trade_cal.cal_date") for r in cal_rows]

    cb = CheckBook()
    n = len(daily)
    n_cal = len(cal_dates)

    # --- row counts & range ---
    cb.add(
        "行数=3243",
        n == EXPECTED_ROWS,
        f"实际 {n} 行 (预期 {EXPECTED_ROWS})",
    )
    cb.add(
        "trade_cal 行数=3243",
        n_cal == EXPECTED_ROWS,
        f"实际 {n_cal} 行 (预期 {EXPECTED_ROWS})",
    )
    first = daily[0]["date"] if daily else ""
    last = daily[-1]["date"] if daily else ""
    cb.add("起始日=2013-07-29", first == EXPECTED_FIRST_DATE, f"实际 {first}")
    cb.add("结束日=2026-11-30", last == EXPECTED_LAST_DATE, f"实际 {last}")

    # --- strictly increasing, no duplicates ---
    dates = [r["date"] for r in daily]
    dupes = sorted({d for d in dates if dates.count(d) > 1}) if n <= 5000 else []
    strictly_inc = all(dates[i] < dates[i + 1] for i in range(n - 1))
    cb.add(
        "日期严格递增且无重复",
        strictly_inc and len(dates) == len(set(dates)) and not dupes,
        f"行数 {n} / 去重后 {len(set(dates))} / 严格递增={strictly_inc}",
    )

    # --- warmup / signal window ---
    warmup_ok = n > WARMUP_BARS and daily[WARMUP_BARS]["date"] == EXPECTED_SIGNAL_START
    warmup_date = daily[WARMUP_BARS]["date"] if n > WARMUP_BARS else ""
    signal_rows = sum(1 for d in dates if d >= EXPECTED_SIGNAL_START)
    cb.add(
        "前120根预热, 第121根=2014-01-23",
        warmup_ok and signal_rows == EXPECTED_SIGNAL_ROWS and WARMUP_BARS == 120,
        f"index120={warmup_date} (预期 {EXPECTED_SIGNAL_START}); "
        f"{EXPECTED_SIGNAL_START} 起共 {signal_rows} 天 (预期 {EXPECTED_SIGNAL_ROWS})",
    )

    # --- exact alignment with SSE trade calendar ---
    cal_sorted = sorted(set(cal_dates))
    set_daily, set_cal = set(dates), set(cal_sorted)
    missing = sorted(set_cal - set_daily)   # 交易日历有、行情无
    extra = sorted(set_daily - set_cal)     # 行情有、交易日历无
    cb.add(
        "与 trade_cal 逐日对齐(无缺失/无多余)",
        not missing and not extra and set_daily == set_cal,
        f"缺失 {len(missing)} 天{(' ' + ','.join(missing[:5])) if missing else ''}; "
        f"多余 {len(extra)} 天{(' ' + ','.join(extra[:5])) if extra else ''}; "
        f"交集 {len(set_daily & set_cal)} 天",
    )

    # --- value sanity: no empty/NaN, OHLC logic, volume > 0 ---
    bad_values, bad_ohlc, bad_vol, nonpositive = [], [], [], []
    frac_vol_rows = 0
    vol_string_ok = True
    for r in daily:
        try:
            o = parse_number(r["open"], "open")
            h = parse_number(r["high"], "high")
            l = parse_number(r["low"], "low")
            c = parse_number(r["close"], "close")
            v = parse_number(r["volume"], "volume")
        except Exception as exc:  # noqa: BLE001 - collect every bad cell
            bad_values.append(f"{r['date']}:{type(exc).__name__}")
            continue
        if not (o > 0 and h > 0 and l > 0 and c > 0 and v > 0):
            nonpositive.append(r["date"])
        if not (l <= o <= h and l <= c <= h and l <= h):
            bad_ohlc.append(r["date"])
        if not v > 0:
            bad_vol.append(r["date"])
        if "." in r["volume"] and float(r["volume"]) != int(float(r["volume"])):
            frac_vol_rows += 1
        if r["volume"] != r["_vol_raw"]:
            vol_string_ok = False

    cb.add(
        "无空值/NaN",
        not bad_values,
        f"异常单元格 {len(bad_values)} 个" + ((" " + ",".join(bad_values[:5])) if bad_values else ""),
    )
    cb.add(
        "OHLC 逻辑合法 (low<=open,close<=high 且均>0)",
        not bad_ohlc and not nonpositive,
        f"违反OHLC {len(bad_ohlc)} 天; 非正数 {len(nonpositive)} 天",
    )
    cb.add(
        "volume>0 且为原 vol 值未取整",
        not bad_vol and vol_string_ok,
        f"非正成交量 {len(bad_vol)} 天; 含小数成交量 {frac_vol_rows} 行; "
        f"所有 volume 与原始 vol 字符串逐字一致={vol_string_ok}",
    )

    # --- raw table sanity ---
    cb.add(
        "raw fund_daily 全部为 518880.SH",
        all(str(r["ts_code"]) == TS_CODE for r in fund_rows),
        f"{len(fund_rows)} 行",
    )
    cb.add(
        "raw trade_cal 全部为 SSE/is_open=1",
        all(str(r["exchange"]) == "SSE" and str(r["is_open"]) == "1" for r in cal_rows),
        f"{len(cal_rows)} 行",
    )

    critical_failed = cb.failed

    # ---- stop-and-report if anything failed: do NOT fabricate or patch data ----
    if critical_failed:
        lines = []
        lines.append("下载/核对失败，已按 RULES.md 停下，未补数，未写 518880_daily.csv。")
        for name, ok, detail in cb.items:
            lines.append(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        report = "\n".join(lines)
        with open(LOG_PATH, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(f"time: {datetime.now().isoformat(timespec='seconds')}\n")
            fh.write("status: FAIL\n")
            fh.write(report + "\n")
        print(report)
        return 1

    # ---- checks passed -> write cleaned CSV ----
    write_csv(DAILY_OUT, OUT_FIELDS, daily)

    # ---- hashes (raw files already flushed; cleaned file just written) ----
    hashes = {
        "data/raw/fund_daily.csv": sha256_of(FUND_RAW),
        "data/raw/trade_cal.csv": sha256_of(CAL_RAW),
        "data/518880_daily.csv": sha256_of(DAILY_OUT),
    }

    lines = []
    lines.append(f"time: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("status: PASS")
    lines.append("source: Tushare Pro https://api.tushare.pro")
    lines.append(f"api: fund_daily(ts_code={TS_CODE}, start_date={START_DATE}, end_date={END_DATE}, "
                 f"fields={','.join(FUND_FIELDS)})")
    lines.append(f"api: trade_cal(exchange=SSE, is_open=1, start_date={START_DATE}, end_date={END_DATE}, "
                 f"fields={','.join(CAL_FIELDS)})")
    lines.append("paging: 按自然年分段 + offset 分页(limit=1000) + 按日期去重排序; "
                 "完整性另以交易日历逐日对齐复核")
    lines.append("adjust: 复权因子恒为1，直接使用原价")
    lines.append("volume: 取原 vol(单位:手)，原样字符串保留小数，未转整数")
    lines.append(f"rows: raw/fund_daily.csv={len(fund_rows)}; raw/trade_cal.csv={len(cal_rows)}; "
                 f"518880_daily.csv={n}")
    lines.append(f"range: {first} .. {last}")
    lines.append(f"warmup: 前 {WARMUP_BARS} 根仅用于指标计算; 第 {WARMUP_BARS + 1} 根起 "
                 f"({warmup_date}) 出信号, 共 {signal_rows} 天")
    lines.append("")
    lines.append("checks:")
    for name, ok, detail in cb.items:
        lines.append(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    lines.append("")
    lines.append("sha256:")
    for rel, h in hashes.items():
        lines.append(f"{h}  {rel}")
    lines.append("")
    lines.append("note: TUSHARE_TOKEN 仅从环境变量读取，未打印、未写入任何文件。")

    log_text = "\n".join(lines) + "\n"
    with open(LOG_PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(log_text)

    print("[3/4] 核对结果:")
    for name, ok, detail in cb.items:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    print("[4/4] SHA-256:")
    for rel, h in hashes.items():
        print(f"  {h}  {rel}")
    print(f"完成: rows={n}, range={first}..{last}, 日志 data/download.log", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - never dump payloads, only a redacted message
        print(f"ERROR: {type(exc).__name__}: {_redact(exc)}", file=sys.stderr, flush=True)
        sys.exit(1)
