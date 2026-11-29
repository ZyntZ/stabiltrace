from pathlib import Path
import numpy as np,pandas as pd
from scipy import stats
ROOT=Path(__file__).resolve().parents[1]
rng=np.random.default_rng(20261115);N=10000;R=6
base_t=np.tile([0,3,6,9,12,18,24.],3);star=5/.12
sample_noise=rng.normal(0,.35,(N,len(base_t)))
rep_noise=rng.normal(0,.03,(N,len(base_t),R))
y=100-.12*base_t[None,:,None]+sample_noise[:,:,None]+rep_noise
rows=[]
for method in ['independent_sample_means','injections_as_independent']:
 yy=y.mean(axis=2) if method=='independent_sample_means' else y.reshape(N,-1)
 t=base_t if method=='independent_sample_means' else np.repeat(base_t,R)
 X=np.c_[np.ones(len(t)),t];pinv=np.linalg.pinv(X);beta=yy@pinv.T;res=yy-beta@X.T;df=len(t)-2;rss=np.einsum('ni,ni->n',res,res)
 x=np.array([1,star]);se=np.sqrt(rss/df*(x@pinv@pinv.T@x));bound=beta@x-stats.t.ppf(.95,df)*se
 k=int((bound>95).sum());lo,hi=stats.binomtest(k,N).proportion_ci(method='wilson')
 rows.append({'method':method,'n_runs':N,'reported_n':len(t),'event_count':k,'event_rate':k/N,'wilson_low':lo,'wilson_high':hi,'mean_se_at_true_crossing':se.mean()})
s=pd.DataFrame(rows);s.to_csv(ROOT/'qa/pseudoreplication.csv',index=False)
print(s.to_string(index=False))
