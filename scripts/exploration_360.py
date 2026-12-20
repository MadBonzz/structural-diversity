"""Capped 120/language exploratory continuation; legacy 450 run stays paused."""
from __future__ import annotations
import argparse,collections,concurrent.futures,hashlib,json,os,shutil,sqlite3,subprocess,sys,threading,time
from pathlib import Path
import v2_generation as v
import dual_pipeline as d
import resilient_queue as q
from worker_runtime import atomic,now,WorkerInfrastructureError
ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT/'analysis_v2_run'
RUN=ROOT/'analysis_exploration_360'
VERSION='detailed_brief_exploration_360_v1'
SEED='cap120_each_20261013'
LANGUAGES=('English','French','Chinese')
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rank(s):return hashlib.sha256((SEED+'|'+s).encode()).hexdigest()
def original_rows():
    rows,checksum=v.corpus();m=read(OLD/'corpus/generation_sample.json')
    if checksum!=m['canonical_file_sha256']:raise RuntimeError('Canonical corpus changed')
    return v.sampling.validate_sample(m,rows,m['corpus_hash']),checksum
def selected_rows():
    rows,checksum=original_rows();m=read(RUN/'corpus/generation_sample.json')
    if checksum!=m['canonical_file_sha256']:raise RuntimeError('Exploratory corpus changed')
    ids=m['work_ids'];byid={r['work_id']:r for r in rows}
    if len(ids)!=360 or len(set(ids))!=360 or not set(ids)<=byid.keys():raise RuntimeError('Invalid 360 manifest')
    selected=[byid[i] for i in ids]
    if collections.Counter(r['language'] for r in selected)!={l:120 for l in LANGUAGES}:raise RuntimeError('Language cap violated')
    if len({(r['language'],r['author']) for r in selected})!=90:raise RuntimeError('Author coverage violated')
    if m['source_hashes']!={r['work_id']:r['text_sha256'] for r in selected}:raise RuntimeError('Source hashes changed')
    return selected
def configure():
    # Preserve generation identity: same source, brief/mirror prompts and models as the saved run.
    d.RUN=RUN;d.p.RUN=RUN;d.VERSION=v.VERSION;d.selected_rows=selected_rows;d.fingerprint=v.fingerprint;d.legacy_pair=lambda row:None
    v.RUN=RUN;v.selected_rows=selected_rows;v.configure=configure;v.status=status
    import generation_recovery
    generation_recovery.install(sys.modules[__name__])
