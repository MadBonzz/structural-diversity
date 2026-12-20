"""Read-only Git history collection. Never checks out a file, runs npm or executes a project."""
import re,sys,hashlib,json,os,subprocess,datetime,collections,itertools,concurrent.futures,argparse
import contextlib,tempfile,time,signal
from pathlib import Path
BASE=Path(__file__).resolve().parent
PILOT=BASE.parent/'code_study'
def load(file):return json.loads(file.read_text(encoding='utf8'))
def save(file,data):
    file.parent.mkdir(parents=True,exist_ok=True)
    tmp=file.with_suffix('.'+str(os.getpid())+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=1,allow_nan=False)+'\n',encoding='utf8')
    os.replace(tmp,file)
def digest(data):return hashlib.sha256(data if isinstance(data,bytes) else data.encode()).hexdigest()
def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def norm(x):return ''.join(ch for ch in x.lower() if ch.isalnum())
refs=load(PILOT/'references.json')
OLD={norm(k)for r in refs.values()for s in r['stages']for k in s['authors']}
OLD.update(norm(k)for k in 'tj,visionmedia,feross,creationix,jashkenas,titus wormer,dominictarr,mafintosh,isaac z schlueter,isaac schlueter,sindresorhus,chjj,wooorm,isaacs,skeeto,mitsuhiko,isaac z. schlueter,substack demo'.split(','))
REPOS={s['repo'].lower()for r in refs.values()for s in r['stages']}
def author_ok(name):
    n=norm(name)
    return len(n)>=3 and n not in OLD and not re.search(r'(?i)bot\]|dependabot|^unknown$|^root$|^user$|^github$|renovate|^admin$|^anonymous$',name)
def eligible_path(file):
    return (re.fullmatch(r'[A-Za-z0-9_./-]+\.js',file) and not file.startswith(('-', '/')) and
        not re.search(r'(?i)(?:^|/)(?:dist|demo|example|test|fixtures?|coverage|build|generated|vendor|bin|docs?|perf|assets|benchmark|node_modules|spec|\.)(?:s?\/|[-_.])|\.min\.|bundle|webpack|polyfill|gulpfile|gruntfile|crypto|hash|cipher|xss|password|login|token|encrypt|keygen|signature|digest|credentials|prng|pbkdf|hmac|secure|security|(?:^|/)sha\d+',file))
def okay(s):
    return (85<=len(s)<=9500 and not s.startswith('#!') and
        re.search(r'\b(?:module\.exports|exports\.)',s) and re.search(r'\bfunction\b|=>',s) and
        not re.search(r'\b(?:import\s|eval\s*\(|require\s*\(|fetch\s*\(|new Function|child_process|globalThis\.process|process\.binding|WebSocket|XMLHttpRequest|setInterval|location\.href|new Worker|document\.|navigator\.|process\.env)|\b(?:encrypt|decrypt|ciphertext|cryptographic|password|sha256|sha1|sha512|md5|ecdsa)\b',s,re.I)
        and max(map(len,s.splitlines()),default=0)<750)
def pool_path(repo):return BASE/'pool'/(repo.replace('/','__')+'.json')
def prune(stages):
    # Thin large sets deterministically. Commit subjects and tests never decide selection by provider success.
    if len(stages)<=10:return stages
    return [stages[round(i*(len(stages)-1)/9)] for i in range(10)]
def target(repo,file,name,rows,method):
    return dict(repo=repo,file=file,author=name,group=norm(name),method=method,stages=prune(rows))
def stage(repo,i,sha,date,subject,oid,code):
    assert re.fullmatch('[0-9a-f]{40}',sha) and blob(code.encode())==oid
    return dict(index=i,commit=sha,date=date,subject=subject[:180],blob=oid,code=code,
                url=f'https://github.com/{repo}/commit/{sha}')
def env():
    return dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never',GIT_CONFIG_NOSYSTEM='1',
                GIT_CONFIG_GLOBAL=os.devnull,GIT_ALLOW_PROTOCOL='https',GIT_OPTIONAL_LOCKS='0')
