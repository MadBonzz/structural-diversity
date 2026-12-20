"""Check saved judge ratings against the original CLI events without launching a worker."""
from judge import (JR,BASE,freeze_codebook,location,parse_rating_events,schedule,
                   POLICY,schema,message,parse,sha,load,table,json)
from calibration import verified_panel

def audit_events():
    freeze_codebook()
    records=[]
    for split in 'CQ':
        if not (JR/(split+'-panel.json')).exists():continue
        panel=verified_panel(split)
        jobs=schedule(panel,split)
        start=len(records)
        for job in jobs:
            uid,dim,rep=job
            directory=location(job)
            f=directory/'result.json'
            if not f.is_file():continue
            saved=load(f)
            text=message(panel[uid],dim)
            assert load(directory/'request.json')==dict(model=POLICY['model'],replicate=rep+1,prompt=text)
            assert load(directory/'schema.json')==schema(dim)
            assert (saved['id'],saved['dimension'],saved['replicate'])==(uid,dim,rep+1)
            assert saved['prompt_sha']==sha(text)
            logs=[path for path in directory.glob('try*/events.jsonl')
                  if '"turn.completed"' in path.read_text(encoding='utf8')]
            assert len(logs)==1, directory
            raw=logs[0].read_text(encoding='utf8')
            reply,usage=parse_rating_events(raw)
            try:value=json.loads(reply)
            except ValueError:value={}
            assert value==saved['response'] and usage==saved['usage']
            assert saved['answers']==parse(dim,panel[uid]['doc'],value)
            fallback=any(x.get('item',{}).get('type')=='error' and
                         x['item'].get('message','').startswith('Falling back from WebSockets to HTTPS transport.')
                         for x in (json.loads(line)for line in raw.splitlines() if line.strip()))
            records.append(dict(split=split,id=uid,dimension=dim,replicate=rep+1,
                                log=logs[0].relative_to(BASE).as_posix(),log_sha=sha(logs[0].read_bytes()),
                                result_sha=sha(f.read_bytes()),https_warning=fallback))
        print(split,len(records)-start,'verified of',len(jobs),'including',
              sum(row['https_warning'] for row in records[start:]),'HTTPS fallback warnings')
    if records:table(BASE/'results'/'verified_ratings.csv',records)

if __name__=='__main__':audit_events()
