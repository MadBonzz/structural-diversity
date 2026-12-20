'use strict'
const vm=require('node:vm')
const assert=require('node:assert/strict')
const {add}=require('./contracts.cjs')

function values(action) {
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('missing callback')),500)
    action((...args)=>{clearTimeout(timer);resolve(args)},err=>{clearTimeout(timer);reject(err)})
  })
}
const send=x=>cb=>cb(x)
add('D',1,'ordered parallel results, grouped and spread',async api=>{
  const tasks=[cb=>setImmediate(cb,3),send(1)]
  assert.deepEqual(await values(api.parallel(tasks)),[[3,1]])
  assert.deepEqual(await values(api.parallel(...tasks)),[3,1])
})
add('D',1,'sequential actions in both forms',async api=>{
  const steps=[send(2),v=>cb=>setImmediate(cb,v*5),v=>send(v-3)]
  assert.deepEqual(await values(api.chain(steps)),[7])
  assert.deepEqual(await values(api.chain(...steps)),[7])
})
add('D',1,'ordered collection transforms and falsy values',async api=>{
  const items=[1,2,3]
  const defer=fn=>(x,cb)=>{if(x===1)setImmediate(cb,fn(x));else cb(fn(x))}
  assert.deepEqual(await values(api.map(items,defer(x=>2*x))),[[2,4,6]])
  assert.deepEqual(await values(api.filter(items,defer(x=>x%2))),[[1,3]])
  assert.deepEqual(await values(api.filter_map(items,defer(x=>[0,undefined,false][x-1]))),[[0,false]])
})
add('D',1,'forward failures',async api=>{
  const error=new Error('expected')
  const fail=(ok,bad)=>bad(error)
  for(const action of [api.chain(fail,send),api.parallel([fail]),api.map([2],(x,ok,bad)=>bad(error))])
    await assert.rejects(values(action),e=>e===error)
})

function browser(script,kind='standard'){
  const events={}, doc={addEventListener(name,fn){(events[name]??=[]).push(fn)}}
  const webkit=kind==='webkit'
  const [request,exit,element,enabled,prefix]=webkit?
    ['webkitRequestFullscreen','webkitExitFullscreen','webkitFullscreenElement','webkitFullscreenEnabled','webkit']:
    ['requestFullscreen','exitFullscreen','fullscreenElement','fullscreenEnabled','']
  const emit=e=>{for(const f of events[e.type]||[])f.call(doc,e)}
  function update(value){
    doc[element]=value
    if(!webkit)doc.fullscreen=doc.isFullscreen=!!value
    emit({type:prefix+'fullscreenchange',target:doc})
  }
  let root={},other={}
  if(kind!=='absent'){
    doc[enabled]=true
    doc[exit]=()=>update(null)
    root[request]=other[request]=function(){update(this)}
    update(null)
  }
  doc.documentElement=root
  const ctx={document:doc,Element:function Element(){},navigator:{userAgent:'Example'}}
  ctx.window=ctx
  vm.runInNewContext(script,ctx,{timeout:1000})
  return {api:ctx.screenfull,doc,root,other,emit,update,enabled,prefix}
}
add('E',1,'default request and exit',script=>{
  const {api,root}=browser(script)
  assert.equal(api.isFullscreen,false)
  api.request();assert.equal(api.element,root);assert.equal(api.isFullscreen,true)
  api.exit();assert.equal(api.element,null);assert.equal(api.isFullscreen,false)
})
add('E',1,'toggle specific element and external change notification',script=>{
  const {api,other,root,update}=browser(script),seen=[]
  api.onchange=e=>seen.push([e.type,api.element])
  api.toggle(other);assert.equal(api.element,other)
  api.toggle();assert.equal(api.isFullscreen,false)
  update(root)
  assert.deepEqual(seen,[other,null,root].map(x=>['fullscreenchange',x]))
})

function graphTest(script,body){
  const ctx={}
  ctx.window=ctx
  vm.createContext(ctx)
  vm.runInContext(script,ctx,{timeout:1000})
  const result=vm.runInContext('(function(){'+
    'var calls=0;window.Point=function Point(x){calls++;this.x=x};'+
    'Point.prototype.double=function(){return this.x*2};'+
    'function copy(x,options){var r=new Resurrect(options),str=r.stringify(x);if(typeof str!=="string") throw Error("expected string");JSON.parse(str);return new Resurrect(options).resurrect(str)};'+
    body+'})()',ctx,{timeout:1000})
  assert.equal(result,true)
}
add('F',1,'primitives and nested arrays',s=>graphTest(s,
  'var a=copy({a:[true,false,null,"yes",3.5]});return Array.isArray(a.a)&&JSON.stringify(a.a)===JSON.stringify([true,false,null,"yes",3.5])&&copy("abc")==="abc"&&copy(null)===null;'))
