"""Export existing briefs for manual review; no inference or generation."""
import csv,json,hashlib,html
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis_v2_run/brief_review_samples'
csv.field_size_limit(20_000_000)
with (ROOT/'corpus_v2/human_texts.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
ids=set(json.loads((ROOT/'analysis_v2_run/corpus/generation_sample.json').read_text(encoding='utf-8-sig'))['work_ids'])
groups={}
for r in rows:
    p=ROOT/'analysis_v2_run/works'/r['work_id']/'brief.json'
    if r['work_id'] not in ids or not p.exists():continue
    b=json.loads(p.read_text(encoding='utf-8-sig'))
    if not b.get('commission'):continue
    category='blog' if 'blog' in r['cohort'].lower() else 'literary'
    groups.setdefault((r['language'],category),[]).append((r,b,p))
chosen=[]
for language in ['English','French','Chinese']:
    for category in ['blog','literary']:
        candidates=groups[(language,category)]
        # Deterministic selection among available completed commissions, independent of audit verdict.
        candidates.sort(key=lambda item:hashlib.sha256(('manual-review-20261013|'+item[0]['work_id']).encode()).hexdigest())
        chosen.append((language,category,*candidates[0]))
OUT.mkdir(parents=True,exist_ok=True)
cards=[];index=[];audits=[];manifest=[]
esc=lambda x:html.escape(str(x),quote=True)
for i,(language,category,r,b,p) in enumerate(chosen,1):
    base=f'{i:02d}_{language.lower()}_{category}'
    c=b['commission']
    brief=c['brief'];requirements=c.get('content_requirements',[])
    conditions=c.get('writing_conditions',{})
    uncertainties=b['brief'].get('uncertainties',[])
    heading=f"{i}. {language} / {category}: {r['author']} — {r['title']}"
    md=[f'# {heading}','',f"Source length: {r['length_count']} {r['length_unit']}",f"Source: {r['url']}",f"Saved artifact: {p.relative_to(ROOT).as_posix()}",'', '## Exact saved commission','',brief,'','### Content requirements','']
    md.extend(f'- {x}' for x in requirements)
    md+=['','### Writing conditions','','\x60\x60\x60json',json.dumps(conditions,ensure_ascii=False,indent=2),'\x60\x60\x60','',
         '## Brief uncertainties (not part of mirror commission)','']
    md.extend(f'- {x}' for x in uncertainties)
    md+=['','## Full human source','',r['text'],'']
    (OUT/(base+'.md')).write_text('\n'.join(md),encoding='utf-8')
    (OUT/(base+'_commission.json')).write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf-8')
    index.append(f"- [{heading}]({base}.md)")
    audits.append({'sample':base,'audit':b.get('audit'),'provenance':b.get('provenance'),'updated':b.get('updated')})
    manifest.append({'sample':base,'work_id':r['work_id'],'language':language,'category':category,'author':r['author'],'title':r['title'],'source_artifact':str(p.relative_to(ROOT)),'source_sha256':hashlib.sha256(r['text'].encode()).hexdigest(),'commission_sha256':hashlib.sha256(json.dumps(c,sort_keys=True,ensure_ascii=False).encode()).hexdigest()})
    items=''.join('<li>'+esc(x)+'</li>' for x in requirements)
    cards.append(f'<article id="s{i}"><h2>{esc(heading)}</h2><p>{esc(r["length_count"])} {esc(r["length_unit"])} · <a href="{esc(r["url"])}">Original source</a></p><h3>Exact saved commission</h3><p>{esc(brief)}</p><h3>Content requirements</h3><ul>{items}</ul><h3>Writing conditions</h3><pre>{esc(json.dumps(conditions,ensure_ascii=False,indent=2))}</pre><details><summary>Brief uncertainties (not sent in mirror commission)</summary><ul>{"".join("<li>"+esc(x)+"</li>" for x in uncertainties)}</ul></details><details><summary>Read full human source</summary><div class="source">{esc(r["text"])}</div></details></article>')
intro='Six existing saved commissions: one blog and one literary text per language. Selected deterministically by work-ID hash among available commissions, without filtering by audit verdict or rewriting the brief. This is a small convenience sample for inspection, not a quality estimate. Author and title are reviewer metadata, not additional mirror instructions. The exact commission is what mirror generation receives within its shared system prompt.'
readme=['# Saved brief review samples','',intro,'','Open index.html for a readable view with expandable full sources. Each Markdown file also contains the complete source and commission. Automated audit results are separate in automated_audits.json.','',
        'For review: Does the brief preserve the main content? Does it invent facts? Does it prescribe the original ordering, framing, or style? Could a writer complete the commission without seeing the original?','']+index+['']
(OUT/'README.md').write_text('\n'.join(readme),encoding='utf-8')
(OUT/'automated_audits.json').write_text(json.dumps(audits,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
page='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Saved brief review samples</title><style>body{font:17px/1.65 system-ui,sans-serif;max-width:1000px;margin:36px auto;padding:0 24px;color:#17222c;background:#f7f8fa}article{background:white;padding:24px;margin:28px 0;border:1px solid #d7dee5;border-radius:10px}h1,h2,h3{line-height:1.3}li{margin:10px 0}pre,.source{white-space:pre-wrap;overflow-wrap:anywhere}pre{font-size:14px;background:#f0f3f6;padding:16px}summary{cursor:pointer;font-weight:600;padding:14px 0}.source{border-top:1px solid #ddd;padding-top:20px}a{color:#155aa0}</style><h1>Saved brief review samples</h1><p>'+esc(intro)+'</p><p>Review content coverage, unsupported details, and whether requirements constrain the original structure or style. Automated audits are saved separately.</p>'+''.join(cards)+'</html>'
(OUT/'index.html').write_text(page,encoding='utf-8')
assert len(chosen)==6
print(json.dumps([{'sample':m['sample'],'author':m['author'],'title':m['title']} for m in manifest],ensure_ascii=True,indent=2))
