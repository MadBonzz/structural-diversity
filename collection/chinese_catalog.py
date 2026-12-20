from common import *
from lxml import html
import json,re,collections
modern=[('魯迅',1936),('朱自清',1948),('胡適',1962),('陳獨秀',1942),('李大釗',1927),('梁啟超',1929),('蔡元培',1940),('林語堂',1976),('郁達夫',1945),('徐志摩',1931),('許地山',1941),('周作人',1967),('聞一多',1946),('鄭振鐸',1958),('瞿秋白',1935),('錢玄同',1939),('章太炎',1936),('王國維',1927),('劉半農',1934),('豐子愷',1975),('夏丏尊',1946),('葉聖陶',1988),('茅盾',1981),('老舍',1966),('冰心',1999),('巴金',2005),('陶行知',1946),('鄒韜奮',1944),('張恨水',1967),('丁玲',1986)]
classic=[('韓愈',824),('柳宗元',819),('歐陽修',1072),('蘇軾',1101),('蘇轍',1112),('王安石',1086),('曾鞏',1083),('歸有光',1571),('袁宏道',1610),('張岱',1679),('蘇洵',1066),('顧炎武',1682)]
rows=json.loads((ROOT/'data/chinese_candidates.json').read_text()) if (ROOT/'data/chinese_candidates.json').exists() else []
logs=json.loads((ROOT/'data/chinese_catalog_audit.json').read_text()) if (ROOT/'data/chinese_catalog_audit.json').exists() else []
done={r['author'] for r in logs}
for author,death in modern+classic:
    if author in done:continue
    url='https://zh.wikisource.org/wiki/Author:'+author
    try:
        doc=html.fromstring(fetch(url));div=doc.xpath('//*[@id="mw-content-text"]')[0]
        (ROOT/'source'/('author-'+author+'.html')).write_bytes(html.tostring(div,encoding='utf-8'))
        seen=set();context=''
        for el in div.iter():
            if el.tag in ('h2','h3','h4'):context=' '.join(el.text_content().split())
            if el.tag!='a':continue
            href=el.get('href','');title=' '.join(el.text_content().split())
            if not href.startswith('/wiki/') or not title or 'redlink' in href:continue
            target=urllib.parse.unquote(href.split('/wiki/',1)[1]).split('#')[0]
            if ':' in target or target in seen or title in ('编辑','編輯'):continue
            if any(x in context for x in ['詩詞','诗词','新詩','新诗','詩歌','诗歌','翻譯','翻译','著作列表','參考','参考','生平','外部','資料','资料']):continue
            if any(x in title for x in ['全集','文集','全集','選集','选集','散文集','小說集','小说集','詩集','诗集','詞集','词集','年譜','年谱','日記','日记']):continue
            if re.search(r'(卷[一二三四五六七八九十百\d]|第[一二三四五六七八九十百\d]+[章回])',target):continue
            if not any(a.tag=='li' for a in el.iterancestors()):continue
            seen.add(target)
            workurl='https://zh.wikisource.org'+href
            rows.append(dict(work_id=hashlib.sha256((author+'|'+target).encode()).hexdigest()[:20],language='Chinese',language_code='zh',register='modern Chinese' if (author,death) in modern else 'classical Chinese',author=author,title=title,text='',url=workurl,domain='zh.wikisource.org',source_collection=context,attribution_evidence_url=url,publication_date='',date_evidence_type='author death upper bound; individual page/bibliography screen pending',date_evidence=f'Author death year {death}; author catalogue {url}',pre2022_status='historical_author_candidate',genre='prose candidate; genre not yet verified',topic='topic annotation pending',rights='Individual work licence and US public-domain status must be checked',rights_url=workurl,boundary_status='author-catalogue link; not yet checked for independent work',eligibility_status='catalogue_candidate',text_availability='metadata_only_pending_work_verification'))
        logs.append({'author':author,'url':url,'candidate_links':len(seen),'death_year':death,'register':'modern Chinese' if (author,death) in modern else 'classical Chinese'})
        print(author,len(seen),flush=True)
    except Exception as e:logs.append({'author':author,'url':url,'error':str(e)});print(author,str(e),flush=True)
    (ROOT/'data/chinese_candidates.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));(ROOT/'data/chinese_catalog_audit.json').write_text(json.dumps(logs,ensure_ascii=False,indent=2))
    time.sleep(1)
