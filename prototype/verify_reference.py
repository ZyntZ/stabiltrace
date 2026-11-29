"""Re-run after Rscript reference_benchmark.R. No company data are used."""
from pathlib import Path
import json
import numpy as np,pandas as pd
from stabiltrace.engine import fit_analysis,mean_limit
P=Path(__file__).resolve().parent
(P/"outputs").mkdir(exist_ok=True)
reference=pd.read_parquet(P/"reference/all_reference_results.parquet")
curves=pd.read_parquet(P/"reference/all_reference_curves.parquet")
rows=[]
for _,r in reference.iterrows():
 d=pd.read_csv(P/"data"/(r["case"]+".csv"));di="decrease" if r.direction=="lower" else "increase"
 a=fit_analysis(d,r.spec,di)
 f={k:np.asarray(v) if k in ("beta","cov_unscaled") else v for k,v in a["fit"].items()}
 m={"pooled":"cics","common_slope":"dics","separate":"dids"}[a["model"]]
 maxdiff=0.
 for k,b in enumerate(a["batches"]):
  for t in (0,12,24):
   lim,mean=mean_limit(f,a["model"],k,len(a["batches"]),[t],di)
   rr=curves[(curves["case"]==r["case"])&(curves.batch==b)&(curves.time==t)].iloc[0]
   maxdiff=max(maxdiff,abs(float(mean[0])-rr["mean"]),abs(float(lim[0])-rr["lower" if di=="decrease" else "upper"]))
 rows.append(dict(case=r["case"],n=len(d),model=a["model"],reference_model=r.model,model_match=m==r.model,root_months=a["crossing_months"],reference_root_months=r.root_aligned,root_abs_difference=abs(a["crossing_months"]-r.root_aligned),p_slope_diff=abs(a["p_slope"]-r.p_slope),p_intercept_diff=abs(a["p_intercept"]-r.p_intercept),max_bound_abs_diff=maxdiff,diagnostic_flags=";".join(a["diagnostics"])))
b=pd.DataFrame(rows);b.to_csv(P/"outputs/reference_comparison.csv",index=False)
s=dict(runs=len(b),unique_inputs=22,models_match=int(b.model_match.sum()),max_root_abs_diff_month=b.root_abs_difference.max(),max_p_diff=max(b.p_slope_diff.max(),b.p_intercept_diff.max()),max_bound_abs_diff=b.max_bound_abs_diff.max(),reference_version="expirest 0.1.7",cases_flagged_for_review=int(b.diagnostic_flags.ne("").sum()))
(P/"outputs/reference_summary.json").write_text(json.dumps(s,indent=2))
assert b.model_match.all()
assert s["max_root_abs_diff_month"]<3e-5
assert s["max_p_diff"]<1e-10
print(json.dumps(s,indent=2))
