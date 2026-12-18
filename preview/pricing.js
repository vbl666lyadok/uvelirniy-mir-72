/* Shared pricing for cards, variants, price filters and cart. */
(function(root){
  'use strict';
  var fields=['c','m','s','a','w','art','id','size','variantId'];
  function norm(value){return String(value).trim().replace(/\s+/g,' ').toLocaleLowerCase('ru').replace(/ё/g,'е');}
  function compact(value){return norm(value).replace(/ /g,'');}
  function assay(model,variant){var m=String((variant||{}).assay||'').match(/\d{3}/)||String(model.m||'').match(/\b(\d{3})\b/);return m?m[0]:'';}
  function validate(rules){
    if(!Array.isArray(rules))throw new Error('Ожидается список правил скидок');
    var ids=new Set();
    rules.forEach(function(r){
      if(!r||typeof r.id!=='string'||!r.id||ids.has(r.id))throw new Error('Повторное или пустое правило скидки');
      if(!Number.isFinite(r.percent)||r.percent<0||r.percent>=100||!Number.isFinite(r.priority))throw new Error('Некорректная скидка: '+r.id);
      if(!r.when||typeof r.when!=='object'||Array.isArray(r.when))throw new Error('Некорректные условия: '+r.id);
      if((r.min!=null&&!Number.isFinite(r.min))||(r.max!=null&&!Number.isFinite(r.max)))throw new Error('Некорректный диапазон цен: '+r.id);
      Object.keys(r.when).forEach(function(key){
        var values=Array.isArray(r.when[key])?r.when[key]:[r.when[key]];
        if(!fields.includes(key)||!values.length||values.some(function(v){return !['string','number'].includes(typeof v)||!String(v).trim();}))throw new Error('Неизвестный или пустой параметр скидки: '+key);
      });
      ids.add(r.id);
    });
    return rules;
  }
  function quote(model,variant,rules){
    var base=variant?(variant.basePrice==null?variant.price:variant.basePrice):(model.basePrice==null?model.p:model.basePrice);
    if(!Number.isFinite(base)||base<=0)throw new Error('Некорректная базовая цена: '+model.id);
    var chosen=null;
    rules.slice().sort(function(a,b){return a.priority-b.priority;}).forEach(function(rule){
      // Как на сервере (customer/rules.py): все указанные условия, диапазон цен по базовой цене.
      if((rule.min!=null&&base<rule.min)||(rule.max!=null&&base>rule.max))return;
      var matches=Object.keys(rule.when).every(function(key){
        var values=Array.isArray(rule.when[key])?rule.when[key]:[rule.when[key]];
        if(!values.length)return true;
        var actual=key==='variantId'?[(variant||{}).id]:key==='size'?[(variant||{}).size]:key==='a'?[assay(model,variant)]:key==='art'?[(variant||{}).article,model.art].filter(Boolean).map(compact):[model[key]];
        return actual.some(function(a){return a!=null&&a!==''&&values.some(function(v){return key==='art'?compact(v)===a:norm(key==='size'?String(v).replace(',','.'):v)===norm(a);});});
      });
      if(matches&&(!chosen||rule.priority>=chosen.priority))chosen=rule;
    });
    var percent=chosen?chosen.percent:0;
    var price=percent?Math.min(base,Math.max(1,Math.round(base*(100-percent)/100))):base;
    return {basePrice:base,price:price,discountPercent:price<base?percent:0,discountRule:chosen?chosen.id:null};
  }
  function apply(products,rules){
    validate(rules);
    return products.map(function(p){
      var variants=(p.variants||[]).map(function(v){return Object.assign({},v,quote(p,v,rules));});
      if(!variants.length){var q=quote(p,null,rules);return Object.assign({},p,q,{p:q.price,variants:variants,priceVaries:false});}
      var available=variants.filter(function(v){return !v.tracked||v.stock.some(Boolean);});
      var displayed=available.length?available:variants;
      var cheapest=displayed.reduce(function(a,b){return b.price<a.price?b:a;});
      return Object.assign({},p,{variants:variants,p:cheapest.price,basePrice:cheapest.basePrice,
        discountPercent:cheapest.discountPercent,discountRule:cheapest.discountRule,
        priceVaries:new Set(displayed.map(function(v){return v.price;})).size>1});
    });
  }
  var api={apply:apply,quote:quote,validate:validate};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  // Скидки из админки (window.UM_SITE) действуют и для каталога из 1С; демонстрационные правила — только для макета.
  if(root&&root.UM_PRODUCTS){root.UM_PRODUCTS=apply(root.UM_PRODUCTS,root.UM_SITE?(root.UM_SITE.discounts||[]):(root.UM_CATALOG_SOURCE?[]:(root.UM_PRICING_RULES||[])));root.UM_PRICING=api;}
}(typeof window==='undefined'?null:window));
