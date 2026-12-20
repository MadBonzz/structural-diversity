"""Read-only reconstruction of completed discovery; writes only an audit report.

No inference, network calls, corpus changes or checkpoint repairs.
"""
import collections, hashlib, json
from pathlib import Path
import paper_rubric_run as r
import paper_rubric_prompts as p
import paper_rubric_author90 as panel
import paper_rubric_union as union
import worker_runtime as rt
from rubric_evidence_normalization import normalize

ROOT = r.ROOT
RUN = panel.RUN
OLD = panel.OLD
OUT = RUN / 'methodology_audit'
OUT.mkdir(exist_ok=True)
read = r.read
failures = []
checks = collections.Counter()
jobs = []

def check(condition, label, detail=None):
    checks[label] += 1
    if not condition:
        failures.append({'check': label, 'detail': detail})

def job(stage, payload, prompt):
    key = panel.taskkey(stage, payload, prompt)
    path = RUN / 'steps' / (key + '.json')
    rec = read(path)
    check(rec['key'] == key, 'step_key', key)
    try:
        p.validate(stage, rec['output'], payload)
        check(True, 'semantic_validation')
    except Exception as exc:
        check(False, 'semantic_validation', {'key': key, 'error': str(exc)})
    jobs.append((stage, payload, prompt, rec))
    return rec['output']

manifest = read(RUN/'input_manifest.json')
docs = read(RUN/'input_documents.json')
private = {x['id']: x for x in read(RUN/'private_source_keys.json')}
old_manifest = read(OLD/'input_manifest.json')
old_private = {x['id']: x for x in read(OLD/'private_source_keys.json')}
for d in docs:
    check(r.digest(d['text']) == manifest['document_hashes'][d['id']], 'document_hash', d['id'])
check(panel.interleave(panel.first_per_author(old_manifest['groups'], old_private), old_private) == manifest['groups'], 'selection_reconstruction')
humans = [x for x in private.values() if x['source'] == 'human']
check(len({(x['language'], x['author']) for x in humans}) == 90, 'unique_authors')
for name, sha in manifest['source_manifest_hashes'].items():
    check(panel.sha(OLD/name) == sha, 'upstream_hash', name)
for item in read(RUN/'reuse_ledger.json')['reused_steps']:
    check(panel.sha(RUN/'steps'/(item['key']+'.json')) == item['sha256'], 'reused_step_hash', item['key'])
schema_docs = read(RUN/'schema_input_documents.json')
schema_by_id = {d['id']: d for d in schema_docs}
schema_payload = {'texts': [{'id': 'T'+str(i+1).zfill(2), 'text': schema_by_id[tid]['text']} for i, tid in enumerate(manifest['schema_sample_ids'])]}
check(all(old_private[tid]['source']=='human' for tid in manifest['schema_sample_ids']), 'schema_human_only')
proposals = [job('paper_schema_'+str(i), schema_payload, p.SCHEMA) for i in range(3)]
schema = job('paper_reconcile', {'proposals': proposals}, p.RECONCILE)
check(schema == read(RUN/'discovered_schema.json'), 'schema_export')
dims = schema['dimensions']
templates = {d['id']: job('paper_template', {'text': d['text'], 'schema': dims}, p.TEMPLATE) for d in docs}
check(templates == read(RUN/'templates.json'), 'templates_export')
observations = []
uncovered = []
for group in manifest['groups']:
    payload = {'templates': {k: templates[tid] for k,tid in group['members'].items()}, 'schema': dims}
    comparison = job('paper_compare', payload, p.COMPARE)
    observations.append({'id':group['id'], **comparison})
    present = {x['dimension'] for x in comparison['differences']+comparison['commonalities']}
    missing = sorted({d['id'] for d in dims}-present)
    if missing: uncovered.append({'group':group['id'], 'dimensions':missing})
check(observations == read(RUN/'observations.json'), 'observations_export')
keys, feature_proposals = [], []
for repeat in range(3):
    for dim in dims:
        notes = [{'id':o['id'], 'differences':[x for x in o['differences'] if x['dimension']==dim['id']], 'commonalities':[x for x in o['commonalities'] if x['dimension']==dim['id']]} for o in observations]
        keys.append((repeat,dim['id']))
        feature_proposals.append(job('paper_features_'+str(repeat), {'dimension':dim, 'observations':notes}, p.FEATURES))
