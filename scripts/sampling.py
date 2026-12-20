"""Deterministic metadata-only ten-per-author sampling; no model outcomes read."""
import collections,hashlib,json
SEED='sample10_20261011_v1'

def digest(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
def sample_hash(manifest):
    return digest(json.dumps({k:manifest[k] for k in ['method','seed','corpus_hash','per_author','work_ids','author_order']},sort_keys=True,ensure_ascii=False))

def build_sample(rows,corpus_hash,legacy_ids=(),per_author=10,length_metric=None):
    groups=collections.defaultdict(list)
    for r in rows:groups[(r['language'],r['cohort'],r['author'])].append(r)
    anchors=set(legacy_ids);selected={};ledger=[]
    for key,rr in sorted(groups.items()):
        if len(rr)<per_author:raise ValueError('Author has insufficient rows: '+str(key))
        ordered=sorted(rr,key=lambda r:((length_metric(r) if length_metric else len(r['text'])),digest(SEED+r['work_id'])))
        length_band={r['work_id']:min(4,i*5//len(ordered)) for i,r in enumerate(ordered)}
        dated=sorted([r for r in rr if r.get('publication_date')],key=lambda r:(r['publication_date'],r['work_id']))
        date_band={r['work_id']:str(min(2,i*3//len(dated))) for i,r in enumerate(dated)}
        def attrs(r):return (length_band[r['work_id']],r.get('genre') or 'unknown',date_band.get(r['work_id'],'unknown'))
        chosen=sorted([r for r in rr if r['work_id'] in anchors],key=lambda r:digest(SEED+r['work_id']))
        if len(chosen)>per_author:raise ValueError('Predeclared anchors exceed author quota')
        while len(chosen)<per_author:
            lc,gc,dc=(collections.Counter(attrs(r)[i] for r in chosen) for i in range(3))
            used={r['work_id'] for r in chosen}
            pool=[r for r in rr if r['work_id'] not in used]
            winner=min(pool,key=lambda r:(lc[attrs(r)[0]],gc[attrs(r)[1]],dc[attrs(r)[2]],digest(SEED+'fill'+r['work_id'])))
            chosen.append(winner)
        chosen.sort(key=lambda r:digest(SEED+'queue'+r['work_id']))
        selected[key]=chosen
        for i,r in enumerate(chosen):
            lb,genre,db=attrs(r)
            ledger.append(dict(work_id=r['work_id'],author=key[2],language=key[0],cohort=key[1],within_author_rank=i+1,selection_reason='retained_predeclared_development_panel' if r['work_id'] in anchors else 'length_then_genre_then_date_balance_seeded_tiebreak',length_quintile=lb+1,date_tertile=db,publication_date=r.get('publication_date',''),genre=genre,source_register_metadata=r.get('register',''),text_sha256=r['text_sha256'],character_count=len(r['text'])))
    # Rotate across all six language/cohort strata, then across author depth.
    strata=collections.defaultdict(list)
    for key in selected:strata[key[:2]].append(key)
    for key in strata:strata[key].sort(key=lambda k:digest(SEED+'author'+k[2]))
    author_order=[strata[k][i] for i in range(max(map(len,strata.values()))) for k in sorted(strata) if i<len(strata[k])]
    ids=[selected[k][depth]['work_id'] for depth in range(per_author) for k in author_order]
    manifest=dict(method='metadata_balanced_per_author_v1',seed=SEED,corpus_hash=corpus_hash,per_author=per_author,work_ids=ids,author_order=[list(k) for k in author_order],authors=len(author_order),rows=len(ids),initial_discovery_work_ids=ids[:len(author_order)],previously_predeclared_anchor_ids=sorted(anchors),selection_uses_model_outputs=False,discovery_rule='First available primary mirror in each fixed within-author order, regardless of audit acceptance; maximum one pair per author in initial discovery. Remaining selected pairs support calibration and expanded exploration.',evaluation_rule='All authors are exploration-exposed; no unseen-author claim. Remaining source texts are candidate held-out texts, subject to prior exposure ledger.')
    manifest['selection_hash']=sample_hash(manifest)
    return manifest,ledger

def validate_sample(manifest,rows,corpus_hash):
    if manifest['corpus_hash']!=corpus_hash or manifest['selection_hash']!=sample_hash(manifest):raise RuntimeError('Generation sample hash mismatch')
    byid={r['work_id']:r for r in rows};ids=manifest['work_ids']
    if len(ids)!=len(set(ids)) or not set(ids)<=set(byid):raise RuntimeError('Invalid generation sample IDs')
    counts=collections.Counter((byid[i]['language'],byid[i]['cohort'],byid[i]['author']) for i in ids)
    expected={(r['language'],r['cohort'],r['author']) for r in rows}
    if set(counts)!=expected or any(n!=manifest['per_author'] for n in counts.values()):raise RuntimeError('Generation sample author quota mismatch')
    return [byid[i] for i in ids]
