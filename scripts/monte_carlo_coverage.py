from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
from scipy import stats
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'prototype';sys.path.insert(0,str(P))
from stabiltrace.engine import designs,vector
N=10000;SEED=20261104
rng=np.random.default_rng(SEED)
times=np.array([0,3,6,9,12,18,24.]);t=np.tile(times,3);idx=np.repeat(np.arange(3),7);B=3
Xs=designs(idx,t,B);pinv={m:np.linalg.pinv(x) for m,x in Xs.items()};df={m:len(t)-x.shape[1] for m,x in Xs.items()}
# All comparisons evaluate at a fixed point where true mean of the worst studied batch is 95.
scenarios=[
 {'id':'identical','label':'Одинаковые серии, независимый шум','intercepts':[100,100,100],'slopes':[-.12,-.12,-.12],'sigma':.35,'rho':0,'repeats':1},
 {'id':'small_slope_difference','label':'Малое различие наклонов','intercepts':[100,100,100],'slopes':[-.10,-.12,-.14],'sigma':.35,'rho':0,'repeats':1},
 {'id':'small_intercept_difference','label':'Малое различие начальных уровней','intercepts':[100,100.15,100.30],'slopes':[-.12,-.12,-.12],'sigma':.35,'rho':0,'repeats':1},
 {'id':'correlated','label':'Временная корреляция rho=0,7','intercepts':[100,100,100],'slopes':[-.12,-.12,-.12],'sigma':.35,'rho':.7,'repeats':1},
]
rows=[];raw=[]
for sc in scenarios:
 intercept=np.array(sc['intercepts']);slope=np.array(sc['slopes']);true_cross=float(np.min((95-intercept)/slope));mu=intercept[idx]+slope[idx]*t
 if sc['rho']:
  cov=sc['rho']**np.abs(np.arange(7)[:,None]-np.arange(7)[None,:]);L=np.linalg.cholesky(cov)
  errors=(rng.normal(size=(N,3,7))@L.T).reshape(N,21)*sc['sigma']
 else:errors=rng.normal(0,sc['sigma'],size=(N,21))
 y=mu[None,:]+errors
 fits={}
 for m,x in Xs.items():
  beta=y@pinv[m].T;res=y-beta@x.T;rss=np.einsum('ni,ni->n',res,res)
  fits[m]=(beta,rss)
 ps=stats.f.sf(np.maximum(0,(fits['common_slope'][1]-fits['separate'][1])/2)/(fits['separate'][1]/df['separate']),2,df['separate'])
 pi=stats.f.sf(np.maximum(0,(fits['pooled'][1]-fits['common_slope'][1])/2)/(fits['common_slope'][1]/df['common_slope']),2,df['common_slope'])
 chosen=np.where(ps<.25,'separate',np.where(pi<.25,'common_slope','pooled'))
 # At true worst-batch crossing: all selected lower bounds>95 => at least one true curve is outside its bound.
 # This is an event at a fixed t*, not a directly estimated probability for a real drug.
 for method in ['selected','fixed_separate']:
  min_bound=np.empty(N)
  for m in Xs:
   which=(chosen==m) if method=='selected' else np.full(N,m=='separate')
   if not np.any(which):continue
   beta,rss=fits[m];cov=pinv[m]@pinv[m].T
   xx=np.vstack([vector(m,k,3,[true_cross])[0] for k in range(3)])
   mean=beta[which]@xx.T;se=np.sqrt(rss[which,None]/df[m]*np.einsum('bi,ij,bj->b',xx,cov,xx)[None,:])
   min_bound[which]=(mean-stats.t.ppf(.95,df[m])*se).min(axis=1)
  count=int(np.sum(min_bound>95));lo,hi=stats.binomtest(count,N).proportion_ci(confidence_level=.95,method='wilson')
  rows.append({'scenario':sc['id'],'label':sc['label'],'method':method,'n':N,'event_count':count,'event_rate':count/N,'wilson_low':lo,'wilson_high':hi,'true_worst_crossing':true_cross,'pooled_fraction':float(np.mean(chosen=='pooled')),'common_slope_fraction':float(np.mean(chosen=='common_slope')),'separate_fraction':float(np.mean(chosen=='separate'))})
 result=pd.DataFrame(rows)
result.to_csv(ROOT/'qa/monte_carlo_coverage.csv',index=False)
(ROOT/'qa/monte_carlo_design.json').write_text(json.dumps({'seed':SEED,'replicates_per_scenario':N,'scenarios':scenarios,'event_definition':'At fixed true earliest mean crossing t*, all fitted lower mean confidence bounds exceed 95. Not patient risk; not full pipeline approval; rule/diagnostics excluded.','fixed_separate_note':'More conservative comparator, not necessarily efficient or optimal; no new regulatory recommendation.'},ensure_ascii=False,indent=2))
print(result.to_string(index=False))
