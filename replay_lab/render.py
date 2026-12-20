"""Render a self-contained, offline report using the recorded outputs."""
import csv
import html
import json
from pathlib import Path
BASE=Path(__file__).resolve().parent
def read(file):
    return json.loads((BASE/file).read_text(encoding='utf8'))
def data(name):
    with (BASE/'results'/(name+'.csv')).open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))
def render():
    hist=read('history.json')
    briefs=read('requirements.json')
    names={x['project']:x['repo'] for x in hist}
    checks=data('validation')
    edges=data('edge_cases')
    assert len(hist)==3*len(briefs) and all(len(v)==3 for v in briefs.values())
    assert all(x['passed']=='1' for x in checks)
    scores=data('classification')
    lines=['# Matched milestones','','The briefs below summarize the behaviors sent to the fresh agents. These were reconstructed from source history. The links identify the accepted historical snapshots. Only the next addition was released after validation. Each addition retained the previous contract except the explicit change to the unsupported-browser value in E.','']
    for c,name in names.items():
        lines+=['## '+c+' · '+name,'']
        for entry in [h for h in hist if h['project']==c]:
            stage=entry['stage']
            code=entry['sha'][:9]
            lines+=[f"**{stage}** · {entry['date'][:10]} · [{code}]({entry['url']}) · [historical files](reference/{c}/{stage}/) · [fresh replay](independent/{c}/{stage}/index.js) · [first pass](agents/{c}/{stage}/index.js)",'',briefs[c][stage-1],'']
    (BASE/'milestones.md').write_text('\n'.join(lines),encoding='utf8')
    summary=[]
    for name,title in [('fresh','Fresh sessions'),('extra_checks','Passed extra checks'),('fresh_without_F','Exclude reused origin'),('first_pass','First pass')]:
        vals=[x for x in scores if x['run']==name]
        summary.append('<tr><th scope="row">'+html.escape(title)+'</th>'+''.join(
            '<td>'+v['correct']+' / '+v['total']+'</td>' for v in vals)+'</tr>')
    state=dict(briefs=briefs,names=names,history=[{k:x[k] for k in ('project','stage','date','url','sha')} for x in hist],
        scores=[x for x in data('predictions') if x['run']=='fresh'],
        snapshot=[x for x in data('snapshots') if x['side']!='agents'],
        traces=[x for x in data('paths') if x['run']=='fresh'],
        errors=[x for x in edges if x['passed']=='0'],
        counts={c:sum(x['project']==c and x['side']=='reference' for x in checks) for c in names})
    tpl=(BASE/'template.html').read_text(encoding='utf8')
    out=tpl.replace('@@summary@@',''.join(summary)).replace('@@data@@',json.dumps(state,ensure_ascii=False).replace('</','<\\/'))
    (BASE/'report.html').write_text(out,encoding='utf8')
if __name__=='__main__':
    render()
