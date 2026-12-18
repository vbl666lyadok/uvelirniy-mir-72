"""Витрина без полного снимка каталога в браузере.

Раньше каждая страница скачивала весь каталог (data.js, 7,5 МБ). Теперь сервер:
- фильтрует, сортирует и считает фильтры каталога (та же логика, что была в preview/catalog.js);
- отдаёт только нужные товары: карточку с похожими, подборку главной, корзину, избранное;
- подсказывает поиск.
Товары уходят в браузер в прежнем виде (как в data.js), поэтому цены и варианты на странице
считают те же variants.js и pricing.js, что и раньше. Скидки при фильтрации по цене — rules.py.
"""
import json
import math
import random
import re
import threading
from collections import Counter, OrderedDict

from .rules import assay_of, quote as price_quote
from .urls import split_product

MAIN = ['Кольца', 'Обручальные', 'Серьги', 'Колье', 'Браслеты', 'Цепи', 'Подвесы']
SUGGEST = MAIN + ['Кресты и образки', 'Броши', 'Подарки', 'Столовое серебро', 'Аксессуары']
GROUPS = ['c', 'm', 's', 'a', 'w', 'salon', 'size']
VARIANT_KEYS = ('a', 'salon', 'size')
PER_PAGE = 24
SORTS = ('asc', 'desc', 'popular')
META = ('source', 'date', 'products', 'offers', 'inStock', 'inStockOffers')


def norm(value):
    return re.sub(r'\s+', ' ', str(value or '').lower().replace('ё', 'е')).strip()


def suggest_norm(value):
    return norm(re.sub(r'[«»"]', ' ', str(value or '')))


def js_number(x):
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def size_of(offer):
    """Размер как в variants.js (normalizeSize): «16,50» → «16.5»."""
    raw = offer.get('size')
    if raw is None or raw == '':
        return ''
    if offer.get('sizeLabel') is True:
        return str(raw)
    text = str(raw).strip().replace(',', '.', 1)
    if re.fullmatch(r'\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)+', text):
        return text
    if re.fullmatch(r'\d{1,3}(?:\.\d{1,2})?–\d{1,3}(?:\.\d{1,2})?', text):
        ends = [float(x) for x in text.split('–')]
        if 0 < ends[0] < ends[1]:
            return '–'.join(js_number(e) for e in ends)
    if re.fullmatch(r'\d{1,3}(?:\.\d{1,2})?', text) and float(text) > 0:
        return js_number(float(text))
    return text


def size_key(value):
    try:
        return (0, float(value), value)
    except ValueError:
        return (1, 0, value)


def amount(value):
    if value in (None, ''):
        return None
    try:
        n = float(value)
    except ValueError:
        return None
    return int(math.floor(n + 0.5)) if math.isfinite(n) and n >= 0 else None


def thumb(image, width=400):
    """Адрес уменьшенной копии фото 1С (customer/images.py); прочие фото — как есть."""
    image = image if image.startswith('assets/') else 'assets/products/' + image
    name = image[len('assets/1c/media/'):] if image.startswith('assets/1c/media/') else ''
    return '/img/' + str(width) + '/' + name if re.fullmatch(r'[0-9a-f]{64}\.(?:jpe?g|png|gif|webp)', name, re.I) else '/' + image


def script_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/').replace('<!--', '<\\!--')


