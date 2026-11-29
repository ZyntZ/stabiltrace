from pathlib import Path
import sys,json,importlib.util
import numpy as np
import pandas as pd
from scipy import stats
ROOT=Path(__file__).resolve().parents[1];NEW=ROOT/'prototype';OLD=ROOT/'reference_implementations'/'baseline'
# Load both packages under independent names; relative __version__ import remains valid.
import importlib
sys.path.insert(0,str(NEW));import stabiltrace.engine as new
spec=importlib.util.spec_from_file_location('old_stabiltrace',OLD/'stabiltrace/__init__.py',submodule_search_locations=[str(OLD/'stabiltrace')]);pkg=importlib.util.module_from_spec(spec);sys.modules['old_stabiltrace']=pkg;spec.loader.exec_module(pkg)
old=importlib.import_module('old_stabiltrace.engine')
D=pd.read_csv(NEW/'data/synthetic_linear.csv');ctx=json.loads((NEW/'data/synthetic_context.json').read_text())
seed=20261105;N=1000;rows=[];examples=[]
for scenario,slopes,req in [('heterogeneous_request36',[-.10,-.12,-.14],36),('identical_request24',[-.12,-.12,-.12],24)]:
 rng=np.random.default_rng(seed if 'heterogeneous' in scenario else seed+1);idx=np.repeat(np.arange(3),7);times=D.time_month.to_numpy()
 for k in range(N):
  d=D.copy();d['value']=100+np.array(slopes)[idx]*times+rng.normal(0,.35,len(D));context={**ctx,'requested_months':req}
  a=old.safe_analyze(d,95,context=context);b=new.safe_analyze(d,95,context=context)
  yes=lambda x:x.get('requested_assessment') is not None and x['requested_assessment']['result']=='WITHIN_SCREENED_LIMITS_NOT_APPROVED'
  truth=float(np.min(100+np.array(slopes)*req));row={'scenario':scenario,'replicate':k,'request_months':req,'true_worst_mean_at_request':truth,'old_inside':yes(a),'new_inside':yes(b),'model':a['analysis']['model'],'new_reasons':';'.join(b['review_reasons'])};rows.append(row)
  if len(examples)<1 and yes(a) and not yes(b) and scenario.startswith('heterogeneous'):
   d.to_csv(NEW/'data/model_selection_challenge.csv',index=False);(NEW/'data/model_selection_challenge_context.json').write_text(json.dumps(context,ensure_ascii=False,indent=2));examples.append(row)
raw=pd.DataFrame(rows);raw.to_csv(ROOT/'qa/full_pipeline_monte_carlo.csv',index=False)
summary=[]
for name,g in raw.groupby('scenario',sort=False):
 for ver in ['old','new']:
  k=int(g[ver+'_inside'].sum());lo,hi=stats.binomtest(k,len(g)).proportion_ci(method='wilson');summary.append({'scenario':name,'version':ver,'n':len(g),'inside_count':k,'inside_rate':k/len(g),'wilson_low':lo,'wilson_high':hi,'truth_at_requested_time':float(g.true_worst_mean_at_request.iloc[0])})
s=pd.DataFrame(summary);s.to_csv(ROOT/'qa/full_pipeline_summary.csv',index=False)
(ROOT/'qa/full_pipeline_design.json').write_text(json.dumps({'seed_heterogeneous':seed,'seed_control':seed+1,'replicates_each':N,'sigma':.35,'independent_normal_errors':True,'batch_intercepts':[100,100,100],'times':[0,3,6,9,12,18,24],'truth_threshold':95,'scope':'All metadata flags are synthetic assumptions; probabilities are Monte Carlo scenario properties, not patient risk, industry frequencies or regulatory guarantees. New gate is a conservative exploratory veto, not a replacement estimator.'},ensure_ascii=False,indent=2))
print(s.to_string(index=False));print('Challenge example',examples)
