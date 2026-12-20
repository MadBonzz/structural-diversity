"""Mechanical evidence-boundary correction; never rewrite quoted source wording."""
import copy
VERSION='exact_inner_span_boundary_quotes_v1'
PAIRS=(('"','"'),("'","'"),('“','”'),('‘','’'),('«','»'))
def normalize(stage,output,payload):
 result=copy.deepcopy(output);changes=[]
 if stage!='paper_template':return result,changes
 text=payload['text']
 for dim in result['dimensions']:
  for field in dim['fields']:
   for i,quote in enumerate(field['evidence']):
    if quote and quote in text:continue
    for left,right in PAIRS:
     if len(quote)>2 and quote.startswith(left) and quote.endswith(right):
      inner=quote[1:-1]
      if inner.strip() and inner in text:
       field['evidence'][i]=inner
       changes.append({'dimension':dim['id'],'field':field['id'],'index':i,'original':quote,'exact_span':inner,'first_source_offset':text.index(inner),'rule':VERSION})
       break
 return result,changes
