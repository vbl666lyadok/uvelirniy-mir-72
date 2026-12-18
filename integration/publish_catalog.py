"""Publish an explicit FULL CommerceML snapshot, with automatic publication available through integration.auto_import.
Run with the exchange venv. FTP credentials and source XML stay outside preview.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal, InvalidOperation
import ftplib
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time
from PIL import Image
from defusedxml import ElementTree as ET
from integration.catalog_parts import series, category_for
from integration.exchange.parser import MAX_XML, MAX_NODES, safe_name

PRICE_ID = '35c7c65e-0f6c-11e5-a563-bc5ff41fe623'
WAREHOUSES = [
    ('cfd8c36d-0274-11ed-8385-9c8e9964ce63', 'Обручальный салон (магазин № 5)'),
    ('ea7b6088-8af3-4f06-a54d-fca548a3c4b0', 'Ленина, 83/2'),
    ('f1ff7a31-9833-42d7-8b8f-9cc72fb61b18', 'Республики, 48/3'),
    ('d17a7252-a17d-47ce-b000-5477496d7a1a', 'Республики, 181/2'),
]

def read_xml(path):
    if path.stat().st_size > MAX_XML: raise ValueError('XML exceeds limit')
    root = ET.fromstring(path.read_bytes(), forbid_dtd=True)
    for i, e in enumerate(root.iter()):
        if i >= MAX_NODES: raise ValueError('XML node limit')
        e.tag = e.tag.rsplit('}', 1)[-1]
    pending = [(root, 0)]
    while pending:
        node, depth = pending.pop()
        if depth > 80: raise ValueError('XML nesting limit')
        pending.extend((child, depth + 1) for child in node)
    return root

def txt(node, path):
    return (node.findtext(path) or '').strip()

def numeric(value):
    n = Decimal(value.replace(',', '.'))
    if not n.is_finite() or n < 0 or n > Decimal('1e15'): raise ValueError('Invalid quantity/price')
    return float(n)

MISSING_PHOTO = 'assets/catalog-no-photo.png'


def offer_assay(value):
    """Fineness of a single-metal assay («Золото 750 пробы» → «750») for the card choice."""
    match = re.fullmatch(r'\s*(?:золото|серебро|платина|палладий)\s+(\d{3})(?:\s+пробы)?\s*', (value or '').lower())
    return match[1] if match else ''


def offer_diameter(article, category, attributes):
    """Chain or bracelet thickness in mm, shown as a choice like the length.

    Bronnitsy encodes it in digits 3-5 of an 11-digit article (11<035>5001<45>
    is 0,35 mm, 45 cm); the factory code wins over the manual 1C property.
    """
    if category not in ('Цепи', 'Браслеты'):
        return ''
    makers = ' '.join(attributes.get('Производитель', ())).lower()
    if re.fullmatch(r'[0-9]{11}', article or '') and 'бронниц' in makers:
        return article[2].lstrip('0').rjust(1, '0') + ',' + article[3:5]
    for label in ('Диаметр', 'Диаметр проволоки'):
        values = sorted(attributes.get(label, ()))
        if len(values) == 1:
            value = values[0].strip().replace('.', ',')
            if re.fullmatch(r'[0-9]{3}', value):
                value = value[0] + ',' + value[1:]
            if re.fullmatch(r'[0-9]+,[0-9]{1,2}', value):
                whole, frac = value.split(',')
                return str(int(whole)) + ',' + frac.ljust(2, '0')
    return ''


def normalize_size(value):
    value = value.strip().replace(',', '.').replace('\\', '/').replace('–', '-')
    if value.lower() in ('', '0', 'б/р'):
        return ''
    # One adjustable item is one offer, even when it has several fastening lengths.
    pieces = re.split(r'([/-])', value)
    if all(re.fullmatch(r'\d{1,3}(?:\.\d{1,2})?', n) and Decimal(n) > 0 for n in pieces[::2]):
        return ''.join(('–' if n == '-' else n) if i % 2 else format(Decimal(n).normalize(), 'f')
                       for i, n in enumerate(pieces))
    # Keep unusual supplier sizes as labels on the original offer.
    return value[:80]


def retail_offer(offer):
    prices = [v for v in offer.findall('Цены/Цена') if txt(v, 'ИдТипаЦены') == PRICE_ID]
    if len(prices) != 1 or txt(prices[0], 'Валюта') != 'RUB': raise ValueError('Missing/ambiguous RUB retail price')
    price = numeric(txt(prices[0], 'ЦенаЗаЕдиницу'))
    if price <= 0 or txt(prices[0], 'Коэффициент') not in ('', '1'): raise ValueError('Unsupported price')
    stock = [0] * 4
    stock_ids = set()
    for warehouse in offer.findall('Склад'):
        wid = warehouse.get('ИдСклада')
        if wid in stock_ids or wid not in dict(WAREHOUSES): raise ValueError('Unknown/duplicate warehouse')
        stock_ids.add(wid)
        qty = numeric(warehouse.get('КоличествоНаСкладе', ''))
        if not qty.is_integer(): raise ValueError('Fractional jewelry quantity')
        stock[[x[0] for x in WAREHOUSES].index(wid)] = int(qty)
    if sum(stock) != numeric(txt(offer, 'Количество')): raise ValueError('Warehouse total mismatch')
    return price, stock


def make_plan(source, registry=None, photo_hashes=None):
    files = series(source.glob('*.xml'))
    root = read_xml(files['import'][0])
    catalog = root.find('Каталог')
    catalog_id = txt(catalog, 'Ид') if catalog is not None else ''
    if not catalog_id:
        raise ValueError('Missing catalogue ID')
    date = root.get('ДатаФормирования')
    def rows(kind):
        tag, field, path = (('Каталог', 'Ид', 'Товары/Товар') if kind == 'import'
                             else ('ПакетПредложений', 'ИдКаталога', 'Предложения/Предложение'))
        for i, file in enumerate(files[kind]):
            doc = root if file == files['import'][0] else read_xml(file)
            box = doc.find(tag)
            if box is None or txt(box, field) != catalog_id:
                raise ValueError('Catalogue mismatch in ' + file.name)
            if box.get('СодержитТолькоИзменения') != ('true' if i else 'false'):
                raise ValueError('Expected complete snapshot with numbered continuations; standalone delta refused: ' + file.name)
            if doc.get('ДатаФормирования', date) != date:
                raise ValueError('Mixed generations in ' + file.name)
            if kind == 'import':
                collect_classifier(doc)
            yield from box.findall(path)
    props, groups = {}, {}

    def collect_classifier(doc):
        for prop in doc.findall('Классификатор/Свойства/Свойство'):
            key, label = txt(prop, 'Ид'), txt(prop, 'Наименование')
            old_label, values = props.setdefault(key, (label, {}))
            if label != old_label:
                raise ValueError('Conflicting classifier property: ' + key)
            for item in prop.findall('ВариантыЗначений/Справочник'):
                code, value = txt(item, 'ИдЗначения'), txt(item, 'Значение')
                if values.setdefault(code, value) != value:
                    raise ValueError('Conflicting classifier value: ' + code)
        def walk(box, ancestors):
            if box is None:
                return
            for group in box.findall('Группа'):
                chain = ancestors + [txt(group, 'Наименование')]
                groups[txt(group, 'Ид')] = chain
                walk(group.find('Группы'), chain)
        walk(doc.find('Классификатор/Группы'), [])

    source_products = {}
    for p in rows('import'):
        pid = txt(p, 'Ид')
        if not pid or pid in source_products: raise ValueError('Duplicate/missing product ID')
        source_products[pid] = p
    rejected = []
    products, details, offers, seen, images = [], {}, [], set(), []
    for offer in rows('offers'):
        pid = txt(offer, 'Ид')
        if pid in seen or pid not in source_products: raise ValueError('Duplicate/orphan offer')
        seen.add(pid)
        p = source_products[pid]
        if any(txt(record, 'ПометкаУдаления').lower() == 'true' or txt(record, 'Статус').lower() in ('удален', 'удалён') for record in (p, offer)):
            continue
        try:
            price, stock = retail_offer(offer)
        except (ValueError, InvalidOperation) as error:
            rejected.append({'id': pid, 'reason': str(error)})
            continue
        values, attributes = {}, {}
        for prop in p.findall('ЗначенияСвойств/ЗначенияСвойства'):
            key, value = txt(prop, 'Ид'), txt(prop, 'Значение')
            label, dictionary = props.get(key, (key, {}))
            if dictionary and value not in dictionary: continue
            value = dictionary.get(value, value)
            values[key] = value
            if value and label != 'Штрихкод поставщика':
                attributes.setdefault(label, set()).add(value)
        specs = [[label, ' / '.join(sorted(options))] for label, options in attributes.items()]
        req = {txt(v, 'Наименование'): txt(v, 'Значение') for v in p.findall('ЗначенияРеквизитов/ЗначениеРеквизита')}
        name = txt(p, 'Наименование') or req.get('Полное наименование') or req.get('ВидНоменклатуры') or 'Украшение'
        article = txt(p, 'Артикул') or txt(offer, 'Артикул')
        if name in ('Украшение', req.get('ВидНоменклатуры')): name += ' ' + article
        ancestry = [label for g in p.findall('Группы/Ид') for label in groups.get(g.text, [])]
        category = category_for(req.get('ВидНоменклатуры'), name, ancestry)
        size = normalize_size(values.get('ор_Размер', ''))
        photos = [safe_name(e.text.strip()) for e in p.findall('Картинка') if (e.text or '').strip()]
        if any(Path(x).suffix.lower() == '.xml' for x in photos): raise ValueError('Not an image')
        images.extend(photos)
        urls = ['assets/1c/' + x for x in photos]
        model_id = '1c-' + pid
        metal = values.get('5407d24a-71aa-11eb-8100-6045cb8ae723') or values.get('ор_ПробаМеталла') or 'Металл уточняется'
        if metal.startswith('Серебро'): metal = 'Серебро'
        stone = values.get('ор_Вставка') or 'Вставка уточняется'
        if stone == 'Без камней': stone = 'Без вставок'
        from integration.model_groups import identity
        products.append(dict(id=model_id, sourceId=pid, modelIdentity=identity(article, dict(specs), req.get('ВидНоменклатуры')),  n=name, c=category, m=metal, s=stone,
                             p=price, img=urls[0] if urls else MISSING_PHOTO, st=stock, art=article,
                             **({'sizeGrid': []} if not size or '–' in size else {})))
        details[model_id] = dict(art=article, specs=specs, photos=urls or [MISSING_PHOTO], photoOriginals=urls or [MISSING_PHOTO])
        diameter = offer_diameter(article, category, attributes)
        assay = offer_assay(values.get('ор_ПробаМеталла', ''))
        offers.append(dict(id=pid, modelId=model_id, size=size, **({'sizeLabel': True} if size else {}), price=price, stock=stock, article=article, weight=values.get('ор_ВесВГраммах', ''),
                           **({'diameter': diameter} if diameter else {}), **({'assay': assay} if assay else {})))
    if not products: raise ValueError(rejected[0]['reason'] if rejected else 'Empty catalogue refused')
    products.sort(key=lambda p: (not any(p['st']), not bool(p['img']), p['n'].casefold(), p['id']))
    plan = dict(products=products, details=details, offers=offers, omittedOffers=rejected, images=list(dict.fromkeys(images)),
                salons=[dict(code=['№5','№2','№3','№1'][i], addr=name, sourceId=wid, aliases=[[],['Ленина, 83'],['Республики, 48'],['Республики, 181']][i]) for i,(wid,name) in enumerate(WAREHOUSES)],
                meta=dict(source='1c', catalogId=catalog_id, date=root.get('ДатаФормирования'), products=len(products),
                          inStock=sum(any(p['st']) for p in products), omittedWithoutOffers=len(source_products)-len(seen),
                          grouping='one-source-id-per-card', priceType=PRICE_ID,
                          hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for paths in files.values() for p in paths}))

    if registry is not None:
        from integration.model_groups import apply_registry
        plan = apply_registry(plan, registry, photo_hashes)
    return plan

def download_images(plan, credentials, target, all_photos=False):
    config = json.loads(credentials.read_text())
    image_names = plan['images'] if all_photos else list(dict.fromkeys(p['img'].removeprefix('assets/1c/') for p in plan['products'] if p['img'].startswith('assets/1c/')))
    state = threading.local()
    def fetch(name):
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(4):
            try:
                ftp = getattr(state, 'ftp', None)
                if ftp is None:
                    ftp = ftplib.FTP(timeout=6)
                    ftp.connect(config['host'], config['port'])
                    ftp.login(config['username'], config['password'])
                    ftp.cwd('/webdata')
                    state.ftp = ftp
                ftp.voidcmd('TYPE I')
                size = ftp.size(name)
                if not size or size > 64*1024*1024: raise ValueError('Empty/oversize source image')
                if dest.exists() and dest.stat().st_size == size:
                    ftp.close(); state.ftp = None
                    return size
                if shutil.disk_usage(target).free < size + 1024**3: raise ValueError('Insufficient disk space')
                temp = dest.with_name(dest.name + '.part')
                with temp.open('wb') as stream:
                    ftp.retrbinary('RETR ' + name, stream.write, blocksize=65536)
                if temp.stat().st_size != size: raise ValueError('FTP size mismatch')
                temp.replace(dest)
                ftp.close(); state.ftp = None
                return size
            except Exception:
                if getattr(state, 'ftp', None): state.ftp.close()
                state.ftp = None
                if attempt == 3: raise RuntimeError('Image transfer failed: ' + name) from None
                time.sleep(0.4*(attempt+1))
    total, failures = 0, []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch, name): name for name in image_names}
        for i, future in enumerate(as_completed(futures), 1):
            try: total += future.result()
            except Exception as error: failures.append(str(error))
            if i%50==0 or i==len(futures): print(json.dumps(dict(images=i,total=len(futures),MB=round(total/1e6),failed=len(failures))), flush=True)
    if failures: raise RuntimeError('\n'.join(failures))

HOME_CATEGORIES = {'Кольца', 'Обручальные', 'Серьги', 'Колье', 'Браслеты', 'Цепи'}


def white_product_shot(path, *, chain_closeup=False):
    """Inspect the original on white. Reject scenes, off-white paper and blank images."""
    try:
        with Image.open(path) as image:
            if min(image.size) < 100 or image.width * image.height > 50_000_000:
                return False
            image.thumbnail((100, 100), Image.Resampling.LANCZOS)
            rgba = image.convert('RGBA')
            sample = Image.new('RGB', rgba.size, 'white')
            sample.paste(rgba, mask=rgba.getchannel('A'))
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
    width, height = sample.size
    if min(width, height) < 40:
        return False
    # Check every edge separately: a pale sky or a white stripe on a styled
    # photograph is insufficient. Allow small JPEG artifacts and natural shadows.
    def is_white(pixel):
        return min(pixel) >= 249 and max(pixel) - min(pixel) <= 4

    # Chain close-ups often run off the frame. In that case require a white
    # field throughout all four quadrants, allowing the links to meet an edge.
    if chain_closeup:
        for x in (0, width // 2):
            for y in (0, height // 2):
                quadrant = sample.crop((x, y, x + width // 2, y + height // 2))
                if sum(map(is_white, quadrant.getdata())) < .60 * quadrant.width * quadrant.height:
                    return False
    edge_fraction = .65 if chain_closeup else .97
    inset = max(2, min(width, height) // 16)
    for box in ((0, 0, width, inset), (0, height-inset, width, height),
                (0, 0, inset, height), (width-inset, 0, width, height)):
        band = sample.crop(box)
        if sum(map(is_white, band.getdata())) < edge_fraction * band.width * band.height:
            return False
    pixels = list(sample.getdata())
    return (sum(map(is_white, pixels)) >= .62 * len(pixels)
            and sum(min(pixel) < 205 for pixel in pixels) >= .008 * len(pixels))



WEAVE_FILTER_MARKS = re.compile(r'(?i)\b(?:легков\w*|сколоч\w*|с\s+алм\S*\s*(?:гран|огр)\S*|алмазн\w*\s+гран\w*|пустотел\w*)')
NOT_A_WEAVE = {'декор'}


def weave_filter(specs):
    """Base weave family for the catalogue filter.

    Lightweight, faceted and hollow variants join their family; «Панцирная» and
    «Панцирное» are one choice. The card itself keeps the full 1C wording.
    """
    value = next((str(v) for k, v in specs if k == 'Вид плетения' and v), '')
    value = WEAVE_FILTER_MARKS.sub(' ', value.replace('«', ' ').replace('»', ' ').replace('"', ' '))
    value = re.sub(r'\bиз шариков\b', 'шариками', value, flags=re.I)
    words = re.sub(r'\s+', ' ', value).strip(' ,.-').lower().split()
    if not words or ' '.join(words) in NOT_A_WEAVE:
        return ''
    if all(w.endswith(('ая', 'яя')) for w in words):
        words = [w[:-2] + ('ое' if w.endswith('ая') else 'ее') for w in words]
    value = ' '.join(words)
    return value[:1].upper() + value[1:]


def publish(plan, preview):
    for product in plan['products']:
        p = preview/safe_name(product['img'])
        if p.is_symlink() or not p.is_file() or not p.stat().st_size: raise ValueError('Missing photo: ' + product['img'])
    # Publish only local completed photographs, never unresolved FTP URLs.
    plan = json.loads(json.dumps(plan))
    photo_hashes = {}
    for details in plan['details'].values():
        photos, seen = [], set()
        for src in details['photos']:
            image = preview/safe_name(src)
            if image.is_symlink() or not image.is_file() or not image.stat().st_size: continue
            if src not in photo_hashes: photo_hashes[src] = hashlib.sha256(image.read_bytes()).hexdigest()
            digest = photo_hashes[src]
            if digest not in seen: photos.append(src); seen.add(digest)
        details['photos'] = details['photoOriginals'] = photos
    white_photos = {}
    for product in plan['products']:
        if (product['c'] in HOME_CATEGORIES and any(product['st'])
                and not product.get('noMainPhotoEvidence') and product['img'] != MISSING_PHOTO):
            src = product['img']
            key = (src, product['c'] == 'Цепи')
            if key not in white_photos:
                white_photos[key] = white_product_shot(preview / safe_name(src), chain_closeup=key[1])
            if white_photos[key]:
                product['whiteCategoryPhoto'] = True
        for key in ('modelIdentity', 'noMainPhotoEvidence'):
            product.pop(key, None)
        weave = weave_filter(plan['details'].get(product['id'], {}).get('specs', []))
        if weave:
            product['w'] = weave
    # The grid needs prices and availability. Load descriptions and original
    # galleries only when the shopper opens a product.
    buckets = {}
    directory = preview / 'assets/catalog-details'
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o755)
    for product in plan['products']:
        key = hashlib.sha256(product['id'].encode()).hexdigest()[:2]
        product['detailBucket'] = key
        buckets.setdefault(key, {})[product['id']] = plan['details'][product['id']]
    files = {}
    for key, details in buckets.items():
        payload = json.dumps(details, ensure_ascii=False, separators=(',', ':')).encode()
        name = hashlib.sha256(payload).hexdigest() + '.json'
        target = directory/name
        if not target.exists():
            tmp = target.with_suffix('.tmp')
            tmp.write_bytes(payload)
            tmp.chmod(0o644)
            tmp.replace(target)
        files[key] = 'assets/catalog-details/' + name
    entries = [('UM_MODEL_ALIASES', plan.get('aliases', {})), ('UM_CATALOG_SOURCE', plan['meta']),
               ('UM_SALONS', plan['salons']), ('UM_PRODUCTS', plan['products']),
               ('UM_DETAIL_FILES', files), ('UM_PRODUCT_DETAILS', {}), ('UM_1C_OFFERS', plan['offers']),
               ('UM_VARIANTS_DEMO', False)]
    text = '/* Full validated 1C snapshot. Source XML and credentials are private. */\n'
    for key, value in entries: text += 'window.' + key + ' = ' + json.dumps(value, ensure_ascii=False, separators=(',', ':')) + ';\n'
    temp = preview/'data.js.tmp'
    with temp.open('w') as output:
        output.write(text);output.flush();os.fsync(output.fileno())
    os.chmod(temp,0o644)
    packed = preview/'data.js.gz.tmp'
    packed.write_bytes(gzip.compress(text.encode('utf-8'), compresslevel=5, mtime=0))
    packed.chmod(0o644)
    # A matching mtime ties the compressed representation to this release. The
    # storefront falls back to uncompressed JS during the two atomic renames.
    ns = temp.stat().st_mtime_ns
    os.utime(packed, ns=(ns, ns))
    packed.replace(preview/'data.js.gz')
    temp.replace(preview/'data.js')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['prepare','photos','publish'])
    p.add_argument('--registry', type=Path, default=Path('integration/model-groups.json'))
    p.add_argument('--all-photos', action='store_true', help='Download every angle; default downloads one original per product')
    p.add_argument('--source', type=Path, default=Path('.local/1c-real-20261113/source'))
    p.add_argument('--plan', type=Path, default=Path('.local/1c-catalog-plan.json'))
    p.add_argument('--credentials', type=Path, default=Path('.local/ftp-source.json'))
    p.add_argument('--preview', type=Path, default=Path('preview'))
    a=p.parse_args()
    if a.action=='prepare':
        registry=json.loads(a.registry.read_text())
        plan=make_plan(a.source, registry); a.plan.write_text(json.dumps(plan, ensure_ascii=False)); a.plan.chmod(0o600)
        print(json.dumps(plan['meta'], ensure_ascii=False)); print('Photos:',len(plan['images']))
    else:
        plan=json.loads(a.plan.read_text())
        if a.action=='photos': download_images(plan, a.credentials, a.preview/'assets/1c', a.all_photos)
        else:
            from integration.auto_import import run_snapshot
            result=run_snapshot(a.source,a.preview,Path('.local/auto-catalog'),a.preview/'assets/1c')
            latest=Path('.local/auto-catalog/latest-plan.json')
            if latest.exists(): shutil.copyfile(latest,a.plan)
            print(json.dumps(result,ensure_ascii=False))
