from pathlib import Path
import json,zipfile
import numpy as np,pandas as pd,pytest
from stabiltrace.samples import prepare_samples
from stabiltrace.engine import safe_analyze
from stabiltrace.bundle import create_bundle,verify_bundle
BASE=Path(__file__).resolve().parents[1]
@pytest.fixture
def raw():
 d=pd.read_csv(BASE/'data/synthetic_linear.csv');rows=[]
 for k,r in d.iterrows():
  for j in range(3):rows.append({'record_id':f'{k}_{j}','sample_id':f's{k}','replicate_id':str(j),'batch':r.batch,'time_month':r.time_month,'value':r.value+(j-1)*.01,'unit':r.unit,'product_id':'A','attribute':'assay','storage_condition':'25C','package_id':'vial'})
 return pd.DataFrame(rows)
@pytest.fixture
def ctx():return json.loads((BASE/'data/synthetic_context.json').read_text())
def test_equal_sample_weight(raw):
 d,m=prepare_samples(raw,independent_samples_confirmed=True)
 assert len(d)==21 and m['raw_rows']==63
 assert all(x['n_injections']==3 for x in m['aggregation'])
 a=d.copy();raw=raw[~((raw.sample_id=='s1') & (raw.replicate_id!='1'))]
 b,mb=prepare_samples(raw,independent_samples_confirmed=True)
 assert np.allclose(a.value,b.value)
@pytest.mark.parametrize('column',['product_id','attribute','storage_condition','package_id','unit'])
def test_mixed_strata(raw,column):
 raw.loc[0,column]='other'
 with pytest.raises(ValueError,match='MIXED_STRATUM'):prepare_samples(raw,independent_samples_confirmed=True)
@pytest.mark.parametrize('column',['batch','time_month'])
def test_sample_metadata_conflict(raw,column):
 raw.loc[0,column]=10 if column=='time_month' else 'X'
 with pytest.raises(ValueError,match='SAMPLE_METADATA_CONFLICT'):prepare_samples(raw,independent_samples_confirmed=True)
def test_no_auto_declaration(raw):
 with pytest.raises(ValueError,match='DECLARATION'):prepare_samples(raw)
def test_replica_duplicate(raw):
 raw.loc[1,'replicate_id']=raw.loc[0,'replicate_id']
 with pytest.raises(ValueError,match='DUPLICATE_SAMPLE_REPLICATE'):prepare_samples(raw,independent_samples_confirmed=True)
@pytest.mark.parametrize('value',[float('nan'),float('inf'),True,1+2j])
def test_bad_sample_numeric(raw,value):
 raw['value']=raw['value'].astype(object);raw.loc[0,'value']=value
 with pytest.raises(ValueError,match='FINITE_REAL_REQUIRED'):prepare_samples(raw,independent_samples_confirmed=True)
def test_bundle_replay(raw,ctx,tmp_path):
 d,m=prepare_samples(raw,independent_samples_confirmed=True);p=tmp_path/'e.zip';create_bundle(d.to_csv(index=False),ctx,{'spec':95},p,m,raw.to_csv(index=False))
 r=verify_bundle(p,True);assert r['replay']=='PASS' and r['preparation_recomputed']
@pytest.mark.parametrize('member',['input.csv','context.json','settings.json','result.json','report.html','preparation.json','source_samples.csv'])
def test_tamper_detected(raw,ctx,tmp_path,member):
 d,m=prepare_samples(raw,independent_samples_confirmed=True);p=tmp_path/'e.zip';create_bundle(d.to_csv(index=False),ctx,{'spec':95},p,m,raw.to_csv(index=False))
 with zipfile.ZipFile(p) as z:files={n:z.read(n) for n in z.namelist()}
 files[member]+=b' '
 with zipfile.ZipFile(p,'w') as z:
  for n,v in files.items():z.writestr(n,v)
 with pytest.raises(ValueError,match='HASH_MISMATCH'):verify_bundle(p,True)
def test_rewritten_manifest_is_not_authentication(raw,ctx,tmp_path):
 import hashlib
 d,m=prepare_samples(raw,independent_samples_confirmed=True);p=tmp_path/'e.zip';create_bundle(d.to_csv(index=False),ctx,{'spec':95},p,m,raw.to_csv(index=False))
 with zipfile.ZipFile(p) as z:files={n:z.read(n) for n in z.namelist()}
 r=json.loads(files['result.json']);r['analysis']['crossing_months']+=1;files['result.json']=json.dumps(r).encode();mm=json.loads(files['manifest.json']);mm['files']['result.json']=hashlib.sha256(files['result.json']).hexdigest();files['manifest.json']=json.dumps(mm).encode()
 with zipfile.ZipFile(p,'w') as z:
  for n,v in files.items():z.writestr(n,v)
 assert verify_bundle(p)['integrity']=='PASS'
 with pytest.raises(ValueError,match='REPLAY_RESULT_MISMATCH'):verify_bundle(p,True)
def test_zip_traversal_rejected(tmp_path):
 p=tmp_path/'bad.zip'
 with zipfile.ZipFile(p,'w') as z:z.writestr('../outside','x')
 with pytest.raises(ValueError,match='UNEXPECTED_OR_MISSING'):verify_bundle(p)
def test_duplicate_members_rejected(tmp_path):
 p=tmp_path/'bad.zip'
 with zipfile.ZipFile(p,'w') as z:z.writestr('input.csv','a');z.writestr('input.csv','b')
 with pytest.raises(ValueError,match='DUPLICATE_ARCHIVE_MEMBER'):verify_bundle(p)

def test_app_samples_bundle_replay(raw,ctx,tmp_path):
 import base64
 from stabiltrace.app import analyze_payload
 a=analyze_payload({'csv':raw.to_csv(index=False),'context_text':json.dumps(ctx),'spec':95,'sample_mode':True,'independent_samples_confirmed':True})
 assert a['preparation']['independent_samples']==21
 p=tmp_path/'web.zip';p.write_bytes(base64.b64decode(a['evidence_zip_base64']))
 assert verify_bundle(p,True)['preparation_recomputed']
def test_app_samples_requires_declaration(raw,ctx):
 from stabiltrace.app import analyze_payload
 with pytest.raises(ValueError,match='DECLARATION'):analyze_payload({'csv':raw.to_csv(index=False),'context_text':json.dumps(ctx),'spec':95,'sample_mode':True})

def test_utf8_bom_inputs_accepted(tmp_path,ctx):
 d=pd.read_csv(BASE/'data/synthetic_linear.csv')
 csv=tmp_path/'bom.csv';csv.write_bytes(b'\xef\xbb\xbf'+d.to_csv(index=False).encode())
 js=tmp_path/'bom.json';js.write_bytes(b'\xef\xbb\xbf'+json.dumps(ctx).encode())
 from stabiltrace.bundle import table_from_text,strict_json
 assert len(table_from_text(csv.read_text(encoding='utf-8-sig')))==len(d)
 assert strict_json(js.read_text(encoding='utf-8-sig'))['profile']=='EAEU_69'
 r=safe_analyze(table_from_text(csv.read_text(encoding='utf-8-sig')),95,context=strict_json(js.read_text(encoding='utf-8-sig')))
 assert r['status']=='ANALYSIS_COMPLETE_NOT_APPROVAL'
 assert strict_json('\ufeff{"a":1}')['a']==1
 assert len(table_from_text('\ufeff'+d.to_csv(index=False)))==len(d)
