"""Local repository screen. Never check out a tree or run a package."""
from pathlib import Path
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import sys, os, datetime as dt, lzma, re, json, itertools
ROOT=Path(__file__).resolve().parent
WAVE=ROOT.parent/'code_expansion'
PILOT=ROOT.parent/'code_study'
sys.path[:0]=[str(WAVE),str(PILOT)]
import harvest as h
from corpus import load,table,history,catalogue,ARCH,patch,blob,sha,CUTOFF
CACHE=ROOT/'screen'
ZERO='0'*40
EXCLUDE=re.compile(r'seedrandom|prng|randombytes|xorshift|xor128|credential|crypt|secure|token|hash|cipher|sha\d|password|server|session|^jwt|cookie-signature|(?:^|/)auth(?:/|$)|signatur|keygen',re.I)

def marker(repo):return repo.lower().replace('/','__')
def key(repo):return 'Q'+sha('repo3|'+repo.lower())[:12]
def okay(repo,path):
    return h.eligible_path(path) and not EXCLUDE.search(repo+'/'+path)
def people(name,msg,mail=''):
    pairs=[(name,mail)]+re.findall(r'(?im)^co-authored-by:\s*([^<\n]+?)\s*<([^>\n]+)>',msg)
    who={}
    if len(re.findall(r'(?im)^co-authored-by:',msg))!=len(pairs)-1:return {}
    for person,email in pairs:
        person=person.strip()
        if not h.norm(person) or re.search(r'\[bot\]|dependabot|^unknown$|^root$|^user$|^github$|renovate|^admin$|^anonymous$|^bot$',person,re.I):return {}
        who[person]=sha(email.lower().strip()) if email else ''
    return who

def thin(items,n):
    return items if len(items)<=n else [items[round(i*(len(items)-1)/(n-1))] for i in range(n)]

def snapshots(repo,path,seq,fetch):
    seen=set();rows=[]
    # Sample evenly, retaining the first ten usable changes for short early sequences.
    seq=seq[:10]+thin(seq[10:],38)
    for (i,c,date,title,oid,names,emails),raw in zip(seq,fetch(seq),strict=True):
        if raw is None:continue
        assert blob(raw)==oid
        if len(raw)>12500:continue
        try:code=raw.decode('utf8')
        except UnicodeDecodeError:continue
        if not h.okay(code) or '<%=' in code:continue
        fp=sha(re.sub(r'/\*.*?\*/|//[^\n]*|\s+','',code,flags=re.S))
        if fp in seen:continue
        seen.add(fp)
        rows.append(dict(**h.stage(repo,i,c,date,title,oid,code),authors=names,emails=emails))
    if len(rows)>=3:return {'repo':repo,'file':path,'stages':thin(rows,16)}

def local_git(repo):
    folder=WAVE/'sources'/marker(repo)
    def git(*args,**kw):
        return h.git(folder,'-c','safe.directory='+folder.resolve().as_posix(),*args,timeout=90,**kw)
    tip=git('rev-parse','refs/heads/archive').decode().strip()
    # Every mainline commit is kept for the overlap check. Date filter applies to snapshots.
    log=git('log','--first-parent','--reverse','--format=%H%x00%P%x00%an%x00%aI%x00%cI%x00%ae',tip)
    hist=[];commits=[];past=False
    for line in log.decode('utf8','replace').strip('\r\n').split('\n'):
        c,parents,name,a,d,email=line.split('\0')
        commits.append(c)
        if max(map(dt.datetime.fromisoformat,(a,d)))>=CUTOFF:past=True
        if not past:hist.append((c,parents.split(),name,d,email))
    if len(hist)<3 or EXCLUDE.search(repo+'/'):return [],commits
    stream=git('log','--reverse','--first-parent','--diff-merges=first-parent','--no-renames','--root',
               '--raw','--no-abbrev','--format=@@%H%x00%B%x00',hist[-1][0],'--','*.js')
    paths=defaultdict(list)
    by_sha={r[0]:i for i,r in enumerate(hist)}
    for row in re.split(rb'(?m)^@@(?=[0-9a-f]{40}\x00)',stream)[1:]:
        c,msg,meta=row.split(b'\0',2)
        i=by_sha[c.decode()]
        _,parents,name,date,email=hist[i]
        msg=msg.decode('utf8','replace')
        who=people(name,msg,email) if len(parents)<=1 else {}
        for line in meta.splitlines():
            if not line.startswith(b':') or b'\t' not in line:continue
            fields,path=line.split(b'\t',1)
            path=path.decode('utf8','replace')
            if not okay(repo,path):continue
            _,mode,before,after,kind=fields.decode().split()
            paths[path].append((i,before,after,who if mode in ('100644','100755') and kind in ('A','M') else {},msg.partition('\n')[0]))
    def fetch(seq):
        buf=git('cat-file','--batch',data=''.join(r[4]+'\n' for r in seq).encode())
        pos=0
        for r in seq:
            end=buf.index(b'\n',pos)
            oid,kind,n=buf[pos:end].split()
            assert kind==b'blob' and oid.decode()==r[4]
            yield buf[end+1:end+1+int(n)]
            pos=end+2+int(n)
        assert pos==len(buf)
    modules=[]
    for path,changes in sorted(paths.items(),key=lambda t:(-len(t[1]),len(t[0]),t[0])):
        if len(changes)<3:break
        prior=ZERO;seq=[];names=Counter();mails=set()
        for i,before,after,who,title in changes:
            if before!=prior or not who:break
            prior=after
            names.update(who.keys());mails.update(v for v in who.values() if v)
            seq.append((i,hist[i][0],hist[i][3],title,after,dict(names),sorted(mails)))
        if len(seq)<3:continue
        rec=snapshots(repo,path,seq,fetch)
        if rec:modules.append(rec)
        if len(modules)>=6:break
    return modules,commits

