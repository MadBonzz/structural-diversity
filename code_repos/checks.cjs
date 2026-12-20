'use strict'
// Parse test code without running it. String literals, comments and property values are data.
const acorn=require('internal/deps/acorn/acorn/dist/acorn')
const fs=require('fs')
const banned=new Set(('eval module globalThis constructor __proto__ require global process window document fetch WebSocket Function setTimeout setInterval prototype console exports import this v').split(' '))
function inspect(src){
  let subject=false,assertion=false
  function walk(n){
    if(!n||typeof n!=='object')return
    if(n.type==='Identifier'){
      if(banned.has(n.name))throw Error('forbidden identifier '+n.name)
      if(n.name==='X')subject=true
    }
    if(['FunctionDeclaration','FunctionExpression','ClassDeclaration','ImportExpression','ThisExpression','WhileStatement','DoWhileStatement','ForStatement','ForOfStatement','ForInStatement','WithStatement','DebuggerStatement','AwaitExpression','ReturnStatement','TemplateLiteral'].includes(n.type))throw Error('unsupported '+n.type)
    if(n.type==='MemberExpression'&&n.computed&&n.property.type==='Literal'&&banned.has(n.property.value))throw Error('unsupported access')
    if(n.type==='NewExpression'){
      let base=n.callee
      while(base.type==='MemberExpression')base=base.object
      if(!['X','Date','RegExp','Uint8Array','Error'].includes(base.name))throw Error('unsupported construction')
    }
    if(n.type==='ArrowFunctionExpression'&&!n.expression)throw Error('use an expression callback')
    if(n.type==='AssignmentExpression'&&n.left.name==='X')throw Error('cannot replace X')
    if(n.type==='CallExpression'&&['same','equal','ok','throws'].includes(n.callee.name))assertion=true
    for(const v of Object.values(n))walk(v)
  }
  walk(acorn.parse(src,{ecmaVersion:'latest'}))
  if(!subject||!assertion)throw Error('missing subject or assertion')
}
const checks=JSON.parse(fs.readFileSync(0,'utf8'))
console.log(JSON.stringify(checks.map(src=>{try{inspect(src);return ''}catch(e){return e.message}})))
