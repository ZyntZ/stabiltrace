from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'prototype';sys.path.insert(0,str(P))
from stabiltrace.engine import fit_analysis, validate, designs, ols, nested_p
rows=[]
for case in pd.read_parquet(P/'reference/published_reference.parquet')['case']:
 d=pd.read_csv(P/'data'/f'{case}.csv');spec=1.5 if 'docetaxel' in case else 1.2 if 'pemetrexed' in case else .8
 a=fit_analysis(d,spec,'increase');norm=validate(d,spec,'increase');labs,ix=np.unique(norm.batch,return_inverse=True);t=norm.time_month.to_numpy();y=norm.value.to_numpy()
 X=designs(ix,t,len(labs))[a['model']];reduced=ols(X,y)
 cat=pd.get_dummies(norm.time_month.astype(str)).to_numpy(dtype=float);aug=np.c_[X,cat]
 u,sv,vh=np.linalg.svd(aug,full_matrices=False);rank=int(np.sum(sv>sv[0]*max(aug.shape)*np.finfo(float).eps));q=rank-X.shape[1]
 full=ols(u[:,:rank],y);p=nested_p(reduced,full,q)
 rows.append({'case':case,'model':a['model'],'q':q,'df':full['df'],'p_time_pattern':p,'p_curvature':a['diagnostic_p']['curvature'],'time_pattern_at_001':p<.01,'time_pattern_at_005':p<.05})
r=pd.DataFrame(rows);r.to_csv(ROOT/'qa/time_pattern_sensitivity.csv',index=False);print(r.to_string(index=False))
