'use strict'
// One disposable process per submission. Nothing from the host is supplied to module code.
// Only the fixed set of public interfaces below is available in the fresh realm.
const vm=require('node:vm'),fs=require('node:fs')
const {source,stage,tests,style}=JSON.parse(fs.readFileSync(0,'utf8'))
const bootstrap=String.raw`
const window=globalThis,self=window
const module={exports:{},parent:{filename:'/example/main.js'}},exports=module.exports
const tasks=[]
function later(f,...a){tasks.push(()=>f(...a));return tasks.length}
const queueMicrotask=later,setImmediate=later,setTimeout=(f,ms,...a)=>later(f,...a),clearTimeout=()=>{}
function flush(){for(let i=0;tasks.length;i++){if(i>=500)throw Error('scheduler');tasks.shift()()}}
let printed=[]
const process={argv:['node','sample'],nextTick:later,stdout:{write:x=>printed.push(x)},exit(){throw Error('exit')},env:{}}
const console={log:x=>printed.push(x),error:x=>printed.push(x),warn(){},debug(){}}
function equal(a,b){if(!Object.is(a,b))throw Error('unequal')}
function ok(a){if(!a)throw Error('false')}
function throws(fn){let threw=false;try{fn()}catch{threw=true}ok(threw)}
function same(a,b){
 if(Object.is(a,b))return
 ok(a&&b&&typeof a==='object'&&typeof b==='object')
 equal(Array.isArray(a),Array.isArray(b))
 const keys=Object.keys(a).sort()
 equal(JSON.stringify(keys),JSON.stringify(Object.keys(b).sort()))
 for(const k of keys)same(a[k],b[k])
}
function E(){}
E.prototype.on=E.prototype.addListener=function(n,f){((this.ev??={})[n]??=[]).push(f);return this}
E.prototype.off=E.prototype.removeListener=function(n,f){if(this.ev?.[n])this.ev[n]=this.ev[n].filter(x=>x!==f);return this}
E.prototype.once=function(n,f){const u=(...a)=>{this.off(n,u);f.apply(this,a)};return this.on(n,u)}
E.prototype.emit=function(n,...a){const v=[...(this.ev?.[n]||[])];for(const f of v)f.apply(this,a);return !!v.length}
E.prototype.pipe=function(target){this.target=target;return target}
E.EventEmitter=E.Stream=E
function stream(){
 const x=new E();x.destroy=()=>{x.dead=true};x.end=function(){this.done=true};x.readable=x.writable=true;return x
}
function element(){
 const x=new E(),classes=new Set()
 x.addEventListener=x.on;x.removeEventListener=x.off
 x.classList={add:k=>classes.add(k),remove:k=>classes.delete(k),contains:k=>classes.has(k)}
 return x
}
function drop(){return {stopPropagation(){this.stopped=true},preventDefault(){this.prevented=true},dataTransfer:{files:['a','b']},clientX:7,clientY:11}}
const document=element(),root=element(),Element=function(){},navigator={userAgent:'Example'}
document.querySelector=()=>root
document.documentElement=root
function fullscreen(x){document.isFullscreen=document.fullscreen=!!x;document.fullscreenElement=x;document.emit('fullscreenchange',{type:'fullscreenchange'})}
function enable(x){x.requestFullscreen=()=>fullscreen(x);return x}
enable(root);document.exitFullscreen=()=>fullscreen(null);document.fullscreenEnabled=true;fullscreen(null)
class Cache {
 constructor(opt){this.store=new Map();this.opts=opt}
 set(k,v){this.store.set(k,v);return true}
 get(k){return this.store.get(k)}
 has(k){return this.store.has(k)}
 del(k){return this.store.delete(k)}
 reset(){this.store.clear()}
 get itemCount(){return this.store.size}
}
function once(f){let called=false;return function(...a){if(!called){called=true;return f.apply(this,a)}}}
function argv(a){const x={_:[]};for(const arg of a){if(arg.startsWith('--')){const [k,v]=arg.slice(2).split('=');x[k]=v??true}else x._.push(arg)}return x}
function camel(o){return Object.fromEntries(Object.entries(o).map(([k,v])=>[k.replace(/-([a-z])/g,(m,c)=>c.toUpperCase()),v]))}
const util={inspect:x=>String(x),inherits(f,g){Object.setPrototypeOf(f.prototype,g.prototype)},puts(){}}
const assert=Object.assign(ok,{AssertionError:Error,ok,throws,equal,strictEqual:equal,deepEqual:same})
const libs={'assert':assert,'events':E,'stream':E,'sys':util,'util':util,'once':once,'lodash.throttle':fn=>fn,
 'lru-cache':Cache,'minimist':argv,'object-assign':Object.assign,'camelcase-keys':camel,'indent-string':(s,t)=>s.split('\n').map(x=>t+x).join('\n'),
 'path':{basename:f=>f.split('/').pop(),dirname:()=>'/example',join:(...a)=>a.join('/').replace('/./','/')},
 '/example/package.json':{name:'example',version:'1.0',description:'Example tool'}}
function require(name){name=name.replace(/^node:/,'');if(!Object.hasOwn(libs,name))throw Error('module unavailable');return libs[name]}
require.cache={}
libs['./package.json']=libs['/example/package.json']
class Buffer extends Uint8Array {
 constructor(x){super(typeof x==='string'?Array.from(x,c=>c.charCodeAt(0)):x)}
 static from(x){return new Buffer(x)}
 static concat(xs){return new Buffer(xs.flatMap(x=>Array.from(x)))}
 toString(encoding,start,end){return String.fromCharCode(...this.slice(start,end))}
}
libs['generate-object-property']=(target,k)=>target+'['+JSON.stringify(k)+']'
function Transform(opt){if(opt?.transform)this._transform=opt.transform}
Object.setPrototypeOf(Transform.prototype,E.prototype)
Transform.prototype.write=function(b){(this._transform||this._write).call(this,b,'buffer',()=>{});return true}
Transform.prototype.push=function(x){this.emit('data',x);return true}
E.Transform=Transform
`
function run(t){
 const ctx=vm.createContext(Object.create(null),{codeGeneration:{strings:style==='template',wasm:false},microtaskMode:'afterEvaluate'})
 function execute(program){return new vm.Script(program).runInContext(ctx,{timeout:900})}
 let phase='load'
 try {
   execute(bootstrap)
   if(style==='global')execute(source)
   else execute('(function(exports,module,require,__filename){\n'+source+'\n}).call(module.exports,module.exports,module,require,"mod.js")')
   phase='check'
   const result=execute('(function(X,v){\n'+t+'\n;flush();return true\n})('+(style==='global'?'window':'module.exports')+','+stage+')')
   return result===true?'pass':'incomplete'
 } catch(e) { return phase==='load'?'load_error':'failed' }
}
console.log(JSON.stringify(tests.map(run)))
