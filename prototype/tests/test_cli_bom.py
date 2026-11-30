import json,subprocess,sys
from pathlib import Path
import pandas as pd
BASE=Path(__file__).resolve().parents[1]
def test_cli_reads_utf8_bom(tmp_path):
 d=pd.read_csv(BASE/'data/synthetic_linear.csv');ctx=json.loads((BASE/'data/synthetic_context.json').read_text())
 csv=tmp_path/'in.csv';csv.write_bytes(b'\xef\xbb\xbf'+d.to_csv(index=False).encode())
 js=tmp_path/'ctx.json';js.write_bytes(b'\xef\xbb\xbf'+json.dumps(ctx).encode())
 out=tmp_path/'report'
 r=subprocess.run([sys.executable,'-m','stabiltrace','--input',str(csv),'--context',str(js),'--spec','95','--out',str(out)],cwd=BASE.parent,capture_output=True,text=True)
 assert r.returncode==0 and 'ANALYSIS_COMPLETE_NOT_APPROVAL' in r.stdout
 assert out.with_suffix('.html').exists()