combined = union.combine(keys, feature_proposals)
check({**combined,'runs':feature_proposals} == read(RUN/'candidate_union.json'), 'union_reconstruction')
candidates = combined['features']
votes = collections.defaultdict(list)
for vote in range(2):
    for i in range(0,len(candidates),20):
        review = job('paper_quality_'+str(vote), {'features':candidates[i:i+20]}, p.QUALITY)
        for x in review['reviews']: votes[x['feature_id']].append(x)
screened = [f for f in candidates if all(v['decision']=='retain' for v in votes[f['id']])]
saved_screen = read(RUN/'answerability_screen.json')
check(dict(votes)==saved_screen['votes'] and screened==saved_screen['retained_features'], 'screen_reconstruction')
dedup = read(RUN/'deduplicated_candidates.json')
check(dedup==read(RUN/'embedding_dedup'/'embedding_dedup.json'), 'dedup_export')
check(r.digest(screened)==dedup['audit']['input_hash'], 'dedup_input_hash')
cluster_ids = [i for c in dedup['clusters'] for i in c['member_ids']]
check(sorted(cluster_ids)==sorted(f['id'] for f in screened), 'cluster_partition')
check([f for f in screened if f['id'] in {c['representative_id'] for c in dedup['clusters']}] == dedup['features'], 'representatives_export')
for cp in dedup['audit']['checkpoints']:
    rec = read(Path(cp['checkpoint']))
    check(r.digest(rec['vector'])==cp['vector_hash']==rec['vector_hash'], 'vector_hash', cp['feature_id'])
    check(rec['metadata']['spec']==dedup['audit']['spec'], 'vector_spec', cp['feature_id'])
features = dedup['features']
style = []
for vote in range(3):
    for i in range(0,len(features),20):
        style.append(job('paper_style_'+str(vote), {'features':features[i:i+20]}, p.STYLE))
check(style==read(RUN/'style_boundary.json')['reviews'], 'style_export')
book = read(RUN/'candidate_codebook.json')
check(r.codebook(dims,features,style)==book['features'], 'codebook_reconstruction')
check(len(jobs)==564, 'expected_job_count', len(jobs))
check({rec['key'] for _,_,_,rec in jobs}=={x.stem for x in (RUN/'steps').glob('*.json')}, 'no_extra_steps')
for stage,payload,prompt,rec in jobs:
    task=read(RUN/'tasks'/(rec['key']+'.json'))
    check(task['state']=='done', 'task_done',rec['key'])

# Verify raw model events and original prompts, including reused and repaired results.
worker_index = collections.defaultdict(list)
for folder in (OLD,RUN):
    for path in (folder/'workers'/'jobs').glob('*/result.json'):
        raw=read(path)
        full=(path.parent/'prompt.txt').read_text(encoding='utf-8')
        try: payload=json.loads(full.split('\nDATA:\n',1)[1])
        except (ValueError,IndexError): continue
        worker_index[(raw['stage'],r.digest(payload))].append((path,raw,full))
matched_paths=set(); raw_issues=[]; repairs=[]; normalization_count=0
for stage,payload,prompt,rec in jobs:
    matches=[]
    if rec.get('evidence_only_repair'):
        info=rec['evidence_only_repair']; original=read(RUN/info['source_result'])
        original_output,_=normalize('paper_template',original['output'],payload)
        import rubric_evidence_repair as repair
        slots=repair.slots_for(original_output,payload)
        rep=read(RUN/'workers'/'jobs'/info['repair_worker_key']/'result.json')
        reconstructed,changes=repair.apply_repairs(original_output,payload,slots,rep['output'])
        check(reconstructed==rec['output'] and changes==info['changes'], 'evidence_repair_reconstruction',rec['key'])
        repairs.append({'key':rec['key'],'slots':len(slots)})
        matched_paths.add(RUN/'workers'/'jobs'/info['repair_worker_key']/'result.json')
    for path,raw,full in worker_index[(stage,r.digest(payload))]:
        if not full.startswith(prompt): continue
        normal,changes=normalize(rt.family(stage),raw['output'],payload)
        if normal==rec['output'] or (rec.get('evidence_only_repair') and path==RUN/rec['evidence_only_repair']['source_result']): matches.append(path)
    check(bool(matches), 'raw_output_link',rec['key'])
    matched_paths.update(matches)
    normalization_count+=len(rec.get('evidence_normalization',{}).get('corrections',[]))
