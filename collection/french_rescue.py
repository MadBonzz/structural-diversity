from french_inventory import one
from common import *
from lxml import html
import concurrent.futures,json
jobs=[(a,i) for a,ids in {'Pierre Louÿs':[36900,51725],'Édouard Corbière':[15732,17353,18111,18296],'Charles Monselet':[61318,63470,63543]}.items() for i in ids]
wiki=[('Léon Bloy','Histoires désobligeantes'),('Léon Bloy','Sueur de Sang'),('François Coppée','Contes en prose'),('Émile Zola','Naïs Micoulin'),('Émile Zola','Le Capitaine Burle'),('Jules Renard','La Lanterne sourde'),('Jules Renard','Sourires pincés'),('Jean Lorrain','Sensations et Souvenirs'),('Théodore de Banville','Contes bourgeois'),('Théodore de Banville','Contes féeriques'),('Octave Mirbeau','Auteur:Octave Mirbeau'),('Marie-Catherine d’Aulnoy','Auteur:Marie-Catherine d’Aulnoy')]
def wone(j):
 a,t=j;u='https://fr.wikisource.org/wiki/'+t.replace(' ','_')
 try:
  b=fetch(u);d=html.fromstring(b);p=d.xpath('//*[@id="mw-content-text"]')[0]
  links=[{'text':' '.join(e.text_content().split()),'href':e.get('href')} for e in p.xpath('.//a[@href]') if (e.get('href') or '').startswith('/wiki/')]
  out={'author':a,'title':t,'url':u,'links':links,'intro':' '.join(p.text_content().split())[:2000]}
  print(a,t,'OK',len(links),flush=True);return out
 except Exception as e: print(a,t,'FAIL',str(e),flush=True);return {'author':a,'title':t,'error':str(e)}
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  out=list(ex.map(one,jobs));(ROOT/'data/french_books_rescue.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  out=list(ex.map(wone,wiki));(ROOT/'data/french_wiki_rescue.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
