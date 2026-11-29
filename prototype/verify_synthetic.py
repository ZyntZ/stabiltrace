from pathlib import Path
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parent
rng=np.random.default_rng(42);times=np.array([0,3,6,9,12,18,24],dtype=float)
rows=[]
for batch in ['A','B','C']:
 for t in times:
  rows.append({'record_id':f'sim_{len(rows):02d}','batch':batch,'time_month':t,'value':100-.12*t+rng.normal(0,.18),'unit':'%LC'})
d=pd.DataFrame(rows);saved=pd.read_csv(P/'data/synthetic_linear.csv')
assert np.allclose(d['value'],saved['value'],rtol=0,atol=1e-12)
assert d.drop(columns='value').equals(saved.drop(columns='value'))
print('Synthetic data reproduced: seed42, 21 measurements, max error',np.max(np.abs(d.value-saved.value)))
