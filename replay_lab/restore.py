"""Reconstruct only selected modules. Reject missing patches, wrong blobs and mixed source attribution."""
from pathlib import Path
import hashlib, json, re, lzma, datetime as dt
BASE = Path(__file__).resolve().parent
ARCH = BASE.parent/"github/milestone_audit"
CUTOFF = dt.datetime(2022,1,1,tzinfo=dt.timezone.utc)
SPEC = {
 "A": ("feross/run-parallel", [0,18,22], ["index.js"]),
 "B": ("isaacs/yallist", [4,22,33], ["yallist.js","iterator.js"]),
 "C": ("dominictarr/observable", [0,10,18], ["index.js"]),
 "D": ("creationix/do", [1,8,11], ["lib/do.js"]),
 "E": ("sindresorhus/screenfull", [10,24,46], ["screenfull.js","src/screenfull.js"]),
 "F": ("skeeto/resurrect-js", [5,6,7], ["resurrect.js"]),
}

def blob(s):
    return hashlib.sha1(b"blob "+str(len(s)).encode()+b"\x00"+s).hexdigest() if s is not None else "0"*40

def patch(data,p):
    a,b=re.search(rb"(?m)^index ([0-9a-f]{40})\.\.([0-9a-f]{40})",p).groups()
    assert blob(data)==a.decode(), (blob(data),a)
    src=(data or b'').splitlines(keepends=True)
    out=[]; pos=0
    hunks=re.split(rb'(?m)^@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@[^\n]*\n',p)
    for i in range(1,len(hunks),2):
        start=max(int(hunks[i])-1,0)
        out.extend(src[pos:start]);pos=start
        hun=hunks[i+1].replace(b'\n\\ No newline at end of file\n',b'\x00\n')
        for line in hun.splitlines(keepends=True):
            if line[:1] not in (b' ',b'-',b'+'):continue
            item=line[1:].replace(b'\x00\n',b'')
            if line[:1]!=b'+':
                assert src[pos]==item,(pos,src[pos][:60],item[:60])
                pos+=1
            if line[:1]!=b'-':out.append(item)
    res=b''.join(out+src[pos:]) if int(b,16) else None
    assert blob(res)==b.decode(),(blob(res),b)
    return res

def restore(code):
    repo,indices,paths=SPEC[code]
    name=repo.replace('/','__')
    meta=json.loads((ARCH/'repositories'/(name+'.json')).read_text(encoding='utf8'))
    log=[x for x in meta['commits'] if x['on_default_first_parent']][:indices[-1]+1]
    raw=lzma.open(ARCH/'raw_diffs'/(name+'.gitlog.xz'),'rb').read()
    entries={p[:40].decode('ascii'):p for p in re.split(rb'\x1e(?=[0-9a-f]{40}\x00)',raw)[1:]}
    tree={}; authors=set(); changed=[]; manifests=[]
    for i,c in enumerate(log):
        assert c['parents'][:1]==([log[i-1]['sha']] if i else []), (repo,i,c["parents"])
        if len(c['parents'])>1:
            assert c['files']==['readme.md'] and code=='E' and i==32
        assert all(dt.datetime.fromisoformat(c[k])<CUTOFF for k in ('author_date','committer_date'))
        p=entries[c['sha']]
        for part in re.split(rb'(?m)^diff --git ',p)[1:]:
            first=part.split(b'\n')[0]
            if first==b"a/screenfull.js b/src/screenfull.js":
                assert b"similarity index 100%" in part
                tree["src/screenfull.js"]=tree.pop("screenfull.js")
                continue
            for f in paths:
                if first!=f'a/{f} b/{f}'.encode():continue
                tree[f]=patch(tree.get(f),part)
                if tree[f] is None:del tree[f]
                authors.add(c['git_author'])
                assert not re.search('(?im)^co-authored-by:',c['message'])
                if not changed or changed[-1]!=c['sha']:changed.append(c['sha'])
        if i not in indices:continue
        stage=indices.index(i)+1
        assert tree and len(authors)==1,(i,authors)
        dest=BASE/'reference'/code/str(stage)
        for f,content in tree.items():
            file=dest/f
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_bytes(content)
        assert {f.relative_to(dest).as_posix() for f in dest.rglob("*.js")}==tree.keys()
        manifests.append(dict(project=code,repo=repo,stage=stage,mainline_index=i,sha=c['sha'],
            date=c['committer_date'],author=next(iter(authors)),url=f"https://github.com/{repo}/commit/{c['sha']}",
            blobs={f:blob(s) for f,s in tree.items()},source_commits_since_previous=changed))
        changed=[]
    assert len(manifests)==len(indices)
    return manifests

if __name__=='__main__':
    log=[r for k in SPEC for r in restore(k)]
    (BASE/'history.json').write_text(json.dumps(log,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for c in log:
        print(c['project'],c['stage'],c['sha'][:9],c["date"][:10],list(c["blobs"]))
