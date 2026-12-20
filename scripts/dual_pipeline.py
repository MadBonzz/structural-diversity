"""Fresh Sol briefs/judges and two stateless API mirrors for a frozen 450-text sample."""
from __future__ import annotations
import argparse,collections,concurrent.futures,json,threading,time
from pathlib import Path
import expanded_pipeline as p
import sampling
from worker_runtime import execute_job,WorkerDataError,WorkerInfrastructureError,atomic,digest,now,validate_output
from api_mirror_runtime import generate,MODELS,ApiBlocked
ROOT=p.ROOT;RUN=ROOT/'analysis_api_run';LEGACY=ROOT/'analysis_run';VERSION='dual_450_v1';STOP=threading.Event();PRINT_LOCK=threading.Lock()

def prepare():
    rows=p.rows_csv(LEGACY/'corpus/expanded_human_texts.csv');cm=p.read_json(LEGACY/'corpus/manifest.json');p.verify_corpus(rows,cm)
    byid={r['work_id']:r for r in rows};anchors=[];legacy=[]
    for f in sorted((LEGACY/'works').glob('*/summary.json')):
        s=p.read_json(f);r=byid.get(s.get('work_id'))
        if r and s.get('experiment_fingerprint')==p.experiment_fingerprint(r) and s.get('mirror',{}).get('text'):
            anchors.append(r['work_id']);legacy.append({'work_id':r['work_id'],'summary_path':str(f.relative_to(ROOT)).replace('\\','/'),'summary_sha256':digest(f.read_text(encoding='utf-8')),'legacy_model':'gpt-6.1-sol','status':s['status']})
    if len(anchors)!=52:raise RuntimeError('Expected exactly 52 retained completed pairs; inspect before resampling')
    old_seed=sampling.SEED
    try:
        sampling.SEED='sample5_20261012_v1';sample,ledger=sampling.build_sample(rows,cm['corpus_hash'],anchors,5)
    finally:sampling.SEED=old_seed
    sample.update(created=now(),selection_uses_model_outputs=True,anchor_rule='User explicitly required all 52 completed pairs, including flagged pairs; no pass-only selection. Remaining slots use metadata balance. Completion-based retention introduces a disclosed availability bias.',legacy_pairs=legacy,brief_model='gpt-6.1-sol',mirror_models=MODELS,corpus_path='analysis_run/corpus/expanded_human_texts.csv')
    for r in ledger:
        if r['work_id'] in anchors:r['selection_reason']='retained_completed_sol_pair_user_requested'
    sf=RUN/'corpus/generation_sample.json'
    if sf.exists():
        prev=p.read_json(sf)
        if prev['selection_hash']!=sample['selection_hash']:raise RuntimeError('New sample already frozen; explicit version required')
        return prev
    atomic(sf,sample);p.write_csv(RUN/'corpus/generation_sample.csv',ledger)
    atomic(RUN/'corpus/retained_sol_pairs.json',legacy)
    p.write_csv(RUN/'corpus/author_coverage.csv',[{'language':k[0],'cohort':k[1],'author':k[2],'sampled_texts':5,'role':'exploration'} for k in sample['author_order']])
    print(json.dumps({'selected':len(sample['work_ids']),'authors':sample['authors'],'retained_sol_pairs':len(anchors),'per_language':dict(collections.Counter(r['language'] for r in ledger))}));return sample

def selected_rows():
    sample=p.read_json(RUN/'corpus/generation_sample.json');rows=p.rows_csv(LEGACY/'corpus/expanded_human_texts.csv');cm=p.read_json(LEGACY/'corpus/manifest.json');p.verify_corpus(rows,cm)
    return sampling.validate_sample(sample,rows,cm['corpus_hash'])

class Runner:
    def __init__(self,stop=None):self.stop=stop if stop is not None else STOP
    def job(self,stage,payload,prompt,required):
        if (RUN/'pause.request').exists():raise WorkerInfrastructureError('User pause requested')
        if self.stop.is_set():raise WorkerInfrastructureError('Run stopped after another worker failure')
        try:out=execute_job(stage,payload,prompt,required,RUN,'gpt-6.1-sol',VERSION,self.stop)
        except WorkerDataError as exc:
            if 'Evidence must be an exact nonempty span' not in str(exc):raise
            repair=prompt+'\nEVIDENCE FORMAT RETRY: All quoted evidence must be an exact contiguous substring of the indicated supplied document. Do not translate, normalize script or punctuation, or combine separate spans. Reassess independently; no particular verdict is required.'
            out=execute_job(stage,payload,repair,required,RUN,'gpt-6.1-sol',VERSION,self.stop)
        with PRINT_LOCK:print(json.dumps({'at':now(),'stage':stage,'model':'gpt-6.1-sol'}),flush=True)
        return out