add('F',1,'cycles and sharing',s=>graphTest(s,
  'var obj={x:1},root=[obj,obj];obj.parent=root;root.push(root);var r=copy(root);return r!==root&&r[0]!==obj&&r[0]===r[1]&&r[0].parent===r&&r[2]===r;'))
add('F',1,'constructor prototype restored without running it',s=>graphTest(s,
  'var p=new Point(5);p.self=p;var q=copy(p);return q instanceof Point && q.self===q && q.double()===10 && calls===1;'))
add('F',1,'custom metadata prefix',s=>graphTest(s,
  'var q=copy({"#":"ordinary"},{prefix:"!"});return q["#"]==="ordinary";'))

add('D',2,'workers returning actions',async api=>{
  const items=[1,2,3]
  assert.deepEqual(await values(api.map(items,x=>send(4*x))),[[4,8,12]])
  assert.deepEqual(await values(api.filter(items,x=>send(x>1))),[[2,3]])
  assert.deepEqual(await values(api.filter_map(items,x=>send(x>1?x+1:undefined))),[[3,4]])
})
add('D',2,'convert node callbacks, keep receiver and properties',async api=>{
  const error=Error('failed')
  const lib={offset:9,add(x,y,cb){assert.equal(this,lib);cb(null,this.offset+x+y)},fail(cb){cb(error)},skip(){}}
  const mod=api.convert(lib,['add','fail'])
  assert.notEqual(mod,lib);assert.equal(mod.skip,lib.skip);assert.equal(mod.offset,9)
  assert.deepEqual(await values(mod.add(1,2)),[12])
  await assert.rejects(values(mod.fail()),e=>e===error)
})
add('D',3,'group callback arguments by registration order',async api=>{
  const calls=[]
  const group=api.combo((...args)=>calls.push(args))
  const first=group.add(),second=group.add(),third=group.add()
  second(1,2);third();assert.equal(calls.length,0)
  first(null,4,'end');assert.deepEqual(calls,[[[null,4,'end'],[1,2],[]]])
})
add('E',2,'change and error event identity and receiver',script=>{
  const {api,emit}=browser(script)
  for(const type of ['change','error']){
    let count=0
    const event={type:'fullscreen'+type}
    api['on'+type]=function(e){assert.equal(this,api);assert.equal(e,event);count++}
    emit(event);assert.equal(count,1)
  }
})
add('E',2,'unsupported environment sentinel by API version',(script,stage)=>{
  assert.equal(browser(script,'absent').api,stage===2?null:false)
})
add('E',3,'read live enabled flag and state',script=>{
  const {api,doc,enabled,other}=browser(script)
  assert.equal(api.enabled,true);doc[enabled]=false;assert.equal(api.enabled,false)
  doc.fullscreenElement=other
  assert.equal(api.isFullscreen,true);assert.equal(api.element,other)
})
add('E',3,'modern webkit browser',script=>{
  const {api,doc,enabled,emit,other}=browser(script,'webkit')
  const events=[]
  api.onchange=api.onerror=e=>events.push(e.type)
  assert.equal(api.enabled,true);api.request(other);assert.equal(api.element,other)
  api.toggle();assert.equal(api.isFullscreen,false)
  doc[enabled]=false;assert.equal(api.enabled,false)
  emit({type:'webkitfullscreenerror'})
  assert.deepEqual(events,['webkitfullscreenchange','webkitfullscreenchange','webkitfullscreenerror'])
})
add('F',2,'skip prototype revival while preserving data and aliasing',s=>graphTest(s,
  'var p=new Point(3);p.links=[p,p];var q=copy(p,{revive:false});return Object.getPrototypeOf(q)===Object.prototype&&q.x===3&&Array.isArray(q.links)&&q.links[0]===q&&q.links[1]===q;'))
add('F',3,'restore root date and date in cyclic data',s=>graphTest(s,
  'var x=new Date(1671234567890),obj={d:x};obj.self=obj;var q=copy(obj),r=copy(x);return q.self===q && q.d instanceof Date&&q.d.getTime()===x.getTime()&&r instanceof Date&&+r===+x;'))
module.exports={browser,values,graphTest}