@contextlib.contextmanager
def fetch_process(cmd,err):
    if os.name!='nt':
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=err,
                              env=env(),start_new_session=True)
        try:yield proc
        finally:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGKILL)
                with contextlib.suppress(subprocess.TimeoutExpired):proc.wait(timeout=3)
        return
    # Group only our fetch and its descendants in a private Windows job. Do not
    # launch Git until the waiting helper has been assigned to that job.
    import ctypes
    from ctypes import wintypes as w
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateJobObjectW
    create.argtypes=[w.LPVOID,w.LPCWSTR];create.restype=w.HANDLE
    assign=kernel.AssignProcessToJobObject
    assign.argtypes=[w.HANDLE,w.HANDLE];assign.restype=w.BOOL
    end=kernel.TerminateJobObject
    end.argtypes=[w.HANDLE,w.UINT];end.restype=w.BOOL
    close=kernel.CloseHandle
    close.argtypes=[w.HANDLE];close.restype=w.BOOL
    job=create(None,None)
    if not job:raise ctypes.WinError(ctypes.get_last_error())
    proc=None
    helper=("import subprocess,sys\n"
            "if sys.stdin.buffer.read(1)!=b'1':sys.exit(125)\n"
            "sys.exit(subprocess.call(sys.argv[1:],stdin=subprocess.DEVNULL))")
    try:
        proc=subprocess.Popen([sys.executable,'-I','-B','-c',helper,*cmd],stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,stderr=err,env=env(),creationflags=subprocess.CREATE_NO_WINDOW)
        if not assign(job,int(proc._handle)):raise ctypes.WinError(ctypes.get_last_error())
        proc.stdin.write(b'1')
        proc.stdin.close()
        yield proc
    finally:
        if proc is not None:
            if not proc.stdin.closed:
                with contextlib.suppress(OSError):proc.stdin.close()
            if proc.poll() is None:
                end(job,1)
                with contextlib.suppress(subprocess.TimeoutExpired):proc.wait(timeout=3)
        close(job)
def bounded_fetch(cmd,timeout):
    # On Windows, run(timeout=...) kills the Git launcher but then drains its pipes.
    # git-remote-https and index-pack can keep those pipes open indefinitely.
    # Redirect to files, and stop only this fetch's process tree on timeout.
    with tempfile.TemporaryFile() as err:
        with fetch_process(cmd,err) as proc:
            proc.wait(timeout=timeout)
        err.seek(0)
        return subprocess.CompletedProcess(cmd,proc.returncode,b'',err.read(16000))
def git(folder,*args,timeout=40,data=None):
    cmd=['git','-c','credential.helper=','-c','protocol.file.allow=never','-c','core.hooksPath='+os.devnull,
        '-C',str(folder),*args]
    if args[0]=='fetch':
        p=bounded_fetch(cmd,timeout)
    else:
        p=subprocess.run(cmd,input=data,stdin=None if data is not None else subprocess.DEVNULL,
                         capture_output=True,env=env(),timeout=timeout)
    if p.returncode:
        if b'Could not resolve host' in p.stderr or b'Could not connect' in p.stderr or b'Failed to connect' in p.stderr:
            raise ConnectionError('GitHub connection unavailable')
        raise ValueError('git '+args[0]+' failed')
    return p.stdout
