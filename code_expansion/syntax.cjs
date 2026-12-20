'use strict'
// Parse only. Never load project modules into the feature extractor.
const {readFileSync}=require('node:fs')
const acorn=require('internal/deps/acorn/acorn/dist/acorn')
const {createHash}=require('node:crypto')
const functions=new Set(['FunctionExpression','FunctionDeclaration','ArrowFunctionExpression'])
const branches=new Set(['IfStatement','ConditionalExpression','ForStatement','ForInStatement',
  'ForOfStatement','WhileStatement','DoWhileStatement','SwitchCase','CatchClause','LogicalExpression'])
const writes=new Set(['AssignmentExpression','UpdateExpression'])
const ignore=new Set(['Identifier','Literal','PrivateIdentifier','TemplateElement','ThisExpression',
  'Super','EmptyStatement','Program','BlockStatement','ChainExpression','ParenthesizedExpression'])
function measure(files){
  let nodes=0,nested=0,calls=0,decisions=0,depthMass=0,mutations=0,members=0
  const table=[]
  function walk(n,owner=null,depth=0){
    if(!n||typeof n!=='object'||!n.type)return
    if(n.type==='ExpressionStatement' && n.directive)return
    const fn=functions.has(n.type)
    if(fn){
      if(owner){nested++;owner.shape.push('child')}
      owner={size:0,shape:[]};table.push(owner)
      depth=0
    }
    const tracked=!ignore.has(n.type)
    if(tracked){
      nodes++
      depthMass+=depth
      if(owner){
        owner.size++
        owner.shape.push(fn?'function':n.type,'(')
      }
      if(branches.has(n.type)){decisions++;depth++}
      if(n.type==='CallExpression'||n.type==='NewExpression')calls++
      if(writes.has(n.type))mutations++
      if(n.type==='MemberExpression')members++
    }
    for(const val of Object.values(n)){
      if(Array.isArray(val))for(const c of val)walk(c,owner,depth)
      else if(val && typeof val==='object' && val.type)walk(val,owner,depth)
    }
    if(owner&&tracked)owner.shape.push(')')
  }
  for(const file of files)walk(acorn.parse(file,{ecmaVersion:'latest',allowReturnOutsideFunction:true}))
  const count=table.length
  if(!count||!nodes)throw Error('no functions')
  const sizes=table.map(x=>x.size)
  const mean=sizes.reduce((a,b)=>a+b,0)/count
  const cv=Math.sqrt(sizes.reduce((a,b)=>a+(b-mean)**2,0)/count)/mean
  const metrics={functions_per_100:100*count/nodes,body_cv:cv,nested_share:nested/count,
    decisions_per_fn:decisions/count,mean_control_depth:depthMass/nodes,calls_per_fn:calls/count,
    writes_per_fn:mutations/count,members_per_100:100*members/nodes}
  // Hashes only compare a project's own adjacent versions. They are never predictors.
  return {nodes,functions:count,metrics,shapes:table.map(x=>createHash('sha256').update(x.shape.join(' ')).digest('hex'))}
}
const sets=JSON.parse(readFileSync(0,'utf8'))
console.log(JSON.stringify({node:process.version,acorn:acorn.version,data:sets.map(measure)}))
