import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from stabiltrace.engine import safe_analyze,fit_analysis,model_selection_sensitivity
BASE=Path(__file__).resolve().parents[1]
@pytest.fixture
def d():return pd.read_csv(BASE/'data/synthetic_linear.csv')
@pytest.fixture
def c():return json.loads((BASE/'data/synthetic_context.json').read_text())
@pytest.mark.parametrize('col',['storage_condition','product_id','attribute','orientation','temperature','unexpected'])
def test_no_silent_extra_columns(d,c,col):
 d[col]=['one' if k%2 else 'two' for k in range(len(d))]
 r=safe_analyze(d,95,context=c)
 assert r['status']=='INVALID_DATA' and 'UNRECOGNIZED_COLUMNS' in r['reason']
@pytest.mark.parametrize('col',['value','time_month'])
def test_no_complex_cast(d,c,col):
 d[col]=d[col].astype(complex);d.loc[0,col]+=1j
 r=safe_analyze(d,95,context=c)
 assert r['status']=='INVALID_DATA' and r['reason']=='COMPLEX_NUMERIC_VALUE'
def test_intermediate_without_accelerated_changes_review(d,c):
 c.update(accelerated_change=False,intermediate_change=True)
 r=safe_analyze(d,95,context=c)
 assert r['requested_assessment'] is None and r['status']=='EXPERT_REVIEW_REQUIRED'
@pytest.mark.parametrize('value',[None,False])
def test_unconfirmed_applicability_review(d,c,value):
 c['amenable']=value;r=safe_analyze(d,95,context=c)
 assert r['requested_assessment'] is None
 assert 'STATISTICAL_APPLICABILITY_NOT_CONFIRMED' in r['review_reasons']
def test_rule220_requires_shortening_review(d,c):
 c.update(accelerated_change=True,intermediate_change=True)
 r=safe_analyze(d,95,context=c)
 assert 'SHORTENING_ASSESSMENT_REQUIRED' in r['review_reasons']
 assert r['requested_assessment'] is None
def test_clone_is_not_independent_by_new_id(d,c):
 row=d.iloc[[0]].copy();row['record_id']='different_id';d=pd.concat([d,row],ignore_index=True)
 r=safe_analyze(d,95,context=c)
 assert 'IDENTICAL_MEASUREMENT_CONTENT_REVIEW' in r['review_reasons']
 assert r['requested_assessment'] is None
def test_sensitivity_does_not_replace_main_arithmetic(d,c):
 a=fit_analysis(d,95);r=safe_analyze(d,95,context=c)
 assert r['analysis']==a
 assert r['model_sensitivity']['model']=='separate'
 assert not r['model_sensitivity']['requested_period_conflict']
 assert r['requested_assessment']['result']=='WITHIN_SCREENED_LIMITS_NOT_APPROVED'
def test_comparator_baseline_failure_no_fake_root(d):
 r=model_selection_sensitivity(d,101)
 assert r['status']=='BASELINE_FAILS' and r['crossing_months'] is None

def test_challenge_goes_to_review():
 d=pd.read_csv(BASE/'data/model_selection_challenge.csv');c=json.loads((BASE/'data/model_selection_challenge_context.json').read_text())
 r=safe_analyze(d,95,context=c)
 assert r['analysis']['model']=='pooled'
 assert 'MODEL_SELECTION_SENSITIVITY_REVIEW' in r['review_reasons']
 assert r['requested_assessment'] is None
def test_no_crossing_does_not_invent_crossing_factor(d,c):
 c['requested_months']=24
 r=safe_analyze(d,1,context=c)
 assert r['analysis']['crossing_months'] is None
 assert 'statistical_crossing' not in r['requested_assessment']['limiting_factors']
def test_observed_out_of_spec_forces_review(d,c):
    d.loc[0,'value']=80.0
    r=safe_analyze(d,95,context=c)
    assert 'OBSERVED_OUT_OF_SPEC' in r['review_reasons']
    assert r['requested_assessment'] is None
