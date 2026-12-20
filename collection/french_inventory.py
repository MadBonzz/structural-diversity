from common import *
import csv,io,json,re,concurrent.futures
from lxml import html
spec={
'Alphonse Allais':[13834,18262], 'Guy de Maupassant':[11597,11714,12011,14790],
'Anatole France':[19249,19344,19345,20143], 'Alphonse Daudet':[11770,50154],
'François Coppée':[16709], 'Paul Arène':[60680,73832],
"Auguste de Villiers de l’Isle-Adam":[48781,54387,62874,63285],
'Remy de Gourmont':[63147,63881], 'Claude Farrère':[53599,54467,55111],
'Armand Silvestre':[12080,12331], 'Émile Bergerat':[12332],
'Jules Girardin':[11767], 'Zulma Carraud':[15626], 'Henri Murger':[18537,21966],
'Jules Janin':[12566,37836], 'Édouard Laboulaye':[12120,12399],
'Eugène Muller':[11905], 'Jules Lemaître':[30117], 'Théophile Gautier':[51632,63244],
'Émile Zola':[7462,8416], 'Marie-Catherine d’Aulnoy':[18367,18368],
'Bathild Bouniol':[31746,35054,65266], 'Jules Renard':[44255],
}
catalog=list(csv.DictReader(io.StringIO(fetch('https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv').decode('utf-8-sig'))));byid={int(r['Text#']):r for r in catalog}
jobs=[(author,i) for author,ids in spec.items() for i in ids]
def one(job):
    author,i=job;u=f'https://www.gutenberg.org/ebooks/{i}.html.images'
    try:
        data=fetch(u);(ROOT/'source'/f'fr-pg-{i}.html').write_bytes(data)
        d=html.fromstring(data)
        hs=[{'tag':e.tag,'id':e.get('id'),'class':e.get('class'),'text':' '.join(e.text_content().split())[:220]} for e in d.xpath('//h1|//h2|//h3|//h4')]
        print(author,i,'headings',len(hs),flush=True)
        return {**byid[i],'id':i,'author_name':author,'url':f'https://www.gutenberg.org/ebooks/{i}','html_url':u,'headings':hs}
    except Exception as e:return {'id':i,'author_name':author,'error':str(e)}
if __name__=='__main__':
    out=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for r in ex.map(one,jobs):
            out.append(r);(ROOT/'data/french_books.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
