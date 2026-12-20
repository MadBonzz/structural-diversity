from common import *
import json, subprocess, concurrent.futures, re, collections
inventory=json.loads((ROOT/'data/programmer_search.json').read_text())
selected=[]
for group in inventory:
    rs=(group.get('result') or {}).get('repositories',[])
    n=0
    for r in rs:
        name=r['name'].lower()
        if r.get('size',0)<5 or r.get('size',0)>15000:continue
        if re.search(r'awesome|dotfiles|\.github|\.github\.io|slides|talks|blog|tutorial|cookbook|interview|solutions|leetcode|resume|^test$|^docs$|^website$',name):continue
        r['account']=group['user'];selected.append(r);n+=1
        if n>=25:break
def audit(r):
    p=ROOT/'source'/'git-histories'/r['account']/r['name'];p.parent.mkdir(parents=True,exist_ok=True)
    out={'account':r['account'],'repo':r['repository_full_name'],'repository_url':r['display_url'],'size_kb':r['size'],'account_url':'https://github.com/'+r['account'],'ownership_evidence':'GitHub search: user:'+r['account']+' fork:false created:<2022-01-01','milestone_status':'not built or tested; working feature milestones not yet established'}
    try:
        if not p.exists():
            x=subprocess.run(['git','clone','--bare','--filter=blob:none','--quiet',r['clone_url'],str(p)],capture_output=True,timeout=150)
            if x.returncode: raise RuntimeError(x.stderr.decode()[:200])
        log=subprocess.check_output(['git','-C',str(p),'log','--all','--no-merges','--before=2022-01-01T00:00:00Z','--format=%H%x1f%aN%x1f%aI%x1f%cI%x1f%s'],text=True,errors='replace',timeout=50)
        commits=[]
        for line in log.splitlines():
            fields=line.split('\x1f',4)
            if len(fields)==5 and fields[2][:10]<'2022-01-01' and fields[3][:10]<'2022-01-01':commits.append(fields)
        if not commits:out['status']='no_pre2022_history';return out
        commits.sort(key=lambda c:c[2]);counts=collections.Counter(c[1] for c in commits);dom,n=counts.most_common(1)[0]
        features=[c for c in commits if re.search(r'\b(add|added|implement|support|introduce|feature)\b',c[4],re.I) and not re.search(r'\b(doc|docs|readme|test|tests|ci|typo)\b',c[4],re.I)]
        out.update(status='pre2022_git_history_verified',pre2022_nonmerge_commits=len(commits),distinct_git_author_names=len(counts),dominant_git_author=dom,dominant_author_fraction=round(n/len(commits),4),top_git_author_counts=json.dumps(counts.most_common(5)),first_pre2022_sha=commits[0][0],first_pre2022_author_date=commits[0][2],last_pre2022_sha=commits[-1][0],last_pre2022_author_date=commits[-1][2],first_commit_url=r['display_url']+'/commit/'+commits[0][0],last_commit_url=r['display_url']+'/commit/'+commits[-1][0],pre2022_snapshot_url=r['display_url']+'/tree/'+commits[-1][0],feature_message_candidates=len(features),feature_candidate_examples=json.dumps([{'sha':c[0],'date':c[2],'subject':c[4]} for c in features[:15]]),individual_attribution_status='dominant git name must be matched to account identity; ownership alone is insufficient')
    except Exception as e:out['status']='audit_failed';out['error']=str(e)
    return out
out=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
    for r in ex.map(audit,selected):
        out.append(r)
        if len(out)%20==0:
            (ROOT/'data/programmer_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print('histories',len(out),flush=True)
(ROOT/'data/programmer_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
print('done',len(out),collections.Counter(r['status'] for r in out),flush=True)
