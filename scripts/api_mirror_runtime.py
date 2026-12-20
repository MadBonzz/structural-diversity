"""Stateless mirror-only Groq/Gemini API calls; credentials never persisted in logs."""
from __future__ import annotations
import json,os,re,time,threading,urllib.request,urllib.error
from pathlib import Path
from worker_runtime import atomic,digest,now,validate_output,SCHEMAS,WorkerDataError,WorkerInfrastructureError
ROOT=Path(__file__).resolve().parents[1]
VERSION='dual_api_mirror_v1'
MODELS={'groq':'openai/gpt-oss-120b','gemini':'gemma-4-31b-it','cohere':'c4ai-aya-expanse-32b'}
LOCKS={p:threading.Lock() for p in MODELS}
class ApiBlocked(WorkerInfrastructureError):pass

def credentials():
    values={}
    envfile=ROOT/'.env'
    if envfile.exists():
        for line in envfile.read_text(encoding='utf-8-sig').splitlines():
            m=re.match(r'\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)',line)
            if m:values[m[1]]=m[2].strip().strip('\"').strip("'")
    values.update({k:v for k,v in os.environ.items() if k in ['GROQ_API_KEY','GROQ_KEY','GEMINI_API_KEY','GEMINI_KEY','GOOGLE_API_KEY','COHERE_API_KEY','COHERE_KEY','CO_API_KEY']})
    keys={'groq':values.get('GROQ_API_KEY') or values.get('GROQ_KEY'),'gemini':values.get('GEMINI_API_KEY') or values.get('GEMINI_KEY') or values.get('GOOGLE_API_KEY'),'cohere':values.get('COHERE_API_KEY') or values.get('COHERE_KEY') or values.get('CO_API_KEY')}
    return keys

def request(provider,url,payload=None):
    key=credentials().get(provider)
    if not key:
        error=ApiBlocked(provider+' credential missing; value never logged');error.code=401;raise error
    headers={'Content-Type':'application/json','User-Agent':'human-breadth-research/1.0'}
    headers.update({'Authorization':'Bearer '+key} if provider in ('groq','cohere') else {'x-goog-api-key':key})
    req=urllib.request.Request(url,data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode('utf-8'),headers=headers,method='GET' if payload is None else 'POST')
    try:
        with urllib.request.urlopen(req,timeout=600) as r:
            body=json.load(r)
            rate={k:v for k,v in r.headers.items() if k.lower().startswith('x-ratelimit') or k.lower()=='retry-after'}
            return body,rate
    except urllib.error.HTTPError as e:
        detail=e.read().decode('utf-8',errors='replace').replace(key,'[REDACTED]')
        if e.code==400 and ('output_parse_failed' in detail or 'json_validate_failed' in detail):
            raise WorkerDataError(provider+' rejected malformed model output: '+detail[:2000]) from None
        exc=ApiBlocked(provider+' HTTP '+str(e.code)+': '+detail[:2000]);exc.code=e.code
        exc.rate_headers={k.lower():v for k,v in e.headers.items() if k.lower().startswith('x-ratelimit') or k.lower()=='retry-after'}
        from email.utils import parsedate_to_datetime
        retry_value=e.headers.get('Retry-After','0')
        try:exc.retry_after=float(retry_value)
        except ValueError:
            try:exc.retry_after=max(0,parsedate_to_datetime(retry_value).timestamp()-time.time())
            except (ValueError,TypeError,OverflowError):exc.retry_after=0
        try:
            data=json.loads(detail)
            for item in data.get('error',{}).get('details',[]):
                if 'RetryInfo' in item.get('@type',''):
                    exc.retry_after=max(exc.retry_after,float(item.get('retryDelay','0s').rstrip('s')))
        except (ValueError,TypeError,AttributeError):pass
        raise exc from None
    except (urllib.error.URLError,TimeoutError,OSError):raise ApiBlocked(provider+' network/timeout error; no credentials logged') from None

def wire_request(provider,full,max_tokens):
    if provider=='cohere':
        return 'https://api.cohere.com/v2/chat',dict(model=MODELS[provider],messages=[dict(role='user',content=full)],temperature=1,max_tokens=min(max_tokens,4096))
    if provider=='groq':
        return 'https://api.groq.com/openai/v1/chat/completions',dict(model=MODELS[provider],messages=[dict(role='user',content=full)],temperature=1,reasoning_effort='medium',tool_choice='none',max_completion_tokens=max_tokens,response_format={'type':'json_schema','json_schema':{'name':'mirror','strict':True,'schema':SCHEMAS['mirror']}})
    return 'https://generativelanguage.googleapis.com/v1beta/models/'+MODELS[provider]+':generateContent',dict(contents=[dict(role='user',parts=[dict(text=full)])],generationConfig={'temperature':1,'maxOutputTokens':max_tokens,'thinkingConfig':{'thinkingLevel':'high'}})

