"""Shared storefront navigation and the local font loading contract."""
import re
from urllib.parse import urlencode

ARROW = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>'
BUYER_LINKS = [('account','Личный кабинет'),('delivery','Доставка и самовывоз'),('payment','Оплата и рассрочка'),('certificates','Подарочные сертификаты'),('trade-in','Золотой обмен'),('workshop','Ювелирная мастерская'),('warranty','Гарантия и возврат'),('faq','Вопросы и ответы')]
COMPANY_LINKS = [('about','О компании'),('salons','Наши салоны'),('reviews','Отзывы покупателей'),('promotions','Акции и предложения'),('news','Новости и статьи')]
CATEGORIES = ['Кольца','Обручальные','Серьги','Колье','Браслеты','Цепи','Подвесы']


def link(key, title):
    return f'<a href="{key}.html">{title}</a>'


def footer():
    categories = ''.join('<li><a href="catalog.html?'+urlencode({'c':c})+'">'+c+'</a></li>' for c in CATEGORIES)
    buyers = ''.join('<li>'+link(*item)+'</li>' for item in BUYER_LINKS)
    company = ''.join('<li>'+link(*item)+'</li>' for item in COMPANY_LINKS)
    return f'''<footer class="foot"><div class="shell"><div class="foot__grid"><div class="foot__brand"><img src="assets/logo-white.png" alt="Ювелирный мир" width="170" height="26"><p>Семейная сеть ювелирных салонов в Тюмени. С 2003 года помогаем находить украшения, которые хочется носить.</p><div class="foot__soc"><a href="tel:+79630611111">Позвонить</a><a href="mailto:anna.umir@mail.ru">Написать</a></div><p class="foot__contact"><a href="tel:+79630611111">+7 963 061 11 11</a><br><a href="mailto:anna.umir@mail.ru">anna.umir@mail.ru</a></p></div><div><h4>Украшения</h4><ul>{categories}</ul></div><div><h4>Покупателю</h4><ul>{buyers}</ul></div><div><h4>Ювелирный мир</h4><ul>{company}<li>Тюмень · четыре салона</li><li>Пн–Сб 10:00–20:00<br>Вс 10:00–19:00</li></ul></div></div><div class="foot__legal"><span>© 2003—2026 «Ювелирный мир», Тюмень</span><a href="privacy.html">Персональные данные</a><a href="terms.html">Условия заказа</a><a href="legal.html">Реквизиты</a></div></div></footer>'''


def main_nav():
    groups = [
        ('Украшения', [('catalog.html?'+urlencode({'c':c}),c) for c in ['Кольца','Серьги','Колье','Подвесы']]),
        ('Особенный выбор', [('catalog.html?'+urlencode({'c':c}),c) for c in ['Обручальные','Браслеты','Цепи']]+[('certificates.html','Подарочные сертификаты')]),
        ('По материалу', [('catalog.html?'+urlencode({'m':m}),m) for m in ['Белое золото','Красное золото','Жёлтое золото','Серебро']]),
        ('По бюджету', [('catalog.html?max='+str(v),'До '+f'{v:,}'.replace(',',' ')+' ₽') for v in [15000,30000,50000]]+[('promotions.html','Акции и предложения')]),
    ]
    mega=''.join('<div><h4>'+title+'</h4><ul>'+''.join('<li><a href="'+url+'">'+label+'</a></li>' for url,label in items)+'</ul></div>' for title,items in groups)
    return '<nav class="nav" aria-label="Основная навигация"><div class="nav__item" data-mega><a href="catalog.html">Каталог <svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-chev"/></svg></a><div class="mega">'+mega+'</div></div><a href="catalog.html?'+urlencode({'c':'Обручальные'})+'">Обручальные</a><a href="promotions.html">Акции</a><a href="certificates.html">Сертификаты</a><a href="salons.html">Салоны</a></nav>'


