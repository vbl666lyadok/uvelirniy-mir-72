/* Product details use one real item, its own photographs and verified options. */
(async function () {
  'use strict';
  var content = document.getElementById('product-content');
  if (!content) return;
  var ui = window.UM_UI;
  var products = window.UM_PRODUCTS || [];
  // Сервер открывает карточку по адресу /catalog/<раздел>/<название>-<код>/ и передаёт её ID (UM_PAGE.product).
  var page = window.UM_PAGE || {};
  var requestedId = page.kind === 'product' ? page.product : new URLSearchParams(window.location.search).get('id') || (products[0] || {}).id;
  var aliases = window.UM_MODEL_ALIASES || {};
  var canonicalId = Object.prototype.hasOwnProperty.call(aliases, requestedId) ? aliases[requestedId] : requestedId;
  var requestedVariant = new URLSearchParams(location.search).get('variant') || page.variant || (requestedId && canonicalId !== requestedId && requestedId.startsWith('1c-') ? requestedId.slice(3) : null);
  var product = products.find(function (p) { return p.id === canonicalId; });
  if (!product || !ui) {
    content.innerHTML = '<div class="product-missing"><h1 class="d2">Украшение не найдено</h1><p>Вернитесь в каталог, чтобы выбрать другое изделие.</p><a class="btn btn--ink" href="/catalog/">Перейти в каталог</a></div>';
    content.setAttribute('aria-busy', 'false');
    document.title = 'Украшение не найдено — Ювелирный мир';
    return;
  }

  if (product.u && location.pathname !== product.u) {
    history.replaceState(null, '', product.u + (requestedVariant ? '?variant=' + encodeURIComponent(requestedVariant) : '') + location.hash);
  } else if (!product.u && canonicalId !== requestedId) {
    var canonicalURL = new URL(location.href); canonicalURL.searchParams.set('id',canonicalId);
    if (requestedVariant) canonicalURL.searchParams.set('variant',requestedVariant);
    history.replaceState(null,'',canonicalURL.pathname+canonicalURL.search+canonicalURL.hash);
  }
  var esc = ui.esc;
  var details = (window.UM_PRODUCT_DETAILS || {})[product.id] || {};
  var detailFile = (window.UM_DETAIL_FILES || {})[product.detailBucket];
  if (detailFile) {
    try {
      var response = await fetch(/^\//.test(detailFile) ? detailFile : '/' + detailFile);
      if (!response.ok) throw new Error('details unavailable');
      details = (await response.json())[product.detailSource || product.id] || {};
      window.UM_PRODUCT_DETAILS[product.id] = details;
    } catch (error) {
      // The catalog index still carries the photo, article, variants and stock.
      details = { photos: [product.img] };
    }
  }
  var isRing = /кольц|обручальн/i.test(product.c);
  var sizeLabel = isRing ? 'Размер кольца' : product.c === 'Цепи' ? 'Длина, см' : 'Размер';
  var variants = product.variants || [];
  var sizes = product.sizeGrid || Array.from(new Set(variants.map(function (v) { return v.size; })));
  var chosenVariant = variants.length === 1 && !variants[0].size ? variants[0] : null;
  var unsizedChoice = !sizes.length && variants.length > 1;
  var chosenSize = '';
  var sizePicked = false;
  var hasUnsized = variants.some(function(v) { return !v.size; });
  // Fineness and chain thickness are chosen like the length (owner decisions of 01.12.2026).
  function mm(value) { return Number(String(value).replace(',', '.')); }
  var options = [
    {key: 'assay', title: 'Проба', ask: 'Выберите пробу', spec: /^Проба/, label: function (v) { return 'Проба ' + v; }, short: function (v) { return v + ' проба'; }},
    {key: 'diameter', title: 'Диаметр, мм', ask: 'Выберите диаметр', spec: /^Диаметр/, label: function (v) { return 'Диаметр ' + v + ' мм'; }, short: function (v) { return v + ' мм'; }}
  ].map(function (o) {
    o.values = Array.from(new Set(variants.map(function (v) { return v[o.key] || ''; }).filter(Boolean))).sort(function (a, b) { return mm(a) - mm(b); });
    return o;
  }).filter(function (o) { return o.values.length > 1; });
  var chosen = {};
  function matches(v, except) { return options.every(function (o) { return o.key === except || !chosen[o.key] || v[o.key] === chosen[o.key]; }); }
  function pool() { return variants.filter(function (v) { return matches(v); }); }
  function pickedText(v) { return options.filter(function (o) { return v ? v[o.key] : chosen[o.key]; }).map(function (o) { return o.label(v ? v[o.key] : chosen[o.key]); }); }
  function pendingOption() { return options.find(function (o) { return !chosen[o.key]; }); }
  var photos = (details.photos || []).map(function (photo) {
    return typeof photo === 'string' ? { src: photo, alt: product.n } : photo;
  }).filter(function (photo) { return photo && photo.src; });
  if (!photos.length) photos = [{ src: window.productPhotoUrl(product.img), alt: product.n }];
  // Пути фото — от корня сайта: карточка открывается по вложенному адресу.
  // Галерея — копия 1200 px, миниатюры — 400 px, увеличение — оригинал (customer/images.py).
  photos.forEach(function (photo) {
    photo.src = window.productPhotoUrl(photo.src, 0);
    photo.view = window.productPhotoUrl(photo.src, 1200);
    photo.thumb = window.productPhotoUrl(photo.src, 400);
  });
  // Правки из админки: порядок и главное фото, дополнительные фото, описание, метки, ручные связи.
  var info = ((window.UM_SITE || {}).products || {})[product.id] || {};
  if ((info.photos && info.photos.length) || (info.extraPhotos && info.extraPhotos.length)) {
    var ordered = (info.photos || []).concat((info.extraPhotos || []).filter(function (x) { return (info.photos || []).indexOf(x) < 0; }));
    photos = ordered.map(function (src) { return { src: src, alt: product.n }; });
  }
  var labelNames = window.UM_SITE_LABEL_NAMES || {};
  var labels = (((window.UM_SITE || {}).labels || {})[product.id] || []).filter(function (l) { return labelNames[l]; });
  var currentPhoto = 0;
  var productArt = details.art || product.art;
  var multipleArticles = new Set(variants.map(function(v) { return v.article; })).size > 1;
  var categoryUrl = ui.categoryUrl(product.c);
  var arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>';
  function inStock(p) { return (p.st || []).some(Boolean); }
  // Комплект — изделия другой категории с тем же артикулом серии; похожие — та же категория,
  // близкие металл, вставка, плетение и цена. Ручные связи добавятся из Битрикса.
  function recommendations() {
    var pool = products.filter(function (p) { return p.id !== product.id; });
    var byModel = new Map(products.map(function (p) { return [p.id, p]; }));
    var manual = info.links || {};
    function picked(list) { return (list || []).map(function (id) { return byModel.get(id); }).filter(Boolean); }
    var set = picked(manual.set);
    if (!set.length) set = product.art ? pool.filter(function (p) { return p.art === product.art && p.c !== product.c && inStock(p); }).slice(0, 4) : [];
    var taken = new Set(set.map(function (p) { return p.id; }));
    var base = product.p || 1;
    function score(p) {
      var value = (p.m === product.m ? 3 : 0) + (p.s && p.s === product.s ? 3 : 0) + (product.w && p.w === product.w ? 4 : 0);
      return value + 3 * Math.min(p.p, base) / Math.max(p.p, base, 1);
    }
    var chosenSimilar = picked(manual.similar);
    chosenSimilar.forEach(function (p) { taken.add(p.id); });
    var similar = chosenSimilar.concat(pool.filter(function (p) { return p.c === product.c && !taken.has(p.id) && inStock(p); })
      .map(function (p) { return { p: p, s: score(p) }; })
      .sort(function (a, b) { return b.s - a.s; }).map(function (x) { return x.p; })).slice(0, 8);
    var html = '';
    if (set.length) html += '<section class="sec product-recommendations product-set"><div class="sec__head"><div><p class="kicker">Комплект</p><h2 class="d2">Из той же серии</h2></div></div><div class="plate plate--4">' + set.map(ui.itemHtml).join('') + '</div></section>';
    if (similar.length) html += '<section class="sec product-recommendations"><div class="sec__head"><div><p class="kicker">Продолжить выбор</p><h2 class="d2">Похожие украшения</h2></div><a class="more" href="' + categoryUrl + '">Все ' + esc(product.c.toLowerCase()) + ' ' + arrow + '</a></div><div class="plate plate--4">' + similar.map(ui.itemHtml).join('') + '</div></section>';
    return html;
  }
  var title = product.n.replace(/\s*\([А-ЯA-Z]?\d[А-Яа-яA-Za-z\d.,/ -]*\)\s*$/, '');
  var price = (product.priceVaries ? 'от ' : '') + ui.rub(product.p);
  var specs = [['Категория', product.c], ['Металл', product.m], ['Вставка', product.s]];
  (details.specs || []).forEach(function (spec) {
    if (!Array.isArray(spec) || spec.length < 2) return;
    if (product.hasOffers && (spec[0] === 'Размер' || (variants.length > 1 && spec[0] === 'Вес в граммах') || options.some(function (o) { return o.spec.test(spec[0]); }))) return;
    var labels = { 'Вставка (Полный)': 'Характеристики вставки', 'Вес в граммах': 'Вес, г', 'Проба металла': 'Проба' };
    spec = [labels[spec[0]] || spec[0], spec[1]];
    var existing = specs.findIndex(function (s) { return s[0].toLowerCase() === String(spec[0]).toLowerCase(); });
    if (existing >= 0) specs[existing] = spec; else specs.push(spec);
  });
  document.title = title + ' — Ювелирный мир';
  document.querySelector('meta[name="description"]').content = title + '. Фотографии, характеристики и подбор в салонах Ювелирного мира в Тюмени.';
  document.getElementById('product-crumbs').innerHTML = '<a href="/">Главная</a><span aria-hidden="true">/</span><a href="/catalog/">Каталог</a><span aria-hidden="true">/</span><a href="' + categoryUrl + '">' + esc(product.c) + '</a><span aria-hidden="true">/</span><span aria-current="page">' + esc(multipleArticles ? title : productArt) + '</span>';

  content.innerHTML = '<div class="pdp pdp--refresh" data-id="' + esc(product.id) + '">' +
    '<div class="gallery gallery--product">' +
      '<div class="gallery__main"><img id="shot" src="' + esc(photos[0].view) + '" alt="' + esc(photos[0].alt || title) + '" width="600" height="600" fetchpriority="high">' +
      '<span class="gallery__note num" id="gallery-count">1 / ' + photos.length + '</span><button class="product-favorite" type="button" data-favorite="' + esc(product.id) + '" aria-pressed="false" aria-label="Сохранить украшение в избранное"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-heart"/></svg></button>' +
      '<button class="gallery__zoom" type="button" id="gallery-zoom" aria-label="Увеличить фотографию" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-search"/></svg></button></div>' +
      (photos.length > 1 ? '<div class="gallery__thumbs" role="group" aria-label="Фотографии этого украшения">' + photos.map(function (photo, i) { return '<button type="button" data-photo-index="' + i + '" aria-label="Фотография ' + (i + 1) + ' из ' + photos.length + '" aria-current="' + (i === 0) + '"><img src="' + esc(photo.thumb) + '" alt="" width="80" height="80" loading="lazy"></button>'; }).join('') + '</div>' : '') +
    '</div>' +
    '<div class="pdp__info">' +
      '<div class="pdp__title"><p class="kicker">' + esc(product.c) + '</p>' + (labels.length ? '<p class="product-labels">' + labels.map(function (l) { return '<span class="label label--' + l + '">' + esc(labelNames[l]) + '</span>'; }).join('') + '</p>' : '') + '<h1 class="d2">' + esc(title) + '</h1><p id="product-article" class="pdp__art num">Арт. ' + esc(productArt) + '</p><p class="pdp__material">' + esc(product.m) + ' · ' + esc(product.s) + '</p></div>' +
      '<div class="pdp__price" id="product-price">' + ui.priceHtml(product,{currentId:'p-price'}) + '</div>' +
      ((isRing || sizes.length || unsizedChoice) ? '<div class="opt product-sizing" id="product-sizing">' +
      options.map(function (o) { return '<div class="opt__head"><h2>' + esc(o.title) + '</h2></div><div class="sizes product-diameters" id="p-' + o.key + '" role="group" aria-label="' + esc(o.title) + '">' + o.values.map(function (d) { var inStock = variants.some(function (v) { return v[o.key] === d && window.UM_VARIANTS.available(v); }); return '<button class="size' + (inStock ? '' : ' size--unavailable') + '" type="button" data-option="' + o.key + '" data-value="' + esc(d) + '" aria-label="' + esc(o.label(d)) + (inStock ? '' : ', нет в наличии') + '" aria-pressed="false">' + esc(d) + '</button>'; }).join('') + '</div>'; }).join('') +
      '<div class="opt__head"><h2>' + (unsizedChoice ? 'Выберите изделие' : sizeLabel) + '</h2>' + (isRing ? '<button class="text-button" type="button" id="size-help">Как определить размер</button>' : '') + '</div>' +
      (sizes.length ? '<div class="sizes" id="p-sizes" role="group" aria-label="' + sizeLabel + '">' + (hasUnsized ? sizes.concat('') : sizes).map(function (size) { var inStock = variants.some(function(v) { return v.size === size && window.UM_VARIANTS.available(v); }); return '<button class="size' + (inStock ? '' : ' size--unavailable') + '" type="button" data-size="' + esc(size) + '" aria-label="Размер ' + esc(size ? size.replace(/\./g, ',') : 'Не указан') + (inStock ? '' : ', нет в наличии') + '" aria-pressed="false">' + esc(size ? size.replace(/\./g, ',') : 'Не указан') + '</button>'; }).join('') + '</div><p class="size-legend"><span><i></i>В наличии</span><span class="size-legend__missing">Перечёркнутые — нет в наличии</span></p><div id="variant-choice" hidden></div><p class="product-hint variant-summary" id="variant-summary" aria-live="polite">Выберите размер, чтобы увидеть цену и наличие.</p>' : unsizedChoice ? '<div id="variant-choice"></div>' : '<p class="product-hint">' + (product.hasOffers && variants.length === 1 && !variants[0].size ? 'Безразмерное изделие.' : 'Подходящий размер и возможность примерки уточним в салоне.') + '</p>') + '<p class="product-size-error" id="size-error" role="status" hidden>Выберите размер и вариант перед добавлением в корзину.</p></div>' : '') +
      '<div class="product-purchase" id="purchase"><div class="pdp__buy"><button class="btn btn--ink" id="product-add" type="button">' + (sizes.length ? 'Выберите размер' : 'В корзину') + '</button><button class="btn btn--line" id="product-oneclick" type="button">Купить в 1 клик</button></div><p class="product-hint">Самовывоз из салона или доставка. <a href="/delivery.html">Условия получения</a> · <button class="text-button" id="product-reserve" type="button">Примерить в салоне</button></p><p class="product-hint product-hint--links"><button class="text-button" type="button" data-lead="preorder" data-lead-product>Нет нужного размера?</button> · <button class="text-button" type="button" data-lead="cheaper" data-lead-product>Нашли дешевле?</button> · <button class="text-button" type="button" data-hint-product>Намекнуть о подарке</button></p></div>' +
      '<details class="product-fold product-availability"><summary><span id="availability-title">Наличие по салонам</span>' + '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-chev"/></svg></summary><div class="avail"><ul>' + ui.salons.map(function (salon, i) { var qty = product.st[i] || 0; return '<li' + (qty ? '' : ' data-empty') + '><span class="addr">' + esc(salon.addr) + '</span><span class="qty"><i aria-hidden="true"></i>' + (qty ? qty + ' шт.' : 'нет') + '</span></li>'; }).join('') + '</ul></div></details>' +
      '<details class="product-fold" open><summary><span>Об украшении</span><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-chev"/></svg></summary>' + (info.description ? '<div class="product-description">' + info.description + '</div>' : '') + '<dl class="specs">' + specs.map(function (spec) { return '<div><dt>' + esc(spec[0]) + '</dt><dd>' + esc(spec[1]) + '</dd></div>'; }).join('') + '</dl>' + '</details>' +
      '<p class="product-consult">Нужна помощь с выбором? <a href="/salons.html">Подберём украшение на примерке</a>.</p>' +
    '</div></div>' +
    recommendations();
  content.setAttribute('aria-busy', 'false');
  document.dispatchEvent(new CustomEvent('um:products-rendered'));

  var mainImage = document.getElementById('shot');
  var zoomButton = document.getElementById('gallery-zoom');
  var lightbox = document.getElementById('product-lightbox');
  var lightboxImage = document.getElementById('lightbox-image');
  var sizeGuide = document.getElementById('size-guide');
  var buyButton = document.getElementById('product-add');
  var bar = document.getElementById('buybar');
  var barButton = document.getElementById('bb-buy');
  var barDescription = document.getElementById('bb-description');
  var sizeError = document.getElementById('size-error');
  document.getElementById('bb-price').textContent = price;

  function syncSize() {
    if (details.variantInserts) {
      var specsList = document.querySelector('.pdp__info .specs');
      var insertRow = specsList.querySelector('[data-variant-insert]');
      if (insertRow) insertRow.remove();
      var insert = chosenVariant && details.variantInserts[chosenVariant.id];
      if (insert) specsList.insertAdjacentHTML('beforeend', '<div data-variant-insert><dt>Характеристики вставки</dt><dd>' + esc(insert) + '</dd></div>');
    }
    var article = chosenVariant ? chosenVariant.article : (multipleArticles ? '' : productArt);
    var articleLine = document.getElementById('product-article');
    articleLine.hidden = !article;
    articleLine.textContent = article ? 'Арт. ' + article : '';
    if (chosenVariant && details.variantPhotos) {
      var src = details.variantPhotos[chosenVariant.id];
      var index = photos.findIndex(function(photo) { return photo.src === window.productPhotoUrl(src, 0); });
      if (index >= 0 && index !== currentPhoto) selectPhoto(index);
    }
    window.UM_PRODUCT_SELECTION={modelId:product.id,sourceId:chosenVariant?chosenVariant.sourceId:'',size:chosenSize};
    document.dispatchEvent(new CustomEvent('um:product-selection'));
    var missing = chosenSize && !pool().some(function(v){return v.size===chosenSize;});
    var sizeVariants = sizePicked ? pool().filter(function(v){return v.size === chosenSize;}) : pool();
    var stocked = sizeVariants.filter(window.UM_VARIANTS.available);
    var available = !missing && (chosenVariant ? window.UM_VARIANTS.available(chosenVariant) : (sizeVariants.length ? stocked.length > 0 : product.st.some(Boolean)));
    var priced = stocked.length ? stocked : sizeVariants;
    var lowest = priced.reduce(function(a,b){return !a || b.price < a.price ? b : a;},null);
    var shown = chosenVariant || (chosenSize && lowest ? Object.assign({},lowest,{p:lowest.price,priceVaries:new Set(priced.map(function(v){return v.price;})).size>1}) : product);
    var text = !available ? 'Нет в наличии' : (unsizedChoice && !chosenVariant ? 'Выберите изделие' : !chosenVariant && pendingOption() ? pendingOption().ask : sizes.length && !chosenVariant ? (sizePicked ? 'Выберите вариант' : 'Выберите размер') : 'В корзину');
    buyButton.textContent = text;
    barButton.textContent = text;
    buyButton.disabled = barButton.disabled = !available;
    var shownPrice = missing ? '—' : ((shown.priceVaries ? 'от ' : '') + ui.rub(shown.p == null ? shown.price : shown.p));
    document.getElementById('product-price').innerHTML = ui.priceHtml(shown,{currentId:'p-price',unavailable:missing,from:!chosenVariant && shown.priceVaries});
    document.getElementById('bb-price').textContent = shownPrice;
    var picked = pickedText().concat(chosenSize ? ['Размер ' + chosenSize.replace(/\./g, ',')] : []);
    barDescription.textContent = picked.length ? picked.join(' · ') : (sizes.length ? 'Выберите размер' : (isRing ? 'Размер уточним в салоне' : product.c));
    var summary = document.getElementById('variant-summary');
    if (summary) summary.textContent = chosenVariant ?
      pickedText(chosenVariant).map(function (text) { return text + ' · '; }).join('') + (chosenSize ? 'Размер ' + chosenSize.replace(/\./g, ',') : 'Размер не указан') + (chosenVariant.weight ? ' · Вес ' + chosenVariant.weight + ' г' : '') +
      (chosenVariant.article ? ' · Арт. ' + chosenVariant.article : '') +
      (chosenVariant.tracked ? (available ? ' · В наличии' : ' · Нет в наличии — уточните возможность заказа в салоне.') : ' · Наличие размера подтвердит салон.') :
      (missing ? 'Размер ' + chosenSize.replace(/\./g, ',') + ' сейчас отсутствует. Уточните возможность заказа в салоне.' : (chosenSize ? 'В этом размере несколько изделий. Выберите нужный вес и цену.' : 'Выберите размер, чтобы увидеть цену и наличие.'));
    var st = missing ? [0,0,0,0] : (chosenVariant && chosenVariant.tracked ? chosenVariant.stock : (sizePicked ? sizeVariants.reduce(function(sum,v){return sum.map(function(n,i){return n+(v.stock ? v.stock[i] : 0);});},[0,0,0,0]) : product.st));
    document.getElementById('availability-title').textContent = chosenSize ? 'Наличие: размер ' + chosenSize.replace(/\./g, ',') : 'Наличие по салонам';
    document.querySelector('.product-availability .avail ul').innerHTML = ui.salons.map(function(salon,i) {
      var qty = st[i] || 0;
      return '<li' + (qty ? '' : ' data-empty') + '><span class="addr">' + esc(salon.addr) + '</span><span class="qty"><i aria-hidden="true"></i>' + (qty ? qty + ' шт.' : 'нет') + '</span></li>';
    }).join('');
  }
  function selectSize(value) {
    chosenSize = value;
    sizePicked = true;
    var choices = pool().filter(function(v) { return v.size === value; });
    function grams(v) {
      var weight = Number(String(v.weight).replace(',', '.'));
      return weight > 0 ? weight : Infinity;
    }
    choices.sort(function(a, b) {
      return Number(window.UM_VARIANTS.available(b)) - Number(window.UM_VARIANTS.available(a))
        || grams(a) - grams(b) || a.price - b.price || a.id.localeCompare(b.id);
    });
    chosenVariant = choices.length === 1 ? choices[0] : null;
    document.querySelectorAll('[data-size]').forEach(function(b) { b.setAttribute('aria-pressed',String(b.dataset.size === value)); });
    var box = document.getElementById('variant-choice');
    box.hidden = choices.length < 2;
    box.innerHTML = choices.length < 2 ? '' : '<label for="variant-select">Вес изделия</label><select id="variant-select"><option value="">Выберите вес и цену</option>' + choices.map(function(v, index) {
      return '<option value="' + esc(v.id) + '">' + esc(options.filter(function (o) { return !chosen[o.key] && v[o.key]; }).map(function (o) { return o.short(v[o.key]) + ' · '; }).join('') + (v.weight ? v.weight.replace('.', ',') + ' г' : 'Вес не указан') + ' · ' + ui.rub(v.price) + ' · № ' + (index + 1) + (window.UM_VARIANTS.available(v) ? '' : ' · Нет в наличии')) + '</option>';
    }).join('') + '</select>';
    if (choices.length > 1) document.getElementById('variant-select').addEventListener('change',function(e) {
      chosenVariant = choices.find(function(v) { return v.id === e.target.value; }) || null;
      if (chosenVariant) markFrom(chosenVariant);
      if (sizeError) sizeError.hidden = true;
      syncSize();
    });
    if (chosenVariant) markFrom(chosenVariant);
    if (sizeError) sizeError.hidden = true;
    syncSize();
  }
  function refreshOptions() {
    document.querySelectorAll('[data-option]').forEach(function(b) {
      var key = b.dataset.option;
      b.setAttribute('aria-pressed', String(chosen[key] === b.dataset.value));
      var inStock = variants.some(function(v) { return v[key] === b.dataset.value && matches(v, key) && window.UM_VARIANTS.available(v); });
      b.classList.toggle('size--unavailable', !inStock);
    });
    // Lengths missing in the chosen fineness or thickness are crossed out like sold-out sizes.
    document.querySelectorAll('[data-size]').forEach(function(b) {
      var inStock = pool().some(function(v) { return v.size === b.dataset.size && window.UM_VARIANTS.available(v); });
      b.classList.toggle('size--unavailable', !inStock);
    });
  }
  function markFrom(variant) {
    options.forEach(function(o) { if (!chosen[o.key] && variant[o.key]) chosen[o.key] = variant[o.key]; });
    refreshOptions();
  }
  function selectOption(key, value) {
    chosen[key] = value;
    refreshOptions();
    if (sizePicked) selectSize(chosenSize); else { chosenVariant = null; syncSize(); }
  }
  if (unsizedChoice) selectSize(''); else syncSize();
  var linkedVariant = variants.find(function(v){return v.id === requestedVariant;});
  if (linkedVariant && (sizes.length || unsizedChoice)) {
    markFrom(linkedVariant);
    selectSize(linkedVariant.size); chosenVariant = linkedVariant;
    var linkedSelect = document.getElementById('variant-select'); if (linkedSelect) linkedSelect.value = linkedVariant.id;
    syncSize();
  }

  function selectPhoto(index) {
    currentPhoto = (index + photos.length) % photos.length;
    var photo = photos[currentPhoto];
    zoomButton.hidden = true;
    mainImage.src = photo.view;
    mainImage.alt = photo.alt || title;
    document.getElementById('gallery-count').textContent = (currentPhoto + 1) + ' / ' + photos.length;
    document.querySelectorAll('[data-photo-index]').forEach(function (button) { button.setAttribute('aria-current', String(Number(button.dataset.photoIndex) === currentPhoto)); });
    if (lightbox.open) syncLightbox();
  }
  function syncLightbox() {
    lightboxImage.src = photos[currentPhoto].src;
    lightboxImage.alt = photos[currentPhoto].alt || title;
    document.getElementById('lightbox-count').textContent = (currentPhoto + 1) + ' / ' + photos.length;
    document.getElementById('lightbox-prev').hidden = photos.length < 2;
    document.getElementById('lightbox-next').hidden = photos.length < 2;
  }
  function assessZoom() { zoomButton.hidden = mainImage.naturalWidth < 600 && mainImage.naturalHeight < 600; }
  mainImage.addEventListener('load', assessZoom);
  if (mainImage.complete) assessZoom();
  document.querySelectorAll('[data-photo-index]').forEach(function (button) { button.addEventListener('click', function () { selectPhoto(Number(button.dataset.photoIndex)); }); });
  zoomButton.addEventListener('click', function () { syncLightbox(); lightbox.showModal(); });
  document.getElementById('lightbox-prev').addEventListener('click', function () { selectPhoto(currentPhoto - 1); });
  document.getElementById('lightbox-next').addEventListener('click', function () { selectPhoto(currentPhoto + 1); });
  lightbox.addEventListener('keydown', function (event) {
    if (event.key === 'ArrowLeft') { event.preventDefault(); selectPhoto(currentPhoto - 1); }
    if (event.key === 'ArrowRight') { event.preventDefault(); selectPhoto(currentPhoto + 1); }
  });
  document.querySelectorAll('[data-close-dialog]').forEach(function (button) { button.addEventListener('click', function () { button.closest('dialog').close(); }); });
  [sizeGuide, lightbox].forEach(function (dialog) {
    dialog.addEventListener('click', function (event) { if (event.target === dialog) { var r = dialog.getBoundingClientRect(); if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) dialog.close(); } });
  });
  var helpButton = document.getElementById('size-help');
  if (helpButton) helpButton.addEventListener('click', function () { sizeGuide.showModal(); });
  document.querySelectorAll('[data-size]').forEach(function (button) {
    button.addEventListener('click', function () {
      selectSize(button.dataset.size);
    });
  });
  document.querySelectorAll('[data-option]').forEach(function (button) {
    button.addEventListener('click', function () {
      selectOption(button.dataset.option, button.dataset.value);
    });
  });
  function choiceReady() {
    if ((sizes.length || unsizedChoice) && !chosenVariant) {
      sizeError.hidden = false;
      document.getElementById('product-sizing').scrollIntoView({ block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
      (document.getElementById('variant-select') || document.querySelector('[data-size]')).focus({ preventScroll: true });
      return false;
    }
    return !(chosenVariant && !window.UM_VARIANTS.available(chosenVariant));
  }
  function addToCart() {
    if (choiceReady() && window.UM_SHOP) window.UM_SHOP.add(product, { variantId: chosenVariant ? chosenVariant.id : null });
  }
  var oneClickDialog = null;
  function oneClickSummary() {
    var v = chosenVariant;
    return pickedText(v).concat(v && v.size ? ['Размер ' + v.size.replace(/\./g, ',')] : []).concat(v && v.weight ? ['Вес ' + v.weight + ' г'] : []).join(' · ');
  }
  function openOneClick() {
    if (!choiceReady()) return;
    var user = (window.UM_ACCOUNT && window.UM_ACCOUNT.state.user) || {};
    var v = chosenVariant, priceValue = v ? v.price : product.p;
    if (!oneClickDialog) {
      oneClickDialog = document.createElement('dialog');
      oneClickDialog.className = 'product-dialog oneclick';
      oneClickDialog.id = 'oneclick';
      oneClickDialog.setAttribute('aria-labelledby', 'oneclick-title');
      document.getElementById('main').appendChild(oneClickDialog);
      oneClickDialog.addEventListener('click', function (event) {
        if (event.target.closest('[data-close-dialog]')) { oneClickDialog.close(); return; }
        if (event.target === oneClickDialog) { var r = oneClickDialog.getBoundingClientRect(); if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) oneClickDialog.close(); }
      });
    }
    oneClickDialog.innerHTML = '<div class="product-dialog__head"><h2 id="oneclick-title" class="d3">Купить в 1 клик</h2><button class="product-close" type="button" data-close-dialog aria-label="Закрыть"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-close"/></svg></button></div>' +
      '<div class="consult-product"><img src="' + esc(window.productPhotoUrl(product.img)) + '" alt="" width="96" height="96"><div><h3>' + esc(product.n) + '</h3><p>' + esc(oneClickSummary() || product.m) + '</p><p class="num"><b>' + esc(ui.rub(priceValue)) + '</b></p></div></div>' +
      '<form class="shop-form" id="oneclick-form" novalidate>' +
      '<label class="shop-field"><span>Как к вам обращаться</span><input name="name" autocomplete="name" maxlength="80" required value="' + esc(user.name || '') + '"></label>' +
      '<label class="shop-field"><span>Телефон</span><input name="phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="30" required placeholder="+7 900 000-00-00" value="' + esc(user.phone || '') + '"></label>' +
      '<label class="shop-check"><input type="checkbox" name="consent" required><span>Даю согласие на обработку персональных данных по <a href="/privacy.html" target="_blank">политике конфиденциальности</a></span></label>' +
      '<p class="shop-error" role="alert" hidden></p>' +
      '<button class="btn btn--ink" type="submit">Отправить заявку</button>' +
      '<p class="panel-note">Менеджер перезвонит в рабочее время салонов, подтвердит наличие и договорится о получении и оплате.</p></form>';
    var form = oneClickDialog.querySelector('form'), error = form.querySelector('.shop-error');
    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      error.hidden = true;
      var data = { kind: 'one-click', name: form.elements.namedItem('name').value.trim(), phone: form.elements.namedItem('phone').value.trim(), consent: form.elements.namedItem('consent').checked, items: [{ modelId: product.id, sourceId: v && v.sourceId ? v.sourceId : '', qty: 1 }] };
      var problem = !data.name ? 'Укажите, как к вам обращаться.' : (data.phone.replace(/\D/g, '').length < 10 ? 'Укажите телефон с кодом, например +7 900 000-00-00.' : (!data.consent ? 'Подтвердите согласие на обработку данных.' : ''));
      if (problem) { error.textContent = problem; error.hidden = false; return; }
      var button = form.querySelector('[type="submit"]'); button.disabled = true; button.textContent = 'Отправляем…';
      try {
        var result = await window.UM_ACCOUNT.request('/orders/create', data);
        form.outerHTML = '<div class="shop-done" role="status"><p class="kicker">Заявка принята</p><h3 class="d3">№ ' + esc(result.order.number) + '</h3><p>Менеджер перезвонит на ' + esc(data.phone) + ', подтвердит наличие и договорится о получении.</p><button class="btn btn--line" type="button" data-close-dialog>Продолжить выбор</button></div>';
      } catch (e) {
        error.textContent = e.message; error.hidden = false; button.disabled = false; button.textContent = 'Отправить заявку';
      }
    });
    oneClickDialog.showModal();
    (form.elements.namedItem('name').value ? form.elements.namedItem('phone') : form.elements.namedItem('name')).focus();
  }
  document.getElementById('product-oneclick').addEventListener('click', openOneClick);
  document.querySelectorAll('[data-lead-product]').forEach(function (b) { b.addEventListener('click', function () { if (window.UM_LEAD) window.UM_LEAD.open(b.dataset.lead, { product: product, variant: chosenVariant }); }); });
  var hintButton = document.querySelector('[data-hint-product]');
  if (hintButton) hintButton.addEventListener('click', function () { if (window.UM_LEAD) window.UM_LEAD.hint(product); });
  buyButton.addEventListener('click', addToCart);
  barButton.addEventListener('click', addToCart);
  document.getElementById('product-reserve').addEventListener('click', function () { if (window.UM_SHOP) window.UM_SHOP.reserve(product, { size: chosenSize.replace(/\./g, ',') || null, variantId: chosenVariant ? chosenVariant.id : null }); });

  function syncBar() {
    var r = buyButton.getBoundingClientRect();
    var header = document.getElementById('head');
    var top = header ? Math.max(0, header.getBoundingClientRect().bottom) : 0;
    var visible = r.top >= top && r.bottom <= window.innerHeight - 12;
    var shouldShow = !visible && (window.matchMedia('(max-width: 900px)').matches || r.bottom <= top);
    bar.hidden = !shouldShow;
    bar.inert = !shouldShow;
    bar.classList.toggle('is-on', shouldShow);
  }
  window.addEventListener('scroll', syncBar, { passive: true });
  window.addEventListener('resize', syncBar);
  window.addEventListener('load', syncBar);
  if (window.ResizeObserver) new ResizeObserver(syncBar).observe(content);
  if (document.fonts) document.fonts.ready.then(syncBar);
  syncBar();
}());
