/* Применяет ручные правки каталога из админки к опубликованному снимку 1С.
   Сервер подставляет перед этим кодом window.UM_SITE (скидки, метки, салоны, настройки).
   Та же логика на сервере: customer/rules.py (apply_overrides). */
(function (w) {
  'use strict';
  var site = w.UM_SITE;
  if (!site || !Array.isArray(w.UM_PRODUCTS)) return;
  var o = site.overrides || {}, merges = o.merges || {}, moves = o.moves || {}, hidden = new Set(o.hidden || []);
  var byId = new Map(w.UM_PRODUCTS.map(function (p) { return [p.id, p]; }));
  function target(model) {
    var seen = new Set();
    while (merges[model] && !seen.has(model) && byId.has(merges[model])) { seen.add(model); model = merges[model]; }
    return model;
  }
  var created = new Map();
  (o.models || []).forEach(function (spec) {
    var source = byId.get(target(spec.from));
    if (!source || !spec.id || byId.has(spec.id)) return;
    created.set(spec.id, Object.assign(JSON.parse(JSON.stringify(source)), { id: spec.id, sourceIds: [], n: spec.n || source.n, detailSource: source.id }));
  });
  if (Array.isArray(w.UM_1C_OFFERS)) {
    w.UM_1C_OFFERS = w.UM_1C_OFFERS.map(function (offer) {
      var model = target(offer.modelId);
      if (moves[offer.id] && (byId.has(moves[offer.id]) || created.has(moves[offer.id]))) model = target(moves[offer.id]);
      return model === offer.modelId ? offer : Object.assign({}, offer, { modelId: model });
    });
  }
  var aliases = Object.assign({}, w.UM_MODEL_ALIASES || {});
  Object.keys(merges).forEach(function (m) { if (target(m) !== m) aliases[m] = target(m); });
  Object.keys(aliases).forEach(function (k) { aliases[k] = target(aliases[k]); });
  w.UM_MODEL_ALIASES = aliases;
  // Скрытые карточки и присоединённые к другим не показываются; ссылки на присоединённые ведут на итоговую карточку.
  w.UM_PRODUCTS = w.UM_PRODUCTS.filter(function (p) { return !hidden.has(p.id) && target(p.id) === p.id; }).concat(Array.from(created.values()).filter(function (p) { return !hidden.has(p.id); }));
  // Отделённая карточка берёт описание и фото из исходной.
  if (w.UM_DETAIL_FILES) created.forEach(function (p) { var src = byId.get(p.detailSource); if (src) p.detailBucket = src.detailBucket; });
  w.UM_SITE_LABEL_NAMES = { hit: 'Хит', 'new': 'Новинка', sale: 'Акция', exclusive: 'Эксклюзив' };
}(window));
