#!/usr/bin/env python3
"""Synchronize packaged manifests/scripts and exclude incidental temporary files."""
import pathlib,zipfile,json,hashlib,subprocess
ROOT=pathlib.Path(__file__).resolve().parent
P=ROOT/'deliverables/human_breadth_dataset.zip'
STAGE=ROOT/'package_metadata_update';STAGE.mkdir(exist_ok=True)
PREFIX='human_breadth_dataset/'
with zipfile.ZipFile(P) as z:
 checks=json.loads(z.read(PREFIX+'checksums.json'))
 bad=[i.filename for i in z.infolist() if '/milestone_audit/.' in i.filename]
 legacy=json.loads(z.read(PREFIX+'collection/output/file_manifest.json'))
 for entry in legacy:
  n=PREFIX+'collection/output/'+entry['file']
  if n in z.namelist():
   b=z.read(n);entry.update(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
updates={PREFIX+'collection/output/file_manifest.json':json.dumps(legacy,ensure_ascii=False,indent=2).encode(),PREFIX+'github/milestone_audit/finish_audit.py':(ROOT/'finish_audit.py').read_bytes(),PREFIX+'github/milestone_audit/repair_bundle.py':(ROOT/'repair_bundle.py').read_bytes()}
for n in bad:checks.pop(n[len(PREFIX):],None)
for n,b in updates.items():
 p=STAGE/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
 checks[n[len(PREFIX):]]={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
n=PREFIX+'checksums.json';p=STAGE/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(checks,ensure_ascii=False,indent=2))
if bad:subprocess.run(['zip','-q','-d',str(P),*bad],check=True)
subprocess.run(['zip','-q',str(P),*updates,n],cwd=STAGE,check=True)
with zipfile.ZipFile(P) as z:
 assert z.testzip() is None
 assert len(z.namelist())==len(set(z.namelist()))
 assert not any('/milestone_audit/.' in n for n in z.namelist())
 checks=json.loads(z.read(PREFIX+'checksums.json'))
 assert len(checks)==len(z.infolist())-1
 for n,m in checks.items():
  b=z.read(PREFIX+n);assert len(b)==m['bytes'] and hashlib.sha256(b).hexdigest()==m['sha256']
print(json.dumps({'zip':str(P),'bytes':P.stat().st_size,'members':len(checks)+1,'integrity':'passed'}))
