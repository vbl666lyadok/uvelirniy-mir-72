/* Админ-панель: каркас, вход, права, маршруты и общие компоненты. Разделы — в admin-*.js. Все данные — через /api/admin. */
(function () {
  'use strict';
  var root = document.getElementById('admin');
  var toastBox = document.querySelector('.admin-toast');
  var UMA = window.UMA = { state: { admin: null, csrf: null }, routes: {}, guard: null };
  var NAV = [
    ['Продажи', [['dashboard', 'Рабочий стол'], ['orders', 'Заказы'], ['leads', 'Заявки'], ['customers', 'Покупатели'], ['reports', 'Отчёты']]],
    ['Каталог', [['catalog', 'Товары'], ['categories', 'Разделы'], ['discounts', 'Скидки']]],
    ['Сайт', [['home', 'Главная'], ['banners', 'Баннеры'], ['articles', 'Новости и статьи'], ['pages', 'Страницы'], ['salons', 'Салоны'], ['seo', 'SEO']]],
    ['Система', [['staff', 'Сотрудники'], ['audit', 'Журнал'], ['settings', 'Настройки']]]
  ];
  var PERM_OF = { banners: 'home', categories: 'catalog', 'catalog-groupings': 'catalog' };

  // ---------- Утилиты ----------
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function money(n) { return n == null || n === '' ? '—' : Number(n).toLocaleString('ru-RU', { maximumFractionDigits: 2 }) + ' ₽'; }
  function date(ts, time) { if (!ts) return '—'; var d = new Date(ts * 1000); return d.toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric' }) + (time === false ? '' : ' ' + d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })); }
  function day(v) { return v ? v.split('-').reverse().join('.') : ''; }
  function $(s, r) { return (r || root).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || root).querySelectorAll(s)); }
  var toastTimer;
  function toast(text, error) {
    toastBox.textContent = text; toastBox.hidden = false; toastBox.classList.toggle('is-error', !!error);
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { toastBox.hidden = true; }, error ? 6000 : 3200);
  }
  function fail(e) { if (e && !e.silent) toast(e.message, true); }
  function api(path, opts) {
    opts = opts || {};
    var init = { method: opts.method || (opts.body !== undefined || opts.file ? 'POST' : 'GET'), credentials: 'same-origin', headers: {} };
    if (init.method === 'POST') {
      init.headers['X-CSRF-Token'] = UMA.state.csrf || '';
      if (opts.file) { init.headers['Content-Type'] = opts.file.type; init.body = opts.file; }
      else { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body || {}); }
    }
    if (opts.query) {
      var q = Object.keys(opts.query).filter(function (k) { return opts.query[k] !== '' && opts.query[k] != null; }).map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(opts.query[k]); }).join('&');
      if (q) path += (path.indexOf('?') < 0 ? '?' : '&') + q;
    }
    return fetch('/api/admin' + path, init).catch(function () {
      throw new Error('Нет связи с сервером. Проверьте, что сайт запущен.');
    }).then(function (r) {
      return r.json().catch(function () { return { error: 'Сервер вернул неожиданный ответ.' }; }).then(function (data) {
        if (r.status === 401 && path !== '/login') {
          UMA.state.admin = null; renderLogin('Сессия закончилась. Войдите снова.');
          var e = new Error('auth'); e.silent = true; throw e;
        }
        if (!r.ok) throw new Error(data.error || 'Не удалось выполнить действие.');
        return data;
      });
    });
  }
  function download(name, text) {
    var blob = new Blob([text], { type: 'text/csv;charset=utf-8' }), a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }
  function can(section) { var a = UMA.state.admin; return !!a && a.perms.indexOf(PERM_OF[section] || section) >= 0; }

  // ---------- Формы ----------
  function field(label, control, hint) { return '<label class="field"><span class="field__label">' + label + '</span>' + control + (hint ? '<p class="field__hint">' + hint + '</p>' : '') + '</label>'; }
  function input(name, value, attrs) { return '<input class="input" name="' + name + '" value="' + esc(value == null ? '' : value) + '"' + (attrs || '') + '>'; }
  function textarea(name, value, attrs) { return '<textarea class="input input--area" name="' + name + '"' + (attrs || '') + '>' + esc(value || '') + '</textarea>'; }
  function select(name, options, value, attrs) {
    return '<select class="input" name="' + name + '"' + (attrs || '') + '>' + options.map(function (o) { var v = Array.isArray(o) ? o[0] : o, l = Array.isArray(o) ? o[1] : o; return '<option value="' + esc(v) + '"' + (String(v) === String(value == null ? '' : value) ? ' selected' : '') + '>' + esc(l) + '</option>'; }).join('') + '</select>';
  }
  function check(name, on, label) { return '<label class="check"><input type="checkbox" name="' + name + '"' + (on ? ' checked' : '') + '> ' + label + '</label>'; }
  function values(form) {
    var out = {};
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name || el.disabled) return;
      if (el.type === 'checkbox') out[el.name] = el.checked;
      else if (el.type === 'radio') { if (el.checked) out[el.name] = el.value; }
      else if (el.tagName === 'SELECT' && el.multiple) out[el.name] = Array.prototype.filter.call(el.options, function (o) { return o.selected; }).map(function (o) { return o.value; });
      else out[el.name] = el.value;
    });
    return out;
  }
  function pager(total, page, size, go) {
    var pages = Math.max(1, Math.ceil(total / size));
    if (pages === 1) return '';
    return '<nav class="a-pager" aria-label="Страницы">' + (page > 1 ? '<button class="btn btn--line btn--sm" type="button" data-page="' + (page - 1) + '">← Назад</button>' : '') + '<span>Стр. ' + page + ' из ' + pages + ' · всего ' + total + '</span>' + (page < pages ? '<button class="btn btn--line btn--sm" type="button" data-page="' + (page + 1) + '">Дальше →</button>' : '') + '</nav>';
  }
  function bindPager(scope, go) { $$('[data-page]', scope).forEach(function (b) { b.addEventListener('click', function () { go(Number(b.dataset.page)); window.scrollTo(0, 0); }); }); }

  // Диалог: content — HTML, onSubmit(values, dialog) возвращает Promise или false.
  function dialog(title, content, onSubmit, opts) {
    opts = opts || {};
    var d = document.createElement('dialog'); d.className = 'admin-dialog' + (opts.wide ? ' admin-dialog--wide' : '');
    d.innerHTML = '<form method="dialog" novalidate class="a-dialog-form"><h2>' + esc(title) + '</h2>' + content + '<p class="admin-error" role="alert"></p><div class="admin-dialog__actions">' + (onSubmit ? '<button class="btn btn--ink" type="submit">' + esc(opts.submit || 'Сохранить') + '</button>' : '') + '<button class="linkbtn" type="button" data-close>' + (onSubmit ? 'Отмена' : 'Закрыть') + '</button></div></form>';
    document.body.appendChild(d);
    var form = d.querySelector('form'), error = d.querySelector('.admin-error');
    d.addEventListener('close', function () { d.remove(); });
    d.querySelector('[data-close]').addEventListener('click', function () { d.close(); });
    form.addEventListener('submit', function (e) {
      e.preventDefault(); if (!onSubmit) { d.close(); return; }
      error.textContent = ''; var btn = form.querySelector('[type="submit"]'); btn.disabled = true;
      Promise.resolve(onSubmit(values(form), d)).then(function (ok) { if (ok !== false) d.close(); else btn.disabled = false; }).catch(function (err) { btn.disabled = false; if (!err.silent) error.textContent = err.message; });
    });
    d.showModal(); var first = form.querySelector('input,select,textarea'); if (first) first.focus();
    if (opts.onOpen) opts.onOpen(d);
    return d;
  }
  function confirmDialog(title, text, action, label) {
    return dialog(title, '<p class="a-confirm">' + esc(text) + '</p>', function () { return action(); }, { submit: label || 'Подтвердить' });
  }

  // ---------- Визуальный редактор ----------
  // Простые кнопки поверх contenteditable. Сервер всё равно чистит HTML по белому списку.
  function editor(name, html, opts) {
    opts = opts || {};
    var tools = [['p', 'Абзац'], ['h2', 'Заголовок'], ['h3', 'Подзаголовок'], ['bold', 'Ж'], ['italic', 'К'], ['ul', '• Список'], ['ol', '1. Список'], ['quote', 'Цитата'], ['link', 'Ссылка'], ['image', 'Фото'], ['clear', 'Очистить']];
    return '<div class="rte" data-rte="' + name + '"><div class="rte__bar" role="toolbar" aria-label="Оформление текста">' + tools.map(function (t) { return '<button type="button" class="rte__btn" data-cmd="' + t[0] + '" title="' + t[1] + '">' + t[1] + '</button>'; }).join('') +
      '<button type="button" class="rte__btn rte__btn--html" data-cmd="html" title="HTML-код">HTML</button></div>' +
      '<div class="rte__area" contenteditable="true" role="textbox" aria-multiline="true" style="min-height:' + (opts.height || 260) + 'px">' + (html || '<p></p>') + '</div><textarea class="rte__source input input--area" hidden></textarea>' +
      '<input type="file" accept="image/jpeg,image/png,image/webp" hidden data-rte-file></div>';
  }
  function bindEditors(scope) {
    $$('[data-rte]', scope).forEach(function (box) {
      var area = $('.rte__area', box), source = $('.rte__source', box), file = $('[data-rte-file]', box), html = false;
      function exec(cmd, value) { area.focus(); document.execCommand(cmd, false, value); }
      $$('[data-cmd]', box).forEach(function (b) {
        b.addEventListener('mousedown', function (e) { e.preventDefault(); });
        b.addEventListener('click', function () {
          var c = b.dataset.cmd;
          if (c === 'html') { html = !html; if (html) { source.value = area.innerHTML; } else { area.innerHTML = source.value; } source.hidden = !html; area.hidden = html; b.classList.toggle('is-on', html); return; }
          if (html) return;
          if (c === 'p' || c === 'h2' || c === 'h3') exec('formatBlock', '<' + c + '>');
          else if (c === 'bold' || c === 'italic') exec(c);
          else if (c === 'ul') exec('insertUnorderedList');
          else if (c === 'ol') exec('insertOrderedList');
          else if (c === 'quote') exec('formatBlock', '<blockquote>');
          else if (c === 'clear') exec('removeFormat');
          else if (c === 'link') { var url = window.prompt('Адрес ссылки: страница сайта (catalog.html?c=Кольца) или https://…'); if (url) exec('createLink', url.trim()); }
          else if (c === 'image') file.click();
        });
      });
      file.addEventListener('change', function () {
        if (!file.files[0]) return;
        upload(file.files[0]).then(function (r) { exec('insertHTML', '<figure><img src="' + esc(r.url) + '" alt=""></figure><p></p>'); toast('Фото добавлено'); }).catch(fail);
        file.value = '';
      });
    });
  }
  function editorValue(scope, name) {
    var box = $('[data-rte="' + name + '"]', scope); if (!box) return '';
    var source = $('.rte__source', box), area = $('.rte__area', box);
    return source.hidden ? area.innerHTML : source.value;
  }
  function upload(file) {
    if (['image/jpeg', 'image/png', 'image/webp'].indexOf(file.type) < 0) return Promise.reject(new Error('Загрузите фото в формате JPG, PNG или WebP.'));
    if (file.size > 20 * 1024 * 1024) return Promise.reject(new Error('Файл больше 20 МБ.'));
    return api('/media/upload', { file: file });
  }
  // Поле с картинкой: превью, кнопка загрузки, очистка. Значение — в скрытом input name.
  function imageField(name, value, label, hint) {
    return '<div class="field" data-image-field="' + name + '"><span class="field__label">' + label + '</span><div class="a-image">' + (value ? '<img src="' + esc(value) + '" alt="">' : '<span class="a-image__empty">Нет фото</span>') +
      '<div class="a-image__btns"><label class="upload__pick"><input type="file" accept="image/jpeg,image/png,image/webp"><span>' + (value ? 'Заменить' : 'Загрузить') + '</span></label>' + (value ? '<button class="linkbtn" type="button" data-image-clear>Убрать</button>' : '') + '</div></div><input type="hidden" name="' + name + '" value="' + esc(value || '') + '">' + (hint ? '<p class="field__hint">' + hint + '</p>' : '') + '</div>';
  }
  function bindImages(scope) {
    $$('[data-image-field]', scope).forEach(function (box) {
      var name = box.dataset.imageField, hidden = box.querySelector('input[type="hidden"]'), label = box.querySelector('.field__label').innerHTML, hint = box.querySelector('.field__hint');
      function redraw(v) { var holder = document.createElement('div'); holder.innerHTML = imageField(name, v, label, hint ? hint.innerHTML : ''); var fresh = holder.firstElementChild; box.replaceWith(fresh); bindImages(fresh.parentElement); }
      box.querySelector('input[type="file"]').addEventListener('change', function () { var f = this.files[0]; if (!f) return; upload(f).then(function (r) { redraw(r.url); toast('Фото загружено. Не забудьте сохранить.'); }).catch(fail); });
      var clear = box.querySelector('[data-image-clear]'); if (clear) clear.addEventListener('click', function () { redraw(''); hidden.value = ''; });
    });
  }
  // Подбор украшений: поиск по каталогу, возвращает список {id, n}.
  function productPicker(title, current, max, done) {
    var list = current.slice();
    var d = dialog(title, '<div class="a-picker"><input class="input" type="search" placeholder="Название или артикул" data-picker-q><div class="a-picker__results" data-picker-results></div><h3>Выбрано <span data-picker-count></span></h3><ol class="a-picker__chosen" data-picker-chosen></ol></div>', function () { done(list); }, { wide: true, submit: 'Готово' });
    var q = d.querySelector('[data-picker-q]'), results = d.querySelector('[data-picker-results]'), chosen = d.querySelector('[data-picker-chosen]'), count = d.querySelector('[data-picker-count]'), timer;
    function drawChosen() {
      count.textContent = list.length + ' из ' + max;
      chosen.innerHTML = list.map(function (p, i) { return '<li><span>' + esc(p.n) + '</span><button class="linkbtn" type="button" data-up="' + i + '"' + (i ? '' : ' disabled') + '>↑</button><button class="linkbtn linkbtn--danger" type="button" data-remove="' + i + '">Убрать</button></li>'; }).join('') || '<li class="a-muted">Пока ничего не выбрано</li>';
    }
    chosen.addEventListener('click', function (e) {
      var r = e.target.closest('[data-remove]'), u = e.target.closest('[data-up]');
      if (r) list.splice(Number(r.dataset.remove), 1);
      if (u) { var i = Number(u.dataset.up); list.splice(i - 1, 0, list.splice(i, 1)[0]); }
      drawChosen();
    });
    function search() {
      api('/catalog/list', { query: { q: q.value.trim(), filter: q.value.trim() ? '' : 'stock' } }).then(function (r) {
        results.innerHTML = r.products.slice(0, 20).map(function (p) { return '<button type="button" class="a-picker__item" data-pick="' + esc(p.id) + '" data-name="' + esc(p.n) + '"><img src="' + esc(p.img) + '" alt=""><span>' + esc(p.n) + '<small>' + esc(p.c) + ' · арт. ' + esc(p.art) + ' · ' + money(p.p) + (p.stock ? '' : ' · нет в наличии') + '</small></span></button>'; }).join('') || '<p class="a-muted">Ничего не найдено</p>';
      }).catch(fail);
    }
    results.addEventListener('click', function (e) {
      var b = e.target.closest('[data-pick]'); if (!b) return;
      if (list.some(function (p) { return p.id === b.dataset.pick; })) return toast('Уже выбрано');
      if (list.length >= max) return toast('Можно выбрать до ' + max, true);
      list.push({ id: b.dataset.pick, n: b.dataset.name }); drawChosen();
    });
    q.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(search, 250); });
    drawChosen(); search();
  }

  // ---------- Вход ----------
  function renderLogin(message) {
    document.title = 'Вход — админ-панель Ювелирного мира';
    root.innerHTML = '<div class="admin-login"><form class="admin-login__card" novalidate>' +
      '<img src="/assets/logo-dark.png" alt="Ювелирный мир" width="150" height="23"><h1>Вход в админ-панель</h1>' +
      '<label class="field"><span class="field__label">Логин</span><input class="input" name="login" autocomplete="username" autocapitalize="none" spellcheck="false" required></label>' +
      '<label class="field"><span class="field__label">Пароль</span><input class="input" type="password" name="password" autocomplete="current-password" required></label>' +
      '<p class="admin-error" role="alert">' + esc(message || '') + '</p><button class="btn btn--ink btn--block" type="submit">Войти</button>' +
      '</form><a class="admin-login__back" href="/">← Вернуться на сайт</a></div>';
    var form = $('form'), error = $('.admin-error'), login = form.elements.namedItem('login'), password = form.elements.namedItem('password');
    login.focus();
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!login.value.trim() || !password.value) { error.textContent = 'Введите логин и пароль.'; return; }
      var btn = $('button[type="submit"]', form); btn.disabled = true; error.textContent = '';
      api('/login', { body: { login: login.value, password: password.value } }).then(function (data) {
        UMA.state.admin = data.admin; UMA.state.csrf = data.csrf; route();
      }).catch(function (err) { error.textContent = err.message; btn.disabled = false; password.value = ''; password.focus(); });
    });
  }

  // ---------- Каркас и маршруты ----------
  function shell(current) {
    var a = UMA.state.admin;
    var nav = NAV.map(function (group) {
      var items = group[1].filter(function (i) { return can(i[0]); });
      return items.length ? '<div class="a-nav__group"><p>' + group[0] + '</p>' + items.map(function (i) { return '<a href="#' + i[0] + '"' + (i[0] === current ? ' aria-current="page"' : '') + ' data-nav="' + i[0] + '">' + i[1] + '<span class="a-nav__badge" data-badge="' + i[0] + '" hidden></span></a>'; }).join('') + '</div>' : '';
    }).join('');
    var warn = a.defaultPassword ? '<div class="admin-warn"><div class="admin-warn__in"><span>Сейчас стоит временный пароль. Смените его до публикации сайта: с ним сервер не запустится на рабочем домене.</span><button class="linkbtn" type="button" data-password>Сменить пароль</button></div></div>' : '';
    return '<header class="admin-top"><div class="admin-top__in"><a class="admin-brand" href="#dashboard"><img src="/assets/logo-dark.png" alt="Ювелирный мир" width="132" height="20"><span>Админ-панель</span></a>' +
      '<div class="admin-user"><a href="/" target="_blank" rel="noopener">Открыть сайт ↗</a><span>' + esc(a.name) + ' · ' + esc(a.roleName) + '</span><button class="linkbtn" type="button" data-password>Пароль</button><button class="linkbtn" type="button" data-logout>Выйти</button></div></div></header>' +
      warn + '<div class="a-layout"><nav class="a-nav" aria-label="Разделы">' + nav + '</nav><main class="admin-main" id="a-main" tabindex="-1"></main></div>';
  }
  UMA.register = function (name, def) { UMA.routes[name] = def; };
  UMA.mount = function (html) { var main = document.getElementById('a-main'); main.innerHTML = html; return main; };
  UMA.go = function (hash) { if (location.hash === '#' + hash) route(); else location.hash = hash; };
  var currentSection = null, lastHash = location.hash;
  function route() {
    if (!UMA.state.admin) return;
    var hash = location.hash.slice(1) || 'dashboard', parts = hash.split('?')[0].split('/'), name = parts[0];
    if (!UMA.routes[name] || !can(name)) { name = 'dashboard'; parts = ['dashboard']; }
    if (currentSection !== 'shell') { root.innerHTML = shell(name); bindShell(); currentSection = 'shell'; }
    $$('[data-nav]').forEach(function (l) { if (l.dataset.nav === name) l.setAttribute('aria-current', 'page'); else l.removeAttribute('aria-current'); });
    UMA.guard = null;
    var def = UMA.routes[name];
    document.title = def.title + ' — админ-панель Ювелирного мира';
    UMA.mount('<p class="admin-loading">Загрузка…</p>');
    try { def.render(parts.slice(1).map(decodeURIComponent)); } catch (e) { console.error(e); toast('Ошибка раздела: ' + e.message, true); }
    lastHash = location.hash;
  }
  window.addEventListener('hashchange', function () {
    if (UMA.guard && !UMA.guard()) { history.replaceState(null, '', lastHash || '#dashboard'); return; }
    route();
  });
  window.addEventListener('beforeunload', function (e) { if (UMA.guard && !UMA.guard(true)) { e.preventDefault(); e.returnValue = ''; } });
  function bindShell() {
    $$('[data-password]').forEach(function (b) { b.addEventListener('click', passwordDialog); });
    $('[data-logout]').addEventListener('click', function () {
      if (UMA.guard && !UMA.guard()) return;
      api('/logout', { body: {} }).then(function () { UMA.state.admin = null; UMA.state.csrf = null; currentSection = null; renderLogin(); }).catch(fail);
    });
    refreshBadges();
  }
  function refreshBadges() {
    if (!can('orders')) return;
    api('/dashboard').then(function (d) {
      var set = function (k, n) { var b = $('[data-badge="' + k + '"]'); if (b) { b.textContent = n; b.hidden = !n; } };
      set('orders', (d.newOrders || 0) + (d.newClicks || 0)); set('leads', d.newLeads || 0);
    }).catch(function () {});
  }
  UMA.refreshBadges = refreshBadges;
  setInterval(function () { if (UMA.state.admin && document.visibilityState === 'visible') refreshBadges(); }, 60000);

  function passwordDialog() {
    dialog('Смена пароля', '<input type="text" name="username" value="' + esc(UMA.state.admin.login) + '" autocomplete="username" hidden>' +
      field('Текущий пароль', '<input class="input" type="password" name="current" autocomplete="current-password">') +
      field('Новый пароль', '<input class="input" type="password" name="password" autocomplete="new-password" minlength="10">', 'Не короче 10 символов.') +
      field('Новый пароль ещё раз', '<input class="input" type="password" name="repeat" autocomplete="new-password">'), function (v) {
      if (v.password.length < 10) throw new Error('Новый пароль должен быть не короче 10 символов.');
      if (v.password !== v.repeat) throw new Error('Новые пароли не совпадают.');
      return api('/password', { body: { current: v.current, password: v.password } }).then(function (data) { UMA.state.admin = data.admin; toast('Пароль изменён'); currentSection = null; route(); });
    }, { submit: 'Сменить пароль' });
  }

  Object.assign(UMA, { api: api, toast: toast, fail: fail, esc: esc, money: money, date: date, day: day, $: $, $$: $$, field: field, input: input, textarea: textarea, select: select, check: check, values: values,
    pager: pager, bindPager: bindPager, dialog: dialog, confirm: confirmDialog, editor: editor, bindEditors: bindEditors, editorValue: editorValue, upload: upload, imageField: imageField, bindImages: bindImages,
    productPicker: productPicker, download: download, can: can, renderLogin: renderLogin });

  UMA.start = function () {
    api('/me').then(function (data) {
      if (!data.admin) return renderLogin();
      UMA.state.admin = data.admin; UMA.state.csrf = data.csrf; route();
    }).catch(function (e) { root.innerHTML = '<p class="admin-loading">' + esc(e.message) + '</p>'; });
  };
})();
