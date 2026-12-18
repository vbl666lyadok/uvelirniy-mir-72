/* Explicit model -> 1C nomenclature records. No grouping by title or photograph. */
(function (root) {
  'use strict';
  function size(value) {
    var text = String(value == null ? '' : value).trim().replace(',', '.');
    if (/^\d+(?:\.\d+)?(?:\/\d+(?:\.\d+)?)+$/.test(text)) return text;
    if (/^\d{1,3}(?:\.\d{1,2})?–\d{1,3}(?:\.\d{1,2})?$/.test(text)) {
      var ends = text.split('–').map(Number);
      if (ends[0] > 0 && ends[0] < ends[1]) return ends.join('–');
    }
    if (!/^\d{1,3}(?:\.\d{1,2})?$/.test(text) || Number(text) <= 0) throw new Error('Некорректный размер: ' + text);
    return String(Number(text));
  }
  function build(products, details, rows) {
    var models = new Map(products.map(function (p) { return [p.id, p]; }));
    var ids = new Set(), grouped = new Map();
    rows.forEach(function (row) {
      if (!row || typeof row.id !== 'string' || !row.id.trim() || ids.has(row.id)) throw new Error('Пустой или повторный ID позиции 1С');
      if (!models.has(row.modelId)) throw new Error('Неизвестная модель: ' + row.modelId);
      if (!Number.isFinite(row.price) || row.price <= 0) throw new Error('Некорректная цена: ' + row.id);
      if (!Array.isArray(row.stock) || row.stock.length !== 4 || row.stock.some(function (q) { return !Number.isInteger(q) || q < 0; })) throw new Error('Некорректные остатки: ' + row.id);
      ids.add(row.id);
      var variant = {id:row.id,sourceId:row.id,modelId:row.modelId,size:row.size == null || row.size === '' ? '' : (row.sizeLabel === true ? String(row.size) : size(row.size)),price:row.price,stock:row.stock.slice(),article:String(row.article || ''),weight:String(row.weight || ''),diameter:String(row.diameter || ''),assay:String(row.assay || ''),tracked:true};
      if (!grouped.has(row.modelId)) grouped.set(row.modelId, []);
      grouped.get(row.modelId).push(variant);
    });
    return products.map(function (p) {
      var variants = grouped.get(p.id);
      if (!variants) {
        // Existing catalogue sizes are not 1C IDs and have no size-specific stock.
        variants = ((details[p.id] || {}).sizes || []).map(function (s) {
          return {id:'catalog:' + p.id + ':' + size(s),sourceId:null,modelId:p.id,size:size(s),price:p.p,stock:null,article:(details[p.id] || {}).art || p.art,weight:'',tracked:false};
        });
      }
      variants.sort(function (a,b) { return Number(a.size)-Number(b.size) || a.price-b.price || a.id.localeCompare(b.id); });
      var available = variants.filter(function (v) { return !v.tracked || v.stock.some(Boolean); });
      var prices = (available.length ? available : variants).map(function (v) { return v.price; });
      var stock = grouped.has(p.id) ? variants.reduce(function (sum,v) { return sum.map(function (n,i) { return n+v.stock[i]; }); },[0,0,0,0]) : p.st.slice();
      var grid = p.sizeGrid || (details[p.id] || {}).sizeGrid || ((p.c==='Кольца'||p.c==='Обручальные') ? Array.from({length:19},function(_,i){return 14+i*0.5;}) : []);
      grid = Array.from(new Set(grid.map(size).concat(variants.map(function(v){return v.size;}).filter(Boolean)))).sort(function(a,b){return Number(a)-Number(b);});
      return Object.assign({},p,{sizeGrid:grid,variants:variants,hasOffers:grouped.has(p.id),st:stock,p:prices.length?Math.min.apply(null,prices):p.p,priceVaries:new Set(prices).size>1});
    });
  }
  function available(v) { return !!v && (!v.tracked || v.stock.some(Boolean)); }
  var api = {build:build,normalizeSize:size,available:available};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (root && root.UM_PRODUCTS) {
    // Validation finishes before replacing the catalogue: a bad snapshot is never half-applied.
    root.UM_PRODUCTS = build(root.UM_PRODUCTS,root.UM_PRODUCT_DETAILS || {},root.UM_1C_OFFERS || []);
    root.UM_VARIANTS = api;
  }
}(typeof window === 'undefined' ? null : window));
