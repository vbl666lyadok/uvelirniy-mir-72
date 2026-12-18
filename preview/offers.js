if (!window.UM_CATALOG_SOURCE) {
/* Demonstration inventory for the local mockup, never a live 1C snapshot.
   The validated 1C import replaces this whole file (integration/README.md). */
window.UM_VARIANTS_DEMO = true;
window.UM_1C_OFFERS = [];
window.UM_RING_SIZE_GRID = Array.from({length:19},function(_,i){return String(14+i*0.5);});
(window.UM_PRODUCTS || []).filter(function(p){return p.c==='Кольца'||p.c==='Обручальные';}).forEach(function(p,index){
  // Different models have different available sizes, with five available per model.
  var first=4+(index%3), available=[first,first+1,first+2,first+4,first+6];
  window.UM_RING_SIZE_GRID.forEach(function(size,i){
    var stock=[0,0,0,0];
    if(available.includes(i)){stock[(index+i)%4]=1; if(i===first+2)stock[(index+i+1)%4]=1;}
    window.UM_1C_OFFERS.push({id:'demo:'+p.id+':'+size,modelId:p.id,size:size,price:p.p,stock:stock,article:((window.UM_PRODUCT_DETAILS||{})[p.id]||{}).art||p.art});
  });
});

}
