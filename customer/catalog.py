"""Read the atomically published storefront snapshot, without executing JS.

Manual catalogue corrections and discount rules from the admin are applied on
top of the snapshot, exactly as the storefront applies them (customer/rules.py).
"""
import json
from pathlib import Path
import threading
from urllib.parse import quote
from .rules import apply_overrides, quote as price_quote
from .urls import category_slugs, product_path, token

MAIN_CATEGORIES = ['Кольца', 'Обручальные', 'Серьги', 'Колье', 'Браслеты', 'Цепи', 'Подвесы', 'Кресты и образки', 'Броши', 'Подарки', 'Столовое серебро', 'Аксессуары']


class Catalog:
    def __init__(self, path, public_url, extra=None):
        self.path = Path(path); self.base = public_url.rstrip('/'); self.lock = threading.RLock(); self.stamp = None
        self.extra = extra  # () -> (version, overrides, rules)
        self.rules = []; self.salons = []; self.salon_rows = []; self.meta = {}
        self.paths = {}; self.tokens = {}; self.category_slugs = {}; self.category_names = {}; self.detail_files = {}

    def refresh(self):
        stat = self.path.stat()
        version, overrides, rules = self.extra() if self.extra else (0, {}, [])
        stamp = (stat.st_mtime_ns, stat.st_size, version)
        with self.lock:
            if stamp == self.stamp:
                return
            source = self.path.read_text(); decoder = json.JSONDecoder()

            def value(name, default=None):
                marker = 'window.' + name + ' = '
                if marker not in source:
                    return default
                return decoder.raw_decode(source.split(marker, 1)[1].lstrip())[0]
            products, offers, aliases = apply_overrides(value('UM_PRODUCTS', []), value('UM_1C_OFFERS', []), value('UM_MODEL_ALIASES', {}), overrides)
            self.products = {p['id']: p for p in products}; self.offers = {o['id']: o for o in offers}; self.aliases = aliases
            self.salon_rows = value('UM_SALONS', []); self.salons = [s.get('addr', '') for s in self.salon_rows]
            self.meta = value('UM_CATALOG_SOURCE', {}) or {}
            self.rules = rules
            self.by_model = {}
            for o in offers:
                self.by_model.setdefault(o['modelId'], []).append(o)
            self.detail_files = value('UM_DETAIL_FILES', {}) or {}
            # Адреса: /catalog/<раздел>/ и /catalog/<раздел>/<название>-<код>/ (customer/urls.py).
            self.category_slugs = category_slugs(list(dict.fromkeys(MAIN_CATEGORIES + [p.get('c') for p in products if p.get('c')])))
            self.category_names = {v: k for k, v in self.category_slugs.items()}
            self.paths = {p['id']: product_path(self.category_slugs.get(p.get('c'), 'drugoe'), p.get('n', ''), p['id']) for p in products}
            self.tokens = {token(m): m for m in self.paths}
            for old, new in aliases.items():
                self.tokens.setdefault(token(old), new)
            self.stamp = stamp

    def canonical(self, model):
        self.refresh(); return self.aliases.get(model, model)

    def product(self, model):
        with self.lock:
            self.refresh(); return self.products.get(self.aliases.get(model, model))

    def all_products(self):
        with self.lock:
            self.refresh(); return list(self.products.values())

    def variants(self, model):
        with self.lock:
            self.refresh(); return list(self.by_model.get(model, []))

    def item(self, model, source=''):
        with self.lock:
            self.refresh(); model = self.aliases.get(model, model); p = self.products.get(model)
            if not p or p.get('hidden'):
                return None
            variants = self.by_model.get(model, [])
            if source:
                v = self.offers.get(source)
                if not v or v['modelId'] != model:
                    return None
                price = price_quote(p, v, self.rules)[0]; stock = v['stock']; size = v.get('size', ''); label = 'Размер ' + size.replace('.', ',') if size else 'Безразмерное изделие'
                if v.get('weight'):
                    label += ' · ' + v['weight'] + ' г'
                varies = False
            else:
                available = [v for v in variants if any(v['stock'])]; priced = available or variants
                prices = [price_quote(p, v, self.rules)[0] for v in priced]
                price = min(prices) if prices else price_quote(p, None, self.rules)[0]; stock = p['st']; label = 'Цена модели'; varies = len(set(prices)) > 1
            image = p['img']
            if not image.startswith('assets/'):
                image = 'assets/products/' + image
            url = self.base + self.paths.get(model, '/product.html?id=' + quote(model, safe='')) + ('?variant=' + quote(source, safe='') if source else '')
            return dict(modelId=model, sourceId=source, name=p['n'], article=p['art'], price=price, fromPrice=varies, inStock=any(stock), sizeLabel=label, url=url, image=self.base + '/' + quote(image, safe='/'))

    def order_line(self, model, source=''):
        """Price and stock for one order line, always from the published snapshot and active rules, never from the browser."""
        with self.lock:
            self.refresh(); model = self.aliases.get(model, model); p = self.products.get(model)
            if not p or p.get('hidden'):
                return None
            variants = self.by_model.get(model, [])
            if source:
                v = self.offers.get(source)
                if not v or v['modelId'] != model:
                    return None
            elif len(variants) == 1:
                v = variants[0]
            elif not variants:
                v = None
            else:
                return None
            price, base, percent, rule = price_quote(p, v, self.rules)
            stock = list(v['stock'] if v else p['st'])
            image = p['img'] if p['img'].startswith('assets/') else 'assets/products/' + p['img']
            url = self.base + self.paths.get(model, '/product.html?id=' + quote(model, safe='')) + ('?variant=' + quote(v['id'], safe='') if v else '')
            return dict(modelId=model, sourceId=v['id'] if v else '', name=p['n'], category=p.get('c', ''), article=(v or {}).get('article') or p.get('art', ''), size=(v or {}).get('size', ''), weight=(v or {}).get('weight', ''), assay=(v or {}).get('assay', ''),
                        price=price, basePrice=base, discount=percent, rule=rule or '', stock=sum(stock), salons=stock, url=url, image=self.base + '/' + quote(image, safe='/'))

    def find_article(self, article):
        """Offers whose 1C article matches, for adding an item to an order in the admin."""
        key = str(article).strip().lower().replace(' ', '')
        with self.lock:
            self.refresh()
            return [o for o in self.offers.values() if key and str(o.get('article', '')).lower().replace(' ', '') == key and not self.products.get(o['modelId'], {}).get('hidden')]
