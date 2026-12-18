"""Build local customer pages with the shared storefront header/footer."""
from pathlib import Path
import json,re
from urllib.parse import quote_plus,quote
from customer_pages import PAGES as NEW_PAGES, SOURCES as NEW_SOURCES, page_nav
from customer_navigation import apply as update_navigation

ROOT=Path(__file__).resolve().parent.parent
P=ROOT/'preview'
update_navigation(P)
ROUTES={'https://uvelirniymir72.ru/help/delivery/':'delivery.html','https://uvelirniymir72.ru/help/payment/':'payment.html','https://uvelirniymir72.ru/services/yuvelirnaya-masterskaya/':'workshop.html','https://uvelirniymir72.ru/company/reviews/':'reviews.html','https://uvelirniymir72.ru/company/salony/':'salons.html','index.html#reviews':'reviews.html','index.html#salons':'salons.html'}

def local_links(text):
 for old,new in ROUTES.items():
  text=text.replace('href="'+old+'" target="_blank" rel="noopener"','href="'+new+'"').replace('href="'+old+'"','href="'+new+'"')
 text=text.replace('Доставка и самовывоз ↗','Доставка и самовывоз').replace('Оплата и рассрочка ↗','Оплата и рассрочка').replace('Ювелирная мастерская ↗','Ювелирная мастерская').replace('Услуги мастерской ↗','Услуги мастерской').replace('Все условия ↗','Все условия')
 text=text.replace('href="https://uvelirniymir72.ru/company/" target="_blank" rel="noopener">О компании ↗','href="salons.html">Салоны и контакты')
 text=text.replace('href="https://uvelirniymir72.ru/catalog/"','href="catalog.html"').replace('href="https://uvelirniymir72.ru/"','href="catalog.html"')
 return text

for name in ['index','catalog','product']:
 path=P/(name+'.html');text=local_links(path.read_text())
 if name=='index':
  text=re.sub(r'<section class="sec shell home-reviews".*?</section>\s*','',text,flags=re.S)
  text=re.sub(r'<section class="sec shell"><div class="home-help">.*?</section>\s*','',text,flags=re.S)
 text=text.replace('src="common.js?v=20261103-prices"','src="common.js?v=20261103-info"').replace('src="product-page.js?v=20261103-prices"','src="product-page.js?v=20261103-info"')
 path.write_text(text)

# Update links in the shared mobile menu, panels and dynamic product content.
path=P/'common.js';text=local_links(path.read_text())
text=text.replace("var d=(window.UM_PRODUCT_DETAILS||{})[p.id]||{};",'').replace("var source=d.sourceUrl&&d.sourceUrl.startsWith('https://uvelirniymir72.ru/')?d.sourceUrl:'';",'')
text=text.replace("+(source?'<a class=\"text-button\" href=\"'+esc(source)+'\" target=\"_blank\" rel=\"noopener\">Изделие на сайте магазина ↗</a>':'')",'')
text=text.replace("+'<a href=\"index.html#services\">Уход и сервис'+icon('arrow')+'</a></nav>'", "+'<a href=\"delivery.html\">Доставка и самовывоз'+icon('arrow')+'</a><a href=\"payment.html\">Оплата и рассрочка'+icon('arrow')+'</a><a href=\"workshop.html\">Мастерская'+icon('arrow')+'</a><a href=\"reviews.html\">Отзывы покупателей'+icon('arrow')+'</a></nav>'")
text=text.replace('<a href="index.html#services">Уход и сервис', '<a href="delivery.html">Доставка и самовывоз')
if '<a href="payment.html">Оплата и рассрочка' not in text:
 text=text.replace("+'</a></nav>';openPanel('Каталог и салоны'", "+'</a><a href=\"payment.html\">Оплата и рассрочка'+icon('arrow')+'</a><a href=\"workshop.html\">Мастерская'+icon('arrow')+'</a><a href=\"reviews.html\">Отзывы покупателей'+icon('arrow')+'</a></nav>';openPanel('Каталог и салоны'")
path.write_text(text)
path=P/'product-page.js';text=local_links(path.read_text())
text=re.sub(r" \+ \(details.sourceUrl \? '<a class=\"product-source\".*? : ''\)",'',text)
path.write_text(text)

