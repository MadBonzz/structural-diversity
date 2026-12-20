"""New multilingual prompts implementing the SlopShape discovery procedure."""
import worker_runtime as rt
from expanded_pipeline import BASE
S,B,SS=rt.S,rt.B,rt.SS
obj,arr,enum=rt.obj,rt.arr,rt.enum
FIELD=obj(id=S,name=S,level=enum('global','local'),definition=S,response_guidance=S)
DIM=dict(id=S,name=S,definition=S,scope=S,style=B,fields=arr(FIELD))
FEATURE=obj(dimension=S,name=S,question=S,type=enum('binary','categorical','multiselect','ordinal','scale'),options=arr(obj(value=S,definition=S)),applicability=S,evidence_rule=S,counterexample=S,confounds=SS,observation_ids=SS)
rt.SCHEMAS.update({
 'paper_schema':obj(dimensions=arr(obj(**DIM,supporting_text_ids=SS,cautions=SS)),coverage_gaps=SS),
 'paper_reconcile':obj(dimensions=arr(obj(**DIM)),merge_log=SS,unresolved=SS),
 'paper_template':obj(dimensions=arr(obj(id=S,fields=arr(obj(id=S,description=S,evidence=SS,not_applicable=B)))),source_limitations=SS),
 'paper_compare':obj(differences=arr(obj(dimension=S,description=S,evidence=arr(obj(source=S,quote=S)),possible_confound=S)),commonalities=arr(obj(dimension=S,description=S)),limitations=SS),
 'paper_features':obj(features=arr(FEATURE),coverage_gaps=SS),
 'paper_quality':obj(reviews=arr(obj(feature_id=S,exhaustive_resolvable_values=B,text_only=B,self_explanatory=B,single_construct=B,decision=enum('retain','reject'),reason=S))),
 'paper_style':obj(reviews=arr(obj(feature_id=S,dependence=enum('high','medium','low'),reason=S))),
})
SCHEMA=BASE+"""Derive a descriptive schema bottom-up from the supplied human texts.
Aim for 8-12 dimensions describing meaningful variation. Cover narrative and
expository forms where supported. Do not propose a detector, rank writing quality,
hypothesize source differences, or reuse a pre-existing rubric. Each dimension
needs 3-6 descriptive fields: at least two global (whole-text) and one local
(passages/transitions/events/moves). Fields support template extraction rather
than being final closed-menu features. Consolidate prose texture into exactly one
Writing Style dimension. Other dimensions describe content organization, voices,
support and development. Distinguish these from topic, language identity, author,
length and quality. Allow genre-specific applicability; do not force essays into
story categories or vice versa. Analyze all languages directly; write definitions
in English. Cite supporting text IDs and coverage gaps. Use unique snake_case
dimension IDs and field IDs unique within each dimension. Return exact JSON.
"""
RECONCILE=BASE+"""Consolidate the three independent human-text schema proposals.
Retain dimensions supported by at least two proposals, or strong concrete evidence
in one; document inclusion reasons in the merge log. Merge synonyms but preserve
distinct constructs. Aim for 8-12 dimensions, each with 3-6 fields, at least two
global and one local. Keep exactly one explicit Writing Style dimension. Do not
use old project rubrics, target feature counts or assumed source contrasts.
Preserve applicability for narrative/expository forms and linguistic registers.
Write in English; report disagreements and gaps. Return exact JSON.
"""
TEMPLATE=BASE+"""Describe TEXT using every SCHEMA dimension and field exactly once.
Provide compact, concrete descriptions of observed organization. Global fields
cover the whole work; local fields locate representative instances. Attach short
exact quotes from TEXT for every applicable field, preserving original language.
Write descriptions in English. Mark absent/inapplicable fields not_applicable and
explain; do not force them into the text. Do not infer provenance, author, human/AI
identity, quality, or absent facts. Be concise but complete. Return exact JSON.
"""
COMPARE=BASE+"""Compare ALL supplied anonymized templates side by side. These
independent texts address matched commissioned content. Never infer their identities
or rank quality. Examine each schema dimension for divergences and shared patterns.
Identify structural/stylistic variation that could yield source-independent
questions. Do not treat different topics alone as structure. Each difference must
quote exact evidence already present in that dimension of at least two distinct
source templates. Note potential content, length, commission or extraction
confounds without automatically excluding them. If only two sources are supplied,
compare those two and do not invent a third. Write concise English observations;
retain original-language evidence verbatim. Return exact JSON.
"""
FEATURES=BASE+"""Act as specialist for DIMENSION. Independently use ALL anonymized
cross-source observations to discover questions describing recurring variation
within this dimension. Do not infer which source is human or optimize for an
assumed group difference. Each question must be answerable for ONE new text with
no commission, pair, author identity or external knowledge. Choose binary,
categorical, multiselect, ordinal or scale answers with an exhaustive concrete
menu, no 'other' escape category, and nonoverlapping options except multiselect.
Explain ordering for ordinal/scale menus. State applicability and evidence rules;
missing/inapplicable is not automatically a substantive no. Avoid quality
judgments, opaque jargon and compound constructs. Dominant/primary judgments are
acceptable when interpretable. Set no target feature count. Do not discard a
feature merely because it describes surface presentation: answerability, style
and format audits are separate. Give supporting observation IDs, counterexamples
and confounds. Write English questions/menus applicable directly to source texts
in every language, not questions that merely identify languages. Return exact JSON.
"""
QUALITY=BASE+"""Independently screen every candidate ID without rewriting it.
Reject if no defensible mapping to collectively exhaustive menu values exists;
if outside-text facts are needed; if jargon/coined terms need an unavailable
training manual; or if independent judgments are combined and can genuinely
conflict. Set each criterion boolean and retain iff all four pass. Ordinary
editorial judgment, adjacent-category uncertainty and dominant/primary tie-breaking
are acceptable. Style or formatting alone is not a reason to reject. Do not use
source labels or expected discrimination. Explain specific defects. Return JSON.
"""
STYLE=BASE+"""Independently rate every feature's dependence on prose texture.
HIGH: answering requires prose texture itself. MEDIUM: content partly answers but
prose materially informs the answer. LOW: primarily content/structure with prose
incidental. Assess question and menu, not just dimension name. Do not judge
quality, usefulness or expected source discrimination. Give one rating and
concrete reason per ID. Return exact JSON.
"""
def exact(found,expected,label):
 if len(found)!=len(set(found)) or set(found)!=set(expected):raise rt.WorkerDataError(label+': exact unique coverage required')
