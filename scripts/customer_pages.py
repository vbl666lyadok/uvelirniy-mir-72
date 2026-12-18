"""Curated customer content. Source facts were checked on 3 November 2026."""
from urllib.parse import quote

ARROW = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>'
PHONE = f'<a class="btn btn--ink" href="tel:+79630611111">Позвонить консультанту {ARROW}</a>'


def email_link(subject, label='Написать консультанту', body=''):
    href = 'mailto:anna.umir@mail.ru?subject=' + quote(subject)
    if body:
        href += '&amp;body=' + quote(body)
    return f'<a class="btn btn--line" href="{href}">{label} {ARROW}</a>'


def actions(*links):
    return '<div class="info-actions">' + ''.join(links) + '</div>'


def detail(title, body, opened=False):
    return '<details class="info-details"' + (' open' if opened else '') + '><summary>' + title + '</summary><div>' + body + '</div></details>'


PAGES = [
    ('promotions', 'Акции и особые предложения',
     'Приятные поводы выбрать украшение: специальные цены, забота о любимых вещах и подарки с историей.', f'''
<section class="info-section"><div class="offer-feature"><div><p class="kicker">Ваш особенный выбор</p><h2 class="d2">Больше поводов порадовать себя</h2><p>Посмотрите украшения со скидками. На каждой карточке указаны прежняя цена, размер скидки и итоговая стоимость.</p><a class="btn btn--ink" href="catalog.html">Выбрать украшение {ARROW}</a></div><img src="assets/editorial/jewelry-on-model.webp" width="1200" height="1600" alt="Украшения в образе из съёмки Ювелирного мира"></div></section>
<section class="info-section"><h2 class="d2">Программы «Ювелирного мира»</h2><div class="offer-grid">
<a class="offer-card" href="celebration.html"><span class="kicker">Для маленькой именинницы</span><h3>Маленькая дата — большой праздник</h3><p>Выбор украшения с шарами, мини-букетом, памятным сертификатом и праздничной упаковкой.</p><span class="offer-card__link">Как устроить праздник {ARROW}</span></a>
<a class="offer-card" href="jewelry-spa.html"><span class="kicker">Забота об украшениях</span><h3>СПА для любимых вещей</h3><p>Профессиональная чистка, проверка закрепки камней и лёгкая полировка.</p><span class="offer-card__link">Что входит в программу {ARROW}</span></a>
<a class="offer-card" href="trade-in.html"><span class="kicker">Золотой обмен</span><h3>Новая история вашего золота</h3><p>Зачтите стоимость старого золота в оплату нового украшения — до 70% стоимости покупки.</p><span class="offer-card__link">Условия обмена {ARROW}</span></a>
<a class="offer-card" href="certificates.html"><span class="kicker">Подарить выбор</span><h3>Точно по душе</h3><p>Подарочная карта с любым номиналом от 5 000 ₽. Без ограничения срока использования.</p><span class="offer-card__link">Выбрать сертификат {ARROW}</span></a>
</div></section>
<section class="info-section"><h2 class="d2">Украшения по особой цене</h2><div class="plate plate--4 info-products" data-product-grid="ring-08,earrings-04,necklace-05,bracelet-09"></div><p class="info-small">Итоговая стоимость зависит от выбранного изделия и размера. Совместимость предложений уточните у консультанта.</p></section>'''),

    ('certificates', 'Подарочные сертификаты',
     'Подарите удовольствие выбирать. Любой номинал от 5 000 ₽, любимые украшения и примерка в удобном салоне.', f'''
<section class="info-section certificate-layout"><div class="certificate-gallery"><img id="certificate-photo" src="assets/editorial/gift-card-01.jpg" alt="Подарочный сертификат Ювелирного мира в фирменной упаковке" width="1600" height="1600"><div class="certificate-thumbs" aria-label="Фото подарочного сертификата">
<button type="button" data-certificate-photo="1" aria-pressed="true" aria-label="Фото сертификата 1"><img src="assets/editorial/gift-card-01.jpg" width="1600" height="1600" alt=""></button>
<button type="button" data-certificate-photo="2" aria-pressed="false" aria-label="Фото сертификата 2"><img src="assets/editorial/gift-card-02.jpg" width="1600" height="1600" alt="" loading="lazy"></button>
<button type="button" data-certificate-photo="3" aria-pressed="false" aria-label="Фото сертификата 3"><img src="assets/editorial/gift-card-03.jpg" width="1600" height="1600" alt="" loading="lazy"></button></div></div>
<form id="certificate-form" class="certificate-choice"><fieldset><legend>Выберите номинал</legend><div class="amount-options">
{''.join(f'<label><input type="radio" name="certificate-amount" value="{v}"'+(' checked' if v == 10000 else '')+f'><span>{v:,} ₽</span></label>' for v in [5000,10000,15000,20000,25000,50000,100000]).replace(',', ' ')}
<label><input type="radio" name="certificate-amount" value="custom"><span>Другая сумма</span></label></div></fieldset>
<div id="certificate-custom-wrap" hidden><label class="field-label" for="certificate-custom">Ваш номинал, ₽</label><input class="customer-input num" id="certificate-custom" type="number" inputmode="numeric" min="5000" step="1" name="custom-amount" placeholder="Например, 12 000" aria-describedby="certificate-error"><p id="certificate-error" class="field-error" role="status"></p></div>
<div class="certificate-total"><span>Номинал сертификата</span><output id="certificate-total" class="num" aria-live="polite">10 000 ₽</output></div><p>Согласуйте с консультантом оплату, получение и детали подарка.</p><button class="btn btn--ink" type="submit">Выбрать сертификат {ARROW}</button>
<div id="certificate-contact" class="certificate-contact" hidden><p id="certificate-summary" role="status"></p><div class="info-actions"><a id="certificate-email" class="btn btn--line" href="mailto:anna.umir@mail.ru">Написать консультанту {ARROW}</a><a class="text-button" href="tel:+79630611111">Позвонить {ARROW}</a></div></div></form></section>
<section class="info-section"><div class="info-grid"><article class="info-card"><span class="info-card__number">01</span><h2>Без срока действия</h2><p>Картой можно воспользоваться тогда, когда найдётся ваше украшение.</p></article><article class="info-card"><span class="info-card__number">02</span><h2>Для любого ассортимента</h2><p>Принимается во всех салонах сети. При выборе онлайн сообщите консультанту номер карты до оплаты.</p></article><article class="info-card"><span class="info-card__number">03</span><h2>Остаток сохраняется</h2><p>Сумму можно использовать за несколько покупок. Неизрасходованный остаток останется на карте.</p></article></div></section>
<section class="info-section"><h2 class="d2">Получить в подарок — просто</h2><p>В Тюмени доставка сертификатов любого номинала бесплатна. Адрес, время и оформление согласуем с вами.</p>{actions('<a class="btn btn--line" href="salons.html">Выбрать салон '+ARROW+'</a>','<a class="text-button" href="payment.html">Способы оплаты '+ARROW+'</a>')}</section>'''),

    ('trade-in', 'Золотой обмен',
     'У старого золота может начаться новая история. Используйте его стоимость при выборе украшения в любом салоне сети.', f'''
<section class="info-section"><div class="trade-banner"><span class="trade-banner__number num">70%</span><div><h2 class="d2">стоимости нового украшения</h2><p>можно оплатить оценённым золотом. Оставшуюся часть — от 30% — доплатить.</p></div></div></section>
<section class="info-section"><h2 class="d2">Три шага к новому украшению</h2><ol class="info-steps"><li><strong>Принесите золото и паспорт.</strong><br>Принимаем старые, сломанные и ненужные золотые изделия от 375 до 850 пробы.</li><li><strong>Узнайте оценку.</strong><br>Мастер определит пробу и вес металла. Вставки извлекаются и возвращаются вам.</li><li><strong>Выберите новое.</strong><br>Сумма оценки идёт в оплату украшения, в том числе серебряного.</li></ol></section>
<section class="info-section"><h2 class="d2">Ставки обмена</h2><p>За грамм драгоценного металла без вставок. Ставки проверены 3 ноября 2026 года; действующую оценку подтвердит мастер.</p><div class="table-scroll"><table class="customer-table"><caption class="sr-only">Стоимость грамма золота при обмене</caption><thead><tr><th scope="col">Проба золота</th><th scope="col">Ставка за 1 г</th></tr></thead><tbody><tr><th scope="row">583 / 585 / 750 / 850</th><td class="num">10 000 ₽</td></tr><tr><th scope="row">500</th><td class="num">8 900 ₽</td></tr><tr><th scope="row">375</th><td class="num">6 500 ₽</td></tr></tbody></table></div></section>
<section class="info-section trade-calculator" aria-labelledby="trade-title"><div><h2 class="d2" id="trade-title">Рассчитайте заранее</h2><p>Ориентировочный расчёт. Итог зависит от пробы и чистого веса, которые определит мастер.</p></div><form id="trade-form"><div class="customer-fields"><div><label class="field-label" for="trade-purity">Проба золота</label><select class="customer-input" id="trade-purity" name="purity"><option value="10000">585</option><option value="10000">583</option><option value="10000">750</option><option value="10000">850</option><option value="8900">500</option><option value="6500">375</option></select></div><div><label class="field-label" for="trade-weight">Вес без вставок, г</label><input class="customer-input num" type="text" inputmode="decimal" id="trade-weight" name="weight" value="3" aria-describedby="trade-error"></div><div><label class="field-label" for="trade-price">Цена нового украшения, ₽</label><input class="customer-input num" type="text" inputmode="decimal" id="trade-price" name="price" value="50000" aria-describedby="trade-error"></div></div><p id="trade-error" class="field-error" role="status"></p><div class="trade-results" id="trade-results" aria-live="polite"><div><span>Оценка золота</span><output id="trade-value" class="num">30 000 ₽</output></div><div><span>В оплату покупки</span><output id="trade-credit" class="num">30 000 ₽</output></div><div><span>Останется доплатить</span><output id="trade-pay" class="num">20 000 ₽</output></div></div><p class="info-small">В оплату можно зачесть до 70% цены покупки. Если оценка выше этой суммы, условия использования золота обсудите с консультантом.</p></form></section>
<section class="info-section"><h2 class="d2">Условия программы</h2><p>Основные скидки учитываются по условиям Trade-in. Дополнительные скидки не суммируются. Изделия раздела «Ликвидация» в программе не участвуют.</p><p>Денежная скупка металла сейчас приостановлена. Доступен обмен золота на новые украшения.</p>{actions(PHONE,'<a class="btn btn--line" href="salons.html">Выбрать салон '+ARROW+'</a>')}</section>'''),

    ('celebration', 'Маленькая дата — большой праздник',
     'Превратим выбор украшения для девочки в личный праздник — с вниманием к её любимым цветам, героям и мечтам.', f'''
<section class="info-section"><div class="celebration-intro"><p class="kicker">Первое сокровище</p><h2 class="d2">Маленький повод.<br>Большие впечатления.</h2><p>Украшение станет памятью о важном дне. А мы поможем сделать сам выбор подарка особенным.</p></div></section>
<section class="info-section"><h2 class="d2">Что ждёт именинницу</h2><ul class="customer-list"><li>Праздничные шары и мини-букет.</li><li>Именной сертификат «Моё первое сокровище».</li><li>Фото- и видеосъёмка от контент-менеджера бренда — с согласия родителей.</li><li>Праздничная упаковка из детской серии.</li></ul></section>
<section class="info-section"><h2 class="d2">Как договориться о празднике</h2><ol class="info-steps"><li>Свяжитесь с консультантом и выберите дату и салон.</li><li>Расскажите о любимых цветах и персонажах именинницы.</li><li>Внесите депозит 3 000 ₽. При покупке от 10 000 ₽ он засчитывается в сумму чека.</li></ol><p class="info-small">Для отмены с возвратом депозита предупредите не позднее чем за сутки до согласованного визита. Детали программы подтвердит консультант при записи.</p>{actions(PHONE,email_link('Праздник «Маленькая дата — большой праздник»','Обсудить праздник','Здравствуйте! Хочу договориться о программе «Маленькая дата — большой праздник». Удобная дата: '))}</section>'''),

    ('jewelry-spa', 'СПА для украшений',
     'Профессиональная забота о любимых украшениях: вернём блеск и проверим детали, от которых зависит сохранность камней.', f'''
<section class="info-section"><div class="info-grid"><article class="info-card"><span class="info-card__number">01</span><h2>Ультразвуковая чистка</h2><p>Удалим загрязнения в труднодоступных местах — внутри плетений и под камнями.</p></article><article class="info-card"><span class="info-card__number">02</span><h2>Проверка закрепки</h2><p>Осмотрим детали, удерживающие камни, и оценим их надёжность.</p></article><article class="info-card"><span class="info-card__number">03</span><h2>Лёгкая полировка</h2><p>Уберём небольшие следы носки и освежим блеск металла.</p></article></div></section>
<img class="info-workshop-photo" src="assets/editorial/salon-consultation.webp" width="1200" height="1600" alt="Консультация в салоне Ювелирного мира" loading="lazy">
<section class="info-section"><h2 class="d2">Сначала — осмотр мастера</h2><p>Подходящий способ ухода зависит от металла, вставок и состояния изделия. Возможность работ, стоимость и время согласуем после осмотра.</p>{actions(PHONE,'<a class="btn btn--line" href="workshop.html">Услуги мастерской '+ARROW+'</a>')}</section>'''),

    ('warranty', 'Гарантия и возврат',
     'Если возник вопрос о качестве или украшение не подошло, поможем разобраться в порядке обращения.', f'''
<section class="info-section"><h2 class="d2">Гарантия на изделие</h2><p>Гарантия продавца на производственные недостатки — 6 месяцев. При подтверждённом гарантийном случае ремонт выполняется бесплатно. Условия изготовителя указаны в документах к изделию.</p><p>Естественный износ, царапины, изменение покрытия и повреждения при эксплуатации сами по себе не означают производственный дефект. Причину недостатка устанавливают при проверке качества.</p><p>Гарантия продавца не ограничивает права покупателя, предусмотренные законодательством.</p></section>
<section class="info-section" id="returns"><h2 class="d2">Возврат и обмен</h2>
{detail('Покупка в салоне','<p>Ювелирные изделия из драгоценных металлов и камней надлежащего качества, купленные в салоне, по общему правилу не подлежат обмену по причине неподходящего размера, формы или цвета. Перед покупкой примерьте изделие и проверьте характеристики.</p>')}
{detail('Дистанционная покупка','<p>От дистанционной покупки можно отказаться до передачи изделия, а после получения — в течение 7 дней. Сохраните товарный вид, потребительские свойства, бирки и упаковку. Подготовьте подтверждение покупки; отсутствие чека само по себе не лишает права подтвердить покупку другими доказательствами.</p><p>Для изделий с индивидуально определёнными свойствами, которые могут использоваться только конкретным покупателем, действует исключение. При непредоставлении письменной информации о порядке и сроках возврата при доставке срок отказа составляет 3 месяца.</p>')}
{detail('Если обнаружен недостаток','<p>Свяжитесь с продавцом и опишите проблему. Подготовьте украшение и документы о покупке. Согласуем передачу изделия для проверки качества и рассмотрим ваше требование в установленном законом порядке.</p>')}
</section><section class="info-section"><h2 class="d2">Как обратиться</h2><ol class="info-steps"><li>Сообщите дату покупки, артикул и суть вопроса.</li><li>Согласуйте с консультантом место и способ передачи украшения.</li><li>Передайте изделие и заявление. Сохраните документ о приёме.</li></ol>{actions(PHONE,email_link('Вопрос о гарантии или возврате','Написать о покупке'))}<p class="info-small">Продавец и контакты для обращения — в <a href="legal.html">реквизитах</a>.</p></section>'''),

    ('faq', 'Вопросы и ответы',
     'Собрали главное о размерах, примерке, получении украшений и сервисе.', f'''
<section class="info-section faq-list">
{detail('Как узнать свой размер кольца?','<p>В карточке кольца откройте «Как определить размер». Самый точный способ — примерка в салоне: ширина и посадка кольца влияют на ощущение размера.</p>', True)}
{detail('Почему некоторые размеры перечёркнуты?','<p>Так обозначены размеры, которых сейчас нет в наличии. Выберите доступный размер, чтобы увидеть его цену и наличие по салонам, или уточните возможность заказа у консультанта.</p>')}
{detail('Можно ли примерить украшение?','<p>Да. Выберите изделие, размер и удобный салон. Перед визитом позвоните консультанту: он подтвердит наличие и поможет договориться о примерке.</p><p><a href="salons.html">Адреса и часы работы салонов</a></p>')}
{detail('Есть ли доставка в другой город?','<p>Да, через СДЭК в регионы, где работает служба. Доставка от 15 000 ₽ бесплатна; при меньшей сумме стоимость согласует менеджер.</p><p><a href="delivery.html">Все условия доставки</a></p>')}
{detail('Можно ли оплатить частями?','<p>В сети доступны «Долями», карта «Халва» и рассрочка от Сбера. Возможность оформления и условия выбранного сервиса подтвердит консультант.</p><p><a href="payment.html">Способы оплаты и рассрочка</a></p>')}
{detail('Как использовать подарочный сертификат?','<p>Карта принимается во всех салонах сети и не ограничена по сроку использования. Для покупки, выбранной онлайн, сообщите номер карты консультанту до оплаты. Неиспользованный остаток сохраняется.</p><p><a href="certificates.html">Выбрать сертификат</a></p>')}
{detail('Можно ли обменять старое золото на новое?','<p>Да. Принесите золотое изделие и паспорт в салон. Мастер определит пробу и чистый вес. Оценённым золотом можно оплатить до 70% стоимости нового украшения.</p><p><a href="trade-in.html">Условия золотого обмена</a></p>')}
{detail('Где отремонтировать или почистить украшение?','<p>Мастерские работают на Ленина, 83, Республики, 48 и Республики, 181. Работы, стоимость и срок согласуйте с мастером.</p><p><a href="workshop.html">Мастерская</a> · <a href="jewelry-spa.html">СПА для украшений</a></p>')}
{detail('Что делать, если украшение не подошло или возник вопрос о качестве?','<p>Свяжитесь с консультантом. Порядок обращения зависит от способа покупки и причины возврата. Подробности собраны на странице <a href="warranty.html">«Гарантия и возврат»</a>.</p>')}
</section><section class="info-section"><h2 class="d2">Остался вопрос?</h2>{actions(PHONE,email_link('Вопрос о покупке в Ювелирном мире'))}</section>'''),

    ('about', 'О компании',
     '«Ювелирный мир» — семейная сеть салонов в Тюмени. С 2003 года помогаем находить украшения для важных событий и каждого дня.', f'''
<section class="info-section"><div class="about-intro"><img src="assets/editorial/entrance-lenina-83.webp" alt="Вход в салон Ювелирного мира на Ленина, 83" width="1200" height="1600"><div><p class="kicker">Тюмень · с 2003 года</p><h2 class="d2">Личная история.<br>В каждом украшении.</h2><p>Наш первый салон открылся на Республики, 181 — на месте одной из старейших ювелирных мастерских города. Сегодня в сети четыре салона, включая специализированную студию обручальных колец на Ленина, 81, открытую в августе 2022 года.</p><p>Выбираем украшения российских производителей: от повседневной классики до выразительных современных коллекций. Помогаем разобраться в металлах и камнях, сравнить посадку и найти вещь, которую хочется носить.</p></div></div></section>
<section class="info-section"><h2 class="d2">Рядом на каждом этапе</h2><div class="info-grid"><article class="info-card"><h3>Выбирать спокойно</h3><p>Консультант расскажет об изделии и поможет сравнить варианты без спешки.</p></article><article class="info-card"><h3>Находить новое</h3><p>Следим за коллекциями, сохраняя в ассортименте и любимую классику.</p></article><article class="info-card"><h3>Заботиться о любимом</h3><p>Мастерские помогают ремонтировать украшения и поддерживать их в хорошем состоянии.</p></article></div>{actions('<a class="btn btn--ink" href="salons.html">Наши салоны '+ARROW+'</a>','<a class="btn btn--line" href="reviews.html">Отзывы покупателей '+ARROW+'</a>')}</section><section class="info-section"><p><a href="legal.html">Реквизиты и контакты продавца</a> · <a href="workshop.html">Ювелирная мастерская</a></p></section>'''),

    ('legal', 'Реквизиты и контакты',
     'Информация о продавце и способы связи по вопросам покупки, обслуживания и обращений.', f'''
<section class="info-section"><h2 class="d2">Продавец</h2><dl class="info-price-list legal-list"><div><dt>Наименование</dt><dd>Индивидуальный предприниматель Узерина А. А.</dd></div><div><dt>ИНН</dt><dd class="num">592061589388</dd></div><div><dt>ОГРНИП</dt><dd class="num">322723200075446</dd></div><div><dt>Адрес для корреспонденции</dt><dd>г. Тюмень, ул. Пржевальского, 35/4</dd></div><div><dt>Телефон</dt><dd><a href="tel:+79630611111">+7 963 061 11 11</a></dd></div><div><dt>Электронная почта</dt><dd><a href="mailto:anna.umir@mail.ru">anna.umir@mail.ru</a></dd></div></dl></section>
<section class="info-section"><h2 class="d2">Четыре салона в Тюмени</h2><p>Ленина, 81 · Ленина, 83 · Республики, 48 · Республики, 181.</p><p>Пн–Сб: 10:00–20:00. Вс: 10:00–19:00.</p>{actions('<a class="btn btn--ink" href="salons.html">Адреса и маршруты '+ARROW+'</a>',email_link('Обращение в Ювелирный мир','Написать продавцу'))}</section><section class="info-section"><h2 class="d2">Информация для покупателей</h2><div class="customer-link-list"><a href="terms.html">Условия заказа {ARROW}</a><a href="warranty.html">Гарантия и возврат {ARROW}</a><a href="privacy.html">Обработка персональных данных {ARROW}</a></div></section><section class="info-section" id="typography"><p class="font-credit">Шрифты Cormorant Garamond и Manrope распространяются по лицензии SIL Open Font License. <a href="assets/fonts/proposals/cormorantgaramond-OFL.txt">Лицензия Cormorant Garamond</a> · <a href="assets/fonts/proposals/manrope-OFL.txt">Лицензия Manrope</a>.</p></section>'''),

    ('privacy', 'Обработка персональных данных',
     'Какие сведения используются при обращении в «Ювелирный мир» и как связаться с оператором по вопросам персональных данных.', f'''
<section class="info-section"><h2 class="d2">Оператор</h2><p>ИП Узерина А. А., ИНН 592061589388, ОГРНИП 322723200075446. Контакт по вопросам обработки данных: <a href="mailto:anna.umir@mail.ru">anna.umir@mail.ru</a>. Адреса для обращений указаны в <a href="legal.html">реквизитах</a>.</p></section>
<section class="info-section"><h2 class="d2">Для чего используются данные</h2><p>Имя, телефон, электронная почта, адрес получения и сведения о покупке используются для ответа на обращение, согласования, оформления и доставки заказа. Сообщайте сведения, необходимые для вашего вопроса.</p><p>Данные могут обрабатываться автоматически и сотрудниками: собираться, храниться, уточняться, использоваться и удаляться. Передача курьерским и платёжным службам допускается в объёме, необходимом для выполнения заказа.</p></section>
<section class="info-section"><h2 class="d2">Обращения и согласие</h2><p>Когда основанием обработки является согласие, оно запрашивается отдельно. Обращение по поводу заказа не означает согласия на рекламу.</p><p>Для уточнения сведений, отзыва согласия или вопроса об удалении данных напишите на <a href="mailto:anna.umir@mail.ru">anna.umir@mail.ru</a>. Обращение рассматривается с учётом оснований и сроков хранения, установленных законодательством.</p></section>
<section class="info-section"><h2 class="d2">Личный кабинет и уведомления</h2><p>Для входа используется электронная почта и пароль. Пароль хранится в виде защищённого хеша. Для подтверждения почты и восстановления доступа используется одноразовый код. В аккаунте сохраняются избранные украшения, виш-листы, подписки на изменение цены и данные профиля, которые вы указали. Письма с кодом и изменениями цены относятся к работе кабинета; подписка на рекламу при этом не оформляется.</p><p>Виш-лист закрыт, пока вы не включите доступ по ссылке. По такой ссылке видны название, описание и выбранные украшения; контакты из профиля не показываются. Доступ можно закрыть в кабинете. По вашему действию виш-лист отправляется отдельным письмом на указанный вами адрес. Отменить уже доставленное письмо нельзя.</p><p>Уведомления о цене можно отключить в кабинете или по ссылке в письме. По вопросам удаления аккаунта и его данных обратитесь к оператору.</p></section><section class="info-section"><h2 class="d2">Данные в браузере</h2><p>До входа избранное сохраняется на текущем устройстве. После входа оно переносится в аккаунт. Корзина и выбранный салон остаются в памяти браузера. Для сохранения входа используется служебный cookie со сроком действия до 30 дней. Выход из аккаунта завершает текущую сессию.</p></section>'''),

    ('terms', 'Условия заказа',
     'Как выбрать украшение, согласовать покупку и получить заказ в «Ювелирном мире».', f'''
<section class="info-section"><h2 class="d2">Выбор и подтверждение</h2><p>Выберите украшение и размер, проверьте характеристики и цену. Для согласования покупки свяжитесь с консультантом по телефону или электронной почте. Добавление товара в корзину сохраняет ваш выбор и само по себе не резервирует изделие.</p><p>Консультант проверит наличие конкретного размера, подтвердит стоимость, способ получения и оплаты. Окончательные условия согласуются до покупки.</p></section>
<section class="info-section"><h2 class="d2">Получение и оплата</h2><p>Доступны самовывоз из салона, курьер и отправка через СДЭК. Условия зависят от адреса и выбранного способа. Срок резерва в салоне — до 3 рабочих дней после подтверждения.</p><p>Способы оплаты и возможность покупки частями указаны на странице «Оплата и рассрочка». Для сертификатов и специальных программ условия согласуются отдельно.</p>{actions('<a class="btn btn--line" href="delivery.html">Доставка и самовывоз '+ARROW+'</a>','<a class="btn btn--line" href="payment.html">Способы оплаты '+ARROW+'</a>')}</section>
<section class="info-section"><h2 class="d2">Документы и обращения</h2><p>При получении проверьте украшение, размер, комплектацию и документы. Сохраните подтверждение покупки, бирку и упаковку.</p><p>Порядок обращения по качеству и возврату описан на странице <a href="warranty.html">«Гарантия и возврат»</a>. Сведения о продавце — в <a href="legal.html">реквизитах</a>. Порядок работы с данными — на странице <a href="privacy.html">«Обработка персональных данных»</a>.</p>{actions(PHONE)}</section>'''),
]

