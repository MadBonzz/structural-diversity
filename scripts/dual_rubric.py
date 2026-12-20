"""Four-source exploration with isolated Sol jobs; candidates are not human validated."""
from __future__ import annotations
import collections
import hashlib
import itertools
import json
from pathlib import Path
import worker_runtime as rt
from expanded_pipeline import BASE, SCHEMA, TEMPLATE, DISCOVER

VERSION = 'multi_rubric_v3'
PROVIDERS = ('groq', 'gemini', 'cohere')
obj, arr, enum = rt.obj, rt.arr, rt.enum
S, B, SS = rt.S, rt.B, rt.SS
# New stage names leave all original schema/cache semantics untouched.
rt.SCHEMAS.update({
 'dual_schema': rt.SCHEMAS['schema_discovery'],
 'dual_reconcile': rt.SCHEMAS['schema_reconcile'],
 'dual_template': rt.SCHEMAS['template'],
 'dual_features': rt.SCHEMAS['feature_discovery'],
 'dual_compare': obj(differences=arr(obj(dimension=S,description=S,
     evidence=arr(obj(source=enum('A','B','C','D'),quote=S)),possible_confound=S)),
     commonalities=SS,limitations=SS),
 'dual_quality': obj(reviews=arr(obj(feature_id=S,answerable_text_alone=B,
     locatable_evidence=B,self_explanatory=B,single_construct=B,formatting_only=B,
     decision=enum('retain','reject'),reason=S))),
 'dual_dedup': obj(clusters=arr(obj(representative_id=S,member_ids=SS,reason=S)),unresolved=SS),
 'dual_score': obj(scores=arr(obj(feature_id=S,status=enum('scored','not_applicable','uncertain'),
     values=SS,evidence=SS,reason=S))),
})
RECONCILE = BASE + """Consolidate three independently discovered structural schemas.
Merge only synonyms; preserve distinct constructs and record disputes. Do not use
any previous instrument or target a desired dimension count.
Return {"dimensions":[{"id":string,"name":string,"definition":string,"scope":string,"style":boolean}],"merge_log":[string],"unresolved":[string]}."""
COMPARE = BASE + """Compare ALL FOUR anonymized structural templates A, B, C, D
side by side for works on the same commissioned content. Do not guess identities
or rank quality. Do not reduce the task to two-source comparisons. Describe shared
and divergent patterns by dimension; flag content/commission/extraction confounds.
For every difference quote evidence from at least two distinct sources, using
exact quotations already in their templates. Diagnostics are not an exclusion rule.
Return {"differences":[{"dimension":string,"description":string,"evidence":[{"source":"A" or "B" or "C" or "D","quote":string}],"possible_confound":string}],"commonalities":[string],"limitations":[string]}."""
DISCOVERY = DISCOVER.replace('matched-pair structural observations','four-source side-by-side structural observations')
QUALITY = BASE + """Screen each supplied question independently. Retained questions
must be answerable from one text alone, have locatable evidence, be self explanatory
with their menus, and measure a single construct. Menus must cover plausible answers
without overlapping choices (except explicitly declared multiselect); reject
incomplete or ambiguous menus as not self explanatory. Reject purely formatting/decorative
features. Do not favor a presumed human/AI direction. Preserve wording, explain
failures rather than silently rewriting. Review every supplied feature ID exactly once.
Return {"reviews":[{"feature_id":string,"answerable_text_alone":boolean,"locatable_evidence":boolean,"self_explanatory":boolean,"single_construct":boolean,"formatting_only":boolean,"decision":"retain" or "reject","reason":string}]}."""
DEDUP = BASE + """Partition ALL candidates into semantic-equivalence clusters,
each ID appearing exactly once. Merge only questions measuring the same construct
with equivalent answer distinctions and applicability. Related but distinct
constructs remain separate, including cross-dimension cases. Select an existing
representative from each cluster. Explain multi-member mergers by candidate IDs
and why distinctions coincide. Leave ambiguities as separate clusters and report
them. This is semantic judgment, not embedding clustering.
Return {"clusters":[{"representative_id":string,"member_ids":[string],"reason":string}],"unresolved":[string]}."""
SCORE = BASE + """Independently score TEXT using every supplied question and menu.
Use only text evidence; no source guesses or previous scores. For scored items use
declared menu values and exact text evidence. Select exactly one value except for
multiselect, where one or more distinct values are allowed. Use not_applicable when
declared applicability fails, uncertain when evidence is insufficient. These are
missing measurements with empty values/evidence, not answer categories.
Return {"scores":[{"feature_id":string,"status":"scored" or "not_applicable" or "uncertain","values":[string],"evidence":[string],"reason":string}]}."""


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def atomic(path,value):
    rt.atomic(Path(path),value)


