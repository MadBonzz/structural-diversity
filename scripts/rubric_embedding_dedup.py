"""Local SlopShape embedding deduplication; no text uploads to embedding APIs."""
from __future__ import annotations
import hashlib
import heapq
import json
import math
from pathlib import Path

MODEL_ID = 'codefuse-ai/F2LLM-4B'
SIMILARITY = .85

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def atomic(path, value):
    # Windows readers/antivirus can briefly lock the destination; retain bounded retries.
    from worker_runtime import atomic as durable_atomic
    durable_atomic(Path(path),value)


def feature_text(feature):
    values = feature.get('values')
    if values is None:
        values = [option['value'] for option in feature['options']]
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise ValueError('Embedding values must be a list of strings')
    return f"{feature['name']}: {feature['question']}  Values: {', '.join(values)}"

def normalize(vector):
    vector = [float(x) for x in vector]
    norm = math.sqrt(sum(x*x for x in vector))
    if not vector or not math.isfinite(norm) or norm == 0:
        raise ValueError('Embedding must be finite and nonzero')
    return [x/norm for x in vector]

def cluster_vectors(ids, vectors, linkage='single', threshold=SIMILARITY):
    """Heap agglomeration with size-weighted average linkage and stable ties."""
    if linkage not in ('single', 'average'):
        raise ValueError('Unsupported linkage')
    if len(ids) != len(vectors) or len(set(ids)) != len(ids):
        raise ValueError('Unique IDs and one vector per ID required')
    ordered = sorted(zip(ids, vectors))
    ids, raw_vectors = [x[0] for x in ordered], [[float(v) for v in x[1]] for x in ordered]
    vectors = [normalize(v) for v in raw_vectors]
    if vectors and len({len(v) for v in vectors}) != 1:
        raise ValueError('Embedding dimensions differ')
    active = {i: [i] for i in range(len(ids))}
    distances, heap = {}, []
    for i in active:
        for j in range(i):
            distance = 1-max(-1., min(1., sum(x*y for x,y in zip(vectors[j],vectors[i]))))
            distances[j,i] = distance
            heapq.heappush(heap, (distance,j,i))
    next_id = len(ids)
    while heap:
        distance,a,b = heapq.heappop(heap)
        if a not in active or b not in active:
            continue
        if distance > 1-threshold+1e-12:
            break
        left,right = active.pop(a),active.pop(b)
        for c in active:
            da,db = distances[tuple(sorted((a,c)))],distances[tuple(sorted((b,c)))]
            updated = min(da,db) if linkage=='single' else (len(left)*da+len(right)*db)/(len(left)+len(right))
            distances[c,next_id] = updated
            heapq.heappush(heap,(updated,c,next_id))
        active[next_id] = sorted(left+right)
        next_id += 1
    result = []
    for members in active.values():
        centroid = [sum(raw_vectors[i][j] for i in members)/len(members) for j in range(len(vectors[members[0]]))]
        if sum(x*x for x in centroid) < 1e-24:
            representative = members[0]
        else:
            centroid = normalize(centroid)
            representative = min(members,key=lambda i:(-sum(x*y for x,y in zip(vectors[i],centroid)),ids[i]))
        result.append({'representative_id':ids[representative], 'member_ids':[ids[i] for i in members]})
    return sorted(result,key=lambda row:row['member_ids'][0])

