const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'}),page=await browser.newPage();
 const errors=[];page.on('pageerror',e=>errors.push(e.message));const rows=[];const base=process.env.SITE_URL || 'http://127.0.0.1:8767/';
 for(const width of [320,390,768,1440]){
  await page.setViewportSize({width,height:900});
  for(const name of ['index','catalog','product']){
   await page.goto(base+name+'.html',{waitUntil:'load'});await page.evaluate(()=>document.fonts.ready);
   await page.waitForTimeout(100);
   const state=await page.evaluate(()=>({width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth,height:document.documentElement.scrollHeight,headRight:document.querySelector('.head__tools').getBoundingClientRect().right,categories:document.querySelector('[aria-label="Разделы каталога"]')?.getBoundingClientRect().top,buy:document.querySelector('#product-add')?.getBoundingClientRect().top}));
   assert.equal(state.overflow,false,JSON.stringify({name,...state}));assert.ok(state.headRight<=width+1,JSON.stringify(state));
   if(name==='index'&&width===390)assert.ok(state.categories<650);
   const photoState=await page.evaluate(()=>({photos:[...document.querySelectorAll('img')].map(i=>i.getAttribute('src')).filter(src=>src&&src.includes('assets/products')), backgrounds:[...document.querySelectorAll('.item,.gallery__main,.gallery__thumbs button,.home-categories .cat')].map(el=>getComputedStyle(el).backgroundColor)}));
   assert.ok(photoState.photos.every(src=>!src.includes('-cutout/')),JSON.stringify(photoState.photos));assert.ok(photoState.backgrounds.every(bg=>bg==='rgb(255, 255, 255)'),JSON.stringify(photoState.backgrounds));
   const badLinks=await page.locator('a[href="#"]').count();assert.equal(badLinks,0,name+' dummy links');
   if(width===390||width===1440)await page.screenshot({path:`/tmp/final-${name}-${width}.png`});
   if(name==='index'&&(width===390||width===1440)){
    for(let y=600;y<state.height;y+=700){await page.evaluate(y=>scrollTo({top:y,behavior:'instant'}),y);await page.waitForTimeout(70);}
    await page.waitForFunction(()=>Array.from(document.images).filter(i=>i.getClientRects().length).every(i=>i.complete&&i.naturalWidth>0));
    await page.evaluate(()=>scrollTo({top:0,behavior:'instant'}));await page.screenshot({path:`/tmp/final-home-${width}-full.png`,fullPage:true});
   }
   rows.push({page:name,...state});
  }
 }
 await page.setViewportSize({width:390,height:900});await page.goto(base+'index.html');await page.evaluate(()=>localStorage.clear());await page.reload();
 await page.locator('.burger').click();assert.equal(await page.locator('.site-panel').evaluate(e=>e.open),true);
 await page.keyboard.press('Shift+Tab');assert.ok(await page.locator('.site-panel').evaluate(e=>e.contains(document.activeElement)));
 await page.keyboard.press('Escape');assert.equal(await page.locator('.burger').evaluate(e=>e===document.activeElement),true);
 await page.locator('.head__search-mobile input').fill('серьги');await page.locator('.head__search-mobile input').press('Enter');await page.waitForURL('**/catalog.html?*');assert.equal(new URL(page.url()).searchParams.get('q'),'серьги');
 assert.ok(await page.locator('#grid .item').count()>0);
 const chosen=await page.locator('#grid .item').first().getAttribute('data-product-id');
 await page.locator('#grid .item__fav').first().click();await page.locator('#grid .item__shot').first().click();await page.waitForURL('**/product.html?id=*');
 assert.equal(new URL(page.url()).searchParams.get('id'),chosen);assert.equal(await page.locator('.product-favorite').getAttribute('aria-pressed'),'true');
 await page.locator('[data-open="favorites"]').click();assert.equal(await page.locator('.site-panel .saved-item').count(),1);await page.keyboard.press('Escape');
 await page.goto(base+'product.html?id=wedding-11');assert.equal(await page.locator('[data-photo-index]').count(),3);
 await page.locator('[data-photo-index="1"]').click();await page.waitForFunction(()=>document.querySelector('#shot').complete);
 assert.equal(await page.locator('#gallery-count').textContent(),'2 / 3');await page.locator('#gallery-zoom').click();await page.keyboard.press('ArrowRight');assert.equal(await page.locator('#lightbox-count').textContent(),'3 / 3');await page.keyboard.press('Escape');
 // Fall back to the small untouched source if the large original cannot load.
 const paths=await page.evaluate(()=>({src:UM_PRODUCT_DETAILS['wedding-11'].photos[0],original:'assets/products/'+UM_PRODUCTS.find(p=>p.id==='wedding-11').img}));
 await page.route('**/'+paths.src,r=>r.abort());await page.reload();await page.waitForFunction(p=>document.querySelector('#shot').getAttribute('src')===p && document.querySelector('#shot').naturalWidth>0,paths.original);assert.ok(await page.locator('#shot').evaluate(i=>i.naturalWidth>0));
 await page.unrouteAll();
 const preserved=await page.evaluate(()=>({packaging:UM_PRODUCT_DETAILS['wedding-11'].photos[2],diagram:UM_PRODUCT_DETAILS['wedding-11'].photos[1],model:UM_PRODUCT_DETAILS['earrings-14'].photos[2],necklacePackaging:UM_PRODUCT_DETAILS['necklace-08'].photos[1],firstDiagram:productPhotoUrl('wedding-02.jpg'),secondDiagram:productPhotoUrl('wedding-03.jpg')}));
 Object.values(preserved).forEach(src=>assert.ok(src.includes('/products-hires-original/')||src.includes('/products/'),src));
 await page.goto(base+'product.html?id=earrings-04');await page.locator('#product-add').click();assert.equal(await page.locator('#site-panel-title').textContent(),'Корзина');await page.keyboard.press('Escape');await page.reload();await page.locator('[data-open="cart"]').click();assert.equal(await page.locator('.site-panel .saved-item').count(),1);await page.locator('[data-cart-remove]').click();assert.equal(await page.locator('.site-panel .saved-item').count(),0);
 assert.deepEqual(errors,[]);console.log(JSON.stringify({rows,errors,checks:'navigation, search, persistent wishlist/cart, 3 source photographs, zoom keyboard, original fallback passed'},null,2));
 fs.writeFileSync('/tmp/jewelry-final-validation.json',JSON.stringify({rows,errors},null,2));await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
