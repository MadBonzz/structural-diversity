'use strict'
// Conservative checks for factual rubric items. This process parses code as data.
const acorn=require('internal/deps/acorn/acorn/dist/acorn')
const sequences=JSON.parse(require('node:fs').readFileSync(0,'utf8'))
function counts(s){
 const root=acorn.parse(s,{ecmaVersion:'latest',allowReturnOutsideFunction:true})
 const c={C2:0,E1:0,E2:0,K5:0}
 function visit(n){
   if(!n || !n.type)return
   if(['ForStatement','ForInStatement','ForOfStatement','WhileStatement','DoWhileStatement'].includes(n.type))c.C2++
   if(n.type==='ThrowStatement')c.E1++
   if(n.type==='CatchClause')c.E2++
   if(n.type==='ImportDeclaration'||n.type==='ImportExpression'||
       (n.type==='CallExpression'&&n.callee.name==='require'))c.K5++
   for(const child of Object.values(n)){
     if(Array.isArray(child))child.forEach(visit)
     else if(typeof child==='object')visit(child)
   }
 }
 visit(root)
 return c
}
console.log(JSON.stringify(sequences.map(s=>s.map(counts))))