def candidates(repo,folder):
    # Full first-parent walk including merges. Reject a path if an unexamined merge or different author touches it.
    tip=git(folder,'rev-parse','refs/heads/archive').decode().strip()
    raw=git(folder,'log','--first-parent','--reverse','--format=%H%x00%P%x00%an%x00%aI%x00%cI%x00%s%x00%aE%x00%aN',tip)
    history=[]
    for line in raw.decode('utf8','replace').splitlines():
        parts=line.split('\0')
        if len(parts)!=8:raise ValueError('invalid metadata')
        sha,parents,name,a,c,subject,email,canonical=parts
        if max(datetime.datetime.fromisoformat(t).timestamp() for t in (a,c))>=1640995200:break
        history.append((sha,parents,name,c,subject,digest(email.strip().lower()),canonical))
    if len(history)<3:return []
    tree=git(folder,'log','--reverse','--first-parent','--diff-merges=first-parent','--no-renames','--root',
        '--raw','--no-abbrev','--format=@@%H%x00%B%x00',history[-1][0],'--','*.js')
    changes=collections.defaultdict(list)
    by_sha={r[0]:i for i,r in enumerate(history)}
    for entry in re.split(rb'(?m)^@@(?=[0-9a-f]{40}\x00)',tree)[1:]:
        sha,msg,rest=entry.split(b'\x00',2)
        index=by_sha[sha.decode()]
        for line in rest.splitlines():
            if not line.startswith(b':') or b'\t' not in line:continue
            meta,file=line.split(b'\t',1);file=file.decode('utf8','replace')
            if not eligible_path(file):continue
            a,b,prev,oid,mode=meta.decode().split()
            changes[file].append((index,prev,oid,b,mode,bool(re.search(rb'(?im)^co-authored-by:',msg))))
    result=[]
    for file,items in sorted(changes.items(),key=lambda x:(-len(x[1]),len(x[0]),x[0])):
        if len(items)<3 or len(result)>=5:continue
        _,_,name,_,_,email,_=history[items[0][0]]
        if not author_ok(name):continue
        seq=[];prior='0'*40;seen=set()
        for i,prev,oid,mode,status,coauthored in items[:140]:
            commit,parents,who,c,subject,mail,canonical=history[i]
            if (prev!=prior or len(parents.split())>1 or coauthored or name!=who or
                status not in ('M','A') or mode not in ('100644','100755')):break
            prior=oid
            seq.append((i,oid))
        if len(seq)<3:continue
        # Bound local reads per module without changing which developer is credited.
        if len(seq)>26:seq=[seq[round(i*(len(seq)-1)/25)] for i in range(26)]
        contents=git(folder,'cat-file','--batch',data=''.join(oid+'\n'for i,oid in seq).encode())
        rows=[]
        for i,oid in seq:
            head,rest=contents.split(b'\n',1);size=int(head.split()[-1])
            raw,contents=rest[:size],rest[size+1:]
            assert head.split()[0].decode()==oid and blob(raw)==oid
            if size>12500:continue
            try:code=raw.decode('utf8')
            except UnicodeDecodeError:continue
            if not okay(code):continue
            fp=digest(re.sub(r'/\*.*?\*/|//[^\n]*|\s+','',code,flags=re.S))
            if fp in seen:continue
            seen.add(fp)
            commit,_,_,c,subject,_,_=history[i]
            rows.append(stage(repo,i,commit,c,subject,oid,code))
        if len(rows)>=3:
            record=target(repo,file,name,rows,'git-first-parent')
            record.update(email_id=email,tip=tip)
            result.append(record)
    return result
def fetch(repo):
    file=pool_path(repo)
    if file.exists():return len(load(file))
    root=BASE/'sources'/repo.replace('/','__')
    if repo in REPOS:return 0
    if not re.fullmatch('[a-z0-9][a-z0-9._-]*/[a-z0-9_.-]+',repo):raise ValueError(repo)
    root.mkdir(exist_ok=True,parents=True)
    if not (root/'HEAD').exists():git(root,'init','--bare','--quiet')
    if not (root/'refs/heads/archive').exists():
        git(root,'fetch','--quiet','--no-tags','--no-recurse-submodules','https://github.com/'+repo+'.git',
            'HEAD:refs/heads/archive',timeout=120)
    pool=candidates(repo,root)
    save(file,pool)
    return len(pool)
def local():
    sys.path.insert(0,str(PILOT))
    from corpus import catalogue,history,recover
    for r in catalogue():
        repo=r['repo']
        if repo.lower() in REPOS or pool_path(repo).exists():continue
        entries=history(repo);paths=collections.defaultdict(list)
        for i,c in enumerate(entries):
            for f in c['source_files']:
                if eligible_path(f):paths[f].append(i)
        good=[]
        for f,ids in sorted(paths.items(),key=lambda x:-len(x[1])):
            if len(ids)<3:continue
            name=entries[ids[0]]['git_author']
            if not author_ok(name):continue
            ids=list(itertools.takewhile(lambda i:entries[i]['git_author']==name,ids))
            if len(ids)<3:continue
            try:vs=recover(repo,f,ids[:60])
            except (Exception,AssertionError):continue
            rows=[stage(repo,v['index'],v['commit'],v['date'],v['edits'][-1]['subject'],v['blob'],v['code'])for v in vs
                if len(v['authors'])==1 and okay(v['code'])]
            if len(rows)>=3:good.append(target(repo,f,name,rows,'local-first-parent'))
        if good:save(pool_path(repo),good)