def validate(stage,out,payload):
 rt.validate_output(stage,out,payload);family=rt.family(stage)
 if family in ('paper_schema','paper_reconcile'):
  dims=out['dimensions'];exact([d['id'] for d in dims],{d['id'] for d in dims},'Dimensions')
  if not dims or sum(d['style'] for d in dims)!=1:raise rt.WorkerDataError('Exactly one style dimension required')
  for d in dims:
   for k in ('id','name','definition','scope'):rt.nonempty(d[k],k)
   fields=d['fields'];exact([f['id'] for f in fields],{f['id'] for f in fields},'Fields')
   if not 3<=len(fields)<=6 or sum(f['level']=='global' for f in fields)<2 or not any(f['level']=='local' for f in fields):raise rt.WorkerDataError('Require 3-6 fields, >=2 global and >=1 local')
   for f in fields:
    for k in ('id','name','definition','response_guidance'):rt.nonempty(f[k],k)
   if family=='paper_schema' and (not d['supporting_text_ids'] or not set(d['supporting_text_ids'])<={t['id'] for t in payload['texts']}):raise rt.WorkerDataError('Unknown/missing supporting text IDs')
 elif family=='paper_template':
  schema={d['id']:d for d in payload['schema']};exact([d['id'] for d in out['dimensions']],schema,'Template dimensions')
  for d in out['dimensions']:
   exact([f['id'] for f in d['fields']],[f['id'] for f in schema[d['id']]['fields']],'Template fields')
   for f in d['fields']:
    rt.nonempty(f['description'],'Description')
    if not f['not_applicable'] and not f['evidence']:raise rt.WorkerDataError('Applicable field needs evidence')
    for quote in f['evidence']:
     if not quote or quote not in payload['text']:
      raise rt.WorkerDataError('Evidence must be an exact nonempty span; dimension='+d['id']+'; field='+f['id']+'; offending quote='+repr(quote)+'. Copy a contiguous substring exactly from the source; do not paraphrase or normalize punctuation.')
 elif family=='paper_compare':
  dims={d['id'] for d in payload['schema']}
  for diff in out['differences']:
   if diff['dimension'] not in dims:raise rt.WorkerDataError('Unknown dimension')
   if len({e['source'] for e in diff['evidence']})<2:raise rt.WorkerDataError('Need evidence from >=2 sources')
   for ev in diff['evidence']:
    if ev['source'] not in payload['templates']:raise rt.WorkerDataError('Unknown source')
    dim=next(d for d in payload['templates'][ev['source']]['dimensions'] if d['id']==diff['dimension'])
    allowed=[q for f in dim['fields'] for q in f['evidence']]
    if ev['quote'] not in allowed:raise rt.WorkerDataError('Quote must equal template evidence; dimension='+diff['dimension']+'; source='+ev['source']+'; invalid='+repr(ev['quote'])+'; allowed exact quotes='+repr(allowed)+'. Reassess the observation if these quotes do not support it. Do not use evidence from another dimension or invent evidence.')
  if any(c['dimension'] not in dims for c in out['commonalities']):raise rt.WorkerDataError('Unknown commonality dimension')
 elif family=='paper_features':
  allowed={o['id'] for o in payload['observations']}
  for f in out['features']:
   if f['dimension']!=payload['dimension']['id']:raise rt.WorkerDataError('Wrong dimension')
   if not f['observation_ids'] or not set(f['observation_ids'])<=allowed:raise rt.WorkerDataError('Unknown/missing observation IDs')
   values=[o['value'] for o in f['options']];exact(values,set(values),'Menu')
   if len(values)<2 or (f['type']=='binary' and len(values)!=2):raise rt.WorkerDataError('Invalid menu cardinality')
   for k in ('name','question','applicability','evidence_rule','counterexample'):rt.nonempty(f[k],k)
 elif family in ('paper_quality','paper_style'):
  exact([r['feature_id'] for r in out['reviews']],[f['id'] for f in payload['features']],'Reviews')
  for r in out['reviews']:
   rt.nonempty(r['reason'],'Review reason')
   if family=='paper_quality':
    passed=all(r[k] for k in ('exhaustive_resolvable_values','text_only','self_explanatory','single_construct'))
    if (r['decision']=='retain')!=passed:raise rt.WorkerDataError('Contradictory screen verdict')
 return out
