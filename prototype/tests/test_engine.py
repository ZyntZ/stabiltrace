import json,hashlib,copy
from pathlib import Path
import numpy as np,pandas as pd,pytest
from stabiltrace.engine import *
BASE=Path(__file__).resolve().parents[1]
@pytest.fixture
def good():return pd.read_csv(BASE/"data/synthetic_linear.csv")
@pytest.fixture
def ctx():return json.loads((BASE/"data/synthetic_context.json").read_text())

@pytest.mark.parametrize("bad",[np.nan,np.inf,-np.inf])
def test_nonfinite(good,bad):
 good.loc[2,"value"]=bad
 r=safe_analyze(good,95);assert r["status"]=="INVALID_DATA" and r["analysis"] is None
@pytest.mark.parametrize("field,val",[("time_month",-1),("record_id",None),("batch",""),("unit",None),("value","oops")])
def test_bad_fields(good,field,val):
 good[field]=good[field].astype(object);good.loc[0,field]=val
 assert safe_analyze(good,95)["status"]=="INVALID_DATA"
@pytest.mark.parametrize("direction",["decreas","up",None])
def test_bad_direction(good,direction):assert safe_analyze(good,95,direction)["status"]=="INVALID_DATA"
@pytest.mark.parametrize("spec",[np.nan,np.inf,-np.inf])
def test_bad_spec(good,spec):assert safe_analyze(good,spec)["status"]=="INVALID_DATA"
def test_mixed_units(good):
 good.loc[0,"unit"]="mg";assert safe_analyze(good,95)["status"]=="INVALID_DATA"
def test_duplicate_record(good):
 good.loc[1,"record_id"]=good.loc[0,"record_id"];assert safe_analyze(good,95)["status"]=="INVALID_DATA"
def test_real_repeat_allowed(good):
 row=good.iloc[[0]].copy();row["record_id"]="independent_replicate";d=pd.concat([good,row]);assert fit_analysis(d,95)["n"]==22
@pytest.mark.parametrize("n",[1,2])
def test_strict_batches(good,n):assert safe_analyze(good[good.batch.isin(["A","B"][:n])],95)["status"]=="INVALID_DATA"
def test_exploratory(good):assert fit_analysis(good[good.batch=="A"],95,strict=False)["n"]==7
def test_empty(good):assert safe_analyze(good.iloc[:0],95)["status"]=="INVALID_DATA"
def test_missing(good):assert safe_analyze(good.drop(columns="unit"),95)["status"]=="INVALID_DATA"
def test_time_rank(good):
 good["time_month"]=0;assert safe_analyze(good,95)["status"]=="INVALID_DATA"
def test_clean_pipeline(good,ctx):
 r=safe_analyze(good,95,context=ctx)
 assert r["status"]=="ANALYSIS_COMPLETE_NOT_APPROVAL"
 assert r["requested_assessment"]["result"]=="WITHIN_SCREENED_LIMITS_NOT_APPROVED"
 assert r["rule"]["rule_id"]=="EAEU_69_217_ANALYSIS"
def test_excess_request(good,ctx):
 ctx["requested_months"]=55;r=safe_analyze(good,95,context=ctx)
 assert r["requested_assessment"]["result"]=="EXCEEDS_SCREENED_LIMITS"
def test_independence_not_assumed(good,ctx):
 ctx.pop("independent_observations_confirmed");r=safe_analyze(good,95,context=ctx);assert r["status"]=="EXPERT_REVIEW_REQUIRED" and r["requested_assessment"] is None
@pytest.mark.parametrize("X",[6,9,12,24])
@pytest.mark.parametrize("branch",["215","217stat","217nostat","219nostat","219conflict","220"])
def test_rule_branches(ctx,X,branch):
 if branch=="215":ctx.update(low_change_variability=True,omission_justified=True);expected=min(2*X,X+12)
 if branch=="217stat":expected=min(2*X,X+12)
 if branch=="217nostat":ctx.update(analysis_performed=False);expected=min(1.5*X,X+6)
 if branch=="219nostat":ctx.update(accelerated_change=True,intermediate_change=False,analysis_performed=False);expected=X+3
 if branch=="219conflict":ctx.update(accelerated_change=True,intermediate_change=False);expected=None
 if branch=="220":ctx.update(accelerated_change=True,intermediate_change=True);expected=X
 r=extrapolation_rule(X,ctx)
 assert r["ceiling_months"]==expected
 if branch=="219conflict":assert r["status"]=="REGULATORY_CONFLICT_REVIEW"