ARROW='<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>'
PHONE='<a class="btn btn--ink" href="tel:+79630611111">Позвонить консультанту '+ARROW+'</a>'
PAGES=[
 ('delivery','Доставка и самовывоз','Получите украшение в салоне, с курьером или в отделении СДЭК. Способ и время получения согласуем с вами.',f'''
<section class="info-section"><div class="info-grid">
<article class="info-card"><span class="info-card__number num">01</span><h2>Забрать в салоне</h2><p>Выберите один из четырёх салонов. Консультант подтвердит заказ и подготовит украшение к вашему визиту.</p><p><strong>Резерв — до 3 рабочих дней.</strong></p></article>
<article class="info-card"><span class="info-card__number num">02</span><h2>Получить с курьером</h2><p>Согласуем адрес и удобное время. Предоплата для оформления доставки не нужна.</p><p>При получении доступны наличные, карта через терминал, перевод и сервис «Долями».</p></article>
<article class="info-card"><span class="info-card__number num">03</span><h2>Доставка по России</h2><p>Отправляем через СДЭК в регионы, где работает служба: до двери или до пункта выдачи.</p><p>Заказ оплачивается при получении.</p></article>
</div><div class="info-highlight"><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-truck"/></svg><p><b>При заказе от 15 000 ₽ доставка бесплатна.</b><br>Для меньшей суммы стоимость рассчитает менеджер при согласовании заказа.</p></div></section>
<section class="info-section"><h2 class="d2">Как договориться о получении</h2><ol class="info-steps"><li>Выберите украшение и подходящий размер.</li><li>Свяжитесь с консультантом для подтверждения заказа.</li><li>Согласуйте салон, адрес доставки и время.</li></ol><div class="info-actions">{PHONE}<a class="btn btn--line" href="salons.html">Выбрать салон</a><a class="text-button" href="payment.html">Способы оплаты {ARROW}</a></div></section>'''),
 ('payment','Оплата и рассрочка','Выберите удобный способ оплаты. При получении заказа можно рассчитаться в салоне или у курьера.',f'''
<section class="info-section"><h2 class="d2">Оплата покупки</h2><ul class="info-methods"><li>Наличные</li><li>Банковская карта</li><li>Подарочный сертификат «Ювелирный мир»</li></ul><p>Для оформления заказа платёжные данные на сайте не нужны. О возможности использовать сертификат сообщите консультанту заранее.</p></section>
<section class="info-section"><h2 class="d2">Покупка частями</h2>
<details class="info-details" open><summary>Долями — четыре платежа</summary><div><p>Первый платёж составляет 25% покупки. Оставшиеся три списываются автоматически с интервалом две недели.</p><p>Сообщите о выборе сервиса консультанту. На кассе оформление проходит со смартфона по QR-коду.</p></div></details>
<details class="info-details"><summary>Карта «Халва»</summary><div><p>Лимит — до 500 000 ₽, первоначальный взнос — 0 ₽. Базовый срок — 6 месяцев; он может зависеть от действующих акций.</p><p>Для оформления карты в салоне потребуется паспорт. Возраст покупателя — от 20 до 75 лет, гражданство РФ и постоянная регистрация.</p></div></details>
<details class="info-details"><summary>Рассрочка от Сбера</summary><div><p>Сумма покупки — от 3 000 до 300 000 ₽, срок — 6 или 9 месяцев, первоначальный взнос — 0 ₽.</p><p>Сервис доступен держателям подходящих дебетовых карт с приложением СберБанк Онлайн. Возможность оформления проверяется при покупке.</p></div></details>
</section><section class="info-section"><p>Условия выбранного сервиса и действие скидок уточните у консультанта перед покупкой.</p><div class="info-actions">{PHONE}<a class="btn btn--line" href="salons.html">Наши салоны</a></div></section>'''),
 ('workshop','Ювелирная мастерская','Поможем восстановить украшение, закрепить камень и вернуть изделию ухоженный вид. Также ремонтируем очки.',f'''
<img class="info-workshop-photo" src="assets/editorial/salon-lenina-83.webp" alt="Интерьер салона на Ленина, 83" width="1200" height="1600">
<section class="info-section"><h2 class="d2">Работы и стоимость</h2><dl class="info-price-list">
<div><dt>Восстановление ювелирных изделий</dt><dd>Серебро — от 150 ₽<br>Золото — от 250 ₽</dd></div>
<div><dt>Пайка лазером</dt><dd>Серебро — от 200 ₽<br>Золото — от 300 ₽</dd></div>
<div><dt>Фиксация камней</dt><dd>от 200 ₽</dd></div>
<div><dt>Ремонт оправ очков</dt><dd>от 300 ₽</dd></div>
<div><dt>Обновление родиевого покрытия белого золота</dt><dd>от 1 000 ₽</dd></div>
</dl></section><section class="info-section"><h2 class="d2">Где найти мастерскую</h2><p>Мастерские находятся в трёх салонах. Приём изделий и удобное время визита уточните по телефону.</p><div class="info-salon-links"><a href="salons.html#lenina-83">Ленина, 83 {ARROW}</a><a href="salons.html#respubliki-48">Республики, 48 {ARROW}</a><a href="salons.html#respubliki-181">Республики, 181 {ARROW}</a></div></section>
<section class="info-section"><p>Стоимость, срок и сложность работы обсудите с мастером до начала ремонта.</p><div class="info-actions">{PHONE}</div></section>''')]

