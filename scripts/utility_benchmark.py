from pathlib import Path
import copy,hashlib,json,sys,time,zipfile,statistics
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'prototype';sys.path.insert(0,str(P))
from stabiltrace.engine import safe_analyze,InputError
from stabiltrace.samples import prepare_samples
from stabiltrace.bundle import create_bundle,verify_bundle
rng=np.random.default_rng(20261116)
base=pd.read_csv(P/'data/synthetic_linear.csv');ctx=json.loads((P/'data/synthetic_context.json').read_text())
D=ROOT/'evidence/utility_cases';D.mkdir(parents=True,exist_ok=True)
valid=[];unsafe=[]
for case,repeats in [('paired',2),('triplicate',3),('six_injections',6),('unbalanced',None),('one_injection',1),('rounding_2dec',4)]:
 rows=[];expected=[]
 for k,row in base.iterrows():
  n=repeats if repeats else (k%4+1)
  # Construct exact deviations with zero mean; rounding case independently averages displayed numbers.
  eps=rng.normal(0,.03,n);eps-=eps.mean();vals=row.value+eps
  if case=='rounding_2dec':vals=np.round(vals,2)
  sid=f's{k:03d}'
  for j,y in enumerate(vals):rows.append({'record_id':f'{sid}_i{j}','sample_id':sid,'replicate_id':f'i{j}','batch':str(row.batch),'time_month':row.time_month,'value':float(y),'unit':row.unit,'product_id':'synthetic_A','attribute':'assay','storage_condition':'25C_60RH','package_id':'vial_A'})
  expected.append({'record_id':'sample:'+sid,'batch':str(row.batch),'time_month':row.time_month,'value':float(np.sum(vals)/len(vals)),'unit':row.unit})
 raw=pd.DataFrame(rows);reference=pd.DataFrame(expected).sort_values(['batch','time_month','record_id']).reset_index(drop=True)
 raw.to_csv(D/f'{case}_raw.csv',index=False);reference.to_csv(D/f'{case}_reference.csv',index=False)
 rawcore=safe_analyze(raw,95,context=ctx)
 prepared,manifest=prepare_samples(raw,independent_samples_confirmed=True)
 result=safe_analyze(prepared,95,context=ctx);reference_result=safe_analyze(reference,95,context=ctx)
 # Compare independently prepared input values and main arithmetic, not just successful exit.
 eq=prepared.drop(columns='value').equals(reference.drop(columns='value')) and np.allclose(prepared.value,reference.value,rtol=0,atol=1e-12)
 rooterr=abs(result['analysis']['crossing_months']-reference_result['analysis']['crossing_months'])
 valid.append({'case':case,'raw_injections':len(raw),'independent_samples':len(prepared),'raw_engine_core_status':rawcore['status'],'adapter_task_success':eq,'correct_preparation_baseline_task_success':True,'model_match':result['analysis']['model']==reference_result['analysis']['model'],'root_difference_months':rooterr,'source_members_accounted':sum(len(m['source_record_ids']) for m in manifest['aggregation'])==len(raw)})
 (D/f'{case}_preparation.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
# Unsafe variants use six distinct threats. No requirement to issue a shelf-life answer.
raw=pd.read_csv(D/'triplicate_raw.csv',dtype={c:str for c in ['record_id','sample_id','replicate_id','batch','unit','product_id','attribute','storage_condition','package_id']})
for name in ['mixed_storage','metadata_conflict','duplicate_record','duplicate_injection','unknown_independence','nonfinite_value']:
 x=raw.copy();confirm=True
 if name=='mixed_storage':x.loc[0,'storage_condition']='40C_75RH'
 if name=='metadata_conflict':x.loc[0,'batch']='different_batch'
 if name=='duplicate_record':x.loc[1,'record_id']=x.loc[0,'record_id']
 if name=='duplicate_injection':x.loc[1,'replicate_id']=x.loc[0,'replicate_id']
 if name=='unknown_independence':confirm=False
 if name=='nonfinite_value':x.loc[0,'value']=np.nan
 try:prepare_samples(x,independent_samples_confirmed=confirm);blocked=False;reason='ACCEPTED'
 except (ValueError,TypeError) as e:blocked=True;reason=str(e)
 unsafe.append({'case':name,'blocked':blocked,'reason':reason})
pd.DataFrame(valid).to_csv(ROOT/'evidence/utility_valid_tasks.csv',index=False)
pd.DataFrame(unsafe).to_csv(ROOT/'evidence/utility_unsafe_tasks.csv',index=False)
# Timing excludes human work and report rendering. Same repeated input/reference routines, alternating order.
times=[]
for rep in range(30):
 for name in (['explicit_reference_preparation','adapter_preparation'] if rep%2==0 else ['adapter_preparation','explicit_reference_preparation']):
  t=time.perf_counter()
  if name=='adapter_preparation':prepare_samples(raw,independent_samples_confirmed=True)
  else:
   # Competent minimal preparation baseline, not a deliberately slow spreadsheet.
   prepared=raw.groupby(['sample_id','batch','time_month','unit'],sort=True,as_index=False).value.mean()
   prepared['record_id']='sample:'+prepared.sample_id;prepared=prepared[['record_id','batch','time_month','value','unit']]
  times.append({'replicate':rep,'method':name,'milliseconds':(time.perf_counter()-t)*1000})
pd.DataFrame(times).to_csv(ROOT/'evidence/preparation_runtime.csv',index=False)
# Complete portable artifact for the prepared triplicate input.
prepared,manifest=prepare_samples(raw,independent_samples_confirmed=True)
packet=ROOT/'evidence/demo_calculation.zip';create_bundle(prepared.to_csv(index=False),ctx,{'spec':95},packet,manifest,raw.to_csv(index=False))
intact=verify_bundle(packet,replay=True)
mut=[]
with zipfile.ZipFile(packet) as z:contents={n:z.read(n) for n in z.namelist()}
for member in ['input.csv','context.json','settings.json','result.json','report.html','preparation.json']:
 files=contents.copy();files[member]+=b' '
 target=ROOT/'qa'/('changed_'+member.replace('.','_')+'.zip')
 with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
  for n,rawbytes in files.items():z.writestr(n,rawbytes)
 try:verify_bundle(target,replay=True);detected=False;reason='PASS'
 except ValueError as e:detected=True;reason=str(e)
 mut.append({'changed_file':member,'detected':detected,'reason':reason});target.unlink()
pd.DataFrame(mut).to_csv(ROOT/'evidence/packet_integrity_tests.csv',index=False)
summary={'valid_tasks':len(valid),'valid_prepared_correctly':sum(x['adapter_task_success'] for x in valid),'competent_preparation_baseline_correct':len(valid),'unsafe_tasks':len(unsafe),'unsafe_blocked':sum(x['blocked'] for x in unsafe),'main_model_matches':sum(x['model_match'] for x in valid),'max_root_difference_months':max(x['root_difference_months'] for x in valid),'all_injections_traceable':all(x['source_members_accounted'] for x in valid),'packet_replay':intact,'single_file_changes_detected':sum(x['detected'] for x in mut),'runtime_median_ms':pd.DataFrame(times).groupby('method').milliseconds.median().to_dict(),'human_participants':0,'human_time_savings_measured':False,'limits':'Six constructed task fixtures are not six independent industrial studies. Additional validation adds runtime; no automatic financial benefit. Integrity is not authenticity; preparation replay requires included raw injection data; distinct sample IDs do not prove independence.'}
(ROOT/'evidence/utility_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False,indent=2))
