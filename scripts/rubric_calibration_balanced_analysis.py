"""Outcome-blind reliability summaries from frozen calibration checkpoints."""
import collections,itertools,json,math,re
from pathlib import Path
import worker_runtime as rt

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def assess_answer(feature,values):
 allowed={o['value'] for o in feature['options']};issues=[]
 if len(set(values))!=len(values):issues.append('duplicate_value')
 if any(v not in allowed for v in values):issues.append('off_menu')
 if feature['type']!='multiselect' and len(values)!=1:issues.append('single_choice_cardinality')
 exclusive={o['value'] for o in feature['options'] if re.search(r'select\s+(?:it\s+)?alone|selected\s+alone',o['definition'],re.I) or o['value'] in {'none','none_of_these','none_of_the_above','not_applicable','insufficient_text','unassessable'}}
 if feature['type']=='multiselect' and len(values)>1 and set(values)&exclusive:issues.append('exclusive_option_combined')
 return (None if issues else tuple(sorted(values))),issues

def agreement(units):
 """units is a list of {repeat: canonical categorical answer}; invalid is absent."""
 usable=[u for u in units if len(u)>=2];margins=collections.Counter();n=0;disagreement=0.;pairs=0;equal=0
 for u in usable:
  vs=list(u.values());m=len(vs);n+=m;margins.update(vs)
  disagreement+=sum(a!=b for a,b in itertools.permutations(vs,2))/(m-1)
  for a,b in itertools.combinations(vs,2):pairs+=1;equal+=a==b
 do=disagreement/n if n else None
 de=(n*n-sum(c*c for c in margins.values()))/(n*(n-1)) if n>1 else None
 de_release=1-sum((c/n)**2 for c in margins.values()) if n else None
 alpha=1-do/de if de and de>0 else None
 legacy=1-do/de_release if de_release and de_release>0 else None
 kappas=[]
 for a,b in itertools.combinations(sorted({r for u in units for r in u}),2):
  ps=[(u[a],u[b]) for u in units if a in u and b in u]
  if not ps:continue
  ca=collections.Counter(x for x,y in ps);cb=collections.Counter(y for x,y in ps);size=len(ps)
  observed=sum(x==y for x,y in ps)/size;expected=sum(ca[k]*cb[k] for k in set(ca)|set(cb))/size**2
  if expected<1:kappas.append((observed-expected)/(1-expected))
 return {'units_total':len(units),'units_with_at_least_two_valid_repeats':len(usable),'valid_pairwise_comparisons':pairs,'nominal_alpha':alpha,'released_alpha_approximation':legacy,'pairwise_exact':equal/pairs if pairs else None,'mean_pairwise_cohen_kappa':sum(kappas)/len(kappas) if kappas else None,'defined_cohen_pairs':len(kappas),'undefined_alpha_reason':'no varying pairable values or insufficient valid observations' if alpha is None else None}

