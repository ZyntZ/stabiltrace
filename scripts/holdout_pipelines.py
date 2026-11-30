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
dp=ROOT/'qa/holdout_design.json'
if dp.exists():design=json.loads(dp.read_text())
else:design={'seed_hetero':20261105,'n':1000,'cases':[{'id':'holdout_hetero','slopes':[-.10,-.12,-.145],'request':35,'sigma':.35},{'id':'holdout_control_near_limit','slopes':[-.10,-.12,-.115],'request':36,'sigma':.35}],'control_seed_offset':1,'scope':'Two scenarios; the control is not equivalent to identical batches and is not evidence for approval quality. Probabilities are Monte Carlo scenario properties.'}
(ROOT/'qa/holdout_design.json').write_text(json.dumps(design,ensure_ascii=False,indent=2))
seed=design['seed_hetero'];N=design['n'];rows=[];examples=[]
for item in design['cases']:
 scenario=item['id'];slopes=item['slopes'];req=item['request']
 rng=np.random.default_rng(seed if 'hetero' in scenario else seed+design.get('control_seed_offset',1));idx=np.repeat(np.arange(3),7);times=D.time_month.to_numpy()
 for k in range(N):
  d=D.copy();d['value']=100+np.array(slopes)[idx]*times+rng.normal(0,item['sigma'],len(D));context={**ctx,'requested_months':req}
  a=old.safe_analyze(d,95,context=context);b=new.safe_analyze(d,95,context=context)
  yes=lambda x:x.get('requested_assessment') is not None and x['requested_assessment']['result']=='WITHIN_SCREENED_LIMITS_NOT_APPROVED'
  truth=float(np.min(100+np.array(slopes)*req));row={'scenario':scenario,'replicate':k,'request_months':req,'true_worst_mean_at_request':truth,'old_inside':yes(a),'new_inside':yes(b),'model':a['analysis']['model'],'new_reasons':';'.join(b['review_reasons'])};rows.append(row)
  if len(examples)<1 and yes(a) and not yes(b) and scenario.startswith('heterogeneous'):
   d.to_csv(NEW/'data/model_selection_challenge.csv',index=False);(NEW/'data/model_selection_challenge_context.json').write_text(json.dumps(context,ensure_ascii=False,indent=2));examples.append(row)
raw=pd.DataFrame(rows);raw.to_csv(ROOT/'qa/holdout_pipeline_raw.csv',index=False)
summary=[]
for name,g in raw.groupby('scenario',sort=False):
 for ver in ['old','new']:
  k=int(g[ver+'_inside'].sum());lo,hi=stats.binomtest(k,len(g)).proportion_ci(method='wilson');summary.append({'scenario':name,'version':ver,'n':len(g),'inside_count':k,'inside_rate':k/len(g),'wilson_low':lo,'wilson_high':hi,'truth_at_requested_time':float(g.true_worst_mean_at_request.iloc[0])})
s=pd.DataFrame(summary);s.to_csv(ROOT/'qa/holdout_pipeline_summary.csv',index=False)
print(s.to_string(index=False))
