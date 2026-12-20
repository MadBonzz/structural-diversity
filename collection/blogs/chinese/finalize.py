from pathlib import Path
import json,hashlib,re
root=Path(__file__).parent
selected=['拾月','Fatesinger','李迟','道貌岸然','Huli','蘇益賢','Jesse','吳國裕','顏志龍','罗磊']
manifest=[];allrows=[];audit=[]
for p in root.glob('*/manifest.json'):
 m=json.loads(p.read_text(encoding='utf8'));m['folder']=p.parent.name;m['selected_for_core']=m['author'] in selected
 rows=[json.loads(x) for x in (p.parent/'texts.jsonl').read_text(encoding='utf8').split('\n') if x]
 if m['selected_for_core']:
  keep=[]
  for r in rows:
   if m['author']=='Fatesinger' and 'WP-Douban' in r['title']:
    m['exclusions'].append({'url':r['url'],'reason':'article contains explicit2026 plugin update despite old publication date'});continue
   if m['author']=='吳國裕':r['text']=r['text'].split('\n本文同步發表於：')[0].rstrip()
   r['text_sha256']=hashlib.sha256(r['text'].encode()).hexdigest()
   r['date_evidence']+='; current page only, historical body snapshot unavailable'
   keep.append(r)
  rows=keep
  assert len(rows)>=30,(m['author'],len(rows))
  for r in [rows[0],rows[len(rows)//2]]:
   audit.append({'author':m['author'],'url':r['url'],'title':r['title'],'publication_date':r['publication_date'],'body_start':r['text'][:200],'body_end':r['text'][-200:],'review':'two-post spotcheck readable narrative/instructional body, no explicit guest/repost attribution observed; global originality not certified'})
  assert all(r['publication_date']<'2022-11-30' for r in rows)
  (p.parent/'texts.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
  allrows+=rows
 m['accepted_count']=len(rows);m['meets_30']=len(rows)>=30
 if m['author']=='王傳':m['core_exclusion_reason']='many photography tour/class announcements; older feed publication dates attached to explicitly2024/2023 reused titles; narrative subset not verified to meet30'
 manifest.append(m)
(root/'texts.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in allrows),encoding='utf8')
(root/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
(root/'audit.json').write_text(json.dumps({'frozen_core':selected,'selection_reason':'accessible individual archives meeting30 pre-cutoff metadata dates, mixed personal/occupational registers, reserve substituted for promotion-heavy mutable photography archive','total':len(allrows),'authors':len(selected),'spotcheck_posts':audit,'warnings':['All publication dates current-site claims, not historical snapshots or proof of noAI.','Image-heavy posts preserve captions and text only; image contents not transcribed.','Code/math survive as original HTML text where present; equations rendered as images are not transcribed.','Attribution remains blog-level evidence; all rows require full manual single-authorship/originality review.','JSONL parser must split newline not all Unicode line separators.']},ensure_ascii=False,indent=2),encoding='utf8')
print(len(allrows),len(selected))
