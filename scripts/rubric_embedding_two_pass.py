"""Two GPU passes over the full corpus, checkpointing exact BF16 intermediate states."""
import gc,json,hashlib,time
from pathlib import Path

def tensor_metadata(feature,spec,ed):
 return {'spec':spec,'input_hash':ed.digest(ed.feature_text(feature)),'feature_hash':ed.digest(feature),'feature_id':feature['id']}

def run_layers(model,hidden,start,end):
 import torch
 from transformers.masking_utils import create_causal_mask
 positions=torch.arange(hidden.shape[1],device=hidden.device)
 position_ids=positions.unsqueeze(0)
 mask=create_causal_mask(config=model.config,input_embeds=hidden,attention_mask=torch.ones((1,hidden.shape[1]),dtype=torch.long,device=hidden.device),cache_position=positions,past_key_values=None,position_ids=position_ids)
 rotary=model.rotary_emb(hidden,position_ids)
 for layer in model.layers[start:end]:
  hidden=layer(hidden,attention_mask=mask,position_ids=position_ids,past_key_values=None,use_cache=False,cache_position=positions,position_embeddings=rotary)
 return hidden

def encode_all(features,root,config,spec,ed):
 import torch
 from accelerate import init_empty_weights
 from accelerate.utils import set_module_tensor_to_device
 from transformers import AutoConfig,AutoModel,AutoTokenizer
 from safetensors import safe_open
 from safetensors.torch import save_file,load_file
 import faulthandler
 faulthandler.enable()
 if not torch.cuda.is_available():raise RuntimeError('Two-pass encoder requires CUDA; no CPU fallback')
 torch.set_num_threads(2)
 snapshot=Path(config['runtime_root'])/'hf_cache'/('models--'+config['model_id'].replace('/','--'))/'snapshots'/config['revision']
 architecture=AutoConfig.from_pretrained(snapshot,trust_remote_code=False)
 if architecture.model_type!='qwen3' or architecture.num_hidden_layers!=36 or architecture.use_sliding_window or architecture.rope_scaling:raise RuntimeError('Two-pass architecture assumptions changed')
 with init_empty_weights():model=AutoModel.from_config(architecture,torch_dtype=torch.bfloat16)
 model.eval();tokenizer=AutoTokenizer.from_pretrained(snapshot,trust_remote_code=False)
 split=18;weight_map=json.loads((snapshot/'model.safetensors.index.json').read_text())['weight_map']
 stage_names=[['embed_tokens']+['layers.'+str(i) for i in range(split)],['layers.'+str(i) for i in range(split,36)]+['norm']]
 expected=set(model.state_dict())
 if set(weight_map)!=expected:raise RuntimeError('Weight names differ from model')
 stage_keys=[[key for key in weight_map if any(key.startswith(name+'.') for name in names)] for names in stage_names]
 if set(stage_keys[0])&set(stage_keys[1]) or set(stage_keys[0]+stage_keys[1])!=expected:raise RuntimeError('Segments do not partition model weights')
 sizes={}
 for shard in set(weight_map.values()):
  with safe_open(snapshot/shard,framework='pt',device='cpu') as f:
   for key in f.keys():
    view=f.get_slice(key)
    if view.get_dtype()!='BF16':raise RuntimeError('Only original BF16 weights allowed')
    sizes[key]=__import__('math').prod(view.get_shape())*2
 stage_bytes=[sum(sizes[k] for k in keys) for keys in stage_keys]
 free,total=torch.cuda.mem_get_info()
 if max(stage_bytes)+512*1024**2>free:raise RuntimeError('Two segments require more free VRAM than available; not silently changing precision')
 inputs=[]
 for feature in features:
  metadata=tensor_metadata(feature,spec,ed);key=ed.digest(metadata)
  inputs.append((feature,metadata,key,root/'embedding_vectors'/(key+'.json')))
 def valid_vector(item):
  path=item[3]
  if not path.exists():return False
  saved=json.loads(path.read_text(encoding='utf-8'))
  if saved['metadata']!=item[1] or saved['vector_hash']!=ed.digest(saved['vector']):raise RuntimeError('Vector checkpoint mismatch')
  ed.normalize(saved['vector']);return True
 completed=sum(valid_vector(item) for item in inputs)
 if completed==len(features):return
 pending=[item for item in inputs if not valid_vector(item)]
 hidden_root=root/'intermediate_states_v1';hidden_root.mkdir(exist_ok=True,parents=True)
 event={'at_unix':time.time(),'execution':'two_cuda_segments','split_layer':split,'layers':36,'stage_weight_bytes':stage_bytes,'device':torch.cuda.get_device_name(0),'dtype':'bfloat16','attention_implementation':model.config._attn_implementation,'microbatch_size':1,'all_inputs_per_segment':True,'load_events':[]}
 ed.atomic(root/'two_pass_execution.json',event)
 durations=[];stage_done=0
 def report(phase,stage,current=None):
  eta=(len(pending)-stage_done)*sum(durations[-30:])/len(durations[-30:]) if durations else None
  ed.atomic(root/'embedding_progress.json',{'phase':phase,'completed':completed,'total':len(features),'current_id':current,'segment':stage,'segment_completed':stage_done,'segment_total':len(pending),'last_inference_seconds':durations[-1] if durations else None,'eta_seconds':eta,'eta_scope':'current segment only; excludes later segments/clustering/style','updated_unix':time.time()})
 def check_pause():
  if ed.pause_requested(root):report('paused',0);raise InterruptedError('Two-pass encoding paused; hidden states and vectors retained')
 def load_segment(index):
  check_pause();report('loading_gpu_segment',index+1)
  started=time.monotonic()
  keys=stage_keys[index]
  for shard in sorted(set(weight_map[k] for k in keys)):
   with safe_open(snapshot/shard,framework='pt',device='cpu') as f:
    for key in keys:
     if weight_map[key]!=shard:continue
     cpu=f.get_tensor(key).clone()
     set_module_tensor_to_device(model,key,'cuda:0',value=cpu,dtype=torch.bfloat16)
     del cpu
  torch.cuda.synchronize()
  event['load_events'].append({'segment':index+1,'weight_bytes':stage_bytes[index],'seconds':time.monotonic()-started,'cuda_allocated_bytes':torch.cuda.memory_allocated()});ed.atomic(root/'two_pass_execution.json',event)
 def hidden_path(item):return hidden_root/(item[2]+'.safetensors')
 def hidden_valid(item):
  path=hidden_path(item);meta=path.with_suffix('.json')
  if not path.exists() or not meta.exists():return False
  saved=json.loads(meta.read_text())
  if saved['key']!=item[2] or saved['sha256']!=hashlib.sha256(path.read_bytes()).hexdigest():raise RuntimeError('Intermediate state integrity mismatch')
  return True
 need_first=[item for item in pending if not hidden_valid(item)]
 with torch.inference_mode():
  if need_first:
   load_segment(0);durations=[];stage_done=len(pending)-len(need_first)
   for item in need_first:
    check_pause();started=time.monotonic();report('gpu_segment_1',1,item[0]['id'])
    tokens=tokenizer(ed.feature_text(item[0]),return_tensors='pt',max_length=512,truncation=True,padding=False)['input_ids'].to('cuda:0')
    hidden=run_layers(model,model.embed_tokens(tokens),0,split)
    if hidden.device.type!='cuda' or hidden.dtype!=torch.bfloat16:raise RuntimeError('Intermediate output not CUDA BF16')
    path=hidden_path(item);temp=path.with_suffix('.tmp')
    save_file({'hidden':hidden.cpu().contiguous()},str(temp));temp.replace(path)
    ed.atomic(path.with_suffix('.json'),{'key':item[2],'layer':split,'shape':list(hidden.shape),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    del tokens,hidden
    durations.append(time.monotonic()-started);stage_done+=1;report('gpu_segment_1',1,item[0]['id'])
   for name in stage_names[0]:model.get_submodule(name).to_empty(device='meta')
   gc.collect();torch.cuda.empty_cache()
  stage_done=0;durations=[];load_segment(1)
  # Validate the split computation against previously completed, verified CUDA outputs.
  reference={}
  for path in (root/'embedding_vectors').glob('*.json'):
   saved=json.loads(path.read_text(encoding='utf-8'));m=saved['metadata'];old=m['spec']
   if old.get('device')=='cuda:0' and old.get('execution_mode')=='accelerate_full_disk_cuda' and old.get('revision')==spec['revision']:
    if saved['vector_hash']!=ed.digest(saved['vector']):raise RuntimeError('Reference vector corrupt')
    reference[(m['input_hash'],m['feature_hash'])]=saved['vector']
  checks=[]
  for item in pending:
   check_pause();started=time.monotonic();report('gpu_segment_2',2,item[0]['id'])
   if not hidden_valid(item):raise RuntimeError('Missing validated intermediate')
   hidden=load_file(str(hidden_path(item)),device='cpu')['hidden'].to('cuda:0')
   hidden=run_layers(model,hidden,split,36)
   pooled=model.norm(hidden).mean(dim=1)
   if pooled.device.type!='cuda':raise RuntimeError('Final embedding not on CUDA')
   vector=pooled[0].float().cpu().tolist();ed.normalize(vector)
   prior=reference.get((item[1]['input_hash'],item[1]['feature_hash']))
   if prior is not None:
    cosine=sum(a*b for a,b in zip(ed.normalize(prior),ed.normalize(vector)));maxdiff=max(abs(a-b) for a,b in zip(prior,vector))
    checks.append({'feature_id':item[0]['id'],'cosine':cosine,'max_absolute_difference':maxdiff,'exact_equal':prior==vector})
    if cosine<.999999 or maxdiff>.01:raise RuntimeError('Split-forward equivalence check failed')
   ed.atomic(item[3],{'metadata':item[1],'vector':vector,'vector_hash':ed.digest(vector),'execution':{'device':'cuda:0','segments':2,'intermediate_key':item[2]}})
   completed+=1;stage_done+=1;durations.append(time.monotonic()-started)
   ed.atomic(root/'last_forward_probe.json',{'device':'cuda:0','gpu_name':torch.cuda.get_device_name(0),'cuda_allocated_bytes':torch.cuda.memory_allocated(),'cuda_peak_allocated_bytes':torch.cuda.max_memory_allocated(),'inference_seconds':durations[-1],'dimensions':len(vector),'segment':2,'input_hash':item[1]['input_hash'],'updated_unix':time.time()})
   ed.atomic(root/'two_pass_equivalence.json',{'checks':checks,'checked':len(checks),'rule':'cosine >= .999999 and max absolute difference <= .01 against prior CUDA vectors','not_a_substitute_for_full_model_validation':False})
   del hidden,pooled;report('gpu_segment_2',2,item[0]['id'])
  if len(checks)<3:raise RuntimeError('Need at least three real full-forward equivalence references')
  for name in stage_names[1]:model.get_submodule(name).to_empty(device='meta')
  gc.collect();torch.cuda.empty_cache()
 event['completed']=completed;event['equivalence_checks']=len(checks);event['finished_unix']=time.time();ed.atomic(root/'two_pass_execution.json',event)
