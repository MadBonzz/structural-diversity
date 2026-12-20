import collections,json
import exploration_360 as e
e.configure()
report=e.status();bylang=collections.defaultdict(collections.Counter);missing=[];duplicates=[]
for row in e.selected_rows():
 folder=e.RUN/'works'/row['work_id'];bf=folder/'brief.json'
 b=e.read(bf) if bf.exists() else {}
 usable=bool(b.get('commission') and b.get('brief',{}).get('source_usable') and b.get('fingerprint')==e.v.fingerprint(row))
 bylang[row['language']]['briefs']+=usable
 gf=folder/'cohere_generated.json'
 if gf.exists():
  g=e.read(gf);rec=g['api_record'];complete=rec['output']['completion_status']=='complete' and bool(rec['output']['text'].strip())
  if complete:
   bylang[row['language']]['aya']+=1
   if not usable:missing.append(row['work_id'])
   bylang[row['language']]['recovered_saved']+=rec.get('parser_revision')=='explicit_text_field_quote_repair_v3'
assert not missing
result={'by_language':{k:dict(v) for k,v in bylang.items()},'aya_without_usable_brief':missing,'all_aya_outputs_have_matching_briefs':not missing,'total_briefs':report['saved_usable_briefs'],'total_aya':report['complete_api_mirror_texts']['cohere']}
e.atomic(e.RUN/'diagnostics/brief_mirror_count_audit.json',result)
print(json.dumps(result))
