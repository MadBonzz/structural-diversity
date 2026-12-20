'use strict'
// Held back until both replays and the initial classification were complete.
// No repair feedback or reselection of commits based on these cases.
const assert=require('node:assert/strict')
const Emitter=require('node:events').EventEmitter
const {add}=require('./contracts.cjs')
const {browser,values,graphTest}=require('./extra.cjs')

add('A',1,'all 24 completions for four tasks',fn=>{
  function permute(done,left){
    if(left.length)return left.forEach(v=>permute(done.concat(v),left.filter(x=>x!==v)))
    const pending=[],calls=[]
    fn(done.map((_,i)=>cb=>pending[i]=cb),(...args)=>calls.push(args))
    for(const i of done)pending[i](null,10*i)
    assert.deepEqual(calls,[[null,[0,10,20,30]]])
  }
  permute([],[0,1,2,3])
})
add('A',2,'empty and synchronous success reentry',fn=>{
  const trace=[]
  fn([],()=>{trace.push(1);fn([done=>done(null,2)],(err,results)=>trace.push(results[0]))})
  assert.deepEqual(trace,[1,2])
})
add('A',3,'inherited tasks ignored',fn=>{
  const calls=[]
  const tasks=Object.create({bad:()=>assert.fail()})
  tasks.ok=cb=>cb(null,7)
  fn(tasks,(err,res)=>calls.push(res))
  assert.deepEqual(calls,[{ok:7}])
})
add('B',1,'remove final element from either end',List=>{
  for(const method of ['pop','shift']){
    const l=List([7]);assert.equal(l[method](),7)
    assert.equal(l.length,0);assert.ok(!l.head&&!l.tail)
  }
})
add('B',2,'move the only node across lists',List=>{
  const src=List([42]),dest=List([]),node=src.head
  dest.unshiftNode(node);assert.equal(dest.head,node);assert.equal(dest.tail,node)
  assert.equal(src.length,0);assert.equal(dest.length,1)
  assert.equal(node.list,dest);assert.ok(!src.head&&!src.tail)
})
add('B',3,'iteration after move and reversal',List=>{
  const l=List([1,2,3,4]);l.unshiftNode(l.tail);l.reverse()
  assert.deepEqual(Array.from(l),[3,2,1,4])
})
add('C',1,'independently unsubscribe two observers',O=>{
  const o=O(),a=[],b=[]
  const off=o(x=>a.push(x)),offB=o(x=>b.push(x))
  o(1);off();o(2);offB();o(3)
  assert.deepEqual(a,[1]);assert.deepEqual(b,[1,2])
})
add('C',2,'two simultaneous hover listeners both see each transition',O=>{
  const e=new Emitter(),hover=O.hover(e),a=[],b=[]
  const off=hover(x=>a.push(x)),offB=hover(x=>b.push(x))
  e.emit('mouseover');e.emit('mouseout');off();offB()
  assert.deepEqual(a,[true,false]);assert.deepEqual(b,[true,false])
})
add('C',3,'property subscriptions isolated by key',O=>{
  const m=new Emitter(),db={},log=[]
  m.get=k=>db[k];m.set=(k,v)=>{db[k]=v;m.emit('change:'+k,v)}
  const a=O.property(m,'a'),b=O.property(m,'b'),off=a(v=>log.push(v))
  b(3);a(2);off();a(5)
  assert.deepEqual(log,[2]);assert.equal(a(),5);assert.equal(b(),3)
})
add('D',1,'reuse composed actions across asynchronous calls',async api=>{
  const seq=api.chain(cb=>setImmediate(cb,7),x=>cb=>setImmediate(cb,x+2))
  assert.deepEqual(await Promise.all([values(seq),values(seq)]),[[9],[9]])
})
add('D',2,'action-returning worker forwards failure',async api=>{
  const error=Error('expected')
  const action=api.filter_map([1],()=> (ok,fail)=>setImmediate(fail,error))
  await assert.rejects(values(action),e=>e===error)
})
add('D',3,'group twelve out-of-order callbacks',api=>{
  const calls=[],group=api.combo((...args)=>calls.push(args))
  const callbacks=Array.from({length:12},()=>group.add())
  for(let i=11;i>=0;i--)callbacks[i]('x',i)
  assert.deepEqual(calls,[callbacks.map((_,i)=>['x',i])])
})
add('E',1,'twenty alternating toggle events',s=>{
  const {api,other}=browser(s)
  let count=0
  api.onchange=()=>count++
  for(let i=0;i<20;i++){api.toggle(other);assert.equal(api.isFullscreen,i%2===0)}
  assert.equal(count,20)
})
add('E',2,'replace error handler after first error',s=>{
  const {api,emit}=browser(s),calls=[]
  for(let i=0;i<2;i++){api.onerror=()=>calls.push(i);emit({type:'fullscreenerror'})}
  assert.deepEqual(calls,[0,1])
})
add('E',3,'external WebKit state changes without an event',s=>{
  const {api,doc,other}=browser(s,'webkit')
  doc.webkitFullscreenElement=other
  assert.equal(api.element,other);assert.equal(api.isFullscreen,true)
  doc.webkitFullscreenElement=null;assert.equal(api.isFullscreen,false)
})
add('F',1,'ring with 50 linked objects and a shared root',s=>graphTest(s,
  'var a=[],i;for(i=0;i<50;i++)a.push({index:i,root:a});for(i=0;i<50;i++)a[i].next=a[(i+1)%50];var q=copy(a);return q.every(function(n,j){return n.index===j&&n.root===q&&n.next===q[(j+1)%50]});'))
add('F',2,'plain repeated instance with custom prefix',s=>graphTest(s,
  'var p=new Point(1);p["#"]=3;var q=copy([p,p],{revive:false,prefix:"!"});return q[0]===q[1]&&q[0]["#"]===3&&!(q[0] instanceof Point);'))
add('F',3,'dates on either side of epoch',s=>graphTest(s,
  'var q=copy([new Date(-1),new Date(0),new Date(1)]);return q.every(function(d,i){return d instanceof Date&&+d===i-1});'))