GROUPS = {
    'shopping': [('delivery','Доставка и самовывоз'),('payment','Оплата и рассрочка'),('certificates','Подарочные сертификаты'),('warranty','Гарантия и возврат'),('faq','Вопросы и ответы'),('terms','Условия заказа')],
    'services': [('workshop','Ювелирная мастерская'),('trade-in','Золотой обмен'),('jewelry-spa','СПА для украшений')],
    'company': [('about','О компании'),('salons','Наши салоны'),('reviews','Отзывы покупателей'),('legal','Реквизиты и контакты'),('privacy','Персональные данные')],
    'promotions': [('promotions','Акции и предложения'),('celebration','Маленькая дата — большой праздник'),('jewelry-spa','СПА для украшений'),('trade-in','Золотой обмен')],
}


def page_nav(key):
    group = next((g for g in ['shopping','services','company','promotions'] if key in dict(GROUPS[g])), 'shopping')
    if key in ['promotions','celebration']:
        group = 'promotions'
    return GROUPS[group]


SOURCES = {
    'promotions.html': ['https://uvelirniymir72.ru/sale/'],
    'certificates.html': ['https://uvelirniymir72.ru/catalog/podarochnye_sertifikaty/465939/'],
    'trade-in.html': ['https://uvelirniymir72.ru/services/yuvelirnyy-obmen/','https://uvelirniymir72.ru/services/skupka-dragotsennykh-metallov/'],
    'celebration.html': ['https://uvelirniymir72.ru/sale/malenkaya_data_bolshoy_prazdnik/'],
    'jewelry-spa.html': ['https://uvelirniymir72.ru/sale/spa_dlya_ukrasheniy/'],
    'about.html': ['https://uvelirniymir72.ru/company/'],
    'warranty.html': ['https://uvelirniymir72.ru/help/warranty/','https://41.rospotrebnadzor.ru/content/na-chto-obratit-vnimanie-pri-vybore-yuvelirnyh-izdeliy','https://04.rospotrebnadzor.ru/index.php/consumer-information/faq/19012-18122023.html'],
    'faq.html': ['https://uvelirniymir72.ru/help/','https://uvelirniymir72.ru/help/delivery/','https://uvelirniymir72.ru/help/payment/'],
    'legal.html': ['https://uvelirniymir72.ru/contacts/'],
    'privacy.html': ['https://uvelirniymir72.ru/include/licenses_detail.php'],
    'terms.html': ['https://uvelirniymir72.ru/help/','https://uvelirniymir72.ru/help/delivery/'],
}
