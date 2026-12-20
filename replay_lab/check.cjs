'use strict'
const path=require('node:path')
const {cases}=require('./contracts.cjs')
require('./extra.cjs')
const [code,side,version]=process.argv.slice(2)
if(!/^[A-F]$/.test(code)||!['reference','independent','agents'].includes(side)||!/^[123]$/.test(version))
  throw Error('Expected project A-F, reference/independent/agents and stage 1-3')
if(process.argv[5]==='probe'){
  cases[code]=[]
  require('./probes.cjs')
}
const entry=side!=='reference'?'index.js':({B:'yallist.js', D:'lib/do.js', E:'src/screenfull.js', F:'resurrect.js'})[code]||'index.js'
const file=path.resolve(__dirname,side,code,version,entry)
const target=['E','F'].includes(code)?require('node:fs').readFileSync(file,'utf8'):require(file)
async function run(){
  const results=[]
  for(const test of cases[code].filter(t=>t.stage<=Number(version))){
    const item={name:test.title,stage:test.stage}
    try{
      await test.check(target,Number(version))
      results.push({...item,pass:true})
    }catch(e){
      results.push({...item,pass:false,error:String(e).slice(0,220)})
    }
  }
  console.log(JSON.stringify({code,version,side,results}))
  if(!results.length||results.some(t=>!t.pass))process.exitCode=1
}
run().catch(err=>{console.error(err);process.exitCode=1})
