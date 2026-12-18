/* Админ-панель: товары (правки поверх 1С), разделы каталога, скидки. */
(function () {
  'use strict';
  var U = window.UMA, esc = U.esc, money = U.money, date = U.date, api = U.api, fail = U.fail, toast = U.toast;
  function head(title, text, actions) { return '<div class="admin-head"><div><h1>' + title + '</h1>' + (text ? '<p>' + text + '</p>' : '') + '</div>' + (actions || '') + '</div>'; }
  function salonName(s) { return /бручальн/i.test(s || '') ? 'Ленина, 81' : String(s || '').replace(/\/\d+$/, ''); }

  // ---------- Товары ----------
  var listState = { q: '', c: '', filter: '', page: 1 };
  U.register('catalog', { title: 'Товары', render: function (args) {
    if (args[0]) return productCard(args[0]);
    function load() {
      api('/catalog/list', { query: listState }).then(function (d) {
        var html = head('Товары', 'Цены, остатки, размеры и названия приходят из 1С и меняются там. Здесь — то, чего в 1С нет: видимость, фото, описание, метки, связи и группировка карточек.', '<a class="btn btn--line" href="#catalog-groupings">Объединения и разделения</a>') +
          '<form class="a-filters" data-filters>' + U.input('q', listState.q, ' type="search" placeholder="Название, артикул или ID"') + U.select('c', [['', 'Все разделы']].concat(d.categories), listState.c) +
          U.select('filter', [['', 'Все карточки'], ['stock', 'В наличии'], ['hidden', 'Скрытые'], ['edited', 'Изменённые в админке'], ['labels', 'С метками'], ['grouped', 'Объединённые или разделённые']], listState.filter) + '<button class="btn btn--ink btn--sm" type="submit">Найти</button></form>' +
          (d.products.length ? '<div class="a-products">' + d.products.map(function (p) {
            return '<a class="a-product' + (p.hidden ? ' is-hidden' : '') + '" href="#catalog/' + encodeURIComponent(p.id) + '"><img src="' + esc(p.img) + '" alt="" loading="lazy"><span class="a-product__name">' + esc(p.n) + '</span><small>' + esc(p.c) + ' · арт. ' + esc(p.art) + '</small><small>' + money(p.p) + ' · ' + (p.stock ? 'в наличии ' + p.stock : 'нет в наличии') + '</small>' +
              '<span class="a-product__tags">' + (p.hidden ? '<em>скрыта</em>' : '') + (p.manual ? '<em>отделена вручную</em>' : '') + p.labels.map(function (l) { return '<em>' + esc({ hit: 'хит', 'new': 'новинка', sale: 'акция', exclusive: 'эксклюзив' }[l] || l) + '</em>'; }).join('') + (p.edited && !p.labels.length && !p.hidden ? '<em>изменена</em>' : '') + '</span></a>';
          }).join('') + '</div>' + U.pager(d.total, d.page, d.pageSize) : '<div class="admin-empty"><p>Ничего не найдено.</p></div>');
        var main = U.mount(html);
        main.querySelector('[data-filters]').addEventListener('submit', function (e) { e.preventDefault(); Object.assign(listState, U.values(e.target), { page: 1 }); load(); });
        U.bindPager(main, function (p) { listState.page = p; load(); });
      }).catch(fail);
    }
    load();
  } });

  function productCard(id) {
    api('/catalog/get', { query: { id: id } }).then(draw).catch(fail);
  }
  function draw(d) {
    var p = d.product, o = d.override;
    var order = o.photos.length ? o.photos.slice() : d.photos.slice();
    var extra = o.extraPhotos.slice();
    var links = { set: o.links.set.slice(), similar: o.links.similar.slice() };
    var original = null;
    function photosHtml() {
      var all = order.concat(d.photos.filter(function (x) { return order.indexOf(x) < 0; })).concat(extra.filter(function (x) { return order.indexOf(x) < 0; }));
      return all.map(function (src, i) { var on = order.indexOf(src) >= 0 || !o.photos.length && d.photos.indexOf(src) >= 0; return '<li class="a-photo' + (order.indexOf(src) < 0 ? ' is-off' : '') + '"><img src="' + esc(src) + '" alt=""><div>' + (i === 0 && order.indexOf(src) === 0 ? '<b>Главное</b>' : '<button class="linkbtn" type="button" data-main="' + esc(src) + '">Сделать главным</button>') +
        (order.indexOf(src) >= 0 ? '<button class="linkbtn" type="button" data-off="' + esc(src) + '">Не показывать</button>' : '<button class="linkbtn" type="button" data-on="' + esc(src) + '">Показывать</button>') + (extra.indexOf(src) >= 0 ? '<button class="linkbtn linkbtn--danger" type="button" data-drop="' + esc(src) + '">Удалить</button>' : '') + '</div></li>'; }).join('');
    }
    function linksHtml(key) { return links[key].map(function (l, i) { return '<li>' + esc(l.n) + ' <button class="linkbtn linkbtn--danger" type="button" data-unlink="' + key + ':' + i + '">Убрать</button></li>'; }).join('') || '<li class="a-muted">Подбираются автоматически</li>'; }
    var variants = d.variants.map(function (v) { return '<tr><td><label class="check"><input type="checkbox" data-split value="' + esc(v.id) + '"></label></td><td>' + esc(v.size || '—') + '</td><td>' + esc(v.article) + '</td><td>' + esc(v.weight ? v.weight + ' г' : '—') + '</td><td>' + esc(v.assay || '—') + '</td><td class="num">' + (v.discount ? '<s>' + money(v.base) + '</s> ' : '') + money(v.price) + '</td><td>' + d.salons.map(function (s, k) { return v.stock[k] ? esc(salonName(s)) + ': ' + v.stock[k] : ''; }).filter(Boolean).join(', ') + '</td></tr>'; }).join('');
    var html = '<a class="admin-back" href="#catalog">← Все товары</a>' + head(esc(p.n), esc(p.c) + ' · ' + esc(p.m) + ' · арт. ' + esc(p.art) + ' · ID ' + esc(p.id), '<a class="btn btn--line" href="/product.html?id=' + encodeURIComponent(p.id) + '" target="_blank" rel="noopener">Открыть на сайте ↗</a>') +
      '<form class="a-product-form" data-form><div class="a-grid-2">' +
      '<section class="a-panel"><h2>Показ на сайте</h2>' + U.check('hidden', o.hidden, 'Скрыть карточку с сайта') + '<p class="field__hint">Скрытая карточка пропадает из каталога и поиска, её нельзя заказать. В 1С ничего не меняется.</p>' +
      '<h3>Метки</h3><div class="a-checks">' + Object.keys(d.labels).map(function (k) { return U.check('label_' + k, o.labels.indexOf(k) >= 0, d.labels[k]); }).join('') + '</div><p class="field__hint">Метка «Акция» ставится вручную. Скидка из раздела «Скидки» показывается на карточке сама — процентом и старой ценой.</p></section>' +
      '<section class="a-panel"><h2>Поисковики</h2>' + U.field('Заголовок страницы <small>— необязательно</small>', U.input('seo_title', o.seo_title, ' maxlength="160"'), 'Пусто — по шаблону из раздела SEO.') + U.field('Описание <small>— необязательно</small>', U.textarea('seo_description', o.seo_description, ' rows="3" maxlength="300"')) + '</section></div>' +
      '<section class="a-panel"><h2>Описание</h2><p class="field__hint">Показывается в карточке над характеристиками. Характеристики берутся из 1С.</p>' + U.editor('description', o.description, { height: 140 }) +
      (d.specs.length ? '<details class="a-details"><summary>Характеристики из 1С</summary><dl class="a-facts">' + d.specs.map(function (s) { return '<div><dt>' + esc(s[0]) + '</dt><dd>' + esc(s[1]) + '</dd></div>'; }).join('') + '</dl></details>' : '') + '</section>' +
      '<section class="a-panel"><h2>Фото</h2><p class="field__hint">Порядок: первое — главное. Фото из 1С можно скрыть, свои — загрузить.</p><ol class="a-photos" data-photos>' + photosHtml() + '</ol><label class="upload__pick"><input type="file" accept="image/jpeg,image/png,image/webp" data-photo-upload><span>Загрузить фото</span></label></section>' +
      '<div class="a-grid-2"><section class="a-panel"><h2>Комплект</h2><p class="field__hint">Блок «Из той же серии» в карточке. Пусто — изделия с тем же артикулом.</p><ul class="a-mini-list" data-links="set">' + linksHtml('set') + '</ul><button class="btn btn--line btn--sm" type="button" data-pick="set">Выбрать украшения</button></section>' +
      '<section class="a-panel"><h2>Похожие</h2><p class="field__hint">Выбранные покажутся первыми, остальные подберутся по разделу, металлу и цене.</p><ul class="a-mini-list" data-links="similar">' + linksHtml('similar') + '</ul><button class="btn btn--line btn--sm" type="button" data-pick="similar">Выбрать украшения</button></section></div>' +
      '<div class="editor__actions"><button class="btn btn--ink" type="submit">Сохранить карточку</button><span class="a-muted">Изменения появятся на сайте сразу.</span></div></form>' +
      '<section class="a-panel"><h2>Экземпляры из 1С</h2><p class="field__hint">Цены со скидками, остатки по салонам. Отметьте экземпляры, чтобы вынести их в отдельную карточку.</p><table class="a-table"><thead><tr><th></th><th>Размер</th><th>Артикул</th><th>Вес</th><th>Проба</th><th class="num">Цена</th><th>Остатки</th></tr></thead><tbody>' + variants + '</tbody></table>' +
      '<div class="a-row"><button class="btn btn--line btn--sm" type="button" data-split-go>Вынести отмеченные в отдельную карточку</button><button class="btn btn--line btn--sm" type="button" data-merge>Присоединить другую карточку сюда</button></div>' +
      (d.groupings.length ? '<h3>Ручные правки группировки</h3><ul class="a-mini-list">' + d.groupings.map(function (g) { return '<li>' + (g.kind === 'merge' ? 'Присоединена карточка ' + esc(g.source) : 'Отделено ' + g.offers + ' экз. в ' + esc(g.target)) + ' · ' + esc(g.login) + ', ' + date(g.created) + ' <button class="linkbtn linkbtn--danger" type="button" data-ungroup="' + esc(g.id) + '">Отменить</button></li>'; }).join('') + '</ul>' : '') + '</section>';
    var main = U.mount(html), form = main.querySelector('[data-form]');
    U.bindEditors(main);
    function current() {
      var v = U.values(form);
      return { id: p.id, hidden: !!v.hidden, labels: Object.keys(d.labels).filter(function (k) { return v['label_' + k]; }), description: U.editorValue(main, 'description'), photos: order, extraPhotos: extra,
        links: { set: links.set.map(function (l) { return l.id; }), similar: links.similar.map(function (l) { return l.id; }) }, seo_title: v.seo_title, seo_description: v.seo_description };
    }
    original = JSON.stringify(current());
    U.guard = function (silent) { var dirty = JSON.stringify(current()) !== original; return !dirty || (!silent && window.confirm('Изменения в карточке не сохранены. Уйти без сохранения?')); };
    function redrawPhotos() { main.querySelector('[data-photos]').innerHTML = photosHtml(); }
    main.querySelector('[data-photos]').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      if (!order.length) order = d.photos.slice();
      if (b.dataset.main) { order = [b.dataset.main].concat(order.filter(function (x) { return x !== b.dataset.main; })); }
      if (b.dataset.off) { if (order.length === 1) return toast('Должно остаться хотя бы одно фото', true); order = order.filter(function (x) { return x !== b.dataset.off; }); }
      if (b.dataset.on) order.push(b.dataset.on);
      if (b.dataset.drop) { extra = extra.filter(function (x) { return x !== b.dataset.drop; }); order = order.filter(function (x) { return x !== b.dataset.drop; }); }
      redrawPhotos();
    });
    main.querySelector('[data-photo-upload]').addEventListener('change', function () {
      var f = this.files[0]; if (!f) return;
      U.upload(f).then(function (r) { extra.push(r.url); if (!order.length) order = d.photos.slice(); order.push(r.url); redrawPhotos(); toast('Фото загружено. Не забудьте сохранить.'); }).catch(fail);
      this.value = '';
    });
    main.querySelectorAll('[data-pick]').forEach(function (b) {
      b.addEventListener('click', function () {
        var key = b.dataset.pick;
        U.productPicker(key === 'set' ? 'Комплект' : 'Похожие украшения', links[key], 12, function (list) { links[key] = list; main.querySelector('[data-links="' + key + '"]').innerHTML = linksHtml(key); });
      });
    });
    main.addEventListener('click', function (e) {
      var u = e.target.closest('[data-unlink]'); if (!u) return;
      var parts = u.dataset.unlink.split(':'); links[parts[0]].splice(Number(parts[1]), 1); main.querySelector('[data-links="' + parts[0] + '"]').innerHTML = linksHtml(parts[0]);
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var btn = form.querySelector('[type="submit"]'); btn.disabled = true;
      api('/catalog/save', { body: current() }).then(function (r) { toast('Карточка сохранена'); draw(r); }).catch(function (err) { btn.disabled = false; fail(err); });
    });
    main.querySelector('[data-split-go]').addEventListener('click', function () {
      var offers = Array.prototype.map.call(main.querySelectorAll('[data-split]:checked'), function (x) { return x.value; });
      if (!offers.length) return toast('Отметьте экземпляры, которые нужно вынести', true);
      U.dialog('Вынести в отдельную карточку', '<p>Будет создана новая карточка из ' + offers.length + ' экз. Фото и описание возьмутся из этой карточки. Отменить можно в любой момент.</p>' + U.field('Название новой карточки', U.input('name', p.n, ' maxlength="200"')), function (v) {
        return api('/catalog/split', { body: { source: p.id, offers: offers, name: v.name } }).then(function (r) { toast('Карточка создана'); location.hash = 'catalog/' + encodeURIComponent(r.product.id); });
      }, { submit: 'Вынести' });
    });
    main.querySelector('[data-merge]').addEventListener('click', function () {
      U.productPicker('Какую карточку присоединить сюда', [], 1, function (list) {
        if (!list.length) return;
        U.confirm('Присоединить карточку?', 'Все экземпляры карточки «' + list[0].n + '» появятся здесь, а она сама пропадёт с сайта; ссылки на неё будут вести сюда. Отменить можно в любой момент.', function () {
          return api('/catalog/merge', { body: { target: p.id, source: list[0].id } }).then(function (r) { toast('Карточки объединены'); draw(r); });
        }, 'Присоединить');
      });
    });
    main.querySelectorAll('[data-ungroup]').forEach(function (b) { b.addEventListener('click', function () { U.confirm('Отменить правку?', 'Карточки вернутся к автоматической группировке.', function () { return api('/catalog/ungroup', { body: { id: b.dataset.ungroup } }).then(function () { toast('Правка отменена'); location.hash = 'catalog'; }); }, 'Отменить правку'); }); });
  }

  U.register('catalog-groupings', { title: 'Объединения и разделения', render: function () {
    api('/catalog/groupings').then(function (d) {
      var html = '<a class="admin-back" href="#catalog">← Все товары</a>' + head('Объединения и разделения', 'Ручные правки автоматической группировки карточек. Они применяются поверх каждой новой выгрузки из 1С.') +
        (d.groupings.length ? '<table class="a-table"><thead><tr><th>Правка</th><th>Карточки</th><th>Кто и когда</th><th></th></tr></thead><tbody>' + d.groupings.map(function (g) { return '<tr><td>' + (g.kind === 'merge' ? 'Объединение' : 'Разделение (' + g.offers + ' экз.)') + '</td><td>' + (g.kind === 'merge' ? esc(g.sourceName) + ' → <a href="#catalog/' + encodeURIComponent(g.target) + '">' + esc(g.targetName) + '</a>' : '<a href="#catalog/' + encodeURIComponent(g.source) + '">' + esc(g.sourceName) + '</a> → <a href="#catalog/' + encodeURIComponent(g.target) + '">' + esc(g.name || g.targetName) + '</a>') + '</td><td>' + esc(g.login) + ', ' + date(g.created) + '</td><td><button class="linkbtn linkbtn--danger" type="button" data-ungroup="' + esc(g.id) + '">Отменить</button></td></tr>'; }).join('') + '</tbody></table>' : '<div class="admin-empty"><p>Ручных правок пока нет. Объединить или разделить карточки можно на странице товара.</p></div>');
      var main = U.mount(html);
      main.querySelectorAll('[data-ungroup]').forEach(function (b) { b.addEventListener('click', function () { U.confirm('Отменить правку?', 'Карточки вернутся к автоматической группировке.', function () { return api('/catalog/ungroup', { body: { id: b.dataset.ungroup } }).then(function () { toast('Правка отменена'); U.go('catalog-groupings'); }); }, 'Отменить правку'); }); });
    }).catch(fail);
  } });
  U.routes['catalog-groupings'].perm = 'catalog';

  // ---------- Разделы ----------
  U.register('categories', { title: 'Разделы каталога', render: function () {
    api('/categories/list').then(function (d) {
      var html = head('Разделы каталога', 'Описание показывается под заголовком раздела в каталоге. Названия разделов приходят из 1С.') +
        '<table class="a-table a-table--click"><thead><tr><th>Раздел</th><th class="num">Карточек</th><th>Описание</th><th></th></tr></thead><tbody>' + d.categories.map(function (c, i) { return '<tr><td><b>' + esc(c.name) + '</b></td><td class="num">' + c.count + '</td><td>' + esc(c.description || '—') + '</td><td><button class="btn btn--line btn--sm" type="button" data-edit="' + i + '">Изменить</button></td></tr>'; }).join('') + '</tbody></table>';
      var main = U.mount(html);
      main.querySelectorAll('[data-edit]').forEach(function (b) {
        b.addEventListener('click', function () {
          var c = d.categories[Number(b.dataset.edit)];
          U.dialog('Раздел «' + c.name + '»', U.field('Описание', U.textarea('description', c.description, ' rows="4" maxlength="600"')) + U.imageField('image', c.image, 'Картинка раздела <small>— необязательно</small>') +
            U.field('Заголовок для поисковиков', U.input('seo_title', c.seo_title, ' maxlength="160"'), 'Пусто — по шаблону из раздела SEO.') + U.field('Описание для поисковиков', U.textarea('seo_description', c.seo_description, ' rows="2" maxlength="300"')), function (v) {
            return api('/categories/save', { body: Object.assign({ name: c.name }, v) }).then(function () { toast('Раздел сохранён'); U.go('categories'); });
          }, { wide: true, onOpen: function (dlg) { U.bindImages(dlg); } });
        });
      });
    }).catch(fail);
  } });

  // ---------- Скидки ----------
  var SCOPE = [['c', 'Разделы'], ['m', 'Металл'], ['s', 'Вставка'], ['a', 'Проба'], ['w', 'Плетение']];
  var STATUS = { live: 'Действует', planned: 'Запланирована', ended: 'Закончилась', off: 'Выключена' };
  U.register('discounts', { title: 'Скидки', render: function (args) {
    api('/discounts/list').then(function (d) {
      if (args[0]) return editRule(d, args[0] === 'new' ? null : d.discounts.filter(function (r) { return r.id === args[0]; })[0]);
      var html = head('Скидки', 'Как в «Маркетинге» Битрикса: если подходят несколько правил, действует одно — с наибольшим приоритетом. Скидки не складываются. Правило с 0% — исключение «без скидки».', '<div class="a-row"><button class="btn btn--line" type="button" data-import>Перенести правила из Битрикса</button><a class="btn btn--ink" href="#discounts/new">Новая скидка</a></div>') +
        (d.discounts.length ? '<table class="a-table a-table--click"><thead><tr><th class="num">Приоритет</th><th>Название</th><th class="num">Скидка</th><th>На что</th><th>Срок</th><th>Статус</th></tr></thead><tbody>' + d.discounts.map(function (r) {
          var scope = SCOPE.concat([['art', 'Артикулы'], ['id', 'Карточки']]).filter(function (s) { return (r.scope[s[0]] || []).length; }).map(function (s) { var list = r.scope[s[0]]; return s[1] + ': ' + (list.length > 3 ? list.slice(0, 3).join(', ') + ' и ещё ' + (list.length - 3) : list.join(', ')); });
          if (r.min_price != null || r.max_price != null) scope.push('Цена ' + (r.min_price != null ? 'от ' + money(r.min_price) : '') + (r.max_price != null ? ' до ' + money(r.max_price) : ''));
          return '<tr data-id="' + esc(r.id) + '"><td class="num">' + r.priority + '</td><td><a href="#discounts/' + esc(r.id) + '">' + esc(r.name) + '</a>' + (r.note ? '<br><small>' + esc(r.note.slice(0, 140)) + '</small>' : '') + '</td><td class="num">' + (r.percent ? r.percent + '%' : 'без скидки') + '</td><td>' + esc(scope.join(' · ') || 'не задано') + '</td><td>' + (r.starts || r.ends ? (r.starts ? 'с ' + U.day(r.starts) : '') + (r.ends ? ' по ' + U.day(r.ends) : '') : 'без срока') + '</td><td><span class="chip chip--' + r.status + '">' + STATUS[r.status] + '</span></td></tr>';
        }).join('') + '</tbody></table>' : '<div class="admin-empty"><p>Скидок пока нет. Перенесите правила из Битрикса или создайте новую скидку.</p></div>');
      var main = U.mount(html);
      main.querySelectorAll('tr[data-id]').forEach(function (tr) { tr.addEventListener('click', function (e) { if (!e.target.closest('a')) location.hash = 'discounts/' + tr.dataset.id; }); });
      main.querySelector('[data-import]').addEventListener('click', function () {
        U.confirm('Перенести правила из Битрикса?', 'Добавятся 16 правил «Маркетинга» на 06.12.2026 — выключенными. Для правил по отдельным товарам нужно будет добавить артикулы. Уже перенесённые правила не дублируются.', function () {
          return api('/discounts/import', { body: {} }).then(function (r) { toast('Добавлено правил: ' + r.added); U.go('discounts'); });
        }, 'Перенести');
      });
    }).catch(fail);
  } });
  function editRule(d, r) {
    r = r || { id: '', name: '', percent: 10, priority: 10, scope: {}, min_price: null, max_price: null, starts: '', ends: '', note: '', active: false };
    var opts = d.options;
    function picks(key) {
      var chosen = r.scope[key] || [], all = (opts[key] || []).slice();
      chosen.forEach(function (v) { if (all.indexOf(v) < 0) all.push(v); });
      return '<div class="a-checks a-checks--scroll">' + all.map(function (v) { return '<label class="check"><input type="checkbox" name="scope_' + key + '" value="' + esc(v) + '"' + (chosen.indexOf(v) >= 0 ? ' checked' : '') + '> ' + esc(key === 'a' ? v + ' проба' : v) + '</label>'; }).join('') + '</div>';
    }
    var html = '<a class="admin-back" href="#discounts">← Все скидки</a>' + head(r.id ? 'Скидка' : 'Новая скидка', 'Скидка применяется к украшению, если оно подходит под все заданные условия. Внутри одного условия достаточно любого из отмеченных значений.') +
      '<form class="a-rule" data-form><div class="a-grid-2"><section class="a-panel"><h2>Основное</h2>' + U.field('Название', U.input('name', r.name, ' maxlength="120" required')) +
      '<div class="editor__row">' + U.field('Скидка, %', U.input('percent', r.percent, ' type="number" min="0" max="95" step="0.5"'), '0 — исключение: украшения продаются без скидки, даже если подходят под другие правила с меньшим приоритетом.') + U.field('Приоритет', U.input('priority', r.priority, ' type="number" min="-1000" max="1000"'), 'Больше — важнее.') + '</div>' +
      '<div class="editor__row">' + U.field('Действует с', U.input('starts', r.starts, ' type="date"')) + U.field('по (включительно)', U.input('ends', r.ends, ' type="date"')) + '</div>' +
      U.check('active', r.active, 'Скидка включена') + U.field('Заметка для сотрудников', U.textarea('note', r.note, ' rows="3" maxlength="1000"')) + '</section>' +
      '<section class="a-panel"><h2>Предпросмотр</h2><div data-preview><p class="a-muted">Отметьте условия и нажмите «Проверить».</p></div><button class="btn btn--line btn--sm" type="button" data-preview-go>Проверить, кого затронет</button></section></div>' +
      '<section class="a-panel"><h2>На какие украшения</h2><div class="a-scope">' + SCOPE.map(function (s) { return '<div><h3>' + s[1] + '</h3>' + picks(s[0]) + '</div>'; }).join('') + '</div>' +
      '<div class="a-grid-2">' + U.field('Артикулы <small>— через пробел, запятую или с новой строки</small>', U.textarea('scope_art', (r.scope.art || []).join('\n'), ' rows="5"'), 'Можно вставить столбец артикулов из Excel.') +
      '<div>' + '<div class="editor__row">' + U.field('Цена от, ₽', U.input('min_price', r.min_price == null ? '' : r.min_price, ' type="number" min="0"')) + U.field('до, ₽', U.input('max_price', r.max_price == null ? '' : r.max_price, ' type="number" min="0"')) + '</div><p class="field__hint">Цена до скидки. Скидка «на всё» — цена от 0.</p></div></div></section>' +
      '<div class="editor__actions"><button class="btn btn--ink" type="submit">Сохранить</button>' + (r.id ? '<button class="linkbtn linkbtn--danger" type="button" data-delete>Удалить скидку</button>' : '') + '</div></form>';
    var main = U.mount(html), form = main.querySelector('[data-form]');
    function body() {
      var v = U.values(form), scope = {};
      SCOPE.forEach(function (s) { scope[s[0]] = Array.prototype.map.call(form.querySelectorAll('[name="scope_' + s[0] + '"]:checked'), function (x) { return x.value; }); });
      scope.art = v.scope_art.split(/[\s,;]+/).filter(Boolean);
      if (r.scope.id) scope.id = r.scope.id;
      return { id: r.id, name: v.name, percent: Number(v.percent), priority: Number(v.priority), starts: v.starts, ends: v.ends, active: !!v.active, note: v.note, min_price: v.min_price === '' ? null : Number(v.min_price), max_price: v.max_price === '' ? null : Number(v.max_price), scope: scope };
    }
    var original = JSON.stringify(body());
    U.guard = function (silent) { var dirty = JSON.stringify(body()) !== original; return !dirty || (!silent && window.confirm('Изменения в скидке не сохранены. Уйти без сохранения?')); };
    main.querySelector('[data-preview-go]').addEventListener('click', function () {
      var box = main.querySelector('[data-preview]'); box.innerHTML = '<p class="a-muted">Считаем…</p>';
      var b = body(); if (!b.name) b.name = 'Проверка';
      api('/discounts/preview', { body: b }).then(function (p) {
        box.innerHTML = '<p><b>' + p.models + '</b> карточек, <b>' + p.offers + '</b> экземпляров.' + (p.beaten ? ' У ' + p.beaten + ' карточек действует другое правило с бóльшим приоритетом.' : '') + '</p>' +
          (p.sample.length ? '<ul class="a-mini-list">' + p.sample.map(function (s) { return '<li>' + esc(s.n) + ' · арт. ' + esc(s.art) + ' · <s>' + money(s.base) + '</s> → <b>' + money(s.price) + '</b>' + (s.beaten ? ' <small>(перекрыто)</small>' : '') + '</li>'; }).join('') + '</ul>' : '<p class="a-muted">Под условия ничего не попало.</p>');
      }).catch(function (e) { box.innerHTML = ''; fail(e); });
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault(); var btn = form.querySelector('[type="submit"]'); btn.disabled = true;
      api('/discounts/save', { body: body() }).then(function () { original = JSON.stringify(body()); toast('Скидка сохранена'); U.go('discounts'); }).catch(function (err) { btn.disabled = false; fail(err); });
    });
    var del = main.querySelector('[data-delete]');
    if (del) del.addEventListener('click', function () { U.confirm('Удалить скидку?', 'Её нельзя будет восстановить. Чтобы временно остановить скидку, снимите галочку «Скидка включена».', function () { return api('/discounts/delete', { body: { id: r.id } }).then(function () { original = JSON.stringify(body()); toast('Скидка удалена'); U.go('discounts'); }); }, 'Удалить'); });
  }
})();
