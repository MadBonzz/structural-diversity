from common import *
from lxml import html
ids=[512,13707,12336,1429,44385,1472,1858]
for i in ids:
    url=f'https://www.gutenberg.org/cache/epub/{i}/pg{i}-images.html'
    try:
        raw=fetch(url);(ROOT/'source'/f'pg-{i}.html').write_bytes(raw);doc=html.fromstring(raw)
        print(i,[(x.tag,x.get('class'),x.get('id'),' '.join(x.text_content().split())[:65]) for x in doc.xpath('//h2|//h3')][:50],flush=True)
    except Exception as e:print(i,str(e),flush=True)
