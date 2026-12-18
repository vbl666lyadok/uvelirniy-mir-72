/* Админ-панель: рабочий стол, заказы, заявки, покупатели, отчёты. */
(function () {
  'use strict';
  var U = window.UMA, esc = U.esc, money = U.money, date = U.date, api = U.api, fail = U.fail, toast = U.toast;
  var STATUS = { 'new': 'Новый', confirmed: 'Подтверждён', paid: 'Оплачен', ready: 'Готов к выдаче', courier: 'Передан курьеру', done: 'Выдан', cancelled: 'Отменён' };
  var PAY = { online: 'Онлайн', 'on-receipt': 'При получении', consult: 'Согласует менеджер' };
  var DELIVERY = { pickup: 'Самовывоз', courier: 'Курьер', consult: 'Согласует менеджер' };
  function chip(status) { return '<span class="a-status a-status--' + esc(status) + '">' + esc(STATUS[status] || status) + '</span>'; }
  function head(title, text, actions) { return '<div class="admin-head"><div><h1>' + title + '</h1>' + (text ? '<p>' + text + '</p>' : '') + '</div>' + (actions || '') + '</div>'; }
  function salonName(s) { return /бручальн/i.test(s || '') ? 'Ленина, 81' : String(s || '').replace(/\/\d+$/, ''); }

  // ---------- Рабочий стол ----------
  U.register('dashboard', { title: 'Рабочий стол', render: function () {
    api('/dashboard').then(function (d) {
      var cards = [];
      if (d.newOrders != null) {
        cards.push(['Новые заказы', d.newOrders, '#orders?status=new&kind=cart'], ['Заявки «в 1 клик»', d.newClicks, '#orders?status=new&kind=one-click'], ['Ждут онлайн-оплаты', d.awaitingPayment, '#orders?payStatus=pending'], ['Новые заявки с сайта', d.newLeads, '#leads?status=new']);
      }
      var html = head('Рабочий стол', 'Что требует внимания сейчас.') + '<div class="a-cards">' + cards.map(function (c) { return '<a class="a-card' + (c[1] ? ' is-hot' : '') + '" href="' + c[2] + '"><span>' + c[0] + '</span><b>' + c[1] + '</b></a>'; }).join('') + '</div>';
      if (d.today) html += '<div class="a-cards a-cards--2"><div class="a-card a-card--plain"><span>Продажи сегодня</span><b>' + money(d.today.sum) + '</b><small>' + d.today.count + ' заказов</small></div><div class="a-card a-card--plain"><span>За 7 дней</span><b>' + money(d.week.sum) + '</b><small>' + d.week.count + ' заказов</small></div></div>';
      if (d.latest && d.latest.length) html += '<section class="a-panel"><h2>Последние заказы</h2><table class="a-table"><thead><tr><th>Заказ</th><th>Дата</th><th>Покупатель</th><th>Статус</th><th class="num">Сумма</th></tr></thead><tbody>' + d.latest.map(function (o) { return '<tr data-href="#orders/' + esc(o.number) + '"><td><a href="#orders/' + esc(o.number) + '">' + esc(o.number) + '</a>' + (o.kind === 'one-click' ? ' <small>в 1 клик</small>' : '') + '</td><td>' + date(o.created) + '</td><td>' + esc(o.name) + '</td><td>' + chip(o.status) + '</td><td class="num">' + money(o.amount) + '</td></tr>'; }).join('') + '</tbody></table></section>';
      var c = d.catalog || {};
      var issues = [];
      if (d.defaultPassword) issues.push('Стоит временный пароль администратора — смените его.');
      if (d.mailFailed) issues.push('Не отправлено писем: ' + d.mailFailed + '. Проверьте настройки почты сервера.');
      html += '<section class="a-panel"><h2>Состояние сайта</h2><dl class="a-facts"><div><dt>Выгрузка из 1С</dt><dd>' + esc(c.snapshot ? c.snapshot.replace('T', ' ').slice(0, 16) : '—') + '</dd></div><div><dt>Каталог обновлён на сайте</dt><dd>' + date(c.published) + '</dd></div>' +
        '<div><dt>Карточек на сайте</dt><dd>' + (c.cards || 0) + ' · в наличии ' + (c.inStock || 0) + (c.hidden ? ' · скрыто ' + c.hidden : '') + '</dd></div><div><dt>Действующих скидок</dt><dd>' + d.discounts + '</dd></div><div><dt>Опубликовано материалов</dt><dd>' + d.articles + '</dd></div>' +
        (d.mailPending != null ? '<div><dt>Письма в очереди</dt><dd>' + d.mailPending + '</dd></div>' : '') + '</dl>' + (issues.length ? '<ul class="a-issues">' + issues.map(function (i) { return '<li>' + esc(i) + '</li>'; }).join('') + '</ul>' : '') + '</section>';
      var main = U.mount(html);
      main.querySelectorAll('tr[data-href]').forEach(function (tr) { tr.addEventListener('click', function (e) { if (!e.target.closest('a')) location.hash = tr.dataset.href.slice(1); }); });
    }).catch(fail);
  } });

  // ---------- Заказы ----------
  function query() { var q = {}; var s = (location.hash.split('?')[1] || ''); s.split('&').forEach(function (p) { if (!p) return; var kv = p.split('='); q[decodeURIComponent(kv[0])] = decodeURIComponent(kv[1] || ''); }); return q; }
  U.register('orders', { title: 'Заказы', render: function (args) {
    var number = (args[0] || '').split('?')[0];
    if (number) return orderCard(number);
    var f = Object.assign({ status: '', kind: '', payment: '', delivery: '', q: '', from: '', to: '', page: 1, payStatus: '' }, query());
    function load() {
      api('/orders/list', { query: f }).then(function (d) {
        var tabs = [['', 'Все']].concat(Object.keys(STATUS).map(function (k) { return [k, STATUS[k]]; }));
        var html = head('Заказы', 'Заказы и заявки «в 1 клик» с сайта. Нажмите на строку, чтобы открыть заказ.', '<button class="btn btn--line" type="button" data-export>Выгрузить в Excel</button>') +
          '<div class="a-tabs">' + tabs.map(function (t) { var n = t[0] ? (d.counts[t[0]] || 0) : Object.keys(d.counts).reduce(function (a, k) { return a + d.counts[k]; }, 0); return '<button type="button" data-status="' + t[0] + '"' + (f.status === t[0] ? ' aria-pressed="true"' : '') + '>' + t[1] + ' <span>' + n + '</span></button>'; }).join('') + '</div>' +
          '<form class="a-filters" data-filters>' + U.input('q', f.q, ' type="search" placeholder="Номер, телефон, имя, почта, артикул"') + U.select('kind', [['', 'Все типы'], ['cart', 'Корзина'], ['one-click', 'В 1 клик']], f.kind) +
          U.select('payment', [['', 'Любая оплата'], ['online', 'Онлайн'], ['on-receipt', 'При получении']], f.payment) + U.select('delivery', [['', 'Любое получение'], ['pickup', 'Самовывоз'], ['courier', 'Курьер']], f.delivery) +
          '<label class="a-inline">с ' + U.input('from', f.from, ' type="date"') + '</label><label class="a-inline">по ' + U.input('to', f.to, ' type="date"') + '</label><button class="btn btn--ink btn--sm" type="submit">Найти</button></form>' +
          (d.orders.length ? '<table class="a-table a-table--click"><thead><tr><th>Заказ</th><th>Дата</th><th>Покупатель</th><th>Состав</th><th>Получение</th><th>Оплата</th><th>Статус</th><th class="num">Сумма</th></tr></thead><tbody>' + d.orders.map(function (o) {
            return '<tr data-number="' + esc(o.number) + '"><td><a href="#orders/' + esc(o.number) + '">' + esc(o.number) + '</a>' + (o.kind === 'one-click' ? '<br><small>в 1 клик</small>' : '') + '</td><td>' + date(o.created) + '</td><td>' + esc(o.name) + '<br><small>' + esc(o.phone) + '</small></td><td>' + esc(o.firstItem) + (o.items > 1 ? '<br><small>и ещё ' + (o.items - 1) + '</small>' : '') + '</td><td>' + esc(DELIVERY[o.delivery] || o.delivery) + (o.place ? '<br><small>' + esc(o.delivery === 'pickup' ? salonName(o.place) : o.place) + '</small>' : '') + '</td><td>' + esc(PAY[o.payment] || o.payment) + (o.paymentStatus === 'paid' ? '<br><small>оплачен</small>' : o.paymentStatus === 'pending' ? '<br><small>ждёт оплаты</small>' : '') + '</td><td>' + chip(o.status) + (o.manager ? '<br><small>' + esc(o.manager) + '</small>' : '') + '</td><td class="num">' + money(o.amount) + '</td></tr>';
          }).join('') + '</tbody></table>' + U.pager(d.total, d.page, d.pageSize) : '<div class="admin-empty"><p>Заказов по этим условиям нет.</p></div>');
        var main = U.mount(html);
        main.querySelectorAll('[data-status]').forEach(function (b) { b.addEventListener('click', function () { f.status = b.dataset.status; f.page = 1; load(); }); });
        main.querySelector('[data-filters]').addEventListener('submit', function (e) { e.preventDefault(); Object.assign(f, U.values(e.target), { page: 1 }); load(); });
        main.querySelectorAll('tr[data-number]').forEach(function (tr) { tr.addEventListener('click', function (e) { if (!e.target.closest('a')) location.hash = 'orders/' + encodeURIComponent(tr.dataset.number); }); });
        main.querySelector('[data-export]').addEventListener('click', function () { api('/orders/export', { query: f }).then(function (r) { U.download(r.filename, r.csv); }).catch(fail); });
        U.bindPager(main, function (p) { f.page = p; load(); });
      }).catch(fail);
    }
    load();
  } });

  function orderCard(number) {
    api('/orders/get', { query: { number: number } }).then(function (d) { drawOrder(d); }).catch(fail);
  }
  function drawOrder(d) {
    var o = d.order, locked = o.status === 'done' || o.status === 'cancelled';
    var items = o.items.map(function (i, n) {
      var stock = (i.stockNow || i.stockAtOrder || []);
      return '<tr><td><a href="' + esc(i.url) + '" target="_blank" rel="noopener"><img class="a-thumb" src="' + esc(i.image) + '" alt=""></a></td><td><a href="' + esc(i.url) + '" target="_blank" rel="noopener">' + esc(i.name) + '</a><br><small>Арт. ' + esc(i.article) + ' · ' + esc(i.sizeLabel) + '</small>' +
        (stock.length ? '<br><small>Остатки сейчас: ' + o.salons.map(function (s, k) { return esc(salonName(s)) + ' — ' + (stock[k] || 0); }).join(', ') + '</small>' : '') + (i.discount ? '<br><small>Скидка ' + i.discount + '% от ' + money(i.basePrice) + '</small>' : '') +
        (locked ? '' : '<div class="a-actions a-actions--item"><button class="linkbtn" type="button" data-item="price" data-i="' + n + '">Изменить цену</button><button class="linkbtn" type="button" data-item="qty" data-i="' + n + '">Количество</button><button class="linkbtn" type="button" data-item="replace" data-i="' + n + '">Другой экземпляр</button>' + (o.items.length > 1 ? '<button class="linkbtn linkbtn--danger" type="button" data-item="remove" data-i="' + n + '">Убрать</button>' : '') + '</div>') + '</td>' +
        '<td class="num">' + money(i.price) + '</td><td class="num">' + i.qty + '</td><td class="num">' + money(i.price * i.qty) + '</td></tr>';
    }).join('');
    var html = '<a class="admin-back" href="#orders">← Все заказы</a>' + head('Заказ ' + esc(o.number), date(o.created) + ' · ' + (o.kind === 'one-click' ? 'заявка «Купить в 1 клик»' : 'оформлен на сайте') + ' · ' + chip(o.status) + (o.paymentStatus === 'paid' ? ' · <b>оплачен</b>' + (o.paidAt ? ' ' + date(o.paidAt) : '') : ''), '<button class="btn btn--line" type="button" data-print>Печать</button>') +
      '<div class="a-order">' +
      '<section class="a-panel"><h2>Состав</h2><table class="a-table a-table--items"><thead><tr><th></th><th>Украшение</th><th class="num">Цена</th><th class="num">Шт.</th><th class="num">Сумма</th></tr></thead><tbody>' + items + '</tbody>' +
      '<tfoot>' + (o.deliveryFee ? '<tr><td></td><td>Доставка</td><td></td><td></td><td class="num">' + money(o.deliveryFee) + '</td></tr>' : '') + '<tr><td></td><td><b>Итого</b></td><td></td><td></td><td class="num"><b>' + money(o.amount) + '</b></td></tr></tfoot></table>' +
      (locked ? '' : '<button class="btn btn--line btn--sm" type="button" data-item="add">Добавить украшение по артикулу</button>') + '</section>' +
      '<aside class="a-order__side">' +
      '<section class="a-panel"><h2>Статус</h2><form data-status-form class="a-stack">' + U.select('status', Object.keys(STATUS).map(function (k) { return [k, STATUS[k]]; }), o.status) +
      U.field('Причина отмены', U.input('reason', o.cancelReason, ' maxlength="500"'), 'Обязательно при отмене.') + U.field('Сообщение покупателю <small>— необязательно</small>', U.textarea('message', '', ' rows="2" maxlength="1000"')) +
      (o.email ? U.check('notify', true, 'Отправить письмо покупателю на ' + esc(o.email)) : '<p class="field__hint">Почта не указана — сообщите о статусе по телефону.</p>') + '<button class="btn btn--ink btn--sm" type="submit">Сохранить статус</button></form></section>' +
      '<section class="a-panel"><h2>Оплата</h2><p>' + esc(o.payment) + '</p><p>' + (o.paymentStatus === 'paid' ? 'Оплачен' + (o.paidAt ? ' ' + date(o.paidAt) : '') : o.paymentKey === 'online' ? 'Ждёт онлайн-оплаты' : 'Оплата при получении') + '</p>' +
      (o.paymentStatus === 'paid' ? '<button class="linkbtn" type="button" data-unpaid>Снять отметку об оплате</button>' : '<button class="btn btn--line btn--sm" type="button" data-paid>Отметить оплату</button>') + '</section>' +
      '<section class="a-panel"><h2>Покупатель</h2><p><b>' + esc(o.name) + '</b><br><a href="tel:' + esc(o.phone) + '">' + esc(o.phone) + '</a>' + (o.email ? '<br><a href="mailto:' + esc(o.email) + '">' + esc(o.email) + '</a>' : '') + (o.account ? '<br><small>Аккаунт: ' + esc(o.account) + '</small>' : '<br><small>Гость</small>') + '</p>' +
      '<p><b>' + esc(o.delivery) + '</b>' + (o.place ? '<br>' + esc(o.place) : '') + '</p>' + (o.comment ? '<p class="a-quote">' + esc(o.comment) + '</p>' : '') + '</section>' +
      '<section class="a-panel"><h2>Работа с заказом</h2><form data-note-form class="a-stack">' + U.field('Ответственный', U.select('manager', [['', 'Не назначен']].concat(d.staff.map(function (s) { return [s.login, s.name]; })), o.manager)) +
      U.field('Комментарий менеджера', U.textarea('note', o.note, ' rows="3" maxlength="2000"'), 'Виден только сотрудникам.') + '<button class="btn btn--line btn--sm" type="submit">Сохранить</button></form></section>' +
      '<section class="a-panel"><h2>История</h2><ol class="a-history">' + (o.events.map(function (e) { return '<li><b>' + esc(e.action) + '</b>' + (e.details ? ' — ' + esc(e.details) : '') + '<br><small>' + date(e.at) + ' · ' + esc(e.login) + '</small></li>'; }).join('') || '<li class="a-muted">Изменений пока не было</li>') + '<li><b>Заказ создан</b><br><small>' + date(o.created) + ' · согласие ' + esc(o.consent) + '</small></li></ol></section>' +
      '</aside></div>';
    var main = U.mount(html);
    function apply(r) { drawOrder({ order: r.order, statuses: d.statuses, staff: d.staff }); U.refreshBadges(); }
    main.querySelector('[data-status-form]').addEventListener('submit', function (e) {
      e.preventDefault(); var v = U.values(e.target);
      api('/orders/status', { body: { number: o.number, status: v.status, reason: v.reason, message: v.message, notify: !!v.notify } }).then(function (r) { apply(r); toast('Статус сохранён' + (v.notify ? ', письмо поставлено в очередь' : '')); }).catch(fail);
    });
    main.querySelector('[data-note-form]').addEventListener('submit', function (e) {
      e.preventDefault(); var v = U.values(e.target);
      api('/orders/note', { body: { number: o.number, manager: v.manager, note: v.note } }).then(function (r) { apply(r); toast('Сохранено'); }).catch(fail);
    });
    var paid = main.querySelector('[data-paid]'), unpaid = main.querySelector('[data-unpaid]');
    if (paid) paid.addEventListener('click', function () {
      U.dialog('Отметить оплату', U.field('Как оплачено', U.select('method', ['Наличные в салоне', 'Карта в салоне', 'Курьеру', 'Онлайн (ЮKassa)', 'Перевод'], 'Карта в салоне')), function (v) { return api('/orders/paid', { body: { number: o.number, paid: true, method: v.method } }).then(function (r) { apply(r); toast('Оплата отмечена'); }); });
    });
    if (unpaid) unpaid.addEventListener('click', function () { U.confirm('Снять отметку об оплате?', 'Заказ снова будет считаться неоплаченным.', function () { return api('/orders/paid', { body: { number: o.number, paid: false } }).then(apply); }, 'Снять'); });
    main.querySelector('[data-print]').addEventListener('click', function () { window.print(); });
    main.querySelectorAll('[data-item]').forEach(function (b) {
      b.addEventListener('click', function () {
        var action = b.dataset.item, i = Number(b.dataset.i), item = o.items[i];
        var send = function (body) { return api('/orders/items', { body: Object.assign({ number: o.number, action: action, index: i }, body) }).then(function (r) { apply(r); toast('Состав заказа изменён'); }); };
        if (action === 'remove') return U.confirm('Убрать позицию?', item.name, function () { return send({}); }, 'Убрать');
        if (action === 'qty') return U.dialog('Количество', U.field('Штук', U.input('qty', item.qty, ' type="number" min="1" max="10"')), function (v) { return send({ qty: Number(v.qty) }); });
        if (action === 'price') return U.dialog('Изменить цену', U.field('Цена за штуку, ₽', U.input('price', item.price, ' type="number" min="1" step="1"')) + U.field('Причина', U.input('reason', '', ' maxlength="300" placeholder="Например: скидка по карте салона"')), function (v) { return send({ price: Number(v.price), reason: v.reason }); });
        if (action === 'replace') {
          return api('/catalog/get', { query: { id: item.modelId } }).then(function (c) {
            var options = c.variants.filter(function (v) { return v.id !== item.sourceId; }).map(function (v) { return [v.id, (v.size ? 'Размер ' + v.size + ' · ' : '') + (v.weight ? v.weight + ' г · ' : '') + money(v.price) + ' · в наличии ' + v.stock.reduce(function (a, b) { return a + b; }, 0)]; });
            if (!options.length) return toast('Других экземпляров этой модели нет', true);
            U.dialog('Другой экземпляр', U.field('Экземпляр', U.select('sourceId', options, options[0][0])), function (v) { return send({ sourceId: v.sourceId }); });
          }).catch(fail);
        }
        if (action === 'add') return U.dialog('Добавить украшение', U.field('Артикул', U.input('article', '', ' maxlength="60"'), 'Добавится экземпляр в наличии с самой низкой ценой.') + U.field('Причина <small>— необязательно</small>', U.input('reason', '', ' maxlength="300"')), function (v) { return send({ article: v.article, reason: v.reason }); });
      });
    });
  }

  // ---------- Заявки ----------
  U.register('leads', { title: 'Заявки', render: function () {
    var f = Object.assign({ status: '', kind: '', q: '', page: 1 }, query());
    function load() {
      api('/leads/list', { query: f }).then(function (d) {
        var html = head('Заявки с сайта', 'Обратный звонок, вопросы, примерка, «Нашли дешевле», «Под заказ».') +
          '<div class="a-tabs">' + [['', 'Все']].concat(Object.keys(d.statuses).map(function (k) { return [k, d.statuses[k]]; })).map(function (t) { return '<button type="button" data-status="' + t[0] + '"' + (f.status === t[0] ? ' aria-pressed="true"' : '') + '>' + t[1] + (t[0] ? ' <span>' + (d.counts[t[0]] || 0) + '</span>' : '') + '</button>'; }).join('') + '</div>' +
          '<form class="a-filters" data-filters>' + U.input('q', f.q, ' type="search" placeholder="Номер, имя, телефон, текст"') + U.select('kind', [['', 'Все типы']].concat(Object.keys(d.kinds).map(function (k) { return [k, d.kinds[k]]; })), f.kind) + '<button class="btn btn--ink btn--sm" type="submit">Найти</button></form>' +
          (d.leads.length ? '<div class="a-leads">' + d.leads.map(function (l) {
            return '<article class="a-panel a-lead" data-id="' + esc(l.id) + '"><header><b>' + esc(l.number) + ' · ' + esc(l.kindName) + '</b><span>' + date(l.created) + '</span></header>' +
              '<p><b>' + esc(l.name) + '</b>' + (l.phone ? ' · <a href="tel:' + esc(l.phone) + '">' + esc(l.phone) + '</a>' : '') + (l.email ? ' · ' + esc(l.email) : '') + '</p>' + (l.message ? '<p class="a-quote">' + esc(l.message) + '</p>' : '') +
              (l.product ? '<p><a href="' + esc(l.product.url) + '" target="_blank" rel="noopener">' + esc(l.product.name) + '</a> · арт. ' + esc(l.product.article || '') + (l.product.price ? ' · ' + money(l.product.price) : '') + '</p>' : '') +
              '<form class="a-inline-form">' + U.select('status', Object.keys(d.statuses).map(function (k) { return [k, d.statuses[k]]; }), l.status) + U.select('manager', [['', 'Без ответственного']].concat(d.staff.map(function (s) { return [s.login, s.name]; })), l.manager) + U.input('note', l.note, ' placeholder="Комментарий"') + '<button class="btn btn--line btn--sm" type="submit">Сохранить</button></form></article>';
          }).join('') + '</div>' + U.pager(d.total, d.page, d.pageSize) : '<div class="admin-empty"><p>Заявок нет.</p></div>');
        var main = U.mount(html);
        main.querySelectorAll('[data-status]').forEach(function (b) { b.addEventListener('click', function () { f.status = b.dataset.status; f.page = 1; load(); }); });
        main.querySelector('[data-filters]').addEventListener('submit', function (e) { e.preventDefault(); Object.assign(f, U.values(e.target), { page: 1 }); load(); });
        main.querySelectorAll('.a-lead form').forEach(function (form) { form.addEventListener('submit', function (e) { e.preventDefault(); var v = U.values(form); api('/leads/update', { body: Object.assign({ id: form.closest('[data-id]').dataset.id }, v) }).then(function () { toast('Заявка сохранена'); U.refreshBadges(); }).catch(fail); }); });
        U.bindPager(main, function (p) { f.page = p; load(); });
      }).catch(fail);
    }
    load();
  } });

  // ---------- Покупатели ----------
  U.register('customers', { title: 'Покупатели', render: function (args) {
    if (args[0]) return customerCard(args[0]);
    var f = { q: '', from: '', to: '', min: '', max: '', orders: '', payment: '', page: 1 };
    function load() {
      api('/customers/list', { query: f }).then(function (d) {
        var html = head('Покупатели', 'Зарегистрированные покупатели и их покупки на сайте.', '<button class="btn btn--line" type="button" data-export>Выгрузить в Excel</button>') +
          '<form class="a-filters" data-filters>' + U.input('q', f.q, ' type="search" placeholder="Почта, имя, телефон"') + '<label class="a-inline">с ' + U.input('from', f.from, ' type="date"') + '</label><label class="a-inline">по ' + U.input('to', f.to, ' type="date"') + '</label>' +
          U.input('min', f.min, ' type="number" min="0" placeholder="Сумма от, ₽"') + U.input('max', f.max, ' type="number" min="0" placeholder="до, ₽"') + U.select('orders', [['', 'С заказами и без'], ['with', 'С заказами'], ['without', 'Без заказов']], f.orders) + U.select('payment', [['', 'Любая оплата'], ['online', 'Онлайн'], ['on-receipt', 'При получении']], f.payment) + '<button class="btn btn--ink btn--sm" type="submit">Найти</button></form>' +
          (d.customers.length ? '<table class="a-table a-table--click"><thead><tr><th>Покупатель</th><th>Регистрация</th><th class="num">Заказов</th><th class="num">Сумма покупок</th><th>Последний заказ</th><th></th></tr></thead><tbody>' + d.customers.map(function (c) {
            return '<tr data-id="' + esc(c.id) + '"><td><a href="#customers/' + esc(c.id) + '">' + esc(c.name || c.email) + '</a><br><small>' + esc(c.email) + (c.phone ? ' · ' + esc(c.phone) : '') + '</small></td><td>' + date(c.created, false) + '</td><td class="num">' + c.orders + '</td><td class="num">' + money(c.total) + '</td><td>' + (c.last ? date(c.last, false) : '—') + '</td><td>' + (c.blocked ? '<span class="a-status a-status--cancelled">Заблокирован</span>' : '') + '</td></tr>';
          }).join('') + '</tbody></table>' + U.pager(d.total, d.page, d.pageSize) : '<div class="admin-empty"><p>Покупателей по этим условиям нет.</p></div>');
        var main = U.mount(html);
        main.querySelector('[data-filters]').addEventListener('submit', function (e) { e.preventDefault(); Object.assign(f, U.values(e.target), { page: 1 }); load(); });
        main.querySelectorAll('tr[data-id]').forEach(function (tr) { tr.addEventListener('click', function (e) { if (!e.target.closest('a')) location.hash = 'customers/' + tr.dataset.id; }); });
        main.querySelector('[data-export]').addEventListener('click', function () { api('/customers/export', { query: f }).then(function (r) { U.download(r.filename, r.csv); }).catch(fail); });
        U.bindPager(main, function (p) { f.page = p; load(); });
      }).catch(fail);
    }
    load();
  } });
  function customerCard(id) {
    api('/customers/get', { query: { id: id } }).then(function (d) {
      var c = d.customer;
      var html = '<a class="admin-back" href="#customers">← Все покупатели</a>' + head(esc(c.name || c.email), esc(c.email) + (c.email_verified ? ' · почта подтверждена' : ' · почта не подтверждена') + ' · с ' + date(c.created, false), '<button class="btn btn--line" type="button" data-block>' + (c.blocked ? 'Разблокировать' : 'Заблокировать') + '</button>') +
        '<div class="a-cards a-cards--3"><div class="a-card a-card--plain"><span>Заказов</span><b>' + d.orders.length + '</b></div><div class="a-card a-card--plain"><span>Сумма покупок</span><b>' + money(d.orders.filter(function (o) { return o.statusKey !== 'cancelled'; }).reduce(function (a, o) { return a + o.amount; }, 0)) + '</b></div><div class="a-card a-card--plain"><span>Избранное · списки · подписки</span><b>' + d.counts.favorites + ' · ' + d.counts.wishlists + ' · ' + d.counts.watches + '</b></div></div>' +
        '<section class="a-panel"><h2>Контакты</h2><dl class="a-facts"><div><dt>Телефон</dt><dd>' + esc(c.phone || '—') + '</dd></div><div><dt>Город</dt><dd>' + esc(c.city || '—') + '</dd></div><div><dt>Адрес</dt><dd>' + esc(c.address || '—') + '</dd></div><div><dt>Согласие</dt><dd>' + esc(c.consent_version) + '</dd></div></dl></section>' +
        '<section class="a-panel"><h2>Заказы</h2>' + (d.orders.length ? '<table class="a-table"><tbody>' + d.orders.map(function (o) { return '<tr><td><a href="#orders/' + esc(o.number) + '">' + esc(o.number) + '</a></td><td>' + date(o.created) + '</td><td>' + chip(o.statusKey) + '</td><td>' + esc(o.items.map(function (i) { return i.name; }).join(', ')) + '</td><td class="num">' + money(o.amount) + '</td></tr>'; }).join('') + '</tbody></table>' : '<p class="a-muted">Заказов пока нет.</p>') + '</section>' +
        (d.favorites.length ? '<section class="a-panel"><h2>Избранное</h2><ul class="a-mini-list">' + d.favorites.map(function (p) { return '<li><a href="' + esc(p.url) + '" target="_blank" rel="noopener">' + esc(p.name) + '</a> · ' + money(p.price) + '</li>'; }).join('') + '</ul></section>' : '');
      var main = U.mount(html);
      main.querySelector('[data-block]').addEventListener('click', function () {
        U.confirm(c.blocked ? 'Разблокировать покупателя?' : 'Заблокировать покупателя?', c.blocked ? 'Покупатель снова сможет входить в кабинет.' : 'Покупатель не сможет войти в кабинет, текущие сеансы завершатся. Заказы сохранятся.', function () { return api('/customers/block', { body: { id: c.id, blocked: !c.blocked } }).then(function () { toast('Сохранено'); customerCard(id); }); }, c.blocked ? 'Разблокировать' : 'Заблокировать');
      });
    }).catch(fail);
  }

  // ---------- Отчёты ----------
  U.register('reports', { title: 'Отчёты', render: function () {
    var f = { from: '', to: '' };
    function bars(rows, total) { var max = Math.max.apply(null, rows.map(function (r) { return r[2]; }).concat([1])); return '<table class="a-table a-bars"><tbody>' + rows.map(function (r) { return '<tr><td>' + esc(r[0]) + '</td><td class="num">' + r[1] + '</td><td class="a-bars__cell"><span style="width:' + Math.round(r[2] / max * 100) + '%"></span></td><td class="num">' + money(r[2]) + '</td></tr>'; }).join('') + '</tbody></table>'; }
    function load() {
      api('/reports', { query: f }).then(function (d) {
        f.from = d.start; f.to = d.end;
        var html = head('Отчёты по продажам', 'Заказы с сайта без отменённых. Даты — по времени Тюмени.', '<button class="btn btn--line" type="button" data-export>Выгрузить в Excel</button>') +
          '<form class="a-filters" data-filters><label class="a-inline">с ' + U.input('from', f.from, ' type="date"') + '</label><label class="a-inline">по ' + U.input('to', f.to, ' type="date"') + '</label><button class="btn btn--ink btn--sm" type="submit">Показать</button></form>' +
          '<div class="a-cards"><div class="a-card a-card--plain"><span>Заказов</span><b>' + d.orders + '</b><small>отменено ' + d.cancelled + '</small></div><div class="a-card a-card--plain"><span>Выручка</span><b>' + money(d.revenue) + '</b><small>оплачено ' + money(d.paid) + '</small></div><div class="a-card a-card--plain"><span>Средний чек</span><b>' + money(d.average) + '</b></div><div class="a-card a-card--plain"><span>Регистраций</span><b>' + d.registrations + '</b></div></div>' +
          (d.days.length ? '<section class="a-panel"><h2>По дням</h2>' + bars(d.days.map(function (x) { return [U.day(x[0]), x[1], x[2]]; })) + '</section>' : '') +
          '<div class="a-grid-2"><section class="a-panel"><h2>По разделам</h2>' + bars(d.categories) + '</section><section class="a-panel"><h2>Получение</h2>' + bars(d.places) + '</section><section class="a-panel"><h2>Оплата</h2>' + bars(d.payments) + '</section><section class="a-panel"><h2>Тип заказа</h2>' + bars(d.kinds) + '</section></div>' +
          '<section class="a-panel"><h2>Самые продаваемые модели</h2>' + (d.top.length ? '<table class="a-table"><thead><tr><th>Модель</th><th>Артикул</th><th class="num">Шт.</th><th class="num">Сумма</th></tr></thead><tbody>' + d.top.map(function (m) { return '<tr><td>' + (m.url ? '<a href="' + esc(m.url) + '" target="_blank" rel="noopener">' + esc(m.name) + '</a>' : esc(m.name)) + '</td><td>' + esc(m.article) + '</td><td class="num">' + m.qty + '</td><td class="num">' + money(m.sum) + '</td></tr>'; }).join('') + '</tbody></table>' : '<p class="a-muted">Продаж за период нет.</p>') + '</section>' +
          '<section class="a-panel"><h2>Заявки за период</h2>' + (Object.keys(d.leads).length ? '<dl class="a-facts">' + Object.keys(d.leads).map(function (k) { return '<div><dt>' + esc(k) + '</dt><dd>' + d.leads[k] + '</dd></div>'; }).join('') + '</dl>' : '<p class="a-muted">Заявок нет.</p>') + '</section>';
        var main = U.mount(html);
        main.querySelector('[data-filters]').addEventListener('submit', function (e) { e.preventDefault(); Object.assign(f, U.values(e.target)); load(); });
        main.querySelector('[data-export]').addEventListener('click', function () { api('/reports/export', { query: f }).then(function (r) { U.download(r.filename, r.csv); }).catch(fail); });
      }).catch(fail);
    }
    load();
  } });
})();
