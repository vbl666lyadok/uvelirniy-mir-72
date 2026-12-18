"""Deterministic model resolution. Never change source offers or trust a title alone."""
from collections import Counter, defaultdict
from copy import deepcopy
from difflib import SequenceMatcher
import hashlib
import json
import re
from .catalog_duplicates import match_cards, settle_weave
from .model_groups import FIELDS, norm, apply_registry, combine_members, prioritize_photos

# Only merchandising labels, never arbitrary extra words or product attributes.
LABELS = re.compile(r'\b(?:collection|sadko|sale|наследие)\b', re.I)
SPELLING = {'комбинрованного':'комбинированного', 'помолвчоное':'помолвочное',
            'бработкой':'обработкой', 'бриллианатами':'бриллиантами'}
REQUIRED = ('article', 'kind', *FIELDS[:4])
# Title-only distinctions missing from structured data must still block a merge.
QUALIFIERS = ('синтет', 'выращ', 'природ', 'натураль', 'чернен', 'позолот',
              'золочен', 'родирован', 'обручаль', 'разъем', 'регулиру',
              'керами', 'эмаль', 'черный', 'синий', 'зеленый', 'красный', 'белый')
STONES = ('аметист', 'изумруд', 'рубин', 'сапфир', 'фианит', 'бриллиант',
          'алмаз', 'жемчуг', 'топаз', 'гранат', 'хризолит', 'агат', 'оникс')


def clean_title(title):
    title = LABELS.sub('', title or '')
    title = re.sub(r'[А-Яа-яЁё]+', lambda m: SPELLING.get(m[0].lower(), m[0]), title)
    title = re.sub(r'\s+', ' ', title).strip(' ,;-/')
    return title[:1].upper() + title[1:]


def title_tokens(title):
    return re.findall(r'[a-zа-я0-9]+', norm(clean_title(title)))


def title_match(a, b):
    """Reordering and a single small typo are allowed, not an arbitrary added word."""
    aa, bb = sorted(title_tokens(a)), sorted(title_tokens(b))
    if aa == bb: return 'normalized'
    if len(aa) != len(bb): return 'different'
    remaining = list(bb); changed = 0
    for word in aa:
        if word in remaining:
            remaining.remove(word); continue
        matches = [other for other in remaining if min(len(word), len(other)) >= 6
                   and abs(len(word)-len(other)) <= 1
                   and SequenceMatcher(None, word, other).ratio() >= .88]
        if len(matches) != 1: return 'different'
        remaining.remove(matches[0]); changed += 1
    return 'typo' if changed == 1 else 'different'


def title_conflict(a, b):
    a, b = norm(clean_title(a)), norm(clean_title(b))
    # Full sets: even an additional semantic qualifier blocks automatic title cleanup.
    def meaning(s):
        return {root for root in (*QUALIFIERS, *STONES) if root in s}
    return meaning(a) != meaning(b)


def canonical_title(titles, vocabulary):
    cleaned=[clean_title(t) for t in titles]
    corrected=[]
    for title in cleaned:
        tokens=title_tokens(title)
        for other in cleaned:
            if title_match(title,other)!='typo':continue
            peers=title_tokens(other)
            for word in set(tokens)-set(peers):
                candidates=[candidate for candidate in set(peers)-set(tokens)
                            if vocabulary[candidate]>=3 and vocabulary[candidate]>=3*max(1,vocabulary[word])
                            and SequenceMatcher(None,word,candidate).ratio()>=.88]
                if len(candidates)==1:
                    title=re.sub(r'\b'+re.escape(word)+r'\b',candidates[0],title,flags=re.I)
        corrected.append(title[:1].upper()+title[1:])
    counts=Counter(corrected)
    return sorted(counts,key=lambda t:(-counts[t],-len(title_tokens(t)),norm(t)))[0]


