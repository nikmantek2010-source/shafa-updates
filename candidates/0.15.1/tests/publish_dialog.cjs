'use strict';
// Strictly offline unit tests for UI decisions. No HTTP requests or browser session.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const js = fs.readFileSync(__dirname+'/../ui/app.js','utf8');
const dialog = js.slice(js.indexOf('let cancelPublishDialog'),js.indexOf('function suppliers()'));
const controller = js.slice(js.indexOf('async function sourceClick'),js.indexOf('function render()'));
const run = () => new Promise(res=>setImmediate(res));
function setup(){
  let d = null, clock = 0, timeout, delayed, unblock;
  const status={panel_epoch:2, revision:6, nickname:'test', busy:'',limit:0};
  const calls=[], btn={isConnected:true};
  const fields={fKeepLogin:false,fConfirm:true, pick_0:true, pick_1:false, fAuthor:false, fCategory:'Брюки', fColor:'Сірий', fBrand:'Test', fTerms:'Умови', fExtra:''};
  const inspected={r:{id:'demo-id',title:'Штани <tag>',sale:1450,qty:{M:1,L:2,XL:2,S:0},token:'test',key:'avtorik_shop'},
    p:{used:0,limit:1,stamp:123,files:['one','two']}};
  const ctx={state:{...status},inspected,shutdown:false,disconnected:false,
    yes:k=>fields[k], v:k=>fields[k], $:()=>null, money:n=>n+' грн',refresh:async()=>{},window:{scrollTo(){}},
    setTimeout(cb,n){timeout=cb; assert.equal(n,600000);return 1},clearTimeout(){timeout=null},
    Date:{now:()=>clock}, document:{body:{append(){}},createElement(name){
      assert.equal(name,'dialog');assert(!d);
      d={buttons:[{},{}],text:{},setAttribute(){},querySelector(){return this.text},querySelectorAll(){return this.buttons},
        showModal(){this.open=true},close(){this.open=false},remove(){d=null}};
      return d;
    }},
    async api(action,b){if(action==='status'){if(delayed)await delayed;return status}
      calls.push([action,b]);return {}}
  };
  vm.createContext(ctx);
  vm.runInContext(dialog+'\n'+controller,ctx);
  return {ctx,status,btn,calls,fields,get d(){return d},start:()=>ctx.sourceClick('supply_once',btn),
    delay(){delayed=new Promise(r=>{unblock=r})},release(){unblock()},expire(){clock+=600001;timeout()}};
}
(async()=>{
  let f=setup(), p=f.start();
  assert(f.d.open);
  assert.match(f.d.text.textContent,/Штани <tag>.*1450.*test/);
  assert.match(f.d.text.textContent,/M × 1, L × 2, XL × 2/);
  assert(!f.d.text.textContent.includes('S ×'));
  assert.equal(f.calls.length,0);
  await assert.rejects(f.start(),/Дождитесь/);
  f.d.buttons[0].onclick();await p;
  assert.equal(f.calls.length,0);assert(!f.d);
  p=f.start();f.d.oncancel();await p;assert.equal(f.calls.length,0);
  p=f.start();f.delay();
  const ok=f.d.buttons[1];
  ok.onclick();ok.onclick();
  await run();assert.equal(f.calls.length,0);
  f.release();await p;
  assert.equal(f.calls.length,1);
  const [act,req]=f.calls[0];assert.equal(act,'supply_once');assert.equal(req.id,'demo-id');
  assert.deepEqual([...req.images],[0]);assert.equal(req.panel_epoch,2);
  assert.equal(req.keepLogin,false);assert.equal(req.author,false);
  for (const diff of [{panel_epoch:3},{nickname:'changed'},{revision:7},{busy:'supply_sync'}]){
    f=setup();p=f.start();Object.assign(f.status,diff);f.d.buttons[1].onclick();
    await assert.rejects(p,/Данные изменились/);assert.equal(f.calls.length,0);
  }
  f=setup();p=f.start();f.expire();await assert.rejects(p,/истёк/);assert.equal(f.calls.length,0);
  f=setup();p=f.start();f.delay();f.d.buttons[1].onclick();f.d.oncancel();f.release();
  await p;await run();assert.equal(f.calls.length,0);
  f=setup();p=f.start();f.ctx.inspected=null;f.d.buttons[1].onclick();await assert.rejects(p,/устарела/);assert.equal(f.calls.length,0);
  f=setup();f.fields.fConfirm=false;await assert.rejects(f.start(),/подтвердите/);assert(!f.d);
  f=setup();f.ctx.inspected.p.used=1;await assert.rejects(f.start(),/лимит/);assert(!f.d);
  console.log('Confirmation logic OK. One simulated request, no request after cancellation, stale state, change of owner, expiry or exhausted quota.');
})().catch(err=>{console.error(err);process.exitCode=1});
