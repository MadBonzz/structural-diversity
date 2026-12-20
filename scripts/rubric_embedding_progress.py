"""Embedding progress integrated with the coordinator heartbeat."""
import json,time
from pathlib import Path

def read_optional(path):
 try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
 except (OSError,ValueError):return {}

def status(root,coordinator_state):
 root=Path(root);progress=read_optional(root/'embedding_progress.json')
 if not progress:return {}
 runtime=read_optional(root/'embedding_runtime.json');config=read_optional(root/'embedding_config.json')
 result={**progress,'device':config.get('device','cpu'),'runtime':runtime}
 result['remaining']=max(0,result.get('total',0)-result.get('completed',0))
 result['percent']=round(100*result.get('completed',0)/result['total'],1) if result.get('total') else 0
 result['last_progress_age_seconds']=round(time.time()-result.get('updated_unix',time.time()),1)
 if coordinator_state.startswith('stopped') and result.get('phase') not in ('complete','failed','paused'):
  result['phase']='stopped';result['stop_reason']='Coordinator is '+coordinator_state
 return result

def lines(info):
 if not info:return []
 runtime=info.get('runtime',{});gpu=runtime.get('gpu',{})
 out=['','Embedding progress: **'+str(info.get('completed',0))+'/'+str(info.get('total','?'))+' ('+str(info['percent'])+'%)**; remaining: '+str(info['remaining'])+'.',
      'Embedding state: '+info.get('phase','unknown')+'; device: '+info['device']+'; worker PID: '+str(runtime.get('pid','not available'))+'.']
 if info.get('segment'):out.append('GPU segment '+str(info['segment'])+'/2: '+str(info.get('segment_completed',0))+'/'+str(info.get('segment_total',0))+' inputs processed. Segment 1 checkpoints intermediate hidden states; segment 2 produces final embeddings.')
 if info.get('current_id'):out.append('Current feature: '+info['current_id']+'. Last completed-vector update: '+str(info['last_progress_age_seconds'])+' seconds ago.')
 if info.get('last_inference_seconds') is not None:out.append('Last embedding: '+str(round(info['last_inference_seconds'],1))+' seconds. Estimated remaining embedding time: '+str(round(info.get('eta_seconds',0)/60,1))+' minutes ('+info.get('eta_scope','excludes clustering/style audit')+').')
 if gpu:out.append('GPU sample: '+str(gpu.get('utilization_percent','?'))+'% utilization; '+str(gpu.get('memory_used_mib','?'))+'/'+str(gpu.get('memory_total_mib','?'))+' MiB device memory; sampled at '+str(gpu.get('sampled_at','?'))+'. GPU activity can be intermittent during weight loading.')
 if info.get('error'):out.append('Embedding error: '+info['error'])
 if runtime.get('error'):out.append('Embedding worker error: '+runtime['error'])
 return out
