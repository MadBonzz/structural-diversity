"""Compute source-body token statistics without starting any experiment jobs.
Run: uv run --no-project --with tokenizers==0.23.3 --with jieba==0.42.1 python scripts/analyze_token_lengths.py
"""
import csv, hashlib, json, logging, re, statistics, urllib.request
from pathlib import Path
import jieba, tokenizers
from tokenizers import Tokenizer
import expanded_pipeline as corpus

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis_diagnostics/token_lengths'
WORD=re.compile(r"\b[\w]+(?:['\u2019-][\w]+)*\b")
MODELS=[
 dict(name='gemma-4-31b',repo='google/gemma-4-31B-it',revision='842da3794eaa0b77d5f08bae87a17459d91ff475'),
 dict(name='gpt-oss-120b',repo='openai/gpt-oss-120b',revision='b5c939de8f754692c1647ca79fbf85e8c1e70f8a'),
 dict(name='aya-expanse-32b',repo='CohereLabs/aya-expanse-32b',revision='b306ea27e360683b50c005d7fcbad6a242317910',
      download_repo='Orion-zhen/aya-expanse-32b-AWQ',download_revision='cb8fee441bede9f47a47d598d833756aa595d41f',
      official_tokenizer_git_oid='9d110643f20844db58b7abc7a618f5c0651bb73a',
      expected_sha256='c69a7ea6c0927dfac8c349186ebcf0466a4723c21cbdb2e850cf559f0bee92b8')]

def write_csv(path,rows):
 with path.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def load_tokenizer(spec):
 repo=spec.get('download_repo',spec['repo']);rev=spec.get('download_revision',spec['revision'])
 path=OUT/'tokenizers'/spec['name']/'tokenizer.json';path.parent.mkdir(parents=True,exist_ok=True)
 url=f'https://huggingface.co/{repo}/resolve/{rev}/tokenizer.json'
 if not path.exists():
  print('Downloading tokenizer data: '+spec['name'],flush=True)
  with urllib.request.urlopen(url,timeout=90) as response:data=response.read()
  json.loads(data);path.write_bytes(data)
 data=path.read_bytes();sha=hashlib.sha256(data).hexdigest()
 if spec.get('expected_sha256'):
  assert sha==spec['expected_sha256'],'Tokenizer SHA mismatch'
  pointer=f'version https://git-lfs.github.com/spec/v1\noid sha256:{sha}\nsize {len(data)}\n'.encode()
  oid=hashlib.sha1(f'blob {len(pointer)}\0'.encode()+pointer).hexdigest()
  assert oid==spec['official_tokenizer_git_oid'],'Official tokenizer pointer mismatch'
 spec.update(download_url=url,sha256=sha,bytes=len(data))
 tok=Tokenizer.from_file(str(path));tok.no_truncation();tok.no_padding()
 spec['vocabulary_size_with_added_tokens']=tok.get_vocab_size()
 return tok

def main():
 OUT.mkdir(parents=True,exist_ok=True)
 rows=corpus.rows_csv(ROOT/'analysis_run/corpus/expanded_human_texts.csv')
 manifest=corpus.read_json(ROOT/'analysis_run/corpus/manifest.json');corpus.verify_corpus(rows,manifest)
 sample=corpus.read_json(ROOT/'analysis_api_run/corpus/generation_sample.json');selected=set(sample['work_ids'])
 assert sample['corpus_hash']==manifest['corpus_hash']
 assert len(selected)==450 and selected<={r['work_id'] for r in rows}
 jieba.setLogLevel(logging.ERROR);segmenter=jieba.Tokenizer();segmenter.tmp_dir=str(OUT);segmenter.initialize()
 counts=[]
 for r in rows:
  t=r['text'];han=sum('\u3400'<=c<='\u9fff' for c in t)
  words=(sum(any(c.isalnum() for c in w) for w in segmenter.cut(t,HMM=True))
         if r['language']=='Chinese' else len(WORD.findall(t)))
  counts.append(dict(work_id=r['work_id'],author=r['author'],language=r['language'],cohort=r['cohort'],
                     selected=r['work_id'] in selected,source_sha256=r['text_sha256'],words=words,
                     han_characters=han,nonwhitespace_characters=sum(not c.isspace() for c in t)))
 print('Corpus verified; length denominators computed.',flush=True)
 for spec in MODELS:
  tok=load_tokenizer(spec);field=spec['name']+'_tokens'
  for start in range(0,len(rows),64):
   encoded=tok.encode_batch([r['text'] for r in rows[start:start+64]],add_special_tokens=False)
   for i,e in enumerate(encoded,start):counts[i][field]=len(e.ids)
   if start%1024==0:print(f'{spec["name"]}: {min(start+64,len(rows))}/{len(rows)}',flush=True)
  for lang in ['English','French','Chinese']:
   i=next(i for i,r in enumerate(rows) if r['language']==lang)
   assert counts[i][field]==len(tok.encode(rows[i]['text'],add_special_tokens=False).ids)
 summaries=[]
 for scope in ['selected','overall']:
  for lang in ['English','French','Chinese']:
   group=[r for r in counts if r['language']==lang and (scope=='overall' or r['selected'])]
   for spec in MODELS:
    field=spec['name']+'_tokens';lengths=[r[field] for r in group]
    q1,med,q3=statistics.quantiles(lengths,n=4,method='inclusive')
    summaries.append(dict(scope=scope,language=lang,model=spec['name'],n=len(group),
     q1=q1,median=med,q3=q3,iqr=q3-q1,minimum=min(lengths),maximum=max(lengths),total_tokens=sum(lengths),
     tokens_per_word=sum(lengths)/sum(r['words'] for r in group),
     tokens_per_han_character=(sum(lengths)/sum(r['han_characters'] for r in group) if lang=='Chinese' else None),
     tokens_per_nonwhitespace_character=sum(lengths)/sum(r['nonwhitespace_characters'] for r in group),
     above_4096=sum(x>4096 for x in lengths)))
 write_csv(OUT/'per_text.csv',counts);write_csv(OUT/'summary.csv',summaries)
 result=dict(corpus_hash=manifest['corpus_hash'],selection_hash=sample.get('selection_hash'),
  packages=dict(tokenizers=tokenizers.__version__,jieba=jieba.__version__),tokenizers=MODELS,summary=summaries,
  method=dict(input='Exact human source body; no truncation, prompt/chat template, or automatically added special tokens',
   quartiles='Linear inclusive interpolation (R type 7 / numpy default)',
   weighting='Each text once for quartiles; summed tokens / summed units for fertility',
   words_en_fr=WORD.pattern,words_zh='jieba default dictionary, HMM=True; keep segments with an alphanumeric character; provisional especially for classical Chinese',
   han='U+3400..U+9FFF, as in existing pipeline',
   fertility='Full-body tokens including punctuation/whitespace per counted word; practical corpus ratio, not isolated-word subword fertility',
   limitations='Nonparallel corpora; token counts do not establish equal semantic length; public checkpoint tokenizer may differ from hosted implementation'))
 (OUT/'results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
 print(json.dumps(summaries,indent=2),flush=True)

if __name__=='__main__':main()
