'use strict'
const fs=require('node:fs')
const acorn=require('internal/deps/acorn/acorn/dist/acorn')
// Use a lexical token representation, not executable source. Remove comments and whitespace,
// preserve structural syntax, and replace user names consistently inside each comparison.
const publicNames=new Set(('module exports require default constructor prototype this window document globalThis process Object Array Boolean String Number Date Error TypeError RegExp Map Set WeakMap WeakSet Symbol JSON Promise all allSettled resolve reject then catch finally setTimeout clearTimeout setImmediate queueMicrotask nextTick callback cb done err error fail success failure on off once emit addEventListener removeEventListener removeListener push pop shift unshift splice slice concat length entries keys values isArray hasOwnProperty forEach map reduce filter find every some includes indexOf join split replace assign create freeze defineProperty get set has delete clear reset close destroy release remove abort apply call bind undefined NaN Infinity arguments true false null get set async await of from as static').split(' '))
function pair([a,b]){
 const aliases=new Map()
 function tag(k,v){
  const id=k+':'+v
  if(!aliases.has(id))aliases.set(id,k+aliases.size)
  return aliases.get(id)
 }
 function clean(src){
  const out=[]
  let row=[]
  const flush=()=>{if(row.length)out.push(row.join(' '));row=[]}
  for(const t of acorn.tokenizer(src,{ecmaVersion:'latest',allowHashBang:true})){
   const label=t.type.label
   let s=src.slice(t.start,t.end)
   if(label==='name'||label==='privateId')s=publicNames.has(s)?s:tag('id',s)
   else if(label==='string'||label==='template')s=publicNames.has(t.value)?JSON.stringify(t.value):tag('str',t.value)
   else if(label==='regexp')s=tag('pattern',s)
   else if(label==='num'&&s!=='0'&&s!=='1')s=tag('num',s)
   if(['var','let','const'].includes(s))s='declare'
   if(s==='}')flush()
   if(s!==';')row.push(s)
   if(['{','}',';'].includes(s)||row.length===20)flush()
  }
  flush()
  if(!out.length)throw Error('empty')
  return out
 }
 return {before:clean(a),after:clean(b)}
}
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(pair)))
