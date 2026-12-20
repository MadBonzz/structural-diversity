from common import *
import csv, io, json, concurrent.futures
ids=[25346,25401,51828,25245,25321,24114,7317,23817,25262,25162,25130,27459,27122,43010,23834,25431,25125,27207,25253,27263,27165,27092,27172,25375,26887,26997,27088,27398]
catalog=list(csv.DictReader(io.StringIO(fetch('https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv').decode('utf-8-sig'))))
byid={int(r['Text#']):r for r in catalog}
def download(i):
    data=fetch(f'https://www.gutenberg.org/ebooks/{i}.txt.utf-8').decode('utf-8-sig')
    p=ROOT/'source'/f'pg-{i}.txt';p.write_text(data)
    r=byid[i].copy();r['id']=i;r['text_url']=f'https://www.gutenberg.org/ebooks/{i}.txt.utf-8';r['url']=f'https://www.gutenberg.org/ebooks/{i}'
    print(i,r['Title'],r['Authors'],flush=True)
    return r
out=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
    for r in ex.map(download,ids):
        out.append(r);(ROOT/'data/chinese_books.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
