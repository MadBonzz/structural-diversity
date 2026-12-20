"""Edit only earlier rejected drafts. Frozen human code and old results stay read-only."""
from agenda import decisions,load

def revised(m):
    repo=m['repo']
    path=decisions()[repo.lower()][1]
    sel=load(path/'select/answer.json')
    ids=[sel[k]for k in ('first','second','third')]
    steps=[]
    for i in (1,2,3):
        a=load(path/f'step{i}/answer.json')
        steps.append([a['requirement'],a['visible'],a['concealed']])
    if repo=='alexindigo/asynckit':
        steps[0]=["X(list) initializes an iteration state with index 0, empty jobs object and empty results. Results are an array for arrays, an object for objects. Other fields are allowed.",
                  "const a=X([3,8]);same([a.index,a.jobs,a.results],[0,{},[]])",
                  "const b=X({pear:4,apple:9});same([b.index,b.jobs,b.results],[0,{},{}])"]
        steps[1]=["Expose keyedList, null for arrays and the own enumerable keys in standard order for objects. When a comparator is supplied as a second argument, return keys sorted by that comparator. For arrays use string indices sorted by comparing the corresponding values.",
                  "same(X([30,8,12],(a,b)=>a-b).keyedList,['1','2','0']);equal(X([]).keyedList,null)",
                  "same(X({a:3,z:8},(a,b)=>a<b?1:-1).keyedList,['z','a']);same(X({q:4,n:9}).keyedList,['q','n'])"]
    elif repo=='marijnh/ist':
        steps[0]=["X asserts truth with one argument, loose equality with two, or a comparison with a third string operator chosen from ==, !=, ===, !==, <, >, <=, >=. Throw on failure and return undefined on success.",
                  "equal(X(3,'3'),undefined);throws(()=>X(3,'3','==='));X(3,7,'<');throws(()=>X(false))",
                  "X(true);throws(()=>X(2,5));equal(X('a','b','!=='),undefined);throws(()=>X(4,9,'>='))"]
        steps[1][0]=steps[1][0].split(' An omitted')[0]+' An omitted comparator uses ==.'
        steps[2]=["X.throws(callback, expected) runs callback. A normal return must raise an error whose message begins with Did not throw, even when expected is a regular expression matching that message. Accept exceptions when expected is omitted or matches their message.",
                  "let msg='';try{X.throws(()=>4)}catch(e){msg=e.message}ok(msg.startsWith('Did not throw'));X.throws(()=>X(false))",
                  "let msg='';try{X.throws(()=>true,/^Did not throw/)}catch(e){msg=e.message}ok(msg.startsWith('Did not throw'));X.throws(()=>X(2,3),/2 != 3/)"]
    elif repo=='chaijs/type-detect':
        steps[1]=["Support new X.Library(). The instance method define(name,test) registers a regular expression for test(value,name). It returns whether the expression matches. A truthy registered value which is neither a regular expression nor a function must cause test to throw ReferenceError for a non-native type.",
                  "const l=new X.Library();l.define('digit',/^[0-9]$/);ok(l.test('8','digit'));l.define('bad',23);let e;try{l.test('x','bad')}catch(a){e=a}equal(e.name,'ReferenceError')",
                  "const l=new X.Library();l.define('lower',/^[a-z]+$/);equal(l.test('A','lower'),false);l.define('odd',{});let e;try{l.test(4,'odd')}catch(a){e=a}equal(e.name,'ReferenceError')"]
    elif repo=='mikolalysenko/ndarray':
        ids=[5,12,18]
        steps=[
          ["Expose new X(data,shape,stride,0), an array view with those first three properties. get(...indices) reads the data element whose position is the sum of each index times its stride.",
           "const a=new X([4,7,8,3],[2,2],[2,1],0);equal(a.get(1,0),8);same(a.shape,[2,2])",
           "const b=new X([2,3,5,7,11],[3],[2],0);equal(b.get(2),11);same(b.stride,[2])"],
          ["hi(...sizes) returns a separate view of the same data with shape set to those sizes, preserving strides. Do not modify the input view.",
           "const a=new X([4,7,8],[3],[1],0);const b=a.hi(2);same([a.shape,b.shape,b.get(1)],[[3],[2],7])",
           "const a=new X([4,7,8,9],[2,2],[2,1],0);const b=a.hi(2,1);same([a.shape,b.shape,b.get(1,0)],[[2,2],[2,1],8])"],
          ["Support a positive fourth argument offset. Add the offset to every computed element position, including in hi views.",
           "equal(new X([4,7,9,2],[2],[1],1).get(1),9)",
           "equal(new X([0,1,3,8,4,7],[2,2],[2,1],2).hi(1,2).get(0,1),8)"]]
    elif repo=='davidchambers/string-format':
        steps[2][1:]=["X.transformers.kind=item=>typeof item;equal(X('{!kind}',42),'number')",
                      "X.transformers.category=item=>typeof item;equal(X('{0!category}',false),'boolean')"]
    elif repo=='mde/ejs':
        steps[0][0]="X.log.call(context,msg) passes msg.message to context.stdoutLog.debug for missing or falsy logType and to context.stdoutLog.info for logType 'info'."
        steps[0][2]="const out=[];X.log.call({stdoutLog:{info:out.push.bind(out)}},{logType:'info',message:'Updated'});same(out,['Updated'])"
    elif repo=='mourner/rbush':
        steps[0][0]=steps[0][0].split('Rectangles that')[0]+"Only wholly contained and disjoint input rectangles are in scope."
        steps[0][1]=steps[0][1].replace('[2,2,5,5],','')
        steps[0][2]=steps[0][2].replace('[-3,-2,2,1],','')
        steps[2][2]="same(X().load([[7,7,8,8]]).fromJSON(X().load([[-6,-4,-2,0],[30,30,40,40]]).toJSON()).search([-2,0,8,8]),[[-6,-4,-2,0]])"
    elif repo=='davidmarkclements/rfdc':
        steps[1]=[q.replace('X()','X({circles:true})') for q in steps[1]]
    elif repo=='ljharb/qs':
        ids=[17,37,47]
        steps=[["X.decode(string) converts plus signs to spaces and decodes percent-encoded text.",
                "equal(X.decode('t%21+red'),'t! red')","equal(X.decode('a+b%2Bc'),'a b+c')"],
               steps[2],
               ["X.arrayToObject(array) returns a plain object mapping each index to its value. Omit undefined and null entries without renumbering.",
                "same(X.arrayToObject([4,undefined,9]),{0:4,2:9})","same(X.arrayToObject([null,0,false]),{1:0,2:false})"]]
    elif repo=='dfilatov/vow':
        steps[0]=["X() creates a pending deferred. isRejected() starts false. reject(reason) sets it true immediately and stores the reason for valueOf(). Further rejections do not overwrite it.",
                  "const p=X();equal(p.isRejected(),false);p.reject(3);p.reject(7);same([p.valueOf(),p.isRejected()],[3,true])",
                  "const q=X();equal(q.isRejected(),false);q.reject('abc');q.reject('d');equal(q.valueOf(),'abc');ok(q.isRejected())"]
        steps[2]=["X.all(array) returns a pending deferred. After all inputs are fulfilled using fulfill(value) and pending callbacks run, isFulfilled() must be true and valueOf() must give the values in input order.",
                  "const a=X(),b=X(),c=X.all([a,b]);b.fulfill(7);flush();equal(c.isResolved(),false);a.fulfill(3);flush();ok(c.isFulfilled());same(c.valueOf(),[3,7])",
                  "const a=X(),b=X(),c=X.all([a,b]);a.fulfill('hi');flush();equal(c.isResolved(),false);b.fulfill('bye');flush();ok(c.isFulfilled());same(c.valueOf(),['hi','bye'])"]
    elif repo=='taylorhakes/promise-polyfill':
        ids=[20,30,31]
        steps[0]=["X.resolve(value) returns a promise with then(callback). Queue callback with that value using the provided timers, so it runs when the test drains the queue.",
                  "let got;X.resolve([1,2]).then(a=>got=a);flush();same(got,[1,2])",
                  "let got;X.resolve({count:7}).then(a=>got=a);flush();same(got,{count:7})"]
        steps[1]=["X.race accepts array-like objects containing these promises and a length. Return a promise adopting the first to settle with the same timer scheduling.",
                  "let got;X.race({0:X.resolve('ok'),length:1}).then(a=>got=a);flush();equal(got,'ok')",
                  "let got;X.race({0:X.resolve(73),1:X.resolve(4),length:2}).then(a=>got=a);flush();equal(got,73)"]
    elif repo=='fb55/css-what':
        steps[0][0]=steps[0][0].replace('#name and .name produce id and class tokens with a value field, preserving case. ','')
        steps[0][1]=steps[0][1].replace('#Main.hot','').replace("{type:'id',value:'Main'},{type:'class',value:'hot'},",'')
        steps[0][2]=steps[0][2].replace('.list','').replace("{type:'class',value:'list'},",'')
    elif repo=='postcss/postcss-value-parser':
        ids=[31,37,40]
        steps[0]=["X parses a value string into an ordered array of tokens. Ordinary text becomes {type:'word',value:text}. A comma, colon or slash becomes {type:'div',value:character,before:text,after:text}, absorbing surrounding whitespace or using empty strings when absent.",
                  "same(X('red, blue'),[{type:'word',value:'red'},{type:'div',value:',',before:'',after:' '},{type:'word',value:'blue'}])",
                  "same(X('7 : gold'),[{type:'word',value:'7'},{type:'div',value:':',before:' ',after:' '},{type:'word',value:'gold'}])"]
        steps[1]=steps[2]
        steps[2]=["If a named group has no closing parenthesis, mark its token with unclosed equal to true. Keep the parsed group name and child words.",
                  "const t=X('paint(red')[0];same([t.value,t.unclosed,t.nodes[0].value],['paint',true,'red'])",
                  "const t=X('shade( blue')[0];same([t.value,t.unclosed,t.nodes[0].value],['shade',true,'blue'])"]
    elif repo=='mattdesl/parse-bmfont-ascii':
        steps=[[q.replace('\r','\\r').replace('\n','\\n')for q in step]for step in steps]
    else:raise ValueError(repo)
    return ids,steps
