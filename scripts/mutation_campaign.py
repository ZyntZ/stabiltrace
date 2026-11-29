from pathlib import Path
import json,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];P=ROOT/'prototype';cases=json.loads((ROOT/'qa/mutation_definitions.json').read_text());rows=[]
for name,(old,new) in cases.items():
 d=ROOT/'qa/mutation_copies'/name
 shutil.copytree(P,d,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','.pytest_cache','outputs'))
 f=d/'stabiltrace/engine.py';s=f.read_text();assert old in s,name;f.write_text(s.replace(old,new))
 r=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests/test_engine.py','tests/test_audit_regressions.py','tests/test_risk_scenarios.py'],cwd=d,capture_output=True,text=True)
 (ROOT/'qa'/('mutation_'+name+'.log')).write_text(r.stdout+r.stderr)
 rows.append({'mutation':name,'exit_code':r.returncode,'detected_by_test_failure':r.returncode==1,'last_lines':r.stdout.splitlines()[-2:]});print(rows[-1],flush=True);shutil.rmtree(d)
(ROOT/'qa/mutation_campaign.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
