# -*- coding: utf-8 -*-
"""从最终三份回测 zip 生成 metrics.json（口径与 EP004ValidLoss 一致）。用法：python -I make_metrics.py <train.zip> <valid.zip> <combined.zip>"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
from bt_report import load, metrics, TRAIN_START, VALID_START, VALID_END, ROOT

def clean(m):
    return {k: v for k, v in m.items() if not k.startswith("_")}

tz, vz, cz = sys.argv[1:4]
_, s_tr, tr_tr = load(tz); _, s_va, tr_va = load(vz); _, s_cb, tr_cb = load(cz)
cd = pd.to_datetime(tr_cb["close_date"], utc=True)
m_train = metrics(tr_tr, TRAIN_START, VALID_START, "TRAIN standalone")
m_valid = metrics(tr_va, VALID_START, VALID_END, "VALID standalone")
m_ctr = metrics(tr_cb[cd < VALID_START], TRAIN_START, VALID_START, "TRAIN from combined split")
m_cva = metrics(tr_cb[cd >= VALID_START], VALID_START, VALID_END, "VALID from combined split")
loss = -(m_cva["sharpe"] - 0.5 * max(0.0, m_ctr["sharpe"] - m_cva["sharpe"]))
out = {
  "model": "claude_fable_5_1",
  "seed": 42,
  "factors": ["volmom: 波动率标准化的 114 日(684 根 4h)对数动量 sum(lr)/(std(lr)*sqrt(L))",
              "hpv: 距 201 日(1206 根 4h)最高点的对数回撤 / (std(lr)*sqrt(L))，权重 0.86",
              "score = volmom + 0.86*hpv，脚手架横截面百分位排名 + shift(1)"],
  "timeframe": "4h",
  "epochs_used": 400,
  "strategy_family": "横截面中期趋势/动量多空（cross-sectional trend long-short），多 7 / 空 6，波动率目标配仓，1x 逐仓",
  "turnover_control": "滞后带 exit_buffer=0.32（进榜才开、掉出阈值-0.32 才平）+ 最短持仓 14 根 4h + 最长持仓 22 天（到期实现盈亏、信号仍在则重开）；4h 周期；验证段年换手(开+平名义/初始资金)≈%.0f" % m_valid["turnover_per_year"],
  "fee_bps": 6,
  "slippage_bps": 0,
  "funding_included": True,
  "_metric_definitions": {
    "口径": "与 EP004ValidLoss 一致：按交易平仓日归集 profit_abs（已扣手续费与资金费），除以初始资金 10000 得日收益，无交易日补 0，日历区间两端包含（TRAIN 2021-01-01..2024-07-01，VALID 2024-07-01..2025-06-30），夏普=mean/std*sqrt(365)。",
    "ann_return": "区间内日收益之和 / (区间天数/365)，以初始资金为分母的简单（非复利）年化收益率，小数。",
    "sortino": "mean/下行半方差(按全部天数)*sqrt(365)。",
    "max_drawdown": "日收益累计和曲线相对历史高点的最大回落，以初始资金为分母，小数（正数）。",
    "calmar": "ann_return / max_drawdown。",
    "win_rate": "盈利笔数/总笔数，小数。",
    "profit_factor": "总盈利/总亏损。",
    "turnover_per_year": "Σ(开仓名义+平仓名义)/初始资金/年。",
    "n_trades": "区间内平仓的交易笔数。",
    "sharpe_net_of_costs": "与 sharpe 相同（回测盈亏已净扣 0.06%/侧手续费与资金费率，无滑点）。",
    "train/valid 主数字来源": "分别为独立的 --period train 与 --period valid 回测（各自从空仓、10000 USDT 起步）。_combined_split 为 --period combined 一次回测后按平仓日拆分，即 Hyperopt 目标函数实际看到的数字。",
    "funding_included": "freqtrade 期货回测内置资金费率结算（1h funding_rate + mark 数据），已计入 profit_abs。"
  },
  "train": clean(m_train),
  "valid": clean(m_valid),
  "_train_long_short": {"n_long": m_train["_n_long"], "n_short": m_train["_n_short"], "long_pnl_usdt": m_train["_long_pnl"], "short_pnl_usdt": m_train["_short_pnl"], "fees_usdt": m_train["_fees"], "funding_usdt": m_train["_funding"], "exit_reasons": m_train["_exit_reasons"]},
  "_valid_long_short": {"n_long": m_valid["_n_long"], "n_short": m_valid["_n_short"], "long_pnl_usdt": m_valid["_long_pnl"], "short_pnl_usdt": m_valid["_short_pnl"], "fees_usdt": m_valid["_fees"], "funding_usdt": m_valid["_funding"], "exit_reasons": m_valid["_exit_reasons"]},
  "_combined_split": {"train": clean(m_ctr), "valid": clean(m_cva), "EP004_loss": round(loss, 4),
                      "hyperopt_epoch391_recorded": {"train_sharpe": 0.4465, "valid_sharpe": 2.4249, "loss": -2.4249}},
  "_sources": {"train_zip": os.path.basename(tz), "valid_zip": os.path.basename(vz), "combined_zip": os.path.basename(cz)},
}
json.dump(out, open(os.path.join(ROOT, "metrics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({"train": out["train"], "valid": out["valid"], "combined_split_loss": out["_combined_split"]["EP004_loss"]}, ensure_ascii=False))
