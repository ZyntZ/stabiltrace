"""Create/verify a self-contained calculation record; SHA-256 is NOT authentication."""
from pathlib import Path
import argparse,hashlib,io,json,zipfile,tempfile
import pandas as pd
import numpy as np
from .engine import safe_analyze
from .__main__ import generate_report
MAX_ARCHIVE_BYTES=5_000_000
MAX_UNCOMPRESSED=8_000_000
ALLOWED={'input.csv','context.json','settings.json','result.json','report.html','manifest.json','preparation.json','source_samples.csv'}

def strict_json(text):
    def pairs(ps):
        d={}
        for k,v in ps:
            if k in d:raise ValueError('DUPLICATE_JSON_KEY:'+k)
            d[k]=v
        return d
    def bad(x):raise ValueError('NONFINITE_JSON:'+x)
    return json.loads(text.lstrip('\ufeff'),object_pairs_hook=pairs,parse_constant=bad)

def table_from_text(text):
    return pd.read_csv(io.StringIO(text.lstrip('\ufeff')),dtype={'record_id':str,'batch':str,'unit':str},keep_default_na=False,na_values=[''],float_precision='round_trip')

def create_bundle(csv_text,context,settings,path,preparation=None,source_samples_csv=None):
    settings={'spec':settings['spec'],'direction':settings.get('direction','decrease'),'horizon':settings.get('horizon',60.)}
    result=safe_analyze(table_from_text(csv_text),settings['spec'],settings['direction'],context=context,horizon=settings['horizon'])
    with tempfile.TemporaryDirectory(prefix='stabiltrace_bundle_') as td:
        stem=Path(td)/'report';generate_report(table_from_text(csv_text),context,result,stem)
        contents={'input.csv':csv_text.encode(),'context.json':json.dumps(context,ensure_ascii=False,sort_keys=True,allow_nan=False).encode(),'settings.json':json.dumps(settings,sort_keys=True,allow_nan=False).encode(),'result.json':json.dumps(result,ensure_ascii=False,sort_keys=True,allow_nan=False).encode(),'report.html':stem.with_suffix('.html').read_bytes()}
    if preparation is not None:contents['preparation.json']=json.dumps(preparation,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()
    if source_samples_csv is not None:contents['source_samples.csv']=source_samples_csv.encode()
    manifest={'format':'stabiltrace.evidence.v1','files':{k:hashlib.sha256(v).hexdigest() for k,v in contents.items()},'warning':'Hashes detect accidental or isolated changes; the manifest can be rewritten. No signature, identity or regulatory approval.'}
    contents['manifest.json']=json.dumps(manifest,sort_keys=True).encode()
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for name,raw in contents.items():z.writestr(name,raw)
    return result

def numerically_equal(a,b):
    if isinstance(a,dict) and isinstance(b,dict):return a.keys()==b.keys() and all(numerically_equal(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(numerically_equal(x,y) for x,y in zip(a,b))
    if isinstance(a,(int,float)) and not isinstance(a,bool) and isinstance(b,(int,float)) and not isinstance(b,bool):return bool(np.isclose(a,b,rtol=1e-9,atol=1e-10))
    return a==b

def verify_bundle(path,replay=False):
    path=Path(path)
    if path.stat().st_size>MAX_ARCHIVE_BYTES:raise ValueError('ARCHIVE_SIZE_LIMIT')
    with zipfile.ZipFile(path) as z:
        infos=z.infolist();names=[x.filename for x in infos]
        if len(names)!=len(set(names)):raise ValueError('DUPLICATE_ARCHIVE_MEMBER')
        if set(names)-ALLOWED or not {'input.csv','context.json','settings.json','result.json','report.html','manifest.json'}.issubset(names):raise ValueError('UNEXPECTED_OR_MISSING_MEMBER')
        if sum(x.file_size for x in infos)>MAX_UNCOMPRESSED:raise ValueError('DECOMPRESSED_SIZE_LIMIT')
        files={name:z.read(name) for name in names}
    manifest=strict_json(files['manifest.json'].decode())
    if manifest.get('format')!='stabiltrace.evidence.v1' or set(manifest.get('files',{}))!=set(names)-{'manifest.json'}:raise ValueError('MANIFEST_SCHEMA_ERROR')
    for name,digest in manifest['files'].items():
        if hashlib.sha256(files[name]).hexdigest()!=digest:raise ValueError('HASH_MISMATCH:'+name)
    report={'integrity':'PASS','replay':'NOT_REQUESTED','authentication':'NOT_PROVIDED','preparation_recomputed':False}
    if replay:
        if 'source_samples.csv' in files:
            from .samples import prepare_samples,SAMPLE_COLUMNS,STRATA
            types={c:str for c in SAMPLE_COLUMNS+STRATA if c not in ('value','time_month')}
            raw=pd.read_csv(io.StringIO(files['source_samples.csv'].decode()),dtype=types,keep_default_na=False,na_values=[''],float_precision='round_trip')
            prepared,pm=prepare_samples(raw,independent_samples_confirmed=True)
            expected=table_from_text(files['input.csv'].decode())
            order=['batch','time_month','record_id'];a=prepared.sort_values(order).reset_index(drop=True);b=expected.sort_values(order).reset_index(drop=True)
            if not a.drop(columns='value').equals(b.drop(columns='value')) or not np.allclose(a.value,b.value,rtol=0,atol=1e-12):raise ValueError('PREPARATION_INPUT_MISMATCH')
            if 'preparation.json' not in files or not numerically_equal(pm,strict_json(files['preparation.json'].decode())):raise ValueError('PREPARATION_MANIFEST_MISMATCH')
            report['preparation_recomputed']=True
        settings=strict_json(files['settings.json'].decode());context=strict_json(files['context.json'].decode());stored=strict_json(files['result.json'].decode())
        current=safe_analyze(table_from_text(files['input.csv'].decode()),settings['spec'],settings['direction'],context=context,horizon=settings['horizon'])
        # Version and environment differences are reported, not confused with arithmetic identity.
        oldp=stored.pop('provenance',None);newp=current.pop('provenance',None)
        same=numerically_equal(stored,current)
        report.update(replay='PASS' if same else 'MISMATCH',same_engine=bool(oldp and newp and oldp.get('engine_sha256')==newp.get('engine_sha256')))
        if not same:raise ValueError('REPLAY_RESULT_MISMATCH')
    return report

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    c=sub.add_parser('create');c.add_argument('--input',required=True);c.add_argument('--context',required=True);c.add_argument('--spec',type=float,required=True);c.add_argument('--direction',default='decrease',choices=['decrease','increase']);c.add_argument('--out',required=True)
    v=sub.add_parser('verify');v.add_argument('archive');v.add_argument('--replay',action='store_true')
    a=p.parse_args()
    try:
        if a.command=='create':
            r=create_bundle(Path(a.input).read_text(),strict_json(Path(a.context).read_text()),{'spec':a.spec,'direction':a.direction},a.out);print(r['status'])
        else:print(json.dumps(verify_bundle(a.archive,a.replay)))
        return 0
    except (ValueError,OSError,zipfile.BadZipFile) as e:print(str(e));return 2
if __name__=='__main__':raise SystemExit(main())
