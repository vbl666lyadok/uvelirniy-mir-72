const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
(async()=>{const b=await chromium.launch({channel:'chrome',headless:true});try{
 const p=await b.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));const base=process.env.SITE_URL||'http://127.0.0.1:8767/';
 for(const width of [320,390,1440]){
  await p.setViewportSize({width,height:900});
  for(const route of ['index.html','catalog.html','product.html?id=ring-08']){
   await p.goto(base+route,{waitUntil:'domcontentloaded'});await p.evaluate(()=>document.fonts.ready);
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,route+' '+width);
   assert.equal(await p.locator('.item .marks').count(),0);
   const cards=await p.locator('.item').count();assert.equal(await p.locator('.item .price-pair__old').count(),cards);assert.equal(await p.locator('.item .price-pair__discount').count(),cards);
   assert.ok(await p.evaluate(()=>[...document.images].every(i=>!i.getAttribute('src')?.includes('-cutout/'))));
   if(width===390&&route==='catalog.html')await p.screenshot({path:'/tmp/pricing-mobile-catalog.png'});
   if(width===1440&&route.startsWith('product'))await p.screenshot({path:'/tmp/pricing-desktop-product.png'});
  }
 }
 await p.evaluate(()=>localStorage.clear());await p.reload();
 const variant=await p.evaluate(()=>UM_PRODUCTS.find(p=>p.id==='ring-08').variants.find(v=>v.stock.some(Boolean)));
 await p.locator('[data-size="'+variant.size+'"]').click();
 assert.equal(await p.locator('#p-price').textContent(),'46 872 ₽');
 assert.equal(await p.locator('#product-price del').textContent(),'66 960 ₽');
 assert.equal(await p.locator('#product-price .price-pair__discount').textContent(),'−30%');
 await p.locator('#product-add').click();
 assert.equal(await p.locator('.saved-item .price-pair__current').textContent(),'46 872 ₽');
 assert.equal(await p.locator('.saved-item del').textContent(),'66 960 ₽');
 assert.equal(await p.locator('.cart-total b').textContent(),'46 872 ₽');
 assert.equal((await p.evaluate(()=>UM_SHOP.selection()))[0].price,46872);
 await p.keyboard.press('Escape');await p.reload();await p.locator('[data-open="cart"]').click();assert.equal(await p.locator('.cart-total b').textContent(),'46 872 ₽');await p.keyboard.press('Escape');
 const article=await p.evaluate(()=>UM_PRODUCT_DETAILS['ring-08'].art);
 await p.goto(base+'catalog.html?q='+encodeURIComponent(article)+'&min=46872&max=46872');assert.equal(await p.locator('#grid .item').count(),1);
 await p.goto(base+'catalog.html?q='+encodeURIComponent(article)+'&max=46871');assert.equal(await p.locator('#grid .item').count(),0);
 await p.goto(base+'catalog.html?sort=asc');const amounts=await p.locator('#grid .item').evaluateAll(cards=>cards.map(c=>UM_PRODUCTS.find(p=>p.id===c.dataset.productId).p));assert.deepEqual(amounts,amounts.slice().sort((a,b)=>a-b));
 const discounts=await p.evaluate(()=>[...new Set(UM_PRODUCTS.filter(p=>p.c==='Кольца').map(p=>p.discountPercent))]);assert.ok(discounts.includes(20)&&discounts.includes(30));
 assert.deepEqual(errors,[]);console.log('PASS: old/new prices and discount badges, no abbreviated addresses in cards, 320/390/1440 layouts, originals on white, per-filter rules, PDP/cart price equality, persistence, discounted price filtering and sorting.');
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
