from pathlib import Path
import re, json
try:
    import pymupdf
except ImportError:
    raise SystemExit('Нужен pymupdf: python -m pip install pymupdf')
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
PDF=ROOT/'sources'/'pavcnik_supplement'/'pharmaceutics-3118075-supplementary.pdf'
if not PDF.exists(): raise SystemExit('Нет '+str(PDF)+'. Скачайте Supplementary к DOI 10.3390/pharmaceutics16091117 (CC BY 4.0) и положите PDF в sources/pavcnik_supplement/.')
doc=pymupdf.open(PDF)
pat=r'([123])\s+(Inverted|Upright)\s+(0|3|6|9|12|18|24)\s+([0-9]+\.[0-9]+)\s+([0-9]+\.[0-9]+)\s+([0-9]+\.[0-9]+)'
s5=re.findall(pat,doc[5].get_text());s4=re.findall(pat,doc[4].get_text())
assert len(s5)==42 and len(s4)==42
assert all(x[:3]==y[:3] and x[-1]==y[3] for x,y in zip(s5,s4))
for product,col in [('pemetrexed',3),('sugammadex',4),('docetaxel',5)]:
 for orient in ['Inverted','Upright']:
  ds=pd.DataFrame([{'record_id':f'{product}_{b}_{orient}_{t}','batch':str(b),'time_month':int(t),'value':float(row[col]),'unit':'%'} for row in s5 for b,o,t in [row[:3]] if o==orient])
  dest=ROOT/'prototype'/'data'/f'pavcnik2024_{product}_{orient.lower()}.csv'
  # Check existing file before writing anything.
  assert ds.to_csv(index=False)==dest.read_text(), f'Transcription mismatch: {dest.name}'
print('Verified 6 datasets; Docetaxel 42 records match S4 and S5; no changes written.')