def disk_offload_model(model, snapshot, folder, execution_device='cpu', gpu_cache_bytes=0):
    """Keep shard mappings alive; optionally retain a bounded CUDA weight cache."""
    from accelerate import disk_offload
    snapshot, folder = Path(snapshot), Path(folder)
    weight_map = json.loads((snapshot/'model.safetensors.index.json').read_text())['weight_map']
    if set(weight_map) != set(model.state_dict()):
        raise ValueError('Exact checkpoint/model parameter coverage mismatch')
    from safetensors import safe_open
    for shard in set(weight_map.values()):
        with safe_open(snapshot/shard,framework='pt',device='cpu') as handle:
            for name in handle.keys():
                view = handle.get_slice(name)
                if view.get_dtype() != 'BF16':raise ValueError('Checkpoint contains non-BF16 weights')
                if math.prod(view.get_shape())*2 > 1073741824:raise RuntimeError('Individual weight exceeds 1GiB staging budget')
    index = {name: {'safetensors_file':str((snapshot/shard).resolve()),'weight_name':name,'dtype':'bfloat16'} for name,shard in weight_map.items()}
    atomic(folder/'index.json',index)
    if execution_device=='cpu':return disk_offload(model,offload_dir=str(folder),execution_device=execution_device)
    import torch
    from collections.abc import Mapping
    from accelerate.hooks import AlignDevicesHook,add_hook_to_module,attach_align_device_hook
    class PersistentCudaWeights(Mapping):
        def __init__(self):
            self.handles={shard:safe_open(snapshot/shard,framework='pt',device='cpu') for shard in set(weight_map.values())}
            self.cache={};self.resident_bytes=0
        def __len__(self):return len(weight_map)
        def __iter__(self):return iter(weight_map)
        def __getitem__(self,key):
            if key in self.cache:return self.cache[key]
            # Owned staging tensor avoids releasing a transient shard mapping during transfer.
            cpu=self.handles[weight_map[key]].get_tensor(key).clone()
            tensor=cpu.to(execution_device,non_blocking=False)
            torch.cuda.synchronize()
            size=tensor.numel()*tensor.element_size()
            if self.resident_bytes+size<=gpu_cache_bytes:
                self.cache[key]=tensor;self.resident_bytes+=size
            return tensor
    weights=PersistentCudaWeights()
    add_hook_to_module(model,AlignDevicesHook(io_same_device=True),append=True)
    attach_align_device_hook(model,execution_device=execution_device,offload=True,weights_map=weights)
    model._persistent_weights=weights
    return model

def load_encoder(config):
    import os
    import shutil
    os.environ['HF_HUB_DOWNLOAD_TIMEOUT']='120'
    os.environ['HF_HUB_DISABLE_XET']='1'
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    import faulthandler
    faulthandler.enable()
    import torch
    from accelerate import init_empty_weights
    from huggingface_hub import snapshot_download
    from transformers import AutoConfig, AutoModel, AutoTokenizer
    if config.get('dtype','bfloat16') != 'bfloat16':
        raise ValueError('Exact-weight disk execution requires BF16')
    torch.set_num_threads(2)
    device=config.get('device','cpu')
    if device not in ('cpu','cuda:0'):raise ValueError('Unsupported execution device')
    if device.startswith('cuda') and not torch.cuda.is_available():
        raise RuntimeError('CUDA requested but unavailable; no CPU fallback')
    probe = torch.ones((4,4),dtype=torch.bfloat16,device=device)
    if not torch.isfinite(probe@probe).all():
        raise RuntimeError('BF16 matrix multiplication failed on '+device)
    root = Path(config['runtime_root']).resolve()
    root.mkdir(parents=True,exist_ok=True)
    os.environ['HF_HUB_DISABLE_XET']='1'
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    os.environ['HF_HOME']=str(root/'hf_cache')
    if shutil.disk_usage(root).free < 10*1024**3 and not (root/'hf_cache').exists():
        raise RuntimeError('At least 10GiB free disk is needed for exact BF16 shards')
    import time
    atomic(root/'setup_progress.json',{'phase':'downloading_exact_model','updated_unix':time.time()})
    snapshot = Path(snapshot_download(
        config['model_id'],revision=config['revision'],cache_dir=str(root/'hf_cache'),
        allow_patterns=['*.json','*.safetensors','*.txt'],max_workers=1))
    atomic(root/'setup_progress.json',{'phase':'initializing_disk_hooks','updated_unix':time.time()})
    tokenizer = AutoTokenizer.from_pretrained(snapshot,trust_remote_code=False)
    architecture = AutoConfig.from_pretrained(snapshot,trust_remote_code=False)
    # Empty allocation plus disk-backed safetensors prevents ever materializing a
    # full shard or the full model in RAM. No quantization or dtype substitution.
    with init_empty_weights():
        model = AutoModel.from_config(architecture,torch_dtype=torch.bfloat16)
    model = disk_offload_model(model,snapshot,root/('offload_cuda' if device.startswith('cuda') else 'offload'),execution_device=device,gpu_cache_bytes=config.get('gpu_cache_bytes',0))
    model.eval()
    atomic(root/'setup_progress.json',{'phase':'model_ready','updated_unix':time.time()})
    def encode(text):
        started = time.monotonic()
        inputs = tokenizer(text,return_tensors='pt',truncation=True,max_length=512,padding=False).to(device)
        if device.startswith('cuda'):torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            output = model(**inputs,use_cache=False)
            pooled = getattr(output,'pooler_output',None)
            if pooled is None:
                pooled = output.last_hidden_state.mean(dim=1)
        if str(pooled.device)!=device:raise RuntimeError('Embedding computation returned on unexpected device: '+str(pooled.device))
        vector = pooled[0].float().cpu().tolist()
        import psutil
        atomic(root/'last_forward_probe.json',{'inference_seconds':time.monotonic()-started,
            'device':device,'torch_version':torch.__version__,'cuda_peak_allocated_bytes':torch.cuda.max_memory_allocated() if device.startswith('cuda') else None,
            'gpu_resident_weight_bytes':getattr(getattr(model,'_persistent_weights',None),'resident_bytes',0),
            'input_hash':digest(text),'tokens':int(inputs['input_ids'].shape[1]),'dimensions':len(vector),
            'pooling':'pooler_output' if getattr(output,'pooler_output',None) is not None else 'unmasked_mean',
            'memory':psutil.Process().memory_info()._asdict(),'updated_unix':time.time()})
        return vector
    return encode

