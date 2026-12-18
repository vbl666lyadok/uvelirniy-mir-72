/* Оформление заказа: контакты, получение, оплата. Цену и наличие перепроверяет сервер. */
(function () {
  'use strict';
  var root = document.getElementById('checkout');
  var ui = window.UM_UI, shop = window.UM_SHOP;
  if (!root || !ui || !shop) return;
  var esc = ui.esc, rub = ui.rub, salons = ui.salons || [];
  // Настройки доставки и оплаты — из админки (window.UM_SITE), по умолчанию как на странице «Доставка».
  var cfg = ((window.UM_SITE || {}).settings) || {};
  var delivery = Object.assign({ pickup: true, courier: true, courier_price: 0, free_from: 15000, courier_note: 'Время согласует менеджер.' }, cfg.delivery || {});
  var payment = Object.assign({ online: true, on_receipt: true }, cfg.payment || {});
  var FREE_DELIVERY = delivery.free_from || 0;
  var siteSalons = ((window.UM_SITE || {}).salons || []);
  var draft = { delivery: delivery.pickup ? 'pickup' : 'courier', payment: payment.online ? 'online' : 'on-receipt', salon: '' };
  var done = null;

  function icon(name) { return '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-' + name + '"/></svg>'; }
  function lines() { return shop.info(); }
  function variantText(line) {
    var v = line.variant, parts = [];
    if (v && v.assay) parts.push('Проба ' + v.assay);
    if (v && v.diameter) parts.push('Диаметр ' + v.diameter + ' мм');
    if (line.size) parts.push('Размер ' + String(line.size).replace('.', ','));
    if (v && v.weight) parts.push(v.weight + ' г');
    return parts.join(' · ');
  }
  function stockAt(line, index) {
    var stock = line.variant && line.variant.tracked ? line.variant.stock : line.product.st;
    return (stock || [])[index] || 0;
  }
  // В 1С салоны названы складами («Ленина, 83/2»); покупателю показываем адрес.
  function siteSalon(s) { return siteSalons.find(function (x) { return x.warehouse === s.addr; }); }
  function salonName(s) { var x = siteSalon(s); if (x) return x.name; return /обручальн/i.test(s.addr) ? 'Ленина, 81 · студия обручальных колец' : ((s.aliases || [])[0] || String(s.addr).replace(/\/\d+$/, '')); }
  function salonAllowed(s) { var x = siteSalon(s); return !x || x.pickup; }
  function courierCost(sum) { if (FREE_DELIVERY && sum >= FREE_DELIVERY) return 'Бесплатно'; return delivery.courier_price ? rub(delivery.courier_price) : 'По согласованию'; }
  function salonFit(index, list) { return list.every(function (line) { return stockAt(line, index) >= line.row.qty; }); }
  function field(name, label, value, extra) {
    extra = extra || {};
    var tag = extra.textarea ? '<textarea name="' + name + '" id="co-' + name + '" rows="3" maxlength="' + (extra.max || 300) + '"' + (extra.required ? ' required' : '') + (extra.auto ? ' autocomplete="' + extra.auto + '"' : '') + '>' + esc(value || '') + '</textarea>'
      : '<input name="' + name + '" id="co-' + name + '" type="' + (extra.type || 'text') + '" maxlength="' + (extra.max || 80) + '" value="' + esc(value || '') + '"' + (extra.required ? ' required' : '') + (extra.auto ? ' autocomplete="' + extra.auto + '"' : '') + (extra.mode ? ' inputmode="' + extra.mode + '"' : '') + (extra.placeholder ? ' placeholder="' + esc(extra.placeholder) + '"' : '') + '>';
    return '<label class="shop-field" for="co-' + name + '"><span>' + esc(label) + (extra.required ? '' : ' <small>необязательно</small>') + '</span>' + tag + '<small class="shop-field__error" id="co-' + name + '-error" hidden></small>' + (extra.hint ? '<small class="shop-field__hint">' + esc(extra.hint) + '</small>' : '') + '</label>';
  }
  function choice(name, value, title, note, checked, aside) {
    return '<label class="co-choice"><input type="radio" name="' + name + '" value="' + esc(value) + '"' + (checked ? ' checked' : '') + '><span class="co-choice__body"><b>' + esc(title) + '</b>' + (note ? '<small>' + note + '</small>' : '') + '</span>' + (aside ? '<span class="co-choice__aside">' + aside + '</span>' : '') + '</label>';
  }
  function summary(list) {
    var ok = list.filter(function (l) { return l.available; });
    var sum = ok.reduce(function (a, l) { return a + l.price * l.row.qty; }, 0);
    var deliveryText = draft.delivery === 'courier' ? courierCost(sum) : 'Бесплатно';
    var total = sum + (draft.delivery === 'courier' && delivery.courier_price && !(FREE_DELIVERY && sum >= FREE_DELIVERY) ? delivery.courier_price : 0);
    return '<div class="co-items">' + list.map(function (line, i) {
      var p = line.product, max = line.variant && line.variant.tracked ? Math.min(10, line.variant.stock.reduce(function (a, b) { return a + b; }, 0)) : 10;
      return '<article class="co-item' + (line.available ? '' : ' is-off') + '"><a href="' + esc(ui.productUrl(p.id)) + '"><img src="' + esc(window.productPhotoUrl(p.img)) + '" alt="" width="72" height="72"></a><div class="co-item__body"><a href="' + esc(ui.productUrl(p.id)) + '">' + esc(p.n) + '</a><small>' + esc(variantText(line)) + '</small>' +
        (line.available ? '<div class="co-qty"><button type="button" data-qty="' + i + '" data-step="-1" aria-label="Меньше"' + (line.row.qty <= 1 ? ' disabled' : '') + '>−</button><span class="num" aria-live="polite">' + line.row.qty + ' шт.</span><button type="button" data-qty="' + i + '" data-step="1" aria-label="Больше"' + (line.row.qty >= max ? ' disabled' : '') + '>+</button></div>' : '<small class="co-item__off">Нет в наличии — уберите или выберите другой размер</small>') +
        '</div><div class="co-item__side"><b class="num">' + (line.available ? rub(line.price * line.row.qty) : '—') + '</b><button class="text-button" type="button" data-remove="' + i + '">Убрать</button></div></article>';
    }).join('') + '</div>' +
      '<dl class="co-total"><div><dt>Украшения</dt><dd class="num">' + rub(sum) + '</dd></div><div><dt>' + (draft.delivery === 'courier' ? 'Доставка' : 'Самовывоз') + '</dt><dd>' + deliveryText + '</dd></div><div class="co-total__sum"><dt>Итого</dt><dd class="num">' + rub(total) + '</dd></div></dl>' +
      '<p class="panel-note">Цены и наличие подтвердит менеджер. Скидки салона и подарки по акциям учитываются при подтверждении.</p>';
  }
  function render() {
    if (done) return renderDone();
    var list = lines();
    root.setAttribute('aria-busy', 'false');
    if (!list.length) {
      root.innerHTML = '<div class="panel-empty co-empty">' + icon('bag') + '<h2 class="d3">В корзине пока пусто</h2><p>Добавьте украшения из каталога, чтобы оформить заказ.</p><a class="btn btn--ink" href="/catalog/">Перейти в каталог</a></div>';
      return;
    }
    var user = (window.UM_ACCOUNT && window.UM_ACCOUNT.state.user) || {};
    var form = root.querySelector('form');
    var keep = {};
    if (form) Array.prototype.forEach.call(form.elements, function (el) { if (el.name && el.type !== 'radio' && el.type !== 'checkbox') keep[el.name] = el.value; else if (el.type === 'checkbox') keep[el.name] = el.checked; });
    var fits = salons.map(function (_, i) { return salonFit(i, list.filter(function (l) { return l.available; })); });
    if (!draft.salon) { var best = salons.findIndex(function (s, i) { return fits[i] && salonAllowed(s); }); if (best < 0) best = salons.findIndex(salonAllowed); draft.salon = salons[best] ? salons[best].addr : ''; }
    var value = function (name, fallback) { return keep[name] ? keep[name] : (fallback || ''); };
    root.innerHTML = '<form class="co-grid" id="checkout-form" novalidate>' +
      '<div class="co-main">' +
      '<section class="co-step"><h2 class="co-step__title"><span class="num">1</span>Контакты</h2><div class="co-fields">' +
      field('name', 'Как к вам обращаться', value('name', user.name), { required: true, auto: 'name' }) +
      field('phone', 'Телефон', value('phone', user.phone), { required: true, type: 'tel', auto: 'tel', mode: 'tel', max: 30, placeholder: '+7 900 000-00-00' }) +
      field('email', 'Почта', value('email', user.email), { type: 'email', auto: 'email', max: 254, hint: 'Пришлём подтверждение и чек' }) +
      '</div>' + (user.email ? '' : '<p class="panel-note">Есть аккаунт? <a href="/account.html?next=' + encodeURIComponent('/checkout.html') + '">Войдите</a> — заказ появится в истории.</p>') + '</section>' +
      '<section class="co-step"><h2 class="co-step__title"><span class="num">2</span>Получение</h2><div class="co-choices" role="radiogroup" aria-label="Способ получения">' +
      (delivery.pickup ? choice('delivery', 'pickup', 'Самовывоз из салона', 'Бесплатно. Подготовим украшение к вашему визиту.', draft.delivery === 'pickup') : '') +
      (delivery.courier ? choice('delivery', 'courier', 'Курьер по Тюмени', (delivery.courier_price ? rub(delivery.courier_price) : 'Стоимость согласует менеджер') + (FREE_DELIVERY ? ', бесплатно от ' + rub(FREE_DELIVERY) : '') + '. ' + (delivery.courier_note || ''), draft.delivery === 'courier') : '') + '</div>' +
      (draft.delivery === 'pickup' ? '<fieldset class="co-salons"><legend>Салон</legend>' + salons.map(function (s, i) {
        if (!salonAllowed(s)) return '';
        var x = siteSalon(s);
        return choice('salon', s.addr, salonName(s), (fits[i] ? 'Всё в наличии' : 'Привезём из другого салона, срок подтвердит менеджер') + (x && x.hours ? ' · ' + esc(x.hours) : ''), draft.salon === s.addr);
      }).join('') + '</fieldset>' : '<div class="co-fields">' + field('address', 'Адрес доставки', value('address', [user.city, user.address].filter(Boolean).join(', ')), { required: true, textarea: true, auto: 'street-address', hint: 'Улица, дом, подъезд, этаж, квартира' }) + '</div>') +
      '</section>' +
      '<section class="co-step"><h2 class="co-step__title"><span class="num">3</span>Оплата</h2><div class="co-choices" role="radiogroup" aria-label="Способ оплаты">' +
      (payment.online ? choice('payment', 'online', 'Онлайн', 'Банковская карта, СБП или SberPay. Ссылка на оплату — после оформления.', draft.payment === 'online') : '') +
      (payment.on_receipt ? choice('payment', 'on-receipt', 'При получении', 'Наличными или картой в салоне или курьеру.', draft.payment === 'on-receipt') : '') + '</div>' +
      '<p class="panel-note">Покупку частями — «Долями», «Халва», рассрочку Сбера — оформим в салоне. Отметьте это в комментарии.</p></section>' +
      '<section class="co-step"><h2 class="co-step__title"><span class="num">4</span>Комментарий</h2><div class="co-fields">' + field('comment', 'Пожелания к заказу', value('comment'), { textarea: true, max: 1000 }) + '</div></section>' +
      '</div>' +
      '<aside class="co-side"><div class="co-card"><h2 class="d3">Ваш заказ</h2>' + summary(list) +
      '<label class="shop-check"><input type="checkbox" name="consent"' + (keep.consent ? ' checked' : '') + '><span>Даю согласие на обработку персональных данных по <a href="/privacy.html" target="_blank">политике конфиденциальности</a> и принимаю <a href="/terms.html" target="_blank">условия заказа</a></span></label>' +
      '<p class="shop-error" id="co-error" role="alert" hidden></p>' +
      '<button class="btn btn--ink co-submit" type="submit">Подтвердить заказ</button></div></aside></form>';
  }
  function renderDone() {
    var o = done, user = (window.UM_ACCOUNT && window.UM_ACCOUNT.state.user) || null;
    root.setAttribute('aria-busy', 'false');
    root.innerHTML = '<div class="co-done" role="status"><p class="kicker">Заказ оформлен</p><h2 class="d2">№ ' + esc(o.number) + '</h2>' +
      '<p class="lede">Спасибо! Менеджер свяжется с вами, подтвердит наличие и ' + (o.delivery.indexOf('Курьер') === 0 ? 'время доставки' : 'время, когда украшение будет ждать в салоне') + '.</p>' +
      '<dl class="co-total"><div><dt>Получение</dt><dd>' + esc(o.delivery) + (o.place ? '<br><small>' + esc(o.place) + '</small>' : '') + '</dd></div><div><dt>Оплата</dt><dd>' + esc(o.payment) + '</dd></div><div class="co-total__sum"><dt>Сумма</dt><dd class="num">' + rub(o.amount) + '</dd></div></dl>' +
      (o.payable ? '<div class="co-pay"><button class="btn btn--ink" type="button" id="co-pay">Оплатить онлайн · ' + rub(o.amount) + '</button><p class="panel-note" id="co-pay-note" hidden>Онлайн-оплата скоро заработает. Менеджер подтвердит заказ и пришлёт ссылку на оплату.</p></div>' : '') +
      '<div class="info-actions">' + (user ? '<a class="btn btn--line" href="/account.html#orders">Мои заказы</a>' : '') + '<a class="btn btn--line" href="/catalog/">Продолжить покупки</a></div></div>';
    var pay = document.getElementById('co-pay');
    if (pay) pay.addEventListener('click', function () { document.getElementById('co-pay-note').hidden = false; });
    root.querySelector('h2').focus && root.querySelector('h2').setAttribute('tabindex', '-1');
    root.querySelector('h2').focus();
  }
  function showError(form, name, text) {
    var input = form.elements.namedItem(name), note = document.getElementById('co-' + name + '-error');
    if (input && input.setAttribute) { input.setAttribute('aria-invalid', text ? 'true' : 'false'); if (text) input.setAttribute('aria-describedby', 'co-' + name + '-error'); }
    if (note) { note.textContent = text || ''; note.hidden = !text; }
  }
  root.addEventListener('change', function (event) {
    var t = event.target;
    if (t.name === 'delivery') { draft.delivery = t.value; render(); }
    else if (t.name === 'payment') draft.payment = t.value;
    else if (t.name === 'salon') draft.salon = t.value;
  });
  root.addEventListener('click', function (event) {
    var q = event.target.closest('[data-qty]'), r = event.target.closest('[data-remove]');
    if (q) { var line = lines()[Number(q.dataset.qty)]; if (line) shop.setQty(Number(q.dataset.qty), line.row.qty + Number(q.dataset.step)); render(); }
    if (r) { shop.remove(Number(r.dataset.remove)); render(); }
  });
  root.addEventListener('submit', async function (event) {
    event.preventDefault();
    var form = event.target, error = document.getElementById('co-error'), list = lines();
    var get = function (name) { var el = form.elements.namedItem(name); return el ? String(el.value || '').trim() : ''; };
    var problems = {};
    if (!get('name')) problems.name = 'Укажите, как к вам обращаться';
    if (get('phone').replace(/\D/g, '').length < 10) problems.phone = 'Укажите телефон с кодом, например +7 900 000-00-00';
    if (get('email') && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(get('email'))) problems.email = 'Проверьте адрес почты';
    if (draft.delivery === 'courier' && !get('address')) problems.address = 'Укажите адрес доставки';
    ['name', 'phone', 'email', 'address'].forEach(function (n) { showError(form, n, problems[n]); });
    var message = '';
    if (list.some(function (l) { return !l.available; })) message = 'Уберите позиции, которых нет в наличии.';
    else if (!form.elements.namedItem('consent').checked) message = 'Подтвердите согласие на обработку персональных данных.';
    var firstBad = Object.keys(problems)[0];
    if (firstBad) { form.elements.namedItem(firstBad).focus(); error.hidden = true; return; }
    if (message) { error.textContent = message; error.hidden = false; return; }
    var button = form.querySelector('.co-submit');
    button.disabled = true; button.textContent = 'Оформляем…'; error.hidden = true;
    var data = { kind: 'cart', consent: true, name: get('name'), phone: get('phone'), email: get('email'), delivery: draft.delivery, payment: draft.payment, salon: draft.delivery === 'pickup' ? draft.salon : '', address: draft.delivery === 'courier' ? get('address') : '', comment: get('comment'),
      items: list.map(function (l) { return { modelId: l.product.id, sourceId: l.variant && l.variant.sourceId ? l.variant.sourceId : '', qty: l.row.qty }; }) };
    try {
      var result = await window.UM_ACCOUNT.request('/orders/create', data);
      done = result.order;
      shop.clear();
      if (window.UM_ACCOUNT.state.user) window.UM_ACCOUNT.refresh();
      render();
      window.scrollTo({ top: 0, behavior: 'instant' });
    } catch (e) {
      error.textContent = e.message; error.hidden = false; button.disabled = false; button.textContent = 'Подтвердить заказ';
    }
  });
  document.addEventListener('um:account-change', function () { if (!done && !root.querySelector('form')) render(); });
  // Товары корзины страница получает с сервера: рисуем форму, когда они загружены.
  (shop.ready || Promise.resolve()).then(function () {
    if (!done) render();
    if (window.UM_ACCOUNT && window.UM_ACCOUNT.ready) window.UM_ACCOUNT.ready.then(function () { if (!done) render(); });
  });
}());
