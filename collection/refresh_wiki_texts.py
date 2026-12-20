from common import *
from wiki_clean import prose
from lxml import html
import json
for p in (ROOT/'data').glob('chinese_wiki_fulltexts*.json'):
    rows=json.loads(p.read_text())
    for r in rows:
        try:
            d=html.fromstring(fetch(r['url']));body=d.xpath('//*[@id="mw-content-text"]')[0]
            text,n=prose(body)
            if len(text)>=150:
                r['text']=text;r['paragraph_count']=n;r['character_count']=len(text);r['text_sha256']=hashlib.sha256(text.encode()).hexdigest()
                r['text_processing_notes']='Navigation and licence blocks removed; content tables and explicit line breaks retained; manual annotation/boundary review pending'
        except Exception as e:r['refresh_error']=str(e)
    p.write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    print(p.name,len(rows),flush=True)