def archived(repo):
    rows=history(repo)
    commits=[c['sha'] for c in rows]
    counts=Counter(f for c in rows for f in c['source_files'] if okay(repo,f))
    if max(counts.values(),default=0)<3:return [],commits
    raw=lzma.open(ARCH/'raw_diffs'/(repo.replace('/','__')+'.gitlog.xz'),'rb').read()
    index={s[:40].decode():s for s in re.split(rb'\x1e(?=[0-9a-f]{40}\x00)',raw)[1:]}
    modules=[]
    for path,n in sorted(counts.items(),key=lambda t:(-t[1],len(t[0]),t[0])):
        if n<3:break
        src=None;files={};seq=[];names=Counter()
        for i,c in enumerate(rows):
            if c['parents'][:1]!=([commits[i-1]] if i else []):break
            if max(dt.datetime.fromisoformat(c[k]) for k in ('author_date','committer_date'))>=CUTOFF:break
            if path not in c['files']:continue
            who=people(c['git_author'],c['message'])
            if not who or len(c['parents'])>1:break
            parts=[p for p in re.split(rb'(?m)^diff --git ',index.get(c['sha'],b''))[1:]
                   if p.partition(b'\n')[0]==f'a/{path} b/{path}'.encode()]
            if len(parts)!=1 or b'\nindex ' not in parts[0]:break
            try:src=patch(src,parts[0])
            except (AssertionError,AttributeError,IndexError,ValueError):break
            if src is None:break
            names.update(who.keys());oid=blob(src);files[oid]=src
            seq.append((i,c['sha'],c['committer_date'],c['message'].partition('\n')[0],oid,dict(names),[]))
        if len(seq)<3:continue
        rec=snapshots(repo,path,seq,lambda items:(files[row[4]] for row in items))
        if rec:modules.append(rec)
        if len(modules)>=6:break
    return modules,commits

def cache(repo,source):
    path=CACHE/source/(marker(repo)+'.json')
    if not path.exists():
        mods,commits=(local_git if source=='git' else archived)(repo)
        h.save(path,dict(repo=repo,source=source,modules=mods,commits=commits))
    return load(path)

def collect():
    assert __debug__
    git=[s for s in (WAVE/'candidates.txt').read_text().split() if (WAVE/'sources'/marker(s)/'refs/heads/archive').exists()]
    old=[a['repo']for a in catalogue() if a['primary_source_language']=='JavaScript']
    items=sorted(set((r,'git') for r in git)|set((r,'archive') for r in old))
    with ThreadPoolExecutor(5) as pool:
        tasks={pool.submit(cache,*r):r for r in items}
        for i,job in enumerate(as_completed(tasks),1):
            try:job.result()
            except Exception as e:print(tasks[job],type(e).__name__,str(e)[:120],flush=True);raise
            if i%32==0 or i==len(tasks):print('Local histories',i,'/',len(tasks),flush=True)
    h.save(CACHE/'inputs.json',items)
if __name__=='__main__':collect()
