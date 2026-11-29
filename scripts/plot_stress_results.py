from pathlib import Path
import pandas as pd
import numpy as np
root=Path(__file__).resolve().parents[1]
# Retry the corrected plotting cell once both actual output files exist.
import matplotlib.pyplot as plt
def display(fig): pass
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.titlesize':11,'axes.labelsize':9,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':False,'figure.dpi':120,'savefig.dpi':300})
figdir=root/'figures';a=pd.read_csv(root/'qa/full_pipeline_summary.csv');h=pd.read_csv(root/'qa/holdout_pipeline_summary.csv')
fig,axs=plt.subplots(1,3,figsize=(11,3.5),layout='constrained')
plotcases=[(a,'heterogeneous_request36','Основной сценарий:\nистинный период < запроса'),(h,'holdout_hetero','Другие параметры:\nистинный период < запроса'),(h,'holdout_control_near_limit','Контроль у границы:\nистинный период > запроса')]
for ax,(df,case,title) in zip(axs,plotcases):
 ss=df[df.scenario==case].set_index('version').loc[['old','new']];vals=ss.inside_rate.to_numpy()*100;errs=np.vstack([vals-ss.wilson_low.to_numpy()*100,ss.wilson_high.to_numpy()*100-vals])
 ax.bar([0,1],vals,color=['#B17C46','#2C5F5A'],width=.6,yerr=errs,capsize=3,error_kw={'lw':.8});ax.set(xticks=[0,1],xticklabels=['Прежнее правило','Текущее правило'],ylim=(0,36),title=title);ax.set_ylabel('Благоприятный условный скрининг, %')
 for i,v in enumerate(vals):ax.text(i,v+3,f'{v:.1f}%'.replace('.',','),ha='center',fontsize=10)
fig.savefig(figdir/'stress_tradeoff.png',dpi=300,bbox_inches='tight');fig.savefig(figdir/'stress_tradeoff.pdf',bbox_inches='tight');display(fig);plt.close(fig)
sim=pd.read_csv(root/'qa/monte_carlo_coverage.csv');ps=pd.read_csv(root/'qa/pseudoreplication.csv');fig,axs=plt.subplots(1,2,figsize=(10,3.25),layout='constrained')
sub=sim[sim.scenario=='small_slope_difference'].set_index('method').loc[['selected','fixed_separate']]
axs[0].bar([0,1],sub.event_rate*100,color=['#B17C46','#2C5F5A'],width=.6);axs[0].set(xticks=[0,1],xticklabels=['Отбор модели','Отдельные линии'],ylabel='Оптимистическая граница в t*, %',ylim=(0,33),title='Разные наклоны: 10 000 симуляций')
axs[1].bar([0,1],ps.event_rate*100,color=['#2C5F5A','#B17C46'],width=.6);axs[1].set(xticks=[0,1],xticklabels=['21 среднее\nпо образцам','126 инъекций\nкак независимые'],ylim=(0,33),title='Псевдорепликация: 10 000 симуляций')
for ax,vals in zip(axs,[sub.event_rate.to_numpy()*100,ps.event_rate.to_numpy()*100]):
 for i,v in enumerate(vals):ax.text(i,v+1,f'{v:.2f}%'.replace('.',','),ha='center',fontsize=10)
fig.savefig(figdir/'statistical_blind_spots.png',dpi=300,bbox_inches='tight');fig.savefig(figdir/'statistical_blind_spots.pdf',bbox_inches='tight');display(fig);plt.close(fig)
pd.concat([a.assign(stage='exploratory'),h.assign(stage='holdout')],ignore_index=True).to_csv(root/'qa/stress_figure_values.csv',index=False)