/* Local browsing features; an order or reservation requires salon confirmation. */
(function () {
  'use strict';
  var $=function(s,r){return(r||document).querySelector(s);}, $$=function(s,r){return Array.from((r||document).querySelectorAll(s));};
  var ui=window.UM_UI, esc=ui.esc, rub=ui.rub, salons=ui.salons, products=window.UM_PRODUCTS||[];
  var aliases=window.UM_MODEL_ALIASES||{},catalog=window.UM_CATALOG;
  var canonicalId=function(id){return Object.prototype.hasOwnProperty.call(aliases,id)?aliases[id]:id;};
  var byId=function(id){return products.find(function(p){return p.id===canonicalId(id);});};
  // Страница получает с сервера только свои товары. Товары корзины и избранного догружаются,
  // а удаляются из списков, только если сервер подтвердил, что украшения больше нет на сайте.
  var gone=function(id){return catalog?catalog.isMissing(id):!byId(id);};
  function read(key,fallback){try{var v=JSON.parse(localStorage.getItem(key));return v==null?fallback:v;}catch(_){return fallback;}}
  function save(key,v){try{localStorage.setItem(key,JSON.stringify(v));}catch(_){}}
  var cartKey=window.UM_CATALOG_SOURCE?'um-cart-1c':window.UM_VARIANTS_DEMO?'um-cart-demo':'um-cart';
  var favorites=window.UM_ACCOUNT?window.UM_ACCOUNT.favorites():read('um-guest-favorites',[]),cart=read(cartKey,[]),selectedSalon=read('um-salon','');
  favorites=Array.isArray(favorites)?Array.from(new Set(favorites.map(canonicalId))):[];
  cart=Array.isArray(cart)?cart.filter(function(r){return r&&typeof r.id==='string'&&Number.isInteger(r.qty)&&r.qty>0&&r.qty<=99&&typeof r.size==='string';}):[];
  function tidy(){
    favorites=Array.from(new Set(favorites.map(canonicalId).filter(function(id){return !gone(id);})));
    cart=cart.filter(function(r){return !gone(r.id);}).map(function(row){
      row=Object.assign({},row,{id:canonicalId(row.id)});
      var p=byId(row.id);
      if(!p||row.variantId||!row.size)return row;
      var matches=(p.variants||[]).filter(function(v){return v.size===row.size.replace(',','.');});
      return matches.length===1?Object.assign({},row,{variantId:matches[0].id,sourceId:matches[0].sourceId,size:matches[0].size}):row;
    });
    save(cartKey,cart);
  }
  var ready=(catalog?catalog.ensure(favorites.concat(cart.map(function(r){return r.id;}))):Promise.resolve()).catch(function(){}).then(function(){tidy();sync();});
  function later(fn){return function(){var args=arguments;return ready.then(function(){return fn.apply(null,args);});};}
  if(!salons.some(function(s){return s.addr===selectedSalon;}))selectedSalon='';
  function icon(name){return '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-'+name+'"/></svg>';}
  function productUrl(p){return ui.productUrl(p);}
  var panel=document.createElement('dialog');panel.className='site-panel';panel.setAttribute('aria-labelledby','site-panel-title');document.body.appendChild(panel);
  var returnFocus=null,panelKind='';
  function openPanel(title,body,footer,kind){
    if(!panel.open)returnFocus=document.activeElement;
    panelKind=kind||'';
    panel.innerHTML='<div class="site-panel__head"><h2 class="d3" id="site-panel-title">'+esc(title)+'</h2><button class="iconbtn" type="button" data-panel-close aria-label="Закрыть">'+icon('close')+'</button></div><div class="site-panel__body">'+body+'</div>'+(footer?'<div class="site-panel__foot">'+footer+'</div>':'');
    if(!panel.open)panel.showModal();
    document.documentElement.classList.add('site-panel-open');$('[data-panel-close]',panel).focus();
  }
  panel.addEventListener('close',function(){document.documentElement.classList.remove('site-panel-open');if(returnFocus&&returnFocus.isConnected)returnFocus.focus({preventScroll:true});var b=$('.burger');if(b)b.setAttribute('aria-expanded','false');});
  panel.addEventListener('click',function(e){var r=panel.getBoundingClientRect();if(e.target.closest('[data-panel-close]')||(e.target===panel&&(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)))panel.close();});
  document.addEventListener('keydown',function(e){
    if(e.key!=='Tab'||e.defaultPrevented)return;
    var modal=e.target.closest('.site-panel[open],.product-dialog[open]');if(!modal)return;
    var controls=$$('a[href],button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]',modal).filter(function(el){return el.getClientRects().length&&!el.hidden;});
    var first=controls[0],last=controls[controls.length-1];
    if(!first){e.preventDefault();return;}
    if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}
    else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}
  });
  var status=document.createElement('div');status.className='shop-status';status.setAttribute('role','status');document.body.appendChild(status);var toastTimer;
  function toast(t){status.textContent=t;status.classList.add('is-visible');clearTimeout(toastTimer);toastTimer=setTimeout(function(){status.classList.remove('is-visible');},2600);}
  function sync(){
    $$('[data-favorite]').forEach(function(b){b.setAttribute('aria-pressed',String(favorites.includes(b.dataset.favorite)));});
    [['favorites',favorites.length,'Избранное'],['cart',cart.reduce(function(n,r){return n+r.qty;},0),'Корзина']].forEach(function(a){$$('[data-open="'+a[0]+'"]').forEach(function(b){b.setAttribute('aria-label',a[2]+', '+a[1]);var c=$('.cnt',b);if(c){c.textContent=a[1];c.hidden=!a[1];}});});
    document.dispatchEvent(new CustomEvent('um:shop-change'));
  }
  async function toggleFavorite(id){
    if(!byId(id))return;
    try{var on=await window.UM_ACCOUNT.toggleFavorite(id);toast(on?'Украшение сохранено в избранном':'Украшение убрано из избранного');return on;}
    catch(e){toast(e.message);}
  }
  document.addEventListener('um:account-change',function(){
    var next=window.UM_ACCOUNT.favorites();favorites=next.map(canonicalId);sync();
    (catalog?catalog.ensure(next):Promise.resolve()).catch(function(){}).then(function(){favorites=next.map(canonicalId).filter(function(id){return !gone(id);});sync();if(panel.open&&panelKind==='favorites')showFavorites();});
  });
  var showFavorites=later(function(){
    var shown=favorites.filter(function(id){return !!byId(id);});
    var body=shown.length?'<div class="saved-list">'+shown.map(function(id){var p=byId(id);return '<article class="saved-item"><a href="'+productUrl(p)+'"><img src="'+esc(window.productPhotoUrl(p.img))+'" alt="" width="88" height="88"></a><div><a href="'+productUrl(p)+'">'+esc(p.n)+'</a><p class="saved-price">'+ui.priceHtml(p)+'</p><button class="text-button" type="button" data-favorite="'+esc(id)+'">Убрать</button></div></article>';}).join('')+'</div>':'<div class="panel-empty">'+icon('heart')+'<p>Сохраните украшения, чтобы вернуться к ним позже.</p><a class="btn btn--ink" href="/catalog/">Выбрать украшение</a></div>';
    openPanel('Избранное',body,'<a class="btn btn--ink" href="/account.html#favorites">'+(window.UM_ACCOUNT.state.user?'Избранное и виш-листы':'Войти и сохранить избранное')+'</a>','favorites');
  });
  function cartInfo(row) {
    var p=byId(row.id);
    if(!p)return {product:null,variant:null,available:false,price:0,size:row.size};
    var variants=p.variants||[];
    var v=variants.find(function(v){return v.id===row.variantId;});
    // Migrate an older size-only selection only if it identifies exactly one record.
    if(!row.variantId&&row.size){var matches=variants.filter(function(v){return v.size===row.size.replace(',','.');});if(matches.length===1)v=matches[0];}
    var available=variants.length?!!v&&window.UM_VARIANTS.available(v):!row.variantId;
    if(v&&v.tracked&&row.qty>v.stock.reduce(function(a,b){return a+b;},0))available=false;
    return {product:p,variant:v,available:available,price:v?v.price:p.p,size:v?v.size:row.size};
  }
  var showCart=later(function(){
    var sum=0,hasUnavailable=false;
    var body=cart.length?'<div class="saved-list">'+cart.map(function(row,i){
      var info=cartInfo(row),p=info.product,v=info.variant;
      if(!p)return '';
      if(info.available)sum+=info.price*row.qty;else hasUnavailable=true;
      return '<article class="saved-item"><a href="'+productUrl(p)+'"><img src="'+esc(window.productPhotoUrl(p.img))+'" alt="" width="88" height="88"></a><div><a href="'+productUrl(p)+'">'+esc(p.n)+'</a><p class="item__material">'+(v&&v.assay?'Проба '+esc(v.assay)+' · ':'')+(v&&v.diameter?'Диаметр '+esc(v.diameter)+' мм · ':'')+(info.size?'Размер '+esc(info.size.replace('.',','))+' · ':'')+row.qty+' шт.</p>'+(v&&v.article?'<p class="panel-note">Арт. '+esc(v.article)+(v.weight?' · '+esc(v.weight)+' г':'')+'</p>':'')+'<p class="saved-price">'+(info.available?ui.priceHtml(v||p,{qty:row.qty,from:false}):'Уточните вариант и наличие')+'</p><button class="text-button" type="button" data-cart-remove="'+i+'">Убрать</button></div></article>';
    }).join('')+'</div>':'<div class="panel-empty">'+icon('bag')+'<p>Здесь будут украшения, которые вы выбрали.</p><a class="btn btn--ink" href="/catalog/">Перейти в каталог</a></div>';
    var footer=cart.length?'<div class="cart-total"><span>'+(hasUnavailable?'Сумма доступных позиций':'Сумма украшений')+'</span><b class="num">'+rub(sum)+'</b></div><p class="panel-note">Способ получения и оплаты выберете на следующем шаге. Менеджер подтвердит наличие перед выдачей.</p>'+(sum?'<a class="btn btn--ink" href="/checkout.html">Оформить заказ '+icon('arrow')+'</a>':'<p class="panel-note">Уберите недоступные позиции или выберите другой размер, чтобы оформить заказ.</p>')+'<a class="text-button" href="tel:+79630611111">Позвонить консультанту</a>':'';
    openPanel('Корзина',body,footer,'cart');
  });
  function add(p,options){
    if(!p||!byId(p.id))return false;
    p=byId(p.id);
    options=options||{};
    var variants=p.variants||[],v=variants.find(function(v){return v.id===options.variantId;});
    if (!v && variants.length===1 && !variants[0].size) v=variants[0];
    if(variants.length&&!v){toast('Сначала выберите размер изделия');location.href=productUrl(p)+'#purchase';return false;}
    if(v&&!window.UM_VARIANTS.available(v)){toast('Этот размер сейчас отсутствует');return false;}
    var variantId=v?v.id:null,size=v?v.size:'';
    var row=cart.find(function(r){return r.id===p.id&&(r.variantId||null)===variantId;});
    var limit=v&&v.tracked?Math.min(99,v.stock.reduce(function(a,b){return a+b;},0)):99;
    if(row&&row.qty>=limit){toast('Больше изделий этого размера сейчас нет');return false;}
    if(row)row.qty+=1;else cart.push({id:p.id,variantId:variantId,sourceId:v?v.sourceId:null,size:size,qty:1});
    save(cartKey,cart);sync();showCart();return true;
  }
  // Заявки с сайта: обратный звонок, вопрос, примерка, «Нашли дешевле», «Под заказ». Попадают в админку, раздел «Заявки».
  var LEADS={
    callback:{title:'Обратный звонок',intro:'Перезвоним в рабочее время салонов.',comment:'Удобное время или вопрос',required:false},
    question:{title:'Поможем выбрать украшение',intro:'Расскажите, что ищете: размер, бюджет, повод. Консультант перезвонит и подберёт варианты.',comment:'Ваш вопрос',required:false},
    fitting:{title:'Примерить в салоне',intro:'Подготовим украшение к визиту и подтвердим наличие перед встречей.',comment:'Когда удобно прийти',required:false,salon:true},
    cheaper:{title:'Нашли дешевле?',intro:'Пришлите ссылку на предложение — менеджер сравнит и предложит лучшую цену, если это возможно.',comment:'Ссылка на предложение и цена',required:true},
    preorder:{title:'Под заказ',intro:'Нет нужного размера или пробы? Узнаем, можно ли привезти украшение из другого салона или заказать у производителя.',comment:'Какой размер или вариант нужен',required:true}
  };
  function siteSalons(){var list=(window.UM_SITE||{}).salons||[];return list.length?list.filter(function(s){return s.pickup;}).map(function(s){return s.name+(s.address&&s.address.indexOf(s.name)<0?', '+s.address:'');}):salons.map(function(s){return s.addr;});}
  function lead(kind,ctx){
    ctx=ctx||{};var cfg=LEADS[kind];if(!cfg)return;
    var p=ctx.product,v=ctx.variant,user=(window.UM_ACCOUNT&&window.UM_ACCOUNT.state.user)||{};
    var item=p?'<div class="consult-product"><img src="'+esc(window.productPhotoUrl(p.img))+'" alt="" width="96" height="96"><div><h3>'+esc(p.n)+'</h3><p>'+esc(p.m)+(v&&v.size?' · Размер '+esc(String(v.size).replace('.',',')):'')+(v&&v.article?' · Арт. '+esc(v.article):p.art?' · Арт. '+esc(p.art):'')+'</p></div></div>':'';
    var body=item+'<p>'+esc(cfg.intro)+'</p><form class="shop-form lead-form" novalidate>'+
      '<label class="shop-field"><span>Как к вам обращаться</span><input name="name" autocomplete="name" maxlength="80" value="'+esc(user.name||'')+'"></label>'+
      '<label class="shop-field"><span>Телефон</span><input name="phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="30" placeholder="+7 900 000-00-00" value="'+esc(user.phone||'')+'"></label>'+
      (cfg.salon?'<label class="shop-field"><span>Салон</span><select name="salon">'+siteSalons().map(function(s){return '<option>'+esc(s)+'</option>';}).join('')+'</select></label>':'')+
      '<label class="shop-field"><span>'+esc(cfg.comment)+(cfg.required?'':' <small>необязательно</small>')+'</span><textarea name="comment" rows="3" maxlength="900"></textarea></label>'+
      '<label class="shop-check"><input type="checkbox" name="consent"><span>Даю согласие на обработку персональных данных по <a href="/privacy.html" target="_blank">политике конфиденциальности</a></span></label>'+
      '<p class="shop-error" role="alert" hidden></p><button class="btn btn--ink" type="submit">Отправить</button></form>';
    openPanel(cfg.title,body,'<a class="text-button" href="tel:+79630611111">Или позвоните: +7 963 061 11 11</a>','lead');
    var form=$('.lead-form',panel),error=$('.shop-error',form),field=function(n){return form.elements.namedItem(n);};
    form.addEventListener('submit',async function(e){
      e.preventDefault();error.hidden=true;
      var comment=field('comment').value.trim();if(field('salon'))comment='Салон: '+field('salon').value+(comment?'. '+comment:'');
      var data={kind:kind,name:field('name').value.trim(),phone:field('phone').value.trim(),comment:comment,consent:field('consent').checked,page:(location.pathname+location.search).slice(0,300)};
      if(p){data.modelId=p.id;if(v&&v.sourceId)data.sourceId=v.sourceId;}
      var problem=!data.name?'Укажите, как к вам обращаться.':data.phone.replace(/\D/g,'').length<10?'Укажите телефон с кодом, например +7 900 000-00-00.':(cfg.required&&!field('comment').value.trim())?'Заполните поле «'+cfg.comment+'».':!data.consent?'Подтвердите согласие на обработку данных.':'';
      if(problem){error.textContent=problem;error.hidden=false;return;}
      var button=$('[type="submit"]',form);button.disabled=true;button.textContent='Отправляем…';
      try{var result=await window.UM_ACCOUNT.request('/leads/create',data);form.outerHTML='<div class="shop-done" role="status"><p class="kicker">Заявка принята</p><h3 class="d3">№ '+esc(result.lead.number)+'</h3><p>Менеджер свяжется с вами по телефону '+esc(data.phone)+'.</p></div>';}
      catch(err){error.textContent=err.message;error.hidden=false;button.disabled=false;button.textContent='Отправить';}
    });
  }
  // «Намекнуть о подарке»: ссылка на украшение в мессенджер или письмо, без отправки чужих адресов на сервер.
  function hint(p){
    var url=new URL(productUrl(p),location.href).href,text='Мне очень нравится это украшение: '+p.n+' — '+url;
    var enc=encodeURIComponent;
    openPanel('Намекнуть о подарке','<p>Отправьте ссылку близкому человеку — пусть знает, что вас порадует.</p><div class="hint-actions"><a class="btn btn--line" href="https://wa.me/?text='+enc(text)+'" target="_blank" rel="noopener">WhatsApp</a><a class="btn btn--line" href="https://t.me/share/url?url='+enc(url)+'&text='+enc('Мне очень нравится это украшение: '+p.n)+'" target="_blank" rel="noopener">Telegram</a><a class="btn btn--line" href="mailto:?subject='+enc('Подарок, который меня порадует')+'&body='+enc(text)+'">Письмо</a><button class="btn btn--line" type="button" data-copy-link="'+esc(url)+'">Скопировать ссылку</button></div>','','hint');
  }
  function reserve(p,options){options=options||{};var selected=(p.variants||[]).find(function(v){return v.id===options.variantId;});lead('fitting',{product:p,variant:selected});}
  window.UM_LEAD={open:lead,hint:hint};
  window.UM_SHOP={selection:function(){return cart.map(function(row){var info=cartInfo(row);return {modelId:row.id,variantId:info.variant?info.variant.id:null,sourceId:info.variant?info.variant.sourceId:null,size:info.size,qty:row.qty,price:info.price,available:info.available};});},add:add,reserve:reserve,toggleFavorite:toggleFavorite,isFavorite:function(id){return favorites.includes(id);},openCart:showCart,
    // Для страницы оформления: количество, удаление и очистка после заказа.
    setQty:function(i,qty){var row=cart[i];if(!row)return false;var info=cartInfo(row),v=info.variant,limit=v&&v.tracked?Math.min(99,v.stock.reduce(function(a,b){return a+b;},0)):99;qty=Math.max(1,Math.min(limit||1,Math.floor(Number(qty)||1)));row.qty=qty;save(cartKey,cart);sync();return qty;},
    remove:function(i){if(!cart[i])return;cart.splice(i,1);save(cartKey,cart);sync();},
    clear:function(){cart=[];save(cartKey,cart);sync();},
    info:function(){return cart.map(function(row){var info=cartInfo(row);return {row:row,product:info.product,variant:info.variant,price:info.price,size:info.size,available:info.available};}).filter(function(line){return line.product;});},
    ready:ready};
  $$('.search').forEach(function(form){form.onsubmit=null;form.removeAttribute('onsubmit');form.action='/catalog/';form.method='get';var f=$('input',form);f.name='q';f.autocomplete='off';f.value=new URLSearchParams(location.search).get('q')||'';});
  function navLink(label,params){return '<a href="'+(params&&params.c?ui.categoryUrl(params.c):'/catalog/'+(params?'?'+new URLSearchParams(params).toString():''))+'">'+label+icon('arrow')+'</a>';}
  function showMenu(){var body='<nav class="mobile-menu" aria-label="Мобильная навигация"><p class="mobile-menu__heading">Украшения</p>'+navLink('Все украшения')+["Кольца", "Обручальные", "Серьги", "Колье", "Браслеты", "Цепи", "Подвесы"].map(function(c){return navLink(c,{c:c});}).join('')+'<p class="mobile-menu__heading">Особенный выбор</p><a href="/promotions.html">Акции и предложения'+icon('arrow')+'</a><a href="/certificates.html">Подарочные сертификаты'+icon('arrow')+'</a><a href="/trade-in.html">Золотой обмен'+icon('arrow')+'</a><p class="mobile-menu__heading">Покупателю</p><a href="/account.html">Личный кабинет'+icon('arrow')+'</a><a href="/delivery.html">Доставка и самовывоз'+icon('arrow')+'</a><a href="/payment.html">Оплата и рассрочка'+icon('arrow')+'</a><a href="/workshop.html">Ювелирная мастерская'+icon('arrow')+'</a><a href="/warranty.html">Гарантия и возврат'+icon('arrow')+'</a><a href="/faq.html">Вопросы и ответы'+icon('arrow')+'</a><p class="mobile-menu__heading">Ювелирный мир</p><a href="/about.html">О компании'+icon('arrow')+'</a><a href="/salons.html">Наши салоны'+icon('arrow')+'</a><a href="/reviews.html">Отзывы покупателей'+icon('arrow')+'</a><a href="/news.html">Новости и статьи'+icon('arrow')+'</a></nav>';openPanel('Меню',body,'<a class="text-button" href="tel:+79630611111">+7 963 061 11 11</a>','menu');var b=$('.burger');if(b)b.setAttribute('aria-expanded','true');}
  function showSalons(){openPanel('Выберите салон','<p class="panel-note">Покажем украшения из выбранного салона.</p><div class="salon-options">'+salons.map(function(s){return '<button class="salon-option" type="button" data-select-salon="'+esc(s.addr)+'"><span class="salon__mark">'+s.code+'</span><span>'+s.addr+'</span>'+icon('arrow')+'</button>';}).join('')+'</div>','<a class="text-button" href="/salons.html">Адреса и маршруты</a>','salons');}
  $$('[data-salon] b').forEach(function(b){b.textContent=selectedSalon||'Все салоны';});
  document.addEventListener('click',function(e){var b=e.target.closest('button,a');if(!b)return;
    if(b.matches('[data-favorite]')){e.preventDefault();toggleFavorite(b.dataset.favorite);}
    else if(b.matches('[data-product-cart]')){var p=byId(b.dataset.productCart);if(p){if((p.variants||[]).length||['Кольца','Обручальные','Браслеты','Цепи'].includes(p.c)){location.href=productUrl(p)+'#purchase';}else add(p);}}
    else if(b.matches('[data-open="favorites"]'))showFavorites();else if(b.matches('[data-open="cart"]'))showCart();else if(b.matches('.burger'))showMenu();else if(b.matches('[data-salon]'))showSalons();
    else if(b.matches('[data-select-salon]')){save('um-salon',b.dataset.selectSalon);location.href='/catalog/?'+new URLSearchParams({salon:b.dataset.selectSalon});}
    else if(b.matches('[data-cart-remove]')){cart.splice(Number(b.dataset.cartRemove),1);save(cartKey,cart);sync();showCart();}
    else if(b.matches('[data-consult]')){e.preventDefault();lead('question');}
    else if(b.matches('[data-lead]')&&!b.hasAttribute('data-lead-product')){e.preventDefault();lead(b.dataset.lead);}
    else if(b.matches('[data-copy-link]')){navigator.clipboard&&navigator.clipboard.writeText(b.dataset.copyLink).then(function(){toast('Ссылка скопирована');},function(){toast('Не удалось скопировать ссылку');});}
    else if(panel.open&&panelKind==='menu'&&b.tagName==='A')panel.close();
  });
  $$('[data-product-grid]').forEach(function(el){var picks=((window.UM_SITE||{}).picks||[]).map(byId).filter(Boolean);var selected=picks.length?picks:window.UM_CATALOG_SOURCE?products.filter(function(p){return p.st.some(Boolean);}).slice(0,4):el.dataset.productGrid.split(',').map(byId).filter(Boolean);el.innerHTML=selected.map(ui.itemHtml).join('');});
  function rotateCategoryPhotos() {
    $$('.home-categories .cat').forEach(function(link) {
      var url = new URL(link.href);
      var category = (catalog && catalog.categoryOf(url.pathname)) || url.searchParams.get('c');
      var slot = $('.cat__shot', link);
      var storageKey = 'um-category-photo-' + category;
      var lastPhoto = read(storageKey, '');
      // Фото на белом фоне из наличия: сервер присылает несколько на выбор (UM_PAGE.categoryPhotos).
      var sent = ((window.UM_PAGE || {}).categoryPhotos || {})[category];
      var eligible = sent ? [] : products.filter(function(p) {
        return p.c === category && p.whiteCategoryPhoto === true && p.st.some(function(qty) { return qty > 0; });
      });
      var choices = sent ? sent.slice() : Array.from(new Set(eligible.map(function(p) { return window.productPhotoUrl(p.img); })));
      if (choices.length > 1) choices = choices.filter(function(src) { return src !== lastPhoto; });
      slot.replaceChildren();
      if (!choices.length) return;
      var img = document.createElement('img');
      img.alt = '';
      img.width = img.height = 200;
      function pick() {
        if (!choices.length) { img.remove(); return; }
        var index = Math.floor(Math.random() * choices.length);
        img.src = choices.splice(index, 1)[0];
        save(storageKey, img.getAttribute('src'));
      }
      img.addEventListener('error', pick);
      slot.appendChild(img);
      pick();
    });
  }
  if ($('.home-categories')) {
    rotateCategoryPhotos();
    window.addEventListener('pageshow', function(event) {
      if (event.persisted) rotateCategoryPhotos();
    });
  }
  sync();document.addEventListener('um:products-rendered',sync);
})();

