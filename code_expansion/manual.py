"""Hand-transcribed behavioral contracts, independently checked on the historical files."""
MANUAL={
 'dtao/nearest-color':([9,11,12],[
 ['Export a function mapping a lowercase three- or six-digit hex color with # to its closest palette entry by Euclidean RGB distance. Default palette in order is #f00, #f80, #ff0, #0f0, #00f, #008, #808. A tie takes the first. Its .from(arrayOfHexColors) returns a matcher for that palette, preserving the selected spelling.',
  "equal(X('#fe0000'),'#f00');equal(X.from(['#000','#fff'])('#eee'),'#fff')",
  "equal(X('#007'),'#008');equal(X.from(['#123456','#eee'])('#112233'),'#123456')"],
 ['Also accept case-insensitive hexadecimal and rgb(r,g,b) input using decimal channels from 0 through 255 and optional internal spaces.',
  "equal(X('rgb(0, 250, 0)'),'#0f0');equal(X('#FF0'),'#ff0')",
  "equal(X.from(['#000','#fff'])('RGB(240,230,230)'),'#fff')"],
 ['Allow percent channels independently in rgb input. Scale each percentage to 255 and round to the nearest integer.',
  "equal(X('rgb(100%, 0%, 0%)'),'#f00')",
  "equal(X.from(['#000','#808080'])('rgb(50%,128,50%)'),'#808080')"]]),
 'lukeed/flattie':([7,10,17],[
 ['Export (obj, separator) returning a new flat object. Concatenate nested keys with the separator, default underscore. Support nonempty strings and positive numbers at leaves.',
  "same(X({a:{b:1},c:'hi'}),{a_b:1,c:'hi'})","same(X({a:{b:{c:3}},d:2},'.'),{'a.b.c':3,d:2})"],
 ['Preserve nested zero, false and empty string values too.',
  "same(X({k:{n:0,text:''}}),{k_n:0,k_text:''})","same(X({p:{q:{v:false}}},'/'),{'p/q/v':false})"],
 ['Keep arrays of objects as arrays under their original keys. Flatten objects inside the array using the same separator, preserving order. Omit null and undefined fields.',
  "same(X({a:[{b:{c:1}}, {q:false}]}),{a:[{b_c:1},{q:false}]})",
  "same(X({foo:null,k:{s:[{x:{z:0}}]}},'.'),{'k.s':[{'x.z':0}]})"]]),
 'dmnd/dedent':([0,9,10],[
 ['Export a template tag. Interpolate values between raw strings. For equally indented lines remove indentation following each newline. A backslash immediately followed by a newline suppresses that newline and following indentation.',
  r"equal(X({length:2,raw:['a\n  b','!']},4),'a\nb4!')",r"equal(X({length:1,raw:['hi\\\n  there']}),'hithere')"],
 ['Now trim outer whitespace and preserve relative indentation. Subtract the smallest strictly positive number of leading spaces among the trimmed lines from each indented line.',
  r"equal(X({length:1,raw:['  h\n  a\n    b  ']}),'h\na\n  b')",r"equal(X({length:1,raw:['\nz\n   x\n y  ']}),'z\n  x\ny')"],
 ['Accept a plain string as well as template-tag input. Apply the same suppression, trimming and relative indentation rules.',
  r"equal(X('  a\n    b\n  c  '),'a\n  b\nc')",r"equal(X('\n  x\n y\n    z '),'x\ny\n   z')"]])
}
MANUAL.update({
 'npm/validate-npm-package-name':([3,4,7],[
 ['Export a package name validator returning an object with a boolean valid field. Accept nonempty lowercase ASCII, digits, hyphens and interior dots or underscores. Reject spaces, nonstrings, leading dot or underscore, and names exceeding 50 characters.',"equal(X('abc-def').valid,true);equal(X('.local').valid,false)","equal(X('lib_v.3').valid,true);equal(X('two words').valid,false);equal(X('_local').valid,false)"],
 ['Also accept scoped names with @ followed by a lowercase owner, one slash and a lowercase package name. Each part can use letters, digits and hyphens.',"equal(X('@team/lib').valid,true)","equal(X('@dev1/tool-kit').valid,true)"],
 ['Reject uppercase by default. An optional second argument with allowMixedCase set to true permits uppercase in otherwise valid names.',"equal(X('Test').valid,false);equal(X('Test',{allowMixedCase:true}).valid,true)","equal(X('myLibrary').valid,false);equal(X('MyLib',{allowMixedCase:true}).valid,true)"]]),

})
MANUAL.update({
 'jonschlinkert/is-number':([2,8,14],[
 ['Export a predicate that accepts finite numeric primitives, integer strings including zero and nonzero decimal strings. Reject nonnumeric words and empty strings.',"equal(X(-1),true);equal(X('123'),true);equal(X('abc'),false)","equal(X('0'),true);equal(X('7.5'),true);equal(X(''),false)"],
 ['Reject arrays and infinite values even when they can be coerced to numbers.',"equal(X([8]),false);equal(X(Infinity),false)","equal(X(['3']),false);equal(X(-Infinity),false)"],
 ['Recognize numeric strings representing zero with decimal points or sign, and reject booleans.',
 "equal(X('0.0'),true);equal(X(true),false)","equal(X('-0'),true);equal(X('00'),true)"]]),
 'primus/eventemitter3':([0,2,3],[
 ['Export an event emitter instantiated with new. on(name, handler) subscribes to an event, emit(name, ...args) passes the arguments to each listener in order. removeListener(name, handler) unsubscribes that handler.',
 "let a=0;const e=new X();e.on('go',n=>a+=n);e.emit('go',4);equal(a,4)",
 "let a=[];const e=new X(),f=val=>a.push(val);e.on('s',f);e.emit('s',1);e.removeListener('s',f);e.emit('s',2);same(a,[1])"],
 ['Expose the same class via the properties EventEmitter2 and EventEmitter3. Instances made through either must behave like the main export.',
 "let a=0;const e=new X.EventEmitter2();e.on('a',v=>a+=v);e.emit('a',3);equal(a,3)",
 "const e=new X.EventEmitter3();let a=[];e.on('r',val=>a.push(val));e.emit('r','ok');same(a,['ok'])"],
 ['Add addListener and off as alternative names for on and removeListener.',
 "const e=new X();let n=0;e.addListener('q',()=>n++);e.emit('q');equal(n,1)",
 "let a=0;const f=()=>a++,e=new X();e.on('w',f);e.off('w',f);e.emit('w');equal(a,0)"]]),
 'mcollina/fastq':([1,3,11],[
 ['Export (worker, limit) returning a task queue. Its push(value, callback) invokes worker(value, done) for each task under the concurrency limit. Pass the error and result from done(error,result) to the task callback.',
 "let a;const q=X((v,cb)=>cb(null,v+2),1);q.push(5,(e,r)=>a=r);equal(a,7)",
 "let a;const q=X((v,cb)=>cb('no',v),2);q.push('hi',(e,r)=>a=[e,r]);same(a,['no','hi'])"],
 ['When the concurrency limit is reached keep all waiting tasks in insertion order with no losses, including three or more queued entries. Start the next task when the current worker signals completion.',
 "const a=[],q=X((v,cb)=>later(cb,null,v),1);[1,2,3,4].forEach(n=>q.push(n,(e,v)=>a.push(v)));flush();same(a,[1,2,3,4])",
 "const a=[],q=X((v,cb)=>later(cb,null,v+1),1);[2,4,6,8,10].forEach(n=>q.push(n,(e,v)=>a.push(v)));flush();same(a,[3,5,7,9,11])"],
 ['Also accept (context, worker, limit). Invoke the worker with this set to context.',
 "let a;const q=X({n:7},({f(v,cb){cb(null,this.n+v)}}).f,1);q.push(2,(e,v)=>a=v);equal(a,9)",
 "let a;const q=X({s:'id'},({f(v,cb){cb(null,this.s+v)}}).f,2);q.push('4',(e,v)=>a=v);equal(a,'id4')"]])
})
