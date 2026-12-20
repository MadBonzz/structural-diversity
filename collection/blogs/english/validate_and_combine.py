import json,hashlib,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parent
required=['author','language','language_code','title','text','url','publication_date','date_evidence','attribution_evidence_url','genre','rights','rights_url','source_html_sha256','text_sha256','retrieved_on','manual_review_status','eligibility_status']
rows=[];summaries=[];errors=[];raw_by_hash={}
for p in (ROOT/'raw').glob('*.metadata.json'):
    m=json.loads(p.read_text(encoding='utf8'));raw_by_hash[m['sha256']]=p.with_name(p.name.replace('.metadata.json','.response'))
for p in sorted(ROOT.glob('*/summary.json')):
    s=json.loads(p.read_text(encoding='utf8'));summaries.append(s)
    if not s.get('meets_30'):continue
    target=p.parent/'texts.jsonl'; local=[]
    for line in target.read_text(encoding='utf8').splitlines():
        r=json.loads(line)
        r['body_version_warning']='Current source response; early original publication date does not certify this body was unchanged before cutoff'
        if '\ufffd' in r['text']:r['extraction_quality_flags']=['U+FFFD replacement character present in extracted/source text; review needed']
        local.append(r);rows.append(r)
        if any(k not in r for k in required):errors.append('missing fields '+r['url'])
        if r['publication_date']>='2022-11-30':errors.append('cutoff '+r['url'])
        if len(r['publication_date'])==7 and r['publication_date']>='2022-11':errors.append('month ambiguity '+r['url'])
        if hashlib.sha256(r['text'].encode()).hexdigest()!=r['text_sha256']:errors.append('text hash '+r['url'])
        if r['source_html_sha256'] not in raw_by_hash:errors.append('missing raw '+r['url'])
    target.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in local),encoding='utf8')
for h in set(r['source_html_sha256'] for r in rows):
    if h in raw_by_hash and hashlib.sha256(raw_by_hash[h].read_bytes()).hexdigest()!=h:errors.append('raw hash '+h)
counts=collections.Counter(r['author'] for r in rows)
if len(set(r['text_sha256'] for r in rows))!=len(rows):errors.append('duplicate extracted text')
(ROOT/'texts.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
report={'authors':summaries,'qualifying_author_count':len(counts),'author_counts':dict(counts),'total_texts':len(rows),'validation_errors':errors,'structural_validation_passed':not errors,'numerical_target_met':len(counts)==10 and min(counts.values(),default=0)>=30,'manual_review_complete':False,'date_cutoff_exclusive':'2022-11-30','current_body_pre_cutoff_snapshot_verified':False,'rights':'unknown; private analysis; not cleared for redistribution','source_format_note':'source_html_sha256 hashes actual raw response: HTML or original-site WordPress JSON, as identified in source_format','sampling_limitations':'Max40 chronological evenly spaced eligible texts. HTML inventory inspections bounded400 evenly spaced URL candidates, WP first100pages of100posts dateascending; not necessarily exhaustive archives.'}
(ROOT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:report[k] for k in ['qualifying_author_count','author_counts','total_texts','structural_validation_passed','numerical_target_met','validation_errors']},ensure_ascii=True))

from statistics import median
lines=['# Supplemental English blogger collection','',f"Collected {len(rows)} complete extracted posts from {len(counts)} qualifying authors. Numerical target met: {report['numerical_target_met']}. Structural integrity checks passed: {not errors}. Full manual certification remains pending.",'', '| Author | Selected | Discovered / inspected | Eligible | Excluded | Selected publication range | Median words |','|---|---:|---:|---:|---:|---|---:|']
for s in summaries:
    rr=[r for r in rows if r['author']==s['author']]
    bounds=(min(r['publication_date'] for r in rr)+' to '+max(r['publication_date'] for r in rr)) if rr else 'No qualifying sample'
    med=int(median([len(r['text'].split()) for r in rr])) if rr else 0
    lines.append(f"| {s['author']} | {len(rr)} | {s['discovered_posts']} | {s['eligible_before_sampling']} | {s['exclusions']} | {bounds} | {med} |")
lines.extend(['','Sources are original personal sites. Each selected record includes original URL, publication-date evidence, attribution link, retrieval time, raw-response SHA-256 and body SHA-256. Raw responses and HTTP headers are preserved in `raw/`; inventory and exclusion files remain in author folders.','', 'The selection policy chooses at most 40 eligible posts evenly through chronological order. HTML discovery is bounded to 400 evenly spaced URL candidates; WordPress discovery is bounded to 100 pages of 100 posts. These samples are not necessarily representative of all writing by an author. John Cook uses metadata author alias John, resolved with his official about page. Seth Godin is a marketing entrepreneur and nonfiction author.','', 'Dates are original publication evidence, not immutable historical-body evidence: current pages can include later edits. Rights remain unknown; no public redistribution permission is inferred. All records require further manual authorship, independence, genre, code/math and transcription review. One identified Chopra poem and exact duplicate bodies were removed; multipart Nanda extraction was corrected after spot checks.','', 'See `candidate_manifest.json`, `README.md`, `summary.json` and the collector for policy details.'])
(ROOT/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
