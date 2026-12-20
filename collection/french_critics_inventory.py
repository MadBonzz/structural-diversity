from common import *
from lxml import html
import json,concurrent.futures
jobs=[('Ferdinand Brunetière','Auteur:Ferdinand Brunetière'),('René Doumic','Auteur:René Doumic'),('Émile Faguet','Auteur:Émile Faguet'),('Adolphe Brisson','Auteur:Adolphe Brisson'),('Théodore de Banville','Contes bourgeois'),('Émile Zola','Le Capitaine Burle (Recueil)'),('Jean Lorrain','Sensations et Souvenirs')]
def one(j):
 a,t=j;u='https://fr.wikisource.org/wiki/'+t.replace(' ','_')
 try:
  raw=fetch(u);d=html.fromstring(raw);p=d.xpath('//*[@id="mw-content-text"]')[0]
  links=[{'text':' '.join(e.text_content().split()),'href':e.get('href'),'context':' '.join(e.getparent().text_content().split())[:350]} for e in p.xpath('.//a[@href]') if (e.get('href') or '').startswith('/wiki/') and 'new' not in e.get('class','')]
  print(a,t,len(links),flush=True);return {'author':a,'title':t,'url':u,'links':links}
 except Exception as e:print(a,t,str(e),flush=True);return {'author':a,'title':t,'error':str(e)}
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  out=list(ex.map(one,jobs));(ROOT/'data/french_critics_inventory.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
