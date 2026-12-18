"""Conservative, explicitly frozen model associations. Never merge on refresh."""
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
import re
import unicodedata

FIELDS = ('Цвет металла', 'Проба металла', 'Вставка', 'Производитель',
          'Ширина', 'Форма', 'Стиль', 'Посадка', 'Вставка (Полный)')

def norm(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', value or '')).strip().casefold().replace('ё', 'е')

def identity(article, fields, kind):
    signature = dict(article=norm(article), kind=norm(kind), **{f:norm(fields.get(f)) for f in FIELDS})
    # Model-specific properties such as chain weave, clasp, icon and wire
    # gauge also distinguish articles. Absence keeps historical ring IDs stable.
    variant_fields = {'Размер', 'Вес в граммах', 'Штрихкод поставщика'}
    for label, value in fields.items():
        if label not in FIELDS and label not in variant_fields and value:
            signature['property:' + label] = norm(value)
    return signature

def create_registry(plan, photo_hashes):
    """One-time proposal accepted by the user. Price, weight, size are NOT keys."""
    offers = {o['modelId']:o for o in plan['offers']}
    candidates = defaultdict(list)
    for p in plan['products']:
        signature = p['modelIdentity']
        if not signature['article'] or not all(signature[f] for f in FIELDS[:4]) or not p['n']:
            continue
        digest = photo_hashes.get(p['img'].removeprefix('assets/1c/'))
        if not digest: continue
        key = (json.dumps(signature, sort_keys=True, ensure_ascii=False), norm(p['n']), digest)
        candidates[key].append(p)
    groups = []
    for (signature, title, digest), products in candidates.items():
        if len({offers[p['id']]['size'] for p in products}) < 2: continue
        members = sorted(p['sourceId'] for p in products)
        model = 'model-' + hashlib.sha256('\n'.join(members).encode()).hexdigest()[:20]
        groups.append(dict(modelId=model, sourceIds=members, identity=json.loads(signature),
                           evidence=dict(title=title, mainPhotoSha256=digest)))
    return dict(version=1, policy='strict-multisize-v1', groups=sorted(groups, key=lambda g:g['modelId']))

def apply_registry(plan, registry, photo_hashes=None):
    if registry.get('version') != 1: raise ValueError('Unsupported model registry')
    mapping, expected = {}, {}
    for group in registry['groups']:
        model = group['modelId']
        if not re.fullmatch(r'model-[a-zA-Z0-9-]+', model) or model in expected:
            raise ValueError('Invalid/duplicate model ID')
        if len(group['sourceIds']) < 2: raise ValueError('A model needs at least two members')
        expected[model] = group['identity']
        for source in group['sourceIds']:
            if source in mapping: raise ValueError('Source ID belongs to multiple models')
            mapping[source] = model
    result = deepcopy(plan)
    buckets = defaultdict(list)
    for p in result['products']:
        model = mapping.get(p['sourceId'], p['id'])
        if model in expected and p.get('modelIdentity') != expected[model]:
            raise ValueError('Model characteristics changed; review required: ' + p['sourceId'])
        buckets[model].append(p)
    # Preserve every stock-keeping record; mapping only changes the parent card.
    by_model = defaultdict(list)
    for offer in result['offers']:
        offer['modelId'] = mapping.get(offer['id'], offer['modelId'])
        by_model[offer['modelId']].append(offer)
    products, details = [], {}
    for model, members in buckets.items():
        p, d = combine_members(model, members, by_model[model], result['details'], photo_hashes)
        products.append(p); details[model] = d
    result['products'] = sorted(products, key=lambda p:(not any(p['st']), p['n'].casefold(), p['id']))
    result['details'] = details
    result['aliases'] = {'1c-'+source:model for source,model in mapping.items() if model in buckets}
    result['meta'].update(products=len(products), offers=len(result['offers']),
        inStock=sum(any(p['st']) for p in products), inStockOffers=sum(any(o['stock']) for o in result['offers']),
        groupedModels=sum(model in expected for model in buckets), grouping=registry.get('policy'),
        registrySha256=hashlib.sha256(json.dumps(registry,sort_keys=True).encode()).hexdigest())
    return result


def combine_members(model, members, offers, source_details, photo_hashes):
    members.sort(key=lambda p:p['id'])
    p = deepcopy(members[0]); old_id = p['id']; p['id'] = model
    p['sourceIds'] = sorted(o['id'] for o in offers)
    p['sourceId'] = offers[0]['id'] if len(offers)==1 else None
    p['st'] = [sum(o['stock'][i] for o in offers) for i in range(4)]
    stocked = [o for o in offers if any(o['stock'])]
    p['p'] = min(o['price'] for o in (stocked or offers))
    d = deepcopy(source_details[old_id])
    gallery, seen = [], set()
    for member in members:
        for src in source_details[member['id']]['photos']:
            key = (photo_hashes or {}).get(src.removeprefix('assets/1c/'), src)
            if key not in seen: gallery.append(src); seen.add(key)
    d['photos'] = d['photoOriginals'] = gallery
    p['img'] = gallery[0]
    return p, d


WHITE_SHARE = .8   # share of the border that is white; chains may touch the edge
TWIN_BITS = 5      # of 256 shape bits: the same shot at another size or margin
SMALL_PHOTO = 400 * 400
GOOD_PHOTO = 700 * 700


def prioritize_photos(product, detail, mains, photo_info):
    """Owner rule 01.12.2026 for cards with several photos.

    A white-background photo always leads. Among the instances' main photos the
    best quality one is the card photo. Near-identical shots (the same picture
    at another size) keep only the best quality copy, and photos smaller than
    400x400 are dropped when the card has a good one; each instance then shows
    the kept copy or the card photo.
    """
    gallery = list(dict.fromkeys(detail.get('photos', [])))
    if photo_info is None or len(gallery) < 2:
        return
    traits = {src: photo_info(src) for src in gallery}
    def white(src):
        info = traits.get(src)
        return bool(info and info['white'] >= WHITE_SHARE)
    def best(src):
        info = traits.get(src) or {}
        return (not white(src), -info.get('pixels', 0), -info.get('bytes', 0), gallery.index(src))
    kept, twin_of = [], {}
    for src in sorted(gallery, key=best):
        info = traits.get(src)
        twin = next((k for k in kept if info and traits.get(k)
                     and bin(int(info['shape'], 16) ^ int(traits[k]['shape'], 16)).count('1') <= TWIN_BITS), None)
        if twin:
            twin_of[src] = twin
        else:
            kept.append(src)
    ordered = [src for src in gallery if src not in twin_of]
    candidates = [twin_of.get(m, m) for m in mains if twin_of.get(m, m) in ordered]
    main = min(candidates or ordered, key=best)
    if (traits.get(main) or {}).get('pixels', 0) >= GOOD_PHOTO:
        for src in list(ordered):
            if src != main and 0 < (traits.get(src) or {}).get('pixels', 0) < SMALL_PHOTO:
                ordered.remove(src)
                twin_of[src] = main
    rest = [src for src in ordered if src != main]
    ordered = [main] + [s for s in rest if white(s)] + [s for s in rest if not white(s)]
    detail['photos'] = detail['photoOriginals'] = ordered
    product['img'] = main
    if 'variantPhotos' in detail:
        detail['variantPhotos'] = {k: twin_of.get(v, v) for k, v in detail['variantPhotos'].items()}
