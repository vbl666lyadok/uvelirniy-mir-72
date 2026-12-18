const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
(async()=>{const b=await chromium.launch({channel:'chrome',headless:true});try{
 const p=await b.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));
 const base=process.env.SITE_URL||'http://127.0.0.1:8767/';
 const routes=['delivery','payment','workshop','reviews','salons','promotions','certificates','trade-in','celebration','jewelry-spa','warranty','faq','about','legal','privacy','terms'];const result=[];
 const buyerRoutes=['delivery','payment','certificates','trade-in','workshop','warranty','faq'];
 for(const width of [320,390,768,1440]){
  await p.setViewportSize({width,height:900});
  for(const route of routes){
   const response=await p.goto(base+route+'.html',{waitUntil:'domcontentloaded'});assert.equal(response.status(),200);
   await p.evaluate(()=>document.fonts.ready);
   assert.equal(await p.locator('h1').count(),1);
   assert.equal(await p.locator('.info-nav [aria-current="page"]').getAttribute('href'),route+'.html');
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,route+' '+width);
   const footer=await p.locator('.foot__grid > div').nth(2).locator('a').evaluateAll(links=>links.map(a=>a.getAttribute('href')));
   assert.deepEqual(footer,buyerRoutes.map(r=>r+'.html'));
   assert.equal(await p.evaluate(()=>document.fonts.check('600 24px Manrope')&&document.fonts.check('600 32px "Cormorant Garamond"')&&getComputedStyle(document.body).fontFamily.includes('Manrope')&&getComputedStyle(document.body).fontWeight==='400'),true);
   const bad=await p.locator('a[href^="https://uvelirniymir72.ru"]').count();assert.equal(bad,0,route+' legacy link');
   result.push({route,width});
   if((width===390||width===1440)&&['promotions','certificates','trade-in','about','warranty'].includes(route)){
    const height=await p.evaluate(()=>document.documentElement.scrollHeight);
    for(let y=0;y<height;y+=650){await p.evaluate(y=>scrollTo({top:y,behavior:'instant'}),y);await p.waitForTimeout(40);}
    await p.waitForFunction(()=>[...document.images].filter(i=>i.getClientRects().length).every(i=>i.complete&&i.naturalWidth>0));
    await p.evaluate(()=>scrollTo({top:0,behavior:'instant'}));await p.screenshot({path:`/tmp/info-${route}-${width}.png`,fullPage:true});
   }
  }
 }
 await p.setViewportSize({width:390,height:900});await p.goto(base+'index.html');
 assert.equal(await p.locator('.home-reviews,.home-help,#reviews').count(),0);
 assert.equal(await p.getByText('Давайте найдём ваше',{exact:true}).count(),0);
 await p.locator('.burger').click();
 for(const route of ['promotions','certificates','trade-in','delivery','payment','workshop','warranty','faq','about','salons','reviews'])assert.ok(await p.locator('.mobile-menu a[href="'+route+'.html"]').count()>0,route+' mobile menu');
 await p.locator('.mobile-menu a[href="payment.html"]').click();await p.waitForURL('**/payment.html');
 await p.locator('.info-details').nth(1).locator('summary').click();assert.ok(await p.locator('.info-details').nth(1).getAttribute('open')!==null);
 await p.locator('.info-details').nth(2).locator('summary').click();assert.ok((await p.locator('.info-details').nth(2).innerText()).includes('300 000'));
 for(const route of ['index.html','catalog.html','product.html?id=ring-08']){await p.goto(base+route);assert.equal(await p.locator('a[href^="https://uvelirniymir72.ru"]').count(),0,route+' legacy link');}
 await p.goto(base+'product.html?id=ring-08');assert.equal(await p.locator('.product-purchase a').getAttribute('href'),'delivery.html');
 await p.locator('#product-reserve').click();assert.equal(await p.locator('.site-panel a[href^="https://uvelirniymir72.ru"]').count(),0);
 // Certificate selection is a contact draft. Never fabricate a completed order.
 await p.goto(base+'certificates.html',{waitUntil:'domcontentloaded'});
 await p.locator('[name="certificate-amount"][value="25000"]').check();assert.match(await p.locator('#certificate-total').innerText(),/25\s000/);
 await p.locator('#certificate-form button[type="submit"]').click();assert.ok(await p.locator('#certificate-contact').isVisible());
 let mail=await p.locator('#certificate-email').getAttribute('href');assert.ok(decodeURIComponent(mail).includes('25 000'));
 await p.locator('[name="certificate-amount"][value="custom"]').check();assert.equal(await p.locator('#certificate-contact').isVisible(),false);
 await p.locator('#certificate-custom').fill('4500');assert.ok((await p.locator('#certificate-error').innerText()).includes('5 000'));
 await p.locator('#certificate-custom').fill('12345');await p.locator('#certificate-form button[type="submit"]').click();assert.match(await p.locator('#certificate-summary').innerText(),/12\s345/);
 await p.locator('[data-certificate-photo="2"]').click();assert.ok((await p.locator('#certificate-photo').getAttribute('src')).endsWith('02.jpg'));
 // Trade-in allows decimal commas and caps the credit at 70% of the purchase.
 await p.goto(base+'trade-in.html',{waitUntil:'domcontentloaded'});
 await p.locator('#trade-weight').fill('3,5');assert.match(await p.locator('#trade-credit').innerText(),/35\s000/);assert.match(await p.locator('#trade-pay').innerText(),/15\s000/);
 await p.locator('#trade-weight').fill('10');assert.match(await p.locator('#trade-value').innerText(),/100\s000/);assert.match(await p.locator('#trade-credit').innerText(),/35\s000/);
 await p.locator('#trade-purity').selectOption('6500');await p.locator('#trade-weight').fill('1');assert.match(await p.locator('#trade-value').innerText(),/6\s500/);
 await p.locator('#trade-weight').fill('-1');assert.equal(await p.locator('#trade-results').isVisible(),false);assert.ok(await p.locator('#trade-error').innerText());
 await p.goto(base+'faq.html',{waitUntil:'domcontentloaded'});await p.locator('.info-details').nth(1).locator('summary').click();assert.ok(await p.locator('.info-details').nth(1).getAttribute('open')!==null);
 assert.deepEqual(errors,[]);fs.writeFileSync('/tmp/um-info-validation.json',JSON.stringify({result,errors},null,2));console.log('PASS: 16 customer pages at four widths; local fonts; images; shared navigation; certificate selection/validation/photos; Trade-in comma decimals, 70% cap and errors; FAQ; removed home sections; no old-site redirects; product delivery/reserve links.');
 }finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
