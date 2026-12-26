#!/usr/bin/env python3
"""Independent audit checks for S01-S10 (public reruns write under reruns/audit/).

Run from workspace root:
    python -B -X utf8 04_复现工具/reproduce.py audit

Steps
 1. format check of every submitted signals.csv (header, dates == data[120:], 0/1 only)
 2. full-sample rerun of every strategy.py -> reruns/audit/rerun_full/, compare with submitted signals
 3. end-of-period liquidation check (signals 2026-11-27 / 2026-11-30, engine/initial orders & trades)
 4. formal truncation reruns (RULES 5): selected groups, one buy day + one sell day each,
    truncated prices in reruns/audit/trunc/, outputs in reruns/audit/trunc_out/, row-by-row compare
 5. extended sweep: every group/version truncated at EVERY 0->1 and 1->0 signal day plus
    boundary lengths (temp files under reruns/audit/_sweep_tmp/, removed afterwards)
Results -> reruns/audit/results/*.csv / *.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
ROOT = Path(sys.argv[1]).resolve()
AUDIT = TOOLS / "reruns" / "audit"
(AUDIT / "results").mkdir(parents=True, exist_ok=True)
DATA = TOOLS / "data" / "518880_daily.csv"
PY = sys.executable
WARMUP = 120
FORCE = ("2026-11-27", "2026-11-30")

GROUPS = {
    "S01": ["v1"], "S02": ["v1"], "S03": ["v1"], "S04": ["v1"], "S05": ["v1"],
    "S06": ["v1", "v2"], "S07": ["v1"], "S08": ["v1", "v2"], "S09": ["v1"], "S10": ["v1"],
}
# formal truncation groups (RULES 5) and why
FORMAL = {
    "S07": "收益最高（初测净损益 62,847 元 / 31.42%，全部 10 组第一）",
    "S06": "早报组收益最高（47,141 元 / 23.57%），且有 v2",
    "S05": "交易最频繁（179 笔）",
    "S10": "交易第二频繁（155 笔）",
    "S02": "可疑：2025–2026 仅 10 笔贡献 23,962 元（占总净损益 70%），单笔均收益 3.26% vs 前段 0.50%",
    "S03": "可疑：2014–2024 净 -2,178 元，2025–2026 仅 9 笔 +19,024 元",
    "S08": "可疑：v2 自述 v1 定稿前在全样本上比较过 21 组候选规则",
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_prices():
    with DATA.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def read_signals(p: Path):
    with p.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    return rows[0], [(r[0], r[1]) for r in rows[1:] if r]


def write_trunc(header, rows, n, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows[:n])


def run(strategy: Path, inp: Path, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([PY, "-B", "-X", "utf8", str(strategy), str(inp), str(out)],
                       capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode != 0:
        raise RuntimeError(f"{strategy} failed: {r.stderr}")


def transitions(sig):
    buys, sells = [], []
    prev = "0"
    for d, t in sig:
        if prev == "0" and t == "1":
            buys.append(d)
        if prev == "1" and t == "0":
            sells.append(d)
        prev = t
    return buys, sells


def compare_prefix(full, trunc, cut_date):
    """compare truncated output with full signals on dates <= cut_date"""
    ref = [(d, t) for d, t in full if d <= cut_date]
    mism = []
    if len(ref) != len(trunc):
        mism.append(f"rowcount full_prefix={len(ref)} trunc={len(trunc)}")
    for (d1, t1), (d2, t2) in zip(ref, trunc):
        if d1 != d2 or t1 != t2:
            mism.append(f"{d1}:{t1} vs {d2}:{t2}")
    return ref, mism


def main():
    header, prices = read_prices()
    dates = [r[0] for r in prices]
    idx = {d: i for i, d in enumerate(dates)}
    res_dir = AUDIT / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    report = {"data_sha256": sha256(DATA), "bars": len(prices)}

    # ---------- 1 & 2 & 3 ----------
    fmt_rows = []
    for g, vers in GROUPS.items():
        for v in vers:
            sp = ROOT / g / v / "signals.csv"
            st = ROOT / g / v / "strategy.py"
            hdr, sig = read_signals(sp)
            raw = sp.read_bytes()
            sig_dates = [d for d, _ in sig]
            vals = sorted({t for _, t in sig})
            out = AUDIT / "rerun_full" / f"{g}_{v}_signals.csv"
            run(st, DATA, out)
            _, rerun = read_signals(out)
            same_rows = rerun == sig
            buys, sells = transitions(sig)
            last = dict(sig)
            fmt_rows.append({
                "group": g, "version": v,
                "header_ok": hdr == ["date", "target"],
                "rows": len(sig),
                "dates_match_data_120": sig_dates == dates[WARMUP:],
                "values": "/".join(vals),
                "crlf": b"\r\n" in raw,
                "sig_2026_11_27": last.get("2026-11-27"),
                "sig_2026_11_30": last.get("2026-11-30"),
                "last_day_before_force_2026_11_26": last.get("2026-11-26"),
                "buys": len(buys), "sells": len(sells),
                "first_buy": buys[0] if buys else "", "last_sell": sells[-1] if sells else "",
                "rerun_rows_identical": same_rows,
                "submitted_sha256": sha256(sp),
                "rerun_sha256": sha256(out),
            })
    with (res_dir / "format_rerun_endflat.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(fmt_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(fmt_rows)

    # engine/initial: open positions at end?
    pos = defaultdict(int)
    last_fill = {}
    with (TOOLS.parent / "03_执行结果/04_终测" / "orders.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            pos[r["group"]] += int(float(r["quantity"]))
            last_fill[r["group"]] = (r["signal_bar"], r["fill_bar"], r["quantity"])
    big_trade = {}
    with (TOOLS.parent / "03_执行结果/04_终测" / "trades.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            g = r["group"]
            if g == "Hold":
                continue
            if g not in big_trade or float(r["net_cny"]) > float(big_trade[g]["net_cny"]):
                big_trade[g] = r
    report["engine_end_position"] = {g: {"net_qty": pos[g], "last_order": last_fill[g]} for g in sorted(pos)}
    report["engine_best_trade"] = big_trade

    # ---------- 4 formal truncation ----------
    formal_rows = []
    for g, why in FORMAL.items():
        v = GROUPS[g][-1]
        versions = GROUPS[g]
        _, full = read_signals(ROOT / g / v / "signals.csv")
        bt = big_trade[g]
        picks = [("买入", bt["buy_signal"]), ("卖出", bt["sell_signal"])]
        for kind, d in picks:
            n = idx[d] + 1
            tp = AUDIT / "trunc" / f"{g}_{kind_tag(kind)}_{d}.csv"
            write_trunc(header, prices, n, tp)
            for ver in versions:
                _, fullv = read_signals(ROOT / g / ver / "signals.csv")
                op = AUDIT / "trunc_out" / f"{g}_{ver}_{kind_tag(kind)}_{d}_signals.csv"
                run(ROOT / g / ver / "strategy.py", tp, op)
                _, tr = read_signals(op)
                ref, mism = compare_prefix(fullv, tr, d)
                formal_rows.append({
                    "group": g, "version": ver, "reason": why, "kind": kind, "cut_date": d,
                    "input_bars": n, "trunc_rows": len(tr), "full_prefix_rows": len(ref),
                    "trunc_last": f"{tr[-1][0]}={tr[-1][1]}" if tr else "",
                    "full_same_day": f"{d}={dict(fullv)[d]}",
                    "mismatches": len(mism), "detail": "; ".join(mism[:5]),
                    "trunc_csv": tp.relative_to(TOOLS).as_posix(),
                    "out_csv": op.relative_to(TOOLS).as_posix(),
                })
    with (res_dir / "formal_truncation.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(formal_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(formal_rows)

    # ---------- 5 extended sweep ----------
    tmp = AUDIT / "_sweep_tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    sweep_rows = []
    boundary_n = [100, 120, 121, 122, 150, 200, 201, 253, 254, 267, 268, 1500,
                  len(prices) - 3, len(prices) - 2, len(prices) - 1]
    for g, vers in GROUPS.items():
        for v in vers:
            _, full = read_signals(ROOT / g / v / "signals.csv")
            buys, sells = transitions(full)
            cuts = sorted({idx[d] + 1 for d in buys + sells} | set(boundary_n))
            bad = 0
            bad_detail = []
            for n in cuts:
                tp = tmp / "p.csv"
                op = tmp / "o.csv"
                write_trunc(header, prices, n, tp)
                run(ROOT / g / v / "strategy.py", tp, op)
                _, tr = read_signals(op)
                cut_date = dates[n - 1]
                _, mism = compare_prefix(full, tr, cut_date)
                if mism:
                    bad += 1
                    bad_detail.append(f"{cut_date}: {mism[:3]}")
            sweep_rows.append({"group": g, "version": v, "cuts": len(cuts),
                               "buy_cuts": len(buys), "sell_cuts": len(sells),
                               "mismatch_cuts": bad, "detail": " | ".join(bad_detail[:5])})
            print(g, v, len(cuts), "cuts, mismatches:", bad, flush=True)
    shutil.rmtree(tmp)
    with (res_dir / "sweep_truncation.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(sweep_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(sweep_rows)

    with (res_dir / "report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("done")


def kind_tag(kind):
    return "buy" if kind == "买入" else "sell"


if __name__ == "__main__":
    main()
