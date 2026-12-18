'use strict';
const $=id=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const kinds={pair:'Кандидаты в дубли',weak:'Слабое совпадение',mixed:'Состав карточки',issue:'Противоречие в 1С'};
const labels={edit:'Исправить значение поля',join:'Показывать в одной модели',distinct:'Оставить разными моделями',split:'Выделить экземпляры в отдельную карточку',keep:'Оставить без правок',check:'Уточнить у специалиста'};
const money=n=>Number(n).toLocaleString('ru-RU')+' ₽';
let db, snapshot, records, active, cls='', visible=[], savedFilter, draft=[], dirty=false, editing=false, busy=false, cursor=new URL(location.href).hash.slice(1);
const msg=text=>{$('message').textContent=text};
function option(v,label,selected=false){return '<option value="'+esc(v)+'"'+(selected?' selected':'')+'>'+esc(label)+'</option>'}
function item(i){return db.items[i]}
function model(i){return db.models[item(i).model]}
function fullName(i){return item(i).fields['Наименование']}
function targets(c){return c.kind==='pair'||c.kind==='weak'?[...new Set(c.ids.flatMap(i=>model(i).ids))]:c.ids}
function record(c){return records[c.id]||{rules:[],version:0}}
function status(c){const r=record(c).rules;return !r.length?'new':r.some(v=>v.action==='check')?'check':'done'}
const statusLabel={new:'Без решения',check:'Нужна проверка',done:'Разобрано'};
function guard(){return !busy&&(!(dirty||editing)||confirm('Перейти без сохранения текущего выбора?'))}
function state(){return ['scope','status','search'].map(id=>$(id).value)}
function scopeMatches(c){return $('scope').value==='all'||($('scope').value==='weak')===(c.kind==='weak')}
function showList(wanted){
 const query=$('search').value.toLocaleLowerCase().trim();
 const group=$('status').value;
 const pool=db.cases.filter(c=>scopeMatches(c)&&(group==='all'||status(c)===group)&&(!query||c.search.includes(query)));
 const count={};for(const c of pool)count[c.cls]=(count[c.cls]||0)+1;
 $('classes').innerHTML=['',...db.classes].map(k=>'<button data-class="'+esc(k)+'" aria-current="'+(k===cls)+'"><span>'+esc(k||'Все классы')+'</span><small>'+(k?count[k]||0:pool.length)+'</small></button>').join('');
 $('mobileClasses').innerHTML=['',...db.classes].map(k=>option(k,(k||'Все классы')+' · '+(k?count[k]||0:pool.length),k===cls)).join('');
 visible=pool.filter(c=>!cls||c.cls===cls);
 active=visible.find(c=>c.id===wanted)||visible[0];
 const n=visible.indexOf(active);
 $('jump').innerHTML=active?visible.map((c,i)=>option(c.id,(i+1)+' / '+visible.length+' · '+item(c.ids[0]).article+' · '+(c.group&&c.kind==='issue'?c.group:c.cls),c===active)).join(''):option('','Нет совпадений');
 $('prev').disabled=n<=0;$('next').disabled=n<0||n>=visible.length-1;
 const counts={new:0,done:0,check:0};db.cases.forEach(c=>counts[status(c)]++);
 $('count').textContent='Разобрано '+counts.done+' из '+db.cases.length+' · отложено '+counts.check;$('progress').max=db.cases.length;$('progress').value=counts.done;
 savedFilter=state();dirty=editing=false;msg('');
 if(!active){$('content').innerHTML='<p class="empty">По выбранным фильтрам случаев нет.</p>';return}
 history.replaceState(null,'','#'+active.id);draft=structuredClone(record(active).rules);renderCase();
}
function showPhoto(i){
 const t=item(i);return '<img class="photo" loading="lazy" alt="" src="/'+esc(t.img||'assets/catalog-no-photo.png')+'">';
}
function storeLink(i){return 'http://127.0.0.1:8767/product.html?'+new URLSearchParams({id:item(i).model,variant:i})}
function short(i){const t=item(i);return [t.article||'Без артикула',t.size?'разм. '+t.size:'',t.weight?t.weight+' г':'',money(t.price),t.stock+' шт.'].filter(Boolean).join(' · ')}
function infoCard(i,k){
 const t=item(i),m=model(i),specs=Object.entries(t.fields).filter(([key])=>!['Наименование','Артикул'].includes(key));
 return '<article class="item">'+showPhoto(i)+'<span class="tag">'+esc(k)+' · '+esc(t.article)+'</span><h3>'+esc(fullName(i))+'</h3><div class="sub">'+esc(short(i))+'</div>'+
 (m.name!==fullName(i)?'<p class="sub">На сайте · '+esc(m.name)+'</p>':'')+
 '<a href="'+esc(storeLink(i))+'" target="_blank" rel="noopener">Карточка товара</a><details><summary>Характеристики 1С</summary><dl>'+specs.map(([a,b])=>'<dt>'+esc(a)+'</dt><dd>'+esc(b)+'</dd>').join('')+'</dl><small>ID · '+esc(i)+'</small></details></article>';
}
function renderCase(){
 const c=active;let examples=c.ids;
 if(c.kind==='mixed'){
  const ts=i=>(fullName(i).toLowerCase().match(/(?:^|\s)(браслет|цепь|кольцо|колье|серьги|подвеска)(?=[\s,.-]|$)/)||[])[1];
  const seen=new Map();for(const i of examples){const t=ts(i);if(t&&!seen.has(t))seen.set(t,i)} examples=[...seen.values()];if(!examples.length)examples=c.ids.slice(0,2);
 }
 $('content').innerHTML='<div class="panel"><p class="eyebrow">'+esc(kinds[c.kind])+' · '+esc(statusLabel[status(c)])+'</p><h2>'+esc(c.cls)+'</h2><p class="sub">'+esc(c.why)+'</p><div class="compare">'+examples.map((i,j)=>infoCard(i,c.kind==='mixed'?'Экземпляр':examples.length===1?'Позиция 1С':j?'Вариант Б':'Вариант А')).join('')+'</div>'+
 (c.compare?'<details><summary>Подробности сверки</summary><p class="sub">'+esc(c.compare).replaceAll('\n','<br>')+'</p></details>':'')+
 (c.kind==='mixed'?'<details><summary>Все экземпляры · '+c.ids.length+'</summary><div class="extras">'+c.ids.map(i=>'<div><a target="_blank" rel="noopener" href="'+esc(storeLink(i))+'">'+esc(short(i))+'</a><br>'+esc(fullName(i))+'</div>').join('')+'</div></details>':'')+'</div>'+
 '<section class="panel"><h3>Ваше решение</h3><div id="rules"></div><div class="controls"><label>Действие<select id="action">'+option('','Выберите действие')+
 ['edit',...(c.kind==='mixed'?['split']:c.kind==='issue'?[]:['join','distinct']),'keep','check'].map(k=>option(k,labels[k])).join('')+'</select></label><div id="editor"></div></div>'+
 '<div class="actions"><button class="primary" id="save">Сохранить решение</button><button id="saveNext">Сохранить и продолжить</button></div></section>';
 renderRules();
 $('action').onchange=()=>{editing=!!$('action').value;editPanel()};
 $('save').onclick=()=>save(false);$('saveNext').onclick=()=>save(true);
}
function renderRules(){
 $('rules').innerHTML=draft.map((r,j)=>'<div class="notice entry"><button data-remove="'+j+'" aria-label="Убрать это действие">Убрать</button><strong>'+esc(labels[r.action])+'</strong> · '+r.ids.length+' поз.'+(r.action==='edit'?'<br>'+esc(r.field)+' → '+esc(r.value):'')+(r.note?'<br>'+esc(r.note):'')+'</div>').join('');
 $('rules').querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{draft.splice(Number(b.dataset.remove),1);dirty=true;renderRules()});
}
function idList(ids,defaultIds){
 return '<div class="row"><strong>К каким экземплярам применить</strong><button type="button" id="markAll">Все ('+ids.length+')</button><button type="button" id="markNone">Снять выбор</button></div><div class="selection">'+ids.map(i=>'<label class="option"><input type="checkbox" name="target" value="'+esc(i)+'" '+(defaultIds.includes(i)?'checked':'')+'><span>'+esc(fullName(i))+'<small>'+esc(short(i))+' · ID '+esc(i)+'</small><small class="original"></small></span></label>').join('')+'</div>';
}
function editPanel(){
 const action=$('action').value,c=active,all=targets(c);
 if(!action){$('editor').innerHTML='';return}
 const fixed=new Set(['Наименование','Вид номенклатуры','Цвет металла','Проба металла','Артикул','Производитель','Вставка','Вид плетения']);
 for(const id of all)Object.keys(item(id).fields).forEach(k=>fixed.add(k));
 $('editor').innerHTML='<div class="controls">'+(action==='edit'?'<label>Поле 1С<select id="field">'+Array.from(fixed).map(k=>option(k,k,k===c.field)).join('')+'</select></label><div id="suggestions" class="picks"></div><label>Выбранное значение<textarea id="value" placeholder="Выберите вариант выше или впишите точное значение" maxlength="3000"></textarea></label>':'')+
 (['edit','split'].includes(action)?idList(all,action==='edit'&&c.kind!=='mixed'?c.ids:[]):'<p class="sub">'+(action==='join'?'Оба набора экземпляров будут отмечены как одна модель для сайта.':'Действие относится ко всему случаю.')+' Позиций 1С: '+all.length+'.</p>')+
 '<label>Комментарий для специалиста<textarea id="note" maxlength="3000" placeholder="При необходимости"></textarea></label><div><button id="append">Добавить действие к решению</button></div></div>';
 if(action==='edit'){
  const suggestions=()=>{const f=$('field').value;$('value').value='';
   const picks=new Map();
   const add=(value,label)=>{if(value&&!picks.has(value))picks.set(value,label)};
   c.ids.forEach((id,j)=>{add(item(id).fields[f],(c.kind==='pair'||c.kind==='weak')?(j?'Б · ':'А · '):'1С · ');if(f==='Наименование')add(model(id).name,'Сайт · ')});
   if(f==='Вид номенклатуры'){
    c.ids.forEach(id=>{const m=fullName(id).toLowerCase().match(/(?:^|\s)(браслет|цепь|кольцо|колье|серьги|подвеска|брошь)(?=[\s,.-]|$)/);if(m)add(m[1][0].toUpperCase()+m[1].slice(1),'По названию · ')});
   }
   if(f==='Цвет металла')c.ids.forEach(id=>{const m=fullName(id).toLowerCase().match(/из (красного|белого|ж[её]лтого|комбинированного) золота/);if(m){const a=m[1].slice(0,-3);add(a[0].toUpperCase()+a.slice(1)+'ое золото','По названию · ')}});
   if(['Цвет металла','Проба металла'].includes(f)){
    const values=new Set(Object.values(db.items).map(t=>t.fields[f]).filter(Boolean));
    for(const value of [...values].sort())add(value,'Справочник · ');
   }
   document.querySelectorAll('.selection .option').forEach(label=>{
    const i=label.querySelector('input').value;
    label.querySelector('.original').textContent='Сейчас в 1С · '+(item(i).fields[f]||'не заполнено');
   });
   $('suggestions').innerHTML=[...picks].map(([v,l])=>'<button type="button" data-v="'+esc(v)+'">'+esc(l+v)+'</button>').join('');
   $('suggestions').querySelectorAll('button').forEach(b=>b.onclick=()=>{$('value').value=b.dataset.v;$('value').focus()})
  };$('field').onchange=suggestions;suggestions();
 }
 if($('markAll'))for(const [id,on] of [['markAll',true],['markNone',false]])$(id).onclick=()=>document.querySelectorAll('[name=target]').forEach(p=>p.checked=on);
 $('append').onclick=()=>{try{append();msg('Действие добавлено. Сохраните решение.')}catch(e){msg(e.message)}};
}
function append(){
 const a=$('action').value;if(!a)return;
 const scoped=['edit','split'].includes(a),ids=scoped?[...document.querySelectorAll('[name=target]:checked')].map(c=>c.value):targets(active);
 const field=$('field')?.value||'',value=$('value')?.value.trim()||'',note=$('note').value.trim();
 if(!ids.length)throw Error('Выберите хотя бы один экземпляр.');
 if(a==='edit'&&!value)throw Error('Выберите или введите значение поля.');
 if(a==='split'&&ids.length===targets(active).length)throw Error('Отметьте экземпляры, которые нужно отделить от остальных.');
 if(draft.length&&(['keep','check'].includes(a)||draft.some(d=>['keep','check'].includes(d.action))))throw Error('Уберите предыдущее действие, чтобы заменить решение по всему случаю.');
 for(const d of draft){
  if(ids.some(i=>d.ids.includes(i))&&((a==='edit'&&d.action==='edit'&&field===d.field)||(a!=='edit'&&d.action!=='edit')))throw Error('Для этих позиций уже есть такое действие. Уберите прежнее или выберите другие позиции.');
 }
 draft.push({action:a,ids,field,value,note});dirty=true;editing=false;$('action').value='';editPanel();renderRules();
}
async function save(advance){
 if(busy)return;
 try{
  append();if(!dirty&&!draft.length)throw Error('Сначала выберите действие.');
  busy=true;document.querySelector('main').inert=true;const c=active,index=visible.indexOf(c),next=advance?visible[index+1]?.id:null;
  const res=await fetch('/api/decisions/'+c.id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({snapshot,version:record(c).version,rules:draft})});
  const data=await res.json();if(!res.ok)throw Error(data.error||'Не удалось сохранить решение.');
  records[c.id]=data;dirty=editing=false;showList(next||c.id);msg('Решение сохранено.');
 }catch(e){msg(e.message)}finally{busy=false;document.querySelector('main').inert=false}
}
function goto(id){if(guard()){showList(id);$('content').scrollIntoView({block:'start'})}else if(active)$('jump').value=active.id}
async function start(){
 const [a,b]=await Promise.all([fetch('/api/snapshot'),fetch('/api/decisions')]);if(!a.ok||!b.ok)throw Error('Не удалось загрузить сверку.');
 db=await a.json();const saved=await b.json();snapshot=saved.snapshot;records=saved.records;
 for(const c of db.cases)c.search=[c.cls,c.group,...targets(c).map(i=>[i,item(i).article,fullName(i),model(i).name].join(' '))].join(' ').toLowerCase();
 $('stamp').textContent='Выгрузка 1С · '+db.date.slice(0,10).split('-').reverse().join('.');
 if(db.cases.find(c=>c.id===cursor)?.kind==='weak')$('scope').value='weak';
 showList(cursor);$('content').setAttribute('aria-busy','false');
 $('classes').onclick=e=>{const b=e.target.closest('[data-class]');if(b&&guard()){cls=b.dataset.class;showList()}};
 $('mobileClasses').onchange=()=>{if(guard()){cls=$('mobileClasses').value;showList()}else $('mobileClasses').value=cls};
 for(const id of ['scope','status','search'])$(id).addEventListener(id==='search'?'input':'change',()=>{if(guard())showList();else ['scope','status','search'].forEach((v,i)=>$(v).value=savedFilter[i])});
 $('jump').onchange=()=>goto($('jump').value);$('prev').onclick=()=>goto(visible[visible.indexOf(active)-1].id);$('next').onclick=()=>goto(visible[visible.indexOf(active)+1].id);
 $('export').disabled=false;$('export').onclick=()=>{if(busy||dirty||editing){msg('Сохраните решение перед экспортом.');$('message').scrollIntoView();return}
 const counts=Object.values(records).filter(v=>v.rules.length);$('exportCount').textContent='Сохранено решений: '+counts.length+' из '+db.cases.length+'. В том числе требуют проверки: '+counts.filter(v=>v.rules.some(r=>r.action==='check')).length+'.';
 $('downloads').showModal()};
 $('close').onclick=()=>$('downloads').close();
 window.addEventListener('beforeunload',e=>{if(dirty||editing){e.preventDefault();e.returnValue=''}});
}
start().catch(e=>msg(e.message));
