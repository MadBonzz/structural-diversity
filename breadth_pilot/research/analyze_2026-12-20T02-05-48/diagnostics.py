"""Additional exploratory diagnostics for the 523-triplet report. No new model requests."""
from rq1_inference import HERE, LANGS, load, validated_groups, np
import breadth_detector as det
import breadth_rqs as br
from collections import Counter
import csv,json,math
def read(name):
    with (HERE/name).open(encoding="utf-8-sig",newline='') as f:return list(csv.DictReader(f))
def summarize(scores,authors,test):
    w=det.cluster_weights(authors,2000)
    return {k:list(det.summarize(v)) for k,v in det.metrics(scores,test,w).items()}
if __name__=='__main__':
    groups,policy=validated_groups()
    meta=load('manifest.json')
    authors=sorted(groups);coverage,folds=det.layout(groups)
    assert len(authors)==30 and meta['counts']==dict(matched=523,excluded=76,held=1)
    for i,a in enumerate(read('authors.csv')):
        k=(a['language'],a['author'],a['cohort'])
        assert authors[i]==k and int(a['fold'])==folds[k] and int(a['author_index'])==i
    cal=json.loads((br.pilot.CAL/'private_source_keys.json').read_text(encoding='utf8'))
    known={x['author'] for x in cal}
    assert not {w['work_id']for w in load('works.json')}&{x['work_id']for x in cal}
    other=[i for i,a in enumerate(authors)if a[1]not in known]
    srcs=det.SOURCES
    _,book,_=br.pilot.initialize()
    feats={x['id']:x for x in book['features']}
    panel=meta['detector_panel']
    docs,idx,bags=det.collections(groups,authors,10,det.REPEATS)
    assert bags==load('collections.json')
    assert len({tuple(r['ordered_work_ids'])for r in bags})==600
    by_dim=[]
    for section in book['dimensions']:
        dim=section['id']
        family='style' if dim=='writing_style' else 'structure'
        cols={lang:[f for f in policy['primary_feature_ids'][lang][family] if feats[f]['dimension']==dim] for lang in LANGS}
        values=[]
        for a in authors:
            if not cols[a[0]]:continue
            pairs,_=br.pair_distances([t for _,t in groups[a]],cols[a[0]])
            avg=br.breadth(pairs)
            if avg is not None:values.append(avg)
        if not values:continue
        means=np.mean(values,axis=0)*100
        by_dim.append(dict(dimension=section['name'],counts=[len(cols[l])for l in LANGS],authors=len(values),means=means.tolist(),
                           gaps=(means[0]-means[1:]).tolist(),example=feats[next(f for fs in cols.values()for f in fs)]['question']))
    # Recalculate metrics from the independent held-out score export, checking all reported cells.
    outputs={}
    for r in read('predictions.csv'):
        key=(r['train'],int(r['n']),r['method'])
        scores=outputs.setdefault(key,np.full((30,3,20),np.nan))
        i=int(r['author_index'])
        assert folds[authors[i]]==int(r['fold'])
        j=(i,srcs.index(r['source']),int(r['draw']))
        assert np.isnan(scores[j])
        scores[j]=float(r['p_ai'])
    assert all(np.isfinite(s).all()for s in outputs.values())
    metrics,contrasts=det.evaluate(outputs,authors)
    for calculated,filename in [(metrics,'metrics.csv'),(contrasts,'comparisons.csv')]:
        for r,record in zip(calculated,read(filename),strict=True):
            assert all(str(v)==record[k]or math.isclose(float(v),float(record[k]),abs_tol=1e-12) for k,v in r.items())
    print('Verified all',len(metrics),'metrics rows and',len(contrasts),'paired contrasts',flush=True)
    clean={}
    for target in det.TRAINING:
        clean[target]=summarize(outputs[target,10,'combined'][other],[authors[i]for i in other],target)
    families={}
    codes=det.encode(docs,panel)
    x=idx.reshape(-1,10)
    fold=np.array([folds[a] for a in authors])
    distances=det.dispersion(codes,x,len(panel['structure']))
    for k,block in [('structure',codes[:,:len(panel['structure'])]),('style',codes[:,len(panel['structure']):])]:
        start=0 if k=='structure' else 2
        predictions=det.predict_blocks(det.frequencies(block,x),distances[:,start:start+2],idx.shape[:-1],fold)
        families[k]={t:{method:summarize(predictions[t,method],authors,t)for method in ('frequencies','breadth','combined')}for t in det.TRAINING}
    # Paired direct comparison of the two RQ1 gaps, summary by genre and calibration membership.
    details={}
    for tag,include in [('blog',lambda a:a['cohort']=='blog'),('literary',lambda a:a['cohort']=='literary'),
                        ('outside_calibration',lambda a:a['author'] not in known),('all',lambda a:True)]:
        details[tag]={}
        for fam in panel:
            z=[a for a in load('rq1.json')['author_results']if a['family']==fam and include(a)]
            vals=np.array([[a['breadth'][k]*100 for k in srcs]for a in z])
            diff=vals[:,0,None]-vals[:,1:]
            details[tag][fam]=dict(count=len(z),means=vals.mean(0).tolist(),gaps=diff.mean(0).tolist(),
                                   positive=(diff>0).sum(0).tolist(),both=int((diff>0).all(1).sum()))
    result=dict(dimension=by_dim,names_absent_from_calibration=len(other),held_out_slice=clean,
                by_family= families,subgroups=details,verified_metrics=len(metrics),verified_contrasts=len(contrasts))
    br.write_json(HERE/'diagnostics.json',result)
    print('Complete',flush=True)
