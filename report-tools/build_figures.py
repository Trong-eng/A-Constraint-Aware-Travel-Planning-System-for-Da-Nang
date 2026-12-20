"""Regenerate the five two-configuration figures and check their source statistics."""
import csv
from pathlib import Path
from collections import Counter
from statistics import median
from math import ceil, isclose
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mt
from matplotlib.patches import Patch
import numpy as np
BASE = Path(__file__).resolve().parents[1]
SRC = BASE / 'evaluation/results/b5-v1-comparison'
OUT = BASE / 'report/figures/plots'
OUT.mkdir(exist_ok=True,parents=True)
rows = list(csv.DictReader((SRC/'paired.csv').open()))
trials = [r for r in csv.DictReader((SRC/'trials.csv').open()) if r['method'] in ('baseline','hint')]
assert len(rows)==len({r['case_id'] for r in rows})==300
assert len(trials)==len({(r['case_id'],r['method']) for r in trials})==600
assert not any(int(r['violation_count']) or r['error'] or r['metadata_errors']!='[]' for r in trials)
groups = ['small','medium','large']
methods = ['baseline','hint']
series = ['Baseline','With hint']
INK,TEAL,RUST,MUTED,LINE,PALE = '#142F44','#006C69','#AC4B28','#465E70','#CDD9DF','#A9D8D2'
colors = [INK,TEAL]
plt.rcParams.update({'font.size':9,'font.family':'DejaVu Sans','axes.labelcolor':INK, 'text.color':INK,'xtick.color':MUTED,'ytick.color':MUTED,
                     'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,
                     'ytick.major.size':0,'xtick.major.size':0,'axes.axisbelow':True})
def save(fig,name):
    fig.savefig(OUT/(name+'.pdf'), bbox_inches='tight',pad_inches=.055,metadata={'Creator':'Da Nang travel planner','CreationDate':None})
    plt.close(fig)
def data(m,grp=None):
    return [r for r in trials if r['method']==m and (grp is None or r['group']==grp)]
def stat(m,g=None):
    rec=data(m,g)
    times=sorted(float(r['total_seconds']) for r in rec)
    return [sum(r['feasible']=='True' for r in rec),sum(r['optimal']=='True' for r in rec),
            median(float(r['solve_seconds']) for r in rec),times[ceil(.95*len(rec))-1]]
all_stats=[stat(m) for m in methods]
# Validate each rerun against its own published tables. A different objective
# or a time-limited run can legitimately change any of the counts.
summary = {(r['method'], r['value']): r for r in csv.DictReader((SRC/'summary.csv').open())}
by_case = {(r['case_id'], r['method']): r for r in trials}
for m in methods:
    for group in [None, *groups]:
        record = summary[m, group or 'all']
        valid, optimal, solve, latency = stat(m, group)
        assert int(record['runs']) == len(data(m, group)) == (100 if group else 300)
        assert valid == int(record['feasible_count']) and optimal == int(record['optimal_count'])
        assert isclose(solve, float(record['solve_median_seconds']))
        assert isclose(latency, float(record['p95_total_seconds']))
    for row in rows:
        trial = by_case[row['case_id'], m]
        for key in ('feasible', 'U', 'T', 'Z', 'gap_percent', 'solve_seconds', 'total_seconds'):
            assert row[m+'_'+key] == trial[key], (row['case_id'], m, key)
outcomes = Counter(r['hint_vs_baseline'] for r in rows)
matched = [r for r in rows if r['baseline_feasible']==r['hint_feasible']=='True']
assert len(matched) == outcomes['higher'] + outcomes['equal'] + outcomes['lower']
assert all_stats[1][0] - all_stats[0][0] == outcomes['gained'] - outcomes['lost']
for r in matched:
    delta = int(r['hint_Z']) - int(r['baseline_Z'])
    assert r['hint_vs_baseline'] == ('higher' if delta > 0 else 'lower' if delta < 0 else 'equal')
