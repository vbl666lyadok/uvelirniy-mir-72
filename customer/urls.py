"""Человекопонятные адреса витрины.

Раздел: /catalog/<раздел>/ (транслитерация как на старом сайте: koltsa, sergi, kole, tsepi).
Карточка: /catalog/<раздел>/<название>-<код>/. Код — 8 знаков от ID модели. По нему карточка
находится, даже если в 1С поменяли название или раздел: старый адрес отвечает 301 на новый.
"""
import hashlib
import re

TRANSLIT = dict(zip('абвгдеёжзийклмнопрстуфхцчшщъыьэюя', ['a', 'b', 'v', 'g', 'd', 'e', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't', 'u', 'f', 'kh', 'ts', 'ch', 'sh', 'shch', '', 'y', '', 'e', 'yu', 'ya']))
TOKEN = re.compile(r'[0-9a-f]{8}')
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')


def slugify(text, limit=70):
    """«Кольцо обручальное из золота» → koltso-obruchalnoe-iz-zolota (не длиннее limit, по границе слова)."""
    out = ''.join(TRANSLIT.get(ch, ch) for ch in str(text or '').lower())
    out = re.sub(r'[^a-z0-9]+', '-', out).strip('-')
    if len(out) > limit:
        out = out[:limit + 1].rsplit('-', 1)[0] if '-' in out[:limit + 1] else out[:limit]
    return out.strip('-')


def token(model_id):
    return hashlib.sha1(str(model_id).encode()).hexdigest()[:8]


def category_slugs(names):
    """Адреса разделов; при совпадении транслитерации второй раздел получает номер."""
    result, used = {}, set()
    for name in names:
        base = slugify(name, 40) or 'razdel'
        slug, n = base, 2
        while slug in used:
            slug, n = base + '-' + str(n), n + 1
        used.add(slug)
        result[name] = slug
    return result


def product_path(category_slug, name, model_id):
    return '/catalog/' + category_slug + '/' + ((slugify(name) + '-') if slugify(name) else '') + token(model_id) + '/'


def split_product(segment):
    """Последний сегмент адреса карточки → код модели или None."""
    tail = segment.rsplit('-', 1)[-1]
    return tail if TOKEN.fullmatch(tail) and SLUG.fullmatch(segment) else None