REVIEWS=[
 {'name':'Сергей Майстренко','date':'2019-11-16','displayDate':'16 ноября 2019','topic':'О покупке серебряных ложек','quote':'Спасибо за обслуживание!','summary':'Покупатель благодарит сотрудников после покупки ложек из серебра.'},
 {'name':'Прекрасная девушка','topic':'О выборе серёг','quote':'Очень уютный салон!','summary':'Отмечает помощь консультантов салона на Республики в подборе серёг.'},
 {'name':'Прекрасная девушка','topic':'О внимании сотрудников','quote':'внимательный персонал','summary':'Благодарит команду после получения выбранных серёжек.'},
 {'name':'Прекрасная девушка','topic':'О знакомстве с салоном','quote':'Были рады знакомству','summary':'Высоко оценивает обслуживание и впечатление от визита.'},
 {'name':'Прекрасная девушка','topic':'О покупке серёг','quote':'Очень довольны!','summary':'Делится радостью от приобретения украшений, которые выбирали заранее.'},
 {'name':'Milky Way','topic':'О помощи с выбором','quote':'Вы — супер!','summary':'Благодарит консультанта Анну за увлечённый рассказ и помощь.'},
 {'name':'Владимир','date':'2020-08-14','displayDate':'14 августа 2020','topic':'О работе консультанта','quote':'теперь — только к вам!','summary':'Отмечает профессионализм Анны и её любовь к своей работе.'}
]
review_html=''.join('<figure class="info-review"><p class="info-review__topic">'+r['topic']+'</p><blockquote>«'+r['quote']+'»</blockquote><p class="info-review__summary">'+r['summary']+'</p><figcaption><b>'+r['name']+'</b>'+('<time datetime="'+r['date']+'">'+r['displayDate']+'</time>' if r.get('date') else '')+'</figcaption></figure>' for r in REVIEWS)
PAGES.append(('reviews','Отзывы покупателей','Ваши впечатления о выборе украшений, обслуживании и встречах в наших салонах.',f'<section class="info-section"><div class="info-review-grid">{review_html}</div></section><section class="info-section"><h2 class="d2">Поделитесь впечатлением</h2><p>Расскажите о покупке и салоне, в котором побывали. Будем рады вашему письму.</p><div class="info-actions"><a class="btn btn--ink" href="mailto:anna.umir@mail.ru?subject={quote("Отзыв о Ювелирном мире")}">Написать отзыв {ARROW}</a></div></section>'))

SALONS=[
 ('lenina-81','Ленина, 81','Студия обручальных колец','Специализированный салон свадебных колец и украшений.'),
 ('lenina-83','Ленина, 83','Салон и мастерская','Украшения и услуги ювелирного мастера.'),
 ('respubliki-48','Республики, 48','Флагманский салон · мастерская','Выбор украшений и ювелирная мастерская.'),
 ('respubliki-181','Республики, 181','Салон и мастерская','Салон в районе ДК «Строитель» и услуги мастера.')]
