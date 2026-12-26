"""EP014: Backtrader broker for a prevalidated ETF CSV and unshifted targets."""
import argparse
import csv
import hashlib
import json
import math
from datetime import datetime
from itertools import combinations
from pathlib import Path
import backtrader as bt


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(path, header, records):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(header.split(","))
        out.writerows(records)


class ETFCommission(bt.CommInfoBase):
    params = (("commission", 0.0003), ("minimum", 5.0),
              ("stocklike", True), ("percabs", True),
              ("commtype", bt.CommInfoBase.COMM_PERC))

    def _getcommission(self, size, price, pseudoexec):
        return max(self.p.minimum, abs(size)*price*self.p.commission) if size else 0.0


class Replay(bt.Strategy):
    params = (("targets", None), ("labels", None), ("shares", 1000))

    def __init__(self):
        self.fills, self.curve = [], []
        self.pending = None

    def notify_order(self, order):
        if order.status in (order.Submitted, order.Accepted):
            return
        if order.status != order.Completed:
            raise ValueError(f"Order {order.ref}: {order.getstatusname()} at {self.data.datetime.datetime()}")
        idx = len(self.data)-1
        if order.info.signal_index != idx-1 or not math.isclose(order.executed.price, self.data.open[0]):
            raise ValueError("Not filled at next bar open")
        self.fills.append((self.p.labels[idx-1], self.p.labels[idx],
                           int(order.executed.size), order.executed.price, order.executed.comm))
        self.pending = None

    def next(self):
        idx = len(self.data)-1
        if self.pending is not None:
            raise ValueError("Unexpected resting order")
        self.curve.append((self.p.labels[idx], int(self.position.size),
                           self.broker.getcash(), self.broker.getvalue()))
        desired = self.p.targets[idx]*self.p.shares
        if desired != self.position.size:
            self.pending = self.order_target_size(target=desired, exectype=bt.Order.Market)
            self.pending.addinfo(signal_index=idx)

    def stop(self):
        if self.position.size or self.pending is not None:
            raise ValueError("Last position or order still open")


