/* ============================================================
   app.js — поведение сайта «Ювелирный мир».
   Общее: шапка, мегаменю, отложенное, появление секций.
   Каталог: фильтры, сортировка, скелет и пустой результат.
   Карточка: металл, размер, наличие по салонам, панель покупки.
   ============================================================ */
(function () {
  'use strict';

  var SALONS = window.UM_SALONS || [
    { code: 'Л81',  addr: 'Ленина, 81' },
    { code: 'Л83',  addr: 'Ленина, 83' },
    { code: 'Р48',  addr: 'Республики, 48' },
    { code: 'Р181', addr: 'Республики, 181' }
  ];
  var rub = function (n) { return Number(n).toLocaleString('ru-RU', {maximumFractionDigits:2}) + ' ₽'; };
  var esc = function (s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); };
  var $  = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  /* ---------------- Шапка ---------------- */
  var head = $('#head');
  if (head) {
    var onScroll = function () { head.classList.toggle('is-stuck', window.scrollY > 12); };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }

  /* Мегаменю: открывается по наведению и по клику, закрывается по Esc */
  $$('[data-mega]').forEach(function (box) {
    var link = $('a', box);
    var close = function () { box.classList.remove('is-open'); link.setAttribute('aria-expanded', 'false'); };
    var open  = function () { box.classList.add('is-open');  link.setAttribute('aria-expanded', 'true'); };
    link.setAttribute('aria-expanded', 'false');
    box.addEventListener('mouseenter', open);
    box.addEventListener('mouseleave', close);
    link.addEventListener('click', function (e) {
      if (window.matchMedia('(hover: none)').matches) e.preventDefault();
      if (box.classList.contains('is-open')) close(); else open();
    });
    box.addEventListener('focusout', function (e) {
      if (!box.contains(e.relatedTarget)) close();
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
  });

  /* ---------------- Появление секций ----------------
     Считаем по scroll, а не по IntersectionObserver: наблюдатель молчит
     в части окружений (скрытая вкладка, снимок экрана), и тогда секция
     навсегда остаётся с opacity 0. Здесь худший случай — секция просто
     появится без анимации. */
  var reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var rises = $$('.rise');
  if (reduced) {
    rises.forEach(function (t) { t.classList.add('is-in'); });
  } else {
    var reveal = function () {
      var vh = window.innerHeight || 800;
      rises = rises.filter(function (t) {
        if (t.getBoundingClientRect().top > vh * 0.92) return true;
        t.classList.add('is-in');
        return false;
      });
      if (!rises.length) {
        window.removeEventListener('scroll', reveal);
        window.removeEventListener('resize', reveal);
      }
    };
    reveal();
    window.addEventListener('scroll', reveal, { passive: true });
    window.addEventListener('resize', reveal);
  }

  /* ---------------- Разметка товарной ячейки ---------------- */
  function marksHtml(st) {
    var tot = st.filter(Boolean).length;
    var label = tot === 0
      ? 'Нет в наличии'
      : 'В наличии: ' + SALONS.filter(function (s, i) { return st[i]; })
          .map(function (s) { return s.addr; }).join(', ');
    var dots = SALONS.map(function (s, i) {
      var cls = 'mark';
      if (st[i]) cls += (tot === 1 && st[i] === 1) ? ' mark--last' : ' mark--in';
      return '<span class="' + cls + '"><i>' + s.code + '</i></span>';
    }).join('');
    return '<div class="marks" role="img" aria-label="' + label + '">' + dots + '</div>';
  }

  function stampHtml(st) {
    var tot = st.reduce(function (a, b) { return a + b; }, 0);
    var ico = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-facet"/></svg>';
    if (tot === 0) return '<span class="stamp stamp--muted">' + ico + 'Нет в наличии</span>';
    if (tot === 1) return '<span class="stamp">' + ico +
      '<span class="stamp__long">Единственный экземпляр</span>' +
      '<span class="stamp__short">1 экземпляр</span></span>';
    return '';
  }

  // Метки «Хит», «Новинка» и др. из админки.
  function labelsHtml(p) {
    var names = window.UM_SITE_LABEL_NAMES || {}, list = (((window.UM_SITE || {}).labels || {})[p.id] || []).filter(function (l) { return names[l]; });
    return list.length ? '<span class="item__labels">' + list.map(function (l) { return '<span class="label label--' + l + '">' + esc(names[l]) + '</span>'; }).join('') + '</span>' : '';
  }
  function itemHtml(p) {
    var on = window.UM_SHOP && window.UM_SHOP.isFavorite(p.id);
    var name = p.n.replace(/\s+из\s+(?:белого|красного|желтого|жёлтого|комбинированного)\s+золота/gi, '').replace(/\s+из\s+(?:серебра|платины)/gi, '');
    var url = productUrl(p);
    var actualSizes = Array.from(new Set((p.variants || []).map(function(v){return v.size;}).filter(Boolean)));
    var sizeText = actualSizes.length > 1 ? ' · Размеры ' + actualSizes.slice(0,5).map(function(s){return s.replace(/\./g, ',');}).join(' / ') + (actualSizes.length > 5 ? '…' : '') : actualSizes.length ? ' · Размер ' + actualSizes[0].replace(/\./g, ',') : '';
    return '<article class="item" data-product-id="' + esc(p.id) + '">' + stampHtml(p.st) + labelsHtml(p) +
      '<button class="item__fav" type="button" data-favorite="' + esc(p.id) + '" aria-pressed="' + !!on + '" aria-label="В избранное: ' + esc(p.n) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-heart"/></svg></button>' +
      '<a class="item__shot" href="' + url + '" aria-label="' + esc(p.n) + '"><img src="' + esc(window.productPhotoUrl(p.img)) + '" alt="' + esc(p.n) + '" width="200" height="200" loading="lazy"></a>' +
      '<h3 class="item__name"><a href="' + url + '" title="' + esc(p.n) + '">' + esc(name) + '</a></h3><div class="item__material">' + esc(p.m) + (window.UM_CATALOG_SOURCE ? esc(sizeText) : '') + '</div>' +
      '<div class="item__foot"><div class="item__price">' + priceHtml(p) + '</div><button class="item__cart" type="button" data-product-cart="' + esc(p.id) + '" aria-label="Выбрать: ' + esc(p.n) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-bag"/></svg></button></div></article>';
  }

  function priceHtml(p,options) {
    options=options||{};
    var qty=options.qty||1, current=(p.p==null?p.price:p.p)*qty;
    var base=(p.basePrice==null?current/qty:p.basePrice)*qty;
    var prefix=(options.from==null?p.priceVaries:options.from)?'от ':'';
    var sale=!options.unavailable&&p.discountPercent>0&&base>current;
    return '<span class="price-pair">'+(sale?'<span class="price-pair__reference"><del class="price-pair__old num" aria-label="Цена без скидки: '+esc(prefix+rub(base))+'">'+prefix+rub(base)+'</del><span class="price-pair__discount">−'+esc(String(p.discountPercent).replace('.',','))+'%</span></span>':'')+
      '<b class="price-pair__current num"'+(options.currentId?' id="'+esc(options.currentId)+'"':'')+' aria-label="'+(sale?'Цена со скидкой':'Цена')+'">'+(options.unavailable?'—':prefix+rub(current))+'</b></span>';
  }

  function skeletonHtml(n) {
    var one = '<article class="item item--skeleton" aria-hidden="true">' +
      '<div class="sk sk--shot"></div><div class="sk sk--l"></div><div class="sk sk--s"></div>' +
      '<div class="sk sk--p"></div></article>';
    return new Array(n + 1).join(one);
  }

  // Адреса карточек и разделов приходят с сервера: /catalog/koltsa/<название>-<код>/.
  function productUrl(p) { return window.UM_CATALOG ? window.UM_CATALOG.productUrl(p) : '/product.html?id=' + encodeURIComponent(p && p.id || p); }
  function categoryUrl(name) { return window.UM_CATALOG ? window.UM_CATALOG.categoryUrl(name) : '/catalog/?c=' + encodeURIComponent(name); }
  window.UM_UI = {itemHtml:itemHtml, marksHtml:marksHtml, rub:rub, esc:esc, salons:SALONS,productUrl:productUrl,categoryUrl:categoryUrl,priceHtml:priceHtml,skeletonHtml:skeletonHtml};
})();