/* Подсказки поиска: украшения, разделы и артикулы по мере ввода. Ищет сервер (/api/catalog/suggest). */
(function () {
  'use strict';
  var ui = window.UM_UI, catalog = window.UM_CATALOG;
  if (!ui || !catalog) return;
  var esc = ui.esc, uid = 0;
  function norm(value) { return String(value || '').toLocaleLowerCase('ru').replace(/ё/g, 'е').replace(/[«»"]/g, ' ').replace(/\s+/g, ' ').trim(); }
  function mark(text, query) {
    // Подсвечиваем совпавшие слова; текст экранируется по частям, без сборки HTML из пользовательского ввода.
    text = String(text || '');
    var lower = text.toLocaleLowerCase('ru').replace(/ё/g, 'е'), ranges = [];
    norm(query).split(' ').filter(function (w) { return w.length > 1; }).forEach(function (w) {
      var at = lower.indexOf(w);
      if (at >= 0) ranges.push([at, at + w.length]);
    });
    ranges.sort(function (a, b) { return a[0] - b[0]; });
    var html = '', pos = 0;
    ranges.forEach(function (r) {
      if (r[0] < pos) return;
      html += esc(text.slice(pos, r[0])) + '<mark>' + esc(text.slice(r[0], r[1])) + '</mark>';
      pos = r[1];
    });
    return html + esc(text.slice(pos));
  }
  function attach(form) {
    var input = form.querySelector('input');
    if (!input || form.dataset.suggest) return;
    form.dataset.suggest = '1';
    var id = 'search-suggest-' + (++uid), list = document.createElement('div'), timer = null, active = -1;
    list.className = 'search-suggest'; list.id = id; list.setAttribute('role', 'listbox'); list.setAttribute('aria-label', 'Подсказки поиска'); list.hidden = true;
    form.appendChild(list);
    input.setAttribute('role', 'combobox'); input.setAttribute('aria-autocomplete', 'list'); input.setAttribute('aria-controls', id); input.setAttribute('aria-expanded', 'false');
    function options() { return Array.prototype.slice.call(list.querySelectorAll('[role="option"]')); }
    function close() { list.hidden = true; active = -1; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); }
    function highlight(i) {
      var items = options(); if (!items.length) return;
      active = (i + items.length) % items.length;
      items.forEach(function (el, n) { el.setAttribute('aria-selected', String(n === active)); });
      input.setAttribute('aria-activedescendant', items[active].id);
      items[active].scrollIntoView({ block: 'nearest' });
    }
    var seq = 0;
    function render() {
      var query = input.value.trim(), mine = ++seq;
      if (query.length < 2) { close(); return; }
      catalog.suggest(query).then(function (result) {
        if (mine !== seq || input.value.trim() !== query) return;
        var n = 0, html = '';
        if (result.categories.length) html += '<p class="search-suggest__group">Разделы</p>' + result.categories.map(function (c) { return '<a role="option" id="' + id + '-' + (n++) + '" class="search-suggest__cat" href="' + esc(c.url) + '">' + mark(c.name, query) + '</a>'; }).join('');
        if (result.products.length) html += '<p class="search-suggest__group">Украшения</p>' + result.products.map(function (p) {
          return '<a role="option" id="' + id + '-' + (n++) + '" class="search-suggest__item" href="' + esc(p.u) + '"><img src="' + esc(p.img) + '" alt="" width="48" height="48" loading="lazy"><span><b>' + mark(p.n, query) + '</b><small>' + esc(p.c) + (p.art ? ' · Арт. ' + esc(p.art) : '') + '</small></span><span class="search-suggest__price num">' + (p.priceVaries ? 'от ' : '') + esc(ui.rub(p.price)) + '</span></a>';
        }).join('');
        html += result.total ? '<a role="option" id="' + id + '-' + (n++) + '" class="search-suggest__all" href="/catalog/?q=' + encodeURIComponent(query) + '">Все результаты: ' + result.total + '</a>' : '<p class="search-suggest__empty">Ничего не нашлось. Проверьте написание или поищите по артикулу.</p>';
        list.innerHTML = html; list.hidden = false; active = -1; input.setAttribute('aria-expanded', 'true'); input.removeAttribute('aria-activedescendant');
      }).catch(function () { if (mine === seq) close(); });
    }
    input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(render, 120); });
    input.addEventListener('focus', function () { if (input.value.trim().length >= 2) render(); });
    input.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowDown') { if (list.hidden) render(); event.preventDefault(); highlight(active + 1); }
      else if (event.key === 'ArrowUp') { event.preventDefault(); highlight(active - 1); }
      else if (event.key === 'Escape') { if (!list.hidden) { event.preventDefault(); close(); } }
      else if (event.key === 'Enter' && active >= 0 && !list.hidden) { event.preventDefault(); location.href = options()[active].getAttribute('href'); }
    });
    list.addEventListener('mousedown', function (event) { event.preventDefault(); });
    document.addEventListener('click', function (event) { if (!form.contains(event.target)) close(); });
    form.addEventListener('submit', close);
  }
  Array.prototype.forEach.call(document.querySelectorAll('.search'), attach);
}());

/* Кнопка «Перезвоните мне» рядом с телефоном в верхней строке. */
(function () {
  'use strict';
  var phone = document.querySelector('.util__phone');
  if (!phone || document.querySelector('.util__callback')) return;
  var button = document.createElement('button');
  button.type = 'button'; button.className = 'util__callback'; button.setAttribute('data-lead', 'callback'); button.textContent = 'Перезвоните мне';
  phone.insertAdjacentElement('afterend', button);
}());
