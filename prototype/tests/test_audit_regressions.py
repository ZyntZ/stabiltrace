import json
import subprocess
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from stabiltrace.engine import safe_analyze, fit_analysis, extrapolation_rule, ols
BASE=Path(__file__).resolve().parents[1]
@pytest.fixture
def data(): return pd.read_csv(BASE/'data/synthetic_linear.csv')
@pytest.fixture
def context(): return json.loads((BASE/'data/synthetic_context.json').read_text())
@pytest.mark.parametrize('ctx',[[1],'bad',True,False,3,[]])
def test_context_type(data,ctx):
    assert safe_analyze(data,95,context=ctx)['status']=='INVALID_CONTEXT'
@pytest.mark.parametrize('value',[float('nan'),float('inf'),object()])
def test_finite_json_context(data,context,value):
    context['attribute']=value
    assert safe_analyze(data,95,context=context)['status']=='INVALID_CONTEXT'
@pytest.mark.parametrize('spec',[True,False,'95',[95],None,complex(95,0)])
def test_strict_spec(data,context,spec):
    assert safe_analyze(data,spec,context=context)['status']=='INVALID_DATA'
@pytest.mark.parametrize('col',['value','time_month'])
def test_boolean_measurement(data,context,col):
    data[col]=data[col].astype(object);data.loc[0,col]=True
    assert safe_analyze(data,95,context=context)['status']=='INVALID_DATA'
def test_trim_duplicate_id(data,context):
    data.loc[1,'record_id']=' '+data.loc[0,'record_id']+' '
    assert safe_analyze(data,95,context=context)['reason']=='DUPLICATE_RECORD_ID'
def test_duplicate_columns(data):
    data=pd.concat([data,data[['value']]],axis=1)
    assert safe_analyze(data,95)['reason']=='DUPLICATE_COLUMNS'
def test_canonical_row_column_order(data,context):
    a=safe_analyze(data,95,context=context)
    b=safe_analyze(data.sample(frac=1,random_state=6)[list(reversed(data.columns))],95,context=context)
    assert a['provenance']==b['provenance']
def test_settings_tracked(data,context):
    a=safe_analyze(data,95,context=context);b=safe_analyze(data,96,context=context)
    assert a['provenance']['settings_sha256']!=b['provenance']['settings_sha256']
    assert a['provenance']['canonical_input_sha256']==b['provenance']['canonical_input_sha256']
def test_svd_covariance_large_scale():
    t=np.arange(7)*1e7;X=np.c_[np.ones(7),t];y=100-1e-7*t+np.array([.1,-.1,.05,0,-.02,.03,-.08])
    f=ols(X,y)
    assert np.allclose(f['cov_unscaled'],np.linalg.inv(X.T@X),rtol=1e-8,atol=1e-16)
def test_confidence_failure_not_observed_oos(data):
    data['value']=95.05+np.tile([.01,.08,.02,.07,.03,.06,.04],3)
    r=fit_analysis(data,95.02)
    assert 'OBSERVED_OUT_OF_SPEC' not in r['diagnostics']
    # API never calls a model confidence-bound failure a laboratory OOS.
    assert r['status']!='OUT_OF_SPEC_AT_BASELINE'
@pytest.mark.parametrize('ctx',[[1],True,'x',None])
def test_rules_bad_context(ctx): assert extrapolation_rule(12,ctx)['notes']==['CONTEXT_OBJECT_REQUIRED']
@pytest.mark.parametrize('duration',[True,'12',None,float('inf')])
def test_rules_bad_duration(context,duration): assert extrapolation_rule(duration,context)['notes']==['INVALID_OBSERVATION_DURATION']
def test_cli_bad_context(tmp_path):
    ctx=tmp_path/'bad.json';ctx.write_text('[1]')
    r=subprocess.run([sys.executable,'-m','stabiltrace','--input',str(BASE/'data/synthetic_linear.csv'),'--context',str(ctx),'--spec','95','--out',str(tmp_path/'report')],capture_output=True,text=True)
    assert r.returncode==2
    assert json.loads((tmp_path/'report.json').read_text())['status']=='INVALID_CONTEXT'