def fingerprint(r):
    # Frozen v1 artifact identity preserves saved briefs and both original providers.
    # Each additional provider's request hash/model is independently recorded.
    return digest(json.dumps({'version':VERSION,'source':r['text_sha256'],'brief_protocol':p.experiment_fingerprint(r),'apis':{'groq':'openai/gpt-oss-120b','gemini':'gemma-4-31b-it'},'api_protocol':'dual_api_mirror_v1'},sort_keys=True))

def legacy_pair(r):
    sample=p.read_json(RUN/'corpus/generation_sample.json')
    rec=next((x for x in sample['legacy_pairs'] if x['work_id']==r['work_id']),None)
    if not rec:return None
    f=ROOT/rec['summary_path']
    if digest(f.read_text(encoding='utf-8'))!=rec['summary_sha256']:raise RuntimeError('Retained Sol record changed')
    return p.read_json(f)

def get_brief(r,runner):
    f=RUN/'works'/r['work_id']/'brief.json'
    if f.exists():
        x=p.read_json(f)
        if x.get('fingerprint')==fingerprint(r):return x
    old=legacy_pair(r)
    if old:
        out={'brief':old['brief'],'commission':old['commission'],'audit':old['brief_audit'],'provenance':'retained_sol_primary_commission','legacy_summary_fingerprint':old['experiment_fingerprint'],'attempts':[]}
    else:
        chinese=r['language']=='Chinese';stage='brief_chinese' if chinese else 'brief';prompt=p.BRIEF_CHINESE if chinese else p.BRIEF
        b=runner.job(stage,{'source':r['text'],'writing_conditions':p.conditions(r)},prompt,['source_usable','brief'])
        out={'brief':b,'provenance':'new_sol_commission','attempts':[b]}
        if b['source_usable'] and not (chinese and 'uncertain' in [b['language_profile']['register'],b['language_profile']['script']]):
            c=p.commission(r,b);audit=runner.job('brief_audit',{'source':r['text'],'commission':c},p.AUDIT_BRIEF,['verdict'])
            if audit['verdict']=='revise':
                repair=p.BRIEF+'\nRevise the previous commission using the source-grounded brief audit. Correct only commission defects. No generated work or rubric is available. Do not add structural or stylistic requirements.'
                fixed=runner.job('brief',{'source':r['text'],'writing_conditions':p.conditions(r,b),'previous_commission':c,'brief_audit':audit},repair,['source_usable','brief'])
                if 'language_profile' in b:fixed['language_profile']=b['language_profile']
                out['original_audit']=audit
                if fixed['source_usable']:
                    b=fixed;c=p.commission(r,b);out['attempts'].append(b)
                    audit=runner.job('brief_audit',{'source':r['text'],'commission':c},p.AUDIT_BRIEF,['verdict'])
                else:out['repair_unusable_assessment']=fixed
            out.update(brief=b,commission=c,audit=audit)
    out.update(fingerprint=fingerprint(r),work_id=r['work_id'],updated=now());atomic(f,out);return out

