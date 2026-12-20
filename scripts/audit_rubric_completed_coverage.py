import collections,json
import paper_rubric_run as r
import paper_rubric_prompts as p
import worker_runtime as rt
schema=r.read(r.RUN/'discovered_schema.json')['dimensions']
manifest=r.read(r.RUN/'input_manifest.json');documents=r.read(r.RUN/'input_documents.json');private={x['id']:x for x in r.read(r.RUN/'private_source_keys.json')}
completed=[];bad=[]
for doc in documents:
 payload={'text':doc['text'],'schema':schema}
 key=r.digest([r.VERSION,r.MODEL,'paper_template',payload,p.TEMPLATE,rt.schema_for('paper_template')])
 path=r.RUN/'steps'/(key+'.json')
 if not path.exists():continue
 record=r.read(path)
 try:
  assert record['key']==key
  p.validate('paper_template',record['output'],payload)
 except Exception as exc:
  bad.append({'id':doc['id'],'error':str(exc)});continue
 completed.append(private[doc['id']])
done={x['id'] for x in completed}
authors=lambda seq:len({(x['language'],x['author']) for x in seq})
bylang={}
for lang in ['English','French','Chinese']:
 sub=[x for x in completed if x['language']==lang]
 bylang[lang]={'templates':len(sub),'source_counts':dict(collections.Counter(x['source'] for x in sub)),
 'associated_human_authors':authors(sub),'human_templates_authors':authors([x for x in sub if x['source']=='human']),
 'cohort_template_counts':dict(collections.Counter(x['cohort'] for x in sub)),
 'cohort_author_counts':{c:authors([x for x in sub if x['cohort']==c]) for c in sorted({x['cohort'] for x in sub})}}
groups=[]
for g in manifest['groups']:
 ids=list(g['members'].values());n=sum(i in done for i in ids)
 if n:groups.append({'id':g['id'],'completed':n,'available':len(ids),'author':private[ids[0]]['author'],'language':private[ids[0]]['language'],'cohort':private[ids[0]]['cohort']})
perauthor=[]
for lang,author in sorted({(x['language'],x['author']) for x in completed}):
 sub=[x for x in completed if (x['language'],x['author'])==(lang,author)]
 perauthor.append({'language':lang,'author':author,'cohort':sub[0]['cohort'],'templates':len(sub),'human_texts':sum(x['source']=='human' for x in sub),'source_counts':dict(collections.Counter(x['source'] for x in sub)),
 'groups_started':sum(g['author']==author and g['language']==lang for g in groups),
 'groups_complete':sum(g['author']==author and g['language']==lang and g['completed']==g['available'] for g in groups)})
# Read-only hypothetical smaller panel: first group per author in the pre-existing frozen order.
selected=[];seen=set()
for g in manifest['groups']:
 ids=list(g['members'].values());meta=private[ids[0]];a=(meta['language'],meta['author'])
 if a in seen:continue
 seen.add(a);selected.append(g)
panelids={i for g in selected for i in g['members'].values()}
result={'paused':(r.RUN/'pause.request').exists(),'validated_completed_templates':len(completed),'invalid_saved_steps':bad,'by_language':bylang,
 'unique_associated_human_authors':authors(completed),'underlying_groups_started':len(groups),
 'complete_groups':sum(g['completed']==g['available'] for g in groups),'partial_groups':[g for g in groups if g['completed']!=g['available']],
 'per_author':perauthor,
 'hypothetical_first_group_per_author':{'groups':len(selected),'available_templates':len(panelids),'already_complete_templates':len(panelids&done),'remaining_templates':len(panelids-done),'complete_groups':sum(all(i in done for i in g['members'].values()) for g in selected),'missing_mirrors':270-len(panelids),'selection_rule':'first group per author in pre-existing frozen order, independent of completion or rubric outputs; not applied'}}
print(json.dumps(result,ensure_ascii=False,indent=2))
