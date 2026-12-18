/* Каталог: фильтры, адресуемое состояние, мобильная панель и страницы.
   Отбор, счётчики фильтров и порядок считает сервер (customer/storefront.py, та же логика, что была здесь):
   страница получает только 24 украшения, а не весь каталог. Адрес раздела — /catalog/koltsa/, фильтры — в параметрах. */
(function () {
  'use strict';
  var ui = window.UM_UI, catalog = window.UM_CATALOG;
  var grid = document.getElementById('grid');
  if (!grid || !ui || !catalog) return;
  var $ = function (s, root) { return (root || document).querySelector(s); };
  var $$ = function (s, root) { return Array.from((root || document).querySelectorAll(s)); };
  var esc = ui.esc;
  var salons = ui.salons;
  var perPage = 24;
  var groupKeys = ['c', 'm', 's', 'a', 'w', 'salon', 'size'];
  var panel = $('#filters-panel');
  var form = $('#filter-form');
  var filterButton = $('#filters-btn');
  var mobile = window.matchMedia('(max-width: 1024px)');
  var draft = null;
  var returnFocus = null;
  var savedBodyOverflow = '';
  var modalOpen = false;
  var known = {};
  var loaded = {};
  var shownResult = null;
  var seq = 0, draftSeq = 0, draftTimer = null;
  var boot = (window.UM_PAGE || {}).catalog || null;
  var firstTitle = document.title;

  function empty() { return { c: [], m: [], s: [], a: [], w: [], salon: [], size: [], min: null, max: null, stock: false, q: '', sort: 'new', page: 1 }; }
  function clone(value) { return JSON.parse(JSON.stringify(value)); }
  function amount(value) {
    if (value === null || value === '') return null;
    var n = Number(value);
    return Number.isFinite(n) && n >= 0 ? Math.round(n) : null;
  }
  function noun(n) {
    var last = n % 10, hundred = n % 100;
    return last === 1 && hundred !== 11 ? 'украшение' : (last >= 2 && last <= 4 && (hundred < 12 || hundred > 14) ? 'украшения' : 'украшений');
  }

  function buildOptions(values) {
    groupKeys.forEach(function (key) {
      known[key] = values[key] || [];
      var box = $('[data-f="' + key + '"]');
      if ((key === 'size' || key === 'a' || key === 'w') && !known[key].length) return;
      box.hidden = false;
      $('.fgroup__options', box).innerHTML = known[key].map(function (value) {
        var label = key === 'size' ? value.replace('.', ',') : key === 'a' ? value + ' проба' : value;
        return '<label class="fopt"><input type="checkbox" name="' + key + '" value="' + esc(value) + '"><span>' + esc(label) + '</span><span class="n num" aria-hidden="true"></span></label>';
      }).join('');
    });
  }

  function readURL() {
    var params = new URLSearchParams(window.location.search);
    var value = empty();
    var pathCategory = catalog.categoryOf(window.location.pathname);
    groupKeys.forEach(function (key) {
      var raw = params.getAll(key);
      if (key === 'c' && pathCategory) raw = [pathCategory].concat(raw);
      value[key] = Array.from(new Set(raw.map(function (x) {
        if (key !== 'salon') return x;
        var salon = salons.find(function (s) { return s.addr === x || (s.aliases || []).includes(x); });
        return salon ? salon.addr : x;
      }))).filter(function (x) { return known[key].includes(x) || (key === 'salon' && x.length > 0 && x.length <= 100); });
    });
    value.q = (params.get('q') || '').trim().slice(0, 200);
    value.min = amount(params.get('min'));
    value.max = amount(params.get('max'));
    value.stock = params.get('stock') === '1';
    value.sort = ['asc', 'desc', 'popular'].includes(params.get('sort')) ? params.get('sort') : 'new';
    value.page = Math.max(1, Math.floor(Number(params.get('page')) || 1));
    return value;
  }

  // Параметры запроса к серверу и адрес страницы: один раздел — в пути (/catalog/koltsa/), остальное — в параметрах.
  function query(value) {
    var params = new URLSearchParams();
    if (value.q) params.set('q', value.q);
    groupKeys.forEach(function (key) { value[key].forEach(function (v) { params.append(key, v); }); });
    if (value.min !== null) params.set('min', value.min);
    if (value.max !== null) params.set('max', value.max);
    if (value.stock) params.set('stock', '1');
    if (value.sort !== 'new') params.set('sort', value.sort);
    if (value.page > 1) params.set('page', value.page);
    return params;
  }
  function urlFor(value) {
    var params = query(value), path = '/catalog/', urls = window.UM_CATEGORY_URLS || {};
    if (value.c.length === 1 && urls[value.c[0]]) { path = urls[value.c[0]]; params.delete('c'); }
    var text = params.toString();
    return path + (text ? '?' + text : '');
  }
  function fetchResult(value) {
    var key = query(value).toString();
    if (!loaded[key]) loaded[key] = catalog.page(key).catch(function (error) { delete loaded[key]; throw error; });
    return loaded[key];
  }
  function invalidPrice(value) { return value.min !== null && value.max !== null && value.min > value.max; }

  function updateCounts(value, result) {
    if (result) {
      groupKeys.forEach(function (key) {
        var counts = (result.counts || {})[key] || {};
        $$('[name="' + key + '"]', form).forEach(function (input) { $('.n', input.parentElement).textContent = counts[input.value] || 0; });
      });
      $('#filters-apply').textContent = 'Показать ' + result.total + ' ' + noun(result.total);
    }
    $('#filters-apply').disabled = invalidPrice(value);
    $('#price-error').hidden = !invalidPrice(value);
    $('#pmax').setAttribute('aria-invalid', invalidPrice(value) ? 'true' : 'false');
  }
  // Счётчики для ещё не применённых фильтров (мобильная панель, цена при вводе).
  function countDraft(value) {
    updateCounts(value);
    clearTimeout(draftTimer);
    if (invalidPrice(value)) return;
    draftTimer = setTimeout(function () {
      var mine = ++draftSeq;
      fetchResult(Object.assign(clone(value), { page: 1 })).then(function (result) { if (mine === draftSeq) updateCounts(value, result); }, function () {});
    }, 150);
  }
  function syncControls(value, result) {
    groupKeys.forEach(function (key) {
      $$('[name="' + key + '"]', form).forEach(function (input) { input.checked = value[key].includes(input.value); });
      if (value[key].length) $('[data-f="' + key + '"]').open = true;
    });
    $('#pmin').value = value.min === null ? '' : value.min;
    $('#pmax').value = value.max === null ? '' : value.max;
    $('#only-stock').checked = value.stock;
    $('#sort').value = value.sort;
    updateCounts(value, result);
  }
  function chips(value) {
    var items = [];
    groupKeys.forEach(function (key) {
      value[key].forEach(function (v) { items.push({ key: key, val: v, label: key === 'size' ? 'Размер ' + v.replace('.', ',') : key === 'a' ? 'Проба ' + v : key === 'w' ? 'Плетение: ' + v : v }); });
    });
    if (value.q) items.unshift({ key: 'q', val: '', label: 'Поиск: ' + value.q });
    if (value.min !== null || value.max !== null) items.push({ key: 'price', val: '', label: (value.min !== null ? 'От ' + ui.rub(value.min) : '') + (value.min !== null && value.max !== null ? ' · ' : '') + (value.max !== null ? 'До ' + ui.rub(value.max) : '') });
    if (value.stock) items.push({ key: 'stock', val: '', label: 'В наличии' });
    return items;
  }
  function draw(result) {
    shownResult = result;
    var current = result.products, total = result.total, pages = result.pages;
    state.page = Math.min(result.state.page, pages);
    var start = (state.page - 1) * perPage;
    grid.innerHTML = current.length ? current.map(ui.itemHtml).join('') : '<div class="empty"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-search"/></svg><div><h2 class="d3">Украшения не найдены</h2><p class="lede">Попробуйте другой запрос или уберите часть фильтров.</p></div><button class="btn btn--ink" type="button" data-clear-catalog>Показать весь каталог</button></div>';
    grid.setAttribute('aria-busy', 'false'); grid.classList.remove('is-loading');
    var items = chips(state);
    $('#chips').innerHTML = items.map(function (chip) {
      return '<button class="chip" type="button" data-key="' + chip.key + '" data-value="' + esc(chip.val) + '" aria-label="Убрать: ' + esc(chip.label) + '"><span>' + esc(chip.label) + '</span><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-close"/></svg></button>';
    }).join('') + (items.length > 1 ? '<button class="chip chip--clear" data-clear-catalog type="button">Сбросить всё</button>' : '');
    $('#filters-n').textContent = items.filter(function (item) { return item.key !== 'q'; }).length || '';
    $('#found').textContent = total + ' ' + noun(total);
    $('#shown').textContent = total ? (start + 1) + '–' + (start + current.length) : '0';
    $('#total').textContent = total;
    var single = !state.q && state.c.length === 1 ? state.c[0] : '';
    $('#catalog-title').textContent = state.q ? 'Результаты поиска' : single || 'Каталог украшений';
    var categoryInfo = single ? (((window.UM_SITE || {}).categories || {})[single] || {}) : {};
    $('#catalog-description').textContent = state.q ? 'Украшения по запросу «' + state.q + '»' : (categoryInfo.description || 'Кольца, серьги и другие украшения. Выберите металл, вставку и удобный салон.');
    // Заголовок вкладки с сервера (SEO раздела) остаётся, пока покупатель не сменил раздел или поиск.
    if (state.q) document.title = 'Поиск: ' + state.q + ' — Ювелирный мир';
    else if (single) document.title = catalog.categoryOf(window.location.pathname) === single && firstTitle.indexOf(single) === 0 ? firstTitle : single + ' — Ювелирный мир';
    else document.title = 'Каталог украшений — Ювелирный мир';
    var pager = $('#pager');
    pager.hidden = pages === 1;
    var visiblePages = Array.from(new Set([1, state.page - 1, state.page, state.page + 1, pages]))
      .filter(function (page) { return page > 0 && page <= pages; }).sort(function (a,b) { return a-b; });
    pager.innerHTML = visiblePages.map(function (page, index) {
      var gap = index && page - visiblePages[index - 1] > 1 ? '<span class="pager__gap" aria-hidden="true">…</span>' : '';
      return gap + (page === state.page ? '<span aria-current="page" aria-label="Страница ' + page + '">' + page + '</span>' : '<a href="' + esc(urlFor(Object.assign({}, state, { page: page }))) + '" data-page="' + page + '" aria-label="Страница ' + page + '">' + page + '</a>');
    }).join('');
    syncControls(modalOpen && draft ? draft : state, result);
    document.dispatchEvent(new CustomEvent('um:products-rendered'));
  }
  function load(value) {
    var mine = ++seq;
    var timer = setTimeout(function () { if (mine === seq) { grid.setAttribute('aria-busy', 'true'); grid.classList.add('is-loading'); } }, 150);
    fetchResult(value).then(function (result) {
      clearTimeout(timer);
      if (mine === seq) draw(result);
    }, function (error) {
      clearTimeout(timer);
      if (mine !== seq) return;
      grid.setAttribute('aria-busy', 'false'); grid.classList.remove('is-loading');
      grid.innerHTML = '<div class="empty"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-search"/></svg><div><h2 class="d3">Каталог не загрузился</h2><p class="lede">' + esc(error.message) + '</p></div><button class="btn btn--ink" type="button" data-retry-catalog>Повторить</button></div>';
    });
  }
  function commit(next, historyMode) {
    state = next;
    var url = urlFor(state);
    if (url !== window.location.pathname + window.location.search) window.history[historyMode === 'replace' ? 'replaceState' : 'pushState'](null, '', url);
    load(state);
  }
  function readControls(base) {
    var next = clone(base);
    groupKeys.forEach(function (key) { next[key] = $$('[name="' + key + '"]:checked', form).map(function (input) { return input.value; }); });
    next.min = amount($('#pmin').value);
    next.max = amount($('#pmax').value);
    next.stock = $('#only-stock').checked;
    next.page = 1;
    return next;
  }
  function onFilterChange() {
    var next = readControls(draft || state);
    if (modalOpen) { draft = next; countDraft(draft); }
    else if (invalidPrice(next)) updateCounts(next);
    else commit(next);
  }

  function cleanupModal() {
    if (!modalOpen) return;
    modalOpen = false;
    draft = null;
    clearTimeout(draftTimer); draftSeq++;
    document.body.style.overflow = savedBodyOverflow;
    filterButton.setAttribute('aria-expanded', 'false');
    syncControls(state, shownResult);
    if (returnFocus && returnFocus.isConnected) returnFocus.focus({ preventScroll: true });
    returnFocus = null;
  }
  function closePanel() {
    if (!modalOpen) return;
    panel.close();
    cleanupModal();
  }
  function openPanel() {
    if (!mobile.matches || modalOpen) return;
    returnFocus = document.activeElement;
    draft = clone(state);
    syncControls(draft, shownResult);
    savedBodyOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    modalOpen = true;
    filterButton.setAttribute('aria-expanded', 'true');
    if (panel.open) panel.close();
    panel.showModal();
    $('#filters-close').focus();
  }

  var state = empty();
  function start(values) {
    buildOptions(values);
    state = readURL();
    if (boot && boot.state && query(boot.state).toString() === query(state).toString()) {
      loaded[query(state).toString()] = Promise.resolve(Object.assign({}, boot, { products: boot.ids.map(catalog.get).filter(Boolean) }));
    }
    form.addEventListener('change', onFilterChange);
    // Цена: счётчики обновляются при вводе, применяется по уходу из поля или Enter.
    [$('#pmin'), $('#pmax')].forEach(function (input) {
      input.addEventListener('input', function () { countDraft(readControls(draft || state)); });
    });
    $('#sort').addEventListener('change', function () { commit(Object.assign({}, state, { sort: this.value, page: 1 })); });
    filterButton.addEventListener('click', openPanel);
    $('#filters-close').addEventListener('click', closePanel);
    panel.addEventListener('cancel', function (event) { event.preventDefault(); closePanel(); });
    panel.addEventListener('keydown', function (event) {
      if (!modalOpen || event.key !== 'Tab') return;
      var focusable = $$('button:not([disabled]), input:not([disabled]), select:not([disabled]), summary, a[href], [tabindex]:not([tabindex="-1"])', panel).filter(function (el) {
        return el.getClientRects().length > 0;
      });
      var first = focusable[0], last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    });
    panel.addEventListener('close', cleanupModal);
    panel.addEventListener('click', function (event) {
      if (!modalOpen || event.target !== panel) return;
      var rect = panel.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) closePanel();
    });
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      var next = readControls(draft || state);
      if (invalidPrice(next)) { $('#pmax').focus(); return; }
      closePanel();
      commit(next);
    });
    $('#filters-reset').addEventListener('click', function () {
      var next = empty(); next.q = state.q; next.sort = state.sort;
      if (modalOpen) { draft = next; syncControls(draft); countDraft(draft); }
      else commit(next);
    });
    document.addEventListener('click', function (event) {
      if (event.target.closest('[data-retry-catalog]')) { load(state); return; }
      var clear = event.target.closest('[data-clear-catalog]');
      if (clear) { var next = empty(); next.sort = state.sort; commit(next); grid.focus({ preventScroll: true }); return; }
      var chip = event.target.closest('#chips [data-key]');
      if (!chip) return;
      var value = clone(state), key = chip.dataset.key;
      if (key === 'q') value.q = '';
      else if (key === 'price') value.min = value.max = null;
      else if (key === 'stock') value.stock = false;
      else value[key] = value[key].filter(function (v) { return v !== chip.dataset.value; });
      value.page = 1;
      commit(value);
      var nextChip = $('#chips button');
      (nextChip || grid).focus({ preventScroll: true });
    });
    $('#pager').addEventListener('click', function (event) {
      var link = event.target.closest('[data-page]');
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      commit(Object.assign({}, state, { page: Number(link.dataset.page) }));
      grid.scrollIntoView({ behavior: 'instant', block: 'start' });
      grid.focus({ preventScroll: true });
    });
    window.addEventListener('popstate', function () { closePanel(); state = readURL(); load(state); });
    function syncLayout() {
      if (modalOpen) closePanel();
      if (mobile.matches) { if (panel.open) panel.close(); }
      else if (!panel.open) panel.show();
    }
    mobile.addEventListener('change', syncLayout);
    syncLayout();
    commit(state, 'replace');
  }
  if (boot && boot.known) start(boot.known);
  else catalog.page('known=1').then(function (result) { start(result.known); }, function () { grid.innerHTML = '<div class="empty"><div><h2 class="d3">Каталог не загрузился</h2><p class="lede">Обновите страницу.</p></div></div>'; });
})();
