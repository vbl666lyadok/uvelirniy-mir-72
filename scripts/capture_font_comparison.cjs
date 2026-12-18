/* Capture real pages with isolated font styles; storefront files stay intact. */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'/Users/slncr/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs=require('node:fs');const path=require('node:path');const assert=require('node:assert/strict');
const topOnly=process.argv.includes('--top');
const root=path.resolve(__dirname,'..');const out=path.join(root,topOnly?'preview/font-comparison-top-20261105':'preview/font-comparison-20261105');fs.mkdirSync(out,{recursive:true});
const variants=[
 {id:'01-cormorant-manrope',name:'Cormorant Garamond + Manrope',display:'Cormorant Garamond',ui:'Manrope',weight:600},
 {id:'02-lora-golos',name:'Lora + Golos Text',display:'Lora',ui:'Golos Text',weight:500},
 {id:'03-manrope',name:'Manrope',display:'Manrope',ui:'Manrope',weight:600},
 {id:'04-client-gilroy-mirra',name:'Вариант заказчицы: Gilroy + Mirra Auriolic',client:true}
];
const faces=[['Manrope','manrope',200,800],['Cormorant Garamond','cormorantgaramond',300,700],['Lora','lora',400,700],['Golos Text','golostext',400,900]].map(([name,file,min,max])=>`@font-face{font-family:'${name}';src:url('/assets/fonts/proposals/${file}.woff2') format('woff2');font-weight:${min} ${max};font-display:swap}`).join('\n');
function css(v){if(v.client)return fs.readFileSync(path.join(root,'backups/before-readable-type-20261104/typography.css'),'utf8');return fs.readFileSync(path.join(root,'preview/typography.css'),'utf8')+'\n'+faces+`
:root{--font-ui:'${v.ui}',Arial,sans-serif;--font-heading:'${v.ui}',Arial,sans-serif;--font-display:'${v.display}',Georgia,serif;}
body{font-family:var(--font-ui);font-weight:400;}
h1,h2,h3,h4,.cat b,.salon h3,.hero-feature__caption b,.trust h3{font-family:var(--font-ui);font-weight:600;}
.d1,.d2,.d3,.home-hero .d1{font-family:var(--font-display);font-weight:${v.weight};}
.item__name,.btn,.nav>a,.nav__item>a,.mobile-menu a,.kicker,.more,.text-button,.size:not(:disabled),.product-sizing .opt__head h2,.product-fold>summary{font-family:var(--font-ui);font-weight:600;}
.pdp--refresh .pdp__title h1{font-family:var(--font-ui);font-weight:600;}
.price-pair__current,.pdp__price b,.item__price,.buybar__t b,.cart-total b{font-family:var(--font-ui);font-weight:700;}
.price-pair__old{font-weight:400;}
`;}
const devices=[
 {id:'desktop',viewport:{width:1440,height:1000},deviceScaleFactor:1},
 {id:'mobile',viewport:{width:390,height:844},deviceScaleFactor:2,isMobile:true,hasTouch:true}
];
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});const report=[];
 try{
  for(const v of variants){
   for(const device of devices){
    const {id:deviceId,...options}=device;
    const context=await browser.newContext({...options,reducedMotion:'reduce'});
    await context.route('**/typography.css?*',route=>route.fulfill({contentType:'text/css',body:css(v)}));
    const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
    for(const [label,url] of [['home','index.html'],['product','product.html?id=ring-08']]){
     await page.goto('http://127.0.0.1:8767/'+url,{waitUntil:'load'});
     await page.evaluate(()=>document.fonts.ready);
     await page.addStyleTag({content:'html{scroll-behavior:auto!important}*,*::before,*::after{animation:none!important;transition:none!important}'});
     const height=await page.evaluate(()=>document.documentElement.scrollHeight);
     for(let y=0;!topOnly&&y<height;y+=600){await page.evaluate(y=>scrollTo(0,y),y);await page.waitForTimeout(60);}
     await page.waitForFunction(topOnly=>[...document.images].filter(i=>i.getClientRects().length&&(!topOnly||i.getBoundingClientRect().top<innerHeight)).every(i=>i.complete&&i.naturalWidth>0),topOnly);
     await page.evaluate(()=>scrollTo(0,0));await page.waitForTimeout(180);
     const state=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth,body:getComputedStyle(document.body).fontFamily,title:getComputedStyle(document.querySelector('h1')).fontFamily,titleWeight:getComputedStyle(document.querySelector('h1')).fontWeight,fonts:[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family),width:innerWidth,height:document.documentElement.scrollHeight}));
     assert.equal(state.overflow,false,v.id+' '+deviceId);assert.equal(errors.length,0,errors.join('\n'));
     const expected=v.client?'Mirra Auriolic':label==='home'?v.display:v.ui;
     assert.ok(state.title.includes(expected),JSON.stringify(state));
     assert.ok(state.fonts.includes(expected),'Font must actually be loaded: '+expected);
     const file=v.id+'-'+deviceId+'-'+label+'.png';
     await page.screenshot({path:path.join(out,file),fullPage:!topOnly});
     report.push({variant:v.name,device:deviceId,scale:device.deviceScaleFactor,viewport:device.viewport,topOnly,page:label,file,...state});
     console.log(file+' '+state.width+'px, '+state.height+'px high');
    }
    await context.close();
   }
  }
  assert.equal(report.length,16);
  fs.writeFileSync(path.join(out,'capture-report.json'),JSON.stringify(report,null,2));
 }finally{await browser.close();}
})();