def exact_ids(found,expected,label):
    if len(found)!=len(set(found)) or set(found)!=set(expected):
        raise rt.WorkerDataError(label+': exact unique ID coverage required')


def validate(stage,output,payload):
    rt.validate_output(stage,output,payload)
    family=rt.family(stage)
    aliases={'dual_schema':'schema_discovery','dual_reconcile':'schema_reconcile',
             'dual_template':'template','dual_features':'feature_discovery'}
    if family in aliases:
        rt.validate_output(aliases[family],output,payload)
    if family=='dual_compare':
        dims={d['id'] for d in payload['schema']}
        for diff in output['differences']:
            if diff['dimension'] not in dims:
                raise rt.WorkerDataError('Unknown comparison dimension')
            rt.nonempty(diff['description'],'Difference description')
            if len({e['source'] for e in diff['evidence']})<2:
                raise rt.WorkerDataError('Difference needs at least two sources')
            for ev in diff['evidence']:
                side=ev['source']
                dim=next(d for d in payload['templates'][side]['dimensions'] if d['id']==diff['dimension'])
                if ev['quote'] not in dim['evidence']:
                    raise rt.WorkerDataError('Quote not exact template evidence')
                rt.quote(ev['quote'],payload['texts'][side])
    elif family=='dual_quality':
        exact_ids([r['feature_id'] for r in output['reviews']],[f['id'] for f in payload['features']],'Quality gate')
        for review in output['reviews']:
            passed=all(review[k] for k in ('answerable_text_alone','locatable_evidence','self_explanatory','single_construct')) and not review['formatting_only']
            if (review['decision']=='retain')!=passed:
                raise rt.WorkerDataError('Contradictory quality gate decision')
            rt.nonempty(review['reason'],'Quality reason')
    elif family=='dual_dedup':
        exact_ids([i for c in output['clusters'] for i in c['member_ids']],[f['id'] for f in payload['features']],'Dedup partition')
        for cluster in output['clusters']:
            if cluster['representative_id'] not in cluster['member_ids']:
                raise rt.WorkerDataError('Representative outside cluster')
            rt.nonempty(cluster['reason'],'Dedup reason')
    elif family=='dual_score':
        features={f['id']:f for f in payload['features']}
        exact_ids([s['feature_id'] for s in output['scores']],features,'Scores')
        for score in output['scores']:
            rt.nonempty(score['reason'],'Score reason')
            if score['status']!='scored':
                if score['values'] or score['evidence']:
                    raise rt.WorkerDataError('Missing measurement has values/evidence')
                continue
            feature=features[score['feature_id']]
            values=score['values']
            if not values or len(values)!=len(set(values)) or not set(values)<={o['value'] for o in feature['options']}:
                raise rt.WorkerDataError('Invalid menu values')
            if feature['type']!='multiselect' and len(values)!=1:
                raise rt.WorkerDataError('Single choice needs exactly one value')
            if not score['evidence']:
                raise rt.WorkerDataError('Scored item requires evidence')
            for quote in score['evidence']:
                rt.quote(quote,payload['text'])
    return output


def step(root,runner,stage,payload,prompt):
    key=digest([VERSION,stage,payload,prompt,rt.schema_for(stage)])
    path=Path(root)/'steps'/(key+'.json')
    if path.exists():
        record=read(path)
        if record.get('key')!=key:
            raise rt.WorkerDataError('Checkpoint provenance mismatch')
        return validate(stage,record['output'],payload)
    worker_payload={k:v for k,v in payload.items() if k!='texts'} if rt.family(stage)=='dual_compare' else payload
    output=runner.job(stage,worker_payload,prompt,rt.schema_for(stage)['required'])
    validate(stage,output,payload)
    atomic(path,{'key':key,'version':VERSION,'stage':stage,'output':output})
    return output


def author_key(row):
    return row['language'],row['cohort'],row['author']


def available(row,summaries):
    mirrors=summaries.get(row['work_id'],{}).get('mirrors',{})
    return all(mirrors.get(p,{}).get('mirror',{}).get('text','').strip()
        and mirrors[p]['mirror'].get('completion_status')=='complete' for p in PROVIDERS)


