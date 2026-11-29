from pathlib import Path
import json, sys
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'prototype';sys.path.insert(0,str(P))
from stabiltrace.engine import fit_analysis, mean_limit
ref=pd.read_parquet(P/'reference_rerun/all_reference_results.parquet')
pub=pd.read_parquet(P/'reference/published_reference.parquet')
rows=[];naive=[]
for _,r in pd.concat([ref,pub],ignore_index=True).iterrows():
 case=r['case'];d=pd.read_csv(P/'data'/f'{case}.csv');side='increase' if case=='exp2' or case.startswith('pavcnik') else 'decrease'
 a=fit_analysis(d,float(r.spec),side)
 z=d.copy();z['batch']='pooled';na=fit_analysis(z,float(r.spec),side,strict=False)
 rows.append({'case':case,'n':len(d),'model':a['model'],'model_match':a['model']=={'cics':'pooled','dics':'common_slope','dids':'separate'}[r.model],'root_python':a['crossing_months'],'root_R':r.root_aligned,'root_abs_error_months':abs(a['crossing_months']-r.root_aligned),'p_slope_abs_error':abs(a['p_slope']-r.p_slope),'p_intercept_abs_error':abs(a['p_intercept']-r.p_intercept),'diagnostics':';'.join(a['diagnostics'])})
 naive.append({'case':case,'controlled_months':a['crossing_months'],'naive_pooled_months':na['crossing_months'],'inflation_months':na['crossing_months']-a['crossing_months']})
result=pd.DataFrame(rows);result.to_csv(ROOT/'qa/reference_comparison.csv',index=False)
pd.DataFrame(naive).to_csv(ROOT/'qa/naive_pooling_comparison.csv',index=False)
unique=set()
for case in ref['case']:
 d=pd.read_csv(P/'data'/f'{case}.csv');unique.add(d[['batch','time_month','value','unit']].sort_values(['batch','time_month','value']).to_csv(index=False))
summary={'reference_runs':len(result),'model_matches':int(result.model_match.sum()),'unique_reference_inputs':len(unique)+len(pub),'published_subsets':len(pub),'max_root_abs_error_months':float(result.root_abs_error_months.max()),'max_p_slope_abs_error':float(result.p_slope_abs_error.max()),'max_p_intercept_abs_error':float(result.p_intercept_abs_error.max()),'old_reference_cases_with_diagnostics':int(result.iloc[:len(ref)].diagnostics.ne('').sum()),'published_cases_with_diagnostics':int(result.iloc[len(ref):].diagnostics.ne('').sum())}
(ROOT/'qa/reference_summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