def deduplicate(features, root: Path):
    """Read embedding_config.json; return features, clusters and audit.

    Exact BF16 weights stream from local disk through Accelerate CPU hooks.
    Actual CPU BF16 kernels are probed automatically; no manual approval gate.
    """
    root = Path(root)
    config_path = root/'embedding_config.json'
    if not config_path.exists():
        atomic(config_path,{'model_id':MODEL_ID,'revision':'6507d2322910a7a8449af8dfc39a165cc3a7e0bc',
                            'dtype':'bfloat16','runtime_root':str(root.resolve()),
                            'max_memory_cpu_bytes':1073741824,'execution_mode':'accelerate_full_disk_cpu'})
    config = json.loads(config_path.read_text(encoding='utf-8'))
    config.setdefault('runtime_root',str(root.resolve()))
    revision = config.get('revision','')
    if len(revision)!=40 or any(c not in '0123456789abcdef' for c in revision):
        raise ValueError('A pinned 40-character lowercase model commit is required')
    if config.get('model_id') != MODEL_ID:
        raise ValueError('Exact release model required: ' + MODEL_ID)
    ids = [f['id'] for f in features]
    if len(set(ids))!=len(ids):
        raise ValueError('Duplicate feature IDs')
    spec = {'version':2,'model_id':config['model_id'],'revision':revision,
            'model_revision_hash':digest({'model_id':config['model_id'],'revision':revision}),
            'dtype':config.get('dtype','bfloat16'),'execution_mode':config.get('execution_mode','accelerate_full_disk_cpu'),'max_length':512,'instruction_prefix':'',
            'batch_size':1,'pooling':'pooler_output_else_unmasked_mean','device':config.get('device','cpu'),
            'cpu_weight_budget_bytes':1073741824,'resident_weight_policy':'full_disk_submodule_hooks',
            'representative':'max_cosine_to_mean_raw_embeddings','tie_break':'lexical_feature_id',
            'precision_note':'BF16 '+config.get('device','cpu')+' arithmetic preserves released BF16 weights; numerical outputs may differ across backends.'}
    if config.get('execution_mode')=='two_pass_cuda_v1':
        spec['resident_weight_policy']='two_segments_all_inputs_each'
        spec['split_layer']=18
        try:
            import torch
        except ModuleNotFoundError:
            return run_isolated(features,root)
        from rubric_embedding_two_pass import encode_all
        encode_all(features,root,config,spec,__import__(__name__))
    encoder, vectors, checkpoints = None, [], []
    inference_times=[]
    import time
    for feature_number,feature in enumerate(features,1):
        if pause_requested(root):
            atomic(root/'embedding_progress.json',{'phase':'paused','completed':feature_number-1,
                'total':len(features),'updated_unix':time.time()})
            raise InterruptedError('Embedding run paused; completed vectors are preserved')
        started = time.monotonic()
        atomic(root/'embedding_progress.json',{'phase':'validating_vectors' if config.get('execution_mode')=='two_pass_cuda_v1' else 'embedding','current_id':feature['id'],
            'completed':len(features) if config.get('execution_mode')=='two_pass_cuda_v1' else feature_number-1,'total':len(features),'updated_unix':time.time(),
            'last_inference_seconds':inference_times[-1] if inference_times else None,
            'eta_seconds':(len(features)-feature_number+1)*sum(inference_times)/len(inference_times) if inference_times else None})
        text = feature_text(feature)
        metadata = {'spec':spec,'input_hash':digest(text),'feature_hash':digest(feature),'feature_id':feature['id']}
        path = root/'embedding_vectors'/f'{digest(metadata)}.json'
        if path.exists():
            cached = json.loads(path.read_text(encoding='utf-8'))
            if cached['metadata']!=metadata or cached['vector_hash']!=digest(cached['vector']):
                raise ValueError(f'Invalid embedding checkpoint: {path}')
            vector = cached['vector']
        else:
            if config.get('execution_mode')=='two_pass_cuda_v1':raise RuntimeError('Two-pass output missing; do not fall back to streaming')
            if encoder is None:
                try:
                    encoder = load_encoder(config)
                except ModuleNotFoundError:
                    return run_isolated(features,root)
            inference_start=time.monotonic()
            vector = [float(v) for v in encoder(text)]
            inference_times.append(time.monotonic()-inference_start)
            normalize(vector)  # Validate without changing raw magnitudes for centroid selection.
            atomic(path,{'metadata':metadata,'vector':vector,'vector_hash':digest(vector)})
        normalize(vector)
        vectors.append(vector)
        checkpoints.append({'feature_id':feature['id'],'checkpoint':str(path),'input_hash':metadata['input_hash'],'vector_hash':digest(vector)})
        elapsed = time.monotonic()-started
        atomic(root/'embedding_progress.json',{'phase':'validating_vectors' if config.get('execution_mode')=='two_pass_cuda_v1' else 'embedding','current_id':feature['id'],
            'completed':len(features) if config.get('execution_mode')=='two_pass_cuda_v1' else feature_number,'total':len(features),'last_elapsed_seconds':elapsed,'updated_unix':time.time(),
            'last_inference_seconds':inference_times[-1] if inference_times else None,
            'eta_seconds':(len(features)-feature_number)*sum(inference_times)/len(inference_times) if inference_times else None})
        print(f'[embedding {feature_number}/{len(features)}] {feature["id"]} {elapsed:.1f}s',flush=True)
    atomic(root/'embedding_progress.json',{'phase':'clustering','completed':len(features),'total':len(features),'updated_unix':time.time()})
    primary = cluster_vectors(ids,vectors,'single')
    sensitivity = cluster_vectors(ids,vectors,'average')
    representatives = {c['representative_id'] for c in primary}
    result = {'features':[f for f in features if f['id'] in representatives],
              'clusters':primary,'average_linkage_clusters':sensitivity,
              'audit':{'spec':spec,'similarity_threshold':SIMILARITY,'primary_linkage':'single',
                       'sensitivity_linkage':'average','input_hash':digest(features),'checkpoints':checkpoints,
                       'padding_note':'Release mean pooling is unmasked; batch size one with padding=False avoids padding contamination.'}}
    atomic(root/'embedding_dedup.json',result)
    atomic(root/'embedding_progress.json',{'phase':'complete','completed':len(features),'total':len(features),
        'retained':len(result['features']),'updated_unix':time.time()})
    return result


