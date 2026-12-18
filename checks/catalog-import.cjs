/* Real snapshot contract and customer flows; no fixed fixture product IDs. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
const staged=process.argv.includes('--staged');
const plan=JSON.parse(fs.readFileSync(process.env.UM_PLAN || path.join(root,'.local/auto-catalog/latest-plan.json')));
const source=staged?['window.UM_MODEL_ALIASES='+JSON.stringify(plan.aliases||{}),'window.UM_CATALOG_SOURCE='+JSON.stringify(plan.meta), 'window.UM_SALONS='+JSON.stringify(plan.salons),'window.UM_PRODUCTS='+JSON.stringify(plan.products),'window.UM_PRODUCT_DETAILS='+JSON.stringify(plan.details),'window.UM_1C_OFFERS='+JSON.stringify(plan.offers),'window.UM_VARIANTS_DEMO=false'].join(';')+';':fs.readFileSync(path.join(root,'preview/data.js'),'utf8');
const ctx={window:{}};vm.createContext(ctx);vm.runInContext(source,ctx);
for(const file of ['product-details','offers','variants','pricing-rules','pricing'])vm.runInContext(fs.readFileSync(path.join(root,'preview',file+'.js'),'utf8'),ctx);
const products=ctx.window.UM_PRODUCTS;
assert.equal(products.length,plan.products.length);assert.equal(ctx.window.UM_VARIANTS_DEMO,false);
const baseline=JSON.parse(fs.readFileSync(process.env.UM_RAW_PLAN || path.join(root,'.local/1c-catalog-plan-ungrouped.json')));
const sourceOffers=new Map(baseline.offers.map(x=>[x.id,x]));
const seen=new Set();
for(const p of products){
 assert.equal(p.discountPercent,0);
 let total=[0,0,0,0];
 for(const v of p.variants){
  const offer=sourceOffers.get(v.sourceId);assert.ok(offer);assert.ok(!seen.has(v.sourceId));seen.add(v.sourceId);
  assert.equal(v.price,offer.price);assert.equal(v.size,offer.size);assert.equal(v.weight,offer.weight);assert.equal(v.article,offer.article);
  assert.deepEqual(Array.from(v.stock),offer.stock);assert.equal(v.modelId,p.id);
  total=total.map((n,i)=>n+v.stock[i]);
 }
 assert.deepEqual(Array.from(p.st),total);
 const available=p.variants.filter(v=>v.stock.some(Boolean));
 assert.equal(p.p,Math.min(...(available.length?available:p.variants).map(v=>v.price)));
}
assert.equal(seen.size,sourceOffers.size);
const inStock=products.filter(p=>p.st.some(Boolean));
assert.equal(inStock.length,plan.meta.inStock);
const sample=inStock.find(p=>p.variants.length===1&&p.variants[0].size&&!p.variants[0].size.includes('–'));
const sold=products.find(p=>p.variants.length===1&&!p.st.some(Boolean)&&p.variants[0].size&&!p.variants[0].size.includes('–'));
(async()=>{
 const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'/Users/slncr/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 const errors=[],rows=[];
 const base=process.env.SITE_URL||'http://127.0.0.1:8767/';
 for(const width of [320,390,1440]){
  const page=await browser.newPage({viewport:{width,height:900}});page.on('pageerror',e=>errors.push(e.message));
  if(staged)await page.route(/\/data\.js(?:\?.*)?$/,route=>route.fulfill({contentType:'application/javascript',body:source}));
  const checkWidth=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'horizontal overflow '+width);
  await page.goto(base+'catalog.html');await page.waitForSelector('#grid .item');
  assert.equal(await page.evaluate(()=>UM_PRODUCTS.length),plan.products.length);
  assert.equal(await page.locator('#grid .item').count(),24);await checkWidth();
  if(!staged){await page.locator('#grid').scrollIntoViewIfNeeded();await page.waitForFunction(()=>[...document.querySelectorAll('#grid .item img')].filter(i=>i.getBoundingClientRect().top<innerHeight).every(i=>i.complete&&i.naturalWidth>0));}
  await page.goto(base+'catalog.html?page=64');await page.waitForSelector('#grid .item');assert.equal(await page.locator('#pager [aria-current]').textContent(),'64');assert.ok(await page.locator('#pager > *').count()<=7);await checkWidth();
  await page.goto(base+'catalog.html?stock=1');await page.waitForSelector('#grid .item');
  assert.ok(await page.evaluate(()=>[...document.querySelectorAll('#grid .item')].every(e=>UM_PRODUCTS.find(p=>p.id===e.dataset.productId).st.some(Boolean))));
  await page.goto(base+'catalog.html?c='+encodeURIComponent('Серьги'));
  assert.equal(await page.locator('#grid .item').count(),Math.min(24,products.filter(p=>p.c==='Серьги').length));
  assert.ok(await page.evaluate(()=>[...document.querySelectorAll('#grid .item')].every(e=>UM_PRODUCTS.find(p=>p.id===e.dataset.productId).c==='Серьги')));
  await page.goto(base+'catalog.html?salon='+encodeURIComponent('Ленина, 83'));await page.waitForSelector('#grid .item');
  assert.ok(await page.evaluate(()=>[...document.querySelectorAll('#grid .item')].every(e=>UM_PRODUCTS.find(p=>p.id===e.dataset.productId).st[1]>0)));
  await page.goto(base+'catalog.html?salon='+encodeURIComponent('Ленина, 81'));assert.equal(await page.locator('#grid .item').count(),0,'unconfirmed warehouse address cannot silently show stock at every store');
  await page.goto(base+'catalog.html?q='+encodeURIComponent(sample.art));await page.waitForSelector('#grid .item');
  assert.ok(await page.locator('#grid').innerText());
  await page.goto(base+'product.html?id='+sample.id);await page.waitForSelector('#product-add');
  await page.locator('[data-size="'+sample.variants[0].size+'"]').click();
  assert.equal(await page.locator('#product-add').isEnabled(),true);
  await page.locator('#product-add').click();
  const selection=await page.evaluate(()=>UM_SHOP.selection());assert.equal(selection[0].sourceId,sample.sourceId);assert.equal(selection[0].price,sample.p);
  await page.keyboard.press('Escape');await checkWidth();
  if(!staged){await page.waitForFunction(()=>document.querySelector('#shot').naturalWidth>0);await page.screenshot({path:path.join(root,'.local/1c-product-'+width+'.png')});}
  await page.goto(base+'product.html?id='+sold.id);await page.waitForSelector('#product-add');
  await page.locator('[data-size="'+sold.variants[0].size+'"]').click();assert.equal(await page.locator('#product-add').isDisabled(),true);
  assert.equal(await page.evaluate(()=>UM_SHOP.add(UM_PRODUCTS.find(p=>p.id===new URL(location).searchParams.get('id')),{variantId:UM_PRODUCTS.find(p=>p.id===new URL(location).searchParams.get('id')).variants[0].id})),false);
  const unsized=inStock.find(p=>p.variants.length===1&&!p.variants[0].size);
  if(unsized){await page.goto(base+'product.html?id='+unsized.id);await page.waitForSelector('#product-add');await page.locator('#product-add').click();assert.equal((await page.evaluate(()=>UM_SHOP.selection())).at(-1).sourceId,unsized.sourceId);await page.keyboard.press('Escape');}
  const ranged=products.find(p=>p.variants.length===1 && p.variants[0].size.includes('–'));
  if(ranged){await page.goto(base+'product.html?id='+ranged.id);await page.waitForSelector('#product-add');await page.locator('[data-size="'+ranged.variants[0].size+'"]').click();assert.equal(await page.locator('#product-add').isEnabled(),ranged.st.some(Boolean));await checkWidth();}
  // A previously bookmarked SKU and saved cart resolve to the new model without changing the SKU.
  const grouped=products.find(p=>(p.c==='Кольца'||p.c==='Обручальные') && p.variants.some(v=>v.size && v.stock.some(Boolean) && p.variants.some(other=>other.id!==v.id && other.size===v.size && other.stock.some(Boolean))));
  assert.ok(grouped);
  const first=grouped.variants.find(v=>v.size && v.stock.some(Boolean) && grouped.variants.some(other=>other.id!==v.id && other.size===v.size && other.stock.some(Boolean)));
  const active=grouped.variants.filter(v=>v.size===first.size && v.stock.some(Boolean));assert.ok(active.length>=2);
  await page.evaluate(({model,one,two})=>{
    localStorage.setItem('um-favorites',JSON.stringify(['1c-'+one.id,'1c-'+two.id]));
    localStorage.setItem('um-cart-1c',JSON.stringify([{id:'1c-'+one.id,sourceId:one.id,variantId:one.id,size:one.size,qty:1}]));
  },{model:grouped,one:active[0],two:active[1]});
  await page.goto(base+'product.html?id=1c-'+active[0].id);await page.waitForSelector('#product-add');
  assert.equal(new URL(page.url()).searchParams.get('id'),grouped.id);
  assert.equal(await page.locator('#variant-select').inputValue(),active[0].id);
  assert.equal((await page.evaluate(()=>UM_SHOP.selection()))[0].sourceId,active[0].id);
  assert.deepEqual(await page.evaluate(()=>JSON.parse(localStorage.getItem('um-guest-favorites'))),[grouped.id]);
  await page.goto(base+'product.html?id='+grouped.id);await page.waitForSelector('#product-add');
  await page.locator('[data-size="'+active[1].size+'"]').click();
  assert.equal(await page.locator('#variant-select').inputValue(),'');
  await page.locator('#product-add').click();assert.equal(await page.locator('#size-error').isVisible(),true);
  await page.locator('#variant-select').selectOption(active[1].id);
  assert.ok((await page.locator('#variant-summary').innerText()).includes(active[1].weight));
  await page.locator('#product-add').click();await page.keyboard.press('Escape');
  assert.deepEqual((await page.evaluate(()=>UM_SHOP.selection())).map(x=>x.sourceId),[active[0].id,active[1].id]);
  const missing=grouped.sizeGrid.find(size=>!grouped.variants.some(v=>v.size===size));
  await page.locator('[data-size="'+missing+'"]').click();assert.ok(await page.locator('#product-add').isDisabled());
  await page.locator('[data-size="'+active[1].size+'"]').click();await page.locator('#variant-select').selectOption(active[1].id);await checkWidth();
  if(!staged)await page.screenshot({path:path.join(root,'.local/grouped-product-'+width+'.png')});
  const priced=products.find(p=>p.priceVaries&&p.variants.filter(v=>v.stock.some(Boolean)).length>=2&&new Set(p.variants.map(v=>v.size)).size===p.variants.length);
  assert.ok(priced);await page.goto(base+'product.html?id='+priced.id);await page.waitForSelector('#product-add');assert.ok((await page.locator('#product-price').innerText()).includes('от'));
  for(const v of priced.variants.filter(v=>v.stock.some(Boolean)).slice(0,2)){
    await page.locator('[data-size="'+v.size+'"]').click();
    assert.equal((await page.locator('#p-price').innerText()).replace(/[^0-9]/g,''),String(v.price));
  }
  const pair=priced.variants.filter(v=>v.stock.some(Boolean));
  const wrongSalon=pair[1].stock.findIndex((n,i)=>n>0&&!pair[0].stock[i]);
  if(wrongSalon>=0){
    const query=new URLSearchParams({size:pair[0].size,salon:plan.salons[wrongSalon].addr,q:priced.art});
    await page.goto(base+'catalog.html?'+query);assert.equal(await page.locator('[data-product-id="'+priced.id+'"]').count(),0);
    query.set('salon',plan.salons[pair[0].stock.findIndex(Boolean)].addr);
    await page.goto(base+'catalog.html?'+query);assert.equal(await page.locator('[data-product-id="'+priced.id+'"]').count(),1);
  }
  await page.goto(base+'index.html');await page.waitForSelector('[data-product-grid] .item');
  assert.equal(await page.locator('[data-product-grid] .item').count(),4);await checkWidth();
  rows.push({width,catalogue:products.length,stock:inStock.length,sourcePriceAndCart:true});await page.close();
 }
 assert.deepEqual(errors,[]);console.log(JSON.stringify({staged,rows,errors},null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
