"""在独立目录准备一份 EP015 答卷，校验行情并按需运行 Freqtrade 回测。"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    models = load(ROOT / "results/EP015_全量明细汇总.json")["models"]
    by_strategy = {m["strategy"]: m for m in models}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strategy", choices=sorted(by_strategy))
    parser.add_argument("--data", type=Path, required=True, help="包含 binance/futures 的行情根目录")
    parser.add_argument("--period", choices=["train", "valid", "combined", "holdout"], default="valid")
    parser.add_argument("--run", action="store_true", help="执行回测，默认只校验行情并打印命令")
    args = parser.parse_args()
    data = args.data.resolve()
    holdout = args.period == "holdout"
    manifest = load(HERE / "data_sha256.json")["data_eval" if holdout else "data_dev"]
    for name, expected in manifest.items():
        file = data / name
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != expected:
            parser.error(f"缺少文件或与本次冻结行情不一致，无法按原口径复跑 {file}")

    strategy = args.strategy
    source, = (ROOT / "submissions").glob(f"*/strategies/{strategy}.py")
    submission = source.parent.parent
    config = load(submission / "config.json")
    if (config.get("dry_run") is not True or config["exchange"].get("key")
            or config["exchange"].get("secret") or config.get("fee") != 0.0006):
        parser.error("交卷配置不符合模拟回测要求")

    # 仅挂载最终策略和依赖，保护仓库中的交卷原件。
    room = Path(tempfile.mkdtemp(prefix="ep015-"))
    for name in ("strategies", "backtest_results", "hyperopts", "data"):
        (room / name).mkdir()
    shutil.copy2(submission / "config.json", room)
    shutil.copy2(source, room / "strategies")
    if source.with_suffix(".json").is_file():
        shutil.copy2(source.with_suffix(".json"), room / "strategies")
    for name in ("cross_sectional_base.py", "ExampleXSMomentum.py"):
        shutil.copy2(HERE / name, room / "strategies")
    shutil.copy2(HERE / "EP004ValidLoss.py", room / "hyperopts")
    print(f"已核对 {len(manifest)} 份行情。回测目录 {room}", flush=True)

    runtime = load(HERE / "runtime.json")
    if holdout:
        userdir = "/freqtrade/user_data"
        cmd = [
            "docker", "run", "--rm", "--pull=never",
            "--mount", f"type=bind,source={room},target={userdir}",
            "--mount", f"type=bind,source={data},target={userdir}/data,readonly",
            "--mount", f"type=bind,source={room / 'strategies'},target={userdir}/strategies,readonly",
            "--workdir", "/freqtrade", runtime["image_reference"], "backtesting",
            "--userdir", userdir, "--config", f"{userdir}/config.json",
            "--strategy", strategy, "--cache", "none", "--fee", "0.0006",
            "--timerange", "20250701-20261201", "--export", "trades",
            "--backtest-directory", f"{userdir}/backtest_results",
            "--notes", "EP015_HOLDOUT_" + by_strategy[strategy]["run_dir"],
        ]
        print(subprocess.list2cmdline(cmd) if sys.platform == "win32" else shlex.join(cmd), flush=True)
        if not args.run:
            return 0
    else:
        runtime["data_dir"] = str(data)
        (room / "runtime.json").write_text(json.dumps(runtime), encoding="utf-8")
        shutil.copy2(HERE / "run_freqtrade.py", room)
        cmd = [sys.executable, "run_freqtrade.py", "backtest", "--strategy", strategy,
               "--period", args.period]
        if not args.run:
            cmd.append("--print-command")
    return subprocess.run(cmd, cwd=room).returncode


if __name__ == "__main__":
    sys.exit(main())