def apply(directory):
    for name in ['index','catalog','product']:
        path=directory/(name+'.html');text=path.read_text()
        text=re.sub(r'<link[^>]+href="https://fonts\.(?:googleapis|gstatic)\.com[^"]*"[^>]*>\s*','',text)
        text=re.sub(r'<link[^>]+(?:typography|customer-pages)\.css[^>]*>\s*','',text)
        text=re.sub(r'<link[^>]+rel="preload"[^>]+href="assets/fonts/[^\"]+"[^>]*>\s*','',text)
        fonts='<link rel="preload" href="assets/fonts/proposals/manrope.woff2" as="font" type="font/woff2" crossorigin>\n'
        fonts+='<link rel="preload" href="assets/fonts/proposals/cormorantgaramond.woff2" as="font" type="font/woff2" crossorigin>\n'
        text=text.replace('</head>',fonts+'<link rel="stylesheet" href="typography.css?v=20261111-approved">\n<link rel="stylesheet" href="customer-pages.css?v=20261111-approved">\n</head>')
        text=re.sub(r'<nav class="nav" aria-label="Основная навигация">.*?</nav>',main_nav(),text,flags=re.S)
        text=re.sub(r'<nav aria-label="О магазине">.*?</nav>','<nav aria-label="О магазине"><a href="about.html">О компании</a><a href="news.html">Новости</a><a href="delivery.html">Доставка и оплата</a><a href="faq.html">Помощь</a></nav>',text,flags=re.S)
        text=re.sub(r'<footer class="foot">.*?</footer>',footer(),text,flags=re.S)
        text=text.replace('common.js?v=20261103-info','common.js?v=20261103-brand')
        for css in ['style','refresh','catalog','product-page']:
            text=text.replace(css+'.css?v=20261103-white',css+'.css?v=20261103-brand')
        if name=='index':
            text=text.replace('<a href="salons.html">Салоны и контакты</a>','<a href="about.html">О компании</a>')
            # The service teaser leads to the programme instead of a generic phone panel.
            text=text.replace('<button class="text-button" type="button" data-consult>Уточнить услугу','<a class="text-button" href="jewelry-spa.html">Уточнить услугу')
            text=text.replace('Уточнить услугу <svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg></button>','Уточнить услугу <svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg></a>')
            text=text.replace('Уточнить услугу</button>','Уточнить услугу</a>')
        for script in ['data','product-details','offers','variants','pricing','photos','app','common','catalog','product-page']:
            text=re.sub(r'src="'+script+r'\.js(?:\?[^"]*)?"', 'src="'+script+'.js?v=20261116-models"', text)
        path.write_text(text)

    path=directory/'common.js';text=path.read_text()
    menu="function showMenu(){var body='<nav class=\"mobile-menu\" aria-label=\"Мобильная навигация\"><p class=\"mobile-menu__heading\">Украшения</p>'+navLink('Все украшения')+"+str(CATEGORIES).replace("'",'"')+".map(function(c){return navLink(c,{c:c});}).join('')+'<p class=\"mobile-menu__heading\">Особенный выбор</p>"
    for key,title in [('promotions','Акции и предложения'),('certificates','Подарочные сертификаты'),('trade-in','Золотой обмен')]:
        menu += '<a href="'+key+'.html">'+title+"'+icon('arrow')+'"+'</a>'
    menu += '<p class="mobile-menu__heading">Покупателю</p>'
    for key,title in BUYER_LINKS:
        if key not in ['certificates','trade-in']:
            menu += '<a href="'+key+'.html">'+title+"'+icon('arrow')+'"+'</a>'
    menu += '<p class="mobile-menu__heading">Ювелирный мир</p>'
    for key,title in COMPANY_LINKS:
        if key!='promotions':
            menu += '<a href="'+key+'.html">'+title+"'+icon('arrow')+'"+'</a>'
    menu += "</nav>';openPanel('Меню',body,'<a class=\"text-button\" href=\"tel:+79630611111\">+7 963 061 11 11</a>','menu');var b=$('.burger');if(b)b.setAttribute('aria-expanded','true');}"
    text=re.sub(r'function showMenu\(\).*?(?=\n  function showSalons)',lambda _:menu,text,flags=re.S)
    path.write_text(text)

    # Existing selectors inherit the two brand faces, including dynamically rendered panels.
    for path in directory.glob('*.css'):
        if path.name=='typography.css':
            continue
        text=path.read_text()
        text=re.sub(r"(?:'Prata'|Prata),\s*(?:'Playfair Display',\s*)?Georgia,\s*serif",'var(--font-display)',text)
        text=text.replace("'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",'var(--font-ui)')
        text=re.sub(r"(?:'Inter'|Inter),\s*sans-serif",'var(--font-ui)',text)
        path.write_text(text)
    from absolute_links import main as absolute_links; absolute_links()  # ссылки от корня сайта: карточки открываются по вложенным адресам