print('Verified overall and paired statistics:',all_stats)
for g in groups: print(g, [stat(m,g) for m in methods])
fig,ax=plt.subplots(figsize=(6.18,1.38))
for j,(v,o,s,t) in enumerate(all_stats):
    left=0
    for val,col,txt in zip((o,v-o,300-v),(TEAL,PALE,RUST),('white',INK,'white')):
        if val:
            ax.barh(1-j,val,left=left,height=.55,color=col)
            ax.text(left+val/2,1-j,str(val),va='center',ha='center',weight='bold',color=txt)
        left+=val
ax.set_yticks([1,0],series);ax.set_xlim(0,300);ax.set_xticks([])
ax.legend(handles=[Patch(color=c,label=l) for c,l in zip((TEAL,PALE,RUST),('Proven optimal','Feasible, proof open','Unknown'))],ncol=3,frameon=False,loc='lower center',bbox_to_anchor=(.46,1),fontsize=8.5,handlelength=1.15)
ax.set_ylim(-.43,1.43)
save(fig,'outcomes')
fig,axes=plt.subplots(1,2,figsize=(6.2,1.58),gridspec_kw={'wspace':.33})
for i,(ax,key,title,maxx,ticks) in enumerate(zip(axes,[2,3],['Median search time (s)','P95 total latency (s)'],[.275,13.4],[[0,.10,.20],[0,5,10]])):
    ax.set_title(title,loc='left',fontsize=9.5,fontweight='bold',pad=7)
    ax.set_yticks([1,0],series if i==0 else ['',''])
    ax.set_xlim(0,maxx);ax.set_xticks(ticks)
    ax.set_ylim(-.52,1.52);ax.grid(axis='x',color=LINE,linewidth=.65)
    for j,m in enumerate(methods):
        v=stat(m)[key]
        ax.barh(1-j,v,color=colors[j],height=.42)
        ax.text(v+.02*maxx,1-j,f'{v:.4f}',va='center',ha='left',fontsize=8.4)
save(fig,'timing')
for key,filename in [(0,'feasibility'),(1,'optimality')]:
    fig,ax=plt.subplots(figsize=(6.12,1.92))
    for j,m in enumerate(methods):
        vals=[stat(m,g)[key] for g in groups]
        y=np.arange(3)[::-1] + (.158 if j==0 else -.158)
        ax.barh(y,vals,height=.25,color=colors[j],label=series[j])
        for p,v in zip(y,vals):
            ax.text(v+1.4,p,f'{v}%',ha='left',va='center',fontsize=8.8,fontweight='bold',color=colors[j])
    ax.set_yticks([2,1,0],['Small','Medium','Large'])
    ax.set_xticks(range(0,101,20));ax.set_xlim(0,113);ax.set_ylim(-.45,2.45)
    ax.grid(axis='x',color=LINE,linewidth=.6)
    ax.legend(ncol=2,loc='lower center',bbox_to_anchor=(.48,.97),frameon=False,fontsize=8.4,handlelength=1)
    save(fig,filename)
fig,axes=plt.subplots(2,1,figsize=(6.29,3.35),sharex=True,gridspec_kw={'hspace':.25})
for j,(ax,m) in enumerate(zip(axes,methods)):
    ax.set_yscale('log');ax.set_ylim(.00095,21)
    ax.set_yticks([.001,.01,.1,1,10],['0.001','0.01','0.1','1','10'])
    ax.grid(axis='y',color=LINE,linewidth=.55)
    ax.set_xlim(2,103);ax.set_xticks([5,10,20,30,40,50,60,70,80,90,100])
    ax.axhline(10,color=RUST,lw=.85,ls=(0,(4,2)),zorder=2)
    for x in [10.5,30.5]: ax.axvline(x,color=MUTED,lw=.65,ls=(0,(2,3)),alpha=.65)
    ax.scatter([int(r['n']) for r in rows],[float(r[m+'_solve_seconds']) for r in rows],color=colors[j],s=8,alpha=.58,lw=0,zorder=3)
    ax.text(.985,.13,series[j],transform=ax.transAxes,ha='right',va='center',color=colors[j],weight='bold',fontsize=9.2)
    ax.set_ylabel('Seconds',fontsize=8.4);ax.tick_params(labelsize=8)
    ax.yaxis.set_minor_locator(mt.NullLocator())
axes[1].set_xlabel('Number of candidate attractions',fontsize=8.8)
save(fig,'search-by-size')
