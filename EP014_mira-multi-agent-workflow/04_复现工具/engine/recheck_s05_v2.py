#!/usr/bin/env python3
"""Re-review of S05/v2 (writes only under reruns/audit/).

    python -B -X utf8 04_复现工具/reproduce.py audit
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
ROOT = Path(sys.argv[1]).resolve()
AUDIT = TOOLS / "reruns" / "audit"
(AUDIT / "results").mkdir(parents=True, exist_ok=True)
DATA = TOOLS / "data" / "518880_daily.csv"
V1 = ROOT / "S05" / "v1"
V2 = ROOT / "S05" / "v2"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rows(p: Path):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def run(st: Path, inp: Path, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(st), str(inp), str(out)],
                   check=True, cwd=str(ROOT))


def write_trunc(hdr, px, n, p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(hdr)
        w.writerows(px[:n])


def prefix_mismatch(full, tr, cut):
    ref = [r for r in full if r[0] <= cut]
    bad = [] if len(ref) == len(tr) else [f"rows {len(ref)} vs {len(tr)}"]
    bad += [f"{a} vs {b}" for a, b in zip(ref, tr) if a != b]
    return bad


def main():
    allp = rows(DATA)
    hdr, px = allp[0], allp[1:]
    dates = [r[0] for r in px]
    idx = {d: i for i, d in enumerate(dates)}
    full_v1 = rows(V1 / "signals.csv")[1:]
    full_v2 = rows(V2 / "signals.csv")[1:]
    res = {
        "v1_sha": {f: sha(V1 / f) for f in ("strategy.py", "signals.csv", "notes.md")},
        "v2_sha": {f: sha(V2 / f) for f in ("strategy.py", "signals.csv", "notes.md")},
        "v2_vs_v1_signals_identical_bytes": (V1 / "signals.csv").read_bytes() == (V2 / "signals.csv").read_bytes(),
    }
    # full rerun
    out = AUDIT / "rerun_full" / "S05_v2_signals.csv"
    run(V2 / "strategy.py", DATA, out)
    res["full_rerun_sha"] = sha(out)
    res["full_rerun_identical_to_submitted"] = rows(out)[1:] == full_v2
    last = dict((d, t) for d, t in full_v2)
    res["v2_2026_11_27"], res["v2_2026_11_30"] = last["2026-11-27"], last["2026-11-30"]
    res["v2_rows"] = len(full_v2)
    res["v2_dates_ok"] = [d for d, _ in full_v2] == dates[120:]

    # formal truncation: same days as first review (best trade buy/sell)
    formal = []
    for kind, d in (("buy", "2026-02-02"), ("sell", "2026-02-04")):
        tp = AUDIT / "trunc" / f"S05_{kind}_{d}.csv"
        if not tp.exists():
            write_trunc(hdr, px, idx[d] + 1, tp)
        op = AUDIT / "trunc_out" / f"S05_v2_{kind}_{d}_signals.csv"
        run(V2 / "strategy.py", tp, op)
        tr = rows(op)[1:]
        formal.append({"kind": kind, "cut": d, "input_bars": idx[d] + 1, "rows": len(tr),
                       "last": tr[-1], "mismatch": prefix_mismatch(full_v2, tr, d)})
    res["formal"] = formal

    # sweep every transition + boundary + near-equality days
    buys, sells, prev = [], [], "0"
    for d, t in full_v2:
        if prev == "0" and t == "1":
            buys.append(d)
        if prev == "1" and t == "0":
            sells.append(d)
        prev = t
    near = ["2017-09-20", "2021-08-18", "2018-01-05", "2018-01-10", "2023-10-09"]
    cuts = sorted({idx[d] + 1 for d in buys + sells + near} |
                  {100, 120, 121, 122, 1500, len(px) - 3, len(px) - 2, len(px) - 1})
    tmp = AUDIT / "_sweep_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    bad = []
    for n in cuts:
        write_trunc(hdr, px, n, tmp / "p.csv")
        run(V2 / "strategy.py", tmp / "p.csv", tmp / "o.csv")
        m = prefix_mismatch(full_v2, rows(tmp / "o.csv")[1:], dates[n - 1])
        if m:
            bad.append((dates[n - 1], m[:3]))
    shutil.rmtree(tmp)
    res["sweep"] = {"cuts": len(cuts), "buys": len(buys), "sells": len(sells), "mismatch_cuts": bad}

    (AUDIT / "results" / "recheck_s05_v2.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