def decode_mirror_json(text):
    """Decode explicit mirror fields; repair unescaped quotes only in the text field.
    Never infer completion, synthesize missing fields, or accept a truncated wrapper.
    """
    try:
        out=json.loads(text,strict=False)
    except ValueError:
        match=re.fullmatch(r'\s*\{\s*"text"\s*:\s*"(.*)"\s*,\s*("completion_status"\s*:\s*"(?:complete|cannot_complete)"\s*,\s*"limitations"\s*:\s*\[.*\]\s*)\}\s*',text,re.S)
        if not match:raise WorkerDataError('Mirror reply is not JSON') from None
        body,tail=match.groups()
        # The suffix must itself be valid, typed metadata. No completion inference.
        try:metadata=json.loads('{'+tail+'}',strict=False)
        except ValueError:raise WorkerDataError('Mirror reply is not JSON') from None
        if set(metadata)!={'completion_status','limitations'} or not isinstance(metadata['limitations'],list) or any(not isinstance(x,str) for x in metadata['limitations']):
            raise WorkerDataError('Mirror reply is not JSON')
        repaired=[];i=0
        while i<len(body):
            ch=body[i]
            if ch=='\\':
                if i+1>=len(body):raise WorkerDataError('Ambiguous final backslash in mirror text')
                nxt=body[i+1]
                if nxt in '"\\/bfnrt':
                    repaired.extend([ch,nxt]);i+=2;continue
                if nxt=='u' and re.fullmatch(r'[0-9a-fA-F]{4}',body[i+2:i+6] or ''):
                    repaired.append(body[i:i+6]);i+=6;continue
                # Unknown escapes are literal backslashes, not editable prose.
                repaired.append('\\\\');i+=1;continue
            repaired.append('\\"' if ch=='"' else ch);i+=1
        try:content=json.loads('"'+''.join(repaired)+'"',strict=False)
        except ValueError:raise WorkerDataError('Mirror reply is not JSON') from None
        out={'text':content,**metadata}
    validate_output('mirror',out,{})
    return out

def parse_response(provider,raw):
    if provider=='groq':
        choice=raw.get('choices',[{}])[0];message=choice.get('message',{})
        if message.get('tool_calls') or raw.get('executed_tools'):raise WorkerDataError('Unexpected API tool use')
        if choice.get('finish_reason')!='stop':raise WorkerDataError('Mirror response unfinished: '+str(choice.get('finish_reason')))
        text=message.get('content','');usage=raw.get('usage',{});model=raw.get('model')
        if model!=MODELS[provider]:raise WorkerDataError('Provider returned unexpected model')
    elif provider=='cohere':
        message=raw.get('message',{})
        if message.get('tool_calls') or message.get('citations'):raise WorkerDataError('Unexpected Cohere tool/citation use')
        if raw.get('finish_reason')!='COMPLETE':raise WorkerDataError('Mirror response unfinished: '+str(raw.get('finish_reason')))
        text=''.join(part.get('text','') for part in message.get('content',[]) if part.get('type')=='text')
        usage=raw.get('usage',{});model=raw.get('model',MODELS[provider])
        if model!=MODELS[provider]:raise WorkerDataError('Provider returned unexpected model')
    else:
        candidates=raw.get('candidates',[])
        if not candidates:raise WorkerDataError('No Gemini candidate; possible blocked response')
        candidate=candidates[0];parts=candidate.get('content',{}).get('parts',[])
        if any('functionCall' in p or 'executableCode' in p or 'codeExecutionResult' in p for p in parts) or candidate.get('groundingMetadata'):raise WorkerDataError('Unexpected API tool/grounding use')
        if candidate.get('finishReason')!='STOP':raise WorkerDataError('Mirror response unfinished: '+str(candidate.get('finishReason')))
        text=''.join(p.get('text','') for p in parts if not p.get('thought'))
        usage=raw.get('usageMetadata',{});model=raw.get('modelVersion',MODELS[provider])
        if not model.startswith(MODELS[provider]):raise WorkerDataError('Provider returned unexpected model')
    text=text.strip()
    if text.startswith('~~~') or text.startswith(chr(96)*3):
        text=re.sub(r'^(?:~~~|'+chr(96)*3+r')(?:json)?\s*','',text);text=re.sub(r'(?:~~~|'+chr(96)*3+r')\s*$','',text)
    out=decode_mirror_json(text);return out,usage,model

