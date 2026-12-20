from common import *
from french_inventory import one
import concurrent.futures,json
spec={
'Marcel Schwob':[49761,49943,49712,55259],
'Jules Lemaître':[19186,21215,25378,29918,27379,28286,23508],
'Jules Renard':[30226,72702], 'Théodore de Banville':[17915],
'Catulle Mendès':[73384,76252], 'Jean Lorrain':[61270,52919],
'Octave Mirbeau':[79471,66681],
}
out=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
    for r in ex.map(one,[(a,i) for a,ids in spec.items() for i in ids]):
        out.append(r);(ROOT/'data/french_books_extra.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