@pytest.mark.parametrize("patch",[{"storage":"fridge"},{"product_scope":"biological"},{"accelerated_change":None},{"supporting_evidence":False},{"expert_classification_confirmed":False},{"accelerated_change":"no"},{"typo":True},{"profile":"ICH"}])
def test_rule_refusals(ctx,patch):
 ctx.update(patch);r=extrapolation_rule(24,ctx);assert r["ceiling_months"] is None
@pytest.mark.parametrize("kind",["zero_slope","near_zero","increase","baseline_oos","curvature","degenerate"])
def test_edge_trends(good,ctx,kind):
 t=good.time_month.to_numpy();rng=np.random.default_rng(10)
 if kind=="zero_slope":good["value"]=100+rng.normal(0,.1,len(t))
 if kind=="near_zero":good["value"]=100-1e-10*t+rng.normal(0,.1,len(t))
 if kind=="increase":good["value"]=.01*t+rng.normal(0,.01,len(t))
 if kind=="baseline_oos":good["value"]=94-.1*t+rng.normal(0,.1,len(t))
 if kind=="curvature":good["value"]=100-.01*t*t+rng.normal(0,.01,len(t))
 if kind=="degenerate":good["value"]=100-.1*t
 r=fit_analysis(good,.5 if kind=="increase" else 95,direction="increase" if kind=="increase" else "decrease")
 if kind in ("zero_slope","near_zero"):assert r["status"]=="NO_CROSSING_WITHIN_HORIZON" and r["crossing_months"] is None
 if kind=="increase":assert r["status"]=="CROSSING_FOUND"
 if kind=="baseline_oos":assert r["status"]=="CONFIDENCE_BOUND_FAILS_AT_BASELINE" and r["crossing_months"] is None
 if kind=="curvature":assert "CURVATURE_REVIEW" in r["diagnostics"]
 if kind=="degenerate":assert "DEGENERATE_RESIDUAL_VARIANCE" in r["diagnostics"]
def test_json_finite(good,ctx):json.dumps(safe_analyze(good,95,context=ctx),allow_nan=False)
def test_provenance(good,ctx):
 a=safe_analyze(good,95,context=ctx);b=safe_analyze(good,95,context=ctx);assert a==b
 good.loc[0,"value"]+=.1;c=safe_analyze(good,95,context=ctx)
 assert c["provenance"]["canonical_input_sha256"]!=a["provenance"]["canonical_input_sha256"]
def test_unknown_no_inf(ctx):assert extrapolation_rule(12,{**ctx,"storage":"unknown"})["ceiling_months"] is None

REF=pd.read_parquet(BASE/"data/reference_expected.parquet")
@pytest.mark.parametrize("case",REF["case"].tolist())
def test_external_reference(case):
 r=REF[REF["case"]==case].iloc[0];d=pd.read_csv(BASE/"data"/(case+".csv"))
 a=fit_analysis(d,r.spec,"decrease" if r.direction=="lower" else "increase")
 assert a["model"]=={"cics":"pooled","dics":"common_slope","dids":"separate"}[r.model]
 assert abs(a["crossing_months"]-r.root_aligned)<3e-5
 assert abs(a["p_slope"]-r.p_slope)<1e-10
 assert abs(a["p_intercept"]-r.p_intercept)<1e-10

def test_row_order_invariant(good):
 a=fit_analysis(good,95);b=fit_analysis(good.sample(frac=1,random_state=7),95)
 assert a["crossing_months"]==b["crossing_months"]
def test_affine_units_invariant(good):
 a=fit_analysis(good,95);good["value"]=good.value*10+3
 b=fit_analysis(good,953)
 assert abs(a["crossing_months"]-b["crossing_months"])<1e-7