def automatic_registry(plan, previous, photo_hashes, photo_info=None):
    """Extend remembered associations using complete identity + identical jewelry photo.

    Existing IDs survive reordering, price changes and disappearing variants. Merges
    between old models leave flattened redirects. Conflicts are separated/logged,
    never fixed by deleting meaningful words from the name.
    """
    previous = deepcopy(previous or {'version':1, 'groups':[]})
    if previous.get('version') != 1: raise ValueError('Unsupported model registry')
    products = {p['sourceId']:p for p in plan['products']}
    if None in products or len(products) != len(plan['products']):
        raise ValueError('Automatic grouping requires ungrouped source records')
    old_groups = previous['groups']; mapping = {}; old_by_id = {}
    for group in old_groups:
        if group['modelId'] in old_by_id: raise ValueError('Duplicate model ID')
        old_by_id[group['modelId']] = group
        for sid in group['sourceIds']:
            if sid in mapping: raise ValueError('Duplicate source in registry')
            mapping[sid] = group['modelId']
    vocabulary=Counter(word for p in products.values() for word in title_tokens(p['n']))
    events = []; parent = {s:s for s in products}
    def find(s):
        while parent[s] != s: parent[s] = parent[parent[s]]; s = parent[s]
        return s
    def join(a,b): parent[find(b)] = find(a)
    valid_old = defaultdict(list)
    for sid,p in products.items():
        mid = mapping.get(sid)
        if mid and p['modelIdentity'] == old_by_id[mid]['identity']:
            valid_old[mid].append(sid)
        elif mid:
            events.append({'type':'identity_changed','sourceId':sid,'oldModel':mid})
    for members in valid_old.values():
        for sid in members[1:]: join(members[0],sid)
    buckets = defaultdict(list)
    for sid,p in products.items():
        sig=p['modelIdentity']
        if not p.get('noMainPhotoEvidence') and all(sig.get(k) for k in REQUIRED):
            buckets[json.dumps(sig,sort_keys=True,ensure_ascii=False)].append(sid)
        else: events.append({'type':'missing_identity','sourceId':sid})
    photos={}; main={}
    for sid,p in products.items():
        photos[sid]={photo_hashes.get(src.removeprefix('assets/1c/'))
                     for src in plan['details'][p['id']]['photos']} - {None}
        main[sid]=photo_hashes.get(p['img'].removeprefix('assets/1c/'))
    for members in buckets.values():
        for i,a in enumerate(members):
            for b in members[i+1:]:
                if find(a)==find(b): continue
                if not (main[a] and main[a] in photos[b] or main[b] and main[b] in photos[a]):
                    continue
                ca=[s for s in members if find(s)==find(a)]
                cb=[s for s in members if find(s)==find(b)]
                # Prevent A-B-C bridges from merging contradictory titles.
                if any(title_conflict(products[x]['n'],products[y]['n']) for x in ca for y in cb):
                    events.append({'type':'title_conflict','sourceIds':[a,b]}); continue
                join(a,b)
                events.append({'type':'joined','sourceIds':[a,b],
                               'titleMatch':title_match(products[a]['n'],products[b]['n'])})
    components=defaultdict(list)
    for sid in products: components[find(sid)].append(sid)
    redirects=deepcopy(previous.get('aliases',{})); groups=[]; used=set()
    # Remove moved/changed IDs from remembered associations, retaining absent IDs.
    for members in sorted(components.values(),key=lambda x:sorted(x)):
        candidates=sorted({mapping[s] for s in members if s in mapping and s in valid_old[mapping[s]]})
        if candidates:
            mid=candidates[0]
        elif len(members)>1:
            mid='model-'+hashlib.sha256('\n'.join(sorted(members)).encode()).hexdigest()[:20]
        else: continue
        kept=set(members)
        for old in candidates:
            used.add(old)
            kept.update(s for s in old_by_id[old]['sourceIds'] if s not in products)
            if old!=mid: redirects[old]=mid
        if len(kept)<2: continue
        titles=[clean_title(products[s]['n']) for s in members]
        title=canonical_title(titles,vocabulary)
        groups.append(dict(modelId=mid,sourceIds=sorted(kept),identity=products[members[0]]['modelIdentity'],
                           title=title,evidence={'policy':'identity-photo-title-v2'}))
    for old in old_groups:
        if old['modelId'] in used: continue
        absent=[s for s in old['sourceIds'] if s not in products]
        if len(absent)>=2:
            group=deepcopy(old);group['sourceIds']=absent;groups.append(group)
    active={g['modelId'] for g in groups}
    def resolve(mid):
        seen=set()
        while mid in redirects:
            if mid in seen: raise ValueError('Alias cycle')
            seen.add(mid);mid=redirects[mid]
        return mid
    redirects={k:resolve(v) for k,v in redirects.items() if k!=v}
    registry=dict(version=1,policy='identity-photo-title-v2',groups=sorted(groups,key=lambda g:g['modelId']),aliases=redirects)
    # Validate unique assignment before any publication.
    result=apply_registry(plan,registry,photo_hashes)
    title_by_id={g['modelId']:g.get('title') for g in groups}
    for p in result['products']:
        original=p['n'];p['n']=title_by_id.get(p['id']) or clean_title(original)
        if p['n']!=original: events.append({'type':'title_cleaned','modelId':p['id'],'before':original,'after':p['n']})
    visible = {p['id'] for p in result['products']}
    result['aliases'].update({k:v for k,v in redirects.items() if v in visible})
    group_woven_families(result, plan, previous, registry, photo_hashes)
    match_cards(result, plan, previous, registry, photo_hashes, title_match, title_conflict)
    # Owner rule 01.12.2026: white background and best quality lead the gallery.
    for product in result['products']:
        weaves = [dict(plan['details'][products[s]['id']].get('specs', [])).get('Вид плетения', '')
                  for s in product['sourceIds'] if s in products]
        records = [(products[s]['modelIdentity'].get('property:Вид плетения', ''), products[s]['n'],
                    products[s]['modelIdentity'].get('article', '')) for s in product['sourceIds'] if s in products]
        settle_weave(product, result['details'][product['id']], weaves, records)
        if len(product['sourceIds']) > 1:
            mains = [products[s]['img'] for s in product['sourceIds'] if s in products]
            prioritize_photos(product, result['details'][product['id']], mains, photo_info)
    result['meta']['registrySha256'] = hashlib.sha256(json.dumps(registry, sort_keys=True).encode()).hexdigest()
    # Existing aliases for old 1C IDs were already generated by apply_registry.
    report=dict(policy=registry['policy'],sourceOffers=len(plan['offers']),cardsBefore=len(plan['products']),
                cardsAfter=len(result['products']),events=events)
    return result,registry,report


