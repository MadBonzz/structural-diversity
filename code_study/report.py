"""Generate a status-aware research report from local records. No API calls."""
import csv
from data import *
from judge import location
from diagnostics import diagnose

def pct(x):
    return '–' if x is None else f'{x:.1%}'
def number(x):
    return '–' if x is None else f'{x:.3f}'
def interval(v):
    return '['+', '.join(number(x)for x in v)+']'
def pct_interval(v):
    return ' to '.join(pct(x) for x in v)
def make():
    plan()
    overview()
    refs=load(BASE/'references.json')
    stats=load(OUT/'historical.json')
    rows=attrition()
    outcomes=diagnose()
    refs_q={k:r for k,r in refs.items() if k.startswith('Q')}
    n_stages=sum(len(x['stages'])for x in refs_q.values())
    n_checks=sum(len(s['core'])for r in refs_q.values()for s in r['stages'])
    gate=load(JR/'calibration.json')if (JR/'calibration.json').exists() else None
    transfer=load(JR/'transfer.json')if (JR/'transfer.json').exists() else None
    rated={}
    for p in 'CQ':
        jobs=schedule(prepare(p),p)
        rated[p]=(sum((location(j)/'result.json').exists()for j in jobs),len(jobs))
    usable=(OUT/'inference.json').exists() and transfer is not None and finished('Q') and finished('C')
    inference=load(OUT/'inference.json')if usable else []
    if usable and not any('judge'in x.get('rq5',{})for x in inference):
        usable=False
    if not finished('Q') or not finished('C'):phase='Provider histories incomplete'
    elif gate is None:phase='Judge calibration pending'
    elif not gate['passed']:phase='Calibration gate failed'
    elif not transfer:phase='Evaluation scoring pending'
    elif not usable:phase='No eligible scored comparison yet'
    elif not transfer['passed'] or all(r['descriptive_only'] for r in inference):phase='Scoring complete · exploratory results only'
    else:phase='Analysis available'
    lines=['# RQ4 and RQ5 · Matched software histories','',f'**{phase}.** Snapshot made {now()[:19]} UTC.',
        '', '[Plan](design.md) · [Milestones and functional requirements](results/milestones.csv) · [Calibration policy](judge_policy.json) · [Run instructions](README.md)','',
        '## Run ledger','','| Writer | Saved replies | Accepted stages | Complete histories | Failed histories | Pending histories |',
        '|---|---:|---:|---:|---:|---:|']
    for p in PROVIDERS:
        a=[r for r in rows if r['provider']==p]
        replies=len(list((ROOT/p).glob('*/*/*/reply.json')))
        c=Counter(r['terminal']for r in a)
        lines.append(f"| {MODELS[p]} | {replies} | {sum(r['passed'] for r in a)}/150 | {c['complete']}/46 | {c['development_failure']+c['sealed_failure']} | {c['pending']} |")
    done={(r['project'],r['replicate'],r['provider'])for r in rows if r['terminal']=='complete'}
    matched=[(k,r) for k,r in order() if k.startswith('Q')and all((k,r,p) in done for p in PROVIDERS)]
    if usable and not matched:
        lines[5:5]=['','## What the experiment supports','',
            'No evaluation history passed for both writers. A three-way comparison is unavailable. A failed implementation has no measurable trajectory after the point of failure.',
            '']
        for rec in inference:
            if rec['subset']!='pair' or 'judge' not in rec.get('rq5',{}):continue
            q=rec.get('rq4',{});classifier=rec['rq5']['judge']
            if 'delta' not in q:continue
            lines[10:10]=[f"The secondary comparison covers {sum(map(len,rec['included'].values()))} completed {MODELS[rec['provider']]} histories in {rec['projects']} projects from {rec['developers']} developers. Historical projects differed from one another more often by {q['delta']*100:.1f} percentage points on average. The interval for that difference includes zero. A classifier using the judge scores reached {pct(classifier['accuracy'])} balanced accuracy with developers held out. The data do not establish a dependable authorship signal.",'']
    lines+=['','A reply is a single proposed source file. A repair is another reply for the same milestone. An accepted milestone passes both the visible development checks and the concealed cases, including regressions. A complete history passes every milestone. Judge ratings are a separate count.',
            '', '### Functional outcomes by split','',
            '| Set | Writer | Passed all | Failed development | Failed concealed cases | Pending | Distinct completed projects |',
            '|---|---|---:|---:|---:|---:|---:|']
    for split,label in [('C','Calibration'),('Q','Evaluation')]:
        for p in PROVIDERS:
            subset=[r for r in rows if r['provider']==p and r['project'].startswith(split)]
            counts=Counter(r['terminal'] for r in subset)
            unique=len({r['project'] for r in subset if r['terminal']=='complete'})
            lines.append(f"| {label} | {p} | {counts['complete']}/{len(subset)} | {counts['development_failure']} | {counts['sealed_failure']} | {counts['pending']} | {unique} |")
    lines+=['',f'Completed evaluation triplets across both runs of each project total **{len(matched)}/40**, covering {len(set(k for k,r in matched))} projects and {len(set(TASKS[k]["group"]for k,r in matched))} developer groups. Each writer also has six separate calibration histories. Replication does not increase the number of developers.',
            '', '[All starts, incomplete cases and reasons](results/attrition.csv) · [Stage ledger](results/stages.csv)',
            '', '## Behavioral validation',
            '',f'{len(refs_q)} new modules from {stats["authors"]} author groups have {n_stages} historical checkpoints. The reference modules passed {n_checks}/{n_checks} cumulative tests. Each of {stats["transitions"]} additions failed at least one new test on the preceding checkpoint. The six disjoint calibration projects contribute another 18 checkpoints. Checks establish bounded API behavior. Browser, package, timer and stream interfaces are simulated.',
            '','### Evaluation repairs','',
            '| Writer | Passed first milestone | Replies | Repairs | Repeated prior code |',
            '|---|---:|---:|---:|---:|']
    for p,x in outcomes.items():
        lines.append(f"| {MODELS[p]} | {x['passed_first']}/{x['planned']} | {x['replies']} | {x['repairs']} | {x['identical_repairs']} |")
    lines+=['','Only resolved stages are counted. A repeated repair reproduces the preceding nonempty source exactly after stripping surrounding whitespace and optional code fences. The model received the failed example ID and a broad failure category. These outcomes depend on the feedback format and simulated interfaces.',
            '', '[Functional failure review](results/functional_review.md) · [Survival by milestone and replicate](results/evaluation_survival.csv) · [Submission ledger](results/evaluation_attempts.csv) · [Example of three incremental submissions](results/query_string_example.md)',
            '', '## Structural judgment','',
            'The codebook has 30 criteria across interface, decomposition, state, control, exceptions and coordination. Three ratings per calibration item and dimension are required. Natural pairs estimate reliability. Controlled changes and reversals test whether ratings track the intended structural changes. Provider completions can add calibration items, so the pending denominator can grow.',
            '', f'Calibration calls saved **{rated["C"][0]}/{rated["C"][1]}** at current coverage. Evaluation calls saved **{rated["Q"][0]}/{rated["Q"][1]}** at current coverage. Evaluation requires a calibration pass.',
            '', 'Each rating describes one dimension of a pair of successive accepted versions. Calibration has its own projects and repeated judgments. Evaluation rates successive accepted versions on a separate set of 20 projects. The classifier and structural comparisons use only criteria retained in calibration.']
    if (OUT/'initial_batch_diagnostic.json').exists():
        lines+=['','[First 870 ratings](results/initial_batch_diagnostic.json) · [Provisional criteria](results/initial_batch_features.csv). The first batch alone cannot authorize evaluation.']
    if gate:
        verdict='passed' if gate['passed'] else 'failed'
        lines+=['',f'Calibration {verdict} on {gate["scored_items"]} natural changes and {gate["control_items"]} controls. The judge retained {len(gate["eligible"])}/30 criteria. Agreement α was {number(gate["all_feature_alpha"])} overall and {number(gate["retained_alpha"])} on the retained criteria. [Per-feature exclusions](ratings/feature_reliability.csv).']
    if transfer:
        verdict='passed' if transfer['passed'] else 'failed'
        lines+=['',f'The check on {transfer["scored_items"]} repeated evaluation changes **{verdict}**. Pooled α was {number(transfer["all_feature_alpha"])}. Only {len(transfer["eligible"])}/{len(transfer["detail"])} criteria met all individual requirements. The analysis keeps the original calibration choices. [Repeat results](ratings/transfer.csv).']
    if (OUT/'verified_ratings.csv').exists():
        lines+=['','[Event and answer verification ledger](results/verified_ratings.csv)']
    lines+=['','## Historical structural baseline','',
        f'The median structural node count changed from {stats["first_nodes"]:g} to {stats["last_nodes"]:g}. In the {stats["transitions"]} transitions the number of functions rose in {stats["functions_increased"]}, stayed flat in {stats["functions_constant"]} and fell in {stats["functions_decreased"]}. Median function-shape retention was {pct(stats["median_shape_retention"])}. A retained shape can have a different implementation or behavior.',
        '', '[Syntax measurements](results/Q_snapshots.csv) · [Step changes](results/Q_transitions.csv) · [Independent factual checks](results/Q_criteria.csv)',
        '', '## Matched results','']
    if finished('Q') and not matched:
        lines+=['No project and replicate passed for both writers. The primary matched comparison and cross-provider transfer cannot be estimated. Any single-writer result is secondary and conditional on passing every milestone.', '']
    if not usable:lines+=['No calibrated human-versus-model result is available. The historical baseline alone cannot establish a structural authorship difference.']
    else:
        for rec in inference:
            if rec['subset'] not in ('common','pair') or not rec['projects']:continue
            label='Both writers passed' if rec['subset']=='common' else 'Secondary comparison with historical versions'
            lines+=[f'### {label} · {MODELS[rec["provider"]]}','',f'{rec["projects"]} matched projects from {rec["developers"]} developer groups.']
            if rec['descriptive_only']:lines+=['Interpret descriptively. Only primary comparisons passing the transfer and minimum developer thresholds qualify for inference.']
            q=rec.get('rq4',{})
            if 'delta' in q:
                adjustment=f', Holm p {number(q["holm_p"])}' if 'holm_p' in q else ''
                lines+=['',f'**RQ4.** Mean between-developer distance was {number(q["historical"])} for humans and {number(q["model"])} for the model. Difference {number(q["delta"])} with 95% interval {interval(q["interval"])}, paired swap p {number(q["p"])}{adjustment}.']
            if rec.get('rq5'):
                lines+=['','**RQ5.** The classifier holds out all projects of one developer at a time. Paired ranking gives the fraction of pairs in which the model code received the higher AI probability, splitting ties evenly. Intervals resample the held-out results by developer.',
                        '', '| Classifier input | Balanced accuracy | 95% interval | Paired ranking |','|---|---:|---:|---:|']
                labels={'size':'Size only','final':'Final syntax','changes':'Syntax changes','judge':'Calibrated change ratings'}
                for m,x in rec['rq5'].items():
                    lines+=[f'| {labels.get(m,m)} | {pct(x["accuracy"])} | {pct_interval(x["interval_fixed_oof"])} | {pct(x["paired_ranking"])} |']
                x=rec['rq5']['judge']
                lines+=['',f'At the fixed 0.5 threshold the judge-based classifier recognized {pct(x["human_recall"])} of human cases and {pct(x["model_recall"])} of model cases. A correct ranking can occur even when both scores fall on the same side of that threshold.']
                if 'p' in x:lines+=['',f'Label-swap p {number(x["p"])}, Holm p {number(x.get("holm_p"))}.']
            lines+=['']
        lines+=['[Sensitivities, coverage and raw results](results/inference.json) · [Out-of-fold predictions](results/predictions.csv)']
        if (OUT/'fitted.json').exists():lines+=['[Classifier weights](results/fitted.json)']
        if (OUT/'secondary_checks.md').exists():lines+=['','[Exploratory checks by replicate, implementation size and developer, with independent validation](results/secondary_checks.md)']
    lines+=['','## Historical projects','','| ID | Module | Author group | Accepted source versions |','|---|---|---|---|']
    for k,r in refs.items():
        links=' · '.join(f"[{x['date'][:10]}]({x['url']})" for x in r['stages'])
        lines+=[f"| {k} | {r['stages'][0]['repo']} | {r['group']} | {links} |"]
    lines+=['','## Limits','',
        'This is a selected set of small JavaScript modules across historical language eras. Some authors contribute more projects. Test checks cover the specified API subset, and historical modules may implement more. The classifiers leave out each developer, including all matched versions and reruns. Historical and model-created code differ in era and possible training exposure. API calls without recoverable replies and tests that did not pass must remain visible in the study ledger. A strong result here would still require independent replication on later projects and review of the judge by human annotators.']
    (BASE/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(phase)
if __name__=='__main__':make()
