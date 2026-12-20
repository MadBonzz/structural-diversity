"""Render the detailed text report from the verified analysis snapshot using ReportLab."""
import csv,json,math,textwrap
from pathlib import Path
from statistics import median
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.lib.pagesizes import letter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
out=ROOT/'output/pdf'
out.mkdir(exist_ok=True,parents=True)
doc=out/'Writing_breadth_RQ1-RQ3.pdf'
def read(name):return json.loads((HERE/name).read_text(encoding='utf8'))
def rows(name):
    with (HERE/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
manifest=read('manifest.json');rq=read('rq1_inference.json');extra=read('diagnostics.json')
authorrows=read('rq1.json')['author_results']
assert manifest['counts']==dict(matched=523,held=1,excluded=76)
assert len(authorrows)==60 and extra['verified_contrasts']==170
models=['groq','cohere','both'];langs=['English','French','Chinese']
names={'groq':'GPT-OSS','cohere':'Aya','both':'Both'}
metrics={(r['train'],r['test'],int(r['n']),r['method']):r for r in rows('metrics.csv')}
comps={(r['train'],int(r['n']),r['method'],r['baseline']):r for r in rows('comparisons.csv') if r['train']==r['test']}
language={(r['language'],r['train'],int(r['n']),r['method'],r['subset']):r for r in rows('language_model_metrics.csv')}
def M(t,n=10,m='combined',test=None):return metrics[t,test or t,n,m]
def pct(x,d=2):return f'{100*float(x)+1e-10:.{d}f}%'
def sign(x,d=2):return f'{x:+.{d}f}' if abs(x)>.5*10**-d else f'{0:.{d}f}'
ba='balanced_accuracy'
def acc(t,n=10,m='combined'):return pct(M(t,n,m)[ba])
def ci(row,key=ba,d=2):
    return ' to '.join(f'{100*float(row[key+s]):.{d}f}'for s in ('_low','_high'))
fontdir=Path('C:/Windows/Fonts')
for n,f in [('B','calibrib.ttf'),('R','calibri.ttf'),('I','calibrii.ttf'),('G','georgia.ttf'),('GB','georgiab.ttf'),('ZH','msyh.ttc')]:
    fm.registerFont(TTFont(n,str(fontdir/f)))
W,H=letter
pdf=canvas.Canvas(str(doc),pagesize=letter,pageCompression=1)
pdf.setTitle('Writing breadth and source detection | RQ1-RQ3')
pdf.setAuthor('Human breadth project')
ink='#142E3D';muted='#486172';blue='#295A9B';green='#086E64';pale='#EAF5F2'
orange='#A84522';tan='#F9F0EA';soft='#F2F5F7';line='#CDDBDF';white='#FFFFFF'
L=42;R=W-L;A=R-L
pno=0
def rect(x,y,w,h,color):
    pdf.setFillColor(HexColor(color));pdf.rect(x,H-y-h,w,h,stroke=0,fill=1)
def rule(x1,y1,x2,y2,color=line,lw=.6):
    pdf.setStrokeColor(HexColor(color));pdf.setLineWidth(lw);pdf.line(x1,H-y1,x2,H-y2)
def dot(x,y,r,color):
    pdf.setFillColor(HexColor(color));pdf.circle(x,H-y,r,fill=1,stroke=0)
def txt(x,y,t,size=11,font='R',color=ink,align='l',width=None):
    t=str(t)
    if width:
        while fm.stringWidth(t,font,size)>width and size>7.1:size-=.15
        if fm.stringWidth(t,font,size)>width+.1:print('OVERFLOW',pno,t)
    pdf.setFillColor(HexColor(color));pdf.setFont(font,size)
    {'l':pdf.drawString,'r':pdf.drawRightString,'c':pdf.drawCentredString}[align](x,H-y,t)
def para(y,t,x=L,w=A,size=11.65,leading=15.5,color=ink,font='R',limit=None):
    for row in simpleSplit(t,font,size,w):
        txt(x,y,row,size,font,color)
        y+=leading
    if limit and y-leading>limit:print('CHECK',pno,t[:38],round(y-leading),'limit',limit)
    return y
def head(y,t):txt(L,y,t,14.8,'B')
def note(y,t,limit=734):return para(y,t,size=10.3,leading=13.3,color=muted,limit=limit)
def callout(y,title,body,h=76,tint=pale,accent=green):
    rect(L,y,A,h,tint);rect(L,y,3,h,accent)
    txt(L+13,y+19,title,12.3,'B',accent)
    para(y+36,body,L+13,A-28,11.1,14,limit=y+h-7)
def page(tag,title,deck):
    global pno
    if pno:pdf.showPage()
    pno+=1
    pdf.bookmarkPage('p'+str(pno));pdf.addOutlineEntry(title,'p'+str(pno))
    rect(L,27,13,4,green)
    txt(L+19,33,'HUMAN BREADTH PROJECT     /     TEXT PILOT',9.3,'B',muted)
    txt(R,33,tag.upper(),9.3,'B',green,'r')
    rule(L,44,R,44)
    txt(L,78,title,25,'G',ink,width=A)
    para(100,deck,size=12.4,leading=15.5,color=muted,limit=133)
    rule(L,748,R,748)
    txt(L,765,'RQ1 - RQ3     /     19 DEC 2026     /     EXPLORATORY STUDY',8.9,'B',muted)
    txt(R,765,f'{pno:02}   /   12',9.4,'B',green,'r')
def grid(y,labels,body,widths,al=None,h=23,fs=10.6,bold=(),bg=(),col=None):
    widths=[A*v/sum(widths) for v in widths]
    if al is None:al='l'+'r'*(len(labels)-1)
    for i,row in enumerate([labels]+body):
        assert len(row)==len(widths)
        rect(L,y,A,h,ink if i==0 else pale if i-1 in bg else soft if i%2 else white)
        x=L
        for j,(word,width,align)in enumerate(zip(row,widths,al)):
            face='B' if i==0 or j==0 or j in bold or i-1 in bg else 'R'
            if any('\u3400'<=c<='\u9fff'for c in str(word)):face='ZH'
            c=white if not i else col.get(j,ink) if col else ink
            pos=x+6 if align=='l' else x+width-6 if align=='r' else x+width/2
            txt(pos,y+h*.5+3.3,word,fs if i else min(fs,10),face,c,align,width-11)
            x+=width
        y+=h
    rule(L,y,R,y)
    return y
def legend(x,y,items):
    for label,color in items:
        dot(x,y-3.3,3.6,color);txt(x+8,y,label,10,'B',color);x+=fm.stringWidth(label,'B',10)+28
def hero(y,k,t,s):
    txt(L,y,k,11,'B',green)
    txt(L+48,y,t,15.3,'B',width=A-50)
    para(y+20,s,L+48,A-48,11.75,15.2,limit=y+66)
    rule(L,y+82,R,y+82)
page('Findings','Writing breadth and source detection',
     'How much does a writer vary the structure of their work? Can we distinguish a human collection from model responses to briefs based on those same works?')
rect(L,145,A,89,ink)
for i,(num,label)in enumerate([('523','matched prompts'),('1,569','texts rated'),('30','authors'),('3','languages')]):
    x=L+18+i*132
    if i:rule(x-18,160,x-18,218,'#416071')
    txt(x,186,num,25,'G',white);txt(x,209,label,11.2,'B','#BEE1DA')
hero(271,'RQ1','Human writing varied more in structure.',
     'Within each author’s set of works, human texts differed on 49.38% of structural answers, compared with 43.68% for GPT-OSS and 42.27% for Aya. The gap appeared in all three languages. Style showed a less consistent pattern.')
hero(382,'RQ2','Collections were easy to classify in this pilot.',
     'With both generators represented in training, balanced accuracy rose from 92.63% for one text to 98.71% for ten. Entire authors were held out from fitting. The result applies to this sample, these prompts and these generators.')
hero(493,'RQ3','Most predictive information came from answer frequencies.',
     'At ten texts, frequencies alone reached 98.46% balanced accuracy. Explicit breadth summaries alone reached 79.29%. Combining them added 0.25 percentage points over frequencies, with an interval that includes zero.')
callout(605,'What carries over to code',
        'The strongest writing result compares multiple independent works within an author. The code study measured changes along one short history per repository. A closer comparison would sample multiple comparable development tasks inside each repository.',89)
note(715,'This report uses all fully scored matches. One O. Henry request remains on hold. All results are exploratory, especially where text lengths differ or the analysis followed an interim result.')
page('Design   /   sample','What the experiment compared',
     'Each matched work links a human original to two independent responses to the same source-derived brief. The authors define the task sets used for comparison.')
head(153,'From 600 planned works to 523 complete matches')
grid(166,['Language','Authors','Planned','Matched','Blog','Literary','Excluded','Held'],
     [['English',10,200,175,87,88,24,1],['French',10,200,172,81,91,28,0],['Chinese',10,200,176,91,85,24,0],['Total',30,600,523,259,264,76,1]],
     [90,56,58,63,49,58,60,39],bg=(3,))
note(300,'Blog and literary columns count matched works. Each language started with five blog and five literary authors. Authors retained 13 to 20 works, with a median of 18. All 30 supplied at least ten.')
head(352,'How a match was constructed')
for i,(a,b) in enumerate([
    ('Select works','The pilot excluded earlier sample IDs, matching bodies, same-author titles and extensive shingle overlap. A deterministic ordering selected 20 works per author.'),
    ('Write a brief','A source-only editor condensed each original into one paragraph. A separate audit allowed one repair. The writers received the brief, broad register and a length target within 15% of the original.'),
    ('Generate','GPT-OSS 120B via Groq and Cohere Aya Expanse 32B each wrote independently at temperature 1. Neither received the author name, original text or other response. They were never asked to imitate the author.'),
    ('Judge each text','GPT-6.1 Sol at medium reasoning effort received text and rubric questions without source labels. It scored 12 dimensions separately in one pass per text, yielding 18,828 scored dimension results.')]):
    y=375+i*66
    txt(L,y,a,11.2,'B',green)
    para(y,b,L+101,A-101,11.35,14.4,limit=y+44)
callout(633,'What was lost',
        'Of 76 exclusions, 23 had unusable briefs, 11 had invalid brief or audit output, and 42 failed at the writing stage. The remaining hold was kept separate. No shorter replacement texts or later trial generations enter the estimates.',86,tan,orange)
page('RQ1   /   Within-author variation','Human texts varied more in structure',
     'Breadth is the average fraction of rubric answers that differ between two works by the same author or between the corresponding outputs of one generator. Positive gaps favor humans.')
def forest(y,fam):
    order=[(l,t)for l in ['Pooled']+langs for t in models[:2]]
    x0,x1=240,410
    def x(v):return x0+(v+5)*(x1-x0)/16
    rect(L,y,A,22,ink)
    for xx,tx,align in [(L+6,'Sample','l'),(133,'Writer','l'),(222,'Gap','r'),(325,'95% interval, pp','c'),(479,'Positive','r'),(R-6,'Adj. p','r')]:
        txt(xx,y+14,tx,9.8,'B',white,align)
    y+=22
    for i,(l,t)in enumerate(order):
        rec=next(z for z in rq if (z['language'],z['model'],z['family'])==(l,t,fam))
        c=blue if t=='groq'else orange
        if i<2:rect(L,y,A,20,pale)
        elif i//2%2:rect(L,y,A,20,soft)
        if not i%2:txt(L+6,y+13.5,l,10.6,'B')
        txt(133,y+13.5,names[t],10.1,'B',c)
        txt(222,y+13.5,sign(rec['mean_pp']),10.6,'B',ink,'r')
        rule(x(0),y,x(0),y+20,'#79909A',.8)
        lo,hi=rec['ci95_pp']
        rule(x(lo),y+10,x(hi),y+10,c,1.8)
        dot(x(rec['mean_pp']),y+10,3.2,c)
        txt(479,y+13.5,f"{rec['positive']}/{rec['authors']}",10.2,'R',ink,'r')
        pv=rec['holm_16_all']
        txt(R-6,y+13.5,'<0.0001' if pv<.0001 else f'{pv:.4f}',10.1,'R',ink,'r')
        y+=20
    rule(L,y,R,y)
    for val in [-5,0,5,10]:txt(x(val),y+12,str(val),9,'B',muted,'c')
head(150,'Structural gap in percentage points')
forest(161,'structure')
head(385,'Writing style gap in percentage points')
forest(396,'style')
para(613,'The pooled structural gap was +5.70 points against GPT-OSS (95% interval +4.64 to +6.79) and +7.10 against Aya (+6.03 to +8.20). It was positive for 29 of 30 authors against each model, and for 28 against both. All six language-specific structural comparisons survived Holm correction for 16 tests. No style comparison did.',size=11.55,leading=14.8,limit=663)
note(681,'Dots mark mean human-minus-model differences. Lines show pointwise hierarchical bootstrap intervals. Positive counts refer to authors. Adjusted p-values use two-sided author sign flips and Holm correction. A pointwise interval can exclude zero while an adjusted test remains inconclusive.')


page('RQ1   /   Interpretation','Where the structural gap appeared',
     'The largest differences concerned how texts address readers, organize material and present support. Several other dimensions showed little separation.')
head(149,'Average human-minus-model gap by dimension')
legend(48,171,[('GPT-OSS',blue),('Aya',orange)])
txt(R,171,'Percentage points',10.2,'B',muted,'r')
dims=sorted(extra['dimension'][:-1],key=lambda z:-sum(z['gaps']))
def dx(v):return 264+(v+5)*8.1
for i,d in enumerate(dims):
    y=184+i*25
    if not i%2:rect(L,y,A,25,soft)
    txt(L+5,y+16,d['dimension'],10.65,'R',ink,width=210)
    rule(dx(0),y,dx(0),y+25,'#829AA2',.7)
    for j,c in enumerate([blue,orange]):
        v=d['gaps'][j]
        yy=y+9+j*7
        rule(dx(0),yy,dx(v),yy,c,2.2)
        dot(dx(v),yy,2.25,c)
        txt(515+j*48,y+16,sign(v),10.45,'B',c,'r')
for v in [-5,0,5,10,15,20]:txt(dx(v),473,v,9.3,'R',muted,'c')
note(495,'These post hoc estimates reapply the six-document comparison separately within each dimension. Questions differ by language and availability. The bars are descriptive and do not sum to the primary estimate.')
head(544,'What a structural question captures')
para(564,'For example, the judge asks how specifically a text announces its organization, whether it acknowledges likely reader difficulties and how it presents evidence. A writer who varies these choices across works will tend to score higher on breadth.',size=11.25,leading=14.4,limit=602)
head(631,'The structural direction held in both genres')
grid(642,['Author group','Authors','Structure / GPT','Structure / Aya','Style / GPT','Style / Aya'],
     [[tag.title(),15,*[sign(z)for family in ('structure','style')for z in extra['subgroups'][tag][family]['gaps']]] for tag in ['blog','literary']],
     [105,58,100,97,80,78],fs=10.4,h=20)
note(720,'Equal author weights within group. The genre split is exploratory. Values are gaps in percentage points.')
page('RQ2   /   Collection size','More texts improved detection',
     'A logistic classifier predicted whether a collection came from a human or a generator. It received categorical rubric answers. It never saw the source text, names, briefs or counterpart scores.')
head(150,'Balanced accuracy on held-out authors')
legend(47,172,[('Rubric classifier',green),('Breadth only',blue),('Length only',orange)])
sz=[1,2,5,10]
xx=[101,243,385,527]
def yy(v):return 363-(v-.5)*328
for a in range(50,101,10):
    rule(86,yy(a/100),545,yy(a/100))
    txt(71,yy(a/100)+3.4,f'{a}%',9.4,'R',muted,'r')
for m,c in [('combined',green),('breadth',blue),('length',orange)]:
    prev=None
    for x,n in zip(xx,sz):
        if n==1 and m=='breadth':continue
        r=M('both',n,'single' if n==1 and m=='combined'else m)
        val=float(r[ba]);y=yy(val)
        if prev:rule(*prev,x,y,c,2.1)
        prev=(x,y);dot(x,y,3.9,c)
        off=15 if m=='length' and n>1 else -9
        txt(x,y+off,pct(val,1),10.25,'B',c,'c')
for x,n in zip(xx,sz):txt(x,382,f'{n} text'+('s' if n>1 else ''),10.4,'B',muted,'c')
note(405,'The pooled model gives both classes equal weight and splits the AI weight equally between writers. A single text uses one-hot answers. For larger collections the main classifier uses frequencies and breadth.')
head(458,'Pooled performance and human false positives')
tab=[]
for n in sz:
    r=M('both',n,'single' if n==1 else 'combined')
    tab.append([n,pct(r[ba]),ci(r),f"{float(r['auroc']):.4f}",pct(r['human_fpr'])])
grid(471,['Texts','Balanced accuracy','95% interval (%)','AUROC','Human false positives'],tab,[45,116,137,75,138],bg=(3,),h=21.5)
para(601,'Going from one to ten texts improved balanced accuracy by 6.08 percentage points, with a paired 95% interval from +4.33 to +7.92. Human collections mislabeled as AI fell from 8.67% to 1.17%. Most of the gain arrived by five texts.',size=11.6,leading=15.1,limit=644)
callout(659,'Why the curve stops at ten',
        'Only two authors retained 20 complete matches. Using 20 would change the sample sharply. All reported sizes use the same 30 authors, with 20 repeated draws per author.',71)
page('RQ2   /   Generalization','Language and generator checks',
     'Accuracy was high in all three languages. These are small tests of held-out authors under a shared writing and scoring protocol. They do not establish a universal detector.')
head(150,'Separate classifiers fitted within each language')
tab=[]
for lang in langs:
    for t in models[:2]:
        def lm(n,m):return language[lang,t,n,m,'all_matched'][ba]
        tab.append([lang,names[t],pct(lm(1,'single')),pct(lm(10,'combined')),pct(lm(10,'breadth')),pct(lm(10,'length'))])
grid(163,['Language','Writer','1 text','10 texts','Breadth / 10','Length / 10'],tab,[86,70,70,78,94,93],'llrrrr',h=22.5,bold=(3,))
note(338,'All cells are balanced accuracy. Each language has ten authors. Each fold holds out one blog author and one literary author. The same 104 structural and 28 style questions are used across languages.')
head(395,'Cross-generator transfer at ten texts')
tab=[]
for t,u in [('groq','groq'),('groq','cohere'),('cohere','cohere'),('cohere','groq'),('both','both')]:
    r=M(t,test=u)
    tab.append([names[t],names[u],pct(r[ba]),ci(r),f"{float(r['auroc']):.4f}",pct(r['human_fpr'])])
grid(406,['Train AI','Test AI','Accuracy','95% interval (%)','AUROC','Human FPR'],tab,[77,76,82,125,70,80],'llrrrr',h=21.7,bg=(4,))
note(555,'Training always includes human writing. Cross-generator tests reuse the same fitted decision rule and the same held-out humans. Human FPR is the share of their collections flagged as AI.')
para(604,'Training on GPT-OSS and testing on Aya yielded 98.83% balanced accuracy. The reverse yielded 95.17%. Models worked from compressed briefs created after the originals were written. This shared constraint could explain part of the transfer.',size=11.45,leading=14.6,limit=650)
callout(661,'What was actually held out',
        'Each author’s originals, both sets of generated counterparts and every sampled collection stayed in one fold. A score for a held-out author always came from a classifier fitted on other authors.',70)


page('RQ3   /   Added value','What did explicit breadth add?',
     'A difference in average breadth can be statistically clear even when adding breadth features barely changes classification. The two tests answer different questions.')
head(151,'Ten texts per collection, balanced accuracy')
tab=[]
for m,label in [('length','Length only'),('breadth','Breadth only'),('average','Average single-text scores'),('frequencies','Answer frequencies'),('combined','Frequencies + breadth')]:
    tab.append([label,*[acc(t,10,m)for t in models],ci(M('both',10,m))])
grid(165,['Input','GPT-OSS','Aya','Both','Both, 95% interval (%)'],tab,[165,82,67,68,130],h=22,bg=(4,))
head(326,'The paired comparison')
para(346,'Each row subtracts the baseline from the combined classifier on exactly the same author draws. A positive number favors explicit breadth. The AUROC differences below use a 0 to 100 scale, so 0.10 points equals 0.001 AUROC.',size=11.5,leading=14.6,limit=385)
tab=[]
for t in models:
    for m,label in [('frequencies','Frequencies'),('average','Mean prediction')]:
        q=comps[t,10,'combined',m]
        tab.append([names[t],label,sign(100*float(q[ba])),ci(q,ba),sign(100*float(q['auroc']),3),ci(q,'auroc',3)])
grid(402,['Writer','Baseline','Acc. gap','95% interval','AUC gap','95% interval'],tab,[70,103,64,99,65,114],'llrrrr',h=21,fs=10.25,bg=(4,5))
note(569,'Intervals condition on fitted folds. A zero-width AUROC change reflects two observed rankings at ceiling. At two and five texts, the pooled changes versus frequencies were -0.114 and -0.017 AUROC points.')
callout(620,'Why averages can already carry the signal',
        'For one fully observed categorical question, pairwise mismatch is determined by how often each category occurs. With five texts split 4 to 1 between answers, four of ten pairs disagree. With a 3 to 2 split, six pairs disagree. The classifier can already exploit differences in these frequencies.',100)
page('RQ3   /   Feature families','Structure and style carry different signals',
     'For this report, we refitted the ten-text detector with one family of questions at a time. This exploratory check uses the same folds, authors and sampled collections as the main study.')
head(150,'Balanced accuracy by input family')
tab=[]
for f,lab in [('structure','Structure'),('style','Style')]:
    for k,label in [('frequencies','Frequency'),('breadth','Breadth'),('combined','Both')]:
        tab.append([lab,label,*[pct(extra['by_family'][f][t][k][ba][0]) for t in models]])
grid(164,['Family','Representation','GPT-OSS','Aya','Pooled'],tab,[105,136,86,86,86],'llrrr',h=23,bg=(0,3))
para(351,'Structural frequencies alone reached 99.17% pooled accuracy. Style frequencies alone reached 94.58%, even though the style breadth gap did not survive correction. Writers can prefer different choices while varying those choices to a similar degree.',size=11.65,leading=15.15,limit=396)
head(430,'What the model actually sees')
for i,(label,text)in enumerate([
    ('Frequencies','For each rubric question, the share of texts with each observed answer. A multi-select answer is an unordered combination. These profiles can capture systematic preferences in both sources.'),
    ('Breadth','The average pairwise disagreement and, above two texts, the standard deviation of those distances. The full ten-text model has just four such numbers, two each for structure and style.'),
    ('Combined','The classifier receives both blocks. It has no access to the paired original when evaluating an AI collection. The diagnostic length models add a separate block only when explicitly labeled.')]):
    y=455+64*i
    txt(L,y,label,11.4,'B',green)
    para(y,text,L+96,A-96,11.25,14.2,limit=y+43)
callout(647,'How to interpret this diagnostic',
        'Frequency profiles retain many question-specific differences that a handful of averages discard. These inputs differ in feature count and meaning. This comparison cannot identify a unique causal mechanism.',81,tan,orange)
page('Robustness   /   Length','Length is a material limitation',
     'Both writers were given source-specific targets. The primary analysis kept all otherwise valid results, including short outputs. The two generators differed sharply in compliance.')
head(148,'Length relative to the original')
tab=[]
for row in manifest['length_checks']['by_model']:
    s=row['structure']
    tab.append([row['language'],names[row['source']],row['total'],row['short'],row['in_range'],row['long'],pct(row['median_ratio'],1),
                (sign(100*s['gap'])+' ('+str(s['authors'])+')') if s['authors']else 'No pairs'])
grid(162,['Language','Writer','N','Short','In range','Long','Median','Gap (authors)'],tab,
     [75,67,36,48,60,45,63,98],'llrrrrrr',h=22.5)
note(338,'Median is the median of each response length divided by its original length. Length counts words in English and French and Chinese characters in Chinese. The last column shows the structural gap in points among works within that model’s rounded 15% limits. Each author needs two eligible works.')
head(406,'Only seven matches met both models’ targets')
para(425,'GPT-OSS met its target on 185 of 523 works (35.4%). Aya did so on 25 (4.8%). At ten texts, length alone reached 64.33% balanced accuracy for GPT-OSS and 92.58% for Aya. A shorter response may also offer fewer opportunities for a judge to observe voices, evidence or transitions.',size=11.4,leading=14.7,limit=474)
head(506,'A closer check in English, GPT-OSS only')
tab=[]
for n in (1,2,5):
    def english(m):return language['English','groq',n,m,'within_15pct']
    chosen=english('single'if n==1 else 'combined')
    tab.append([n,pct(chosen[ba]),ci(chosen),pct(english('length')[ba]),pct(english('breadth')[ba])if n>1 else 'Unavailable'])
grid(519,['Texts','Rubric classifier','95% interval (%)','Length alone','Breadth alone'],tab,[52,119,125,106,101],h=21)
para(628,'All ten English authors retained at least five in-range works, 83 in total. The structural gap remained +6.38 points. At five texts, classification stayed strong when direct length differences gave little help.',size=11.5,leading=14.7,limit=670)
note(689,'This analysis is post hoc and changes which briefs qualify. Residual length differences and correlated features can remain. For Aya, English and French lack enough compliant works for a credible comparable test.')
page('Interpretation   /   Code study','What a parallel code study would test',
     'The text study compared many independent works within an author. The code study followed one module through three versions and compared trajectories across repositories.')
head(149,'The unit of comparison changed')
def comparebox(y,label,a,b):
    txt(L,y,label,11.3,'B',green)
    para(y,a,L+96,205,10.9,13.7,limit=y+44)
    para(y,b,L+319,209,10.9,13.7,limit=y+44)
    rule(L,y+54,R,y+54)
rect(L,161,A,22,ink)
txt(L+96,176,'Writing pilot',10.6,'B',white);txt(L+319,176,'Repository replay',10.6,'B',white)
comparebox(201,'Sample','13 to 20 complete works per author, with independent responses to each brief.','One selected module per repository. Later changes depend on earlier versions.')
comparebox(266,'Breadth','Compare pairs of works inside each author’s task set, then average over authors.','Compare trajectories between repositories, averaging their successful replays.')
comparebox(331,'Detection','Categorical profiles for 132 questions plus four variation measures at ten texts.','Means and last-minus-first changes for 22 binary criteria over two transitions.')
comparebox(396,'Coverage','523 matched briefs across 30 authors, with both writers on every brief.','28 repositories with a complete GPT-OSS trajectory. Only three qualified for Aya.')
head(479,'A closer design for a follow-up')
for i,t in enumerate([
    'Keep the repository as the unit. Sample multiple non-overlapping, functionally testable changes per repository, ideally at least ten to reproduce the writing curve.',
    'Start the human and model changes from the same prior state. Hide the historical patch and future requirements. Test equivalent behavior before measuring each change.',
    'Score each change with a validated rubric covering decomposition, control, data flow, dependencies and error handling. Compare within-repository dispersion separately from category frequencies.',
    'Hold linked repositories together. Compare one, two, five and ten changes against size, task type and test-coverage controls. Report completion failures alongside the matched comparisons.']):
    y=501+46*i
    txt(L,y,f'{i+1:02}',10.8,'B',green);para(y,t,L+27,A-27,10.95,13.5,limit=y+30)
note(690,'The existing code results are inconclusive. GPT-OSS had a -0.98 point diversity gap and 60.71% judge-based accuracy, versus 73.21% with size alone. Only 15 of 22 criteria passed transfer. These observations motivate a design check, without establishing why the code results differed.')


page('Appendix A   /   Author estimates','All 30 author comparisons',
     'Every entry uses the same briefs for the human and both model collections. Gaps are human minus model in percentage points. Positive values mean the human varied more.')
ar={(r['author'],r['family']):r for r in authorrows}
tab=[]
for lang in langs:
    for a in rows('authors.csv'):
        if a['language']!=lang:continue
        k=a['author']
        tab.append([lang,k,'Blog'if a['cohort']=='blog'else 'Lit.',a['matched'],
                    *[sign(100*ar[k,fam]['human_minus_model'][model])for fam in ('structure','style')for model in models[:2]]])
txt(385,148,'Structure',10.6,'B',green,'c');txt(507,148,'Style',10.6,'B',blue,'c')
grid(156,['Language','Author','Genre','N','GPT-OSS','Aya','GPT-OSS','Aya'],tab,
     [58,170,39,25,62,53,62,53],'lllrrrrr',h=16.65,fs=9.55,col={4:green,5:green,6:blue,7:blue})
for i in [11,21]:rule(L,156+i*16.65,R,156+i*16.65,muted,.8)
note(694,'N counts matched works. Lit. denotes historical literary prose. The two small reversals in structural breadth were Saki versus Aya and Guy de Maupassant versus GPT-OSS. Individual estimates are descriptive.')
page('Appendix B   /   Methods and sources','How to read and reproduce the estimates',
     'The pilot tests a specific generation and measurement setup. Some analysis choices followed interim results. Treat the estimates as exploratory, including the additional diagnostics in this report.')
head(143,'Judge calibration and separation of samples')
para(162,'Calibration used 60 texts from 30 author groups. Each group contributed one original and one model text. GPT-6.1 Sol scored 570 questions in 12 dimensions three times, for 2,160 calls. Pooled nominal alpha was 0.8912. Repeatability measures consistency. Human validation and formatting sensitivity remain open.',size=11.05,leading=14.1,limit=205)
grid(222,['Language','Alpha','Eligible / 570','Structural','Style','Matched works'],
     [['English','0.8883',262,205,43,175],['French','0.8988',298,243,43,172],['Chinese','0.8864',279,224,42,176]],
     [89,67,95,82,68,105],h=18.8,fs=10.1)
note(313,'Eligibility required defined alpha of at least 0.80 and invalid and menu-gap rates no greater than 2% each. The two endpoints use subsets of eligible questions. The pilot contained seven invalid answers and 26,746 menu gaps across all 570 questions per text. These were omitted from comparisons.')
para(370,'No calibration work ID recurred. Ten authors did recur on different texts. Among the other 20 authors, structural gaps were +5.80 points versus GPT-OSS and +7.95 versus Aya. Their pooled ten-text accuracy was 98.69%, using the original held-out predictions. This subgroup is a sensitivity check.',size=11.05,leading=14.1,limit=414)
head(446,'Estimation and uncertainty')
para(464,'RQ1 used 4,335 distinct within-author work pairs per endpoint. Only questions valid on all six documents in each pair counted. Ordinal differences and unordered multi-select sets used exact mismatch. Authors received equal weight. Hierarchical bootstrap intervals used 2,000 draws per language and 10,000 pooled, resampling authors within language and genre, then works. The added two-sided sign-flip tests assume symmetric author differences under the null.',size=10.95,leading=13.75,limit=525)
para(550,'RQ2 and RQ3 used five folds, nested draws without replacement and L2 logistic regression with penalty 0.01. Scaling, category filtering and imputation were fitted inside each training fold. The decision threshold was 0.5. Balanced accuracy averages the two class recalls. AUROC measures ranking. Intervals used 2,000 stratified author resamples of fixed predictions. They exclude refitting uncertainty. The 20 draws per author do not create additional independent authors.',size=10.95,leading=13.75,limit=611)
head(642,'Evidence and reproduction')
note(660,'Source files in the project include docs/breadth_rq1_rq3.md, breadth_pilot/protocol.json and the calibration_author30_v2 report. The repository comparison uses code_repos/estimates/code_repos/REPORT.md. The verified text snapshot is stored under the path below.',limit=694)
txt(L,709,'breadth_pilot/research/'+HERE.name+'/',10.5,'B',green)
txt(L,726,'See rq1_inference.json, metrics.csv, comparisons.csv, language_model_metrics.csv and diagnostics.json.',10.1,'R',muted)
assert pno==12
pdf.save()
print('Report saved',doc)
