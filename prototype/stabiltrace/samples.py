"""Explicit preparation of repeated injections into one result per independent sample.
No inference of independence; no deletion of unknown metadata; no imputation.
"""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
from .engine import InputError,finite_real
SAMPLE_COLUMNS=('record_id','sample_id','replicate_id','batch','time_month','value','unit')
STRATA=('product_id','attribute','storage_condition','package_id')

def prepare_samples(data, *, independent_samples_confirmed=False):
    if not isinstance(data,pd.DataFrame):raise InputError('DATAFRAME_REQUIRED')
    if not data.columns.is_unique:raise InputError('DUPLICATE_COLUMNS')
    if set(data.columns)!=set(SAMPLE_COLUMNS+STRATA):raise InputError('EXACT_SAMPLE_SCHEMA_REQUIRED')
    if not 0<len(data)<=5000:raise InputError('SAMPLE_ROW_LIMIT_1_TO_5000')
    if independent_samples_confirmed is not True:raise InputError('INDEPENDENT_SAMPLE_DECLARATION_REQUIRED')
    d=data.copy()
    for col in tuple(c for c in SAMPLE_COLUMNS+STRATA if c not in ('time_month','value')):
        if d[col].isna().any():raise InputError('EMPTY_SAMPLE_IDENTIFIER:'+col)
        if d[col].map(lambda x:not isinstance(x,str)).any():raise InputError('STRING_SAMPLE_IDENTIFIER_REQUIRED:'+col)
        d[col]=d[col].str.strip()
        if d[col].eq('').any():raise InputError('EMPTY_SAMPLE_IDENTIFIER:'+col)
    if d.record_id.duplicated().any():raise InputError('DUPLICATE_RECORD_ID')
    if d.duplicated(['sample_id','replicate_id']).any():raise InputError('DUPLICATE_SAMPLE_REPLICATE')
    for col in ('time_month','value'):
        if not d[col].map(finite_real).all():raise InputError('FINITE_REAL_REQUIRED:'+col)
        d[col]=d[col].astype(float)
    if (d.time_month<0).any():raise InputError('NEGATIVE_TIME')
    # Caller must explicitly select a single product/attribute/storage/package beforehand.
    for col in STRATA+('unit',):
        if d[col].nunique()!=1:raise InputError('MIXED_STRATUM_REQUIRES_SELECTION:'+col)
    rows=[];mapping=[]
    for sid,g in d.groupby('sample_id',sort=True):
        if any(g[col].nunique()!=1 for col in ('batch','time_month','unit')+STRATA):
            raise InputError('SAMPLE_METADATA_CONFLICT:'+sid)
        n=len(g);mean=float(g.value.mean())
        if not np.isfinite(mean):raise InputError('AGGREGATION_OVERFLOW')
        rid='sample:'+sid
        rows.append({'record_id':rid,'batch':g.batch.iloc[0],'time_month':float(g.time_month.iloc[0]),'value':mean,'unit':g.unit.iloc[0]})
        mapping.append({'output_record_id':rid,'sample_id':sid,'source_record_ids':sorted(g.record_id.tolist()),'replicate_ids':sorted(g.replicate_id.tolist()),'n_injections':n,'arithmetic_mean':mean,'within_sample_sd':float(g.value.std(ddof=1)) if n>1 else None})
    prepared=pd.DataFrame(rows).sort_values(['batch','time_month','record_id']).reset_index(drop=True)
    raw=d.sort_values('record_id').to_csv(index=False,lineterminator='\n',float_format='%.17g').encode()
    manifest={'method':'UNWEIGHTED_ARITHMETIC_MEAN_PER_DECLARED_INDEPENDENT_SAMPLE','raw_rows':len(d),'independent_samples':len(prepared),'aggregation':mapping,'strata':{col:d[col].iloc[0] for col in STRATA},'independence_is_user_declaration':True,'source_canonical_sha256':hashlib.sha256(raw).hexdigest(),'warning':'No weighting by number of injections. Distinct sample IDs do not prove independent sampling. Assay-method acceptance, censoring, rounding, within-batch correlation, time units and validity of aggregation need subject-matter review.'}
    return prepared,manifest

def read_sample_csv(path):
    types={c:str for c in SAMPLE_COLUMNS+STRATA if c not in ('value','time_month')}
    return pd.read_csv(path,dtype=types,keep_default_na=False,na_values=[''],float_precision='round_trip',encoding='utf-8-sig')

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--out',required=True);p.add_argument('--confirm-independent-samples',action='store_true');a=p.parse_args()
    try:
        d,m=prepare_samples(read_sample_csv(a.input),independent_samples_confirmed=a.confirm_independent_samples)
    except (ValueError,TypeError,OSError) as e:
        print('PREPARATION_REFUSED:',str(e));return 2
    stem=Path(a.out);stem.parent.mkdir(parents=True,exist_ok=True)
    d.to_csv(stem.with_suffix('.csv'),index=False)
    stem.with_suffix('.preparation.json').write_text(json.dumps(m,ensure_ascii=False,indent=2,allow_nan=False))
    print(f'{len(d)} declared independent samples from {m["raw_rows"]} injections');return 0
if __name__=='__main__':raise SystemExit(main())
