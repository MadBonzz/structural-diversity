"""Collect full original-site blog articles for length-constrained v2; no model API calls."""
import sys,json,re,concurrent.futures,urllib.parse,unicodedata
from pathlib import Path
from bs4 import BeautifulSoup
import build_length_corpus as b
def norm(s):return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c))
def configs():
 old=json.loads((b.ROOT/'collection/blogs/french/candidates.json').read_text(encoding='utf8'))
 out=[]
 vetted=[json.loads(l) for l in (b.ROOT/'collection/blogs/french/texts.jsonl').read_text(encoding='utf8').split('\n') if l]
 for c in old:
  if c.get('acquired_fulltext_count',0)<30:continue
  out.append(dict(author=c['author'],language='French',site=c['site'],about=c['attribution_evidence_url'],
   aliases=c.get('allowed_archive_author_names',[])+c.get('allowed_html_author_aliases',[])+[c['author'].split(' (')[0]],
   ids=c.get('allowed_archive_author_ids',[]),verified_ids=list({r.get('archive_author_id') for r in vetted if r['author']==c['author'] and r.get('post_byline_texts')}),kind='wp'))
 new=[
 ["Peter Woit","English","https://www.math.columbia.edu/~woit/wordpress/","https://www.math.columbia.edu/~woit/wordpress/?page_id=2",["Peter Woit","woit"],"wp"],
 ["David duChemin","English","https://davidduchemin.com/","https://davidduchemin.com/about/",["David duChemin","David"],"wp"],
 ["Joshua Becker","English","https://www.becomingminimalist.com/","https://www.becomingminimalist.com/becoming-minimalist-start-here/",["Joshua Becker","Joshua"],"wp"],
 ["Courtney Carver","English","https://bemorewithless.com/","https://bemorewithless.com/about/",["Courtney Carver","Courtney"],"wp"],
 ["Penelope Trunk","English","https://blog.penelopetrunk.com/","https://penelopetrunk.com/about/",["Penelope Trunk","Penelope"],"wp"],
 ["Thierry Crouzet","French","https://tcrouzet.com/","https://tcrouzet.com/a-propos/",["Thierry Crouzet","Thierry","tcrouzet"],"wp"],
 ["Yann Leroux","French","https://www.psyetgeek.com/","https://www.psyetgeek.com/a-propos/",["Yann Leroux","Yann"],"wp"],
 ["Baptiste Coulmont","French","https://coulmont.com/blog/","https://coulmont.com/",["Baptiste Coulmont","Baptiste"],"wp"],
 ["Olivier Ertzscheid","French","https://affordance.info/","https://affordance.info/",["Olivier Ertzscheid","Olivier","affordance"],"wp"],
 ('Scott Alexander','English','https://slatestarcodex.com/','https://slatestarcodex.com/about/',['Scott Alexander'],'wp'),
 ('Scott H. Young','English','https://www.scotthyoung.com/blog/','https://www.scotthyoung.com/blog/about/',['Scott Young','Scott H. Young','Scott'],'wp'),
 ('Cal Newport','English','https://calnewport.com/','https://calnewport.com/about/',['Cal Newport','calnewport','Study Hacks'],'wp'),
 ('Mark Manson','English','https://markmanson.net/','https://markmanson.net/about',['Mark Manson','Mark'],'wp'),
 ('Tim Harford','English','https://timharford.com/','https://timharford.com/about/',['Tim Harford','tim'],'wp'),
 ('Joel Spolsky','English','https://www.joelonsoftware.com/','https://www.joelonsoftware.com/about-me/',['Joel Spolsky','Joel'],'wp'),
 ('David Cain','English','https://www.raptitude.com/','https://www.raptitude.com/about/',['David','David Cain'],'wp'),
 ('Steve Pavlina','English','https://stevepavlina.com/','https://stevepavlina.com/about/',['Steve Pavlina','Steve'],'wp'),
 ('Ryan Holiday','English','https://ryanholiday.net/','https://ryanholiday.net/about/',['Ryan Holiday','Ryan'],'wp'),
 ('Austin Kleon','English','https://austinkleon.com/','https://austinkleon.com/about/',['Austin Kleon','Austin'],'wp'),
 ('James Clear','English','https://jamesclear.com/','https://jamesclear.com/about',['James Clear','James'],'wp'),
 ('James Altucher','English','https://jamesaltucher.com/','https://jamesaltucher.com/about/',['James Altucher','James'],'wp'),
 ('Gretchen Rubin','English','https://gretchenrubin.com/','https://gretchenrubin.com/about/',['Gretchen Rubin','Gretchen'],'wp'),
 ('David Louapre','French','https://scienceetonnante.com/blog/','https://scienceetonnante.com/blog/a-propos/',['David Louapre','David','scienceetonnante'],'wp'),
 ('Lionel Davoust','French','https://lioneldavoust.com/','https://lioneldavoust.com/biographie',['Lionel Davoust','Lionel'],'wp'),
 ('Jean-Noël Lafargue','French','https://hyperbate.fr/dernier/','https://hyperbate.fr/dernier/about/',['Jean-Noël Lafargue','Jean-no','Jean Noël'],'wp'),
 ('Julien Venesson','French','https://www.julienvenesson.fr/','https://www.julienvenesson.fr/qui-suis-je/',['Julien Venesson','Julien'],'wp'),
 ('Cécile (Le Palais Savant)','French','https://www.lepalaissavant.fr/','https://www.lepalaissavant.fr/a-propos/',['Cécile','Cecile'],'wp'),
 ('陈皓','Chinese','https://coolshell.cn/','https://coolshell.cn/about',['陈皓','haoel'],'wp'),
 ('刘未鹏','Chinese','https://mindhacks.cn/','https://mindhacks.cn/about/',['刘未鹏','刘未鹏 | Pongba','Pongba'],'wp'),
 ('张鑫旭','Chinese','https://www.zhangxinxu.com/wordpress/','https://www.zhangxinxu.com/wordpress/about/',['张鑫旭','张 鑫旭','zhangxinxu'],'wp'),
 ('阮一峰','Chinese','https://www.ruanyifeng.com/blog/','https://www.ruanyifeng.com/about.html',['阮一峰'],'html'),
 ('王垠','Chinese','https://www.yinwang.org/','https://www.yinwang.org/',['王垠'],'html'),
 ('卢昌海','Chinese','https://www.changhai.org/','https://www.changhai.org/about.php',['卢昌海'],'html'),
 ('Jeff Atwood','English','https://blog.codinghorror.com/','https://blog.codinghorror.com/about-me/',['Jeff Atwood'],'html'),
 ('Eli Bendersky','English','https://eli.thegreenplace.net/','https://eli.thegreenplace.net/pages/about',['Eli Bendersky'],'html'),
 ('Dan Luu','English','https://danluu.com/','https://danluu.com/',['Dan Luu'],'html'),
 ('Ben Kuhn','English','https://www.benkuhn.net/','https://www.benkuhn.net/about/',['Ben Kuhn'],'html'),
 ('Paul Ford','English','https://www.ftrain.com/','https://www.ftrain.com/about',['Paul Ford'],'html'),
 ('Derek Sivers','English','https://sive.rs/','https://sive.rs/about',['Derek Sivers'],'html'),
 ('Ploum (Lionel Dricot)','French','https://ploum.net/','https://ploum.net/',['Ploum','Lionel Dricot'],'html'),
 ('Stéphane Bortzmeyer','French','https://www.bortzmeyer.org/','https://www.bortzmeyer.org/stephane.html',['Stéphane Bortzmeyer'],'html'),
 ]
 for a,l,s,ab,aliases,kind in new:out.append(dict(author=a,language=l,site=s,about=ab,aliases=aliases,kind=kind))
 return out
