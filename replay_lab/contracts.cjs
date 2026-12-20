'use strict'
const verify=require('node:assert/strict')
const Emitter=require('node:events').EventEmitter
const cases={}
function add(name, stage, title, check){
  (cases[name]??=[]).push({stage,title,check})
}
add('A',1,'start all tasks, preserve input order',fn=>{
  const callbacks=[], calls=[]
  fn([0,1,2].map(i=>done=>{callbacks[i]=done}),(...args)=>calls.push(args))
  verify.equal(callbacks.length,3)
  callbacks[2](null,'c');callbacks[0](null,'a')
  verify.equal(calls.length,0);callbacks[1](null,'b')
  verify.deepEqual(calls,[[null,['a','b','c']]])
})
add('A',1,'terminate on first error, retain successful results',fn=>{
  let count=0
  const fail=new Error('first')
  fn([cb=>cb(null,123),cb=>cb(fail),cb=>cb(Error('later'))],(err,values)=>{
    count++;verify.equal(err,fail);verify.equal(values[0],123)
  })
  verify.equal(count,1)
})
add('A',1,'omitted callback',fn=>fn([cb=>cb(null,0)]))
add('A',2,'empty array',fn=>{
  const calls=[];fn([], (...v)=>calls.push(v));verify.deepEqual(calls,[[null,[]]]);fn([])
})
add('A',3,'object tasks keyed results',fn=>{
  const c=[];let calls=[]
  fn({alpha:cb=>c[0]=cb,beta:cb=>c[1]=cb},(...x)=>calls.push(x))
  verify.equal(c.length,2);c[1](null,2);c[0](null,1)
  verify.deepEqual(calls,[[null,{alpha:1,beta:2}]])
})
add('A',3,'empty object and failure',fn=>{
  const calls=[];fn({},(...v)=>calls.push(v));verify.deepEqual(calls,[[null,{}]])
  let n=0;fn({a:cb=>cb(Error('fail')),b:cb=>cb(Error('late'))},e=>{verify.equal(e.message,'fail');n++})
  verify.equal(n,1)
})
add('B',1,'list initialization, links and both endpoints',L=>{
  let x=L([1,2,3]);verify.equal(x.head.next.prev,x.head);verify.equal(x.tail.prev.value,2)
  verify.equal(x.length,3);verify.equal(x.get(1),2);verify.equal(x.getReverse(0),3)
  verify.deepEqual(x.toArrayReverse(),[3,2,1])
  let y=new L();verify.equal(y.pop(),undefined);verify.equal(y.shift(),undefined)
})
add('B',1,'deque operations and slice',L=>{
  const x=L([2,3]);verify.equal(x.push(4,5),4);verify.equal(x.unshift(1),5)
  verify.equal(x.pop(),5);verify.equal(x.shift(),1);verify.deepEqual(x.toArray(),[2,3,4])
  verify.deepEqual(x.slice(1,3).toArray(),[3,4]);verify.equal(x.reverse(),x);verify.deepEqual(x.toArray(),[4,3,2])
})
add('B',1,'forward and reverse traversal and transforms',L=>{
  let x=L([1,2,3]),r=[]
  x.forEach(v=>r.push(v));x.forEachReverse(v=>r.push(v));verify.deepEqual(r,[1,2,3,3,2,1])
  verify.deepEqual(x.map(v=>v*2).toArray(),[2,4,6])
  verify.deepEqual(x.mapReverse(v=>v*2).toArray(),[6,4,2])
  verify.equal(x.reduce((a,v)=>a+v,''),'123');verify.equal(x.reduceReverse((a,v)=>a+v,''),'321')
})
add('B',2,'reorder existing nodes without losing identity',L=>{
  let x=L([1,2,3]),v=x.head.next
  x.unshiftNode(v);verify.equal(x.head,v);verify.deepEqual(x.toArray(),[2,1,3])
  x.pushNode(v);verify.equal(x.tail,v);verify.equal(v.list,x);verify.deepEqual(x.toArray(),[1,3,2])
})
add('B',2,'transfer and unlink nodes',L=>{
  let x=L([1,2,3]),y=L([4]),v=x.head.next
  y.pushNode(v);verify.equal(y.tail,v);verify.deepEqual(x.toArray(),[1,3])
  verify.equal(x.length,2);verify.equal(y.length,2);verify.throws(()=>x.removeNode(v))
  y.removeNode(v);verify.deepEqual(y.toArray(),[4]);verify.ok(!v.next && !v.prev && !v.list)
})
add('B',3,'native iteration',L=>{
  const l=L([1,2,3]);verify.deepEqual([...l],[1,2,3]);verify.deepEqual([...new L()],[])
  l.reverse();verify.deepEqual([...l],[3,2,1])
})
add('C',1,'read, write, listen and unsubscribe',O=>{
  let v=O.value(),r=[];verify.equal(v(),undefined)
  v(1);let off=v(n=>r.push(n));verify.deepEqual(r,[])
  v(false);v(0);off();v(4);verify.deepEqual(r,[false,0]);verify.equal(v(),4)
})
add('C',1,'bidirectional transforms',O=>{
  let v=O();v(2);let t=O.transform(v,x=>x*10,x=>x/10),r=[]
  verify.equal(t(),20);let off=t(x=>r.push(x));t(30);verify.equal(v(),3)
  off();v(4);verify.deepEqual(r,[30])
})
add('C',1,'boolean and inverse views',O=>{
  let v=O(),b=O.boolean(v,'yes','no'),n=O.not(v)
  v(true);verify.equal(b(),'yes');verify.equal(n(),false)
  b('no');verify.equal(v(),false);verify.equal(n(),true)
})
add('C',2,'one-way binding',O=>{
  const a=O(),b=O();b(2);O.bind1(a,b);verify.equal(a(),2)
  b(42);verify.equal(a(),42);a(0);verify.equal(b(),42)
})
function toggle(t,e,up,down){
  verify.equal(t(),false);const r=[];const off=t(x=>r.push(x))
  e.emit(down);e.emit(up);verify.equal(t(),true);e.emit(up);e.emit(down)
  verify.equal(t(),false);off();e.emit(up);verify.deepEqual(r,[true,false])
}
add('C',2,'read-only event state and hover',O=>{
  let e=new Emitter();toggle(O.toggle(e,'a','b'),e,'a','b');toggle(O.hover(e),e,'mouseover','mouseout')
})
add('C',3,'focus and blur',O=>{
  const e=new Emitter();toggle(O.focus(e),e,'focus','blur')
})
add('C',3,'observable model property',O=>{
  const e=new Emitter(),values={count:5}
  e.get=k=>values[k];e.set=(k,v)=>{values[k]=v;e.emit('change:'+k,v)}
  const p=O.property(e,'count'),r=[]
  verify.equal(p(),5);const off=p(v=>r.push(v));p(3);verify.equal(values.count,3)
  e.set('count',4);off();p(8);verify.deepEqual(r,[3,4])
})
module.exports={cases,add}
