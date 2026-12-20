"""Independent NumPy connected-components check; never loads embedding weights."""
import json, collections
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
RUN=ROOT/'analysis_exploration_360/rubric_author90_v1'
def read(p): return json.loads(p.read_text(encoding='utf-8'))
d=read(RUN/'deduplicated_candidates.json')
ids=[c['feature_id'] for c in d['audit']['checkpoints']]
v=np.array([read(Path(c['checkpoint']))['vector'] for c in d['audit']['checkpoints']],dtype=np.float64)
n=v/np.linalg.norm(v,axis=1,keepdims=True)
sim=np.clip(n@n.T,-1,1)
parent=list(range(len(ids)))
def find(i):
 while parent[i]!=i:
  parent[i]=parent[parent[i]];i=parent[i]
 return i
for i,j in zip(*np.where(np.triu(sim>=.85,k=1))): parent[find(int(i))]=find(int(j))
groups=collections.defaultdict(list)
for i in range(len(ids)):groups[find(i)].append(i)
expected={frozenset(c['member_ids']):c['representative_id'] for c in d['clusters']}
actual={frozenset(ids[i] for i in members) for members in groups.values()}
# Independent dense-matrix average linkage, rather than the production heap.
count=len(ids); distances=np.full((2*count,2*count),np.inf)
distances[:count,:count]=1-sim;np.fill_diagonal(distances,np.inf)
active={i:[i] for i in range(count)}; next_id=count
while True:
 a,b=np.unravel_index(np.argmin(distances),distances.shape)
 if distances[a,b]>.15+1e-12:break
 left,right=active.pop(int(a)),active.pop(int(b))
 rest=list(active)
 updates=(len(left)*distances[a,rest]+len(right)*distances[b,rest])/(len(left)+len(right))
 distances[a,:]=np.inf;distances[:,a]=np.inf;distances[b,:]=np.inf;distances[:,b]=np.inf
 distances[next_id,rest]=updates;distances[rest,next_id]=updates
 active[next_id]=left+right;next_id+=1
average_actual={frozenset(ids[i] for i in members) for members in active.values()}
average_expected={frozenset(c['member_ids']) for c in d['average_linkage_clusters']}
rep_errors=[]; diameters=[]
for members in groups.values():
 key=frozenset(ids[i] for i in members)
 centroid=v[members].mean(axis=0);centroid/=np.linalg.norm(centroid)
 rep=min(members,key=lambda i:(-float(n[i]@centroid),ids[i]))
 if expected.get(key)!=ids[rep]:rep_errors.append(sorted(key))
 if len(members)>1:diameters.append({'ids':sorted(key),'minimum_pair_cosine':float(sim[np.ix_(members,members)].min())})
# Only tokenizer is loaded, to verify whether 512-token truncation affected inputs.
from transformers import AutoTokenizer
config=read(RUN/'embedding_dedup/embedding_config.json')
snapshot=Path(config['runtime_root'])/'hf_cache'/('models--'+config['model_id'].replace('/','--'))/'snapshots'/config['revision']
tokenizer=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
import rubric_embedding_dedup as ed
screen=read(RUN/'answerability_screen.json')['retained_features']
lengths=[len(tokenizer(ed.feature_text(f),truncation=False)['input_ids']) for f in screen]
result={'partition_matches':actual==set(expected),'clusters':len(groups),'representative_errors':rep_errors,
 'average_linkage_partition_matches':average_actual==average_expected,'average_linkage_clusters':len(active),
 'vector_shape':list(v.shape),'all_finite':bool(np.isfinite(v).all()),
 'min_distance_to_threshold':float(np.min(np.abs(sim[np.triu_indices(len(ids),1)]-.85))),
 'largest_cluster':max(map(len,groups.values())),
 'chained_clusters_below_pairwise_threshold':[x for x in diameters if x['minimum_pair_cosine']<.85-1e-10],
 'embedding_input_token_min':min(lengths),'embedding_input_token_max':max(lengths),'embedding_inputs_over_512':sum(x>512 for x in lengths)}
(RUN/'methodology_audit/numerics.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