for path in sorted(matched_paths):
    raw=read(path); full=(path.parent/'prompt.txt').read_text(encoding='utf-8'); request=read(path.parent/'request.json')
    check(rt.digest(full)==raw['prompt_sha256']==request['prompt_sha256'], 'raw_prompt_hash',str(path))
    check(request['fresh_session'] and request['parent_history_included'] is False and raw['model_requested']=='gpt-6.1-sol', 'worker_requested_isolation',str(path))
    events=(path.parent/raw['attempt_directory']/'events.jsonl').read_text(encoding='utf-8')
    try:
        reply,usage=rt.parse_events(events)
        check(json.loads(reply)==raw['output'], 'raw_event_result',str(path))
    except Exception as exc: raw_issues.append({'path':str(path),'error':str(exc)})
check(not raw_issues, 'raw_events_no_tool_or_failure',raw_issues)

by_id={f['id']:f for f in screened}
cross_dim=[c for c in dedup['clusters'] if len({by_id[i]['dimension'] for i in c['member_ids']})>1]
mixed_style=[c for c in cross_dim if len({by_id[i]['dimension'] in {d['id'] for d in dims if d['style']} for i in c['member_ids']})>1]
empty_citations=[]
obs={o['id']:o for o in observations}
for f in candidates:
    for oid in f['observation_ids']:
        if not any(x['dimension']==f['dimension'] for x in obs[oid]['differences']+obs[oid]['commonalities']): empty_citations.append({'feature':f['id'],'observation':oid})
style_counts=collections.Counter(tuple(sorted(f['style_votes'])) for f in book['features'])
human_lang_cohort=collections.Counter((x['language'],x['cohort']) for x in humans)
equivalence=read(RUN/'embedding_dedup'/'two_pass_equivalence.json')
report={
 'created':rt.now(),'scope':'Reconstruct all completed discovery steps and audit raw logs; no new inference',
 'checks':dict(checks),'failures':failures,'jobs':len(jobs),'verified_raw_results':len(matched_paths),
 'counts':book['counts'],'human_language_cohort':{'/'.join(k):v for k,v in sorted(human_lang_cohort.items())},
 'schema_strata':dict(collections.Counter(old_private[x]['language']+'/'+old_private[x]['cohort'] for x in manifest['schema_sample_ids'])),
 'schema_unique_authors':len({(old_private[x]['language'],old_private[x]['author']) for x in manifest['schema_sample_ids']}),
 'uncovered_comparison_dimensions':uncovered,'citations_to_empty_dimension_notes':empty_citations,
 'evidence_only_repairs':repairs,'mechanical_quote_normalizations':normalization_count,
 'quality_agreement':sum(v[0]['decision']==v[1]['decision'] for v in votes.values())/len(votes),
 'style_unanimous':sum(len(set(f['style_votes']))==1 for f in book['features']),
 'style_three_way_ties':[f['id'] for f in book['features'] if f['style_vote_tie']],
 'style_patterns':{'/'.join(k):v for k,v in style_counts.items()},
 'explicit_style_features':sum(f['explicit_style_dimension'] for f in book['features']),
 'high_style_outside_style_dimension':[f['id'] for f in book['features'] if f['majority_high_style'] and not f['explicit_style_dimension']],
 'average_linkage_count':len(dedup['average_linkage_clusters']),
 'cross_dimension_clusters':cross_dim,'mixed_style_dimension_clusters':mixed_style,
 'two_pass_equivalence':equivalence,
 'artifact_sha256':{f:panel.sha(RUN/f) for f in ['input_manifest.json','prompt_manifest.json','candidate_union.json','answerability_screen.json','deduplicated_candidates.json','style_boundary.json','candidate_codebook.json']},
 'code_sha256':{f.name:panel.sha(f) for f in (ROOT/'scripts').glob('*.py') if f.name.startswith(('paper_rubric','worker_runtime','rubric_embedding','rubric_evidence'))}}
(OUT/'checks.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['checks','two_pass_equivalence','artifact_sha256','code_sha256','cross_dimension_clusters','mixed_style_dimension_clusters','evidence_only_repairs']},ensure_ascii=False,indent=2))
print('Evidence-only repairs:',len(repairs),'Cross-dimension clusters:',len(cross_dim),'Mixed style clusters:',len(mixed_style))
