"""Author-balanced 90-group discovery; immutable selection and validated cache reuse."""
from __future__ import annotations
import argparse,collections,csv,hashlib,io,json,sys
from pathlib import Path
import paper_rubric_run as r
import paper_rubric_prompts as p
import worker_runtime as rt
OLD=r.RUN
RUN=OLD.parent/'rubric_author90_v1'
LANGUAGES=('English','French','Chinese')
STUDY_VERSION='slopshape_author90_20261016_v1'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def first_per_author(groups,private):
 selected=[];seen=set()
 for g in groups:
  meta=private[next(iter(g['members'].values()))];author=(meta['language'],meta['author'])
  if author not in seen:selected.append(g);seen.add(author)
 return selected

def interleave(groups,private):
 queues={l:[g for g in groups if private[next(iter(g['members'].values()))]['language']==l] for l in LANGUAGES}
 return [queues[l][i] for i in range(max(map(len,queues.values()))) for l in LANGUAGES if i<len(queues[l])]

def taskkey(stage,payload,prompt):return r.digest([r.VERSION,r.MODEL,stage,payload,prompt,rt.schema_for(stage)])

def prepare():
 if not (OLD/'pause.request').exists():raise RuntimeError('Original 360-group run must remain paused')
 source_manifest=r.read(OLD/'input_manifest.json');original=r.read(OLD/'input_documents.json')
 keys=r.read(OLD/'private_source_keys.json');private={x['id']:x for x in keys};byid={d['id']:d for d in original}
 selected=first_per_author(source_manifest['groups'],private)
 groups=interleave(selected,private);ids=[tid for g in groups for tid in g['members'].values()]
 docs=[byid[tid] for tid in ids];selected_ids=set(ids)
 humans=[private[tid] for tid in ids if private[tid]['source']=='human']
 counts=collections.Counter(x['language'] for x in humans)
 if len(groups)!=90 or len(docs)!=269 or any(counts[l]!=30 for l in LANGUAGES):raise RuntimeError('Author-panel invariants changed')
 if any(source_manifest['document_hashes'][d['id']]!=r.digest(d['text']) for d in original):raise RuntimeError('Upstream text hashes changed')
 schema_docs=[byid[tid] for tid in source_manifest['schema_sample_ids']]
 schema=r.read(OLD/'discovered_schema.json');proposals=r.read(OLD/'schema_proposals.json')
 schema_payload={'texts':[{'id':'T'+str(i+1).zfill(2),'text':d['text']} for i,d in enumerate(schema_docs)]}
 jobs=[('paper_schema_'+str(i),schema_payload,p.SCHEMA,None) for i in range(3)]
 jobs.append(('paper_reconcile',{'proposals':proposals},p.RECONCILE,None))
 jobs += [('paper_template',{'text':d['text'],'schema':schema['dimensions']},p.TEMPLATE,d['id']) for d in docs]
 reusable=[];pending=[]
 for stage,payload,prompt,tid in jobs:
  key=taskkey(stage,payload,prompt);path=OLD/'steps'/(key+'.json')
  if path.exists():
   record=r.read(path)
   if record['key']!=key:raise RuntimeError('Invalid checkpoint key')
   p.validate(stage,record['output'],payload)
   reusable.append({'key':key,'stage':stage,'document_id':tid,'source':str(path.relative_to(r.ROOT)),'sha256':sha(path)})
  else:pending.append({'key':key,'stage':stage,'document_id':tid})
 completed_ids={x['document_id'] for x in reusable if x['document_id']}
 if len(completed_ids)!=61 or len(reusable)!=65 or len(pending)!=208:raise RuntimeError('Expected 61 templates + four schema steps reused, 208 remaining; review changed inputs')
 selected_work={x['work_id'] for x in humans}
 missing=[x for x in source_manifest['missing'] if x['work_id'] in selected_work]
 source_hashes={name:sha(OLD/name) for name in ('input_manifest.json','input_documents.json','private_source_keys.json','prompt_manifest.json','discovered_schema.json','schema_proposals.json')}
 manifest={**source_manifest,'study_version':STUDY_VERSION,'inference_cache_version':r.VERSION,'groups':groups,
  'document_hashes':{d['id']:r.digest(d['text']) for d in docs},'group_count':90,'document_count':269,'human_count':90,
  'mirror_counts':dict(collections.Counter(x['source'] for x in [private[tid] for tid in ids] if x['source']!='human')),
  'missing':missing,'languages':dict(counts),'schema_input_documents':'schema_input_documents.json',
  'selection_rule':'First group for each (language, author) in the original frozen 360-group order; completion, quality and rubric outcomes are not selection criteria.',
  'execution_order':'Round robin English/French/Chinese groups; within each language retain selected original order; keep blind source labels.',
  'source_manifest_hashes':source_hashes,'upstream_run':str(OLD.relative_to(r.ROOT)),
  'reused_templates_at_freeze':61,'remaining_templates_at_freeze':208,
  'schema_additional_document_ids':[d['id'] for d in schema_docs if d['id'] not in selected_ids],
  'confirmatory_exclusion':'Retain all 360 original human sources and near-duplicates as discovery-exposed; no unseen-author validation.',
  'selection_bias':source_manifest['selection_bias']+' Reduced panel gives equal author representation, not population representativeness.'}
 RUN.mkdir(parents=True,exist_ok=True)
 for name,value in [('input_manifest.json',manifest),('input_documents.json',docs),('private_source_keys.json',[private[tid] for tid in ids]),('schema_input_documents.json',schema_docs),('prompt_manifest.json',r.read(OLD/'prompt_manifest.json'))]:r.freeze(RUN/name,value)
 for item in reusable:
  target=RUN/'steps'/(item['key']+'.json');source=r.ROOT/item['source']
  if target.exists():
   if sha(target)!=item['sha256']:raise RuntimeError('Reused checkpoint altered: '+str(target))
  else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(source.read_bytes())
  task=RUN/'tasks'/(item['key']+'.json')
  if not task.exists():r.atomic(task,{'id':item['key'],'stage':item['stage'],'state':'done','attempts':0,'completed':r.read(source)['completed'],'reused_from':item['source'],'created':rt.now()})
 completed_old=[]
 for d in original:
  key=taskkey('paper_template',{'text':d['text'],'schema':schema['dimensions']},p.TEMPLATE)
  path=OLD/'steps'/(key+'.json')
  if path.exists():
   p.validate('paper_template',r.read(path)['output'],{'text':d['text'],'schema':schema['dimensions']})
   completed_old.append(d['id'])
 ledger={'study_version':STUDY_VERSION,'selection_precedes_reuse_check':True,'reused_steps':reusable,'pending_at_freeze':pending,
  'preserved_completed_templates_outside_panel':[tid for tid in completed_old if tid not in selected_ids],
  'raw_worker_provenance':'Original raw worker events, evidence corrections and attempts remain in upstream run; copied step bytes retain original hashes.',
  'reuse_summary':{'templates':61,'schema_proposals':3,'schema_consolidation':1,'remaining_template_documents':208}}
 r.freeze(RUN/'reuse_ledger.json',ledger)
 selected_groups={g['id'] for g in groups};schedule={g['id']:i+1 for i,g in enumerate(groups)}
 audit=[]
 rows_by_work={row['work_id']:row for row in r.generation.selected_rows()}
 for index,g in enumerate(source_manifest['groups'],1):
  meta=private[next(iter(g['members'].values()))];row=rows_by_work[meta['work_id']]
  audit.append({'original_order':index,'group_id':g['id'],'work_id':meta['work_id'],'language':meta['language'],'author':meta['author'],'cohort':meta['cohort'],
   'title':row.get('title',''),'selected':g['id'] in selected_groups,'execution_group_order':schedule.get(g['id']),
   'reason':'first frozen group for author' if g['id'] in selected_groups else 'later group for same author; preserved outside panel',
   'documents':list(g['members'].values()),'already_completed_at_selection':[tid for tid in g['members'].values() if tid in completed_old]})
 r.freeze(RUN/'selection_audit.json',audit)
 stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=list(audit[0]));writer.writeheader()
 writer.writerows([{**x,'documents':'|'.join(x['documents']),'already_completed_at_selection':'|'.join(x['already_completed_at_selection'])} for x in audit])
 csv_path=RUN/'selection_audit.csv';csv_text=stream.getvalue()
 if csv_path.exists():
  if csv_path.read_bytes()!=csv_text.encode('utf-8-sig'):raise RuntimeError('Selection CSV changed')
 else:csv_path.write_bytes(csv_text.encode('utf-8-sig'))
 config=r.read(OLD/'embedding_dedup'/'embedding_config.json')
 embedding_config_path=RUN/'embedding_dedup'/'embedding_config.json'
 if embedding_config_path.exists():
  active_config=r.read(embedding_config_path)
  for field in ('model_id','revision','dtype','runtime_root'):
   if active_config.get(field)!=config.get(field):raise RuntimeError('Embedding scientific identity/cache changed: '+field)
  if active_config.get('device','cpu') not in ('cpu','cuda:0'):raise RuntimeError('Unexpected embedding device')
 else:r.freeze(embedding_config_path,config)
 return manifest,docs

def configure():
 r.RUN=RUN;r.ENTRYPOINT=Path(__file__).resolve();r.prepare=prepare

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('command',choices=('prepare','run','watchdog','launch','status'));parser.add_argument('--workers',type=int,default=8);args=parser.parse_args()
 if not 1<=args.workers<=8:raise SystemExit('Workers must be 1..8')
 configure()
 if args.command=='prepare':
  manifest,_=prepare();print(json.dumps({k:manifest[k] for k in ('group_count','document_count','languages','mirror_counts','missing','schema_additional_document_ids','reused_templates_at_freeze','remaining_templates_at_freeze')},ensure_ascii=False,indent=2))
 elif args.command=='status':print(json.dumps(r.read(RUN/'live_status.json')))
 else:sys.exit(getattr(r,args.command)(args.workers))
