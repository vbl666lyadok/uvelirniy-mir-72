/* Админ-панель: главная, новости и статьи, страницы, салоны, SEO; сотрудники, журнал, настройки. */
(function () {
  'use strict';
  var U = window.UMA, esc = U.esc, money = U.money, date = U.date, api = U.api, fail = U.fail, toast = U.toast;
  function head(title, text, actions) { return '<div class="admin-head"><div><h1>' + title + '</h1>' + (text ? '<p>' + text + '</p>' : '') + '</div>' + (actions || '') + '</div>'; }

  // ---------- Главная ----------
  U.register('home', { title: 'Главная страница', render: function () {
    api('/home').then(function draw(d) {
      var blocks = d.blocks.slice(), picks = d.picks.slice();
      function blocksHtml() { return blocks.map(function (b, i) { return '<li class="a-block' + (b.visible ? '' : ' is-off') + '"><span class="a-block__n">' + (i + 1) + '</span><b>' + esc(b.title) + '</b>' + (b.key === 'hero' ? ' <a href="#banners">баннеры: ' + d.banners + ' включено</a>' : '') + (b.key === 'news' ? ' <a href="#articles">материалы</a>' : '') + '<span class="a-block__btns"><button class="iconbtn-sm" type="button" data-up="' + i + '"' + (i ? '' : ' disabled') + ' aria-label="Выше">↑</button><button class="iconbtn-sm" type="button" data-down="' + i + '"' + (i < blocks.length - 1 ? '' : ' disabled') + ' aria-label="Ниже">↓</button>' + U.check('visible_' + i, b.visible, 'показывать') + '</span></li>'; }).join(''); }
      function picksHtml() { return picks.length ? picks.map(function (p) { return '<li>' + (p.img ? '<img src="' + esc(p.img) + '" alt="">' : '') + '<span>' + esc(p.n) + '</span></li>'; }).join('') : '<li class="a-muted">Не выбрано — показываются первые украшения в наличии.</li>'; }
      var html = head('Главная страница', 'Порядок и видимость блоков, подборка «Выбрали для вас». Баннеры слайдера — в разделе «Баннеры».', '<a class="btn btn--line" href="/" target="_blank" rel="noopener">Открыть главную ↗</a>') +
        '<div class="a-grid-2"><section class="a-panel"><h2>Блоки</h2><ol class="a-blocks" data-blocks>' + blocksHtml() + '</ol></section>' +
        '<section class="a-panel"><h2>«Выбрали для вас»</h2><p class="field__hint">До 8 украшений в нужном порядке.</p><ol class="a-picks" data-picks>' + picksHtml() + '</ol><button class="btn btn--line btn--sm" type="button" data-pick>Выбрать украшения</button></section></div>' +
        '<div class="editor__actions"><button class="btn btn--ink" type="button" data-save>Сохранить главную</button></div>';
      var main = U.mount(html), list = main.querySelector('[data-blocks]');
      list.addEventListener('click', function (e) {
        var up = e.target.closest('[data-up]'), down = e.target.closest('[data-down]');
        if (up) { var i = Number(up.dataset.up); blocks.splice(i - 1, 0, blocks.splice(i, 1)[0]); list.innerHTML = blocksHtml(); }
        if (down) { var j = Number(down.dataset.down); blocks.splice(j + 1, 0, blocks.splice(j, 1)[0]); list.innerHTML = blocksHtml(); }
      });
      list.addEventListener('change', function (e) { var m = /^visible_(\d+)$/.exec(e.target.name || ''); if (m) { blocks[Number(m[1])].visible = e.target.checked; e.target.closest('li').classList.toggle('is-off', !e.target.checked); } });
      main.querySelector('[data-pick]').addEventListener('click', function () { U.productPicker('Выбрали для вас', picks, 8, function (l) { picks = l; main.querySelector('[data-picks]').innerHTML = picksHtml(); }); });
      main.querySelector('[data-save]').addEventListener('click', function () {
        api('/home/save', { body: { blocks: blocks.map(function (b) { return { key: b.key, visible: b.visible }; }), picks: picks.map(function (p) { return p.id; }) } }).then(function (r) { toast('Главная сохранена'); draw(r); }).catch(fail);
      });
    }).catch(fail);
  } });

  // ---------- Новости, статьи, акции ----------
  var TYPES = { news: 'Новость', blog: 'Статья', promo: 'Акция' };
  U.register('articles', { title: 'Новости и статьи', render: function (args) {
    if (args[0]) return editArticle(args[0]);
    var type = '';
    function load() {
      api('/articles/list', { query: { type: type } }).then(function (d) {
        var html = head('Новости и статьи', 'Новости, статьи блога и страницы акций. Опубликованные материалы появляются на странице «Новости и статьи» и в блоке на главной.', '<a class="btn btn--ink" href="#articles/new">Новый материал</a>') +
          '<div class="a-tabs">' + [['', 'Все']].concat(Object.keys(TYPES).map(function (k) { return [k, TYPES[k]]; })).map(function (t) { return '<button type="button" data-type="' + t[0] + '"' + (type === t[0] ? ' aria-pressed="true"' : '') + '>' + t[1] + '</button>'; }).join('') + '</div>' +
          (d.articles.length ? '<table class="a-table a-table--click"><thead><tr><th></th><th>Заголовок</th><th>Тип</th><th>Статус</th><th>Изменён</th></tr></thead><tbody>' + d.articles.map(function (a) {
            var planned = a.status === 'published' && a.publish_at && a.publish_at > d.today;
            return '<tr data-id="' + esc(a.id) + '"><td>' + (a.cover ? '<img class="a-thumb" src="' + esc(a.cover.charAt(0) === '/' ? a.cover : '/' + a.cover) + '" alt="">' : '') + '</td><td><a href="#articles/' + esc(a.id) + '">' + esc(a.title) + '</a><br><small>/news-' + esc(a.slug) + '.html</small></td><td>' + TYPES[a.type] + '</td><td><span class="chip chip--' + (a.status === 'draft' ? 'off' : planned ? 'planned' : 'live') + '">' + (a.status === 'draft' ? 'Черновик' : planned ? 'С ' + U.day(a.publish_at) : 'Опубликован') + '</span></td><td>' + date(a.updated) + '</td></tr>';
          }).join('') + '</tbody></table>' : '<div class="admin-empty"><p>Материалов нет.</p></div>');
        var main = U.mount(html);
        main.querySelectorAll('[data-type]').forEach(function (b) { b.addEventListener('click', function () { type = b.dataset.type; load(); }); });
        main.querySelectorAll('tr[data-id]').forEach(function (tr) { tr.addEventListener('click', function (e) { if (!e.target.closest('a')) location.hash = 'articles/' + tr.dataset.id; }); });
      }).catch(fail);
    }
    load();
  } });
  function editArticle(id) {
    Promise.all([id === 'new' ? Promise.resolve({ article: null }) : api('/articles/get', { query: { id: id } }), api('/articles/list')]).then(function (res) {
      var a = res[0].article || { id: '', type: 'news', title: '', slug: '', kicker: '', lead: '', cover: '', body: '', status: 'draft', publish_at: '', period: '', discount_id: '', show_home: 1, seo_title: '', seo_description: '' };
      var cover = a.cover ? (a.cover.charAt(0) === '/' ? a.cover : '/' + a.cover) : '';
      var html = '<a class="admin-back" href="#articles">← Все материалы</a>' + head(a.id ? 'Материал' : 'Новый материал', a.id && a.status === 'published' ? '<a href="/news-' + esc(a.slug) + '.html" target="_blank" rel="noopener">Открыть на сайте ↗</a>' : '') +
        '<form data-form class="a-article"><div class="a-grid-2"><section class="a-panel"><h2>Основное</h2>' + U.field('Тип', U.select('type', Object.keys(TYPES).map(function (k) { return [k, TYPES[k]]; }), a.type)) + U.field('Заголовок', U.input('title', a.title, ' maxlength="160" required')) +
        U.field('Подпись над заголовком <small>— необязательно</small>', U.input('kicker', a.kicker, ' maxlength="80"'), 'Например: «отгадай код — забери подарок».') + U.field('Короткое описание для карточки <small>— необязательно</small>', U.textarea('lead', a.lead, ' rows="3" maxlength="400"'), 'Пусто — первые строки текста.') +
        U.field('Срок акции <small>— необязательно</small>', U.input('period', a.period, ' maxlength="120" placeholder="С 1 по 31 декабря 2026"')) +
        U.field('Связанная скидка <small>— необязательно</small>', U.select('discount_id', [['', 'Нет']].concat(res[1].discounts.map(function (x) { return [x.id, x.name]; })), a.discount_id)) + '</section>' +
        '<section class="a-panel"><h2>Публикация</h2>' + U.field('Статус', U.select('status', [['draft', 'Черновик — не виден на сайте'], ['published', 'Опубликован']], a.status)) + U.field('Дата публикации <small>— необязательно</small>', U.input('publish_at', a.publish_at, ' type="date"'), 'Если дата в будущем, материал появится сам в этот день.') +
        U.check('show_home', !!a.show_home, 'Показывать в блоке на главной') + U.imageField('cover', cover, 'Обложка', 'Горизонтальная или квадратная, от 1200 px. Баннеры с надписями показываются целиком.') +
        U.field('Адрес страницы <small>— необязательно</small>', U.input('slug', a.slug, ' maxlength="80" placeholder="vzlom-seyfa"'), 'Латиницей. Пусто — из заголовка. Страница: /news-адрес.html') +
        U.field('Заголовок для поисковиков', U.input('seo_title', a.seo_title, ' maxlength="160"')) + U.field('Описание для поисковиков', U.textarea('seo_description', a.seo_description, ' rows="2" maxlength="300"')) + '</section></div>' +
        '<section class="a-panel"><h2>Текст</h2>' + U.editor('body', a.body, { height: 360 }) + '</section>' +
        '<div class="editor__actions"><button class="btn btn--ink" type="submit">Сохранить</button>' + (a.id ? '<button class="linkbtn linkbtn--danger" type="button" data-delete>Удалить</button>' : '') + '</div></form>';
      var main = U.mount(html), form = main.querySelector('[data-form]');
      U.bindEditors(main); U.bindImages(main);
      function body() { var v = U.values(form); v.body = U.editorValue(main, 'body'); v.id = a.id; return v; }
      var original = JSON.stringify(body());
      U.guard = function (silent) { var dirty = JSON.stringify(body()) !== original; return !dirty || (!silent && window.confirm('Изменения не сохранены. Уйти без сохранения?')); };
      form.addEventListener('submit', function (e) {
        e.preventDefault(); var btn = form.querySelector('[type="submit"]'); btn.disabled = true;
        api('/articles/save', { body: body() }).then(function (r) { original = JSON.stringify(body()); toast(r.article.status === 'published' ? 'Опубликовано' : 'Черновик сохранён'); location.hash = 'articles/' + r.article.id; if (r.article.id === a.id) editArticle(a.id); }).catch(function (err) { btn.disabled = false; fail(err); });
      });
      var del = main.querySelector('[data-delete]');
      if (del) del.addEventListener('click', function () { U.confirm('Удалить материал?', 'Страница пропадёт с сайта. Восстановить её будет нельзя. Чтобы скрыть временно, сделайте материал черновиком.', function () { return api('/articles/delete', { body: { id: a.id } }).then(function () { original = JSON.stringify(body()); toast('Материал удалён'); U.go('articles'); }); }, 'Удалить'); });
    }).catch(fail);
  }

  // ---------- Страницы ----------
  U.register('pages', { title: 'Страницы', render: function (args) {
    if (args[0]) return editPage(args[0]);
    api('/pages/list').then(function (d) {
      var html = head('Информационные страницы', 'Тексты страниц для покупателей. Пока страница не изменена, показывается исходный текст с оформлением карточками; после правки — текст из визуального редактора.') +
        '<table class="a-table a-table--click"><thead><tr><th>Страница</th><th>Адрес</th><th>Состояние</th></tr></thead><tbody>' + d.pages.map(function (p) { return '<tr data-key="' + esc(p.key) + '"><td><a href="#pages/' + esc(p.key) + '">' + esc(p.title) + '</a></td><td>/' + esc(p.key) + '.html</td><td>' + (p.edited ? 'Изменена ' + date(p.updated) : '<span class="a-muted">Исходный текст</span>') + '</td></tr>'; }).join('') + '</tbody></table>';
      var main = U.mount(html);
      main.querySelectorAll('tr[data-key]').forEach(function (tr) { tr.addEventListener('click', function (e) { if (!e.target.closest('a')) location.hash = 'pages/' + tr.dataset.key; }); });
    }).catch(fail);
  } });
  function editPage(key) {
    api('/pages/get', { query: { key: key } }).then(function (d) {
      var p = d.page;
      var html = '<a class="admin-back" href="#pages">← Все страницы</a>' + head(esc(d.name), '<a href="/' + esc(key) + '.html" target="_blank" rel="noopener">Открыть на сайте ↗</a>' + (d.edited ? '' : ' · Сейчас показывается исходный текст. После сохранения карточки и таблицы станут обычным текстом.')) +
        '<form data-form><section class="a-panel">' + U.field('Заголовок', U.input('title', p.title, ' maxlength="160" required')) + U.field('Подзаголовок', U.textarea('lede', p.lede, ' rows="2" maxlength="400"')) + U.editor('body', p.body, { height: 420 }) + '</section>' +
        '<section class="a-panel"><h2>Поисковики</h2>' + U.field('Заголовок страницы', U.input('seo_title', p.seo_title, ' maxlength="160"')) + U.field('Описание', U.textarea('seo_description', p.seo_description, ' rows="2" maxlength="300"')) + '</section>' +
        '<div class="editor__actions"><button class="btn btn--ink" type="submit">Сохранить страницу</button>' + (d.edited ? '<button class="linkbtn linkbtn--danger" type="button" data-reset>Вернуть исходный текст</button>' : '') + '</div></form>';
      var main = U.mount(html), form = main.querySelector('[data-form]');
      U.bindEditors(main);
      function body() { var v = U.values(form); v.body = U.editorValue(main, 'body'); v.key = key; return v; }
      var original = JSON.stringify(body());
      U.guard = function (silent) { var dirty = JSON.stringify(body()) !== original; return !dirty || (!silent && window.confirm('Изменения не сохранены. Уйти без сохранения?')); };
      form.addEventListener('submit', function (e) { e.preventDefault(); api('/pages/save', { body: body() }).then(function () { original = JSON.stringify(body()); toast('Страница сохранена'); editPage(key); }).catch(fail); });
      var reset = main.querySelector('[data-reset]');
      if (reset) reset.addEventListener('click', function () { U.confirm('Вернуть исходный текст?', 'Ваши правки этой страницы будут удалены.', function () { return api('/pages/reset', { body: { key: key } }).then(function () { original = ''; U.guard = null; toast('Исходный текст возвращён'); editPage(key); }); }, 'Вернуть'); });
    }).catch(fail);
  }

  // ---------- Салоны ----------
  U.register('salons', { title: 'Салоны', render: function () {
    api('/salons').then(function (d) {
      var html = head('Салоны', 'Адреса, телефоны и часы работы для страницы «Наши салоны» и оформления заказа. Наличие по салонам приходит из 1С — салон связан со складом 1С.') +
        '<div class="a-salons">' + d.salons.map(function (s) {
          return '<form class="a-panel a-salon" data-id="' + esc(s.id) + '"><h2>' + esc(s.name) + '</h2><p class="field__hint">Склад в 1С: ' + esc(s.warehouse) + '</p>' +
            U.field('Название', U.input('name', s.name, ' maxlength="80"')) + U.field('Подпись', U.input('note', s.note, ' maxlength="200"'), 'Например: «Студия обручальных колец».') + U.field('Адрес', U.input('address', s.address, ' maxlength="200"')) +
            '<div class="editor__row">' + U.field('Телефон', U.input('phone', s.phone, ' maxlength="40"')) + U.field('Часы работы', U.input('hours', s.hours, ' maxlength="200"')) + '</div>' +
            U.imageField('photo', s.photo, 'Фото') + '<div class="editor__row">' + U.check('pickup', !!s.pickup, 'Доступен самовывоз') + U.field('Порядок', U.input('position', s.position, ' type="number" min="0" max="100"')) + '</div>' +
            '<button class="btn btn--ink btn--sm" type="submit">Сохранить</button></form>';
        }).join('') + '</div>';
      var main = U.mount(html); U.bindImages(main);
      main.querySelectorAll('form[data-id]').forEach(function (form) { form.addEventListener('submit', function (e) { e.preventDefault(); var v = U.values(form); v.id = form.dataset.id; v.position = Number(v.position || 0); api('/salons/save', { body: v }).then(function () { toast('Салон сохранён'); }).catch(fail); }); });
    }).catch(fail);
  } });

  // ---------- SEO ----------
  U.register('seo', { title: 'SEO', render: function () {
    Promise.all([api('/seo'), api('/redirects')]).then(function (res) {
      var s = res[0].seo, r = res[1];
      var html = head('SEO', 'Шаблоны заголовков, robots.txt, карта сайта и перенаправления со старых адресов.', '<a class="btn btn--line" href="/sitemap.xml" target="_blank" rel="noopener">sitemap.xml ↗</a>') +
        '<form data-seo class="a-grid-2"><section class="a-panel"><h2>Шаблоны</h2><p class="field__hint">Подстановки: {name} — название, {metal} — металл, {price} — цена, {article} — артикул, {category} — раздел, {count} — число украшений. Для отдельной карточки или раздела можно задать свой текст там же.</p>' +
        U.field('Заголовок карточки', U.input('product_title', s.product_title, ' maxlength="300"')) + U.field('Описание карточки', U.textarea('product_description', s.product_description, ' rows="2" maxlength="300"')) +
        U.field('Заголовок раздела', U.input('category_title', s.category_title, ' maxlength="300"')) + U.field('Описание раздела', U.textarea('category_description', s.category_description, ' rows="2" maxlength="300"')) + '</section>' +
        '<section class="a-panel"><h2>robots.txt</h2>' + U.textarea('robots', s.robots, ' rows="10" maxlength="5000" spellcheck="false"') + '<p class="field__hint">{site} заменяется адресом сайта. Админка и личные страницы закрыты всегда.</p><button class="btn btn--ink btn--sm" type="submit">Сохранить SEO</button></section></form>' +
        '<section class="a-panel"><h2>Перенаправления (301) · ' + r.total + '</h2><p class="field__hint">Старые адреса сайта на Битриксе ведут на новые страницы — так сохраняются позиции в поиске.</p>' +
        '<form class="a-inline-form" data-redirect>' + U.input('source', '', ' placeholder="/catalog/koltsa/"') + U.input('target', '', ' placeholder="/catalog.html?c=Кольца"') + '<button class="btn btn--line btn--sm" type="submit">Добавить</button><button class="linkbtn" type="button" data-import>Загрузить списком</button></form>' +
        (r.redirects.length ? '<table class="a-table"><thead><tr><th>Старый адрес</th><th>Новый адрес</th><th class="num">Переходов</th><th></th></tr></thead><tbody>' + r.redirects.map(function (x) { return '<tr><td>' + esc(x.source) + '</td><td>' + esc(x.target) + '</td><td class="num">' + x.hits + '</td><td><button class="linkbtn linkbtn--danger" type="button" data-del="' + esc(x.source) + '">Удалить</button></td></tr>'; }).join('') + '</tbody></table>' : '<p class="a-muted">Перенаправлений пока нет.</p>') + '</section>';
      var main = U.mount(html);
      main.querySelector('[data-seo]').addEventListener('submit', function (e) { e.preventDefault(); api('/seo/save', { body: U.values(e.target) }).then(function () { toast('SEO сохранено'); }).catch(fail); });
      main.querySelector('[data-redirect]').addEventListener('submit', function (e) { e.preventDefault(); api('/redirects/save', { body: U.values(e.target) }).then(function () { toast('Перенаправление добавлено'); U.go('seo'); }).catch(fail); });
      main.querySelectorAll('[data-del]').forEach(function (b) { b.addEventListener('click', function () { api('/redirects/delete', { body: { source: b.dataset.del } }).then(function () { toast('Удалено'); U.go('seo'); }).catch(fail); }); });
      main.querySelector('[data-import]').addEventListener('click', function () {
        U.dialog('Загрузить перенаправления', U.field('Список', U.textarea('csv', '', ' rows="12" spellcheck="false" placeholder="/catalog/koltsa/;/catalog.html?c=Кольца"'), 'По строке на адрес: старый и новый через точку с запятой, запятую или табуляцию. Можно вставить два столбца из Excel.'), function (v) {
          return api('/redirects/import', { body: { csv: v.csv } }).then(function (res2) { toast('Добавлено: ' + res2.added + (res2.problems.length ? ', с ошибками: ' + res2.problems.length : '')); if (res2.problems.length) window.alert(res2.problems.join('\n')); U.go('seo'); });
        }, { wide: true, submit: 'Загрузить' });
      });
    }).catch(fail);
  } });

  // ---------- Сотрудники ----------
  U.register('staff', { title: 'Сотрудники', render: function () {
    api('/staff').then(function draw(d) {
      var roles = Object.keys(d.roles).map(function (k) { return [k, d.roles[k]]; });
      var html = head('Сотрудники и права', 'Администратор — все разделы. Менеджер заказов — заказы, заявки, покупатели, отчёты. Контент-менеджер — главная, баннеры, статьи, страницы, салоны, товары, скидки, SEO.', '<button class="btn btn--ink" type="button" data-new>Добавить сотрудника</button>') +
        '<table class="a-table"><thead><tr><th>Логин</th><th>Имя</th><th>Роль</th><th>Последний вход</th><th>Состояние</th><th></th></tr></thead><tbody>' + d.staff.map(function (s, i) { return '<tr><td>' + esc(s.login) + (s.login === d.me ? ' <small>это вы</small>' : '') + '</td><td>' + esc(s.name || '—') + '</td><td>' + esc(d.roles[s.role] || s.role) + '</td><td>' + (s.lastLogin ? date(s.lastLogin) : '—') + '</td><td>' + (s.active ? (s.defaultPassword ? 'Временный пароль' : 'Активен') : '<span class="a-muted">Отключён</span>') + '</td><td class="a-actions"><button class="linkbtn" type="button" data-edit="' + i + '">Изменить</button>' + (s.login === d.me ? '' : '<button class="linkbtn linkbtn--danger" type="button" data-del="' + esc(s.login) + '">Удалить</button>') + '</td></tr>'; }).join('') + '</tbody></table>';
      var main = U.mount(html);
      function edit(s) {
        var isNew = !s;
        s = s || { login: '', name: '', role: 'manager', active: true };
        U.dialog(isNew ? 'Новый сотрудник' : 'Сотрудник ' + s.login, (isNew ? U.field('Логин', U.input('login', '', ' maxlength="40" autocapitalize="none" spellcheck="false"'), 'Латиницей, от 3 символов.') : '<input type="hidden" name="login" value="' + esc(s.login) + '">') +
          U.field('Имя', U.input('name', s.name, ' maxlength="80"')) + U.field('Роль', U.select('role', roles, s.role)) + U.check('active', s.active, 'Может входить в админку') +
          U.field(isNew ? 'Пароль' : 'Новый пароль <small>— если нужно сменить</small>', '<input class="input" type="password" name="password" autocomplete="new-password">', 'Не короче 10 символов. Передайте его сотруднику лично.'), function (v) {
          return api('/staff/save', { body: Object.assign(v, { create: isNew }) }).then(function (r) { toast('Сохранено'); draw(r); });
        });
      }
      main.querySelector('[data-new]').addEventListener('click', function () { edit(null); });
      main.querySelectorAll('[data-edit]').forEach(function (b) { b.addEventListener('click', function () { edit(d.staff[Number(b.dataset.edit)]); }); });
      main.querySelectorAll('[data-del]').forEach(function (b) { b.addEventListener('click', function () { U.confirm('Удалить сотрудника ' + b.dataset.del + '?', 'Он больше не сможет войти. Записи в журнале сохранятся.', function () { return api('/staff/delete', { body: { login: b.dataset.del } }).then(function (r) { toast('Удалено'); draw(r); }); }, 'Удалить'); }); });
    }).catch(fail);
  } });

  // ---------- Журнал ----------
  var SECTIONS = { orders: 'Заказы', leads: 'Заявки', customers: 'Покупатели', catalog: 'Товары', discounts: 'Скидки', home: 'Главная', articles: 'Статьи', pages: 'Страницы', salons: 'Салоны', seo: 'SEO', staff: 'Сотрудники', settings: 'Настройки', media: 'Фото' };
  U.register('audit', { title: 'Журнал действий', render: function () {
    var f = { login: '', section: '', page: 1 };
    function load() {
      api('/audit', { query: f }).then(function (d) {
        var html = head('Журнал действий', 'Кто, когда и что изменил в админке.') + '<form class="a-filters" data-filters>' + U.select('login', [['', 'Все сотрудники']].concat(d.logins), f.login) + U.select('section', [['', 'Все разделы']].concat(Object.keys(SECTIONS).map(function (k) { return [k, SECTIONS[k]]; })), f.section) + '<button class="btn btn--ink btn--sm" type="submit">Показать</button></form>' +
          '<table class="a-table"><thead><tr><th>Когда</th><th>Кто</th><th>Раздел</th><th>Действие</th><th>Подробности</th></tr></thead><tbody>' + d.entries.map(function (e) { return '<tr><td>' + date(e.at) + '</td><td>' + esc(e.login) + '</td><td>' + esc(SECTIONS[e.section] || e.section) + '</td><td>' + esc(e.action) + (e.target ? '<br><small>' + esc(e.target) + '</small>' : '') + '</td><td>' + esc(e.details) + '</td></tr>'; }).join('') + '</tbody></table>' + U.pager(d.total, d.page, d.pageSize);
        var main = U.mount(html);
        main.querySelector('[data-filters]').addEventListener('submit', function (e) { e.preventDefault(); Object.assign(f, U.values(e.target), { page: 1 }); load(); });
        U.bindPager(main, function (p) { f.page = p; load(); });
      }).catch(fail);
    }
    load();
  } });

  // ---------- Настройки ----------
  U.register('settings', { title: 'Настройки', render: function () {
    api('/settings').then(function (d) {
      var s = d.settings;
      var html = head('Настройки магазина') + '<form data-form><div class="a-grid-2">' +
        '<section class="a-panel"><h2>Магазин</h2>' + U.field('Название', U.input('store.name', s.store.name)) + U.field('Телефон', U.input('store.phone', s.store.phone)) + U.field('Почта', U.input('store.email', s.store.email)) + U.field('Город', U.input('store.city', s.store.city)) + '</section>' +
        '<section class="a-panel"><h2>Уведомления сотрудникам</h2>' + U.field('О новых заказах — на почту', U.textarea('notify_order', s.notify_order.join('\n'), ' rows="3"'), 'До 5 адресов, по одному в строке.') + U.field('О заявках с сайта — на почту', U.textarea('notify_lead', s.notify_lead.join('\n'), ' rows="3"')) +
        '<p class="field__hint">Письма сейчас ' + (d.mailMode === 'smtp' ? 'отправляются через почтовый сервер.' : 'складываются в файлы на сервере: настоящая почта ещё не подключена.') + '</p></section>' +
        '<section class="a-panel"><h2>Получение</h2>' + U.check('delivery.pickup', s.delivery.pickup, 'Самовывоз из салона') + U.check('delivery.courier', s.delivery.courier, 'Курьер по Тюмени') +
        '<div class="editor__row">' + U.field('Стоимость курьера, ₽', U.input('delivery.courier_price', s.delivery.courier_price, ' type="number" min="0"'), '0 — стоимость согласует менеджер.') + U.field('Бесплатно от, ₽', U.input('delivery.free_from', s.delivery.free_from, ' type="number" min="0"'), '0 — без бесплатной доставки.') + '</div>' + U.field('Пояснение к курьерской доставке', U.input('delivery.courier_note', s.delivery.courier_note, ' maxlength="300"')) + '</section>' +
        '<section class="a-panel"><h2>Оплата</h2>' + U.check('payment.online', s.payment.online, 'Онлайн: карта, СБП, SberPay') + U.check('payment.on_receipt', s.payment.on_receipt, 'При получении') + '<p class="field__hint">ЮKassa: ' + (d.yookassa ? 'подключена' : 'ещё не подключена — кнопка оплаты на сайте пока показывает, что ссылку пришлёт менеджер') + '. Ключи магазина хранятся на сервере и здесь не показываются.</p></section>' +
        '<section class="a-panel"><h2>Письмо покупателю о заказе</h2>' + U.field('Первый абзац', U.textarea('mail.order_intro', s.mail.order_intro, ' rows="3" maxlength="500"')) + '</section>' +
        '<section class="a-panel"><h2>Юридические документы</h2><div class="editor__row">' + U.field('Версия политики', U.input('legal.privacy_version', s.legal.privacy_version, ' maxlength="20"')) + U.field('Версия условий заказа', U.input('legal.terms_version', s.legal.terms_version, ' maxlength="20"')) + '</div><p class="field__hint">При изменении текстов на страницах «Политика» и «Условия» укажите новую дату: она сохраняется вместе с согласием покупателя.</p></section>' +
        '</div><div class="editor__actions"><button class="btn btn--ink" type="submit">Сохранить настройки</button></div></form>';
      var main = U.mount(html);
      main.querySelector('[data-form]').addEventListener('submit', function (e) {
        e.preventDefault(); var v = U.values(e.target), body = {};
        Object.keys(v).forEach(function (k) { var parts = k.split('.'); if (parts.length === 2) { body[parts[0]] = body[parts[0]] || {}; body[parts[0]][parts[1]] = v[k]; } else body[k] = v[k]; });
        api('/settings/save', { body: body }).then(function () { toast('Настройки сохранены'); }).catch(fail);
      });
    }).catch(fail);
  } });
})();
