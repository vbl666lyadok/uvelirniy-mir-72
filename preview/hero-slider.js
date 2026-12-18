/* Слайдер баннеров на главной: автопрокрутка, точки, стрелки, свайп, пауза. Разметку отдаёт сервер. */
(function () {
  'use strict';
  var root = document.querySelector('[data-hero-slider]');
  if (!root) return;
  var slides = Array.prototype.slice.call(root.querySelectorAll('.hero-slide'));
  if (slides.length < 2) return;
  var DELAY = 6500, current = 0, timer = null, paused = false, hovered = false, focused = false;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var pauseIcon = '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2" y="1.5" width="2.6" height="9" fill="currentColor"/><rect x="7.4" y="1.5" width="2.6" height="9" fill="currentColor"/></svg>';
  var playIcon = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 1.5v9l7.5-4.5z" fill="currentColor"/></svg>';

  function button(cls, label, html) {
    var b = document.createElement('button');
    b.type = 'button'; b.className = cls; b.setAttribute('aria-label', label); b.innerHTML = html || '';
    root.appendChild(b); return b;
  }
  var prev = button('hero-slider__arrow hero-slider__arrow--prev', 'Предыдущий баннер', arrow);
  var next = button('hero-slider__arrow hero-slider__arrow--next', 'Следующий баннер', arrow);
  var dotsBox = document.createElement('div');
  dotsBox.className = 'hero-slider__dots';
  var dots = slides.map(function (_, i) {
    var d = document.createElement('button');
    d.type = 'button'; d.className = 'hero-slider__dot'; d.setAttribute('aria-label', 'Баннер ' + (i + 1) + ' из ' + slides.length);
    d.addEventListener('click', function () { show(i); restart(); });
    dotsBox.appendChild(d); return d;
  });
  root.appendChild(dotsBox);
  var pauseBtn = button('hero-slider__pause', 'Остановить прокрутку', pauseIcon);

  function show(i) {
    current = (i + slides.length) % slides.length;
    slides.forEach(function (s, n) {
      var on = n === current;
      s.classList.toggle('is-active', on);
      if (on) { s.removeAttribute('aria-hidden'); s.removeAttribute('inert'); }
      else { s.setAttribute('aria-hidden', 'true'); s.setAttribute('inert', ''); }
      var img = s.querySelector('img[loading="lazy"]');
      if (on && img) img.loading = 'eager';
    });
    dots.forEach(function (d, n) { d.setAttribute('aria-current', n === current ? 'true' : 'false'); });
    // Заранее подгружаем следующий слайд, чтобы смена была без пустого кадра.
    var upcoming = slides[(current + 1) % slides.length].querySelector('img[loading="lazy"]');
    if (upcoming) upcoming.loading = 'eager';
  }
  function stop() { clearTimeout(timer); timer = null; }
  function restart() {
    stop();
    if (paused || hovered || focused || reduce || document.hidden) return;
    timer = setTimeout(function () { show(current + 1); restart(); }, DELAY);
  }
  prev.addEventListener('click', function () { show(current - 1); restart(); });
  next.addEventListener('click', function () { show(current + 1); restart(); });
  pauseBtn.addEventListener('click', function () {
    paused = !paused;
    pauseBtn.innerHTML = paused ? playIcon : pauseIcon;
    pauseBtn.setAttribute('aria-label', paused ? 'Запустить прокрутку' : 'Остановить прокрутку');
    restart();
  });
  if (reduce) { paused = true; pauseBtn.innerHTML = playIcon; pauseBtn.setAttribute('aria-label', 'Запустить прокрутку'); }
  root.addEventListener('mouseenter', function () { hovered = true; stop(); });
  root.addEventListener('mouseleave', function () { hovered = false; restart(); });
  root.addEventListener('focusin', function () { focused = true; stop(); });
  root.addEventListener('focusout', function (e) { if (!root.contains(e.relatedTarget)) { focused = false; restart(); } });
  document.addEventListener('visibilitychange', restart);
  root.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowLeft') { show(current - 1); restart(); }
    if (e.key === 'ArrowRight') { show(current + 1); restart(); }
  });

  // Свайп на телефоне; клик после свайпа не открывает ссылку баннера.
  var startX = null, startY = 0, swiped = false;
  root.addEventListener('pointerdown', function (e) { if (e.pointerType !== 'mouse') { startX = e.clientX; startY = e.clientY; swiped = false; } });
  root.addEventListener('pointerup', function (e) {
    if (startX === null) return;
    var dx = e.clientX - startX, dy = e.clientY - startY; startX = null;
    if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy) * 1.3) { swiped = true; show(current + (dx < 0 ? 1 : -1)); restart(); }
  });
  root.addEventListener('pointercancel', function () { startX = null; });
  root.addEventListener('click', function (e) { if (swiped) { e.preventDefault(); swiped = false; } }, true);

  show(0); restart();
})();
