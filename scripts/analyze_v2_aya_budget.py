"""Read-only Aya output-budget diagnostic for the frozen v2 sample."""
import csv, hashlib, json, statistics
from pathlib import Path
from tokenizers import Tokenizer
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis_diagnostics/v2_aya_output_budget'
csv.field_size_limit(20_000_000)
sample=json.loads((ROOT/'analysis_v2_run/corpus/generation_sample.json').read_text(encoding='utf-8-sig'))
ids=set(sample['work_ids'])
with (ROOT/'corpus_v2/human_texts.csv').open(encoding='utf-8-sig',newline='') as f:
    rows=[r for r in csv.DictReader(f) if r['work_id'] in ids]
assert len(rows)==len(ids)==450
path=ROOT/'analysis_diagnostics/token_lengths/tokenizers/aya-expanse-32b/tokenizer.json'
sha=hashlib.sha256(path.read_bytes()).hexdigest()
assert sha=='c69a7ea6c0927dfac8c349186ebcf0466a4723c21cbdb2e850cf559f0bee92b8'
tok=Tokenizer.from_file(str(path));tok.no_truncation();tok.no_padding()
counts=[]
for start in range(0,len(rows),32):
    batch=rows[start:start+32]
    for r,e in zip(batch,tok.encode_batch([r['text'] for r in batch],add_special_tokens=False)):
        counts.append(dict(work_id=r['work_id'],language=r['language'],author=r['author'],
            length_count=int(r['length_count']),length_unit=r['length_unit'],tokens=len(e.ids)))
summaries=[]
for lang in ['English','French','Chinese','Overall']:
    group=[r['tokens'] for r in counts if lang=='Overall' or r['language']==lang]
    q1,median,q3=statistics.quantiles(group,n=4,method='inclusive')
    summaries.append(dict(language=lang,n=len(group),q1=q1,median=median,q3=q3,
        maximum=max(group),above_4096=sum(x>4096 for x in group),
        above_4096_if_15_percent_longer=sum(x*1.15>4096 for x in group),
        minimum_acceptable_85_percent_above_4096=sum(x*.85>4096 for x in group)))
old=[]
with (ROOT/'analysis_diagnostics/token_lengths/summary.csv').open(encoding='utf-8-sig',newline='') as f:
    old=[r for r in csv.DictReader(f) if r['scope']=='selected' and r['model']=='aya-expanse-32b']
result=dict(tokenizer_sha256=sha,summary=summaries,old_sample_summary=old,
    caveat='Exact source-body counts with cached public Aya tokenizer; hosted tokenizer may differ. 15% and 85% scenarios assume unchanged token fertility and exclude output JSON overhead.')
OUT.mkdir(parents=True,exist_ok=True)
(OUT/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
with (OUT/'per_text.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(counts[0]));w.writeheader();w.writerows(counts)
print(json.dumps(result,indent=2))
