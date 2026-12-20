"""Outcome-blind author subset of the frozen 180-text calibration panel."""
import collections,itertools,json
from pathlib import Path
import paper_rubric_run as core

SEED='calibration_author30_balanced_20261028_v1'
# Text-level narrative screen: source prose/metadata, never judge outcomes.
# Chinese excludes essay authors and the poetry/topographic notebook selections.
STORY_IDS={
 'English':{'C056','C067','C097','C116','C121','C169'},
 'French':{'C015','C027','C033','C057','C075','C136','C160','C166','C171'},
 'Chinese':{'C018','C042','C072','C107','C126'},
}
def rank(value):return core.digest([SEED,value])

def select(parent):
 keys=core.read(parent/'private_source_keys.json');docs=core.read(parent/'input_documents.json')
 pairs=collections.defaultdict(list)
 for x in keys:pairs[x['group']].append(x)
 candidates=[]
 for group,members in pairs.items():
  assert len(members)==2
  h=next(x for x in members if x['source']=='human');m=next(x for x in members if x['source']!='human')
  kind='blog' if h['cohort']=='blog_extension' else 'story' if h['id'] in STORY_IDS[h['language']] else 'excluded_nonstory_or_ambiguous'
  candidates.append({'group':group,'author':h['author'],'language':h['language'],'human_id':h['id'],'mirror_id':m['id'],'provider':m['source'],'type':kind,'rank':rank([h['language'],h['author']])})
 selected=[]
 for language in ('English','French','Chinese'):
  pools={kind:sorted([x for x in candidates if x['language']==language and x['type']==kind],key=lambda x:x['rank']) for kind in ('blog','story')}
  choice=None
  for story in itertools.combinations(pools['story'],5):
   ns=sum(x['provider']=='groq' for x in story)
   for blog in itertools.combinations(pools['blog'],5):
    nb=sum(x['provider']=='groq' for x in blog)
    if ns+nb==5 and ns in (2,3):choice=list(story+blog);break
   if choice:break
  if choice is None:raise RuntimeError('Cannot satisfy 5 blog + 5 story and balanced mirror quotas: '+language)
  selected+=choice
 # Language round robin, with blog/story alternation. All repeats per text.
 queues={l:[] for l in ('English','French','Chinese')}
 for l in queues:
  b=sorted([x for x in selected if x['language']==l and x['type']=='blog'],key=lambda x:x['rank'])
  s=sorted([x for x in selected if x['language']==l and x['type']=='story'],key=lambda x:x['rank'])
  queues[l]=[x for pair in zip(b,s) for x in pair]
 ordered=[queues[l][i] for i in range(10) for l in queues]
 chosen={x['group'] for x in ordered};byid={d['id']:d for d in docs}
 ids=[tid for x in ordered for tid in sorted([x['human_id'],x['mirror_id']])]
 for x in candidates:x['selected']=x['group'] in chosen
 audit={'seed':SEED,'rule':'First feasible seeded lexicographic subset: 5 bloggers + 5 screened narrative authors per language; 5 mirrors/provider/language and 2/3 split per type. Existing paired texts unchanged. No completion status or scoring outcomes used.','narrative_screen':'Metadata plus source-prose inspection; stories include literary sketches, supernatural tales and autobiographical narrative. Not a claim that all are novels or strictly fictional. Chinese historical essays, poetry notes and topographic prose excluded.','story_candidate_ids':{l:sorted(v) for l,v in STORY_IDS.items()},'candidates':candidates,'selected_groups':ordered}
 return [byid[i] for i in ids],[x for x in keys if x['group'] in chosen],[{'original_group':x['group'],'members':sorted([x['human_id'],x['mirror_id']])} for x in ordered],audit

def migrate(parent,run,ledger):
 """Reuse only identical payload/prompt/model/schema/repeat scores, with provenance."""
 import rubric_calibration as old
 oldmanifest,olddocs=old.prepare();book=core.read(parent/'rubric.json')
 oldjobs,oldledger=old.make_jobs(olddocs,book)
 source={(j['text_id'],j['repeat'],j['dimension']):(j,job) for j,job in zip(oldledger,oldjobs)}
 import rubric_calibration_balanced as new
 _,docs=new.prepare();newjobs,check=new.make_jobs(docs,book)
 assert ledger==check
 reused=[]
 for j,job in zip(ledger,newjobs):
  previous,oldjob=source[j['text_id'],j['repeat'],j['dimension']]
  assert job==oldjob
  path=parent/'steps'/(previous['key']+'.json')
  if not path.exists():continue
  saved=core.read(path);assert saved['key']==previous['key']
  new.validation(job[0],saved['output'],job[1])
  provenance={'parent_step':str(path.relative_to(core.ROOT)),'parent_sha256':old.sha(path),'parent_key':previous['key'],'identical_stage_payload_prompt_schema_model':True}
  core.freeze(run/'steps'/(j['key']+'.json'),{**saved,'key':j['key'],'reused_from':provenance})
  core.freeze(run/'tasks'/(j['key']+'.json'),{'id':j['key'],'stage':saved['stage'],'state':'done','attempts':saved['attempt'],'completed':saved['completed'],'reused_from':provenance})
  reused.append({'new_key':j['key'],**provenance})
 core.freeze(run/'reuse_ledger.json',{'reused_calls':len(reused),'records':reused,'old_run_preserved':True})
 return len(reused)
