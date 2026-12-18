"""Checkout and news pages with the shared storefront shell.

python3 scripts/build_shop_pages.py            # rebuild pages from content/news.json
python3 scripts/build_shop_pages.py --import   # first re-import promotions from the old site

Until the Bitrix API is connected, news are the client's real promotions from
uvelirniymir72.ru/sale/ (Bitrix «Акции»). The Bitrix «Новости» and «Блог»
infoblocks still hold Aspro demo posts, so they are not imported.
"""
import argparse, html, io, json, re, sys, time, urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / 'preview'
NEWS = ROOT / 'content/news.json'
MEDIA = P / 'assets/news'
OLD = 'https://uvelirniymir72.ru'
VERSION = '20261214-shop'
ARROW = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>'
SOURCES = [  # old-site path, local slug, type
    ('/sale/vzlom_seyfa/', 'vzlom-seyfa', 'news'),
    ('/sale/spa_dlya_ukrasheniy/', 'spa-dlya-ukrasheniy', 'news'),
    ('/sale/yuvelirnyy_obmen/', 'zolotoy-obmen', 'news'),
    ('/sale/malenkaya_data_bolshoy_prazdnik/', 'malenkaya-data', 'news'),
    ('/sale/klyuch_v_ee_serdtsu/', 'klyuch-k-ee-serdtsu', 'blog'),
]
TITLES = {'ВЗЛОМ СЕЙФА': 'Взломай сейф с подарками', 'ЗОЛОТОЙ ОБМЕН': 'Золотой обмен', 'Ключ к ее сердцу': 'Ключ к её сердцу: как выбрать драгоценный подарок'}
SIZE_GUIDE = {
    'slug': 'kak-uznat-razmer-koltsa', 'type': 'blog', 'title': 'Как узнать размер кольца', 'kicker': 'советы покупателям',
    'cover': 'assets/editorial/salon-lenina-81.webp', 'source': 'product.html — подсказка «Как выбрать размер кольца»',
    'blocks': [
        {'type': 'p', 'text': 'Самый точный способ — примерка в салоне. Для предварительного выбора подойдёт кольцо, которое удобно сидит на нужном пальце.'},
        {'type': 'h', 'text': 'Как измерить дома'},
        {'type': 'li', 'text': 'Положите кольцо на линейку и измерьте внутренний диаметр, без толщины металла.'},
        {'type': 'li', 'text': 'Диаметр в миллиметрах — ориентир для российского размера: например, 17 мм соответствует размеру 17.'},
        {'type': 'li', 'text': 'Широкое кольцо может сидеть плотнее узкого. Окончательный размер лучше выбрать на примерке.'},
        {'type': 'h', 'text': 'Если кольцо — подарок'},
        {'type': 'p', 'text': 'Если кольца для измерения нет, консультант поможет с подбором. Приблизительное измерение не гарантирует посадку, поэтому размер лучше уточнить в салоне.'},
    ],
}


class Content(HTMLParser):
    """Text blocks and images of the first div.content-text on an Aspro detail page."""
    BLOCK = {'p', 'div', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'tr', 'ul', 'ol'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0; self.done = False; self.blocks = []; self.text = ''; self.bold = 0; self.bold_chars = 0; self.li = 0
        self.kicker = ''; self._kicker = False; self.cover = ''; self.title = ''; self._title = False

    def flush(self):
        text = re.sub(r'\s+', ' ', self.text).strip()
        if text and text != 'Назад к списку':
            kind = 'li' if self.li else ('h' if self.bold_chars >= 0.9 * len(self.text.strip()) and len(text) <= 90 else 'p')
            self.blocks.append({'type': kind, 'text': text})
        self.text = ''; self.bold_chars = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs); cls = a.get('class') or ''
        if tag == 'h1' and not self.title: self._title = True
        if tag == 'div' and 'sale-text' in cls and not self.kicker: self._kicker = True
        src = a.get('data-src') or a.get('src') or ''
        if tag == 'img' and src.startswith('/upload/iblock/') and not self.cover and self.title: self.cover = src
        if self.done: return
        if self.depth == 0:
            if tag == 'div' and 'content-text' in cls.split(): self.depth = 1
            return
        if tag == 'div': self.depth += 1
        if tag in self.BLOCK: self.flush()
        if tag == 'li': self.li += 1
        if tag in ('b', 'strong'): self.bold += 1
        if tag == 'img' and src.startswith('/upload/'):
            self.blocks.append({'type': 'img', 'src': src, 'alt': a.get('title') or ''})

    def handle_endtag(self, tag):
        if tag == 'h1': self._title = False
        if tag == 'div': self._kicker = False
        if self.done or self.depth == 0: return
        if tag in self.BLOCK: self.flush()
        if tag == 'li': self.li = max(0, self.li - 1)
        if tag in ('b', 'strong'): self.bold = max(0, self.bold - 1)
        if tag == 'div':
            self.depth -= 1
            if self.depth == 0: self.flush(); self.done = True

    def handle_data(self, data):
        if self._title: self.title += data
        if self._kicker: self.kicker += data
        if self.depth and not self.done:
            self.text += data
            if self.bold: self.bold_chars += len(data.strip())


