const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({headless:true,channel:'chrome'});
 try{
 const p=await b.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));
 const base=process.env.SITE_URL||'http://127.0.0.1:8767/';
 await p.goto(base+'product.html?id=ring-08');await p.evaluate(()=>localStorage.clear());await p.reload();
 const rings=await p.evaluate(()=>UM_PRODUCTS.filter(p=>p.c==='Кольца'||p.c==='Обручальные').map(p=>({id:p.id,variants:p.variants})));
 assert.equal(rings.length,26);
 await p.setViewportSize({width:390,height:900});
 for(const ring of rings){
  assert.equal(ring.variants.length,19);assert.equal(ring.variants.filter(v=>v.stock.some(Boolean)).length,5);
  await p.goto(base+'product.html?id='+ring.id,{waitUntil:'domcontentloaded'});
  assert.equal(await p.locator('[data-size]').count(),19);
  assert.equal(await p.locator('[data-size]:not(.size--unavailable)').count(),5);
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 }
 const ring=rings.find(r=>r.id==='ring-08'),available=ring.variants.filter(v=>v.stock.some(Boolean)),missing=ring.variants.find(v=>!v.stock.some(Boolean));
 for(const width of [320,390,768,1440]){
  await p.setViewportSize({width,height:1000});await p.goto(base+'product.html?id=ring-08');await p.evaluate(()=>document.fonts.ready);
  await p.locator('[data-size="'+available[0].size+'"]').click();
  assert.ok((await p.locator('#variant-summary').textContent()).includes('В наличии'));
  assert.equal(await p.locator('#product-add').isDisabled(),false);
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  if(width===390||width===1440){await p.waitForTimeout(200);await p.screenshot({path:`/tmp/full-sizes-${width}.png`});}
 }
 await p.locator('[data-size="'+missing.size+'"]').click();assert.equal(await p.locator('#product-add').isDisabled(),true);assert.equal(await p.locator('#bb-buy').isDisabled(),true);
 assert.equal(await p.locator('.product-availability .mark--in,.product-availability .mark--last').count(),0);
 await p.locator('#product-reserve').click();assert.ok((await p.locator('.site-panel').textContent()).includes('Размер '+missing.size.replace('.',',')));await p.keyboard.press('Escape');
 for(const v of available.slice(0,2)){
  await p.locator('[data-size="'+v.size+'"]').click();await p.locator('#product-add').click();await p.keyboard.press('Escape');
 }
 assert.equal((await p.evaluate(()=>UM_SHOP.selection())).length,2);
 await p.reload();await p.locator('[data-open="cart"]').click();assert.equal(await p.locator('.saved-item').count(),2);await p.keyboard.press('Escape');
 assert.equal(await p.evaluate(v=>UM_SHOP.add(UM_PRODUCTS.find(p=>p.id==='ring-08'),{variantId:v.id}),missing),false);
 const chosen=available.find(v=>v.stock.reduce((a,b)=>a+b,0)===1),salon=chosen.stock.findIndex(Boolean),wrong=(salon+1)%4;
 const addresses=['Ленина, 81','Ленина, 83','Республики, 48','Республики, 181'];
 const article=await p.evaluate(()=>UM_PRODUCT_DETAILS['ring-08'].art);
 const query='catalog.html?q='+encodeURIComponent(article)+'&size='+chosen.size+'&salon=';
 await p.goto(base+query+encodeURIComponent(addresses[wrong]));assert.equal(await p.locator('#grid .item').count(),0);
 await p.goto(base+query+encodeURIComponent(addresses[salon]));assert.equal(await p.locator('#grid .item').count(),1);
 // Simulated real import: size grid exists even without an offer for every size.
 await p.route('**/offers.js',route=>route.fulfill({contentType:'application/javascript',body:'window.UM_1C_OFFERS='+JSON.stringify([
  {id:'real-a',modelId:'ring-08',size:'17',price:10000,stock:[1,0,0,0],weight:'2,8',article:'A'},
  {id:'real-b',modelId:'ring-08',size:'17',price:12000,stock:[0,1,0,0],weight:'3,1',article:'B'}
 ])+';'}));
 await p.goto(base+'product.html?id=ring-08');assert.equal(await p.locator('[data-size]').count(),19);
 await p.locator('[data-size="20"]').click();assert.equal(await p.locator('#product-add').isDisabled(),true);assert.ok((await p.locator('#variant-summary').textContent()).includes('отсутствует'));
 await p.locator('[data-size="17"]').click();assert.equal(await p.locator('#variant-select').isVisible(),true);
 await p.locator('#product-add').click();assert.equal(await p.locator('#size-error').isVisible(),true);
 await p.locator('#variant-select').selectOption('real-b');assert.equal(await p.locator('#p-price').textContent(),'8 400 ₽');await p.locator('#product-add').click();
 assert.equal((await p.evaluate(()=>UM_SHOP.selection()))[0].sourceId,'real-b');
 assert.deepEqual(errors,[]);console.log('PASS: all 26 rings, 19 sizes per ring, five available, four viewport sizes, unavailable/reserve, separate cart rows, persistence, same-offer filters, full grid without inventory, same-size specimens.');
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
