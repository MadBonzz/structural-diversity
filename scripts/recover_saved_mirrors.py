"""Offline repair of saved complete mirror responses, with immutable raw provenance."""
import json,collections,hashlib
from pathlib import Path
import exploration_360 as e
import api_mirror_runtime as api
from worker_runtime import atomic,digest,now,WorkerDataError
def recover():
 e.configure();rows=e.selected_rows();results=[];extra=[]
 for r in rows:
  folder=e.RUN/'works'/r['work_id'];bf=folder/'brief.json'
  if not bf.exists():continue
  b=e.read(bf)
  if not b.get('commission'):continue
  for provider in ('groq','cohere'):
   gf=folder/(provider+'_generated.json')
   if gf.exists() and e.read(gf)['api_record']['output'].get('completion_status')=='complete':continue
   full=e.d.p.MIRROR+'\nDATA:\n'+json.dumps({'commission':b['commission']},ensure_ascii=False)
   _,payload=api.wire_request(provider,full,4096 if provider=='cohere' else 32768)
   key=digest(json.dumps([api.VERSION,provider,api.MODELS[provider],payload],ensure_ascii=False,sort_keys=True))
   found=False
   for base in [e.OLD,e.RUN]:
    for response in sorted((base/'api_jobs'/key).glob('attempts/*/response_*.json')):
     raw=e.read(response)
     try:out,usage,returned=api.parse_response(provider,raw)
     except WorkerDataError as exc:
      if str(exc)=='$: exact object fields required':
       text=''.join(x.get('text','') for x in raw.get('message',{}).get('content',[]) if x.get('type')=='text')
       extra.append({'work_id':r['work_id'],'provider':provider,'response':str(response.relative_to(e.ROOT)),'text':text})
      continue
     if out['completion_status']!='complete':continue
     record={'provider':provider,'model_requested':api.MODELS[provider],'model_returned':returned,'request_hash':key,
      'output':out,'usage':usage,'rate_headers':{},'completed':now(),'recovered_from_saved_response':str(response.relative_to(e.ROOT)),
      'raw_sha256':hashlib.sha256(response.read_bytes()).hexdigest(),'parser_revision':'explicit_text_field_quote_repair_v3','new_generation':False}
     atomic(e.RUN/'api_jobs'/key/'result.json',record)
     atomic(gf,{'fingerprint':e.v.fingerprint(r),'api_record':record})
     results.append({'work_id':r['work_id'],'provider':provider,'raw_response':record['recovered_from_saved_response']});found=True;break
    if found:break
 atomic(e.RUN/'diagnostics/offline_recovered_outputs.json',{'at':now(),'new_model_calls':0,'recovered':results,'extra_field_cases':extra})
 print(json.dumps({'recovered':dict(collections.Counter(r['provider'] for r in results)),'remaining_extra_field_cases':[{'work_id':x['work_id'],'provider':x['provider'],'text_preview':x['text'][:250]} for x in extra]}))
 return results
if __name__=='__main__':recover()
