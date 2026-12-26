"""Reproduce the recorded EP014 results without writing into the archive."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
RESULTS = ROOT / "03_执行结果"
INITIAL = RESULTS / "02_初测"
FINAL = RESULTS / "04_终测"
ORIGINAL = RESULTS / "03_审核与修订" / "初版"
PRICES = TOOLS / "data" / "518880_daily.csv"


def run(*args):
    subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=TOOLS, check=True)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def prepare_inputs(work, meta):
    """Adapt named public files to the original broker's group/version convention."""
    for i in range(1, 11):
        group = f"S{i:02}"
        version = meta["versions_and_hashes"][group][0]
        for v in sorted({"v1", version}):
            current = v == version
            source = ROOT / "01_策略" if current else ORIGINAL
            note_dir = source / "策略说明" if current else ORIGINAL
            signals = FINAL / "每日信号" if current else ORIGINAL
            script, = source.glob(f"{group}_*.py")
            folder = work / group / v
            folder.mkdir(parents=True)
            shutil.copyfile(script, folder / "strategy.py")
            shutil.copyfile(note_dir / (script.stem + ".md"), folder / "notes.md")
            shutil.copyfile(signals / (group + ".csv"), folder / "signals.csv")
            output = work / f"{group}_{v}.csv"
            run(script, PRICES, output)
            if rows(output) != rows(folder / "signals.csv"):
                raise SystemExit(f"{group}/{v} 信号与存档不一致，停止复跑。")
            print(f"{group}/{v} 逐日信号一致", flush=True)


def verify_results(mode, archive, work):
    output = TOOLS / "reruns" / mode
    if output.exists() and any(output.iterdir()):
        raise SystemExit(f"请先移走上次的输出 {output}")
    run("-m", "engine.pipeline", mode, "--strategies-root", work)
    # Initial and final share identical orders, trades, equity and overlap tables.
    for table in FINAL.glob("*.csv"):
        reference = archive / table.name
        if not reference.exists():
            reference = table
        if rows(reference) != rows(output / table.name):
            raise SystemExit(f"{mode}/{table.name} 与存档不一致。")
    for name in ("clusters.json", "run.json"):
        ref = archive / name if name == "run.json" else FINAL / name
        expected, actual = read_json(ref), read_json(output / name)
        if name == "run.json":
            expected.pop("prices_sha256")
            actual.pop("prices_sha256")
        if expected != actual:
            raise SystemExit(f"{mode}/{name} 与存档不一致。")
    print(f"{mode} 结果表、分组和运行参数核对通过。", flush=True)


def audit(work):
    for script in ("audit_check.py", "recheck_s05_v2.py"):
        run(TOOLS / "engine" / script, work)
    results = TOOLS / "reruns/audit/results"
    formal = rows(results / "formal_truncation.csv")
    sweep = rows(results / "sweep_truncation.csv")
    extra = read_json(results / "recheck_s05_v2.json")
    if (len(formal) != 18 or any(int(r["mismatches"]) for r in formal)
            or sum(int(r["cuts"]) for r in sweep) != 1764
            or any(int(r["mismatch_cuts"]) for r in sweep)
            or extra["sweep"]["cuts"] != 369 or extra["sweep"]["mismatch_cuts"]
            or any(r["mismatch"] for r in extra["formal"])):
        raise SystemExit("截断核对未通过，请检查 reruns/audit/results。")
    print("初审和 S05 复验均未发现信号差异。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["smoke", "verify", "audit"], default="verify", nargs="?")
    args = parser.parse_args()
    if args.mode == "smoke":
        run("-m", "engine.pipeline", "smoke")
        return
    if not PRICES.is_file():
        raise SystemExit("请先运行 python 04_复现工具/download_etf.py 或按说明提供日线。")
    meta = read_json(FINAL / "run.json")
    if hashlib.sha256(PRICES.read_bytes()).hexdigest() != meta["prices_sha256"]:
        print("行情文件哈希与录制时不同，请检查换行符和数据源修订。")
    with TemporaryDirectory() as temp:
        work = Path(temp)
        prepare_inputs(work, meta)
        if args.mode == "audit":
            audit(work)
        else:
            verify_results("initial", INITIAL, work)
            verify_results("final", FINAL, work)


if __name__ == "__main__":
    main()
