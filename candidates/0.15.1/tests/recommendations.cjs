'use strict';
// Offline model of the delayed Ukrainian category panel. No browser or network.
const fs=require('fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const code=fs.readFileSync(__dirname+'/../autoseller/prefill.js','utf8');
class Box {
  constructor(tag,label='',attrs={}){
    this.localName=tag;this.label=label;this.attrs=attrs;
    Object.assign(this,{children:[],value:'',name:'',maxLength:-1,isConnected:true,labels:[]},attrs);
  }
  get innerText(){return [this.label,...this.children.map(c=>c.innerText)].filter(Boolean).join('\n');}
  get textContent(){return this.innerText;}
  get previousElementSibling(){return this.parentElement?.children[this.parentElement.children.indexOf(this)-1]||null;}
  getClientRects(){return this.hidden?[]:[{}];}
  getAttribute(k){return this.attrs[k]??null;}
  hasAttribute(k){return k in this.attrs;}
  append(...nodes){for(const n of nodes){n.parentElement=this;this.children.push(n);}return this;}
  contains(x){return this===x||this.children.some(c=>c.contains(x));}
  matches(css){
    return css.split(',').some(t=>{
      t=t.trim();if(t==='input:not([type=hidden])')return this.localName==='input'&&this.type!=='hidden';
      if(t==='button:not([type])')return this.localName==='button'&&!this.type;
      if(t===':disabled')return !!this.disabled;
      const m=t.match(/^([a-z0-9]*)(?:\[([a-z-]+)(?:=([^\]]+))?\])?$/);
      return m&&(!m[1]||this.localName===m[1])&&(!m[2]||(this.hasAttribute(m[2])&&(!m[3]||m[3]===this.getAttribute(m[2]))));
    });
  }
  closest(css){return this.matches(css)?this:this.parentElement?.closest(css)||null;}
  querySelectorAll(css){return this.children.flatMap(n=>[...(n.matches(css)?[n]:[]),...n.querySelectorAll(css)]);}
  querySelector(css){return this.querySelectorAll(css)[0]||null;}
  click(){if (this.onClick) this.onClick();else if(this.parentElement)this.parentElement.click();else throw Error('unexpected click');}
}
const el=(...x)=>new Box(...x);
const title='Джинси MOM темно-сині', woman='Жіночий одяг',man='Чоловічий одяг',kid='Дитячий одяг';
const form=el('form');
const input=el('input','',{name:'titleUk',type:'text',form,value:title});
const area=el('textarea','',{name:'descriptionUk',type:'textarea',form});
const price=el('input','',{name:'price',type:'text',form});
const panel=el('div'), label=el('h2','Виберіть розділ *');
const submit=el('button','Додати в каталог',{type:'submit',form});
submit.onClick=()=>{throw Error('must not submit')};
form.append(input,panel,area,price,submit);
const body=el('body').append(form);
const document={body,title:'',querySelectorAll:s=>body.querySelectorAll(s)};
const run=vm.runInNewContext('('+code+')',{document,location:{origin:'https://shafa.ua',pathname:'/uk/new'},
  getComputedStyle:()=>({visibility:'visible'})});
const clicks=[];
function card(section,kind='button',name='Джинси'){
  const c=el(kind,'',kind==='button'?{type:'button',form}:{});
  c.append(el('div').append(el('span',name),el('small',section+' / Штани та шорти')));
  c.onClick=()=>clicks.push(section);
  return c;
}
function show(...cards){
  panel.children=[];
  panel.append(label,el('div','Виберіть з рекомендованих категорій або з повного списку'),
   el('div').append(el('h3','Рекомендовані категорії'),el('div').append(...cards)));
}
function category(section,read=false){
 return run({op:'choice',target:'category',value:'Джинси',fields:{path:true,section,category:'Джинси',expectedTitle:title,read}});
}
panel.append(label);
assert.equal(category(man,true).status,'awaiting');
show(card(woman),card(kid),card(man));
assert.equal(category(man,true).status,'offered');
assert.equal(clicks.length,0);
assert.equal(category('').status,'needSection');
assert.equal(category(man).status,'changed');assert.deepEqual(clicks,[man]);
show(card(man),card(kid),card(man));
assert.equal(category(man).status,'ambiguous');
show(card(man),card(kid),card(woman,'div','Джинси для дівчат'));
assert.equal(category(woman).status,'unmatched');
show(card(man),card(kid),card(woman,'div'));
assert.equal(category(woman).status,'changed');assert.deepEqual(clicks,[man,woman]);
const pay=card(woman);pay.attrs.type=pay.type='submit';
show(pay,card(kid),card(man));assert.notEqual(category(woman).status,'changed');
const link=el('a').append(card(woman));show(link,card(kid),card(man));assert.notEqual(category(woman).status,'changed');
const disabled=card(woman);disabled.attrs.disabled=true;disabled.disabled=true;
show(disabled,card(kid),card(man));assert.notEqual(category(woman).status,'changed');
input.value='Джинси з іншої картки';show(card(man),card(kid),card(woman));assert.equal(category(man).status,'changedTitle');
input.value=title;
panel.children=[];panel.append(label,el('div').append(el('span',woman),el('span','Джинси'),el('button','Змінити',{type:'button',form})));
assert.equal(category(woman,true).status,'selected');assert.equal(category(woman,true).paired,true);
assert.notEqual(category(man,true).status,'selected');
assert.deepEqual(clicks,[man,woman]);
const text={title,description:'Опис',price:'1500'};
assert.equal(run({op:'bind',value:'test'}).status,'manual');
input.value='';
assert.equal(run({op:'bind',value:'test'}).status,'bound');
input.value=title;
assert.equal(run({op:'resume',value:'test',fields:text}).status,'same');
assert.equal(run({op:'resume',value:'wrong',fields:text}).status,'manual');
price.value='2000';
assert.equal(run({op:'resume',value:'test',fields:text}).status,'manual');
console.log('Recommendations passed: delayed, duplicate, section, selected path, blocked actions, changed values and same document.');
// Paths and captions from the actual UA form. Preserve the same classification
// even when the three headings are identical and the first one is for kids.
const tile=(s,path)=>{
 const r=el('div').append(el('span','Джинси'),el('small',s+'/'+path));
 r.onClick=()=>clicks.push(s);
 return r;
};
show(tile(kid,'Для дівчаток/Штани, джинси, лосини/Джинси'),tile(woman,'Штани та шорти/Джинси'),
     tile(man,'Штани та шорти/Джинси'),card(woman,'div','Шорти'));
