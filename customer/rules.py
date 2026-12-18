"""Discount rules and manual catalogue corrections shared by the server and the storefront.

The same semantics live in preview/pricing.js and the generated /site-config.js:
the highest-priority matching rule wins, discounts never add up, and a rule with
0% is an exclusion («без скидки»).
"""
import copy
import re

RULE_KEYS = ('c', 'm', 's', 'a', 'w', 'art', 'id')


def norm(value):
    return re.sub(r'\s+', ' ', str(value)).strip().lower().replace('ё', 'е')


def assay_of(product, offer):
    found = re.search(r'\d{3}', str((offer or {}).get('assay') or '')) or re.search(r'\b(\d{3})\b', str(product.get('m') or ''))
    return found.group(0) if found else ''


def actual(product, offer, key):
    if key == 'a':
        return [assay_of(product, offer)]
    if key == 'art':
        return [norm(x).replace(' ', '') for x in [(offer or {}).get('article'), product.get('art')] if x]
    if key == 'id':
        return [product.get('id')]
    return [product.get(key)]


def matches(rule, product, offer):
    base = (offer or {}).get('price', product.get('p'))
    if rule.get('min') is not None and base < rule['min']:
        return False
    if rule.get('max') is not None and base > rule['max']:
        return False
    for key in RULE_KEYS:
        wanted = (rule.get('when') or {}).get(key) or []
        if not wanted:
            continue
        have = {norm(v).replace(' ', '') if key == 'art' else norm(v) for v in actual(product, offer, key) if v}
        want = {norm(v).replace(' ', '') if key == 'art' else norm(v) for v in wanted}
        if not have & want:
            return False
    return True


def quote(product, offer, rules):
    """(price, base, percent, rule id) for one offer or a model without offers."""
    base = (offer or {}).get('price', product.get('p'))
    chosen = None
    for rule in sorted(rules, key=lambda r: r.get('priority', 0)):
        if matches(rule, product, offer):
            chosen = rule
    percent = chosen['percent'] if chosen else 0
    price = min(base, max(1, round(base * (100 - percent) / 100))) if percent else base
    return price, base, (percent if price < base else 0), (chosen or {}).get('id')


def apply_overrides(products, offers, aliases, overrides):
    """Return products, offers and aliases after manual merges, splits and hiding."""
    overrides = overrides or {}
    merges = dict(overrides.get('merges') or {})
    moves = dict(overrides.get('moves') or {})
    hidden = set(overrides.get('hidden') or [])
    by_id = {p['id']: p for p in products}
    aliases = dict(aliases or {})

    def target(model):
        seen = set()
        while model in merges and model not in seen and merges[model] in by_id:
            seen.add(model)
            model = merges[model]
        return model

    created = {}
    for spec in overrides.get('models') or []:
        source = by_id.get(target(spec.get('from', '')))
        if source and spec.get('id') and spec['id'] not in by_id:
            clone = copy.deepcopy(source)
            clone.update(id=spec['id'], sourceIds=[], detailSource=source.get('detailSource', source['id']))
            if spec.get('n'):
                clone['n'] = spec['n']
            created[spec['id']] = clone
    result_offers = []
    for offer in offers:
        offer = dict(offer)
        offer['modelId'] = target(offer['modelId'])
        if offer['id'] in moves and (moves[offer['id']] in by_id or moves[offer['id']] in created):
            offer['modelId'] = target(moves[offer['id']])
        result_offers.append(offer)
    merged_away = {m for m in merges if target(m) != m}
    for model in merged_away:
        aliases[model] = target(model)
    for old, new in list(aliases.items()):
        aliases[old] = target(new)
    result_products = [p for p in products if p['id'] not in merged_away] + list(created.values())
    stock = {}
    for offer in result_offers:
        total = stock.setdefault(offer['modelId'], [0] * len(offer['stock']))
        stock[offer['modelId']] = [a + b for a, b in zip(total, offer['stock'])]
    final = []
    for product in result_products:
        product = dict(product)
        if product['id'] in stock:
            product['st'] = stock[product['id']]
        if product['id'] in hidden:
            product['hidden'] = True
        final.append(product)
    return final, result_offers, aliases
