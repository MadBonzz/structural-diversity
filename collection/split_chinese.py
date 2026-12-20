from common import *
import re,json
books=json.loads((ROOT/'data/chinese_books.json').read_text())
names={25346:'魯迅',25401:'張岱',51828:'蒲松齡',25245:'袁枚',25321:'蘇洵',24114:'蘇軾',25262:'顧炎武',25162:'王士禛',25130:'宣鼎',27459:'樂鈞',27207:'封演',27092:'張師正',27172:'陸粲',25375:'沈起鳳',27165:'張岱'}
rows=[]
punct=re.compile(r'[。。，,；;！？?!：:“”「」『』…．（）()－]')
for book in books:
    i=book['id']
    if i not in names:continue
    raw=(ROOT/'source'/f'pg-{i}.txt').read_text()
    content=raw.split('*** START',1)[1].split('***',1)[1].split('*** END',1)[0]
    lines=content.splitlines();bounds=[];volume='';in_appendix=False
    for j,line in enumerate(lines):
        s=line.strip()
        if not s:continue
        if i==25321 and ('卷十六' in s or s.startswith('附錄')):in_appendix=True
        if in_appendix:continue
        if re.match(r'^[●]?第?[一二三四五六七八九十百\d]*卷|^卷[一二三四五六七八九十百\d]|^嘉祐集卷',s):
            volume=s; bounds.append((j,None,volume));continue
        yes=False
        if i==51828:yes=s.startswith('〈') and s.endswith('〉')
        elif i==25321:yes=s.startswith('【') and s.endswith('】')
        elif i in (25262,25162,27172):yes=s.startswith(('○','◎'))
        elif i==25346:yes=not line[0].isspace() and len(s)<48 and bool(re.search('[\u4e00-\u9fff]',s))
        elif i in (25401,27165):yes=not line[0].isspace() and 1<len(s)<22 and not punct.search(s)
        elif i in (25245,24114,25130,27459,27207,27092,25375):
            yes=1<len(s)<24 and not punct.search(s) and bool(re.search('[\u4e00-\u9fff]',s))
            following=next((x.strip() for x in lines[j+1:j+6] if x.strip()),'')
            yes=yes and len(following)>18 and bool(punct.search(following))
        if yes:bounds.append((j,s,volume))
    bounds.append((len(lines),None,volume));n=0
    for (start,title,vol),(end,_,_) in zip(bounds,bounds[1:]):
        if not title:continue
        if any(x in title for x in ['自序','目錄','序言','耳食錄','重刻','池北偶談','東坡志林','日知錄','顧炎武著','王士禛著']):continue
        if re.search(r'序$|撰$|著$|題$',title) and i!=25346:continue
        body=lines[start+1:end]
        if i==25346:
            note=next((k for k,l in enumerate(body) if re.match(r'^\s*〔[１1]〕',l)),len(body));body=body[:note]
            body=[re.sub(r'〔[０-９0-9]+〕','',l) for l in body if l.strip()!='BB']
        # Keep paragraphs and internal line breaks; do not split untitled paragraphs into works.
        paragraphs=[]; current=''
        for line in body:
            if not line.strip():
                if current: paragraphs.append(current);current=''
                continue
            if line.startswith('\u3000\u3000') or line.startswith('    '):
                if current:paragraphs.append(current)
                current=line.strip()
            else:current+=line.strip()
        if current:paragraphs.append(current)
        text='\n\n'.join(paragraphs)
        if len(text)<80:continue
        clean_title=re.sub(r'\s+','',title).strip('〈〉【】○◎')
        rows.append(dict(work_id=hashlib.sha256((names[i]+'|'+clean_title).encode()).hexdigest()[:20],author=names[i],title=clean_title,text=text,language='Chinese',language_code='zh',register='modern Chinese' if i==25346 else 'classical Chinese',publication_date='',digital_release_date=book['Issued'],date_evidence_type='Project Gutenberg digital release predates 2022; author lifespan in catalogue',date_evidence=book['Authors']+'; '+book['Issued'],pre2022_status='pre2022_digital_release',url=book['url'],domain='gutenberg.org',source_collection=book['Title'],source_subcollection=vol,attribution_evidence_url=book['url'],genre='essay' if i in (25346,25321,25262) else 'short story or prose notebook entry',topic='topic annotation pending',rights='Public-domain original in USA; retain Project Gutenberg licence with source',rights_url=book['url'],boundary_status='named source entry; automated segmentation requires manual review',eligibility_status='provisional_named_prose_entry',source_start_line=start+1,source_end_line=end,character_count=len(text),paragraph_count=text.count('\n\n')+1,text_sha256=hashlib.sha256(text.encode()).hexdigest()))
        n+=1
    print(i,n,flush=True)
(ROOT/'data/chinese_fulltexts.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
