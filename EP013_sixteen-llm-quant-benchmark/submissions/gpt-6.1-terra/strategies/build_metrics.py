import json,zipfile,math,datetime,statistics
from pathlib import Path
spec={'train':('backtest-result-2026-11-30_14-38-25.zip','2021-01-01','2024-07-01'),'valid':('backtest-result-2026-11-30_14-38-21.zip','2024-07-01','2025-06-30')}
out={'model':'DualTrend','seed':42,'factors':['33日均线与100日均线偏离'],'timeframe':'1d','epochs_used':40,'strategy_family':'双向时间序列趋势','turnover_control':'日线、均线平滑及阈值；优化结果退出阈值高于入场阈值，存在重叠并不构成滞后带','fee_bps':6,'slippage_bps':0,'funding_included':True}
for label,(name,start,end) in spec.items():
 with zipfile.ZipFile(Path('backtest_results')/name) as z:
  n=[n for n in z.namelist() if n.endswith('.json') and 'config' not in n and 'market' not in n][0]; s=json.loads(z.read(n))['strategy']['DualTrend']
 a=datetime.date.fromisoformat(start); b=datetime.date.fromisoformat(end); days=(b-a).days; sums={}
 for t in s['trades']:
  d=datetime.date.fromisoformat(t['close_date'][:10]); sums[d]=sums.get(d,0)+t['profit_abs']/10000
 x=[sums.get(a+datetime.timedelta(days=i),0) for i in range(days)]; sd=statistics.stdev(x); sharpe=statistics.mean(x)/sd*math.sqrt(365) if sd else 0
 out[label]={'ann_return':s['cagr'],'sharpe':sharpe,'sortino':s['sortino'],'calmar':s['calmar'],'max_drawdown':s['max_drawdown_account'],'win_rate':s['wins']/s['total_trades'],'profit_factor':s['profit_factor'],'turnover_per_year':s['total_volume']/10000*365/days,'n_trades':s['total_trades'],'sharpe_net_of_costs':sharpe}
Path('metrics.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
print(json.dumps(out,indent=2,ensure_ascii=False))
