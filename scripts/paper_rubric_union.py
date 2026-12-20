"""Seeded union of independent feature proposals before answerability screening."""
import collections,random,re,unicodedata

def identity(dimension,name):
 # The multilingual JSON schema stores a name rather than the release's feature ID.
 # Derive a stable ID from the dimension and English name before variant selection.
 normalized=unicodedata.normalize('NFKC',name).casefold()
 normalized=re.sub(r'[^\w]+','_',normalized).strip('_')
 if not normalized:raise ValueError('Feature name has no stable identity')
 return dimension+'::'+normalized

def combine(keys,proposals):
 groups=collections.defaultdict(list)
 for (repeat,dim),proposal in zip(keys,proposals):
  for f in proposal['features']:
   groups[identity(dim,f['name'])].append({**f,'discovery_repeat':repeat,'schema_dimension':dim})
 rng=random.Random(42);features=[];ledger=[]
 for stable_id,variants in sorted(groups.items()):
  selected=rng.randrange(len(variants))
  features.append({**variants[selected],'id':'F'+str(len(features)+1).zfill(4),'union_identity':stable_id})
  ledger.append({'feature_id':features[-1]['id'],'union_identity':stable_id,'selected_variant':selected,'variants':variants})
 return {'features':features,'variants':ledger,'seed':42,
  'identity_rule':'dimension plus normalized English feature name; JSON representation adaptation from released feature IDs',
  'raw_proposals':sum(len(p['features']) for p in proposals)}
