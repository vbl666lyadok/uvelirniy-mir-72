const {test}=require('node:test');
const assert=require('node:assert/strict');
const {apply}=require('../preview/pricing.js');
const rules=[
 {id:'category',priority:10,percent:20,when:{c:'Кольца'}},
 {id:'white',priority:20,percent:30,when:{c:'Кольца',m:'Белое золото'}},
 {id:'specimen',priority:30,percent:10,when:{variantId:'sku-b'}}
];
test('category and catalogue filters select one rule without stacking discounts',()=>{
 const products=[{id:'red',c:'Кольца',m:'Красное золото',p:10000},{id:'white',c:'Кольца',m:'Белое золото',p:10000},{id:'other',c:'Серьги',p:10000}];
 const result=apply(products,rules);
 assert.deepEqual(result.map(p=>p.p),[8000,7000,10000]);
 assert.deepEqual(result.map(p=>p.basePrice),[10000,10000,10000]);
 assert.equal(products[0].p,10000);
 assert.deepEqual(apply(result,rules),result); // Repeated initialization never discounts twice.
});
test('old and new prices refer to the same cheapest available specimen',()=>{
 const products=[{id:'model',c:'Кольца',m:'Белое золото',p:10000,variants:[
  {id:'sku-a',size:'16',price:10000,tracked:true,stock:[1,0,0,0]},
  {id:'sku-b',size:'17',price:9000,tracked:true,stock:[0,1,0,0]},
  {id:'sold',size:'18',price:100,tracked:true,stock:[0,0,0,0]}
 ]}];
 const p=apply(products,rules)[0];
 assert.equal(p.p,7000);assert.equal(p.basePrice,10000);assert.equal(p.discountPercent,30);
 assert.equal(p.variants[1].price,8100);assert.equal(p.variants[1].basePrice,9000);
 assert.equal(p.priceVaries,true);assert.equal(p.variants[2].stock[0],0);
});
test('zero-percent exception removes a category discount; changing a rule starts from base price',()=>{
 const model={id:'ring',c:'Кольца',p:10000};
 const p=apply([model],rules)[0];
 assert.equal(apply([p],[{id:'new',priority:10,percent:15,when:{c:'Кольца'}}])[0].p,8500);
 assert.equal(apply([model],rules.concat({id:'exclude',priority:50,percent:0,when:{id:'ring'}}))[0].p,10000);
});
test('invalid or misspelled rules fail validation',()=>{
 for(const rule of [
  {id:'x',priority:1,percent:100,when:{}},
  {id:'x',priority:1,percent:-1,when:{}},
  {id:'x',priority:1,percent:20,when:{unknown:'value'}},
  {id:'x',priority:1,percent:20,when:{m:[]}}
 ])assert.throws(()=>apply([], [rule]));
 assert.throws(()=>apply([],rules.concat(rules[0])));
});
