"""Local browser interface. Research tool, not a network-deployable validated system."""
import argparse,hashlib,hmac,io,json,secrets,tempfile,webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
import pandas as pd
from .engine import safe_analyze
from .samples import prepare_samples
from .bundle import create_bundle
import base64
from .__main__ import generate_report
BASE=Path(__file__).resolve().parents[1]
if not (BASE/'data').is_dir(): BASE=Path(__file__).resolve().parent
MAX_BYTES=2_000_000
TOKEN=secrets.token_urlsafe(32)
SAMPLES={
 'injections':('sample_injections.csv','synthetic_context.json',95.,'decrease'),
 'synthetic':('synthetic_linear.csv','synthetic_context.json',95.,'decrease'),
 'docetaxel':('pavcnik2024_docetaxel_inverted.csv','pavcnik2024_docetaxel_context.json',1.5,'increase'),
 'pemetrexed':('pavcnik2024_pemetrexed_inverted.csv','pavcnik2024_pemetrexed_context.json',1.2,'increase'),
 'challenge':('model_selection_challenge.csv','model_selection_challenge_context.json',95.,'decrease'),
}

def strict_json(text):
 def pairs(p):
  d={}
  for k,v in p:
   if k in d:raise ValueError('DUPLICATE_JSON_KEY:'+k)
   d[k]=v
  return d
 def bad(v):raise ValueError('NONFINITE_JSON_CONSTANT:'+v)
 return json.loads(text.lstrip('\ufeff'),object_pairs_hook=pairs,parse_constant=bad)

def analyze_payload(payload):
 if not isinstance(payload,dict):raise ValueError('REQUEST_OBJECT_REQUIRED')
 for key in ('csv','context_text'):
  if not isinstance(payload.get(key),str):raise ValueError('TEXT_FIELD_REQUIRED:'+key)
 types={k:str for k in ('record_id','sample_id','replicate_id','batch','unit','product_id','attribute','storage_condition','package_id')}
 data=pd.read_csv(io.StringIO(payload['csv'].lstrip('\ufeff')),dtype=types,keep_default_na=False,na_values=[''],float_precision='round_trip')
 preparation=None
 if payload.get('sample_mode'):
  data,preparation=prepare_samples(data,independent_samples_confirmed=payload.get('independent_samples_confirmed') is True)
 context=strict_json(payload['context_text'])
 result=safe_analyze(data,payload.get('spec'),payload.get('direction','decrease'),context=context,horizon=payload.get('horizon',60.))
 result['raw_input_sha256']=hashlib.sha256(payload['csv'].encode()).hexdigest()
 result['raw_context_sha256']=hashlib.sha256(payload['context_text'].encode()).hexdigest()
 with tempfile.TemporaryDirectory(prefix='stabiltrace_report_') as td:
  dest=Path(td)/'report';generate_report(data,context,result,dest)
  report=dest.with_suffix('.html').read_text()
 with tempfile.TemporaryDirectory(prefix='stabiltrace_export_') as td:
  dest=Path(td)/'evidence.zip';create_bundle(data.to_csv(index=False),context,{'spec':payload.get('spec'),'direction':payload.get('direction','decrease'),'horizon':payload.get('horizon',60.)},dest,preparation,payload['csv'] if preparation else None)
  archive=base64.b64encode(dest.read_bytes()).decode()
 return {'result':result,'report_html':report,'preparation':preparation,'evidence_zip_base64':archive}

