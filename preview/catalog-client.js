/* Товары с сервера по мере надобности (customer/storefront.py).
   Страница получает только свои товары: карточку с похожими, подборку главной, страницу каталога.
   Корзина, избранное и поиск догружают остальное. Цены и варианты считают прежние variants.js и pricing.js. */
(function (w) {
  'use strict';
  var missing = new Set();
  function list() { return w.UM_PRODUCTS || (w.UM_PRODUCTS = []); }
  function aliases() { return w.UM_MODEL_ALIASES || (w.UM_MODEL_ALIASES = {}); }
  function canonical(id) { var a = aliases(); return Object.prototype.hasOwnProperty.call(a, id) ? a[id] : id; }
  function get(id) { id = canonical(id); return list().find(function (p) { return p.id === id; }); }
  function prepare(products, offers) {
    var built = w.UM_VARIANTS ? w.UM_VARIANTS.build(products, w.UM_PRODUCT_DETAILS || {}, offers) : products;
    return w.UM_PRICING ? w.UM_PRICING.apply(built, (w.UM_SITE && w.UM_SITE.discounts) || []) : built;
  }
  // Новые товары добавляются в тот же массив UM_PRODUCTS: его уже держат common.js и страницы.
  function add(data) {
    Object.assign(aliases(), data.aliases || {});
    (data.missing || []).forEach(function (id) { missing.add(id); });
    var all = list(), ready = prepare(data.products || [], data.offers || []);
    ready.forEach(function (p) {
      var i = all.findIndex(function (x) { return x.id === p.id; });
      if (i >= 0) all[i] = p; else all.push(p);
    });
    return ready;
  }
  function json(url) {
    return fetch(url, { credentials: 'same-origin' }).then(function (response) {
      if (!response.ok) throw new Error('Каталог временно недоступен. Обновите страницу.');
      return response.json();
    });
  }
  function ensure(ids) {
    var need = Array.from(new Set((ids || []).filter(Boolean))).filter(function (id) { return !get(id) && !missing.has(id); });
    if (!need.length) return Promise.resolve();
    var parts = [];
    for (var i = 0; i < need.length; i += 100) parts.push(need.slice(i, i + 100));
    return Promise.all(parts.map(function (part) { return json('/api/catalog/products?ids=' + encodeURIComponent(part.join(','))).then(add); })).then(function () {});
  }
  // Страница каталога: фильтры, счётчики и порядок считает сервер.
  function page(params) {
    return json('/api/catalog/list?' + params).then(function (result) {
      add(result);
      result.products = result.ids.map(get).filter(Boolean);
      return result;
    });
  }
  function productUrl(item) {
    var p = item && typeof item === 'object' ? item : get(item);
    if (p && p.u) return p.u;
    return '/product.html?id=' + encodeURIComponent(p ? p.id : item);
  }
  function categoryUrl(name) { return (w.UM_CATEGORY_URLS || {})[name] || '/catalog/?c=' + encodeURIComponent(name); }
  function categoryOf(path) {
    var urls = w.UM_CATEGORY_URLS || {};
    return Object.keys(urls).find(function (name) { return urls[name] === path; }) || null;
  }
  w.UM_CATALOG = {
    get: get, canonical: canonical, ensure: ensure, add: add, page: page,
    isMissing: function (id) { return missing.has(id) || missing.has(canonical(id)); },
    suggest: function (q) { return json('/api/catalog/suggest?q=' + encodeURIComponent(q)); },
    productUrl: productUrl, categoryUrl: categoryUrl, categoryOf: categoryOf
  };
}(window));