def process_work(r,runner):
    directory=RUN/'works'/r['work_id'];dest=directory/'summary.json';fp=fingerprint(r)
    if dest.exists():
        s=p.read_json(dest)
        if s.get('fingerprint')==fp and s.get('status') in ['paired_outputs_complete','source_unusable','language_control_unresolved']:return s
    b=get_brief(r,runner);s={'work_id':r['work_id'],'source_hash':r['text_sha256'],'fingerprint':fp,'brief':b['brief'],'brief_audit':b.get('audit'),'brief_provenance':b['provenance'],'mirrors':{},'updated':now()}
    if not b['brief']['source_usable']:s['status']='source_unusable';atomic(dest,s);return s
    if 'commission' not in b:s['status']='language_control_unresolved';atomic(dest,s);return s
    s['commission']=b['commission'];s['legacy_sol_pair_retained']=legacy_pair(r) is not None
    for provider in MODELS:
        mf=directory/(provider+'.json')
        if mf.exists() and (saved:=p.read_json(mf)).get('fingerprint')==fp:
            s['mirrors'][provider]=saved;continue
        try:
            generated_file=directory/(provider+'_generated.json')
            if generated_file.exists() and (saved_gen:=p.read_json(generated_file)).get('fingerprint')==fp:rec=saved_gen['api_record']
            else:
                rec=generate(provider,b['commission'],p.MIRROR,RUN,STOP)
                atomic(generated_file,{'fingerprint':fp,'api_record':rec})
            # A new Sol judge, never an API model, audits each generated counterpart.
            audit=runner.job('mirror_audit',{'source':r['text'],'commission':b['commission'],'generated':rec['output']['text']},p.AUDIT_MIRROR,['verdict'])
            cond=b['commission']['writing_conditions'];body=rec['output']['text']
            length=sum('\u3400'<=c<='\u9fff' for c in body) if r['language']=='Chinese' else len(p.re.findall(r"\b[\w]+(?:['’-][\w]+)*\b",body))
            item={'fingerprint':fp,'mirror':rec['output'],'audit':audit,'model':rec['model_requested'],'provider':provider,'api_job':rec['request_hash'],'length':length,'length_ok':cond['approximate_length_min']<=length<=cond['approximate_length_max'],'updated':now()}
            item['accepted']=item['length_ok'] and rec['output']['completion_status']=='complete' and audit['verdict']=='pass' and b.get('audit',{}).get('verdict')=='pass'
            atomic(mf,item);s['mirrors'][provider]=item
        except ApiBlocked as exc:
            if getattr(exc,'code',None) not in (500,502,503,504):raise
            atomic(directory/(provider+'_failure.json'),{'error':str(exc),'at':now(),'fingerprint':fp,'classification':'deferred_provider_server_error'})
            s.setdefault('mirror_deferred',{})[provider]=str(exc)
        except WorkerDataError as exc:
            atomic(directory/(provider+'_failure.json'),{'error':str(exc),'at':now(),'fingerprint':fp})
            s.setdefault('mirror_failures',{})[provider]=str(exc)
    s['status']='paired_outputs_complete' if len(s['mirrors'])==len(MODELS) else 'pair_outputs_incomplete';atomic(dest,s);return s

