"""Criterion-specific positives and explicit reversals. Never used in the classifier."""
# Only manually specified labels count as ground truth. No unlisted answers are inferred.
CONTRASTS=[
 ('I1 I2 D5','module.exports={get(x){return x}}','module.exports={get(x,fn){return fn?fn(x):x},reset(){return true}}','I5'),
 ('I3 I4 C2','module.exports=x=>x+1','module.exports=x=>{if(Array.isArray(x)){const a=[];for(const n of x)a.push(n+1);return a}return x+1}','I5'),
 ('I1 I2 I3 I4','exports.read=function(x){return x.value}','exports.read=function(x,all=false){if(Array.isArray(x))return all?x.map(y=>y.value):x[0].value;return x.value};exports.first=x=>x[0]','I5'),
 ('D1 D3','exports.a=x=>x*x+1;exports.b=y=>y*y+2','function sq(x){return x*x}exports.a=x=>sq(x)+1;exports.b=y=>sq(y)+2','D2'),
 ('D1 D3','exports.a=x=>x.slice(0,2);exports.b=x=>x.slice(0,2).length','const head=v=>v.slice(0,2);exports.a=x=>head(x);exports.b=x=>head(x).length','D2'),
 ('D4 D5 I2','module.exports=function(x){return x+1}','module.exports=function(x,fn){const f=()=>fn(x);return fn?f():x+1}',''),
 ('S1 S2 S5 I1','exports.get=x=>x*x','const cache=new Map();exports.get=x=>{if(!cache.has(x))cache.set(x,x*x);return cache.get(x)};exports.reset=()=>cache.clear()','I5'),
 ('S1 S2 S5','exports.get=x=>x.value','let m={};exports.get=x=>{if(Object.keys(m).length>40)m={};return m[x.id]||(m[x.id]=x.value)}',''),
 ('S3','module.exports=x=>({...x,ok:true})','module.exports=x=>{x.ok=true;return x}','S4'),
 ('S3','module.exports=(a,x)=>a.concat([x])','module.exports=(a,x)=>{a.push(x);return a}','S4'),
 ('C1 C5 E1','exports.a=x=>{if(x){return x.v}}','exports.a=x=>{if(!x)throw Error();return x.v}',''),
 ('C1 C5','exports.f=x=>{if(x.length){let y=x[0];return y*y}else{return 0}}','exports.f=x=>{if(!x.length)return 0;let y=x[0];return y*y}',''),
 ('C2 C3','module.exports=a=>a[0]','module.exports=a=>{for(let x of a){if(x>0)return x}return null}',''),
 ('C2 C3','module.exports=x=>false','module.exports=x=>{let i=0;while(i<x.length){if(x[i++])return true}return false}',''),
 ('C4','function f(n){return n}module.exports=f','function f(n){return n<2?1:n*f(n-1)}module.exports=f',''),
 ('C4','function walk(t){return t.n}module.exports=walk','function walk(t){return t.left?walk(t.left)+t.n:t.n}module.exports=walk',''),
 ('E2 E4','exports.read=s=>JSON.parse(s)','exports.read=s=>{try{return JSON.parse(s)}catch(err){return null}}',''),
 ('E2 E4 E5 S5','exports.read=r=>r.get()','exports.read=r=>{try{return r.get()}catch(e){return 0}finally{r.close()}}',''),
 ('E1 E5','exports.read=r=>r.get()','exports.read=r=>{try{if(!r.ok)throw Error();return r.get()}finally{r.release()}}',''),
 ('E3 K1 D4','exports.get=(x,cb)=>cb(null,x)','exports.get=(x,cb)=>setTimeout(()=>x?cb(null,x):cb(Error()),1)',''),
 ('E3 K1','exports.run=x=>x','exports.run=x=>Promise.resolve(x).then(y=>y?y:Promise.reject(Error()))',''),
 ('K2 K4 S1','exports.listen=(x,cb)=>cb(x)','exports.listen=(x,cb)=>{let done=false;x.on("data",v=>{if(done)return;done=true;cb(v)})}',''),
 ('K2 K4','module.exports=(x,cb)=>cb(x.value)','module.exports=(x,cb)=>{let sent=false;x.addEventListener("change",()=>{if(!sent){sent=true;cb(x.value)}})}',''),
 ('K3','module.exports=async a=>await a[0]()','module.exports=async a=>await Promise.all(a.map(f=>f()))',''),
 ('K3','exports.load=(a,b)=>a()','exports.load=(a,b)=>Promise.allSettled([a(),b()])',''),
 ('K5','exports.f=x=>x','const p=require("path");exports.f=x=>p.basename(x)',''),
 ('K5','exports.a=o=>o','const e=require("events");exports.a=o=>new e.EventEmitter(o)','')]
def examples():
    result=[]
    for i,(added,old,new,removed) in enumerate(CONTRASTS):
        for reverse in [False,True]:
            a,b=(new,old) if reverse else (old,new)
            truth={f:'yes' if (f in added.split())!=reverse else 'no' for f in (added+' '+removed).split()}
            result.append((f'probe{i:02d}_{int(reverse)}',a,b,truth))
    return result