def woven_family(product, offers):
    """Recognized Bronnitsy article series, with length confirmed by 1C."""
    sig = product['modelIdentity']
    article = sig.get('article', '')
    title = title_tokens(product['n'])
    if (sig.get('kind') not in ('цепь', 'браслет')
            or sig.get('Производитель') != 'ооо "бронницкий ювелирный завод"'
            or not all(sig.get(k) for k in REQUIRED)
            or not (sig.get('property:Вид плетения') or 'плетение' in title)
            or not re.fullmatch(r'[0-9]{11}', article)
            or any(str(o['size']) != str(int(article[-2:])) for o in offers)):
        return None
    features = dict(sig, article=article[:2] + '-' + article[5:9])
    key = json.dumps([features, title], sort_keys=True, ensure_ascii=False)
    return 'model-woven-' + hashlib.sha256(key.encode()).hexdigest()[:20]


def group_woven_families(result, raw, previous, registry, photo_hashes):
    offers_by_card = defaultdict(list)
    for offer in result['offers']:
        offers_by_card[offer['modelId']].append(offer)
    families = defaultdict(list)
    for product in result['products']:
        family = woven_family(product, offers_by_card[product['id']])
        if family:
            families[family].append(product)

    remembered = dict(previous.get('familyAliases', {}))
    old_families = set(remembered.values())
    moves = {}
    additions = []
    source_imgs = {p['sourceId']: p['img'] for p in raw['products']}
    for family, cards in families.items():
        if len(cards) == 1 and family not in old_families:
            continue
        offers = [o for card in cards for o in offers_by_card[card['id']]]
        product, detail = combine_members(family, cards, offers, result['details'], photo_hashes)
        detail['variantPhotos'] = {o['id']: source_imgs[o['id']] for o in offers}
        for card in cards:
            moves[card['id']] = family
            del result['details'][card['id']]
        for offer in offers:
            offer['modelId'] = family
        additions.append(product)
        result['details'][family] = detail

    if not moves and not remembered:
        return
    remaining = [p for p in result['products'] if p['id'] not in moves]
    result['products'] = sorted(remaining + additions, key=lambda p: (not any(p['st']), p['n'].casefold(), p['id']))
    visible = {p['id'] for p in result['products']}
    aliases = result['aliases']
    aliases.update({k: v for k, v in remembered.items() if k not in aliases and k not in visible and v in visible})
    aliases.update(moves)
    for key, target in aliases.items():
        aliases[key] = moves.get(target, target)
    remembered.update({k: v for k, v in aliases.items() if v.startswith('model-woven-')})
    registry['familyAliases'] = {k: v for k, v in remembered.items() if k not in visible and aliases.get(k, v) == v}
    result['meta'].update(products=len(visible), inStock=sum(any(p['st']) for p in result['products']),
                          groupedModels=sum(len(p['sourceIds']) > 1 for p in result['products']),
                          registrySha256=hashlib.sha256(json.dumps(registry, sort_keys=True).encode()).hexdigest())
