/* Админ-панель: баннеры на главной (слайдер). Перенесено из прежнего admin.js без изменения логики. */
(function () {
  'use strict';
  var U = window.UMA, esc = U.esc, toast = U.toast, fail = U.fail, api = U.api, day = U.day;
  var state = { banners: [], today: '', draft: null, original: '', notes: { image: [], image_mobile: [] } };
  var DESKTOP = { w: 1440, h: 472 }, MOBILE = { w: 390, h: 476 };
  var EMPTY = { id: '', active: true, kicker: '', title: '', text: '', button: '', link: '', theme: 'light', align: 'left', image: '', image_mobile: '', focus: 50, alt: '', starts: '', ends: '' };
  var STATUS = { live: 'Показывается', planned: 'Запланирован', ended: 'Показ завершён', off: 'Выключен' };
  var MAX_FILE = 20 * 1024 * 1024;
  var icons = {
    up: '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 7.5 6 4l3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>',
    down: '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>'
  };
  var main = null;
  function $(s) { return main.querySelector(s); }
  function $$(s) { return Array.prototype.slice.call(main.querySelectorAll(s)); }

  // ---------- Список ----------
  function loadList() {
    return api('/banners').then(function (data) { state.banners = data.banners; state.today = data.today; state.draft = null; renderList(); }).catch(fail);
  }
  function statusText(b) {
    if (b.status === 'planned') return 'Запланирован с ' + day(b.starts);
    if (b.status === 'ended') return 'Показ завершён ' + day(b.ends);
    return STATUS[b.status];
  }
  function period(b) {
    if (b.starts && b.ends) return 'с ' + day(b.starts) + ' по ' + day(b.ends);
    if (b.starts) return 'с ' + day(b.starts);
    if (b.ends) return 'по ' + day(b.ends);
    return 'без срока';
  }
  function renderList() {
    U.guard = null;
    var live = state.banners.filter(function (b) { return b.status === 'live'; }).length;
    var rows = state.banners.map(function (b, i) {
      var meta = [b.kicker, b.button ? 'кнопка «' + b.button + '»' : '', b.link ? '→ ' + b.link : ''].filter(Boolean).join(' · ');
      return '<li class="banner-row' + (b.status === 'live' ? '' : ' is-off') + '" data-id="' + esc(b.id) + '">' +
        '<div class="banner-row__order"><button class="iconbtn-sm" type="button" data-move="-1" aria-label="Поднять выше"' + (i === 0 ? ' disabled' : '') + '>' + icons.up + '</button><b>' + (i + 1) + '</b><button class="iconbtn-sm" type="button" data-move="1" aria-label="Опустить ниже"' + (i === state.banners.length - 1 ? ' disabled' : '') + '>' + icons.down + '</button></div>' +
        '<img class="banner-row__thumb" src="' + esc(b.image) + '" alt="" loading="lazy">' +
        '<div class="banner-row__info"><span class="banner-row__title' + (b.title ? '' : ' is-empty') + '">' + esc(b.title || 'Без заголовка') + '</span>' +
        (meta ? '<span class="banner-row__meta">' + esc(meta) + '</span>' : '') +
        '<span class="banner-row__status"><span class="chip chip--' + b.status + '">' + esc(statusText(b)) + '</span><span>Показ: ' + esc(period(b)) + '</span></span></div>' +
        '<div class="banner-row__actions"><button class="btn btn--line btn--sm" type="button" data-edit>Изменить</button></div></li>';
    }).join('');
    var body = '<div class="admin-head"><div><h1>Баннеры на главной</h1><p>Слайдер вверху главной страницы. Баннеры меняются по очереди в этом порядке. ' +
      'На сайте сейчас ' + (live ? 'показывается ' + live + ' из ' + state.banners.length : 'ни одного баннера: слайдер скрыт') + '. Изменения видны на сайте сразу после сохранения.</p></div>' +
      '<button class="btn btn--ink" type="button" data-new>Добавить баннер</button></div>' +
      (rows ? '<ol class="banner-list">' + rows + '</ol>' : '<div class="admin-empty"><p>Баннеров пока нет, поэтому слайдер на главной скрыт.</p><button class="btn btn--ink" type="button" data-new>Добавить первый баннер</button></div>');
    main = U.mount(body);
    $$('[data-new]').forEach(function (b) { b.addEventListener('click', function () { openEditor(null); }); });
    $$('.banner-row').forEach(function (row) {
      var id = row.getAttribute('data-id');
      row.querySelector('[data-edit]').addEventListener('click', function () { openEditor(id); });
      Array.prototype.forEach.call(row.querySelectorAll('[data-move]'), function (btn) {
        btn.addEventListener('click', function () { move(id, Number(btn.getAttribute('data-move'))); });
      });
    });
  }
  function move(id, step) {
    var ids = state.banners.map(function (b) { return b.id; }), i = ids.indexOf(id), j = i + step;
    if (j < 0 || j >= ids.length) return;
    ids.splice(j, 0, ids.splice(i, 1)[0]);
    api('/banners/order', { method: 'POST', body: { ids: ids } }).then(function (data) {
      state.banners = data.banners; renderList();
      var btn = $('.banner-row[data-id="' + id + '"] [data-move="' + step + '"]');
      if (btn && !btn.disabled) btn.focus();
      toast('Порядок сохранён');
    }).catch(fail);
  }

  // ---------- Редактор ----------
  function openEditor(id) {
    var found = state.banners.filter(function (b) { return b.id === id; })[0];
    var d = Object.assign({}, EMPTY, found || {});
    state.draft = {}; Object.keys(EMPTY).forEach(function (k) { state.draft[k] = d[k]; });
    state.original = JSON.stringify(state.draft); state.notes = { image: [], image_mobile: [] };
    renderEditor(); window.scrollTo(0, 0);
  }
  function dirty() { return state.draft && JSON.stringify(state.draft) !== state.original; }
  function leaveOk() { return !dirty() || window.confirm('Изменения в баннере не сохранены. Уйти без сохранения?'); }

  function seg(name, options) {
    return '<div class="seg" role="radiogroup">' + options.map(function (o) {
      return '<label><input type="radio" name="' + name + '" value="' + o[0] + '"' + (state.draft[name] === o[0] ? ' checked' : '') + '><span>' + o[1] + '</span></label>';
    }).join('') + '</div>';
  }
  function text(name, label, hint, placeholder, max) {
    return '<label class="field"><span class="field__label">' + label + '</span><input class="input" name="' + name + '" value="' + esc(state.draft[name]) + '" maxlength="' + max + '"' + (placeholder ? ' placeholder="' + esc(placeholder) + '"' : '') + '>' + (hint ? '<p class="field__hint">' + hint + '</p>' : '') + '</label>';
  }
  function upload(kind) {
    var key = kind === 'desktop' ? 'image' : 'image_mobile', src = state.draft[key];
    var title = kind === 'desktop' ? 'Фото для компьютера' : 'Фото для телефона <small>— необязательно</small>';
    var hint = kind === 'desktop'
      ? 'Горизонтальное, от 1920 px по ширине. Пропорции как на прежнем сайте — около 2,4 : 1 (например, 1920 × 815). JPG, PNG или WebP до 20 МБ.'
      : 'Вертикальное, около 4 : 5 (например, 1080 × 1350). Если не загружать, на телефоне будет видна середина фото для компьютера.';
    return '<div class="field"><span class="field__label">' + title + '</span>' +
      '<div class="upload upload--' + kind + '" data-drop="' + kind + '">' +
      (src ? '<img class="upload__thumb" src="' + esc(src) + '" alt="">' : '<span class="upload__thumb">Нет фото</span>') +
      '<div class="upload__body"><div class="upload__btns"><label class="upload__pick"><input type="file" accept="image/jpeg,image/png,image/webp" data-file="' + kind + '"><span>' + (src ? 'Заменить' : 'Выбрать файл') + '</span></label>' +
      (src && kind === 'mobile' ? '<button class="linkbtn" type="button" data-clear="mobile">Убрать</button>' : '') + '</div>' +
      '<p class="field__hint">или перетащите файл сюда</p>' +
      (state.notes[key].length ? '<ul class="upload__notes">' + state.notes[key].map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') + '</ul>' : '') +
      '</div></div><p class="field__hint">' + hint + '</p></div>';
  }
  function renderEditor() {
    var d = state.draft, isNew = !d.id;
    document.title = (isNew ? 'Новый баннер' : 'Баннер') + ' — админ-панель Ювелирного мира';
    var form = '<form class="editor__form" novalidate>' +
      '<div class="editor__section"><h2>Фото</h2>' + upload('desktop') + upload('mobile') +
      '<div class="field"><span class="field__label">Какая часть фото важнее</span><div class="range"><input type="range" name="focus" min="0" max="100" step="1" value="' + d.focus + '" aria-label="Положение фото по горизонтали"><div class="range__scale"><span>левая</span><span>середина</span><span>правая</span></div></div><p class="field__hint">На узких экранах фото обрезается по бокам. Сдвиньте, чтобы украшение или лицо не ушло за край, и проверьте превью справа.</p></div>' +
      text('alt', 'Описание фото', 'Для поисковиков и незрячих покупателей. Например: «Кольцо с бриллиантом в бархатной коробке».', '', 200) + '</div>' +
      '<div class="editor__section"><h2>Текст на баннере</h2>' +
      text('kicker', 'Надпись над заголовком', '', 'с 13 по 30 ноября', 80) +
      text('title', 'Заголовок', '', 'Дни шоппинга', 120) +
      text('text', 'Текст <small>— необязательно</small>', '', 'Скидки на украшения с бриллиантами', 260) +
      '<div class="editor__row">' + text('button', 'Текст кнопки', '', 'Скидка 20% и 60%', 40) + text('link', 'Ссылка', '', 'catalog.html', 500) + '</div>' +
      '<p class="field__hint" style="margin-top:-8px">Ссылка открывается по кнопке и по клику на баннер. Можно вставить адрес страницы этого сайта, например <code>catalog.html?c=Кольца</code>, или полный адрес https://…</p>' +
      '<div class="field"><span class="field__label">Цвет текста</span>' + seg('theme', [['light', 'Светлый — для тёмного фото'], ['dark', 'Тёмный — для светлого фото']]) + '</div>' +
      '<div class="field"><span class="field__label">Где расположить текст</span>' + seg('align', [['left', 'Слева'], ['center', 'По центру'], ['right', 'Справа']]) + '</div></div>' +
      '<div class="editor__section"><h2>Показ на сайте</h2>' +
      '<div class="editor__row"><label class="field"><span class="field__label">Показывать с</span><input class="input" type="date" name="starts" value="' + esc(d.starts) + '"></label><label class="field"><span class="field__label">по (включительно)</span><input class="input" type="date" name="ends" value="' + esc(d.ends) + '"></label></div>' +
      '<p class="field__hint" style="margin-top:-8px">Пустые даты — без ограничений. Даты считаются по времени Тюмени: баннер сам появится и сам скроется.</p>' +
      '<label class="check"><input type="checkbox" name="active"' + (d.active ? ' checked' : '') + '> Показывать на сайте</label></div>' +
      '<div class="editor__actions"><button class="btn btn--ink" type="submit">' + (isNew ? 'Добавить баннер' : 'Сохранить') + '</button><button class="linkbtn" type="button" data-cancel>Отмена</button>' +
      (isNew ? '' : '<button class="linkbtn linkbtn--danger" type="button" data-delete>Удалить баннер</button>') + '</div></form>';
    var preview = '<div class="editor__preview"><div class="preview-card"><div class="preview-card__head"><b>Компьютер</b><span>так баннер выглядит на экране шириной 1440 px</span></div><div class="preview-frame" data-preview="desktop"></div></div>' +
      '<div class="preview-card"><div class="preview-pair"><div><div class="preview-card__head"><b>Телефон</b></div><div class="preview-frame" data-preview="mobile"></div></div>' +
      '<p class="preview-note">На телефоне текст опускается вниз, а фото обрезается по бокам. Если важная часть фото пропадает, загрузите отдельное вертикальное фото для телефона или сдвиньте ползунок «Какая часть фото важнее».<br><br>Точки и стрелки слайдера на сайте появляются, когда баннеров больше одного.</p></div></div></div>';
    main = U.mount('<a class="admin-back" href="#banners" data-back>← Все баннеры</a><div class="admin-head"><div><h1>' + (isNew ? 'Новый баннер' : 'Изменить баннер') + '</h1></div></div><div class="editor">' + form + preview + '</div>');
    U.guard = function (silent) { return silent ? !dirty() : leaveOk(); };
    bindEditor(); drawPreview();
  }
  function slideHTML(mobile) {
    var d = state.draft, img = mobile && d.image_mobile ? d.image_mobile : d.image;
    var copy = (d.kicker ? '<p class="hero-slide__kicker">' + esc(d.kicker) + '</p>' : '') + (d.title ? '<h2 class="hero-slide__title">' + esc(d.title) + '</h2>' : '') +
      (d.text ? '<p class="hero-slide__text">' + esc(d.text) + '</p>' : '') + (d.button ? '<span class="btn hero-slide__btn">' + esc(d.button) + '</span>' : '');
    var size = mobile ? MOBILE : DESKTOP;
    return '<div class="hero-slider" style="width:' + size.w + 'px;height:' + size.h + 'px" aria-hidden="true"><div class="hero-slider__track"><div class="hero-slide hero-slide--' + d.theme + ' hero-slide--' + d.align + ' is-active" style="--focus:' + d.focus + '%">' +
      (img ? '<div class="hero-slide__media"><img src="' + esc(img) + '" alt=""></div>' : '<div class="admin-noimg">Загрузите фото</div>') +
      (copy ? '<div class="shell hero-slide__body"><div class="hero-slide__copy">' + copy + '</div></div>' : '') + '</div></div></div>';
  }
  function fit() {
    if (!main) return;
    $$('[data-preview]').forEach(function (frame) {
      var size = frame.getAttribute('data-preview') === 'mobile' ? MOBILE : DESKTOP;
      var k = frame.clientWidth / size.w, inner = frame.firstElementChild;
      frame.style.height = Math.round(size.h * k) + 'px';
      if (inner) inner.style.transform = 'scale(' + k + ')';
    });
  }
  function drawPreview() {
    $('[data-preview="desktop"]').innerHTML = slideHTML(false);
    $('[data-preview="mobile"]').innerHTML = slideHTML(true);
    fit();
  }
  var observer = window.ResizeObserver ? new ResizeObserver(fit) : null;
  window.addEventListener('resize', fit);

  function bindEditor() {
    var form = $('.editor__form');
    if (observer) { observer.disconnect(); $$('[data-preview]').forEach(function (f) { observer.observe(f); }); }
    form.addEventListener('input', function (e) {
      var t = e.target, d = state.draft;
      if (!t.name || t.type === 'file') return;
      if (t.type === 'checkbox') d[t.name] = t.checked;
      else if (t.name === 'focus') d.focus = Number(t.value);
      else d[t.name] = t.value.replace(/[\r\n]+/g, ' ');
      drawPreview();
    });
    var link = form.elements.namedItem('link');
    link.addEventListener('change', function () {
      var v = link.value.trim();
      if (v.indexOf(location.origin + '/') === 0) v = v.slice(location.origin.length + 1);
      link.value = v; state.draft.link = v;
    });
    $$('[data-file]').forEach(function (input) {
      input.addEventListener('change', function () { if (input.files[0]) send(input.getAttribute('data-file'), input.files[0]); });
    });
    $$('[data-drop]').forEach(function (zone) {
      var kind = zone.getAttribute('data-drop');
      ['dragenter', 'dragover'].forEach(function (n) { zone.addEventListener(n, function (e) { e.preventDefault(); zone.classList.add('is-drag'); }); });
      ['dragleave', 'drop'].forEach(function (n) { zone.addEventListener(n, function () { zone.classList.remove('is-drag'); }); });
      zone.addEventListener('drop', function (e) { e.preventDefault(); var f = e.dataTransfer.files[0]; if (f) send(kind, f); });
    });
    var clear = $('[data-clear="mobile"]');
    if (clear) clear.addEventListener('click', function () { state.draft.image_mobile = ''; state.notes.image_mobile = []; rerender(); });
    form.addEventListener('submit', function (e) { e.preventDefault(); save(); });
    $('[data-cancel]').addEventListener('click', back);
    $('[data-back]').addEventListener('click', function (e) { e.preventDefault(); back(); });
    var del = $('[data-delete]');
    if (del) del.addEventListener('click', function () {
      if (!window.confirm('Удалить этот баннер? Его нельзя будет восстановить. Если нужно лишь временно скрыть баннер, снимите галочку «Показывать на сайте».')) return;
      api('/banners/delete', { method: 'POST', body: { id: state.draft.id } }).then(function (data) {
        state.banners = data.banners; state.draft = null; renderList(); toast('Баннер удалён');
      }).catch(fail);
    });
  }
  function rerender() {
    var y = window.scrollY; renderEditor(); window.scrollTo(0, y);
  }
  function back() { if (!leaveOk()) return; state.draft = null; renderList(); window.scrollTo(0, 0); }
  function send(kind, file) {
    var key = kind === 'desktop' ? 'image' : 'image_mobile';
    if (['image/jpeg', 'image/png', 'image/webp'].indexOf(file.type) < 0) { toast('Загрузите фото в формате JPG, PNG или WebP.', true); return; }
    if (file.size > MAX_FILE) { toast('Файл больше 20 МБ. Уменьшите фото и загрузите снова.', true); return; }
    var pick = $('[data-drop="' + kind + '"] .upload__pick span');
    if (pick) pick.textContent = 'Загрузка…';
    api('/upload?kind=' + kind, { method: 'POST', file: file }).then(function (data) {
      state.draft[key] = data.image; state.notes[key] = data.notes || [];
      rerender(); toast('Фото загружено. Не забудьте сохранить баннер.');
    }).catch(function (e) { fail(e); rerender(); });
  }
  function save() {
    var btn = $('.editor__actions [type="submit"]'); btn.disabled = true;
    api('/banners/save', { method: 'POST', body: { banner: state.draft } }).then(function (data) {
      var isNew = !state.draft.id;
      state.banners = data.banners; state.draft = null; renderList(); window.scrollTo(0, 0);
      toast(isNew ? 'Баннер добавлен' : 'Баннер сохранён');
    }).catch(function (e) { btn.disabled = false; fail(e); });
  }

  U.register('banners', { title: 'Баннеры', render: function () { loadList(); } });
})();