def test_cli_missing_file(tmp_path):
    r=subprocess.run([sys.executable,'-m','stabiltrace','--input',str(tmp_path/'missing.csv'),'--context',str(tmp_path/'ctx.json'),'--spec','95','--out',str(tmp_path/'report')],capture_output=True,text=True)
    assert r.returncode==2
    assert json.loads((tmp_path/'report.json').read_text())['status']=='INPUT_READ_ERROR'
def test_cli_leading_zero_ids(tmp_path):
    data=pd.read_csv(BASE/'data/synthetic_linear.csv');data['record_id']=[f'{i:03d}' for i in range(len(data))]
    csv=tmp_path/'data.csv';data.to_csv(csv,index=False)
    r=subprocess.run([sys.executable,'-m','stabiltrace','--input',str(csv),'--context',str(BASE/'data/synthetic_context.json'),'--spec','95','--out',str(tmp_path/'report')],capture_output=True,text=True)
    assert r.returncode==0
    assert '000' in (tmp_path/'report.html').read_text()

@pytest.mark.parametrize('field,value',[('attribute',True),('conditions',[1]),('attribute',' ')])
def test_metadata_string_required(data,context,field,value):
    context[field]=value;r=safe_analyze(data,95,context=context)
    assert r['requested_assessment'] is None and r['status']=='EXPERT_REVIEW_REQUIRED'
def test_giant_requested_integer(data,context):
    context['requested_months']=10**400
    r=safe_analyze(data,95,context=context)
    assert 'INVALID_REQUESTED_PERIOD' in r['review_reasons']
def test_missing_curvature_blocks(data,context):
    data=data[data.time_month.isin([0,12,24])]
    r=safe_analyze(data,95,context=context)
    assert 'CURVATURE_NOT_EVALUABLE' in r['review_reasons']
def test_exact_quadratic_detected(data,context):
    data['value']=100-.01*data.time_month**2
    r=safe_analyze(data,95,context=context)
    assert 'CURVATURE_REVIEW' in r['review_reasons']
@pytest.mark.parametrize('scale',[1e-9,1,1e8])
def test_degenerate_no_numeric_crossing(data,scale):
    data['value']=(100-.1*data.time_month)*scale
    r=fit_analysis(data,95*scale)
    assert r['status']=='DEGENERATE_NOT_ESTIMABLE' and r['crossing_months'] is None
def test_cli_duplicate_json_key(tmp_path):
    ctx=tmp_path/'context.json';ctx.write_text('{"expert_classification_confirmed":false,"expert_classification_confirmed":true}')
    r=subprocess.run([sys.executable,'-m','stabiltrace','--input',str(BASE/'data/synthetic_linear.csv'),'--context',str(ctx),'--spec','95','--out',str(tmp_path/'report')],capture_output=True,text=True)
    assert r.returncode==2
    assert 'DUPLICATE_CONTEXT_KEY' in json.loads((tmp_path/'report.json').read_text())['reason']

PUB=pd.read_parquet(BASE/'reference/published_reference.parquet')
@pytest.mark.parametrize('case',PUB['case'].tolist())
def test_published_external_reference(case):
    row=PUB.set_index('case').loc[case]
    data=pd.read_csv(BASE/'data'/f'{case}.csv')
    r=fit_analysis(data,float(row.spec),'increase')
    assert r['model']=={'cics':'pooled','dics':'common_slope','dids':'separate'}[row.model]
    assert abs(r['crossing_months']-row.root_aligned)<3e-5
    assert abs(r['p_slope']-row.p_slope)<1e-10
    assert abs(r['p_intercept']-row.p_intercept)<1e-10

def test_overflow_safe_json(data,context):
    data['value']=np.tile([1e308,-1e308,1e308,-1e308,1e308,-1e308,1e308],3)
    r=safe_analyze(data,95,context=context)
    assert r['status']=='INVALID_DATA'
    json.dumps(r,allow_nan=False)
def test_numpy_bool_mode_json(data,context):
    r=safe_analyze(data,95,context=context,strict=np.bool_(True))
    json.dumps(r,allow_nan=False)
def test_failed_confidence_has_no_time(data):
    r=fit_analysis(data,101)
    assert r['status']=='CONFIDENCE_BOUND_FAILS_AT_BASELINE'
    assert r['crossing_months'] is None
    assert all(z['months'] is None for z in r['per_batch'].values())