assert.equal(category(man).status,'changed');assert.equal(clicks.at(-1),man);
assert.equal(category(woman).status,'changed');assert.equal(clicks.at(-1),woman);
show(tile(man,'Штани та шорти/Шорти'));assert.notEqual(category(man).status,'changed');
const options=['Новий','Ідеальний','Дуже хороший','Хороший','Задовільний'].map(s=>el('button',s,{type:'button',form}));
form.append(el('div').append(el('h2','Виберіть стан * (+5%)'),el('div').append(...options)));
let stateClicks=0;
options[0].onClick=()=>{stateClicks++;options[0].attrs['aria-pressed']='true'};
const state=read=>run({op:'choice',target:'state',value:'Новий',fields:{path:true,read,expectedTitle:title}});
assert.equal(state(true).status,'manual');assert.equal(stateClicks,0);
assert.equal(state(false).status,'changed');assert.equal(stateClicks,1);
assert.equal(state(true).status,'selected');assert.equal(stateClicks,1);
const combo=el('input','',{type:'text',role:'combobox',form,'aria-expanded':'true','aria-controls':'brands',value:'Fictional'});
form.append(el('div').append(el('h2','Бренд'),combo));
const list=el('div','',{role:'listbox',id:'brands'});
const other=el('div','Fictional design',{role:'option'});
const actual=el('div','Fictional',{role:'option'});
const chosen=[];
actual.onClick=()=>chosen.push('yes');other.onClick=()=>chosen.push('no');
list.append(other,actual);body.append(list);
const lookup=()=>run({op:'choice',target:'brand',value:'Fictional',fields:{path:true,lookup:true,expectedTitle:title}});
assert.equal(lookup().status,'changed');assert.deepEqual(chosen,['yes']);
list.append(el('div','Fictional',{role:'option'}));assert.equal(lookup().status,'ambiguous');
assert.deepEqual(chosen,['yes']);
combo.attrs['aria-controls']='unrelated';
assert.equal(lookup().status,'pendingBrand');
assert.equal(chosen.length,1);
console.log('UA paths, condition and dropdown matching passed');
// Live category markup: the pending list may contain arbitrary labels,
// including the word "Brand". A search query is not a saved selection.
const field=combo.parentElement;field.children=[];
const holder=el('div'),labelHead=el('h3').append(el('span','Бренд'));
field.append(labelHead,holder.append(el('div','Почніть вводити'),el('div').append(combo)));
combo.setAttribute=(k,v)=>combo.attrs[k]=v;
combo.attrs['aria-expanded']='false';combo.value='';
const br=(extra={})=>run({op:'choice',target:'brand',value:'Essentials',fields:{path:true,expectedTitle:title,...extra}});
assert.equal(br({nativeBrand:'mark'}).status,'fillBrand');
assert.equal(combo.attrs['data-shafa-brand-input'],'mark');
combo.value='Essentials';combo.attrs['aria-expanded']='true';combo.attrs['aria-controls']='brands';
body.children=body.children.filter(x=>x!==list);field.append(list);
list.children=[];list.append(el('p','Brand',{role:'option'}),el('p','Pretty Essentials',{role:'option'}));
assert.equal(br({read:true}).status,'manual');
assert.equal(br({lookup:true,realClick:'next'}).reason,'no_match');
const opt=el('div','',{role:'option'}).append(el('p','Essentials'));
opt.setAttribute=(k,v)=>opt.attrs[k]=v;list.append(opt);
assert.equal(br({lookup:true,realClick:'next'}).status,'clickBrand');
assert.equal(opt.attrs['data-shafa-brand-match'],'next');
assert.notEqual(br({read:true}).status,'selected');
list.append(el('div','Essentials',{role:'option'}));
assert.equal(br({lookup:true,realClick:'new'}).status,'ambiguous');
field.children.pop();combo.attrs['aria-expanded']='false';combo.value='';
holder.children[0].label='Essentials';assert.equal(br({read:true}).status,'selected');
holder.children[0].label='Pretty Essentials';assert.notEqual(br({read:true}).status,'selected');
console.log('Brand: exact option survived refresh; query, ambiguity and wrong committed item rejected.');