def generate(provider,commission,prompt,run_root,stop_event,max_tokens=None,max_attempts=3):
    if provider not in MODELS:raise ApiBlocked('Unapproved API provider')
    if stop_event.is_set() or (Path(run_root)/'pause.request').exists():raise ApiBlocked('Run paused before API request')
    n=commission['writing_conditions']['approximate_length_max']
    max_tokens=max_tokens or (4096 if provider=='cohere' else 32768)
    full=prompt+'\nDATA:\n'+json.dumps({'commission':commission},ensure_ascii=False)
    url,payload=wire_request(provider,full,max_tokens)
    key=digest(json.dumps([VERSION,provider,MODELS[provider],payload],ensure_ascii=False,sort_keys=True))
    d=Path(run_root)/'api_jobs'/key;result=d/'result.json'
    if result.exists():
        rec=json.loads(result.read_text(encoding='utf-8'))
        if rec.get('request_hash')!=key:raise WorkerDataError('API cache hash mismatch')
        validate_output('mirror',rec['output'],{});return rec
    terminal=d/'terminal_output_failure.json'
    if terminal.exists() and json.loads(terminal.read_text(encoding='utf-8')).get('error')=='Mirror reply is not JSON':
        # Reparse saved responses only. Accepting literal newlines preserves text bytes;
        # this is a transport decoding repair, never a new model generation.
        for response in sorted(d.glob('attempts/*/response_*.json')):
            try:out,usage,returned=parse_response(provider,json.loads(response.read_text(encoding='utf-8')))
            except WorkerDataError:continue
            record={'provider':provider,'model_requested':MODELS[provider],'model_returned':returned,
                    'request_hash':key,'output':out,'usage':usage,'rate_headers':{},
                    'completed':now(),'recovered_from_saved_response':str(response.relative_to(run_root)),
                    'parser_revision':'literal_json_control_characters_v2','new_generation':False}
            atomic(result,record);return record
    if terminal.exists():raise WorkerDataError(json.loads(terminal.read_text(encoding='utf-8'))['error'])
    # Preserve known invalid generations without rerolling them on resume.
    for previous in d.rglob('failure_*.json') if d.exists() else []:
        failure=json.loads(previous.read_text(encoding='utf-8'))
        if failure.get('kind')=='invalid_output' or 'output_parse_failed' in failure.get('error','') or 'json_validate_failed' in failure.get('error',''):
            atomic(terminal,failure);raise WorkerDataError(failure['error'])
    d.mkdir(parents=True,exist_ok=True)
    atomic(d/'request.json',{'provider':provider,'model_requested':MODELS[provider],'request_hash':key,'created':now(),'fresh_stateless_request':True,'conversation_history_included':False,'tools_enabled':False,'url':url,'payload':payload})
    attempt_dir=d/'attempts'/now().replace(':','-')
    attempt_dir.mkdir(parents=True,exist_ok=True)
    began=time.monotonic()
    with LOCKS[provider]:
        for attempt in range(max_attempts):
            if stop_event.is_set() or (Path(run_root)/'pause.request').exists():raise ApiBlocked('Run paused')
            try:
                atomic(attempt_dir/('http_'+str(attempt+1)+'.json'),{'provider':provider,'model':MODELS[provider],'started':now(),'state':'request_in_flight','url':url})
                raw,rate=request(provider,url,payload);atomic(attempt_dir/('response_'+str(attempt+1)+'.json'),raw)
                atomic(attempt_dir/('http_'+str(attempt+1)+'.json'),{'provider':provider,'model':MODELS[provider],'completed':now(),'state':'response_received','response_id':raw.get('id',raw.get('responseId'))})
                out,usage,returned=parse_response(provider,raw)
                record={'provider':provider,'model_requested':MODELS[provider],'model_returned':returned,'request_hash':key,'output':out,'usage':usage,'rate_headers':rate,'elapsed_seconds':time.monotonic()-began,'completed':now(),'attempt':attempt+1}
                atomic(result,record);return record
            except ApiBlocked as exc:
                atomic(attempt_dir/('http_'+str(attempt+1)+'.json'),{'provider':provider,'completed':now(),'state':'http_error','code':getattr(exc,'code',None)})
                atomic(attempt_dir/('failure_'+str(attempt+1)+'.json'),{'at':now(),'error':str(exc),'kind':'provider_infrastructure'})
                retry=getattr(exc,'retry_after',0)
                code=getattr(exc,'code',0)
                if code in (0,500,502,503,504):retry=5*(attempt+1)
                if code==429 and retry==0:retry=60
                if code in (0,429,500,502,503,504) and 0<retry<=60 and attempt<max_attempts-1:
                    if stop_event.wait(retry):raise ApiBlocked('Run stopped during cooldown')
                    continue
                raise
            except WorkerDataError as exc:
                atomic(attempt_dir/('http_'+str(attempt+1)+'.json'),{'provider':provider,'completed':now(),'state':'invalid_output'})
                atomic(attempt_dir/('failure_'+str(attempt+1)+'.json'),{'at':now(),'error':str(exc),'kind':'invalid_output'})
                atomic(d/'terminal_output_failure.json',{'at':now(),'error':str(exc),'kind':'invalid_output'})
                # No retry for substantive refusal, truncation, or evidence issue.
                raise
    raise ApiBlocked('Provider retries exhausted')

def preflight(run_root):
    result={}
    data,_=request('groq','https://api.groq.com/openai/v1/models')
    matches=[m for m in data.get('data',[]) if m.get('id')==MODELS['groq']]
    if not matches:raise ApiBlocked('Requested Groq model unavailable; no fallback')
    result['groq']={'available':True,'model':matches[0]}
    data,_=request('gemini','https://generativelanguage.googleapis.com/v1beta/models/'+MODELS['gemini'])
    result['gemini']={'available':True,'model':data}
    atomic(Path(run_root)/'api_preflight_models.json',result)
    return result
if __name__=='__main__':
    print(json.dumps({k:dict(available=v['available'],model_id=MODELS[k]) for k,v in preflight(ROOT/'analysis_api_run').items()}))