salon_html=''.join(f'''<article class="info-salon" id="{slug}"><img src="assets/editorial/salon-{slug}.webp" alt="Салон Ювелирный мир: {address}" width="1200" height="1600" loading="lazy"><div class="info-salon__body"><p class="info-salon__role">{role}</p><h2>{address}</h2><p class="info-salon__hours">{description}<br>Пн–Сб: 10:00–20:00<br>Вс: 10:00–19:00</p><a class="num" href="tel:+79630611111">+7 963 061 11 11</a><div class="info-actions"><a href="https://yandex.ru/maps/?text={quote_plus('Ювелирный мир Тюмень '+address)}" target="_blank" rel="noopener">Построить маршрут ↗</a><a href="catalog.html?salon={quote_plus(address)}">Украшения салона {ARROW}</a></div></div></article>''' for slug,address,role,description in SALONS)
PAGES.append(('salons','Наши салоны','Четыре салона в Тюмени. Выберите удобный адрес для знакомства с украшениями и примерки.',f'<section class="info-section"><div class="info-salons">{salon_html}</div></section><section class="info-section"><h2 class="d2">На связи</h2><p>Единый телефон сети: <a href="tel:+79630611111">+7 963 061 11 11</a>.<br>Электронная почта: <a href="mailto:anna.umir@mail.ru">anna.umir@mail.ru</a>.</p><div class="info-actions"><a class="btn btn--line" href="workshop.html">Услуги мастерской {ARROW}</a><a class="text-button" href="delivery.html">Доставка и самовывоз {ARROW}</a></div></section>'))

PAGES.extend(NEW_PAGES)
index=(P/'index.html').read_text();prefix=index[:index.index('<main id="main">')];suffix=index[index.index('<footer class="foot">'):]
for key,title,lede,body in PAGES:
 head=re.sub(r'<title>.*?</title>','<title>'+title+' — Ювелирный мир</title>',prefix)
 head=re.sub(r'<meta name="description" content="[^"]*">','<meta name="description" content="'+lede+'">',head)
 head=re.sub(r'(<link rel="stylesheet" href="typography\.css[^"]*">)',r'<link rel="stylesheet" href="info.css?v=20261103-brand">\n\1',head)
 nav=''.join('<a href="'+k+'.html"'+(' aria-current="page"' if k==key else '')+'>'+v+'</a>' for k,v in page_nav(key))
 main='<main id="main" class="shell info-page"><nav class="crumbs" aria-label="Хлебные крошки"><a href="index.html">Главная</a><span aria-hidden="true">/</span><span aria-current="page">'+title+'</span></nav><div class="info-layout"><nav class="info-nav" aria-label="Покупателю">'+nav+'</nav><article class="info-content"><header class="info-hero"><p class="kicker">Покупателю</p><h1 class="d1">'+title+'</h1><p class="lede">'+lede+'</p></header>'+body+'</article></div></main>\n'
 page_suffix=suffix.replace('</body>','<script src="customer-pages.js?v=20261103-brand"></script>\n</body>')
 (P/(key+'.html')).write_text(head+main+page_suffix)

sources={'checkedAt':'2026-11-03','pages':{'delivery.html':['https://uvelirniymir72.ru/help/delivery/'],'payment.html':['https://uvelirniymir72.ru/help/payment/'],'workshop.html':['https://uvelirniymir72.ru/services/yuvelirnaya-masterskaya/'],'reviews.html':['https://uvelirniymir72.ru/company/reviews/'],'salons.html':['https://uvelirniymir72.ru/company/salony/','https://uvelirniymir72.ru/contacts/','https://uvelirniymir72.ru/services/yuvelirnaya-masterskaya/']},'reviews':REVIEWS,'notes':'Only customer-facing facts were migrated. Reviews use short quotations and summaries; dates appear only when supplied by the original. No external scripts or unrelated page content were imported.'}
sources['pages'].update(NEW_SOURCES)
sources['notes'] += ' Added promotions, certificates, Trade-in, service programmes and customer information. Expired seasonal offers were excluded. Retail and distance returns are distinguished using Rospotrebnadzor guidance. Certificate selection creates a contact draft, not a paid order. Trade-in calculator is indicative and limited to 70% of the purchase price.'
(ROOT/'content/info-sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n')
print('Built: '+', '.join(k+'.html' for k,_,_,_ in PAGES))

# Keep account assets and entry points on every regenerated customer page.
from build_account_pages import apply as update_account_pages
update_account_pages()
