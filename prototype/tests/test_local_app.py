import json,threading,urllib.request,urllib.error
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from stabiltrace import app
from stabiltrace.engine import safe_analyze
BASE=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def server():
 s=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
 yield f'http://127.0.0.1:{s.server_port}'
 s.shutdown();s.server_close();t.join(timeout=3)
def request(url,data=None,token=True):
 headers={'X-StabilTrace-Token':app.TOKEN} if token else {}
 if data is not None:headers['Content-Type']='application/json';data=json.dumps(data).encode()
 return urllib.request.urlopen(urllib.request.Request(url,data=data,headers=headers),timeout=20)
def test_home(server):
 with request(server) as r:
  text=r.read().decode();assert '0.5.0' in text and app.TOKEN in text
@pytest.mark.parametrize('name',list(app.SAMPLES))
def test_http_sample_and_analysis(server,name):
 with request(server+'/api/sample?name='+name) as r:payload=json.load(r)
 if name=='injections':payload.update(sample_mode=True,independent_samples_confirmed=True)
 with request(server+'/api/analyze',payload) as r:answer=json.load(r)
 assert '<html' in answer['report_html'] and 'status' in answer['result']
 if name=='challenge':
  assert 'MODEL_SELECTION_SENSITIVITY_REVIEW' in answer['result']['review_reasons']
  assert answer['result']['requested_assessment'] is None
 elif name=='synthetic':assert answer['result']['requested_assessment']['result']=='WITHIN_SCREENED_LIMITS_NOT_APPROVED'
def test_http_no_token(server):
 with pytest.raises(urllib.error.HTTPError) as e:request(server+'/api/analyze',{},token=False)
 assert e.value.code==403
def test_http_duplicate_context(server):
 payload={'csv':(BASE/'data/synthetic_linear.csv').read_text(),'context_text':'{"a":1,"a":2}','spec':95}
 with pytest.raises(urllib.error.HTTPError) as e:request(server+'/api/analyze',payload)
 assert e.value.code==400
def test_http_source_context_hash(server):
 with request(server+'/api/sample?name=synthetic') as r:payload=json.load(r)
 original=payload['context_text'];payload['requested_override']=20
 with request(server+'/api/analyze',payload) as r:a=json.load(r)
 import hashlib
 assert a['result']['submitted_context_sha256']==hashlib.sha256(original.encode()).hexdigest()
 assert a['result']['requested_assessment']['requested_months']==20
def test_no_unknown_extras_in_ui():
 payload={'csv':(BASE/'data/synthetic_linear.csv').read_text().replace('record_id,','drug_id,record_id,').replace('sim_','drug,sim_'),'context_text':(BASE/'data/synthetic_context.json').read_text(),'spec':95}
 a=app.analyze_payload(payload)
 assert a['result']['status']=='INVALID_DATA'
def test_row_memory_bound():
 d=pd.read_csv(BASE/'data/synthetic_linear.csv');d=pd.concat([d]*240,ignore_index=True);d['record_id']=list(map(str,range(len(d))))
 assert safe_analyze(d,95)['reason']=='PROTOTYPE_ROW_LIMIT_5000'
def test_batch_memory_bound():
 d=pd.DataFrame([{'record_id':f'{b}_{t}','batch':str(b),'time_month':t,'value':100-.1*t,'unit':'%'} for b in range(31) for t in [0,3,6]])
 assert safe_analyze(d,95)['reason']=='PROTOTYPE_BATCH_LIMIT_30'
