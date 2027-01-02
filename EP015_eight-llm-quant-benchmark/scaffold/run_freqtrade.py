"""EP013 开发命令封装。这里只是运行约束，不是宿主机权限沙箱。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys


PAIRS = [f"{s}/USDT:USDT" for s in (
    "BTC ETH SOL BNB XRP DOGE ADA LINK LTC BCH AVAX DOT UNI ATOM NEAR FIL ETC TRX XLM AAVE"
).split()]
PERIODS = {"train": "20210101-20240701", "valid": "20240701-20250630", "combined": "20210101-20250630"}


def build_command(args, root: Path) -> list[str]:
    runtime = json.loads((root / "runtime.json").read_text(encoding="utf-8"))
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    checks = {
        "dry_run": config.get("dry_run") is True,
        "wallet": config.get("dry_run_wallet") == 10000,
        "fee": config.get("fee") == 0.0006,
        "futures": config.get("trading_mode") == "futures",
        "isolated": config.get("margin_mode") == "isolated",
        "pairs": config.get("exchange", {}).get("pair_whitelist") == PAIRS,
        "no_real_key": not config.get("exchange", {}).get("key") and not config.get("exchange", {}).get("secret"),
        "positions": config.get("max_open_trades") == 20,
        "stake": config.get("stake_amount") == "unlimited",
        "balance_ratio": config.get("tradable_balance_ratio") == 0.99,
    }
    failed = [key for key, ok in checks.items() if not ok]
    if failed:
        raise ValueError("基础配置不符合统一规则：" + ", ".join(failed))
    image = runtime["image_reference"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("必须使用冻结的本地image ID，不允许stable自动漂移")
    data = (root / runtime["data_dir"]).resolve()
    if not (data / "binance" / "futures").is_dir():
        raise FileNotFoundError(f"开发数据未部署：{data}")
    cmd = ["docker", "run", "--rm", "--pull=never"]
    if args.offline or args.action == "version":
        cmd += ["--network", "none"]
    cmd += ["--mount", f"type=bind,source={root},target=/freqtrade/user_data",
            "--mount", f"type=bind,source={data},target=/freqtrade/user_data/data,readonly",
            "--workdir", "/freqtrade"]
    if args.action in {"export", "causality"}:
        cmd += ["--entrypoint", "python"]
    cmd += [image]
    cfg = ["--userdir", "/freqtrade/user_data", "--config", "/freqtrade/user_data/config.json"]
    if args.action == "version":
        return cmd + ["--version"]
    if args.action == "list-data":
        return cmd + ["list-data", "--userdir", "/freqtrade/user_data", "--datadir", "/freqtrade/user_data/data/binance", "--trading-mode", "futures"]
    if args.action == "list-strategies":
        return cmd + ["list-strategies"] + cfg
    if args.action in {"backtest", "hyperopt", "causality"}:
        if not args.strategy or not args.strategy.isidentifier():
            raise ValueError("请提供准确的Python策略类名：--strategy 类名")
    if args.action == "backtest":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        return cmd + ["backtesting"] + cfg + [
            "--strategy", args.strategy, "--cache", "none", "--timerange", PERIODS[args.period],
            "--export", "trades", "--backtest-directory", "/freqtrade/user_data/backtest_results",
            "--notes", f"EP013_{args.period}_{stamp}"]
    if args.action == "hyperopt":
        if not 1 <= args.epochs <= 2000:
            raise ValueError("单次epochs必须为1—2000，所有运行累计也不能超过2000")
        return cmd + ["hyperopt"] + cfg + [
            "--strategy", args.strategy, "--hyperopt-loss", "EP004ValidLoss", "--spaces", "buy",
            "--epochs", str(args.epochs), "-j", str(runtime["jobs"]), "--random-state", str(runtime["seed"]),
            "--timerange", PERIODS["combined"]]
    if args.action == "export":
        if not args.model:
            raise ValueError("请提供实际模型名称：--model 名称")
        return cmd + ["/freqtrade/user_data/export_hyperopt.py", "--model", args.model]
    if args.action == "causality":
        return cmd + ["/freqtrade/user_data/factor_causality_check.py", "--strategy", args.strategy]
    raise ValueError("不支持的动作")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["version", "list-data", "list-strategies", "backtest", "hyperopt", "export", "causality"])
    parser.add_argument("--strategy")
    parser.add_argument("--period", choices=PERIODS, default="valid")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--model")
    parser.add_argument("--print-command", action="store_true")
    parser.add_argument("--offline", action="store_true", help="禁用容器网络；若依赖公开市场元数据，可能失败")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    try:
        cmd = build_command(args, root)
        print(subprocess.list2cmdline(cmd), flush=True)
        if args.print_command:
            return 0
        logs = root / "logs"
        logs.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        logpath = logs / f"{stamp}_{args.action}.log"
        record = {"started_utc": stamp, "argv": cmd, "action": args.action, "phase": "development"}
        with (logs / f"{stamp}_{args.action}.command.json").open("x", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
        with logpath.open("x", encoding="utf-8") as log:
            fatal_error = False
            proc = subprocess.Popen(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace")
            try:
                for line in proc.stdout:
                    if " - freqtrade - ERROR - " in line or " - CRITICAL - " in line:
                        fatal_error = True
                    print(line, end="", flush=True)
                    log.write(line)
                    log.flush()
                code = proc.wait()
                if code == 0 and fatal_error:
                    code = 1
            except KeyboardInterrupt:
                proc.terminate()
                proc.wait(timeout=15)
                code = 130
        print(f"退出码={code}；日志={logpath}")
        (logs / f"{stamp}_{args.action}.result.json").write_text(
            json.dumps({**record, "completed_utc": datetime.now(timezone.utc).isoformat(),
                        "return_code": code, "log": logpath.name}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
        return code
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"[未执行] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
