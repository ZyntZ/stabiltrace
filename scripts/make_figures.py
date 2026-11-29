from pathlib import Path
import sys, json, importlib
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
out=ROOT;work=ROOT/'prototype';sys.path.insert(0,str(work))
import stabiltrace.engine as em
D=pd.read_csv(work/'data/synthetic_linear.csv')
figdir=out/'figures';figdir.mkdir(exist_ok=True)
# Stable matplotlib figures and source data; evidence computed in this environment.
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
def display(obj): pass
em=importlib.reload(em)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.labelsize':9,'axes.titlesize':10,'figure.dpi':120,'savefig.dpi':300,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':False})
colors=['#2C5F5A','#526984','#B17C46'];ink='#18332F';gray='#5B6762';red='#A64039'
def savefig(fig,name):
 fig.savefig(figdir/f'{name}.png',dpi=300,bbox_inches='tight',facecolor='white');fig.savefig(figdir/f'{name}.pdf',bbox_inches='tight',facecolor='white');display(fig);plt.close(fig)
# workflow
fig,ax=plt.subplots(figsize=(10,2.6));ax.set_xlim(0,10);ax.set_ylim(0,2.6);ax.axis('off')
boxes=[(.1,'Записи + контекст','CSV и JSON'),(2.15,'Контроль входа','ID, единицы, область'),(4.2,'Три модели серий','ANCOVA + граница'),(6.25,'Правило отдельно','Условия → основание'),(8.3,'Отчёт + паспорт','HTML и JSON')]
for x,title,sub in boxes:
 ax.add_patch(FancyBboxPatch((x,1.15),1.6,1.05,boxstyle='round,pad=0.08',fc='#F0F5F2',ec='#A5B7AD',lw=.8))
 ax.text(x+.8,1.85,title,ha='center',va='center',fontsize=8.5,fontweight='bold',color=ink)
 ax.text(x+.8,1.48,sub,ha='center',va='center',fontsize=7.5,color=gray)
 if x<8:ax.annotate('',xy=(x+2.02,1.67),xytext=(x+1.73,1.67),arrowprops={'arrowstyle':'->','color':gray,'lw':1})
ax.text(5,.45,'Ошибка → отказ     •     Неизвестное основание / диагностика → экспертное рассмотрение',ha='center',fontsize=9,color=ink)
savefig(fig,'workflow')
# published real cases: keep orientations separate.
fig,axs=plt.subplots(1,2,figsize=(10,3.7),layout='constrained')
for ax,product,spec,title,H in zip(axs,['docetaxel','pemetrexed'],[1.5,1.2],['Доцетаксел: линейный расчёт','Пеметрексед: кривизна → рассмотрение'],[32,36]):
 d=pd.read_csv(work/'data'/f'pavcnik2024_{product}_inverted.csv');a=em.fit_analysis(d,spec,'increase');f={k:np.asarray(v) if k in ['beta','cov_unscaled'] else v for k,v in a['fit'].items()}
 grid=np.linspace(0,H,200)
 for k,b in enumerate(a['batches']):
  sub=d[d.batch.astype(str)==b];ax.scatter(sub.time_month,sub.value,s=21,color=colors[k],label='Серия '+b,zorder=3)
  lim,mean=em.mean_limit(f,a['model'],k,len(a['batches']),grid,'increase')
  ax.plot(grid,mean,color=colors[k],lw=1);ax.plot(grid,lim,color=colors[k],lw=.8,ls='--')
 ax.axhline(spec,color=red,lw=.9,label='Верхний предел')
 ax.axvspan(24,H,color='#EEF1ED',zorder=-5)
 ax.set(xlabel='Время, мес.',ylabel='IMP1, %',title=title,xlim=(-.8,H),ylim=(0,spec*1.25))
 ax.legend(loc='upper left',frameon=False,fontsize=7,ncol=2)
 ax.text(.98,.06,'Штрих: верхняя 95%-ная граница среднего',ha='right',transform=ax.transAxes,fontsize=6.8,color=gray)
savefig(fig,'published_cases')
# benchmark
comp=pd.read_csv(out/'qa/reference_comparison.csv')
fig,ax=plt.subplots(figsize=(8,3),layout='constrained')
ax.scatter(range(1,32),comp.root_abs_error_months*1e6,s=24,c=[colors[0]]*25+[colors[2]]*6)
ax.axhline(30,color=red,ls='--',lw=.8,label='Допуск 3 × 10⁻⁵ мес.')
ax.axvline(25.5,color='#ABB6B0',lw=.6)
ax.set(xlabel='Сравнительный запуск',ylabel='|Python − R|, 10⁻⁶ мес.',xticks=[1,5,10,15,20,25,31],ylim=(-1,34))
ax.text(12,27,'25 учебных запусков',ha='center',fontsize=8,color=gray);ax.text(28.5,27,'6 опубликованных\nподнаборов',ha='center',fontsize=7.5,color=gray)
savefig(fig,'reference_errors')
# naive educational comparator, not a recommendation
fig,ax=plt.subplots(figsize=(7.5,2.8),layout='constrained')
nr=pd.read_csv(out/'qa/naive_pooling_comparison.csv').set_index('case').loc['b4_b7_b8'];vals=[nr.controlled_months,nr.naive_pooled_months]
ax.barh([1,0],vals,color=[colors[0],colors[2]],height=.52)
ax.set(yticks=[1,0],yticklabels=['Разные линии серий','Одна линия, серии стёрты'],xlabel='Пересечение границы среднего, мес.',xlim=(0,34))
for y,v in zip([1,0],vals):ax.text(v+.4,y,f'{v:.2f}'.replace('.',','),va='center',fontsize=10)
ax.spines[['left','top','right']].set_visible(False)
ax.text(.01,1.03,'Учебный exp1: b4 / b7 / b8; неравное наблюдение → экспертное рассмотрение',transform=ax.transAxes,fontsize=8,color=gray)
savefig(fig,'naive_pooling')
# synthetic demonstration
fig,ax=plt.subplots(figsize=(8,3.2),layout='constrained')
a=em.fit_analysis(D,95);f={k:np.asarray(v) if k in ['beta','cov_unscaled'] else v for k,v in a['fit'].items()};grid=np.linspace(0,44,200)
for k,b in enumerate(a['batches']):
 dd=D[D.batch==b];ax.scatter(dd.time_month,dd.value,color=colors[k],s=20,label='Серия '+b)
lim,mean=em.mean_limit(f,a['model'],0,3,grid,'decrease');ax.plot(grid,mean,color=ink,lw=1.3,label='Общая линия');ax.plot(grid,lim,color=ink,lw=1,ls='--',label='Нижняя 95%-ная граница')
ax.axhline(95,color=red,lw=.9);ax.axvline(24,color='#738473',ls=':',lw=1);ax.axvline(36,color=colors[2],ls=':',lw=1);ax.axvspan(24,44,color='#F2F3EF',zorder=-5)
ax.set(xlabel='Время, мес.',ylabel='Количественный показатель, %',xlim=(-1,44),ylim=(94,101))
ax.legend(frameon=False,fontsize=7,ncol=3,loc='upper right');ax.text(24.5,94.3,'24',fontsize=8);ax.text(36.5,94.3,'36',fontsize=8)
savefig(fig,'synthetic_demo')
from PIL import Image
im=Image.open(figdir/'workflow.png')
im.crop((0,0,im.width,int(im.height*.66))).save(figdir/'workflow_compact.png',dpi=(300,300))