def select():
    pool=[r for file in sorted((BASE/'pool').glob('*.json'))for r in load(file)]
    chosen=[];used=set();emails=set();projects=set();blobs=set()
    def key(x):return (-len(x['stages']),sum(len(s['code'])for s in x['stages'])/len(x['stages']),x['repo'],x['file'])
    for r in sorted(pool,key=key):
        name=r['group'];repo=r['repo'].lower();mail=r.get('email_id')
        if name in used or repo in projects or mail and mail in emails:continue
        if any(t['blob']in blobs for t in r['stages']):continue
        used.add(name);projects.add(repo);emails.add(mail);chosen.append(r);blobs.update(t['blob']for t in r['stages'])
    return sorted(chosen,key=lambda x:digest('expansion-v1|'+x['group']))
@contextlib.contextmanager
def collector_lock():
    with (BASE/'collector.lock').open('a+b') as f:
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:raise SystemExit('An expansion collector is already running.')
        yield

def active_downloads():
    packs=[]
    for path in (BASE/'sources').glob('*/objects/pack/tmp_pack_*'):
        try:st=path.stat()
        except FileNotFoundError:continue
        if time.time()-st.st_mtime<80:
            packs.append((path.parents[2].name.replace('__','/'),st.st_size))
    return packs

def collect_queue(queue,workers=4,heartbeat=15):
    error_file=BASE/'collection_errors.json'
    errors=load(error_file) if error_file.exists() else {}
    # Preserve definite failures across interruptions. A connection outage is resumable.
    errors={r:e for r,e in errors.items() if r in queue and not pool_path(r).exists()
            and not e.startswith('ConnectionError')}
    pending=collections.deque(r for r in queue if not pool_path(r).exists() and r not in errors)
    active={};resolved=len(queue)-len(pending);offline=0;last=time.monotonic()
    def progress():
        nonlocal last
        packs=dict(active_downloads())
        jobs=', '.join(f'{repo} {int(time.monotonic()-start)}s'+
            (f' {packs[repo]/1e6:.1f} MB' if repo in packs else '') for repo,start in active.values())
        print(f'Screened {resolved} of {len(queue)} | candidate groups {len(select())} | unavailable {len(errors)}',
              ('| active '+jobs) if jobs else '',flush=True)
        last=time.monotonic()
    progress()
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        while pending or active:
            while pending and len(active)<workers and offline<workers*2:
                r=pending.popleft()
                active[pool.submit(fetch,r)]=(r,time.monotonic())
            if not active:break
            done,_=concurrent.futures.wait(active,timeout=max(.05,heartbeat-(time.monotonic()-last)),
                                         return_when=concurrent.futures.FIRST_COMPLETED)
            for f in done:
                r,_=active.pop(f)
                try:
                    f.result()
                    offline=0
                except (ValueError,subprocess.TimeoutExpired,ConnectionError,AssertionError,OSError,KeyError)as ex:
                    offline=offline+1 if isinstance(ex,ConnectionError) else 0
                    errors[r]=(f'TimeoutExpired: {ex.timeout}s' if isinstance(ex,subprocess.TimeoutExpired)
                               else type(ex).__name__+': '+str(ex)[:90])
                    if isinstance(ex,subprocess.TimeoutExpired):print('Timed out:',r,flush=True)
                    save(error_file,errors)
                resolved+=1
            if resolved%8==0 or time.monotonic()-last>=heartbeat or not active:progress()
            if resolved%16==0 and len(select())>=110:pending.clear()
    save(error_file,errors)
    if offline>=workers*2 or any(v.startswith('ConnectionError')for v in errors.values()):
        raise SystemExit('Some connections failed. Resume harvest.py collect to retry those repositories.')
    save(BASE/'collection_complete.json',dict(screened=resolved,groups=len(select()),unavailable=len(errors)))

def harvest():
    with collector_lock():
        if (BASE/'collection_complete.json').exists():
            print('Collection already complete. Existing cohort preserved.')
            return
        collect_queue((BASE/'candidates.txt').read_text().split())
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['local','collect','status'])
    a=p.parse_args()
    if a.action=='local':local()
    if a.action=='collect':harvest()
    selected=select()
    print('Candidate developer groups',len(selected),'snapshots',sum(len(x['stages']) for x in selected))