class Storefront:
    def __init__(self, catalog, static, backoffice=None):
        self.catalog = catalog; self.static = static; self.backoffice = backoffice
        self.lock = threading.RLock(); self.stamp = None; self.results = OrderedDict(); self.details = {}

    # ---------- Подготовка каталога (один раз на снимок и набор скидок) ----------
    def data(self):
        c = self.catalog
        with c.lock:
            c.refresh()
            if self.stamp == c.stamp:
                return self.prepared
            rows, by_id = [], {}
            for order, p in enumerate(c.products.values()):
                if p.get('hidden'):
                    continue
                offers = c.by_model.get(p['id'], [])
                variants = [(size_of(o), assay_of(p, o), tuple(o['stock']), price_quote(p, o, c.rules)[0]) for o in offers]
                if variants:
                    shown = [v for v in variants if any(v[2])] or variants
                    price = min(v[3] for v in shown); varies = len({v[3] for v in shown}) > 1
                    stock = [sum(x) for x in zip(*(v[2] for v in variants))]
                    candidates = variants
                else:
                    price = price_quote(p, None, c.rules)[0]; varies = False; stock = list(p.get('st') or [])
                    candidates = [('', assay_of(p, {}), tuple(stock), price)]
                articles = [str(o.get('article') or '') for o in offers]
                row = dict(id=p['id'], c=p.get('c'), m=p.get('m'), s=p.get('s'), w=p.get('w'), order=order, price=price, varies=varies,
                           stock=any(stock), pop=len(p.get('sourceIds') or []) * 2 + sum(stock), sources=len(p.get('sourceIds') or []),
                           candidates=candidates, text=norm(' '.join(str(x or '') for x in [p.get('n'), p.get('art'), p.get('c'), p.get('m'), p.get('s'), p.get('w'), '', ' '.join(articles)])),
                           stext=suggest_norm(' '.join(str(x) for x in [p.get('n'), p.get('c'), p.get('m'), p.get('s'), p.get('w') or ''] + [a for a in [p.get('art')] + articles if a])),
                           name=suggest_norm(p.get('n')), articles=[suggest_norm(a) for a in [p.get('art')] + articles if a])
                rows.append(row); by_id[p['id']] = row
            salons = [s.get('addr', '') for s in c.salon_rows]
            weaves = Counter(r['w'] for r in rows if r['w'])
            known = dict(
                c=list(dict.fromkeys(MAIN + [r['c'] for r in rows if r['c']])),
                m=list(dict.fromkeys(r['m'] for r in rows if r['m'])),
                s=list(dict.fromkeys(r['s'] for r in rows if r['s'])),
                a=sorted({v[1] for r in rows for v in r['candidates'] if v[1]}, key=size_key),
                w=sorted(weaves, key=lambda w: (-weaves[w], w)),
                salon=salons,
                size=sorted({v[0] for r in rows for v in r['candidates'] if v[0]}, key=size_key))
            aliases = {}
            for s in c.salon_rows:
                for name in [s.get('addr', '')] + list(s.get('aliases') or []):
                    aliases[name] = s.get('addr', '')
            self.prepared = dict(rows=rows, by_id=by_id, known=known, salon_index={a: i for i, a in enumerate(salons)}, salon_aliases=aliases)
            self.results.clear(); self.details.clear(); self.stamp = c.stamp
            return self.prepared

    # ---------- Каталог: фильтры как в preview/catalog.js ----------
    def parse(self, query, category=None):
        d = self.data(); value = {k: [] for k in GROUPS}
        for key in GROUPS:
            items = []
            for x in query.get(key, []):
                if key == 'salon':
                    x = d['salon_aliases'].get(x, x)
                if x not in items and (x in d['known'][key] or (key == 'salon' and 0 < len(x) <= 100)):
                    items.append(x)
            value[key] = items
        if category and category not in value['c']:
            value['c'].insert(0, category)
        first = lambda k: (query.get(k) or [''])[0]
        value['q'] = first('q').strip()[:200]
        value['min'] = amount(first('min')); value['max'] = amount(first('max'))
        value['stock'] = first('stock') == '1'
        value['sort'] = first('sort') if first('sort') in SORTS else 'new'
        try:
            page = float(first('page') or 0)
        except ValueError:
            page = 0
        value['page'] = max(1, int(math.floor(page)) if math.isfinite(page) and page else 1)
        return value

    def variant_ok(self, v, value, omit, index):
        size, assay, stock, price = v
        return ((omit == 'size' or not value['size'] or size in value['size']) and
                (omit == 'a' or not value['a'] or assay in value['a']) and
                (omit == 'salon' or not value['salon'] or any(index.get(addr) is not None and index[addr] < len(stock) and stock[index[addr]] > 0 for addr in value['salon'])) and
                (not value['stock'] or any(stock)) and (value['min'] is None or price >= value['min']) and (value['max'] is None or price <= value['max']))

    def matches(self, r, value, omit, index):
        for key in ('c', 'm', 's', 'w'):
            if omit != key and value[key] and r[key] not in value[key]:
                return False
        return any(self.variant_ok(v, value, omit, index) for v in r['candidates'])

    def listing(self, query, category=None, known=False):
        d = self.data(); value = self.parse(query, category); index = d['salon_index']
        key = json.dumps({k: v for k, v in value.items() if k != 'page'}, ensure_ascii=False, sort_keys=True)
        with self.lock:
            cached = self.results.get(key)
            if cached:
                self.results.move_to_end(key)
        if not cached:
            words = norm(value['q']).split(' ') if value['q'] else []
            rows = [r for r in d['rows'] if all(w in r['text'] for w in words)] if words else d['rows']
            found = [r for r in rows if self.matches(r, value, None, index)]
            if value['sort'] == 'asc':
                found.sort(key=lambda r: r['price'])
            elif value['sort'] == 'desc':
                found.sort(key=lambda r: -r['price'])
            elif value['sort'] == 'popular':
                found.sort(key=lambda r: -r['pop'])
            counts = {}
            for group in GROUPS:
                tally = Counter()
                for r in rows:
                    if not self.matches(r, value, group, index):
                        continue
                    if group in VARIANT_KEYS:
                        labels = set()
                        for v in r['candidates']:
                            if not self.variant_ok(v, value, group, index):
                                continue
                            if group == 'size':
                                labels.add(v[0])
                            elif group == 'a':
                                if v[1]:
                                    labels.add(v[1])
                            else:
                                labels.update(d['known']['salon'][i] for i, q in enumerate(v[2]) if q and i < len(d['known']['salon']))
                        tally.update(labels)
                    else:
                        tally[r[group]] += 1
                counts[group] = {k: n for k, n in tally.items() if k}
            cached = dict(ids=[r['id'] for r in found], counts=counts)
            with self.lock:
                self.results[key] = cached
                while len(self.results) > 200:
                    self.results.popitem(last=False)
        total = len(cached['ids']); pages = max(1, math.ceil(total / PER_PAGE)); value['page'] = min(value['page'], pages)
        ids = cached['ids'][(value['page'] - 1) * PER_PAGE: value['page'] * PER_PAGE]
        result = dict(state=value, total=total, pages=pages, ids=ids, counts=cached['counts'], **self.payload(ids))
        if known:
            result['known'] = d['known']
        return result

    # ---------- Товары для страницы в прежнем формате data.js ----------
    def payload(self, ids):
        c = self.catalog; d = self.data(); products, offers, aliases, missing, seen = [], [], {}, [], set()
        with c.lock:
            for requested in ids:
                model = c.aliases.get(requested, requested); p = c.products.get(model)
                if not p or p.get('hidden'):
                    missing.append(requested); continue
                if model != requested:
                    aliases[requested] = model
                if model in seen:
                    continue
                seen.add(model)
                item = {k: v for k, v in p.items() if k != 'sourceIds'}
                item['u'] = c.paths.get(model, ''); item['pop'] = d['by_id'][model]['sources'] if model in d['by_id'] else 0
                products.append(item); offers.extend(c.by_model.get(model, []))
        return dict(products=products, offers=offers, aliases=aliases, missing=missing)

    def product_details(self, product):
        """Характеристики и фото из файла-корзины снимка (раньше браузер скачивал его отдельно)."""
        name = (self.catalog.detail_files or {}).get(product.get('detailBucket'))
        if not name:
            return {}
        with self.lock:
            bucket = self.details.get(name)
        if bucket is None:
            try:
                bucket = json.loads((self.static / name).read_text())
            except (OSError, ValueError):
                bucket = {}
            with self.lock:
                self.details[name] = bucket
        return bucket.get(product.get('detailSource') or product['id']) or {}

    def related(self, product, links):
        """Кандидаты для «Комплект» и «Похожие»: окончательный выбор делает product-page.js по тем же правилам."""
        d = self.data(); me = d['by_id'].get(product['id'])
        rows = [r for r in d['rows'] if r['id'] != product['id']]
        art = product.get('art'); base = (me or {}).get('price') or 1
        sets = [r['id'] for r in rows if art and self.catalog.products[r['id']].get('art') == art and r['c'] != product.get('c') and r['stock']][:4]

        def score(r):
            return (3 if r['m'] == product.get('m') else 0) + (3 if r['s'] and r['s'] == product.get('s') else 0) + (4 if product.get('w') and r['w'] == product.get('w') else 0) + 3 * min(r['price'], base) / max(r['price'], base, 1)
        similar = sorted((r for r in rows if r['c'] == product.get('c') and r['stock']), key=lambda r: -score(r))[:12]
        return list(dict.fromkeys(list(links.get('set') or []) + list(links.get('similar') or []) + sets + [r['id'] for r in similar]))

    def suggest(self, query):
        d = self.data(); q = suggest_norm(query)[:100]; words = q.split(' ')
        if len(q) < 2:
            return dict(categories=[], products=[], total=0)
        categories = [x for x in SUGGEST if suggest_norm(x).startswith(q) or any(len(w) > 2 and suggest_norm(x).startswith(w) for w in words)][:3]
        found = [r for r in d['rows'] if all(w in r['stext'] for w in words)]
        found.sort(key=lambda r: -((100 if q in r['articles'] else 0) + (30 if r['name'].startswith(q) else 15 if q in r['name'] else 0) + (10 if r['stock'] else 0) + min(r['sources'], 20) / 4))
        c = self.catalog; items = []
        for r in found[:6]:
            p = c.products[r['id']]
            items.append(dict(id=p['id'], n=p['n'], c=p.get('c', ''), art=p.get('art', ''), img=thumb(p['img']), price=r['price'], priceVaries=r['varies'], u=c.paths.get(p['id'], '')))
        return dict(categories=[dict(name=x, url=self.category_url(x)) for x in categories], products=items, total=len(found))

    def category_url(self, name):
        slug = self.catalog.category_slugs.get(name)
        return '/catalog/' + slug + '/' if slug else '/catalog/?c=' + name

    # ---------- Маршруты ----------
    def resolve(self, path):
        """('catalog', None) | ('catalog', 'Кольца') | ('product', product) | ('redirect', url) | None."""
        c = self.catalog; c.refresh(); parts = [x for x in path.split('/') if x]
        if not parts or parts[0] != 'catalog' or len(parts) > 3:
            return None
        if not path.endswith('/'):
            found = self.resolve(path + '/')
            return ('redirect', path + '/') if found and found[0] != 'redirect' else found
        if len(parts) == 1:
            return ('catalog', None)
        if len(parts) == 2:
            name = c.category_names.get(parts[1])
            return ('catalog', name) if name else None
        token = split_product(parts[2])
        model = c.tokens.get(token) if token else None
        product = c.products.get(model) if model else None
        if not product or product.get('hidden'):
            return None
        canonical = c.paths[product['id']]
        return ('product', product) if canonical == path else ('redirect', canonical)

    def legacy(self, path, query):
        """Старые адреса витрины: product.html?id=… и catalog.html?c=… → постоянный редирект."""
        from urllib.parse import urlencode
        if path == '/product.html':
            model = (query.get('id') or [''])[0]
            product = self.catalog.product(model) if model else None
            if not product or product.get('hidden'):
                return None
            variant = (query.get('variant') or [''])[0]
            if not variant and model != product['id'] and model.startswith('1c-'):
                variant = model[3:]
            return self.catalog.paths[product['id']] + ('?' + urlencode({'variant': variant}) if variant else '')
        if path == '/catalog.html':
            rest = [(k, v) for k, values in query.items() if k != 'demo' for v in values]
            cats = [v for k, v in rest if k == 'c']
            target = '/catalog/'
            if len(cats) == 1 and cats[0] in self.catalog.category_slugs:
                target = self.category_url(cats[0]); rest = [(k, v) for k, v in rest if k != 'c']
            return target + ('?' + urlencode(rest) if rest else '')
        return None

    # ---------- Данные страницы, подставляются вместо <script src="data.js"> ----------
    def boot(self, page=None, ids=(), details=None, extra_ids=()):
        c = self.catalog; c.refresh(); page = dict(page or {})
        data = self.payload(list(ids) + list(extra_ids))
        values = OrderedDict([
            ('UM_CATALOG_SOURCE', {k: c.meta[k] for k in META if k in c.meta} or {'source': '1C'}),
            ('UM_SALONS', c.salon_rows),
            ('UM_CATEGORY_URLS', {name: '/catalog/' + slug + '/' for name, slug in c.category_slugs.items()}),
            ('UM_PRODUCTS', data['products']), ('UM_1C_OFFERS', data['offers']), ('UM_MODEL_ALIASES', data['aliases']),
            ('UM_DETAIL_FILES', {}), ('UM_PRODUCT_DETAILS', details or {}), ('UM_PAGE', dict(page, partial=True))])
        return '<script>' + ''.join('window.' + k + '=' + script_json(v) + ';' for k, v in values.items()) + '</script>'

    def inject(self, html, boot):
        text = html.decode() if isinstance(html, bytes) else html
        text = re.sub(r'<script src="/?product-details\.js[^"]*"></script>\s*', '', text)
        text, n = re.subn(r'<script src="/?data\.js[^"]*"></script>', lambda _: boot, text, count=1)
        return text.encode()

    def catalog_boot(self, query, category):
        result = self.listing(query, category, known=True)
        for key in ('products', 'offers', 'aliases', 'missing'):
            result.pop(key)
        return self.boot(dict(kind='catalog', category=category, catalog=result), result['ids'])

    def product_boot(self, product, variant=''):
        links = {}
        if self.backoffice:
            links = (self.backoffice.product_links(product['id']) or {})
        details = self.product_details(product)
        return self.boot(dict(kind='product', product=product['id'], variant=variant), [product['id']], {product['id']: details} if details else {}, self.related(product, links))

    def home_boot(self, picks):
        d = self.data(); ids = [m for m in picks if m in d['by_id'] or self.catalog.canonical(m) in d['by_id']]
        if not ids:
            ids = [r['id'] for r in d['rows'] if r['stock']][:4]
        photos = {}
        for r in d['rows']:
            p = self.catalog.products[r['id']]
            if r['stock'] and p.get('whiteCategoryPhoto') is True and r['c']:
                photos.setdefault(r['c'], []).append(thumb(p['img']))
        photos = {k: random.sample(sorted(set(v)), min(8, len(set(v)))) for k, v in photos.items()}
        return self.boot(dict(kind='home', categoryPhotos=photos), ids)