def status():
    rows=selected_rows();briefs=0;generated=collections.Counter();complete_texts=collections.Counter();refusals=collections.Counter();mirrors=collections.Counter();accepted=collections.Counter();summaries={};failures=0;incomplete=[]
    for r in rows:
        d=RUN/'works'/r['work_id'];f=d/'brief.json'
        if f.exists() and (b:=p.read_json(f)).get('fingerprint')==fingerprint(r):briefs+=bool(b['brief'].get('source_usable'))
        for provider in MODELS:
            gf=d/(provider+'_generated.json')
            if gf.exists() and (g:=p.read_json(gf)).get('fingerprint')==fingerprint(r):
                generated[provider]+=1
                output=g['api_record']['output']
                complete_texts[provider]+=bool(output.get('text','').strip()) and output.get('completion_status')=='complete'
                refusals[provider]+=output.get('completion_status')=='cannot_complete'
            f=d/(provider+'.json')
            if f.exists() and (m:=p.read_json(f)).get('fingerprint')==fingerprint(r):mirrors[provider]+=1;accepted[provider]+=bool(m['accepted'])
        f=d/'summary.json'
        if f.exists() and (s:=p.read_json(f)).get('fingerprint')==fingerprint(r):summaries[r['work_id']]=s
        if r['work_id'] in summaries and summaries[r['work_id']]['status']=='paired_outputs_complete' and len(summaries[r['work_id']].get('mirrors',{}))!=len(MODELS):summaries[r['work_id']]['status']='pair_outputs_incomplete'
        if r['work_id'] not in summaries or summaries[r['work_id']]['status']=='pair_outputs_incomplete':incomplete.append(r['work_id'])
        if (d/'failure.json').exists() and r['work_id'] not in summaries:failures+=1
    report={'updated':now(),'expected_texts':len(rows),'expected_api_mirrors':len(rows)*len(MODELS),'saved_usable_briefs':briefs,'generated_api_mirrors':dict(generated),'complete_api_mirror_texts':dict(complete_texts),'api_cannot_complete_responses':dict(refusals),'audited_api_mirrors':dict(mirrors),'accepted_api_pairs':dict(accepted),'texts_with_dispositions':len(summaries),'statuses':dict(collections.Counter(s['status'] for s in summaries.values())),'remaining_texts':len(incomplete),'unresolved_failure_records':failures,'legacy_sol_pairs_retained':52,'complete_coverage':not incomplete,'rubric_candidates_exist':(RUN/'rubric/discovered_candidates.json').exists()}
    atomic(RUN/'status.json',report)
    lines=['# Current generation progress','', 'Updated: '+report['updated'],'',
           'Scope: 450 texts, five per author, 150 per language. All three API mirrors per usable text.','',
           '- Saved usable Sol briefs: '+str(briefs)+' / 450 (includes 52 retained briefs).',
           '- Groq mirrors generated: '+str(generated['groq'])+' / 450; audited: '+str(mirrors['groq'])+'; accepted: '+str(accepted['groq'])+'.',
           '- Gemma mirrors generated: '+str(generated['gemini'])+' / 450; audited: '+str(mirrors['gemini'])+'; accepted: '+str(accepted['gemini'])+'.',
           '- Cohere mirrors generated: '+str(generated['cohere'])+' / 450; audited: '+str(mirrors['cohere'])+'; accepted: '+str(accepted['cohere'])+'.',
           '- Texts still requiring generation/audit or disposition: '+str(len(incomplete))+'.',
           '- Previous Sol pairs retained separately: 52.','',
           'Counts are checkpoint counts, not a claim that the study or rubric is complete. See supervisor.json for coordinator state.']
    (RUN/'progress.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(report),flush=True);return report,summaries

def run(workers=2,limit=0):
    rows=selected_rows();rows=rows[:limit] if limit else rows;runner=Runner()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for offset in range(0,len(rows),workers):
            if STOP.is_set() or (RUN/'pause.request').exists():raise WorkerInfrastructureError('Run paused')
            futures=[pool.submit(process_work,r,runner) for r in rows[offset:offset+workers]]
            fatal=None
            for r,f in zip(rows[offset:offset+workers],futures):
                try:f.result()
                except WorkerDataError as e:atomic(RUN/'works'/r['work_id']/'failure.json',{'error':str(e),'at':now(),'classification':'invalid_output'})
                except Exception as e:
                    STOP.set()
                    if fatal is None:fatal=e
            status()
            if fatal:raise fatal

def supervise(workers=2):
    state={'state':'running','started':now(),'scope':450,'brief_and_judge_model':'gpt-6.1-sol','mirror_models':MODELS}
    try:
        state['phase']='sampled_two_model_pairs';atomic(RUN/'supervisor.json',state);run(workers)
        # One later recovery pass for server failures; never reroll model/data failures.
        state['phase']='retry_deferred_server_requests';atomic(RUN/'supervisor.json',state)
        for row in selected_rows():
            file=RUN/'works'/row['work_id']/'summary.json'
            if file.exists() and p.read_json(file).get('mirror_deferred'):
                process_work(row,Runner())
        from dual_rubric import develop,calibrate
        state['phase']='paper_method_rubric_exploration';atomic(RUN/'supervisor.json',state)
        report,summaries=status();result=develop(selected_rows(),summaries,Runner(),RUN)
        state['rubric_result']=result
        if result.get('status')=='candidates_ready':
            state['phase']='rubric_repeat_calibration';atomic(RUN/'supervisor.json',state)
            state['calibration_result']=calibrate(selected_rows(),summaries,Runner(),RUN)
        state.update(state='scheduled_phases_finished' if report['complete_coverage'] and result.get('status')=='candidates_ready' else 'finished_with_incomplete_coverage',finished=now())
    except BaseException as e:
        STOP.set();state.update(state='stopped_with_checkpoint',error=str(e),stopped=now());raise
    finally:
        state['status']=status()[0];atomic(RUN/'supervisor.json',state)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('command',choices=['prepare','status','run','supervise','develop']);ap.add_argument('--limit',type=int,default=0);ap.add_argument('--workers',type=int,default=2);a=ap.parse_args()
    if a.command=='prepare':prepare()
    elif a.command=='status':status()
    else:
        p.RUN=RUN
        with p.RunLock():
            if a.command=='run':run(max(1,min(2,a.workers)),a.limit)
            elif a.command=='supervise':supervise(max(1,min(2,a.workers)))
            else:
                from dual_rubric import develop
                develop(selected_rows(),status()[1],Runner(),RUN)
if __name__=='__main__':main()