def fetch(path):
    request = urllib.request.Request(OLD + path, headers={'User-Agent': 'Mozilla/5.0 (storefront content import)'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def save_image(src, name):
    from PIL import Image
    image = Image.open(io.BytesIO(fetch(src)))
    if image.mode in ('RGBA', 'LA', 'P'):
        image = image.convert('RGBA'); background = Image.new('RGB', image.size, 'white')
        background.paste(image, mask=image.split()[-1]); image = background
    image = image.convert('RGB'); image.thumbnail((1600, 1600))
    MEDIA.mkdir(parents=True, exist_ok=True)
    target = MEDIA / (name + '.webp'); image.save(target, 'WEBP', quality=82)
    return 'assets/news/' + target.name


def import_news():
    items = []
    for path, slug, kind in SOURCES:
        parser = Content(); parser.feed(fetch(path).decode('utf-8', 'replace'))
        title = re.sub(r'\s+', ' ', parser.title).strip()
        blocks, n = [], 0
        for block in parser.blocks:
            if block['type'] == 'img':
                n += 1; blocks.append({'type': 'img', 'src': save_image(block['src'], f'{slug}-{n}'), 'alt': ''})
            elif not (blocks and blocks[-1].get('text') == block['text']):
                blocks.append(block)
        items.append({'slug': slug, 'type': kind, 'title': TITLES.get(title, title), 'kicker': re.sub(r'\s+', ' ', parser.kicker).strip(),
                      'cover': save_image(parser.cover, slug) if parser.cover else '', 'source': OLD + path, 'blocks': blocks})
        print('imported', slug, len(blocks), 'blocks', file=sys.stderr)
    items.append(SIZE_GUIDE)
    NEWS.write_text(json.dumps({'importedAt': time.strftime('%Y-%m-%d'), 'note': 'Временный источник до подключения Битрикса: реальные акции со старого сайта и подсказка по размерам с витрины.', 'items': items}, ensure_ascii=False, indent=1) + '\n')


def e(value): return html.escape(str(value), quote=True)


def lead(item):
    text = next((b['text'] for b in item['blocks'] if b['type'] == 'p'), '')
    if len(text) <= 200: return text
    cut = text[:200]; end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
    return (cut[:end + 1] if end > 80 else cut.rsplit(' ', 1)[0] + '…')


def card(item):
    image = f'<img src="{e(item["cover"])}" alt="" width="640" height="420" loading="lazy">' if item.get('cover') else ''
    label = 'Статья' if item['type'] == 'blog' else 'Новость'
    return (f'<article class="news-card"><a href="news-{e(item["slug"])}.html">{image}<p class="kicker">{label}{" · " + e(item["kicker"]) if item.get("kicker") else ""}</p>'
            f'<h3>{e(item["title"])}</h3><p>{e(lead(item))}</p><span class="news-card__more">Читать {ARROW}</span></a></article>')


def body(blocks):
    out, in_list = [], False
    for b in blocks:
        if b['type'] == 'li' and not in_list: out.append('<ul>'); in_list = True
        if b['type'] != 'li' and in_list: out.append('</ul>'); in_list = False
        if b['type'] == 'li': out.append(f'<li>{e(b["text"])}</li>')
        elif b['type'] == 'h': out.append(f'<h2>{e(b["text"])}</h2>')
        elif b['type'] == 'img': out.append(f'<figure><img src="{e(b["src"])}" alt="{e(b.get("alt", ""))}" loading="lazy"></figure>')
        else: out.append(f'<p>{e(b["text"])}</p>')
    if in_list: out.append('</ul>')
    return ''.join(out)


def shell(title, description, main, scripts='', robots=''):
    index = (P / 'index.html').read_text()
    prefix = index[:index.index('<main id="main">')]; suffix = index[index.index('<footer class="foot">'):]
    prefix = re.sub(r'<title>.*?</title>', '<title>' + e(title) + ' — Ювелирный мир</title>', prefix)
    prefix = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="' + e(description) + '">' + ('\n<meta name="robots" content="' + robots + '">' if robots else ''), prefix)
    suffix = re.sub(r'<script src="hero-slider\.js[^"]*"></script>\s*', '', suffix)
    if scripts: suffix = suffix.replace('</body>', scripts + '\n</body>')
    return prefix + main + suffix


def crumbs(*items):
    parts = ['<a href="index.html">Главная</a>']
    for href, label in items:
        parts.append('<span aria-hidden="true">/</span>' + (f'<a href="{href}">{e(label)}</a>' if href else f'<span aria-current="page">{e(label)}</span>'))
    return '<nav class="crumbs" aria-label="Хлебные крошки">' + ''.join(parts) + '</nav>'


def build_pages(items):
    news = [i for i in items if i['type'] == 'news']; blog = [i for i in items if i['type'] == 'blog']
    main = ('<main id="main" class="shell news-page">' + crumbs((None, 'Новости и статьи')) +
            '<header class="news-head"><p class="kicker">Ювелирный мир</p><h1 class="d1">Новости и статьи</h1><p class="lede">Акции, услуги салонов и советы по выбору украшений.</p>'
            '<nav class="news-jump" aria-label="Разделы"><a href="#news">Новости</a><a href="#blog">Статьи</a></nav></header>'
            f'<section class="news-section" id="news"><h2 class="d2">Новости</h2><div class="news-grid">{"".join(map(card, news))}</div></section>'
            f'<section class="news-section" id="blog"><h2 class="d2">Статьи</h2><div class="news-grid">{"".join(map(card, blog))}</div></section></main>')
    (P / 'news.html').write_text(shell('Новости и статьи', 'Новости, акции и советы сети ювелирных салонов «Ювелирный мир» в Тюмени.', main))
    for item in items:
        others = [i for i in items if i['slug'] != item['slug']][:3]
        label = 'Статья' if item['type'] == 'blog' else 'Новость'
        cover = f'<img class="news-article__cover" src="{e(item["cover"])}" alt="" width="1600" height="1000">' if item.get('cover') else ''
        main = ('<main id="main" class="shell news-article">' + crumbs(('news.html', 'Новости и статьи'), (None, item['title'])) +
                f'<article><header class="news-article__head"><p class="kicker">{label}{" · " + e(item["kicker"]) if item.get("kicker") else ""}</p><h1 class="d1">{e(item["title"])}</h1></header>{cover}'
                f'<div class="news-article__body">{body(item["blocks"])}</div>'
                f'<footer class="info-actions"><a class="btn btn--ink" href="catalog.html">Выбрать украшение {ARROW}</a><a class="btn btn--line" href="news.html">Все новости и статьи</a></footer></article>'
                f'<section class="news-section"><h2 class="d2">Другие материалы</h2><div class="news-grid">{"".join(map(card, others))}</div></section></main>')
        (P / f'news-{item["slug"]}.html').write_text(shell(item['title'], lead(item)[:160], main))
    # Home: the three newest items, news first.
    block = ('<!--um-news--><section class="sec shell home-news" id="news"><div class="sec__head"><div><p class="kicker">Новости и статьи</p><h2 class="d2">Что нового в салонах</h2></div>'
             f'<a class="more" href="news.html">Все материалы {ARROW}</a></div><div class="news-grid">{"".join(map(card, (news + blog)[:3]))}</div></section><!--/um-news-->\n\n')
    index = (P / 'index.html').read_text()
    if '<!--um-news-->' in index:
        index = re.sub(r'<!--um-news-->.*?<!--/um-news-->\n*', block, index, flags=re.S)
    else:
        index = index.replace('<section class="sec shell" id="salons">', block + '<section class="sec shell" id="salons">', 1)
    (P / 'index.html').write_text(index)


def build_checkout():
    main = ('<main id="main" class="shell checkout-page">' + crumbs((None, 'Оформление заказа')) +
            '<h1 class="d1">Оформление заказа</h1><div id="checkout" class="checkout" aria-busy="true"><p>Загружаем корзину…</p></div>'
            '<noscript><p>Для оформления заказа включите JavaScript или позвоните консультанту: <a href="tel:+79630611111">+7 963 061 11 11</a>.</p></noscript></main>')
    (P / 'checkout.html').write_text(shell('Оформление заказа', 'Оформление заказа в интернет-магазине «Ювелирный мир».', main, f'<script src="checkout.js?v={VERSION}"></script>', 'noindex'))


def update_shared():
    """Stylesheet and «Новости» links on every storefront page; idempotent."""
    for path in P.glob('*.html'):
        text = path.read_text(); before = text
        if 'shop.css' not in text and '</head>' in text:
            text = text.replace('</head>', f'<link rel="stylesheet" href="shop.css?v={VERSION}">\n</head>', 1)
        text = text.replace('<nav aria-label="О магазине"><a href="about.html">О компании</a><a href="delivery.html">',
                            '<nav aria-label="О магазине"><a href="about.html">О компании</a><a href="news.html">Новости</a><a href="delivery.html">')
        if 'href="news.html">Новости и статьи</a></li>' not in text:
            text = text.replace('<li><a href="promotions.html">Акции и предложения</a></li>', '<li><a href="promotions.html">Акции и предложения</a></li><li><a href="news.html">Новости и статьи</a></li>')
        text = re.sub(r'(common|product-page|catalog|account-page)\.js\?v=[^"]*"', lambda m: m.group(1) + '.js?v=' + VERSION + '"', text)
        if 'site-config.js' not in text:
            text = re.sub(r'(<script src="data\.js[^"]*"></script>\n?)', lambda m: m.group(1) + ('' if m.group(1).endswith('\n') else '\n') + '<script src="site-config.js"></script>\n', text, count=1)
        if text != before: path.write_text(text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--import', dest='do_import', action='store_true'); args = parser.parse_args()
    if args.do_import or not NEWS.exists(): import_news()
    items = json.loads(NEWS.read_text())['items']
    build_checkout(); build_pages(items); update_shared()
    from absolute_links import main as absolute_links; absolute_links()  # карточки и разделы открываются по вложенным адресам
    print('Built: checkout.html, news.html, ' + ', '.join('news-' + i['slug'] + '.html' for i in items))
