import fs from 'node:fs/promises';
import crypto from 'node:crypto';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));
const read=async p=>fs.readFile(root+p,'utf8');
const json=async p=>JSON.parse(await read(p));
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
function csv(s){
 s=s.replace(/^\uFEFF/,'');const pattern=/("(?:[^"]|"")*"|[^,\r\n]*)(,|\r?\n|$)/gy;let records=[],row=[],match;
 while(pattern.lastIndex<s.length && (match=pattern.exec(s))){let value=match[1];if(value.startsWith('"'))value=value.slice(1,-1).replace(/""/g,'"');row.push(value);if(match[2]!==','){records.push(row);row=[];}if(!match[2])break;}
 if(row.length)records.push(row);const head=records.shift();return records.filter(r=>r.length>1).map(r=>Object.fromEntries(head.map((h,i)=>[h,r[i]||''])));
}
const old=csv(await read('analysis_run/corpus/expanded_human_texts.csv'));
const current=csv(await read('corpus_v2/human_texts.csv'));
const candidates=(await read('corpus_v2/screened_candidates.jsonl')).split('\n').filter(Boolean).map(JSON.parse);
const oldId=new Map(old.map(r=>[r.work_id,r]));
const currentId=new Map(current.map(r=>[r.work_id,r]));
const currentHash=new Map(current.map(r=>[r.author+'|'+hash(r.text),r]));
const candidateHash=new Map(candidates.map(r=>[r.author+'|'+hash(r.text),r]));
const currentAuthors=new Set(current.map(r=>r.language+'|'+r.author));
const norm=s=>s.replace(/\s+/g,' ').trim();
const normHash=new Map(current.map(r=>[r.author+'|'+hash(norm(r.text)),r]));
const title=s=>s.toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
const currentTitle=new Map(current.map(r=>[r.language+'|'+r.author+'|'+title(r.title),r]));
function matching(id,sourceHash){
 const o=oldId.get(id);if(!o)return {category:'source_not_found'};
 if(sourceHash && sourceHash!==hash(o.text))return {category:'saved_source_hash_mismatch',old:o};
 let n=currentHash.get(o.author+'|'+hash(o.text));
 if(n)return {category:'selected_exact',old:o,current:n};
 n=currentId.get(id)||currentTitle.get(o.language+'|'+o.author+'|'+title(o.title));
 const nw=normHash.get(o.author+'|'+hash(norm(o.text)));
 if(nw)return {category:'selected_whitespace_only',old:o,current:nw};
 if(n)return {category:'selected_content_changed',old:o,current:n};
 if(candidateHash.has(o.author+'|'+hash(o.text)))return {category:currentAuthors.has(o.language+'|'+o.author)?'eligible_unselected_same_author':'eligible_author_not_selected',old:o};
 return {category:currentAuthors.has(o.language+'|'+o.author)?'not_in_screened_pool':'author_not_retained',old:o};
}
const entries=[];let historical={briefs:0,api_complete:{},api_cannot_complete:{},legacy_sol:0};
for(const id of await fs.readdir(root+'analysis_api_run/works')){
 let s,b;try{s=await json('analysis_api_run/works/'+id+'/summary.json');b=await json('analysis_api_run/works/'+id+'/brief.json');}catch{continue;}
 const match=matching(id,s.source_hash),brief=b.brief||s.brief;
 const usable=brief?.source_usable===true;
 if(usable)historical.briefs++;
 const row={old_work_id:id,current_work_id:match.current?.work_id||null,language:match.old?.language,author:match.old?.author,title:match.old?.title,category:match.category,brief_present:usable,brief_audit:b.audit?.verdict||s.brief_audit?.verdict||null,source_hash_verified:!!match.old&&s.source_hash===hash(match.old.text),commission:b.commission||s.commission,mirrors:{}};
 for(const provider of ['groq','gemini','cohere']){
  let g;try{g=await json('analysis_api_run/works/'+id+'/'+provider+'_generated.json');}catch{continue;}
  const rec=g.api_record,output=rec?.output;
  const complete=output?.completion_status==='complete'&&typeof output.text==='string'&&output.text.trim().length>0;
  const bucket=complete?historical.api_complete:historical.api_cannot_complete;bucket[provider]=(bucket[provider]||0)+1;
  let audit;try{audit=await json('analysis_api_run/works/'+id+'/'+provider+'.json');}catch{}
  row.mirrors[provider]={complete,completion_status:output?.completion_status,model:rec?.model_returned||rec?.model_requested,fingerprint_matches_brief:g.fingerprint===b.fingerprint,generated_fingerprint:g.fingerprint,brief_fingerprint:b.fingerprint,audit:audit?.fingerprint===g.fingerprint?{verdict:audit.audit?.verdict,accepted:audit.accepted,length_ok:audit.length_ok}:null};
 }
 entries.push(row);
}
const legacy=[];
for(const f of await fs.readdir(root+'analysis_api_run/legacy_sol')){
 if(!f.endsWith('.json'))continue;
 const s=await json('analysis_api_run/legacy_sol/'+f),m=matching(s.work_id,s.source_hash);
 historical.legacy_sol++;
 legacy.push({work_id:s.work_id,current_work_id:m.current?.work_id,category:m.category,language:m.old?.language,author:m.old?.author,status:s.status,brief_audit:s.brief_audit?.verdict,mirror_audit:s.mirror_audit?.verdict,length_within_requested_range:s.length_within_requested_range,mirror_keys:Object.keys(s.mirror||{})});
}
function aggregate(es){
 const result={mirror_audits:{},briefs:es.filter(e=>e.brief_present).length,brief_audits:{},api_complete:{groq:0,gemini:0,cohere:0},api_fingerprint_mismatches:0,all_three_models:0,texts_with_any_api_mirror:0};
 for(const e of es){
  if(e.brief_present)result.brief_audits[e.brief_audit||'missing']=(result.brief_audits[e.brief_audit||'missing']||0)+1;
  let n=0;
  for(const p of ['groq','gemini','cohere'])if(e.mirrors[p]?.complete){result.api_complete[p]++;n++;const verdict=e.mirrors[p].audit?.verdict||'not_audited';result.mirror_audits[verdict]=(result.mirror_audits[verdict]||0)+1;if(!e.mirrors[p].fingerprint_matches_brief)result.api_fingerprint_mismatches++;}
  if(n)result.texts_with_any_api_mirror++;if(n===3)result.all_three_models++;
 }
 result.total_api_mirrors=Object.values(result.api_complete).reduce((a,b)=>a+b,0);return result;
}
const categories={};for(const category of [...new Set(entries.map(e=>e.category))])categories[category]=aggregate(entries.filter(e=>e.category===category));
const byLanguage={};for(const l of ['English','French','Chinese'])byLanguage[l]=aggregate(entries.filter(e=>e.category==='selected_exact'&&e.language===l));
const legacyCounts={};for(const l of legacy)legacyCounts[l.category]=(legacyCounts[l.category]||0)+1;
const exact=entries.filter(e=>e.category==='selected_exact');
const result={corpus:'corpus_v2/human_texts.csv',corpus_sha256:hash(await read('corpus_v2/human_texts.csv')),historical,categories,exact_by_language:byLanguage,legacy_counts:legacyCounts,legacy_exact_details:legacy.filter(x=>x.category==='selected_exact'),notes:['Exact source identity establishes reuse candidates, not quality acceptance.','Fingerprint must match the saved current brief before reusing a mirror.','Non-complete API responses are excluded from mirror counts.','No corpus selection or generation state was modified.'],entries,legacy};
await fs.mkdir(root+'analysis_diagnostics/reuse_v2',{recursive:true});
await fs.writeFile(root+'analysis_diagnostics/reuse_v2/report.json',JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({historical,categories,exact_by_language:byLanguage,legacy_counts:legacyCounts,legacy_exact_details:result.legacy_exact_details}));