def prepare():
    if (RUN/'corpus/generation_sample.json').exists():return status()
    if not (OLD/'pause.request').exists():raise RuntimeError('Legacy run must stay paused')
    rows,checksum=original_rows();anchors=[];available=[]
    olddb=sqlite3.connect('file:'+str(OLD/'queue.sqlite3')+'?mode=ro',uri=True);olddb.row_factory=sqlite3.Row
    taskmap={r['id']:dict(r) for r in olddb.execute('SELECT * FROM tasks')}
    for r in rows:
        path=OLD/'works'/r['work_id']/'brief.json'
        if path.exists():
            b=read(path)
            if b.get('fingerprint')==v.fingerprint(r) and b['brief'].get('source_usable') and b.get('commission'):anchors.append(r)
        elif taskmap[r['work_id']+'/brief']['state'] in ('pending','retry','running'):
            available.append(r)
    if collections.Counter(r['language'] for r in anchors)!={'English':111,'French':118,'Chinese':119}:
        raise RuntimeError('Starting checkpoint changed; inspect rather than silently changing selection')
    chosen=list(anchors);added=[]
    counts=collections.Counter((r['language'],r['author']) for r in anchors)
    for lang in LANGUAGES:
        for _ in range(120-sum(r['language']==lang for r in chosen)):
            candidates=[r for r in available if r['language']==lang and r['work_id'] not in {x['work_id'] for x in chosen}]
            candidate=min(candidates,key=lambda r:(counts[(r['language'],r['author'])],rank(r['work_id'])))
            chosen.append(candidate);added.append(candidate);counts[(candidate['language'],candidate['author'])]+=1
    chosen.sort(key=lambda r:(LANGUAGES.index(r['language']),rank(r['work_id'])))
    assert len(chosen)==360
    ids={r['work_id'] for r in chosen};RUN.mkdir(parents=True,exist_ok=True)
    manifest={'version':VERSION,'created':now(),'canonical_file_sha256':checksum,'work_ids':[r['work_id'] for r in chosen],
      'source_hashes':{r['work_id']:r['text_sha256'] for r in chosen},'retained_saved_briefs':[r['work_id'] for r in anchors],
      'new_brief_work_ids':[r['work_id'] for r in added],'per_language':{l:120 for l in LANGUAGES},'authors':90,
      'selection_rule':'Retain all 348 usable saved commissions irrespective of audit/mirror outcomes; fill 9 EN, 2 FR, 1 ZH from uncompleted original sample, prioritizing underrepresented authors then fixed hash.',
      'selection_bias':'Completion-based retention; explicitly exploratory, not a representative confirmatory sample.',
      'discovery_scope':'All 360 groups; retain incomplete-source groups and disclose coverage. No selection on desired contrasts.',
      'role':'exploratory detailed-brief condition; exclude these source texts and duplicates from final confirmatory analysis'}
    # Copy only checkpoint artifacts, preserving provenance and invalid-output dispositions.
    ledger=[]
    for r in chosen:
        source=OLD/'works'/r['work_id'];dest=RUN/'works'/r['work_id'];dest.mkdir(parents=True,exist_ok=True)
        files=[]
        if source.exists():
            for p in source.glob('*.json'):
                shutil.copy2(p,dest/p.name);files.append({'name':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
        ledger.append({'work_id':r['work_id'],'source_directory':str(source.relative_to(ROOT)),'files':files})
    newdb=sqlite3.connect(RUN/'queue.sqlite3');olddb.backup(newdb);olddb.close()
    for task in list(newdb.execute('SELECT id,work FROM tasks')):
        if task[1] not in ids:newdb.execute('DELETE FROM tasks WHERE id=?',(task[0],))
    newdb.execute("UPDATE tasks SET state='pending',error='Recovered user-stopped attempt' WHERE state='running'")
    newdb.commit();newdb.close()
    atomic(RUN/'corpus/reuse_ledger.json',ledger)
    atomic(RUN/'corpus/generation_sample.json',manifest)
    d.p.write_csv(RUN/'corpus/generation_sample.csv',[{k:r[k] for k in ('work_id','language','author','cohort','genre','length_count','length_unit','text_sha256')} for r in chosen])
    atomic(RUN/'protocol.json',{'version':VERSION,'brief_model':'gpt-6.1-sol','mirror_models':v.api.MODELS,
      'brief_target':360,'mirror_target':1080,'new_briefs_requested':12,'independent_provider_queues':True,
      'brief_design':'Existing detailed-brief protocol retained only for this exploratory condition',
      'discovery_groups':360,'generation_before_discovery':True,'mirror_failures':'Preserved; no quality-driven regeneration or sample replacement',
      'final_analysis_generation_authorized':False,'future_final_briefs':'Separate version: one compact paragraph, paper-aligned instructions; record multilingual adaptations',
      'exclusion_rule':'All discovery source texts and near-duplicates excluded from confirmatory measurement; shared authors preclude unseen-author validation',
      'pause_file':str((RUN/'pause.request').relative_to(ROOT))})
    return status()
def status():
    configure();rows=selected_rows();perlang={l:collections.Counter() for l in LANGUAGES}
    for r in rows:
        folder=RUN/'works'/r['work_id'];fp=v.fingerprint(r);c=perlang[r['language']]
        p=folder/'brief.json'
        if p.exists():
            b=read(p)
            if b.get('fingerprint')==fp and b['brief'].get('source_usable') and b.get('commission'):
                c['briefs']+=1;c['passing_brief_audits']+=b.get('audit',{}).get('verdict')=='pass'
        for provider in v.api.MODELS:
            p=folder/(provider+'_generated.json')
            if p.exists():
                g=read(p)
                if g.get('fingerprint')==fp:
                    out=g['api_record']['output'];c[provider+'_responses']+=1
                    c[provider]+=out.get('completion_status')=='complete' and bool(out.get('text','').strip())
    result={'updated':now(),'scope':'detailed-brief exploration only','expected_texts':360,'by_language':{l:dict(c) for l,c in perlang.items()},
      'saved_usable_briefs':sum(c['briefs'] for c in perlang.values()),'passing_brief_audits':sum(c['passing_brief_audits'] for c in perlang.values()),
      'complete_api_mirror_texts':{p:sum(c[p] for c in perlang.values()) for p in v.api.MODELS},
      'complete_generation_coverage':all(c['briefs']==120 and all(c[p]==120 for p in ('groq','cohere')) for c in perlang.values())}
    atomic(RUN/'status.json',result)
    execution=read(RUN/'active_launch.json') if (RUN/'active_launch.json').exists() else {}
    lines=['# Exploratory 360-text run','', 'Updated: '+result['updated'],'', 'Runner state: '+execution.get('state','not_launched'),'','This condition uses the existing detailed briefs. It is not an exact paper replication and is excluded from final confirmatory analysis.','',
      '| Language | Briefs / 120 | GPT-OSS / 120 | Gemma / 120 | Aya / 120 |','|---|---:|---:|---:|---:|']
    for l,c in perlang.items():lines.append(f"| {l} | {c['briefs']} | {c['groq']} | {c['gemini']} | {c['cohere']} |")
    lines+=['','Targets: 360 briefs and 720 active-provider mirrors (Groq + Cohere). Gemma is paused; its 51 saved outputs are supplementary. Counts include verified checkpoint reuse and offline JSON recovery. Bounded retries preserve primary attempts in history and mark replacement outputs as not first-shot.','',
      'Rubric discovery is deferred; only brief and mirror generation is enabled. See live_status.json.','']
    if execution.get('state','').startswith('finished'):
        outstanding={p:360-result['complete_api_mirror_texts'][p] for p in ('groq','cohere')}
        lines+=['Run has ended; no automatic retry is pending. Missing complete outputs: '+', '.join(p+' '+str(n) for p,n in outstanding.items())+'. Saved cannot-complete responses are dispositions, not completed mirrors.','']
    # Once rubric discovery starts, its live writer owns the user-facing progress.
    if not (RUN/'rubric_paper_v1/live_status.json').exists():
        (RUN/'progress.md').write_text('\n'.join(lines),encoding='utf-8')
        (ROOT/'progress.md').write_text('\n'.join(lines),encoding='utf-8')
    return result
def run():
    configure()
    import generation_recovery
    generation_recovery.run(sys.modules[__name__])
def watchdog():
    configure();d.p.RUN=RUN/'watchdog'
    with d.p.RunLock():
        for attempt in range(4):
            if (RUN/'pause.request').exists():return
            stamp=now().replace(':','-')
            with (RUN/(stamp+'.stdout.log')).open('w',encoding='utf-8') as out,(RUN/(stamp+'.stderr.log')).open('w',encoding='utf-8') as err:
                child=subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'run'],cwd=ROOT,stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                start=time.time()
                while child.poll() is None:
                    heartbeat=start
                    try:
                        live=read(RUN/'live_status.json')
                        if live.get('pid')==child.pid:heartbeat=live.get('heartbeat_unix',start)
                    except (OSError,ValueError):pass
                    atomic(RUN/'active_launch.json',{'state':'running','watchdog_pid':os.getpid(),'child_pid':child.pid,'heartbeat':now(),'restart_number':attempt})
                    if time.time()-max(start,heartbeat)>180:
                        subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));break
                    time.sleep(5)
                code=child.wait()
            if code==0:
                atomic(RUN/'active_launch.json',{'state':read(RUN/'supervisor.json')['state'],'watchdog_pid':os.getpid(),'child_pid':child.pid,'exit_code':code,'heartbeat':now()});return
            time.sleep(min(30,5*2**attempt))
        atomic(RUN/'active_launch.json',{'state':'stopped_after_repeated_internal_failure','heartbeat':now()})
def launch():
    prepare()
    if (RUN/'pause.request').exists():raise RuntimeError('Explicit resume required')
    with (RUN/'watchdog.stdout.log').open('a',encoding='utf-8') as out,(RUN/'watchdog.stderr.log').open('a',encoding='utf-8') as err:
        child=subprocess.Popen([sys.executable,'-u',str(Path(__file__).resolve()),'watchdog'],cwd=ROOT,stdout=out,stderr=err,stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
    atomic(RUN/'launch_request.json',{'pid':child.pid,'at':now()})
    print(json.dumps({'watchdog_pid':child.pid,'run_root':str(RUN.relative_to(ROOT))}))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('command',choices=('prepare','status','run','watchdog','launch'));args=a.parse_args()
    result=globals()[args.command]()
    if result is not None:print(json.dumps(result))