def panel(rows,summaries,root):
    root=Path(root)
    if len({r['work_id'] for r in rows})!=len(rows):
        raise ValueError('Duplicate sampled work IDs')
    signature=digest([{k:r.get(k) for k in ('work_id','language','cohort','author')} |
                      {'text_hash':digest(r['text'])} for r in rows])
    priority={'sample_hash':signature,'work_ids':[r['work_id'] for r in rows],
        'author_order':list(dict.fromkeys(author_key(r) for r in rows)),
        'rule':'First complete four-source work per author in frozen sampled row order; no audit/length selection.'}
    priority_path=root/'priority.json'
    if priority_path.exists():
        if read(priority_path)['sample_hash']!=signature:
            raise RuntimeError('Sample changed after priority freeze')
    else:
        atomic(priority_path,priority)
    selected,missing=[],[]
    for key in dict.fromkeys(author_key(r) for r in rows):
        candidate=next((r for r in rows if author_key(r)==key and available(r,summaries)),None)
        if candidate is None:
            missing.append(list(key))
        else:
            selected.append(candidate)
    frozen=root/'discovery_panel.json'
    if frozen.exists():
        saved=read(frozen)
        if saved['sample_hash']!=signature:
            raise RuntimeError('Frozen panel belongs to another sample')
        lookup={r['work_id']:r for r in rows}
        selected=[lookup[i] for i in saved['work_ids']]
        missing=[list(author_key(r)) for r in selected if not available(r,summaries)]
        if not missing and saved['text_hashes']!={r['work_id']:digest([r['text']]+
            [summaries[r['work_id']]['mirrors'][p]['mirror']['text'] for p in PROVIDERS]) for r in selected}:
            raise RuntimeError('Frozen panel texts changed')
    coverage={'status':'incomplete_coverage' if missing else 'panel_ready','sample_hash':signature,
        'expected_authors':len(priority['author_order']),'available_authors':len(priority['author_order'])-len(missing),
        'missing_authors':missing,'work_ids':[r['work_id'] for r in selected]}
    atomic(root/'panel_coverage.json',coverage)
    if not missing and not frozen.exists():
        atomic(frozen,{**coverage,'text_hashes':{r['work_id']:digest([r['text']]+
            [summaries[r['work_id']]['mirrors'][p]['mirror']['text'] for p in PROVIDERS]) for r in selected}})
    return selected,coverage



def render_codebook(root,result,filename):
    schema=read(Path(root)/'discovered_schema.json')['dimensions']
    lines=['# Rubric codebook','', 'Status: '+result['status'], '',
           'This is a model-derived instrument. No human validation has been completed.','']
    for dim in schema:
        lines.extend(['## '+dim['name'],'',dim['definition'],'','Scope: '+dim['scope'],''])
        features=[f for f in result['features'] if f.get('schema_dimension',f.get('dimension')) in (dim['id'],dim['name'])]
        if not features:lines.extend(['No retained features in this dimension at this stage.',''])
        for feature in features:
            lines.extend(['### '+feature['id']+': '+feature['name'],'',feature['question'],'',
                          'Type: '+feature['type'],'','Applicability: '+feature['applicability'],'',
                          'Response options:',''])
            lines.extend('- '+o['value']+': '+o['definition'] for o in feature['options'])
            lines.extend(['','Evidence rule: '+feature['evidence_rule'],'',
                          'Counterexample: '+feature['counterexample'],'',
                          'Potential confounds: '+('; '.join(feature['confounds']) or 'None specified.'),''])
    (Path(root)/filename).write_text('\n'.join(lines)+'\n',encoding='utf-8')