def run(path, timeframe, labels, targets, cash, shares):
    daily = timeframe == "1d"
    cerebro = bt.Cerebro(stdstats=False)
    cerebro.adddata(bt.feeds.GenericCSVData(
        dataname=str(path), datetime=0, open=1, high=2, low=3, close=4,
        volume=5, openinterest=-1, dtformat="%Y-%m-%d" if daily else "%Y-%m-%d %H:%M:%S",
        timeframe=bt.TimeFrame.Days if daily else bt.TimeFrame.Minutes, compression=1 if daily else 60))
    cerebro.broker.setcash(cash)
    cerebro.broker.addcommissioninfo(ETFCommission())
    cerebro.addstrategy(Replay, targets=targets, labels=labels, shares=shares)
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name="dd")
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
    instance = cerebro.run()[0]
    closed = instance.analyzers.trades.get_analysis().total.get("closed", 0)
    if len(instance.curve) != len(labels) or len(instance.fills) != 2*closed:
        raise ValueError("Bar or fill count mismatch")
    fees = sum(x[-1] for x in instance.fills)
    summary = (closed, round(fees, 6), round(cerebro.broker.getvalue()-cash, 6),
               round(instance.analyzers.dd.get_analysis().max.drawdown, 6))
    return summary, instance.fills, instance.curve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prices", type=Path)
    parser.add_argument("signals", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timeframe", choices=["1d","60m"], default="1d")
    parser.add_argument("--cash", type=float, default=10000)
    parser.add_argument("--shares", type=int, default=1000)
    parser.add_argument("--warmup", type=int, default=120)
    a = parser.parse_args()
    if not math.isfinite(a.cash) or a.cash<=0 or a.shares<=0 or a.shares%100:
        parser.error("Use positive cash and shares in lots of 100")
    data = rows(a.prices)
    if a.warmup<1 or len(data)<a.warmup+2:
        parser.error("Need at least one warmup bar and two test bars")
    labels = [r["date"] for r in data]
    if labels != sorted(set(labels)):
        parser.error("Duplicated or unordered bar labels")
    fmt = "%Y-%m-%d" if a.timeframe=="1d" else "%Y-%m-%d %H:%M:%S"
    for row in data:
        if list(row)!=["date","open","high","low","close","volume"]:
            parser.error("Wrong OHLCV schema")
        stamp = datetime.strptime(row["date"],fmt)
        if a.timeframe=="60m" and stamp.strftime("%H:%M:%S") not in ("10:30:00","11:30:00","14:00:00","15:00:00"):
            parser.error("Unexpected Shanghai bar end")
        o,h,l,c,v = map(float,list(row.values())[1:])
        if not (0<l<=min(o,c)<=max(o,c)<=h and v>0 and math.isfinite(h) and math.isfinite(v)):
            parser.error(f"Bad bar {stamp}")
    # Benchmark submits on the final warmup bar so its first fill is the first test open.
    inputs = {"Hold": (["benchmark"], [0]*(a.warmup-1)+[1]*(len(data)-a.warmup-1)+[0,0])}
    for path in a.signals:
        key = path.parent.parent.name if path.name=="signals.csv" else path.stem
        if key in inputs:
            parser.error(f"Duplicate group {key}")
        signal = rows(path)
        if [r["date"] for r in signal]!=labels[a.warmup:] or any(
                list(r)!=["date","target"] or r["target"] not in ("0","1") for r in signal):
            parser.error(f"Signal date, schema or target mismatch in {path}")
        inputs[key] = ([path.parent.name, hashlib.sha256(path.read_bytes()).hexdigest()],
                       [0]*a.warmup+[int(r["target"]) for r in signal])
    if a.out.exists() and any(a.out.iterdir()):
        parser.error("Output directory must be empty")
    summaries, trades, equity, fills, exposure = [], [], [], [], {}
    for name,(meta,targets) in inputs.items():
        metrics, orders, curve = run(a.prices,a.timeframe,labels,targets,a.cash,a.shares)
        summaries.append((name,meta[0],*metrics))
        fills.extend((name,*order) for order in orders)
        for buy,sell in zip(orders[::2],orders[1::2]):
            fees = buy[4]+sell[4]
            pnl = buy[2]*(sell[3]-buy[3])-fees
            trades.append((name,*buy[:4],sell[0],sell[1],sell[3],round(fees,6),round(pnl,6)))
        equity.extend((name,*r) for r in curve[a.warmup:])
        if name!="Hold":
            exposure[name] = {r[0] for r in curve[a.warmup:] if r[1]}
        print(name,metrics)
    overlap=[]
    for x,y in combinations(exposure,2):
        both=len(exposure[x]&exposure[y])
        either=len(exposure[x]|exposure[y])
        overlap.append((x,y,both,either,both/either if either else "N/A"))
    a.out.mkdir(parents=True, exist_ok=True)
    write(a.out/"summary.csv","group,version,closed,fees_cny,net_cny,max_drawdown_pct",summaries)
    write(a.out/"orders.csv","group,signal_bar,fill_bar,quantity,price,fee",fills)
    write(a.out/"trades.csv","group,buy_signal,entry_bar,shares,entry_px,sell_signal,exit_bar,exit_px,fees_cny,net_cny",trades)
    write(a.out/"equity.csv","group,date,shares,cash,equity",equity)
    write(a.out/"overlap.csv","left,right,intersection,union,ratio",overlap)
    info = dict(engine="Backtrader "+bt.__version__,timeframe=a.timeframe,shares=a.shares,
                cash=a.cash,first=labels[a.warmup],last=labels[-1],bars=len(data)-a.warmup,
                prices_sha256=hashlib.sha256(a.prices.read_bytes()).hexdigest(),
                versions_and_hashes={name:x[0] for name,x in inputs.items()})
    (a.out/"run.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
