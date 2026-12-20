"""Screen and reconstruct historical JavaScript, with full Git blob checks."""
from pathlib import Path
from collections import Counter,defaultdict
import sys,hashlib,csv,json,lzma,re,datetime as dt
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/'replay_lab'))
from restore import ARCH,CUTOFF,blob,patch

def load(path):return json.loads(Path(path).read_text(encoding='utf8'))
def save(path,data):
    path=Path(path);path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def sha(s):
    if not isinstance(s,bytes):s=s.encode('utf8')
    return hashlib.sha256(s).hexdigest()
def table(path,rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
def catalogue():
    return list(csv.DictReader((ARCH/'repository_versions.csv').open(encoding='utf-8-sig')))
def history(repo):
    data=load(ARCH/'repositories'/(repo.replace('/','__')+'.json'))
    return [c for c in data['commits'] if c['on_default_first_parent']]
def short(name):
    if '/' in name:return name
    names=[r['repo']for r in catalogue()if r['repo'].endswith('/'+name)]
    if len(names)!=1:raise KeyError((name,names))
    return names[0]
def show(names,limit=10):
    for name in names.split():
        name=short(name)
        cs=history(name)
        print(name, ' '.join(str(i)+':'+c['message'].split('\n')[0][:40] for i,c in [(i,c)for i,c in enumerate(cs)if c['source_files']][:limit]))
def screen():
    rows=[]
    for r in catalogue():
        if r['primary_source_language']!='JavaScript':continue
        name=r['repo']
        cs=history(name)
        changes=[(i,c) for i,c in enumerate(cs)if c['source_files']]
        paths=Counter(f for _,c in changes for f in c['source_files'] if f.endswith('.js'))
        rows.append(dict(repo=name,author=r['dominant_nonbot_git_author'],changes=len(changes),
            versions=r['inferred_version_count'],repeated_source=paths.most_common(1)[0][0] if paths else '',
            edits=max(paths.values(),default=0),initial_lines=changes[0][1]['added_source_code_lines'] if changes else ''))
    table(BASE/'screen.csv',rows)
    return rows
if __name__=='__main__':
    print(len(screen()),'JavaScript projects screened')

def recover(repo,file,indices):
    repo=short(repo); cs=history(repo)
    raw=lzma.open(ARCH/'raw_diffs'/(repo.replace('/','__')+'.gitlog.xz'),'rb').read()
    entries={e[:40].decode():e for e in re.split(rb'\x1e(?=[0-9a-f]{40}\x00)',raw)[1:]}
    s=None; out=[];auth=Counter();changes=[]
    for i,c in enumerate(cs[:max(indices)+1]):
        assert c['parents'][:1]==([cs[i-1]['sha']] if i else [])
        assert all(dt.datetime.fromisoformat(c[k])<CUTOFF for k in ('author_date','committer_date'))
        if file in c['files']:
            if len(c['parents'])>1:raise ValueError('merge touches module '+str(i))
            p=entries[c['sha']]
            parts=[part for part in re.split(rb'(?m)^diff --git ',p)[1:] if part.split(b'\n',1)[0]==f'a/{file} b/{file}'.encode()]
            assert len(parts)==1,(repo,file,i,len(parts))
            if b'\nindex ' in parts[0]:
                s=patch(s,parts[0])
                auth[c['git_author']]+=1
                assert not re.search('(?im)^co-authored-by:',c['message'])
                changes.append(dict(index=i,sha=c['sha'],author=c['git_author'],subject=c['message'].splitlines()[0]))
        if i in indices:
            assert s and changes,(i,repo,file)
            out.append(dict(repo=repo,file=file,index=i,authors=dict(auth),commit=c['sha'],date=c['committer_date'],
                url='https://github.com/'+repo+'/commit/'+c['sha'],blob=blob(s),edits=changes,code=s.decode('utf8')))
            changes=[]
    assert len(out)==len(indices)
    return out
def parse(line):
    name,idx,*file=line.split()
    return name,file[0] if file else 'index.js',list(map(int,idx.split(',')))
def inspect(spec,detail=0):
    for line in spec.strip().splitlines():
        if not line.strip():continue
        try:
            stages=recover(*parse(line))
            print(line,stages[-1]['authors'], [len(x['code'])for x in stages],sorted(set(k for v in stages for k in re.findall(r"""require\s*\(\s*['"]([^'"]+)""",v['code']))))
            if detail:
                import difflib
                prev=''
                for v in stages:
                    src=re.sub(r'/\*.*?\*/','',v['code'],flags=re.S)
                    src='\n'.join(x.strip() for x in src.splitlines() if x.strip() and not x.strip().startswith('//'))
                    if detail==2 and v!=stages[-1]:continue
                    if not prev:print(src)
                    else:print('\n'.join(s for s in difflib.unified_diff(prev.splitlines(),src.splitlines(),n=0) if s.startswith('+') and s!='+++ '))
                    prev=src
        except Exception as e:print('ERROR',line,type(e).__name__,str(e)[:80])