def develop(rows,summaries,runner,run_root):
    root=Path(run_root)/'rubric'
    root.mkdir(parents=True,exist_ok=True)
    selected,coverage=panel(rows,summaries,root)
    if coverage['missing_authors']:
        return coverage
    strata=collections.defaultdict(list)
    for row in selected:
        strata[(row['language'],row['cohort'])].append(row)
    if len(selected)!=90 or len(strata)!=6 or any(len(v)<9 for v in strata.values()):
        raise RuntimeError('Discovery needs 90 authors, six language/cohort strata, nine authors minimum per stratum')
    proposals,schema_samples=[],[]
    for repeat in range(3):
        sample=[r for key in sorted(strata) for r in strata[key][repeat*3:repeat*3+3]]
        schema_samples.append([r['work_id'] for r in sample])
        payload={'texts':[{'id':'T'+str(i+1),'text':r['text']} for i,r in enumerate(sample)]}
        proposals.append(step(root,runner,'dual_schema_'+str(repeat),payload,SCHEMA))
    atomic(root/'schema_samples.json',{'human_only':True,'work_ids':schema_samples,'old_draft_supplied':False})
    schema=step(root,runner,'dual_reconcile',{'proposals':proposals},RECONCILE)
    atomic(root/'discovered_schema.json',schema)
    observations,keys=[],[]
    for index,row in enumerate(selected):
        summary=summaries[row['work_id']]
        actual=[('human',row['text'])]+[(p,summary['mirrors'][p]['mirror']['text']) for p in PROVIDERS]
        permutation=list(itertools.permutations(range(4)))[int(digest(row['work_id'])[:8],16)%24]
        texts={label:actual[i][1] for label,i in zip('ABCD',permutation)}
        mapping={label:actual[i][0] for label,i in zip('ABCD',permutation)}
        templates={label:step(root,runner,'dual_template',{'text':text,'schema':schema['dimensions']},TEMPLATE) for label,text in texts.items()}
        # A source-neutral diagnostic is repeated for all sides, avoiding revealing the human side.
        flagged=any(summary['mirrors'][p].get('audit',{}).get('verdict')!='pass'
                    or not summary['mirrors'][p].get('length_ok',False) for p in PROVIDERS)
        compared=step(root,runner,'dual_compare',{'templates':templates,'texts':texts,
            'schema':schema['dimensions'],'content_or_length_flagged':flagged},COMPARE)
        oid='O'+str(index+1).zfill(3)
        observations.append({'id':oid,'observations':compared,'content_or_length_flagged':flagged})
        keys.append({'observation_id':oid,'work_id':row['work_id'],'sources':mapping})
        atomic(root/'private_source_keys'/(oid+'.json'),keys[-1])
        atomic(root/'observations'/(oid+'.json'),observations[-1])
        atomic(root/'templates'/(oid+'.json'),templates)
    atomic(root/'private_source_keys.json',keys)
    atomic(root/'four_source_observations.json',observations)
    runs,candidates=[],[]
    for repeat in range(3):
        for dimension in schema['dimensions']:
            notes=[{'id':o['id'],'differences':[d for d in o['observations']['differences'] if d['dimension']==dimension['id']],
                'commonalities':o['observations']['commonalities'],'limitations':o['observations']['limitations'],
                'content_or_length_flagged':o['content_or_length_flagged']} for o in observations]
            proposal=step(root,runner,'dual_features_'+str(repeat),{'dimension':dimension,'observations':notes},DISCOVERY)
            runs.append({'repeat':repeat,'dimension':dimension['id'],'proposal':proposal})
            for feature in proposal['features']:
                candidates.append({**feature,'id':'F'+str(len(candidates)+1).zfill(4),
                    'discovery_repeat':repeat,'schema_dimension':dimension['id']})
            atomic(root/'discovered_candidates.json',{'status':'discovered_not_validated','runs':runs,'features':candidates})
    reviews=[]
    for i in range(0,len(candidates),20):
        reviews.extend(step(root,runner,'dual_quality',{'features':candidates[i:i+20]},QUALITY)['reviews'])
    atomic(root/'quality_gate.json',{'reviews':reviews})
    keep={r['feature_id'] for r in reviews if r['decision']=='retain'}
    screened=[f for f in candidates if f['id'] in keep]
    dedup=step(root,runner,'dual_dedup',{'features':screened},DEDUP) if screened else {'clusters':[],'unresolved':[]}
    atomic(root/'semantic_dedup.json',{'method':'Sol semantic-equivalence partition; deviation from paper embedding clustering',**dedup})
    representatives={c['representative_id'] for c in dedup['clusters']}
    result={'status':'candidates_ready','validation_status':'screened_deduplicated_not_reliability_or_human_validated',
        'features':[f for f in screened if f['id'] in representatives],'panel_size':len(selected),'source_count':4,
        'candidate_count':len(candidates),'quality_retained_count':len(screened),
        'deviations':['Three model mirrors rather than five; four templates rather than six. Cohere has a 4,096-token output cap.',
          'Sol semantic deduplication rather than F2LLM-4B embedding single linkage at cosine .85.',
          'No human validation supplied.'],'next':'Separate 60-text five-repeat calibration before instrument freeze.'}
    atomic(root/'candidate_codebook.json',result)
    render_codebook(root,result,'candidate_codebook.md')
    return result


def nominal_alpha(items):
    """Krippendorff nominal alpha; None missing, multiselect exact-set categories."""
    usable=[[v for v in item if v is not None] for item in items]
    usable=[item for item in usable if len(item)>=2]
    counts=collections.Counter(v for item in usable for v in item)
    n=sum(counts.values())
    if n<2:
        return {'alpha':None,'reason':'insufficient_paired_measurements','pairable_items':len(usable),'ratings':n}
    observed=sum(sum(a!=b for a in item for b in item)/(len(item)-1) for item in usable)/n
    expected=sum(ac*bc for a,ac in counts.items() for b,bc in counts.items() if a!=b)/(n*(n-1))
    return {'alpha':1-observed/expected if expected else None,
        'reason':'estimated' if expected else 'constant_measurements_no_expected_disagreement',
        'pairable_items':len(usable),'ratings':n,'observed_disagreement':observed,'expected_disagreement':expected}


