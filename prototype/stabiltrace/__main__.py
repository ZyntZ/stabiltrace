"""Local self-contained report generation; no external API calls."""
import argparse, json, hashlib, base64, io, html
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .engine import safe_analyze,mean_limit

def generate_report(data,context,result,stem):
    stem=Path(stem);stem.parent.mkdir(parents=True,exist_ok=True)
    a=result.get("analysis");plot=""
    if a:
        fig,ax=plt.subplots(figsize=(8,3.5),layout="constrained")
        f={k:np.asarray(v) if k in ("beta","cov_unscaled") else v for k,v in a["fit"].items()}
        palette=["#24587A","#458974","#B27636","#7A608E","#A05555"]
        for k,b in enumerate(a["batches"]):
            d=data[data.batch.astype(str).str.strip()==b]
            endpoints=[float(data.time_month.max()),36,a.get("crossing_months") or 0,(result.get("rule") or {}).get("ceiling_months") or 0]
            g=np.linspace(0,min(a["horizon_months"],max(endpoints)*1.05),300)
            lim,mean=mean_limit(f,a["model"],k,len(a["batches"]),g,a["direction"],a["alpha"])
            col=palette[k%len(palette)]
            ax.scatter(d.time_month,d.value,s=18,color=col,alpha=.8)
            ax.plot(g,mean,color=col,label=str(b));ax.plot(g,lim,color=col,ls="--",lw=1)
        ax.axhline(a["spec"],color="#8B3F3F",lw=1,label="Specification")
        ax.set(xlabel="Time (months)",ylabel=str(data.unit.iloc[0]))
        ax.spines[["top","right"]].set_visible(False);ax.legend(frameon=False,ncol=4,fontsize=8)
        buf=io.BytesIO();fig.savefig(buf,format="png",dpi=160);plt.close(fig)
        plot='<img alt="Данные, средняя линия и односторонняя граница среднего" src="data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()+'" style="width:100%">'
    esc=lambda x:html.escape(str(x))
    js=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
    stem.with_suffix(".json").write_text(js,encoding="utf-8")
    safe_input=data.to_html(index=False,escape=True,border=0)
    rule=result.get("rule") or {};assessment=result.get("requested_assessment")
    table="" if not a else '<table><tr><th>Модель</th><th>Пересечение, мес.</th><th>Потолок, мес.</th></tr><tr><td>'+esc(a['model'])+'</td><td>'+esc(a['crossing_months'])+'</td><td>'+esc(rule.get('ceiling_months'))+'</td></tr></table>'
    h="""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>СтабильТрейс — отчёт</title><script>const setTheme=m=>document.documentElement.dataset.theme=m;setTheme(location.hash.includes('dark')?'dark':'light');addEventListener('message',e=>{if(e.data&&e.data.theme)setTheme(e.data.theme)});</script><style>:root{--brand:#ffcd00;--surface:#fff;--text:#0f172a;--muted:#4e5d73;--border:#bac7da}[data-theme=dark]{--surface:#121214;--text:#fff;--muted:#c4c4c4;--border:#3b3b3c}body{font:16px Arial,sans-serif;background:var(--surface);color:var(--text);max-width:1050px;margin:auto;padding:24px}h1{font-size:30px}h2{font-size:21px}section{padding:16px;border:1px solid var(--border);border-radius:12px;margin:16px 0}pre{font:12px monospace;white-space:pre-wrap;word-break:break-all}table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid var(--border);padding:8px;text-align:left}.notice{border-left:5px solid var(--brand);padding:14px}img{background:#fff;border-radius:12px}@media print{body{font-size:11pt}section{break-inside:avoid}pre{font-size:8pt}}</style></head><body>"""
    h+='<h1>СтабильТрейс · исследовательский отчёт</h1><p class="notice">Не утверждает срок годности. Учебные данные и предпосылки не заменяют экспертизу, промышленную валидацию и требования к регистрационному досье.</p>'
    h+='<section><h2>Статус: '+esc(result['status'])+'</h2><p>'+esc(result.get('review_reasons',result.get('reason','')))+'</p>'+table+'<p>Условное сопоставление периода (не решение о сроке): '+esc(assessment)+'</p></section>'+plot
    h+='<section><h2>Чувствительность к объединению серий</h2><p>Дополнительное сравнение с отдельными прямыми, общая остаточная дисперсия. Это не альтернативное одобрение срока.</p><pre>'+esc(json.dumps(result.get('model_sensitivity'),ensure_ascii=False,indent=2))+'</pre></section>'
    h+='<section><h2>Условия и основания</h2><pre>'+esc(json.dumps(context,ensure_ascii=False,indent=2))+'</pre><pre>'+esc(json.dumps(rule,ensure_ascii=False,indent=2))+'</pre></section>'
    h+='<section><h2>Входные записи</h2>'+safe_input+'</section><section><h2>Полный протокол и прослеживаемость</h2><pre>'+esc(js)+'</pre></section></body></html>'
    stem.with_suffix(".html").write_text(h,encoding="utf-8")
    return str(stem.with_suffix(".html"))

def main():
    p=argparse.ArgumentParser();p.add_argument("--input",required=True);p.add_argument("--context",required=True);p.add_argument("--spec",type=float,required=True);p.add_argument("--direction",choices=["decrease","increase"],default="decrease");p.add_argument("--out",required=True);p.add_argument("--horizon",type=float,default=60.);args=p.parse_args()
    try:
        d=pd.read_csv(args.input,dtype={"record_id":str,"batch":str,"unit":str},keep_default_na=False,na_values=[""],float_precision="round_trip",encoding="utf-8-sig")
        def reject_constant(value):
            raise ValueError("NON_FINITE_JSON_CONSTANT:"+value)
        def no_duplicate_keys(pairs):
            obj={}
            for k,v in pairs:
                if k in obj: raise ValueError("DUPLICATE_CONTEXT_KEY:"+k)
                obj[k]=v
            return obj
        ctx=json.loads(Path(args.context).read_text(encoding="utf-8-sig"),parse_constant=reject_constant,object_pairs_hook=no_duplicate_keys)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        stem=Path(args.out);stem.parent.mkdir(parents=True,exist_ok=True)
        r={"status":"INPUT_READ_ERROR","reason":str(exc),"analysis":None}
        stem.with_suffix(".json").write_text(json.dumps(r,ensure_ascii=False,indent=2))
        print(r["status"]);return 2
    r=safe_analyze(d,args.spec,args.direction,context=ctx,horizon=args.horizon)
    r["raw_context_sha256"]=hashlib.sha256(Path(args.context).read_bytes()).hexdigest()
    r["raw_input_sha256"]=hashlib.sha256(Path(args.input).read_bytes()).hexdigest()
    print(generate_report(d,ctx,r,args.out));print(r["status"])
    return 2 if r["status"] in ("INVALID_DATA","INVALID_CONTEXT") else 0
if __name__=="__main__":raise SystemExit(main())
