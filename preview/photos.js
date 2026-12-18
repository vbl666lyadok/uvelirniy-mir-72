/* Display untouched source photographs, including their original natural shadows. */
(function () {
  'use strict';
  var originals = 'assets/products/';
  var mapping = {};
  // Страницы открываются и по вложенным адресам (/catalog/koltsa/…/), поэтому пути фото — от корня сайта.
  function rel(src) { return String(src || '').replace(/^\//, ''); }
  function abs(src) { return /^(\/|https?:|data:)/.test(src) ? src : '/' + src; }
  var fallback = {};

  (window.UM_PRODUCTS || []).forEach(function (product) {
    var small = product.img.indexOf('/') === -1 ? originals + product.img : product.img;
    var details = (window.UM_PRODUCT_DETAILS || {})[product.id];
    var sources = details && (details.photoOriginals || details.originalPhotos);
    mapping[product.img] = small;
    if (!sources || !sources.length) return;

    // Keep every source photograph and angle; never select a derived cutout.
    details.photos = sources.map(function (photo) {
      return typeof photo === 'string' ? photo : Object.assign({}, photo);
    });
    var first = details.photos[0];
    mapping[product.img] = typeof first === 'string' ? first : first.src;
    details.photos.forEach(function (photo) {
      var src = typeof photo === 'string' ? photo : photo.src;
      if (src && src !== small) fallback[src] = small;
    });
  });

  // Фото из 1С — оригиналы до 6 МБ: в карточках показываем копию 400 px, в галерее 1200 px (customer/images.py).
  // width 0 — оригинал (увеличение фото).
  window.productPhotoUrl = function (source, width) {
    if (/^(https?:|data:)/.test(source)) return source;
    source = rel(source);
    var name = source.indexOf(originals) === 0 ? source.slice(originals.length) : source;
    var url = mapping[name] || (source.indexOf('/') === -1 ? originals + source : source);
    var media = /^assets\/1c\/media\/([0-9a-f]{64}\.(?:jpe?g|png|gif|webp))$/i.exec(url);
    if (media && width !== 0) return '/img/' + (width === 1200 ? 1200 : 400) + '/' + media[1];
    return abs(url);
  };

  document.addEventListener('error', function (event) {
    var img = event.target;
    if (!img || img.tagName !== 'IMG') return;
    var src = fallback[rel(img.getAttribute('src'))];
    if (src) img.src = abs(src);
  }, true);

  Array.prototype.forEach.call(document.querySelectorAll('img[src^="/assets/products/"]'), function (img) {
    img.dataset.photoSource = img.getAttribute('src');
    img.src = window.productPhotoUrl(img.getAttribute('src'));
  });
  Array.prototype.forEach.call(document.querySelectorAll('[data-shot]'), function (button) {
    button.dataset.shot = window.productPhotoUrl(button.dataset.shot);
  });
}());
