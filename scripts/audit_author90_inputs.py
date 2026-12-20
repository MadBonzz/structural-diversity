"""Audit frozen source/brief/mirror linkage and stored writer requests, without APIs."""
import collections,json,hashlib,re
from pathlib import Path
import paper_rubric_run as r
import exploration_360 as generation
import expanded_pipeline as expanded
ROOT=r.ROOT; RUN=ROOT/'analysis_exploration_360/rubric_author90_v1'; OUT=RUN/'methodology_audit'
read=r.read
private=read(RUN/'private_source_keys.json'); docs={d['id']:d['text'] for d in read(RUN/'input_documents.json')}
rows={x['work_id']:x for x in generation.selected_rows()}
errors=[]; stats=[]; wanted=set(); mirror_records=[]
for meta in private:
 wid=meta['work_id']; row=rows[wid]; folder=generation.RUN/'works'/wid; b=read(folder/'brief.json')
 if b['fingerprint']!=generation.v.fingerprint(row) or b['audit']['verdict']!='pass':errors.append([wid,'brief fingerprint/audit'])
 if meta['source']=='human':
  if docs[meta['id']]!=row['text']:errors.append([wid,'human body differs'])
  strings=[b['commission']['brief']]+b['commission']['content_requirements']
  stats.append({'id':meta['id'],'language':row['language'],'work_id':wid,'requirements':len(strings)-1,
   'commission_prose_whitespace_tokens':len(' '.join(strings).split()),'commission_prose_characters':len(' '.join(strings)),
   'source_length':row['length_count'],'length_unit':row['length_unit']})
 else:
  a=read(folder/(meta['source']+'_generated.json'))
  if a['fingerprint']!=generation.v.fingerprint(row):errors.append([wid,'mirror fingerprint'])
  api=a['api_record']; wanted.add(api['request_hash']);mirror_records.append((meta,api,b['commission']))
  if api['output']['text']!=docs[meta['id']] or api['output']['completion_status']!='complete':errors.append([wid,'mirror body/status'])
request_index=collections.defaultdict(list)
for folder in [ROOT/'analysis_exploration_360',ROOT/'analysis_v2_run',ROOT/'analysis_run']:
 for path in folder.rglob('request.json'):
  # API job keys are directory names. Do not inspect unrelated credentials/config.
  if path.parent.name in wanted:request_index[path.parent.name].append(path)
matched=0;missing=[];models=collections.Counter();parameter_profiles=collections.Counter();recoveries=[]
for meta,api,commission in mirror_records:
 matches=request_index[api['request_hash']]
 if not matches:missing.append({'id':meta['id'],'request_hash':api['request_hash']});continue
 req=read(matches[0]);payload=req['payload'];messages=payload['messages']
 expected=expanded.MIRROR+'\nDATA:\n'+json.dumps({'commission':commission},ensure_ascii=False)
 if messages!=[{'role':'user','content':expected}]:errors.append([meta['id'],'writer received unexpected prompt/history'])
 if not req['fresh_stateless_request'] or req['conversation_history_included'] or req['tools_enabled']:errors.append([meta['id'],'writer isolation flags'])
 models[(meta['source'],api['model_requested'],api['model_returned'])]+=1
 parameter_profiles[json.dumps({k:payload[k] for k in ['model','temperature','max_tokens','max_completion_tokens','reasoning_effort'] if k in payload},sort_keys=True)]+=1
 if meta.get('recovery'):recoveries.append({'id':meta['id'],'language':meta['language'],'source':meta['source'],'work_id':meta['work_id'],'recovery':meta['recovery']})
 matched+=1
schema=read(RUN/'input_manifest.json')
oldkeys={x['id']:x for x in read(ROOT/'analysis_exploration_360/rubric_paper_v1/private_source_keys.json')}
schema_selected=r.schema_sample(list(rows.values()))
schema_sampling_matches={x['work_id'] for x in schema_selected}=={oldkeys[i]['work_id'] for i in schema['schema_sample_ids']}
result={'errors':errors,'human_records_checked':len(stats),'mirror_records_checked':len(mirror_records),
 'matched_writer_requests':matched,'missing_writer_requests':missing,'schema_sampling_reconstruction_matches':schema_sampling_matches,
 'models':{'/'.join(k):v for k,v in models.items()},'decoding_profiles':dict(parameter_profiles),'recovery_mirrors':recoveries,
 'brief_statistics':stats,'scope_limit':'No re-crawl, full semantic review of all texts, independent multilingual annotation, or new mirror generation was performed.'}
(OUT/'inputs.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in ['brief_statistics','recovery_mirrors']},ensure_ascii=False,indent=2))