def calibrate(rows,summaries,runner,run_root,repeats=5,threshold=.8,module_size=15):
    """Bounded repeat scoring measures Sol stability, never human agreement."""
    if repeats!=5 or not 0<=threshold<=1 or not 1<=module_size<=30:
        raise ValueError('Use five repeats, valid threshold and module_size 1..30')
    root=Path(run_root)/'rubric'
    features=read(root/'candidate_codebook.json')['features']
    if not features:
        result={'status':'no_candidates','features':[],'human_validated':False}
        atomic(root/'calibrated_codebook.json',result)
        return result
    selected,coverage=panel(rows,summaries,root)
    if coverage['missing_authors']:
        return coverage
    strata=collections.defaultdict(list)
    for row in selected:
        strata[(row['language'],row['cohort'])].append(row)
    if len(strata)!=6 or any(len(v)<10 for v in strata.values()):
        raise RuntimeError('Calibration needs six strata with ten available authors each')
    texts=[]
    for si,key in enumerate(sorted(strata)):
        for index,row in enumerate(strata[key][:10]):
            source=('human',*PROVIDERS)[(si*10+index)%4]
            text=row['text'] if source=='human' else summaries[row['work_id']]['mirrors'][source]['mirror']['text']
            texts.append({'id':'C'+str(len(texts)+1).zfill(3),'work_id':row['work_id'],'source':source,
                          'stratum':list(key),'text':text})
    manifest={'version':VERSION,'text_hashes':{t['id']:digest(t) for t in texts},
        'feature_hash':digest(features),'repeats':repeats,'threshold':threshold,'module_size':module_size,
        'selection_rule':'First ten frozen panel authors per stratum; cyclic source assignment; no audit selection.',
        'private_text_keys':[{k:v for k,v in t.items() if k!='text'} for t in texts]}
    manifest_path=root/'calibration_manifest.json'
    if manifest_path.exists() and read(manifest_path)!=manifest:
        raise RuntimeError('Calibration inputs/settings changed; use a new versioned run')
    atomic(manifest_path,manifest)
    scores=collections.defaultdict(lambda:collections.defaultdict(dict))
    completed=0
    for repeat in range(repeats):
        for text in texts:
            for i in range(0,len(features),module_size):
                output=step(root,runner,'dual_score_'+str(repeat),
                    {'text':text['text'],'features':features[i:i+module_size],'independent_repeat':repeat},SCORE)
                for score in output['scores']:
                    scores[score['feature_id']][text['id']][repeat]=tuple(sorted(score['values'])) if score['status']=='scored' else None
                completed+=1
                atomic(root/'calibration_progress.json',{'completed_modules':completed,
                    'total_modules':repeats*60*((len(features)+module_size-1)//module_size),'status':'scoring'})
    reliability,retained=[],[]
    for feature in features:
        items=[[scores[feature['id']][t['id']][repeat] for repeat in range(repeats)] for t in texts]
        statistic=nominal_alpha(items)
        passed=statistic['alpha'] is not None and statistic['alpha']>=threshold and statistic['pairable_items']>=30
        reliability.append({'feature_id':feature['id'],**statistic,'retained':passed,
                            'missing_ratings':sum(v is None for item in items for v in item)})
        if passed:
            retained.append(feature)
    atomic(root/'repeat_reliability.json',{'method':'Krippendorff nominal alpha; multiselect exact-set categories',
        'minimum_pairable_texts':30,'threshold':threshold,'statistics':reliability})
    result={'status':'model_repeat_calibrated','validation_status':'Sol_repeatability_only_no_human_validation',
        'human_validated':False,'features':retained,'text_count':60,'repeats':repeats,'reliability':reliability,
        'criterion':{'nominal_alpha_minimum':threshold,'minimum_pairable_texts':30,'minimum_ratings_per_pairable_text':2},
        'limitations':['Same-model repeats measure stability, not validity or human agreement.',
          'Formatting-only features screened; no formatting perturbation study performed.',
          'Retention requires at least 30 pairable texts; this additional missingness rule is a study-specific deviation.',
          'Nominal alpha treats ordinal answers and multiselect combinations as unordered categories.']}
    atomic(root/'calibrated_codebook.json',result)
    render_codebook(root,result,'calibrated_codebook.md')
    atomic(root/'calibration_progress.json',{'completed_modules':completed,'status':'complete'})
    return result
