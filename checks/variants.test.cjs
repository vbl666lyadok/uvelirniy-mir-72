const {test}=require('node:test');
const assert=require('node:assert/strict');
const {build,normalizeSize}=require('../preview/variants.js');
const {prepare}=require('../integration/import-offers.cjs');
const models=[{id:'ring',p:100,st:[1,1,0,0]},{id:'other',p:200,st:[0,1,0,0]}];
const rows=[
 {id:'guid-16',modelId:'ring',size:'16,0',price:100,stock:[1,0,0,0]},
 {id:'guid-17',modelId:'ring',size:'17',price:120,stock:[0,0,2,0]},
 {id:'guid-18',modelId:'ring',size:18,price:80,stock:[0,0,0,0]}
];
test('sizes become one model; source IDs, prices and salon stocks survive',()=>{
 const result=build(models,{},rows);
 assert.equal(result.length,2);
 assert.equal(result[0].variants.length,3);
 assert.deepEqual(result[0].st,[1,0,2,0]);
 assert.equal(result[0].p,100); // Not the cheap out-of-stock size.
 assert.equal(result[0].priceVaries,true);
 assert.equal(result[0].variants[1].sourceId,'guid-17');
 assert.equal(result[0].variants[1].price,120);
 assert.equal(normalizeSize('16,50'),'16.5');
 assert.deepEqual(models[0].st,[1,1,0,0]);
});
test('same size with different inventory IDs remains separately selectable',()=>{
 const result=build(models,{},rows.concat({...rows[1],id:'guid-17-b',price:130,weight:'3,2'}));
 assert.equal(result[0].variants.filter(v=>v.size==='17').length,2);
});
test('repeated full snapshots do not multiply stock, missing offers disappear',()=>{
 const first=build(models,{},rows);
 assert.deepEqual(build(first,{},rows)[0].st,[1,0,2,0]);
 const next=build(models,{},[rows[0]]);
 assert.equal(next[0].variants.length,1);
 assert.deepEqual(next[0].st,[1,0,0,0]);
});
test('rejects ambiguous or invalid imports before changing the catalogue',()=>{
 for(const invalid of [rows.concat(rows[0]),[{...rows[0],modelId:'unknown'}],[{...rows[0],price:-1}],[{...rows[0],stock:[1,0,0]}],[{...rows[0],stock:[1,-1,0,0]}],[{...rows[0],size:'16//17'}]])assert.throws(()=>build(models,{},invalid));
});
test('a verified catalogue size is not presented as an actual 1C ID or stock',()=>{
 const v=build(models,{ring:{sizes:['16.5']}},[])[0].variants[0];
 assert.equal(v.sourceId,null);assert.equal(v.stock,null);assert.equal(v.tracked,false);
});
test('import requires an explicit association, preserves IDs and overrides untrusted model hints',()=>{
 const mapping={'guid-16':'ring','guid-17':'ring','guid-18':'ring'};
 const result=prepare(rows.map(r=>({...r,modelId:'other'})),mapping,models,{});
 assert.deepEqual(result.map(r=>r.id),rows.map(r=>r.id));
 assert.ok(result.every(r=>r.modelId==='ring'));
 assert.throws(()=>prepare(rows,{'guid-16':'ring'},models,{}),/Нет подтверждённой модели/);
});
test('ring size grid stays visible even if no inventory record exists for a size',()=>{
 const ring={...models[0],c:'Кольца'};
 const result=build([ring],{},[rows[0]])[0];
 assert.equal(result.sizeGrid.length,19);
 assert.equal(result.sizeGrid[0],'14');assert.equal(result.sizeGrid.at(-1),'23');
 assert.equal(result.variants.length,1);
 assert.ok(result.sizeGrid.includes('20'));
 assert.ok(!result.variants.some(v=>v.size==='20'));
 assert.deepEqual(build([{...ring,sizeGrid:['16','17','18']}],{},[rows[0]])[0].sizeGrid,['16','17','18']);
});
test('chain thickness travels with each 1C record for the diameter choice',()=>{
 const chain=[{id:'chain',p:100,st:[0,0,0,0],c:'Цепи'}];
 const result=build(chain,{},[
  {id:'d30-45',modelId:'chain',size:'45',sizeLabel:true,price:100,stock:[1,0,0,0],diameter:'0,30'},
  {id:'d35-45',modelId:'chain',size:'45',sizeLabel:true,price:140,stock:[0,1,0,0],diameter:'0,35'},
  {id:'plain',modelId:'chain',size:'50',sizeLabel:true,price:150,stock:[0,0,0,0],assay:'750'}
 ])[0];
 assert.deepEqual(result.variants.map(v=>[v.id,v.diameter,v.assay]),[['d30-45','0,30',''],['d35-45','0,35',''],['plain','','750']]);
});