def pause_requested(root):
    root = Path(root).resolve()
    return any((directory/'pause.request').exists() for directory in (root.parent,root.parent.parent))

def run_isolated(features, root):
    """Delegate to the dedicated workspace environment without global installs."""
    import subprocess
    import sys
    workspace = Path(__file__).resolve().parents[1]
    executable = workspace/'.venv-rubric-embedding'/'Scripts'/'python.exe'
    if not executable.exists() or Path(sys.executable).resolve() == executable.resolve():
        raise RuntimeError('Dedicated embedding environment is missing dependencies')
    frozen = Path(root)/'frozen_inputs'/f'{digest(features)}.json'
    atomic(frozen,{'features':features,'input_hash':digest(features)})
    import os
    import time
    command = [str(executable),str(Path(__file__).resolve()),
               '--input',str(frozen.resolve()),'--root',str(Path(root).resolve())]
    env=os.environ.copy();env['PYTHONFAULTHANDLER']='1'
    command.insert(1,'-u')
    log_out=(Path(root)/'worker.stdout.log').open('a',encoding='utf-8')
    log_err=(Path(root)/'worker.stderr.log').open('a',encoding='utf-8')
    process = subprocess.Popen(command,cwd=workspace,env=env,stdout=log_out,stderr=log_err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    last_sample=0
    try:
        while process.poll() is None:
            if time.time()-last_sample>=5:
                last_sample=time.time();gpu={}
                try:
                    probe=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=3,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    values=[int(x.strip()) for x in probe.stdout.splitlines()[0].split(',')]
                    gpu=dict(zip(['utilization_percent','memory_used_mib','memory_total_mib'],values));gpu['sampled_at']=time.strftime('%Y-%m-%d %H:%M:%S UTC',time.gmtime())
                except (OSError,ValueError,IndexError,subprocess.SubprocessError):pass
                atomic(Path(root)/'embedding_runtime.json',{'state':'running','pid':process.pid,'heartbeat_unix':time.time(),'gpu':gpu})
            if pause_requested(root):
                if os.name == 'nt':
                    subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
                else:
                    process.terminate()
                process.wait(timeout=30)
                atomic(Path(root)/'embedding_progress.json',{'phase':'paused','updated_unix':time.time()})
                raise InterruptedError('Embedding subprocess paused; checkpoints are preserved')
            time.sleep(.5)
        if process.returncode:
            previous=json.loads((Path(root)/'embedding_progress.json').read_text(encoding='utf-8'))
            error='Embedding worker exited '+str(process.returncode)+' (0x'+format(process.returncode & 0xffffffff,'08x')+')'
            atomic(Path(root)/'embedding_progress.json',{**previous,'phase':'failed','error':error,'updated_unix':time.time()})
            atomic(Path(root)/'embedding_runtime.json',{'state':'failed','pid':process.pid,'exit_code':process.returncode,'error':error,'heartbeat_unix':time.time()})
            raise subprocess.CalledProcessError(process.returncode,command)
        atomic(Path(root)/'embedding_runtime.json',{'state':'complete','pid':process.pid,'heartbeat_unix':time.time()})
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=30)
        log_out.close();log_err.close()
    result = json.loads((Path(root)/'embedding_dedup.json').read_text(encoding='utf-8'))
    if result['audit']['input_hash'] != digest(features):
        raise ValueError('Isolated worker output input hash mismatch')
    return result

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--root',required=True,type=Path)
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding='utf-8'))
    if payload['input_hash'] != digest(payload['features']):
        raise ValueError('Frozen embedding inputs were altered')
    deduplicate(payload['features'],args.root)
