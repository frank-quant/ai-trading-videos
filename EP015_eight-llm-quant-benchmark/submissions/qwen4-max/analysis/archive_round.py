# -*- coding: utf-8 -*-
"""把当前顶层搜索原件归档到 hyperopt_results/roundN/（移动，不删除）。"""
import argparse
import glob
import os
import shutil


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    a = ap.parse_args()
    dst = os.path.join("hyperopt_results", f"round{a.round}")
    os.makedirs(dst, exist_ok=True)
    moved = []
    for fp in glob.glob(os.path.join("hyperopt_results", "*.fthypt")):
        target = os.path.join(dst, os.path.basename(fp))
        if os.path.exists(target):
            raise SystemExit(f"目标已存在，拒绝覆盖: {target}")
        shutil.move(fp, target)
        moved.append(target)
    jl = "hyperopt_trials.jsonl"
    if os.path.exists(jl):
        target = os.path.join(dst, "hyperopt_trials.jsonl")
        if os.path.exists(target):
            raise SystemExit(f"目标已存在，拒绝覆盖: {target}")
        shutil.move(jl, target)
        moved.append(target)
    print(f"归档 round{a.round}: {moved}")


if __name__ == "__main__":
    main()
