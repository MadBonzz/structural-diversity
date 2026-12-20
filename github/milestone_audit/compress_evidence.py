#!/usr/bin/env python3
"""Losslessly recompress full git diff evidence and refresh the single ZIP."""
import pathlib,gzip,lzma,hashlib,concurrent.futures,json,csv,zipfile,subprocess
ROOT=pathlib.Path(__file__).resolve().parent;OUT=ROOT/'deliverables';P=OUT/'human_breadth_dataset.zip'
PREFIX='human_breadth_dataset/'
def compress(p):
 raw=gzip.open(p,'rb').read();dest=p.with_suffix('.xz')
 if not dest.exists():dest.write_bytes(lzma.compress(raw,preset=6))
 assert hashlib.sha256(lzma.open(dest,'rb').read()).digest()==hashlib.sha256(raw).digest()
 return dest
files=sorted((ROOT/'raw_diffs').glob('*.gz'))
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
 for i,p in enumerate(ex.map(compress,files),1):
  if i%50==0:print('lossless recompression',i,'/',len(files),flush=True)
csvpath=OUT/'commit_classifications.csv'
# Evidence references are the only CSV values that change.
data=csvpath.read_text(encoding='utf-8-sig');csvpath.write_text(data.replace('.gitlog.gz','.gitlog.xz'),encoding='utf-8-sig')
csv.field_size_limit(20_000_000)
assert sum(1 for _ in csv.DictReader(csvpath.open(encoding='utf-8-sig')))==json.loads((OUT/'audit_statistics.json').read_text())['commits_examined']
readme=OUT/'README.md';readme.write_text(readme.read_text().replace('compressed with gzip','compressed with XZ (or gzip in intermediate checkpoints)'))
stage=ROOT/'compressed_package_update';stage.mkdir(exist_ok=True)
with zipfile.ZipFile(P) as z:
 checks=json.loads(z.read(PREFIX+'checksums.json'))
 remove=[n for n in z.namelist() if '/raw_diffs/' in n and n.endswith('.gz')]
updates={PREFIX+'github/milestone_audit/commit_classifications.csv':csvpath,PREFIX+'github/milestone_audit/README.md':readme,PREFIX+'docs/github_milestone_audit.md':readme}
for name in ['audit_histories.py','finish_audit.py','compress_evidence.py']:
 updates[PREFIX+'github/milestone_audit/'+name]=ROOT/name
for f in (ROOT/'raw_diffs').glob('*.xz'):updates[PREFIX+'github/milestone_audit/raw_diffs/'+f.name]=f
for n in remove:checks.pop(n[len(PREFIX):],None)
for n,src in updates.items():
 dst=stage/n;dst.parent.mkdir(parents=True,exist_ok=True);b=src.read_bytes();dst.write_bytes(b)
 checks[n[len(PREFIX):]]={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
manifest=PREFIX+'checksums.json';dst=stage/manifest;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_text(json.dumps(checks,ensure_ascii=False,indent=2))
subprocess.run(['zip','-q','-d',str(P),*remove],check=True)
subprocess.run(['zip','-q',str(P),*updates,manifest],cwd=stage,check=True)
with zipfile.ZipFile(P) as z:
 assert z.testzip() is None
 assert len(z.namelist())==len(set(z.namelist()))
 assert not any('/raw_diffs/' in n and n.endswith('.gz') for n in z.namelist())
 checks=json.loads(z.read(manifest));assert len(checks)==len(z.infolist())-1
 for n,m in checks.items():
  b=z.read(PREFIX+n);assert len(b)==m['bytes'] and hashlib.sha256(b).hexdigest()==m['sha256']
print(json.dumps({'file':str(P),'bytes':P.stat().st_size,'diff_streams_losslessly_recompressed':len(files),'integrity':'passed'}),flush=True)