def wp(c):
 rows=[];errors=[];excluded=[];api=c.get('api') or c['site'].rstrip('/')+'/wp-json/wp/v2'
 try:
  about,am=b.fetch(c['about'])
  api_link=BeautifulSoup(about,'html.parser').find('link',rel='https://api.w.org/')
  if api_link and api_link.get('href'):api=api_link['href'].rstrip('/')+'/wp/v2'
 except Exception as e:errors.append({'url':c['about'],'error':str(e)})
 aliases=[norm(s) for s in c['aliases']]
 old_path=b.RECORDS/(b.slug(c['author'])+'.jsonl')
 old=[json.loads(l) for l in old_path.read_text(encoding='utf8').split('\n') if l] if old_path.exists() else []
 if len(old)>=60:return dict(author=c['author'],eligible=len(old),status='cached')
 authors={}
 for page in range(1,13):
  url=api+'/posts?per_page=100&before=2022-11-30T00%3A00%3A00&orderby=date&order=desc&_embed=author&page='+str(page)
  try:
   raw,meta=b.fetch(url);posts=json.loads(raw)
   if not isinstance(posts,list):raise ValueError('Not WordPress post array')
  except Exception as e:
   errors.append({'url':url,'error':str(e)});break
  for p in posts:
   if not isinstance(p,dict):continue
   html=p.get('content',{}).get('rendered','')
   if not html or p.get('content',{}).get('protected'):continue
   title=BeautifulSoup(p.get('title',{}).get('rendered',''),'html.parser').get_text(' ',strip=True)
   text=b.fr.body(html)
   date=p.get('date','')[:10]
   r=b.record(c['author'],c['language'],title,text,p['link'],date,{'kind':'official WordPress original publication date','value':p.get('date'),'modified':p.get('modified'),'endpoint':url},c['about'],raw)
   if not b.accept(r):continue
   names=[a.get('name','') for a in p.get('_embedded',{}).get('author',[]) if isinstance(a,dict)]
   uid=p.get('author')
   if not names:
    if uid not in authors:
     try:
      ad,mm=b.fetch(api+'/users/'+str(uid));ob=json.loads(ad);authors[uid]=ob.get('name','')
     except Exception:authors[uid]=''
    names=[authors[uid]]
   # Match a documented account/name, never assume all posts on a site share its owner.
   if c.get('ids') and uid not in c['ids']:excluded.append({'url':p['link'],'reason':'different_author_id'});continue
   matched=bool(names) and all(n and any(a==norm(n) or (len(a)>=5 and a in norm(n)) for a in aliases) for n in names)
   if not matched and not any(names) and uid in c.get('verified_ids',[]):matched=True
   if not matched and not any(names) and c['author'] in ['Scott H. Young','Steve Pavlina','Joshua Becker','Courtney Carver']:
    try:
     page_raw,page_meta=b.fetch(p['link']);page_soup=BeautifulSoup(page_raw,'html.parser')
     page_names=[x.get('content') or x.get_text(' ',strip=True) for x in page_soup.select('meta[name=author],a[rel=author],[itemprop=author],.fl-post-author')]
     matched=any(any(alias in norm(name) for alias in aliases) for name in page_names)
     if matched:r.update(canonical_byline=page_names,canonical_source_sha256=b.sha(page_raw))
    except Exception:pass
   if not matched:excluded.append({'url':p['link'],'reason':'unresolved/different_author','names':names,'id':uid});continue
   r.update(archive_author_id=uid,archive_author_names=names,source_cache_path=str((b.RAW/(b.sha(url)+'.response')).relative_to(b.ROOT)))
   rows.append(r)
  current=b.save(c['author'],rows,dict(method='official WordPress full-content API',source=c,errors=errors,excluded=excluded))
  rows=[]
  if len(current)>=60 or len(posts)<100:break
 current=b.save(c['author'],rows,dict(method='official WordPress full-content API',source=c,errors=errors,excluded=excluded))
 return dict(author=c['author'],eligible=len(current),errors=len(errors))
def main():
 cs=configs()
 if len(sys.argv)>1:cs=[c for c in cs if c['language'] in sys.argv[1:] or c['author'] in sys.argv[1:]]
 cs=[c for c in cs if c['kind']=='wp']
 b.dump(b.SOURCES/'blog_candidates.json',configs())
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for r in ex.map(wp,cs):print(json.dumps(r,ensure_ascii=True),flush=True)
 b.inventory()
if __name__=='__main__':main()
