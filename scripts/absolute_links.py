"""Перевести ссылки страниц витрины на адреса от корня сайта.

Карточки и разделы теперь открываются по вложенным адресам (/catalog/koltsa/…/), поэтому
относительные ссылки «style.css» и «catalog.html» там бы не работали. Скрипт повторяемый:
запускать после любых генераторов страниц (build_shop_pages.py, customer_navigation.py).

    python3 scripts/absolute_links.py
"""
import html
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from customer.urls import category_slugs  # noqa: E402

CATEGORIES = category_slugs(['Кольца', 'Обручальные', 'Серьги', 'Колье', 'Браслеты', 'Цепи', 'Подвесы', 'Кресты и образки', 'Броши', 'Подарки', 'Столовое серебро', 'Аксессуары'])
SKIP = ('/', '#', 'http:', 'https:', 'mailto:', 'tel:', 'data:', 'javascript:', '{', '$')
REVIEW = {'catalog-review.html', 'photo-mask-review.html', 'photo-review.html', 'font-pairings.html'}


def absolute(value):
    if not value or value.startswith(SKIP):
        return value
    parts = urlsplit(value)
    if parts.path == 'catalog.html':
        query = [(k, v) for k, v in parse_qsl(parts.query) if k != 'demo']
        cats = [v for k, v in query if k == 'c']
        target = '/catalog/'
        if len(cats) == 1 and cats[0] in CATEGORIES:
            target += CATEGORIES[cats[0]] + '/'; query = [(k, v) for k, v in query if k != 'c']
        return target + ('?' + urlencode(query) if query else '') + ('#' + parts.fragment if parts.fragment else '')
    if parts.path == 'index.html':
        return '/' + ('?' + parts.query if parts.query else '') + ('#' + parts.fragment if parts.fragment else '')
    return '/' + value


def convert(text):
    def attribute(match):
        name, quote, value = match.group(1), match.group(2), match.group(3)
        return name + '=' + quote + html.escape(absolute(html.unescape(value)), quote=False) + quote
    return re.sub(r'\b(href|src|action)=(")([^"]*)"', attribute, text)


def main():
    changed = []
    for path in sorted((ROOT / 'preview').glob('*.html')):
        if path.name in REVIEW:
            continue
        text = path.read_text(); new = convert(text)
        if new != text:
            path.write_text(new); changed.append(path.name)
    print('Absolute links:', ', '.join(changed) or 'nothing to change')


if __name__ == '__main__':
    main()
