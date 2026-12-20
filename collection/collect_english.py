import json, subprocess, concurrent.futures, hashlib, re
from pathlib import Path
from lxml import etree
ROOT=Path(__file__).resolve().parent
queries=json.loads((ROOT/'data/ebook_repos.json').read_text())
if (ROOT/'data/ebook_repos_extra.json').exists():queries+=json.loads((ROOT/'data/ebook_repos_extra.json').read_text())
repos={r['repository_full_name']:r for q in queries for r in q['result']['repositories']}
repos={k:v for k,v in repos.items() if v['name'].count('_')==1}
def collect(r):
    p=ROOT/'source'/r['name']
    if not p.exists():
        x=subprocess.run(['git','clone','--depth','1','--quiet',r['clone_url'],str(p)],capture_output=True,timeout=160)
        if x.returncode: return [],{'repo':r['repository_full_name'],'error':x.stderr.decode()[:200]}
    ns={'dc':'http://purl.org/dc/elements/1.1/','epub':'http://www.idpf.org/2007/ops'}
    opf=etree.parse(str(p/'src/epub/content.opf'))
    author=opf.findtext('.//dc:creator',namespaces=ns)
    sources=opf.xpath('//dc:source/text()',namespaces=ns)
    canonical=opf.findtext('.//dc:identifier',namespaces=ns)
    revision=subprocess.check_output(['git','-C',str(p),'rev-parse','HEAD'],text=True).strip()
    rows=[]
    for f in (p/'src/epub/text').glob('*.xhtml'):
        doc=etree.parse(str(f))
        stories=doc.xpath('//*[contains(concat(" ",@epub:type," ")," se:short-story ")]',namespaces=ns)
        for story in stories:
            if any('se:short-story' in a.get('{'+ns['epub']+'}type','') for a in story.iterancestors()): continue
            h=story.xpath('.//*[local-name()="h2" or local-name()="h3"]')
            title=' '.join(''.join(h[0].itertext()).split()) if h else f.stem.replace('-',' ')
            for n in story.xpath('.//*[@epub:type="noteref"]',namespaces=ns):
                parent=n.getparent(); parent.remove(n)
            for br in story.xpath('.//*[local-name()="br"]'):
                br.tail=' \uE000 '+(br.tail or '')
            blocks=story.xpath('.//*[local-name()="p" or local-name()="blockquote" or local-name()="h2" or local-name()="h3" or local-name()="li"]')
            blocks=[b for b in blocks if not any(a in blocks for a in b.iterancestors())]
            text='\n\n'.join(' '.join(''.join(b.itertext()).split()).replace('\uE000','\n') for b in blocks)
            if len(text)<30: continue
            url=r['display_url']+'/blob/'+revision+'/src/epub/text/'+f.name
            rows.append(dict(work_id=hashlib.sha256((author+'|'+title).encode()).hexdigest()[:20],language='English',language_code='en',register='modern English',author=author,title=title,text=text,publication_date='',date_evidence_type='historical public-domain original; bibliography date not resolved',date_evidence= '; '.join(sources),pre2022_status='historical_original_requires_bibliographic_spotcheck',url=url,domain='standardebooks.org',source_collection=canonical,attribution_evidence_url=url,genre='short story',topic='fiction; topic annotation pending',topic_method='source genre only',rights='Underlying text public domain in US; Standard Ebooks editorial contributions CC0',rights_url=r['display_url']+'/blob/'+revision+'/LICENSE.md',boundary_status='source explicitly tags whole independent short story',eligibility_status='candidate_independent_story',text_sha256=hashlib.sha256(text.encode()).hexdigest(),character_count=len(text),paragraph_count=text.count('\n\n')+1,source_revision=revision))
    return rows,{'repo':r['repository_full_name'],'author':author,'count':len(rows),'revision':revision}
rows=[]; logs=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
    for result, log in ex.map(collect,repos.values()):
        rows.extend(result);logs.append(log)
        (ROOT/'data/english.json').write_text(json.dumps(rows,ensure_ascii=False))
        (ROOT/'data/english_audit.json').write_text(json.dumps(logs,ensure_ascii=False,indent=2))
        print(log,flush=True)