PAGE=r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>СтабильТрейс — локальная демонстрация</title><style>
body{font:16px Arial,sans-serif;background:#f7f6f1;color:#18332f;max-width:1250px;margin:auto;padding:26px}h1{font-size:35px}h2{font-size:22px}p{line-height:1.45}.grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px}.card{background:white;padding:20px;border:1px solid #c6d3cb;border-radius:10px}textarea{box-sizing:border-box;width:100%;min-width:0;font:12px monospace;min-height:240px}select{max-width:100%}select,input,button{font:inherit;padding:9px;margin:5px 0}button{background:#2c5f5a;color:white;border:0;border-radius:5px;cursor:pointer}.warn{background:#f4e6ce;padding:14px}.status{font-size:23px;white-space:pre-wrap}iframe{width:100%;height:760px;border:1px solid #c6d3cb;background:white}pre{white-space:pre-wrap;overflow-wrap:anywhere}label{display:block}#facts{font:14px Arial;line-height:1.6}@media(max-width:800px){.grid{grid-template-columns:1fr}}</style></head><body>
<h1>СтабильТрейс · проверяемое обоснование</h1><p class="warn">Исследовательский локальный прототип 0.5.0. Не утверждает срок годности и не заменяет специалиста. Данные обрабатываются на этом компьютере; сеть не используется для расчётов.</p>
<div class="card"><label>Готовый кейс: <select id="sample"><option value="injections">Инъекции — 63 строки → 21 образец, синтетика</option><option value="synthetic" selected>Синтетика — учебный благоприятный пример</option><option value="docetaxel">Доцетаксел — опубликованные данные, контекст не подтверждён</option><option value="pemetrexed">Пеметрексед — опубликованная кривизна</option><option value="challenge">Различия серий — чувствительность к объединению</option></select></label><button id="load">Открыть кейс</button><p>Один препарат, показатель, режим и упаковка на таблицу. Неизвестные дополнительные столбцы не удаляются молча. Время — в месяцах; уникальный ID сам по себе не доказывает независимость наблюдений.</p></div>
<div class="grid"><div class="card"><h2>1. Входная таблица</h2><input id="csvfile" type="file" accept=".csv,text/csv"><textarea id="csv" aria-label="CSV"></textarea><label><input id="sample_mode" type="checkbox"> Таблица инъекций: группировать по sample_id</label><label><input id="independent" type="checkbox"> Подтверждаю: sample_id соответствует независимому образцу; усреднение допустимо методикой</label></div><div class="card"><h2>2. Явные предпосылки</h2><input id="jsonfile" type="file" accept=".json,application/json"><textarea id="ctx" aria-label="JSON контекст"></textarea></div></div>
<div class="card"><label>Предел спецификации <input id="spec" type="number" step="any" value="95"></label><label>Сторона предела <select id="direction"><option value="decrease">Нижняя: убывающий показатель</option><option value="increase">Верхняя: возрастающий показатель</option></select></label><label>Запрошенный период, мес. <input id="requested" type="number" min="0.01" step="any" value="24"></label><label>Горизонт поиска, мес. <input id="horizon" type="number" min="1" step="any" value="60"></label><button id="run">Рассчитать и показать основания</button><p>Предметные флаги — декларации входного контекста, не подпись эксперта и не установленные программой факты. В синтетическом кейсе они только имитационные.</p></div>
<div class="card"><h2>3. Результат</h2><div id="status" class="status">Выберите кейс.</div><div id="facts"></div><button id="download" disabled>Скачать JSON</button><button id="bundle" disabled>Скачать пакет для проверки</button><button id="reportdownload" disabled>Скачать HTML-отчёт</button><p>«Внутри вычисленных ограничений» — условное сопоставление при заявленных предпосылках, не положительное регуляторное решение.</p></div><iframe id="report" sandbox="allow-scripts" title="Самодостаточный отчёт"></iframe>
<script>
const token='__TOKEN__';let last=null;const el=id=>document.getElementById(id);const statuses={EXPERT_REVIEW_REQUIRED:'Требуется экспертное рассмотрение',INVALID_DATA:'Ошибка входных данных',INVALID_CONTEXT:'Ошибка контекста',ANALYSIS_COMPLETE_NOT_APPROVAL:'Условный анализ завершён — НЕ одобрение'};
async function load(){const r=await fetch('/api/sample?name='+encodeURIComponent(el('sample').value),{headers:{'X-StabilTrace-Token':token}});const d=await r.json();if(!r.ok)throw Error(d.error);el('csv').value=d.csv;el('ctx').value=d.context_text;el('spec').value=d.spec;el('direction').value=d.direction;el('requested').value=JSON.parse(d.context_text).requested_months||24;el('sample_mode').checked=el('sample').value==='injections';el('independent').checked=false;}
el('load').onclick=()=>load().catch(e=>el('status').textContent=e.message);for(const [file,txt]of [['csvfile','csv'],['jsonfile','ctx']])el(file).onchange=async()=>{const f=el(file).files[0];if(f)el(txt).value=await f.text();};
el('run').onclick=async()=>{last=null;el('status').textContent='Вычисление…';el('facts').textContent='';el('download').disabled=el('reportdownload').disabled=el('bundle').disabled=true;try{const ctx=JSON.parse(el('ctx').value);if(ctx&&typeof ctx==='object'&&!Array.isArray(ctx)){ctx.requested_months=Number(el('requested').value);}const body={csv:el('csv').value,context_text:el('ctx').value,spec:Number(el('spec').value),direction:el('direction').value,horizon:Number(el('horizon').value),requested_override:Number(el('requested').value),sample_mode:el('sample_mode').checked,independent_samples_confirmed:el('independent').checked};const r=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json','X-StabilTrace-Token':token},body:JSON.stringify(body)});const data=await r.json();if(!r.ok)throw Error(data.error);last=data;const a=data.result;el('status').textContent=statuses[a.status]||a.status;el('facts').textContent='Причины: '+JSON.stringify(a.review_reasons||a.reason||[])+' | Модель: '+(a.analysis?.model||'—')+' | Пересечение: '+(a.analysis?.crossing_months??'не найдено / не оценивается')+' | Независимые линии: '+(a.model_sensitivity?.crossing_months??'не найдено / не оценивается')+' | Скрининг: '+JSON.stringify(a.requested_assessment);el('report').srcdoc=data.report_html;el('download').disabled=el('reportdownload').disabled=el('bundle').disabled=false;}catch(e){el('status').textContent=e.message;el('report').srcdoc='';}};
el('bundle').onclick=()=>{if(!last)return;const raw=Uint8Array.from(atob(last.evidence_zip_base64),c=>c.charCodeAt(0));dl(raw,'stabiltrace_evidence.zip','application/zip');};
function dl(text,name,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}el('download').onclick=()=>last&&dl(JSON.stringify(last.result,null,2),'stabiltrace_result.json','application/json');el('reportdownload').onclick=()=>last&&dl(last.report_html,'stabiltrace_report.html','text/html');load().catch(e=>el('status').textContent=e.message);
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def send(self,code,data,kind='application/json; charset=utf-8'):
  raw=data.encode() if isinstance(data,str) else json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
  self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.end_headers();self.wfile.write(raw)
 def authorized(self):
  return hmac.compare_digest(self.headers.get('X-StabilTrace-Token',''),TOKEN)
 def do_GET(self):
  # Reject foreign Host headers, no CORS; all data stay on loopback.
  if self.headers.get('Host','').split(':')[0] not in ['127.0.0.1','localhost']:
   self.send(403,{'error':'LOCAL_HOST_REQUIRED'});return
  p=urlparse(self.path)
  if p.path=='/':self.send(200,PAGE.replace('__TOKEN__',TOKEN),'text/html; charset=utf-8');return
  if p.path=='/api/sample':
   if not self.authorized():self.send(403,{'error':'TOKEN_REQUIRED'});return
   name=parse_qs(p.query).get('name',['synthetic'])[0]
   if name not in SAMPLES:self.send(400,{'error':'UNKNOWN_SAMPLE'});return
   f,c,s,d=SAMPLES[name]
   try:self.send(200,{'csv':(BASE/'data'/f).read_text(),'context_text':(BASE/'data'/c).read_text(),'spec':s,'direction':d})
   except OSError:self.send(500,{'error':'DEMO_FILE_MISSING'})
   return
  self.send(404,{'error':'NOT_FOUND'})
 def do_POST(self):
  if self.path!='/api/analyze':self.send(404,{'error':'NOT_FOUND'});return
  if not self.authorized():self.send(403,{'error':'TOKEN_REQUIRED'});return
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=MAX_BYTES:self.send(413,{'error':'REQUEST_SIZE_LIMIT_2MB'});return
   payload=strict_json(self.rfile.read(n).decode())
   submitted_context_hash=hashlib.sha256(payload.get('context_text','').encode()).hexdigest()
   if 'requested_override' in payload:
    c=strict_json(payload['context_text'])
    if isinstance(c,dict):c['requested_months']=payload['requested_override'];payload['context_text']=json.dumps(c,ensure_ascii=False,allow_nan=False)
   answer=analyze_payload(payload);answer['result']['submitted_context_sha256']=submitted_context_hash
   self.send(200,answer)
  except (ValueError,TypeError,KeyError,UnicodeError,pd.errors.ParserError) as e:self.send(400,{'error':str(e)})
  except Exception:self.send(500,{'error':'INTERNAL_PROCESSING_ERROR_NO_APPROVAL'})

def main():
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
 server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
 print(f'Локально: http://127.0.0.1:{server.server_port} (Ctrl+C — остановка)',flush=True)
 if not a.no_browser:webbrowser.open(f'http://127.0.0.1:{server.server_port}')
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()
if __name__=='__main__':main()
