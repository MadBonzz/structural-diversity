"""Independently verify the saved release and point documentation at v2."""
import csv,json,re,hashlib,zipfile,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'corpus_v2'
csv.field_size_limit(20000000)
def digest(data):return hashlib.sha256(data).hexdigest()
def readcsv(path):
 with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def main():
 rows=readcsv(OUT/'human_texts.csv')
 assert len(rows)==2700
 assert collections.Counter(x['language'] for x in rows)==dict(English=900,French=900,Chinese=900)
 counts=collections.Counter((x['language'],x['author']) for x in rows)
 assert len(counts)==90 and set(counts.values())=={30}
 assert len({x['work_id'] for x in rows})==2700
 for r in rows:
  assert digest(r['text'].encode('utf8'))==r['text_sha256']
  n=sum('\u3400'<=c<='\u9fff' for c in r['text']) if r['language']=='Chinese' else len(re.findall(r"\b[\w]+(?:['\u2019-][\w]+)*\b",r['text']))
  assert n==int(r['length_count']) and 500<=n<=3500
  if r['cohort']=='blog_extension':assert r['publication_date'] and r['publication_date']<'2022-11-30'
 for lang in ['English','French','Chinese']:
  subset=readcsv(OUT/(lang.lower()+'_texts.csv'));assert subset==[r for r in rows if r['language']==lang]
 for name,checksum in json.loads((OUT/'checksums.json').read_text(encoding='utf8')).items():assert digest((OUT/name).read_bytes())==checksum
 manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf8'))
 archive=ROOT/manifest['legacy_archive'];assert digest(archive.read_bytes())==manifest['legacy_archive_sha256']
 for path in [archive,OUT/'corpus_v2_release.zip']:
  with zipfile.ZipFile(path) as z:assert z.testzip() is None
 assert (ROOT/'analysis_api_run/pause.request').exists()
 assert (ROOT/'analysis_run/stop_after_batch.request').exists()
 pointer=dict(dataset_version=manifest['dataset_version'],canonical_table='corpus_v2/human_texts.csv',canonical_table_sha256=digest((OUT/'human_texts.csv').read_bytes()),manifest='corpus_v2/manifest.json',generation_state='paused',legacy_corpus='analysis_run/corpus/expanded_human_texts.csv')
 (ROOT/'active_corpus.json').write_text(json.dumps(pointer,indent=2)+'\n',encoding='utf8')
 intro="""# Active corpus: length-constrained v2

The current human-text corpus has **2,700 texts from 90 authors**: 30 authors and 900 texts per language, exactly 30 texts per author.

| Language | Length limit per complete text | Bloggers | Historical literary authors |
|---|---|---:|---:|
| English | 500–3,500 words | 24 | 6 |
| French | 500–3,500 words | 14 | 16 |
| Chinese | 500–3,500 Han characters | 15 | 15 |

- [Corpus README and methodology](corpus_v2/README.md)
- [Canonical full-text CSV](corpus_v2/human_texts.csv), [author list and counts](corpus_v2/author_coverage.csv), [release ZIP](corpus_v2/corpus_v2_release.zip)
- [Validation](corpus_v2/validation.json), [frozen manifest](corpus_v2/manifest.json), [active corpus pointer](active_corpus.json)
- [Preserved older corpus ZIP](archives/corpus_before_length_filter_20261012T163107Z.zip) — 7,326 files; archive integrity verified. Original files also remain in place.

Literary texts include stories, sketches, essays and criticism; they are not all fiction. Selection uses a fixed seed with ten texts from each author's three length groups. New blog posts have original publication dates before 30 November 2022. Automated validation and targeted source checks are complete; remaining manual attribution/transcription/genre review flags are preserved.

**Brief, mirror and rubric runs remain paused.** Their older manifests and outputs belong to the previous corpus. They must not be treated as selections from v2.

---

"""
 readme=ROOT/'README.md';old=readme.read_text(encoding='utf8')
 if not old.startswith('# Active corpus: length-constrained v2'):
  old=old.replace('# Expanded active study','# Legacy expanded study (superseded by v2)',1).replace('The active study now contains','The previous expanded study contains',1)
  readme.write_text(intro+old,encoding='utf8')
 goal=ROOT/'goal.md';old=goal.read_text(encoding='utf8')
 note="""# Paused: legacy generation plan

The active human corpus is now [length-constrained v2](corpus_v2/README.md): 2,700 texts, 90 authors, 30 texts each. See [active_corpus.json](active_corpus.json).

**Do not execute the legacy plan below against v2.** Generation remains stopped. Its 450-text selection and previous model outputs refer to the older corpus. A future run must explicitly create and freeze a new v2 selection; no automatic migration or generation is authorized by the corpus-rebuild task.

The previous plan is preserved below for reference.

---

"""
 if not old.startswith('# Paused: legacy generation plan'):goal.write_text(note+old,encoding='utf8')
 print(json.dumps({'verified_texts':len(rows),'authors':len(counts),'legacy_zip_crc':'passed','release_zip_crc':'passed','active_pointer':'active_corpus.json','generation':'paused'}))
if __name__=='__main__':main()
