from common import *
from lxml import html
import subprocess,json,re,collections,concurrent.futures
rows=json.loads((ROOT/'data/programmer_audit.json').read_text())
accounts=sorted(set(r['account'] for r in rows))
def profile(user):
    url='https://api.github.com/users/'+user
    try:
        p=json.loads(fetch(url));return {'account':user,'profile_name':p.get('name') or '', 'profile_url':'https://github.com/'+user,'profile_evidence_url':url,'account_created_at':p.get('created_at'),'public_repos_now':p.get('public_repos')}
    except Exception as e:return {'account':user,'profile_name':'','profile_url':'https://github.com/'+user,'error':str(e)}
profiles=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
    for r in ex.map(profile,accounts):profiles.append(r)
(ROOT/'data/programmer_profiles.json').write_text(json.dumps(profiles,ensure_ascii=False,indent=2))
byuser={r['account']:r for r in profiles}
norm=lambda s:re.sub(r'[^a-z0-9]','',s.lower())
langmap={'.py':'Python','.js':'JavaScript','.ts':'TypeScript','.go':'Go','.rs':'Rust','.c':'C','.h':'C/C++','.cpp':'C++','.cc':'C++','.java':'Java','.rb':'Ruby','.cs':'C#','.php':'PHP','.swift':'Swift','.m':'Objective-C','.lua':'Lua','.sh':'Shell','.el':'Emacs Lisp','.clj':'Clojure','.hs':'Haskell','.ml':'OCaml','.scala':'Scala','.kt':'Kotlin','.zig':'Zig','.erl':'Erlang','.ex':'Elixir','.html':'HTML','.css':'CSS'}
for r in rows:
    r.update({k:v for k,v in byuser[r['account']].items() if k!='error'})
    if r['status']!='pre2022_git_history_verified':continue
    p=ROOT/'source'/'git-histories'/r['account']/r['repo'].split('/')[-1]
    log=subprocess.check_output(['git','-C',str(p),'log','--all','--no-merges','--before=2022-01-01T00:00:00Z','--format=%aN%x1f%aI%x1f%cI'],text=True,errors='replace')
    counts=collections.Counter()
    for line in log.splitlines():
        fs=line.split('\x1f')
        if len(fs)!=3 or fs[1][:10]>='2022-01-01' or fs[2][:10]>='2022-01-01':continue
        if re.search(r'\[bot\]|dependabot|greenkeeper|renovate|snyk-bot|github-actions|travis-ci',fs[0],re.I):continue
        counts[fs[0]]+=1
    if counts:
        dom,n=counts.most_common(1)[0];r['dominant_nonbot_git_author']=dom;r['dominant_nonbot_fraction']=round(n/sum(counts.values()),4);r['nonbot_author_names']=len(counts);r['nonbot_commits']=sum(counts.values())
        matches=norm(dom) in {norm(r['account']),norm(r.get('profile_name',''))}
        r['dominant_name_matches_profile']=matches
        r['individual_attribution_status']='dominant commit-name matches account/profile; self-reported metadata' if matches else 'needs alias/individual attribution review'
        r['screening_recommendation']='priority_candidate' if matches and r['dominant_nonbot_fraction']>=.8 and r['nonbot_commits']>=5 else 'collaboration_or_alias_review'
    files=subprocess.check_output(['git','-C',str(p),'ls-tree','-r','--name-only',r['last_pre2022_sha']],text=True,errors='replace').splitlines()
    langs=collections.Counter(langmap[Path(f).suffix.lower()] for f in files if Path(f).suffix.lower() in langmap)
    r['source_language_file_counts']=json.dumps(langs.most_common(6));r['primary_source_language']=langs.most_common(1)[0][0] if langs else ''
    r['snapshot_file_count']=len(files)
(ROOT/'data/programmer_enriched.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
print('enriched',len(rows),'priority',sum(r.get('screening_recommendation')=='priority_candidate' for r in rows),flush=True)
