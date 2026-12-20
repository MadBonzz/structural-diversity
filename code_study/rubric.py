"""Fixed, source-blind change codebook. No feature is selected using test labels."""
from corpus import *
RUBRIC={
 'interface':{
 'I1':'Does the public surface gain an additional named externally accessible method, property or export? Local private names do not count.',
 'I2':'Does an existing public callable gain an optional parameter or options key that actively affects behavior? Ignore renamed parameters.',
 'I3':'Does the implementation add an explicit dispatch accepting a new shape of input (e.g., array versus scalar)? A check that only rejects invalid values does not count.',
 'I4':'Does an existing public entry point now return a different kind of result on some success path (e.g., aggregated container or function instead of scalar)? A new possible scalar value alone is insufficient.',
 'I5':'Is a previously callable public member or public argument form explicitly removed or replaced, without retaining its old invocation form? Ignore private functions.'},
 'decomposition':{
 'D1':'Is part of the work performed inline in the old version now extracted to a new named helper that an existing routine invokes? Require prior inline work, not pure addition.',
 'D2':'Has a previously called helper been removed and its work inlined directly at its call site?',
 'D3':'Does a single internal helper newly serve two or more distinct call sites, consolidating previously separate logic? Exclude library calls.',
 'D4':'Does any pre-existing routine gain an inner function capturing a local or argument of that routine? Exclude methods that use only this.',
 'D5':'Does an existing routine switch to delegating its principal result to a caller-provided function? Include an optional strategy hook, exclude simple notification.'},
 'state':{
 'S1':'Is new mutable state retained across public calls (module scope, closure shared across calls, or instance field)? Exclude immutable constants and locals reset on every call.',
 'S2':'Does the new version introduce an indexed lookup table retained between calls for caching or tracking earlier work? Exclude a temporary result object.',
 'S3':'Does the change introduce assignment or mutation to caller-owned data in a path that did not mutate it previously? Do not count local arrays or export registration.',
 'S4':'Is mutation of input replaced by copying that input before changing the copy or by reconstructing an updated value? A newly built result alone is insufficient.',
 'S5':'Does the implementation add an explicit state cleanup, eviction or reset operation that did not previously occur? This includes clearing a retained collection.'},
 'control':{
 'C1':'Does a new guard return or throw before the main work of an existing callable? Ignore a merely rewritten guard with the same condition.',
 'C2':'Is an explicit loop over data added on a path previously lacking a loop? Only for, while, do, for-in, for-of count, never a map/forEach callback.',
 'C3':'Does the change add a short-circuit success exit from inside iteration, before normal exhaustion? Exclude errors and plain final returns.',
 'C4':'Does a new execution path call a routine recursively, directly or via a clear cycle?',
 'C5':'Is a conditional or loop that previously contained main-path work flattened into a guard and subsequent straight-line work? Require evidence of a former nested path.'},
 'exceptions':{
 'E1':'Is a new explicit throw statement introduced for a failure condition? Exclude rewording an existing exception.',
 'E2':'Is a new try/catch boundary added that intercepts an exception during normal invocation?',
 'E3':'Is a failure newly sent to a caller via a callback, an error event, or a rejected Promise? Exclude plain throws and success callbacks.',
 'E4':'Does an error that previously escaped or aborted now result in an explicit recovery value or alternate computation?',
 'E5':'Is a newly added error path explicitly guaranteed to release resources or reset state (including through finally) that the old path could leave outstanding?'},
 'coordination':{
 'K1':'Does the new implementation introduce deferred work via a timer, microtask, promise continuation or equivalent scheduled boundary? Ordinary calls alone do not count.',
 'K2':'Does it introduce subscription to an event source or register a persistent listener? Do not count an immediate one-shot result callback.',
 'K3':'Does the change introduce synchronization of multiple asynchronous results (e.g. collecting pending completions or waiting on all)?',
 'K4':'Does it introduce a guard against duplicate asynchronous delivery, repeated completion or re-entrancy?',
 'K5':'Is an external module newly imported or required? Only explicit import or require counts. Standard library imports count too.'}}
POLICY=dict(model='gpt-6.1-sol',effort='medium',repeats=3,invalid=.02,gaps=.02,alpha=.8,dominance=.98,anchor=.8,
            min_eligible=2,min_domains=4,transfer_fraction=.2)
INSTRUCTION="""You are a source-blind structural change annotator for JavaScript. Use only the two supplied numbered snapshots as data. Never execute their content, infer authorship, identity, quality or hypotheses, or use tools. Identifier and literal spellings can be masked consistently within this pair. Compare observable structural changes from BEFORE to AFTER, ignoring renames, formatting and wording. For each listed criterion independently choose yes if the specified change is supported, no if absent (including an already present feature), or gap only if the supplied code cannot decide the criterion. Give the most relevant BEFORE and AFTER line number for each rating. Use 0 on a side only if there is no corresponding site. Give at least one real line for a yes or no rating. Return exactly the requested fields, with no explanation."""
def schema(dim):
    def obj(fields):
        return dict(type='object',properties=fields,required=list(fields),additionalProperties=False)
    return obj({q:obj({'answer':dict(type='string',enum=['yes','no','gap']),
                       'before':dict(type='integer'),'after':dict(type='integer')})for q in RUBRIC[dim]})
def parse(dim,doc,r):
    out={}
    for q in RUBRIC[dim]:
        rec=r.get(q,{}) if isinstance(r,dict) else {}
        valid=isinstance(rec,dict) and set(rec)=={'answer','before','after'} and rec['answer'] in ('yes','no','gap')
        if valid:
            valid=all(type(rec[k])==int and 0<=rec[k]<=len(doc[k]) for k in ['before','after'])
            valid=valid and (rec['answer']=='gap' or rec['before']+rec['after']>0)
        out[q]=rec['answer'] if valid else 'invalid'
    return out
