"""Reconcile display cards across categories using evidence from original 1C rows."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import re

from .model_groups import combine_members, norm


# Controlled agreement with the noun «плетение». Keep design modifiers and
# named patterns (e.g. «двойной ромб») as distinct parts of the model name.
WEAVE_ADJECTIVE = re.compile(
    r'(?:плетение\s+)(?P<double>двойн(?:ая|ое|ой)\s+)?'
    r'(?P<stem>якорн|панцирн|кордов|римск|византийск|венецианск|комбинированн)'
    r'(?:ая|ое|ый|ой)(?=\s*(?:$|[.,;()]))', re.I)


def weave_title(title):
    def agree(match):
        double = 'двойное ' if match['double'] else ''
        return 'плетение ' + double + match['stem'].lower() + 'ое'
    return WEAVE_ADJECTIVE.sub(agree, title).rstrip(' .')


def compatible(left, right):
    return all(not (values and right.get(k) and values != right[k]) for k, values in left.items())


# Owner decisions of 01.12.2026 for one article with one name (same section).
# 1. A blank insert, «Без камней» and «б/к» are the same; shown as «б/к».
# 2. Different manufacturers: the fullest spelling, several firms with commas.
# 3. A different weave stays separate. Diameter and gold/silver fineness are
#    chosen on the card; «Ag 925 Au 585» absorbs «Серебро 925»; the style of
#    most instances is shown; another kind moves to the section of the name;
#    «из золота» matches a coloured name with the same metal property.
# 4. Different main-stone label: the longer one is shown.
# 5. «Комбинированное золото» absorbs other gold colours; «серебро с
#    родированием» absorbs plain «серебро» (property and name).
# 6. Different clasps: the clasp of most instances; ties by CLASP_PRIORITY.
# 7. Only photos or full-insert details differ: one card. Inserts with the same
#    stones and no measurements show the shortest text («Фианит»); a missing
#    stone is added from the other instances; unrelated inserts are listed
#    with commas.
NO_STONES = {'б/к', 'бк', 'без камней', 'без камня', 'без вставок', 'без вставки', 'нет'}
NO_STONE_LABEL = 'б/к'
RULE_KEYS = ('Производитель', 'Вставка', 'Вставка (Полный)')
# Diameter and assay are chosen on the card like the length; style and kind
# follow the majority / the name (decisions of 01.12.2026).
OWNER_KEYS = RULE_KEYS + ('Цвет металла', 'property:Застежка', 'property:Диаметр', 'property:Диаметр проволоки',
                          'Проба металла', 'Стиль', 'property:Стиль', 'kind', 'subtype')
ASSAY = re.compile(r'(золото|серебро|платина|палладий)\s+(\d{3})')
ASSAY_PARTS = re.compile(r'\b(ag|au|pt|pd)\s*(\d{3})')
ASSAY_METALS = {'ag': 'серебро', 'au': 'золото', 'pt': 'платина', 'pd': 'палладий'}
COMBINED_GOLD = 'комбинированное золото'
RHODIUM_SILVER = 'серебро с родированием'
# Owner's answers: Скоба > Английская > Петля; the rest by catalogue frequency.
CLASP_PRIORITY = ('скоба', 'английская', 'винтовая', 'французская', 'конго', 'зажим', 'продевка',
                  'петля', 'роллы', 'гвоздик', 'булавка', 'кафф', 'итальянская', 'левербэк')
TITLE_GOLD = re.compile(r'\b(красного|белого|желтого|комбинированного|розового|лимонного)\s+(?=золота)')
TITLE_RHODIUM = re.compile(r'(серебра)\s+с\s+родированием')
MEASURE = re.compile(r'\d+[,.]\d+|\d/\d')
# Count and cut words of a full insert that do not change what the stone is.
INSERT_DETAILS = {'круг', 'кр', 'багет', 'бг', 'кв', 'квадрат', 'ов', 'овал', 'кб', 'овкб', 'груша', 'гр',
                  'маркиз', 'капля', 'сердце', 'принцесса', 'кабошон', 'каб', 'огр', 'шт'}


def no_stones(value):
    return norm(value) in NO_STONES


def metal_compatible(a, b):
    if not a or not b or a == b:
        return True
    union = a | b
    if COMBINED_GOLD in union and all(v.endswith('золото') for v in union):
        return True
    return union <= {'серебро', RHODIUM_SILVER}


def relaxed(profile, keys=OWNER_KEYS):
    return {k: v for k, v in profile.items() if k not in keys}


def rule_compatible(left, right):
    """Rank 3 (rules 1, 2, 4): only manufacturer and insert labels may differ."""
    return compatible(relaxed(left, RULE_KEYS), relaxed(right, RULE_KEYS))


def rule_difference(left, right):
    """Rank 3 needs a manufacturer, main-stone or no-stone-mark difference.

    Strict passes keep their own comparison values: widening them would make
    shared chain photos ambiguous and break cards that already exist.
    """
    if any(left.get(k, set()) != right.get(k, set()) for k in ('Производитель', 'Вставка')):
        return True
    a, b = left.get('Вставка (Полный)', set()), right.get('Вставка (Полный)', set())
    return a != b and any(v in NO_STONE_FORMS for v in a | b)


def assay_parts(value):
    """{(metal, fineness)} of an assay: «Золото 585 пробы» or «Ag 925 Au 585»."""
    value = norm(value)
    parts = {(metal, number) for metal, number in ASSAY.findall(value)}
    parts |= {(ASSAY_METALS[code], number) for code, number in ASSAY_PARTS.findall(value)}
    return frozenset(parts)


def assay_compatible(a, b):
    """«Ag 925 Au 585» contains «Серебро 925»; 585 and 750 of one metal are a choice."""
    if not a or not b or a == b:
        return True
    parts = [assay_parts(v) for v in a | b]
    if not all(parts):
        return False
    combined = [p for p in parts if len(p) > 1]
    single = [p for p in parts if len(p) == 1]
    if combined:
        return all(any(s <= c for c in combined) for s in single) and len(set(combined)) == 1
    return len({metal for p in single for metal, _ in p}) == 1


def owner_compatible(left, right):
    return (compatible(relaxed(left), relaxed(right))
            and metal_compatible(left.get('Цвет металла', set()), right.get('Цвет металла', set()))
            and assay_compatible(left.get('Проба металла', set()), right.get('Проба металла', set())))


def owner_title(title):
    """Comparable title with rule-5 colour words and service words removed."""
    title = TITLE_RHODIUM.sub(r'\1', TITLE_GOLD.sub('', norm(title)))
    return re.sub(r'\b(?:с|со|из|и)\b', ' ', title)


def owner_title_match(a, b, title_match, title_conflict):
    ga, gb = set(TITLE_GOLD.findall(norm(a))), set(TITLE_GOLD.findall(norm(b)))
    # Combined gold absorbs other colours; a plain «из золота» names no colour
    # and matches a coloured name when the metal property agrees.
    if ga != gb and 'комбинированного' not in ga | gb and ga and gb:
        return False
    first, second = owner_title(a), owner_title(b)
    return title_match(first, second) == 'normalized' and not title_conflict(first, second)


def maker_key(value):
    return re.sub(r'[^0-9a-zа-я]', '', norm(value))


def choose_maker(values):
    """The fullest spelling of one firm; several firms are listed with commas."""
    counts = Counter(v.strip() for v in values if v and v.strip())
    # Only punctuation, quotes and asterisks may differ within one firm's spelling.
    firms = Counter()
    for value, count in counts.items():
        firms[maker_key(value)] += count
    kept = {}
    for value in sorted(counts, key=lambda v: (-len(v), v)):
        kept.setdefault(maker_key(value), value)
    return ', '.join(kept[key] for key in sorted(kept, key=lambda k: (-firms[k], norm(kept[k]))))


def choose_stone(values):
    """The longest stone label; only blanks and no-stone marks give «б/к»."""
    counts = Counter(v.strip() for v in values if v and v.strip() and not no_stones(v))
    if not counts:
        return NO_STONE_LABEL
    return sorted(counts, key=lambda v: (-len(v), -counts[v], norm(v)))[0]


def choose_metal(values):
    counts = Counter(v.strip() for v in values if v and v.strip())
    for preferred in (COMBINED_GOLD, RHODIUM_SILVER):
        for value in counts:
            if norm(value) == preferred:
                return value
    return sorted(counts, key=lambda v: (-counts[v], norm(v)))[0]


def choose_clasp(values):
    counts = Counter(v.strip() for v in values if v and v.strip())
    def rank(value):
        key = norm(value)
        return CLASP_PRIORITY.index(key) if key in CLASP_PRIORITY else len(CLASP_PRIORITY)
    return sorted(counts, key=lambda v: (-counts[v], rank(v), norm(v)))[0]


def choose_title(titles, fallback):
    for marker in ('комбинированного золота', 'серебра с родированием'):
        marked = Counter(t for t in titles if marker in norm(t))
        if marked and marker not in norm(fallback):
            return sorted(marked, key=lambda t: (-marked[t], t))[0]
    # A coloured name («из красного золота») is fuller than «из золота».
    coloured = Counter(t for t in titles if TITLE_GOLD.search(norm(t)))
    if coloured and not TITLE_GOLD.search(norm(fallback)):
        return sorted(coloured, key=lambda t: (-coloured[t], t))[0]
    return fallback


def choose_style(values):
    """The style of most instances; a stray number («2,5») never wins a tie."""
    counts = Counter(v.strip() for v in values if v and v.strip())
    return sorted(counts, key=lambda v: (-counts[v], not re.search(r'[A-Za-zА-Яа-яЁё]', v), norm(v)))[0]


def choose_assay(values):
    """«Ag 925 Au 585» over its parts; several finenesses of one metal are listed."""
    counts = Counter(v.strip() for v in values if v and v.strip())
    combined = [v for v in counts if len(assay_parts(v)) > 1]
    if combined:
        return sorted(combined, key=lambda v: (-counts[v], -len(v), v))[0]
    return ' / '.join(sorted(counts, key=lambda v: (min(assay_parts(v))[1] if assay_parts(v) else '', v)))


def choose_category(categories, title):
    """The section named in the title («Крест …» → «Кресты и образки»), else the majority."""
    counts = Counter(categories)
    name = norm(title)
    named = [c for c in counts if norm(c)[:5] and norm(c)[:5] in name]
    return sorted(named or counts, key=lambda c: (-counts[c], c))[0]


def insert_stones(value):
    """Stone names of a full insert: the first word of each component."""
    stones = []
    for part in re.split(r';|,(?!\d)', value or ''):
        word = re.search(r'[A-Za-zА-Яа-яЁё]+', part)
        if word and norm(word[0]) not in stones:
            stones.append(norm(word[0]))
    return stones


def settle_inserts(detail, inserts):
    """Rules 1 and 7 for full inserts; returns per-instance texts or None."""
    if all(not v or no_stones(v) for v in inserts.values()):
        if any(inserts.values()) and len(set(inserts.values())) > 1:
            set_spec(detail, 'Вставка (Полный)', NO_STONE_LABEL)
        return None
    inserts = {s: NO_STONE_LABEL if v and no_stones(v) else v for s, v in inserts.items()}
    distinct = sorted({v for v in inserts.values() if v and v != NO_STONE_LABEL},
                      key=lambda v: (-list(inserts.values()).count(v), v))
    if len(distinct) < 2:
        if len(set(inserts.values())) > 1 and distinct:
            set_spec(detail, 'Вставка (Полный)', distinct[0])
        return None
    sets = {v: set(insert_stones(v)) for v in distinct}
    widest = max(sets.values(), key=len)
    if all(s == widest for s in sets.values()) and not any(MEASURE.search(v) for v in distinct):
        cores = {' '.join(w for w in re.findall(r'[a-zа-я]+', norm(v)) if w not in INSERT_DETAILS) for v in distinct}
        # Only counts and cut differ: plain text («Фианит»). Otherwise keep the
        # fuller description, as for the main stone («Сапфир г.т.»).
        text = (min(distinct, key=lambda v: (len(v), v)) if len(cores) == 1
                else max(distinct, key=lambda v: (len(v), v)))
        set_spec(detail, 'Вставка (Полный)', text)
        return None
    if all(s <= widest for s in sets.values()):
        names = {}
        for v in distinct:
            for part in re.split(r';|,(?!\d)', v):
                word = re.search(r'[A-Za-zА-Яа-яЁё]+', part)
                if word:
                    names.setdefault(norm(word[0]), word[0])
        completed = {}
        for source, value in inserts.items():
            if value and value != NO_STONE_LABEL:
                missing = [names[s] for s in insert_stones(next(v for v in distinct if sets[v] == widest))
                           if s not in sets[value]]
                value = '; '.join([value.rstrip(' ;')] + missing) if missing else value
            completed[source] = value
        return completed
    set_spec(detail, 'Вставка (Полный)', ', '.join(distinct))
    return None


def set_spec(detail, label, value):
    specs = [list(spec) for spec in detail.get('specs', [])]
    for spec in specs:
        if spec[0] == label:
            spec[1] = value
            break
    else:
        specs.append([label, value])
    detail['specs'] = specs


def settle_labels(product, detail, source_specs, titles):
    """Show one manufacturer, stone, metal colour, clasp and name for the card."""
    def values(label):
        return [specs.get(label, '') for specs in source_specs.values()]
    makers = values('Производитель')
    if len({m.strip() for m in makers}) > 1 and choose_maker(makers):
        set_spec(detail, 'Производитель', choose_maker(makers))
    stones = values('Вставка')
    if len({s.strip() for s in stones}) > 1:
        stone = choose_stone(stones)
        set_spec(detail, 'Вставка', stone)
        # The catalogue filter keeps its existing label for jewellery without stones.
        product['s'] = 'Без вставок' if stone == NO_STONE_LABEL else stone
    metals = values('Цвет металла')
    if len({m.strip() for m in metals if m.strip()}) > 1:
        metal = choose_metal(metals)
        set_spec(detail, 'Цвет металла', metal)
        product['m'] = 'Серебро' if metal.startswith('Серебро') else metal
        if norm(metal) == COMBINED_GOLD:
            titles = [re.sub(r'\b(?:красного|белого|желтого|розового|лимонного)(?=\s+золота)',
                             'комбинированного', t, flags=re.I) for t in titles]
    clasps = values('Застежка')
    if len({c.strip() for c in clasps if c.strip()}) > 1:
        set_spec(detail, 'Застежка', choose_clasp(clasps))
    styles = values('Стиль')
    if len({s.strip() for s in styles if s.strip()}) > 1:
        set_spec(detail, 'Стиль', choose_style(styles))
    assays = values('Проба металла')
    if len({a.strip() for a in assays if a.strip()}) > 1:
        set_spec(detail, 'Проба металла', choose_assay(assays))
    product['n'] = choose_title(titles, product['n'])


def comparable_property(key, value):
    if key == 'property:Вид плетения':
        return weave_title('плетение ' + norm(value)).removeprefix('плетение ')
    if key == 'Вставка (Полный)':
        # Carat weight, quantity and clarity describe the specific physical
        # piece. Keep stone names, colours, treatments and cut terminology.
        words = re.findall(r'[а-яa-z]+', norm(value))
        words = [word for word in words if word not in ('а', 'б', 'гр', 'кт', 'карат')]
        if 'бр' in words or 'бриллиант' in words:
            words = [word for word in words if word not in ('кр', 'круг')]
        return ' '.join(sorted(set(words))) or norm(value)
    if key in ('Ширина', 'property:Диаметр', 'property:Диаметр проволоки'):
        return re.sub(r'(?<=\d),(?=\d)', '.', norm(value))
    return norm(value)


# No-stone marks as the strict passes see them (e.g. «б/к» in a full insert is «к»).
NO_STONE_FORMS = NO_STONES | {comparable_property(key, value) for key in ('Вставка', 'Вставка (Полный)')
                              for value in NO_STONES}


# Weave decisions of 01.12.2026 (rank 4). А: endings, word order and synonyms do
# not matter; «двойной» is shown first. Б: a blank weave is taken from the name
# (and a name without a weave gets one). В: «легковес», «с алмазной гранью» and
# «сколоченное» are other products and are named so. Г: a weave contradicting
# the name follows the name.
WEAVE_TITLE = re.compile(r'плетени[ея]\s+([^,;()]+)', re.I)
WEAVE_SYNONYMS = {'love': 'лав', 'венеция': 'венецианская'}
WEAVE_NOISE = {'с', 'со', 'из', 'и', 'плетение', 'плетения', 'шариками', 'шариков', 'шарики',
               'гранью', 'грань', 'огр', 'огранкой', 'огранка'}
WEAVE_MARKS = (('легковес', 'легковес'), ('сколоч', 'сколоченное'), ('алм', 'с алмазной гранью'))
NOT_A_WEAVE_NAME = {'декор'}
WEAVE_ENDING = re.compile(r'(ыми|ими|ого|его|ому|ему|ая|яя|ое|ее|ый|ий|ой|ые|ие|ую|юю)$')
NOT_WEAVE = ('фианит', 'кристалл', 'жемчуг', 'бриллиант', 'камн')


def weave_key(text):
    """(base stems, variant marks) of a weave name."""
    base, marks = set(), set()
    for word in re.findall(r'[a-zа-я]+', norm(text)):
        word = WEAVE_SYNONYMS.get(word, word)
        mark = next((m for m, _ in WEAVE_MARKS if word.startswith(m)), None)
        if mark:
            marks.add(mark)
        elif word not in WEAVE_NOISE and len(word) > 1:
            base.add(WEAVE_ENDING.sub('', word) if len(word) >= 5 else word)
    return frozenset(base), frozenset(marks)


def title_weave(title):
    match = WEAVE_TITLE.search(title or '')
    if not match or any(stone in norm(match[1]) for stone in NOT_WEAVE):
        return None
    key = weave_key(match[1])
    return key if key[0] else None


def weave_text(key):
    return ' '.join(sorted(key[0])) + ('|' + ' '.join(sorted(key[1])) if key[1] else '')


def instance_weave(prop, name):
    """Weave of one 1C record: the name decides unless the property names a variant of it."""
    own = weave_key(prop) if prop else None
    named = title_weave(name)
    if named:
        return weave_text(own if own and own[0] == named[0] and own[1] - named[1] else named)
    return weave_text(own) if own and own[0] else None


def card_weave(records, article_weaves=None):
    """The weave of most records of a card (stray names or typos do not split it).

    records are (property, name, article); a tie is decided by all records of
    the same articles in the catalogue.
    """
    counts = Counter(w for w in (instance_weave(prop, name) for prop, name, _ in records) if w)
    if not counts:
        return set()
    wider = Counter()
    for _, _, article in records:
        wider.update((article_weaves or {}).get(article, {}))
    return {sorted(counts, key=lambda w: (-counts[w], -wider[w], w))[0]}


def double_first(value):
    """«Ромб двойной» → «Двойной ромб» (owner decision А)."""
    words = value.split()
    index = next((i for i, w in enumerate(words) if norm(w).startswith(('двойн', 'тройн', 'четверн'))), 0)
    if index:
        words = [words[index]] + words[:index] + words[index + 1:]
        words = [words[0][:1].upper() + words[0][1:]] + [w[:1].lower() + w[1:] for w in words[1:]]
    return ' '.join(words)


def settle_weave(product, detail, weaves, records=()):
    """Weave label and name of a card (decisions А, Б, В of 01.12.2026)."""
    weaves = [w.strip() for w in weaves if w and w.strip()]
    variant = next(iter(card_weave(records)), '') if records else ''
    if product.get('c') not in ('Цепи', 'Браслеты') and not weaves:
        return
    match = WEAVE_TITLE.search(product['n'])
    if match and double_first(match[1].strip()) != match[1].strip():
        # А: «плетение панцирная двойная» → «плетение двойное панцирное».
        fixed = double_first(match[1].strip())
        fixed = weave_title('плетение ' + fixed[:1].lower() + fixed[1:]).removeprefix('плетение ')
        tail = match[1][len(match[1].rstrip()):]
        product['n'] = product['n'][:match.start(1)] + fixed + tail + product['n'][match.end(1):]
    named = title_weave(product['n'])
    own = Counter(weaves)
    if own:
        # Prefer the spelling with «двойной» first, then the most frequent one.
        value = sorted(own, key=lambda v: (not norm(v).startswith(('двойн', 'тройн')), -own[v], v))[0]
        set_spec(detail, 'Вид плетения', double_first(value))
    elif named:
        match = WEAVE_TITLE.search(product['n'])
        set_spec(detail, 'Вид плетения', double_first(match[1].strip()[:1].upper() + match[1].strip()[1:]))
    marks = set().union(*(weave_key(w)[1] for w in weaves)) if weaves else set()
    missing = [text for mark, text in WEAVE_MARKS
               if mark in marks - (named[1] if named else set()) and mark not in norm(product['n'])]
    if named and (('|' in variant) if records else all(weave_key(w)[1] for w in weaves)) and missing:
        # В: another product of the same weave gets its own name.
        match = WEAVE_TITLE.search(product['n'])
        product['n'] = product['n'][:match.end(1)].rstrip() + ' ' + ' '.join(missing) + product['n'][match.end(1):]
    elif not named and weaves and 'плетени' not in norm(product['n']):
        # Б: the name gets the weave of the 1C property, unless it already says it.
        value = sorted(own, key=lambda v: (-own[v], v))[0]
        key = weave_key(value)
        title_words = {WEAVE_ENDING.sub('', w) if len(w) >= 5 else w for w in re.findall(r'[a-zа-я]+', norm(product['n']))}
        if key[0] and not key[0] <= title_words and norm(value) not in NOT_A_WEAVE_NAME:
            phrase = weave_title('плетение ' + double_first(value).lower())
            product['n'] = product['n'].rstrip(' ,') + ', ' + phrase


def comparison_title(title, metal):
    title = norm(title)
    if metal:
        for adjective in ('белого', 'красного', 'желтого', 'комбинированного'):
            if metal.startswith(adjective[:-3]) and 'золот' in metal:
                title = title.replace(adjective + ' золота', 'золота')
    return re.sub(r'\b(?:с|со|из|и)\b', ' ', title)


def match_cards(result, raw, previous, registry, hashes, title_match, title_conflict):
    cards = {p['id']: p for p in result['products']}
    by_source = {p['sourceId']: p for p in raw['products']}
    offers = defaultdict(list)
    for offer in result['offers']:
        offers[offer['modelId']].append(offer)
    by_article, by_photo, by_series = defaultdict(set), defaultdict(set), defaultdict(set)
    def records(mids):
        return [(by_source[s]['modelIdentity'].get('property:Вид плетения', ''), by_source[s]['n'],
                 by_source[s]['modelIdentity'].get('article', '')) for m in mids for s in cards[m]['sourceIds']]
    article_weaves = defaultdict(Counter)
    for prop, name, article in records(cards):
        weave = instance_weave(prop, name)
        if weave and article:
            article_weaves[article][weave] += 1
    fields, articles, photos, titles, names = {}, {}, {}, {}, {}
    for mid, p in cards.items():
        props = defaultdict(set)
        art, pics = set(), set()
        for sid in p['sourceIds']:
            row = by_source[sid]
            sig = row['modelIdentity']
            for key, val in sig.items():
                if not val or key == 'article':
                    continue
                if key == 'kind':
                    # A generic kind may accompany a more precise label for
                    # the same item. Keep two explicit subtypes distinct.
                    base, _, subtype = re.sub(r'[- ]+', ' ', val).partition(' ')
                    props[key].add(base)
                    if subtype:
                        props['subtype'].add(subtype)
                else:
                    props[key].add(comparable_property(key, val))
            if sig.get('article'):
                art.add(sig['article'])
            digest = hashes.get(row['img'].removeprefix('assets/1c/'))
            if digest and not row.get('noMainPhotoEvidence'):
                pics.add(digest)
        # Decision В: «легковес», «с алмазной гранью», «сколоченное» never share
        # a card with the plain weave, even when one record leaves the weave blank.
        weave = card_weave(records([mid]), article_weaves)
        if weave:
            props['weave_marks'] = {next(iter(weave)).partition('|')[2]}
        fields[mid], articles[mid], photos[mid] = props, art, pics
        if p['c'] in ('Цепи', 'Браслеты') and 'плетение' in p['n'].lower():
            p['n'] = weave_title(p['n'])
        titles[mid] = p['n']
        # Rank 4 compares every instance name: 1C may group an instance whose
        # own name differs from the card name chosen by the majority.
        names[mid] = sorted({p['n']} | {by_source[sid]['n'] for sid in p['sourceIds']})
        for entry in art:
            by_article[p['c'], entry].add(mid)
            if re.fullmatch(r'[0-9]{11}', entry) and all(
                    str(o['size']) == str(int(o['article'][-2:])) for o in offers[mid]
                    if re.fullmatch(r'[0-9]{11}', o.get('article', ''))):
                # Bronnitsy-style series without thickness and length: 11<035>5001<45>.
                # The 1C length must agree with the article, as for woven families.
                by_series[p['c'], entry[:2] + '-' + entry[5:9]].add(mid)
        for entry in pics:
            by_photo[p['c'], entry].add(mid)

    # Rank 4 compares weaves by meaning, see the weave decisions above.
    ofields = {}
    for mid in cards:
        profile = dict(fields[mid])
        profile.pop('property:Вид плетения', None)
        weaves = card_weave(records([mid]), article_weaves)
        if weaves:
            profile['weave'] = weaves
        ofields[mid] = profile

    pairs = set()
    for index in (by_article, by_photo, by_series):
        for group in index.values():
            pairs.update(combinations(sorted(group), 2))
    series_of = defaultdict(set)
    for (_, key), group in by_series.items():
        for mid in group:
            series_of[mid].add(key)
    edges = defaultdict(list)
    # One article and one name in two sections («Крест» vs «Подвеска» in 1C):
    # only rank 4 may join them; the card goes to the section its name names.
    by_article_any = defaultdict(set)
    for (_, entry), group in by_article.items():
        if re.search(r'\d', entry):
            by_article_any[entry] |= group
    for group in by_article_any.values():
        for a, b in combinations(sorted(group), 2):
            if (cards[a]['c'] != cards[b]['c'] and owner_compatible(ofields[a], ofields[b])
                    and any(owner_title_match(x, y, title_match, title_conflict) for x in names[a] for y in names[b])):
                edges[4].append((a, b))
    for a, b in sorted(pairs):
        left, right = fields[a], fields[b]
        metal = next(iter(left.get('Цвет металла', ())), '') if left.get('Цвет металла') == right.get('Цвет металла') else ''
        first, second = (comparison_title(titles[mid], metal) for mid in (a, b))
        common_article = articles[a] & articles[b]
        if series_of[a] & series_of[b] and not common_article:
            # Only rank 4 joins a series across thicknesses: one factory, the
            # same name and every other property identical (blank is not a match).
            if (relaxed(ofields[a]) == relaxed(ofields[b]) and left.get('Производитель') == right.get('Производитель')
                    and owner_compatible(ofields[a], ofields[b])
                    and any(owner_title_match(x, y, title_match, title_conflict) for x in names[a] for y in names[b])):
                edges[4].append((a, b))
        if any(re.search(r'\d', v) for v in common_article):
            # Owner rules for one article and one name, see the comment above.
            # Rank 3 keeps the first decision (rules 1, 2, 4) stable; rank 4
            # adds rules 5-7 on top of the cards it built.
            if (title_match(first, second) == 'normalized' and not title_conflict(first, second)
                    and rule_compatible(left, right) and rule_difference(left, right)):
                edges[3].append((a, b))
            if owner_compatible(ofields[a], ofields[b]) and any(owner_title_match(x, y, title_match, title_conflict)
                                                                 for x in names[a] for y in names[b]):
                edges[4].append((a, b))
        if title_conflict(first, second):
            continue
        same_photo = bool(photos[a] & photos[b])
        if not articles[a] or not articles[b]:
            continue
        same_title = title_match(first, second) != 'different'
        if not compatible(left, right):
            continue
        if common_article and same_photo:
            # Conflicting design names (e.g. open vs closed) can be meaningful
            # even when a supplier reuses an article and a stock photograph.
            if not same_title:
                continue
            rank = 0
        elif same_photo and same_title and any(left.get(k) and right.get(k)
                                                for k in ('Цвет металла', 'Проба металла')):
            # Bronnitsy uses a shared illustration for some different series.
            def series(codes):
                return {v[:2] + v[5:9] for v in codes if re.fullmatch(r'[0-9]{11}', v)}
            aa, bb = series(articles[a]), series(articles[b])
            if aa and bb and aa.isdisjoint(bb):
                continue
            rank = 1
        elif (same_title and any(len(v) >= 4 and re.search(r'\d', v) for v in common_article)
              and all(left.get(k) and right.get(k) for k in ('Производитель', 'Цвет металла', 'Проба металла', 'kind'))):
            rank = 2
        else:
            continue
        edges[rank].append((a, b))

    parent = {mid: mid for mid in cards}
    profiles = {mid: dict(values) for mid, values in fields.items()}

    def root(mid):
        while mid != parent[mid]:
            parent[mid] = parent[parent[mid]]
            mid = parent[mid]
        return mid

    for rank in sorted(edges):
        # Ranks 3 and 4 apply the owner's rules instead of strict equality.
        agree = compatible if rank < 3 else rule_compatible if rank == 3 else owner_compatible
        if rank == 4:
            # A card built by the strict passes takes the weave of most of its
            # records, so a typo in one name does not set it apart.
            members = defaultdict(list)
            for mid in cards:
                members[root(mid)].append(mid)
            prof = defaultdict(dict)
            for top, mids in members.items():
                for mid in mids:
                    for key, values in ofields[mid].items():
                        if key != 'weave':
                            prof[top][key] = prof[top].get(key, set()) | values
                weave = card_weave(records(mids), article_weaves)
                if weave:
                    prof[top]['weave'] = weave
        else:
            prof = profiles
        neighbors = defaultdict(set)
        for a, b in edges[rank]:
            a, b = root(a), root(b)
            if a != b and agree(prof[a], prof[b]):
                neighbors[a].add(b)
                neighbors[b].add(a)
        # A blank manufacturer/stone must not pick arbitrarily between two
        # incompatible known models, even through a chain of partial records.
        # Under the owner's rules a combined-gold card joins red and white ones:
        # judge the would-be group, not each pair of its neighbours.
        def joined(mid, x):
            return {k: prof[mid].get(k, set()) | prof[x].get(k, set())
                    for k in prof[mid].keys() | prof[x].keys()} if rank == 4 else prof[x]
        def titled(x, y):
            # «из золота» may join «из белого» or «из красного», never both.
            if rank < 4:
                return True
            cx, cy = ({c for n in names[m] for c in TITLE_GOLD.findall(norm(n))} for m in (x, y))
            return not (cx and cy and cx != cy and 'комбинированного' not in cx | cy)
        ambiguous = {mid for mid, others in neighbors.items()
                     if any(not agree(joined(mid, x), prof[y]) or not titled(x, y)
                            for x, y in combinations(others, 2))}
        for a, others in sorted(neighbors.items()):
            for b in sorted(others):
                if a >= b or a in ambiguous or b in ambiguous:
                    continue
                x, y = root(a), root(b)
                if x != y and agree(prof[x], prof[y]) and titled(x, y):
                    parent[y] = x
                    for key, values in prof[y].items():
                        prof[x][key] = prof[x].get(key, set()) | values
                    if rank == 4:
                        names[x] = sorted(set(names[x]) | set(names[y]))

    groups = defaultdict(list)
    for mid in sorted(cards):
        groups[root(mid)].append(mid)
    # One historical card may split after an edit. Its largest surviving part
    # keeps the public URL. Source-specific bookmarks still follow their SKU.
    old = previous.get('duplicateModels', {})
    old_owner = {}
    for idx, members in groups.items():
        for mid in members:
            for sid in cards[mid]['sourceIds']:
                old_owner[sid] = idx
    reuse = defaultdict(list)
    remembered = {}
    for model, sources in sorted(old.items()):
        overlap = Counter(old_owner[s] for s in sources if s in old_owner)
        if overlap:
            idx = min(overlap, key=lambda k: (-overlap[k], k))
            reuse[idx].append(model)
        else:
            remembered[model] = sources

    aliases = result['aliases']
    moves = {}
    for idx, mids in groups.items():
        ids = reuse[idx]
        if len(mids) == 1 and not ids:
            continue
        sources = sorted(s for mid in mids for s in cards[mid]['sourceIds'])
        model = min(ids) if ids else 'model-unified-' + sha256('\n'.join(sources).encode()).hexdigest()[:20]
        rows = [o for mid in mids for o in offers[mid]]
        product, detail = combine_members(model, [cards[mid] for mid in mids], rows, result['details'], hashes)
        # Prefer the most fully described member on the product page.
        best = min(mids, key=lambda k: (-len(fields[k]), k))
        for key in ('m', 's', 'n', 'art', 'modelIdentity'):
            if key in cards[best]:
                product[key] = cards[best][key]
        detail.update({k: v for k, v in result['details'][best].items() if k in ('art', 'specs')})
        source_specs = {s: dict(raw['details'][by_source[s]['id']].get('specs', [])) for s in sources}
        settle_labels(product, detail, source_specs, [cards[mid]['n'] for mid in mids])
        if len({cards[mid]['c'] for mid in mids}) > 1:
            product['c'] = choose_category([cards[mid]['c'] for mid in mids], product['n'])
        inserts = settle_inserts(detail, {s: specs.get('Вставка (Полный)', '') for s, specs in source_specs.items()})
        if inserts and len(set(inserts.values())) == 1:
            set_spec(detail, 'Вставка (Полный)', next(iter(inserts.values())))
        elif inserts:
            detail['variantInserts'] = inserts
            detail['specs'] = [spec for spec in detail.get('specs', []) if spec[0] != 'Вставка (Полный)']
        detail['variantPhotos'] = {s: by_source[s]['img'] for s in sources}
        absent = {s for old_id in ids for s in old[old_id] if s not in old_owner}
        remembered[model] = sorted(set(sources) | absent)
        for o in rows:
            o['modelId'] = model
        for mid in mids:
            del cards[mid], result['details'][mid]
        cards[model] = product
        result['details'][model] = detail
        moves.update({mid: model for mid in mids + ids if mid != model})
    if not remembered:
        return
    registry['duplicateModels'] = remembered
    redirects = dict(previous.get('duplicateAliases', {}))
    redirects.update(moves)
    # Flatten prior public and current source redirects in a single hop.
    for key in list(redirects):
        target = redirects[key]
        seen = {key}
        while target not in cards and target in redirects and target not in seen:
            seen.add(target)
            target = redirects[target]
        redirects[key] = target
    aliases.update({k: v for k, v in redirects.items() if k not in aliases and k not in cards and v in cards})
    for key, target in list(aliases.items()):
        if target not in cards and target in moves:
            aliases[key] = moves[target]
    registry['duplicateAliases'] = {k: v for k, v in redirects.items() if k not in cards}
    result['products'] = sorted(cards.values(), key=lambda p: (not any(p['st']), p['n'].casefold(), p['id']))
    result['meta'].update(products=len(cards), inStock=sum(any(p['st']) for p in cards.values()),
                          groupedModels=sum(len(p['sourceIds']) > 1 for p in cards.values()))