def analyze(root):
 root=Path(root);book=read(root/'rubric.json');features={f['id']:f for f in book['features']};policy=read(root/'policy.json');ledger=read(root/'job_manifest.json');meta={x['id']:x for x in read(root/'private_source_keys.json')}
 expected_grid={(tid,r,d['id']) for tid in meta for r in range(policy['repeats']) for d in book['dimensions']}
 actual_grid={(j['text_id'],j['repeat'],j['dimension']) for j in ledger}
 if actual_grid!=expected_grid or len(ledger)!=len(expected_grid):raise RuntimeError('Incomplete or duplicate scoring design')
 missing=[j['key'] for j in ledger if not (root/'steps'/(j['key']+'.json')).exists()]
 if missing:raise RuntimeError('Calibration incomplete: '+str(len(missing))+' calls missing; no partial rubric exported')
 data=collections.defaultdict(dict);invalid=[];gaps=collections.Counter();records=[]
 for j in ledger:
  step=read(root/'steps'/(j['key']+'.json'));out=step['output']
  expected={f['id'] for f in book['features'] if f['dimension']==j['dimension']}
  if step['key']!=j['key'] or set(out['answers'])!=expected:raise RuntimeError('Step ID/feature coverage mismatch')
  for fid,values in out['answers'].items():
   val,issues=assess_answer(features[fid],values)
   if issues:invalid.append({**j,'feature':fid,'values':values,'issues':issues})
   else:data[j['text_id'],fid][j['repeat']]=val
   if fid in out['menu_gaps']:gaps[j['text_id'],fid]+=1
   records.append({'text_id':j['text_id'],'repeat':j['repeat'],'feature':fid,'values':values,'valid':not issues,'menu_gap':fid in out['menu_gaps']})
 by_language={}; feature_reports=[]; provisional={}; undefined=[]
 for language in ('English','French','Chinese','pooled'):
  tids=[tid for tid,m in meta.items() if language=='pooled' or m['language']==language]
  totals=[];alphas=[];kept=[]
  for fid,f in features.items():
   units=[data[tid,fid] for tid in tids];metric=agreement(units);totals+=units
   valid=sum(len(u) for u in units);expected=len(tids)*policy['repeats'];invalid_rate=1-valid/expected;gap_rate=sum(gaps[tid,fid] for tid in tids)/expected
   # Repeat zero supplies one observation/text for degeneracy; repeats are not independent texts.
   first=collections.Counter(u[0] for u in units if 0 in u);dom=max(first.values())/sum(first.values()) if first else None
   reasons=[]
   if invalid_rate>policy['invalid_answer_rate_threshold']:reasons.append('invalid_answers_above_2_percent')
   if gap_rate>policy['menu_gap_rate_threshold']:reasons.append('menu_gaps_above_2_percent')
   if metric['nominal_alpha'] is None:reasons.append('alpha_undefined_review')
   elif metric['nominal_alpha']<policy['feature_alpha_threshold']:reasons.append('alpha_below_0_8')
   else:alphas.append(metric['nominal_alpha'])
   if metric['nominal_alpha'] is not None and metric['nominal_alpha']<policy['feature_alpha_threshold']:alphas.append(metric['nominal_alpha'])
   if not reasons:kept.append(fid)
   secondary=None
   if f['type']=='multiselect':
    expanded=[{repeat:int(o['value'] in val) for repeat,val in u.items()} for u in units for o in f['options']]
    secondary=agreement(expanded)
   feature_reports.append({'language':language,'feature_id':fid,**metric,'invalid_rate':invalid_rate,'menu_gap_rate':gap_rate,'first_repeat_modal_share':dom,'degeneracy_flag_only':dom is not None and dom>=policy['degeneracy_threshold'],'provisional_reasons':reasons,'multiselect_indicator_secondary':secondary})
  pooled_metric=agreement(totals)
  by_language[language]={**pooled_metric,'texts':len(tids),'macro_feature_alpha':sum(alphas)/len(alphas) if alphas else None,'features_with_defined_alpha':len(alphas),'provisional_eligible_features':len(kept),'pooled_alpha_meets_0_8':pooled_metric['nominal_alpha'] is not None and pooled_metric['nominal_alpha']>=.8,'caution':'Pooled alpha can conceal feature-specific failures; source labels not used for filtering.'}
  provisional[language]=kept
 cohort_metrics={}
 for language,cohort in sorted({(m['language'],m['cohort']) for m in meta.values()}):
  tids=[tid for tid,m in meta.items() if (m['language'],m['cohort'])==(language,cohort)]
  cohort_metrics[language+'/'+cohort]={'texts':len(tids),**agreement([data[tid,fid] for tid in tids for fid in features])}
 with (root/'feature_answers.jsonl').open('w',encoding='utf-8') as handle:
  for rec in records:handle.write(json.dumps(rec,ensure_ascii=False)+'\n')
 rt.atomic(root/'invalid_answers.json',invalid);rt.atomic(root/'feature_reliability.json',feature_reports)
 result={'status':'calibration_complete_not_human_validated','calls':len(ledger),'text_count':len(meta),'feature_count':len(features),'answer_records':len(records),'invalid_answer_records':len(invalid),'menu_gap_records':sum(gaps.values()),'by_language':by_language,'by_language_cohort_diagnostic':cohort_metrics,'policy':policy,'format_sensitivity_complete':False,'human_validated':False,'degeneracy_exclusion_finalized':False}
 rt.atomic(root/'calibration_report.json',result)
 rt.atomic(root/'calibrated_rubric_v1.json',{'status':'provisional_calibration_selection_requires_review','original_features':book['features'],'eligible_feature_ids_by_language':provisional,'decisions':'feature_reliability.json','original_rubric_unchanged':True,'full_validation_complete':False})
 lines=['# Calibration results','',f"{len(meta)} texts, {policy['repeats']} repeats, {len(features)} features, {len(ledger)} calls.",f'Invalid answer records: {len(invalid)}; menu-gap flags: {sum(gaps.values())}.','', '| Language | Alpha | Exact agreement | Macro feature alpha | Provisionally eligible |','|---|---:|---:|---:|---:|']
 def fmt(x):return 'undefined' if x is None else f'{x:.4f}'
 for l,m in by_language.items():lines.append(f'| {l} | {fmt(m["nominal_alpha"])} | {fmt(m["pairwise_exact"])} | {fmt(m["macro_feature_alpha"])} | {m["provisional_eligible_features"]} |')
 lines+=['','Undefined alpha is not a pass. Degeneracy is flagged, not finalized from this small sample.','Language-specific eligibility uses source-blind fixed rules; do not optimize against human/AI separation.','Feature-level details: feature_reliability.json. Formatting and human validation remain incomplete.']
 (root/'calibration_report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 return result
