/* ============================================================
   liquid-glass.js — настоящее преломление, а не просто blur.
   Метод: карта смещения в <feImage> + <feDisplacementMap>,
   подставленная в backdrop-filter (kube.io/blog/liquid-glass-css-svg).

   Для каждого элемента [data-glass] считается своя карта:
     1. SDF скруглённого прямоугольника → расстояние до кромки;
     2. по кромке идёт фаска — четверть окружности радиуса bezel;
     3. для точки фаски берётся наклон поверхности, закон Снелля
        даёт угол преломления, отсюда — вектор смещения пикселя фона;
     4. вектор нормируется и пишется в каналы R (X) и G (Y),
        scale фильтра = максимальному смещению в пикселях;
     5. отдельная карта бликов кладётся поверх режимом screen.

   SVG-фильтр в backdrop-filter умеет только Chromium. Везде остальное
   элемент остаётся на CSS-стекле из style.css — деградация тихая.
   ============================================================ */
(function () {
  'use strict';

  var IOR = 1.48;          // показатель преломления стекла
  var MAX_MAP = 1400;      // потолок разрешения карты, px
  var supported = detect();

  function detect() {
    if (typeof CSS === 'undefined' || !CSS.supports) return false;
    if (!CSS.supports('backdrop-filter', 'blur(2px)') &&
        !CSS.supports('-webkit-backdrop-filter', 'blur(2px)')) return false;
    var ua = navigator.userAgent;
    var chromium = /Chrome|Chromium|Edg\//.test(ua) && !/OPR\//.test(ua);
    var appleWebkit = /^((?!chrome|android|crios|edg).)*safari/i.test(ua);
    return chromium && !appleWebkit;
  }

  /* Знаковое расстояние до скруглённого прямоугольника.
     Отрицательное внутри. Заодно отдаём внешнюю нормаль. */
  function sdf(px, py, w, h, r) {
    var cx = px - w / 2, cy = py - h / 2;
    var sx = cx < 0 ? -1 : 1, sy = cy < 0 ? -1 : 1;
    var qx = Math.abs(cx) - (w / 2 - r);
    var qy = Math.abs(cy) - (h / 2 - r);
    var ax = Math.max(qx, 0), ay = Math.max(qy, 0);
    var d = Math.min(Math.max(qx, qy), 0) + Math.sqrt(ax * ax + ay * ay) - r;
    var nx, ny;
    if (qx > 0 && qy > 0) {
      var l = Math.sqrt(qx * qx + qy * qy) || 1;
      nx = sx * qx / l; ny = sy * qy / l;
    } else if (qx > qy) { nx = sx; ny = 0; }
    else { nx = 0; ny = sy; }
    return { d: d, nx: nx, ny: ny };
  }

  /* Карта смещения + карта бликов для прямоугольника w×h.
     spec — сила блика: на светлой бумаге белый блик по режиму screen
     легко уходит в пересвет, поэтому там его приглушаем. */
  function buildMaps(w, h, radius, bezel, spec) {
    var scaleDown = Math.min(1, MAX_MAP / Math.max(w, h));
    var mw = Math.max(8, Math.round(w * scaleDown));
    var mh = Math.max(8, Math.round(h * scaleDown));
    var r = radius * scaleDown;
    var b = Math.max(2, bezel * scaleDown);

    var n = mw * mh;
    var magn = new Float32Array(n);
    var dirX = new Float32Array(n);
    var dirY = new Float32Array(n);
    var specA = new Float32Array(n);
    var maxMag = 0;

    // Свет падает сверху-слева
    var lx = -0.62, ly = -0.78;

    for (var y = 0; y < mh; y++) {
      for (var x = 0; x < mw; x++) {
        var i = y * mw + x;
        var s = sdf(x + 0.5, y + 0.5, mw, mh, r);
        var inside = -s.d;                       // >0 внутри стекла
        if (inside <= 0) continue;

        var u = inside / b;                      // 0 у кромки, 1 у конца фаски
        if (u >= 1) continue;                    // плоская середина не преломляет

        var t = 1 - u;                           // 1 у кромки
        var z = Math.sqrt(Math.max(1e-5, 1 - t * t));  // высота поверхности фаски
        var slope = t / z;                             // dz/dx
        var th1 = Math.atan(slope);                    // угол падения к нормали
        var sin2 = Math.sin(th1) / IOR;
        var th2 = Math.asin(Math.min(1, sin2));
        var m = z * b * Math.tan(th1 - th2);           // боковой снос луча, px

        magn[i] = m;
        dirX[i] = s.nx; dirY[i] = s.ny;
        if (m > maxMag) maxMag = m;

        // Блик: узкая полоса вдоль кромки, ярче там, где нормаль смотрит на свет
        var band = Math.exp(-Math.pow((u - 0.10) / 0.16, 2));
        var dot = s.nx * lx + s.ny * ly;
        var lit = Math.pow(Math.max(0, dot), 2.2) + 0.28 * Math.pow(Math.max(0, -dot), 5);
        specA[i] = Math.min(1, band * lit * 1.35) * spec;
      }
    }

    if (maxMag < 0.05) return null;

    var dCanvas = document.createElement('canvas');
    dCanvas.width = mw; dCanvas.height = mh;
    var dImg = dCanvas.getContext('2d').createImageData(mw, mh);
    var sCanvas = document.createElement('canvas');
    sCanvas.width = mw; sCanvas.height = mh;
    var sImg = sCanvas.getContext('2d').createImageData(mw, mh);

    for (var k = 0; k < n; k++) {
      var norm = magn[k] / maxMag;
      var o = k * 4;
      dImg.data[o]     = Math.round(128 + dirX[k] * norm * 127);
      dImg.data[o + 1] = Math.round(128 + dirY[k] * norm * 127);
      dImg.data[o + 2] = 128;
      dImg.data[o + 3] = 255;

      var a = Math.round(specA[k] * 255);
      sImg.data[o] = 255; sImg.data[o + 1] = 252; sImg.data[o + 2] = 246;
      sImg.data[o + 3] = a;
    }
    dCanvas.getContext('2d').putImageData(dImg, 0, 0);
    sCanvas.getContext('2d').putImageData(sImg, 0, 0);

    return {
      map: dCanvas.toDataURL(),
      spec: sCanvas.toDataURL(),
      scale: maxMag / scaleDown,   // смещение возвращаем в CSS-пиксели элемента
      w: w, h: h
    };
  }

  var defsSvg = null;
  function defs() {
    if (defsSvg) return defsSvg;
    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('width', '0'); svg.setAttribute('height', '0');
    svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden';
    document.body.appendChild(svg);
    defsSvg = svg;
    return svg;
  }

  function svgEl(name, attrs) {
    var el = document.createElementNS('http://www.w3.org/2000/svg', name);
    for (var k in attrs) {
      if (k === 'href') el.setAttributeNS('http://www.w3.org/1999/xlink', 'href', attrs[k]);
      el.setAttribute(k, attrs[k]);
    }
    return el;
  }

  var seq = 0;

  function apply(el) {
    var rect = el.getBoundingClientRect();
    var w = Math.round(rect.width), h = Math.round(rect.height);
    if (!w || !h) return;
    if (el._lgW === w && el._lgH === h) return;
    el._lgW = w; el._lgH = h;

    var cs = getComputedStyle(el);
    var radius = parseFloat(cs.borderTopLeftRadius) || 0;
    if (radius > Math.min(w, h) / 2) radius = Math.min(w, h) / 2;
    var bezel = parseFloat(el.dataset.bezel || '') || Math.max(10, Math.min(28, Math.min(w, h) * 0.34));
    if (bezel > Math.min(w, h) / 2) bezel = Math.min(w, h) / 2;
    var blur = parseFloat(el.dataset.blur || '') || 9;
    var spec = el.dataset.spec !== undefined ? parseFloat(el.dataset.spec) : 1;
    if (!(spec >= 0)) spec = 1;

    var maps = buildMaps(w, h, radius, bezel, spec);
    if (!maps) return;

    var id = el._lgId || (el._lgId = 'lg-' + (++seq));
    var old = document.getElementById(id);
    if (old) old.remove();

    var f = svgEl('filter', {
      id: id, x: '0', y: '0', width: w, height: h,
      filterUnits: 'userSpaceOnUse', primitiveUnits: 'userSpaceOnUse',
      'color-interpolation-filters': 'sRGB'
    });
    f.appendChild(svgEl('feGaussianBlur', { in: 'SourceGraphic', stdDeviation: blur, result: 'soft' }));
    f.appendChild(svgEl('feColorMatrix', { in: 'soft', type: 'saturate', values: '1.45', result: 'rich' }));
    f.appendChild(svgEl('feImage', {
      href: maps.map, x: '0', y: '0', width: w, height: h,
      preserveAspectRatio: 'none', result: 'dmap'
    }));
    f.appendChild(svgEl('feDisplacementMap', {
      in: 'rich', in2: 'dmap', scale: maps.scale.toFixed(2),
      xChannelSelector: 'R', yChannelSelector: 'G', result: 'refracted'
    }));
    f.appendChild(svgEl('feImage', {
      href: maps.spec, x: '0', y: '0', width: w, height: h,
      preserveAspectRatio: 'none', result: 'spec'
    }));
    f.appendChild(svgEl('feBlend', { in: 'refracted', in2: 'spec', mode: 'screen' }));

    defs().appendChild(f);
    el.style.backdropFilter = 'url(#' + id + ')';
    el.style.webkitBackdropFilter = 'url(#' + id + ')';
    el.classList.add('is-liquid');
  }

  function run() {
    var nodes = document.querySelectorAll('[data-glass]');
    for (var i = 0; i < nodes.length; i++) apply(nodes[i]);
  }

  function init() {
    if (!supported) {
      document.documentElement.classList.add('no-liquid');
      return;
    }
    document.documentElement.classList.add('has-liquid');
    run();
    var t;
    var ro = window.ResizeObserver ? new ResizeObserver(function () {
      clearTimeout(t); t = setTimeout(run, 120);
    }) : null;
    if (ro) {
      var nodes = document.querySelectorAll('[data-glass]');
      for (var i = 0; i < nodes.length; i++) ro.observe(nodes[i]);
    } else {
      window.addEventListener('resize', function () { clearTimeout(t); t = setTimeout(run, 160); });
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
