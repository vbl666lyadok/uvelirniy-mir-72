"""Publish reviewed large photos and rebuild the static product metadata.

Run after process_photos.py --input preview/assets/products-hires-original
--output preview/assets/products-hires-cutout. Original RGB is verified before
publishing lossless WebP. The saved refresh plan contains source provenance.
"""
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from photo_review import approved

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'preview/assets/products-hires-cutout'


def publish():
    plan = json.loads((ROOT / 'photo-worker/refresh/products.json').read_text())
    manifest = json.loads((OUT / 'manifest.json').read_text())
    policy = json.loads((ROOT / 'photo-worker/photo-policy.json').read_text())
    keep_original = policy['keep_original']
    product_photos = policy['product_photos']
    low = json.loads((ROOT / 'preview/assets/products-cutout/manifest.json').read_text())
    details, provenance, validation = {}, [], []
    for product_id, product in plan.items():
        entry = {'sourceUrl': product['sourceUrl'], 'art': product['art'],
                 'specs': product['specs'], 'photos': [], 'photoOriginals': []}
        if product_id.startswith(('ring-', 'wedding-', 'bracelet-')):
            for label, value in product['specs']:
                if label == 'Размер' and re.fullmatch(r'\d{1,2}(?:[,.]\d)?', value):
                    entry['sizes'] = [value.replace(',', '.').removesuffix('.0')]
        for asset in product['assets']:
            original_path = ROOT / asset['originalPath']
            original_url = original_path.relative_to(ROOT / 'preview').as_posix()
            record = manifest['photos'].get(original_path.name)
            if original_path.name in keep_original or original_path.name not in product_photos or not record or not approved(original_path.name, record, policy, OUT):
                with Image.open(original_path) as image:
                    width, height = ImageOps.exif_transpose(image).size
                entry['photos'].append(original_url)
                entry['photoOriginals'].append(original_url)
                provenance.append({'productId': product_id, **asset, 'displayPath': original_url,
                                   'width': width, 'height': height, 'sourcePage': product['sourceUrl'],
                                   'presentation': 'original'})
                validation.append({'file': original_path.name, 'width': width, 'height': height,
                                   'presentation': 'original', 'rgbChangedPixels': 0,
                                   'rgbaChangedPixels': 0, 'pngBytes': 0, 'webpBytes': 0})
                continue
            record = manifest['photos'].get(original_path.name)
            if not record:
                raise ValueError(f'Missing processed photo: {original_path.name}')
            png = OUT / record['file']
            with Image.open(png) as image:
                rgba = image.convert('RGBA')
            with Image.open(original_path) as image:
                original = ImageOps.exif_transpose(image).convert('RGBA')
                profile = image.info.get('icc_profile')
            if rgba.size != original.size or not np.array_equal(np.asarray(rgba)[:, :, :3], np.asarray(original)[:, :, :3]):
                raise ValueError(f'Original RGB or dimensions changed: {png.name}')
            webp = png.with_suffix('.webp')
            profile_matches = False
            if webp.exists():
                with Image.open(webp) as image:
                    profile_matches = image.info.get('icc_profile') == profile
            if not webp.exists() or not profile_matches:
                options = {'icc_profile': profile} if profile else {}
                rgba.save(webp, format='WEBP', lossless=True, exact=True, method=4, **options)
            with Image.open(webp) as image:
                if not np.array_equal(np.asarray(rgba), np.asarray(image.convert('RGBA'))):
                    raise ValueError(f'WebP pixels changed: {webp.name}')
            served = webp.relative_to(ROOT / 'preview').as_posix()
            entry['photos'].append(served)
            entry['photoOriginals'].append(original_path.relative_to(ROOT / 'preview').as_posix())
            provenance.append({'productId': product_id, **asset, 'displayPath': served,
                               'width': rgba.width, 'height': rgba.height,
                               'sourcePage': product['sourceUrl'],
                               'thumbnailScore': product.get('thumbnailScore')})
            validation.append({'file': webp.name, 'width': rgba.width, 'height': rgba.height,
                               'rgbChangedPixels': 0, 'rgbaChangedPixels': 0,
                               'pngBytes': png.stat().st_size, 'webpBytes': webp.stat().st_size})
        if not entry['photos']:
            filename = product['originalFilename']
            entry['photos'] = ['assets/products-cutout/' + low['photos'][filename]['file']]
            entry['photoOriginals'] = ['assets/products/' + filename]
        details[product_id] = entry
    editorial = json.loads((ROOT / 'photo-worker/refresh/editorial.json').read_text())
    for item in editorial:
        slug = item.pop('page', '').removeprefix('jewelry-live-').removesuffix('.html')
        item.pop('local', None)
        item.pop('url', None)
        item['sourcePage'] = 'https://uvelirniymir72.ru/' + ('company/salony/' + slug + '/' if slug not in ['home', 'contacts'] else ('contacts/' if slug == 'contacts' else ''))
    js = '/* Photos and specifications from the source catalogue; live stock is confirmed by the salon. */\nwindow.UM_PRODUCT_DETAILS = ' + json.dumps(details, ensure_ascii=False, indent=2) + ';\n'
    target = ROOT / 'preview/product-details.js'
    temporary = target.with_suffix('.js.tmp')
    temporary.write_text(js)
    temporary.replace(target)
    (ROOT / 'photo-worker/sources-refresh.json').write_text(json.dumps({'sourceSite': 'https://uvelirniymir72.ru/', 'products': provenance, 'editorial': editorial}, ensure_ascii=False, indent=2) + '\n')
    (ROOT / 'photo-worker/refresh-validation.json').write_text(json.dumps(validation, indent=2) + '\n')
    print(json.dumps({'products': len(details), 'photos': len(validation),
                      'originalBackgrounds': sum(p.get('presentation') == 'original' for p in validation), 'rgbChangedPixels': 0,
                      'webpBytes': sum(p['webpBytes'] for p in validation)}))


if __name__ == '__main__':
    publish()
