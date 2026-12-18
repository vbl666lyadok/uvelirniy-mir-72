"""Admin section handlers. Each h_<path> receives (db, admin, data, upload); db is the content database.

Read-only handlers are marked with @read and answer GET; the rest answer POST
with CSRF already checked by Backoffice.dispatch.
"""
import csv, io, json, re, time
from datetime import date, datetime, timedelta
from html import escape
from . import passwords
from .service import Error, token, field, email as check_email, STATUS, LEADS, DELIVERY, PAYMENT
from .content import TZ, today
from .sanitize import clean_html, text_of, safe_url
from .rules import matches as rule_matches, quote as price_quote, assay_of

ORDER_STATUSES = ['new', 'confirmed', 'paid', 'ready', 'courier', 'done', 'cancelled']
LEAD_STATUSES = {'new': 'Новая', 'work': 'В работе', 'done': 'Закрыта'}
LABELS = {'hit': 'Хит', 'new': 'Новинка', 'sale': 'Акция', 'exclusive': 'Эксклюзив'}
ARTICLE_TYPES = {'news': 'Новость', 'blog': 'Статья', 'promo': 'Акция'}
SCOPE_KEYS = ('c', 'm', 's', 'a', 'w', 'art', 'id')
PAGE_SIZE = 50
TRANSLIT = dict(zip('абвгдеёжзийклмнопрстуфхцчшщъыьэюя', ['a', 'b', 'v', 'g', 'd', 'e', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't', 'u', 'f', 'kh', 'ts', 'ch', 'sh', 'sch', '', 'y', '', 'e', 'yu', 'ya']))
BITRIX_RULES = [  # Правила «Маркетинга» Битрикса на 06.12.2026: переносятся выключенными, охват нужно проверить.
    ('Исключение: ХИТ-ЦЕНА 20990 и La Vivion (±1 ₽ в Битриксе)', 0, 200, {}, 'В Битриксе: разделы «ХИТ-ЦЕНА 20990», «Пусеты/Кольца/Колье и подвески La Vivion» и около 58 товаров. Добавьте артикулы.'),
    ('Неликвиды −40%', 40, 9, {}, 'В Битриксе: 139 товаров. Добавьте артикулы.'),
    ('Неликвиды 60% · Распродажа\'26', 60, 8, {}, 'В Битриксе: раздел «Распродажа\'26» и 145 товаров. Добавьте артикулы.'),
    ('Ликвидация 40%', 40, 8, {}, 'В Битриксе: 173 товара. Добавьте артикулы.'),
    ('Детская коллекция 20%', 20, 8, {}, 'В Битриксе: раздел «Серьги детские из золота» и 2 товара.'),
    ('Бриллианты 10%', 10, 7, {'s': ['Бриллиант', 'Бриллианты']}, 'В Битриксе: разделы «… с драгоценными камнями», «Кольца помолвочные с бриллиантами» и 4 товара. Охват по вставке — приблизительный.'),
    ('Ликвидация 20%', 20, 7, {}, 'В Битриксе: 1 товар.'),
    ('Хиты основной коллекции 30%', 30, 6, {}, 'В Битриксе: 53 товара. Добавьте артикулы.'),
    ('Обручальные 5%', 5, 5, {'c': ['Обручальные']}, 'В Битриксе: свадебные разделы, платина и 11 товаров.'),
    ('Серебро 20%', 20, 3, {'m': ['Серебро']}, 'В Битриксе: 15 серебряных разделов и 41 товар.'),
    ('ПДК 20% (цветные камни, браслеты с жемчугом)', 20, 2, {}, 'В Битриксе: разделы с цветными камнями и браслеты с жемчугом.'),
    ('Жемчуг 20%', 20, 2, {'s': ['Жемчуг']}, 'В Битриксе: 3 раздела и 16 товаров.'),
    ('Инвестиционное золото 50%', 50, 2, {}, 'В Битриксе: 2 раздела инвестиционных цепей и браслетов.'),
    ('Цепи из золота 40%', 40, 1, {'c': ['Цепи'], 'm': ['Красное золото', 'Белое золото', 'Жёлтое золото', 'Розовое золото', 'Комбинированное золото', 'Золото 585 пробы', 'Золото 750 пробы']}, 'В Битриксе: «Цепочечные изделия из золота», «Цепи из золота».'),
    ('Столовое серебро 20%', 20, 1, {'c': ['Столовое серебро']}, ''),
    ('Массовка 20%', 20, 1, {'c': ['Браслеты', 'Серьги', 'Броши', 'Подвесы', 'Кресты и образки', 'Кольца', 'Колье'], 'm': ['Красное золото', 'Белое золото', 'Жёлтое золото', 'Розовое золото', 'Комбинированное золото', 'Золото 585 пробы', 'Золото 750 пробы']}, 'В Битриксе: 9 разделов изделий из золота.'),
]


def read(handler):
    handler.read = True
    return handler


def text(data, key, limit, required=False, multiline=False):
    value = data.get(key, '')
    if value is None:
        value = ''
    if not isinstance(value, str) or len(value) > limit:
        raise Error('Слишком длинное значение: ' + key + ' (до ' + str(limit) + ' символов).')
    value = value.strip()
    if any(ord(c) < 32 and not (multiline and c in '\n\t') for c in value):
        raise Error('Уберите переносы строк из поля: ' + key)
    if required and not value:
        raise Error('Заполните обязательные поля.')
    return value


def number(data, key, low, high, default=None, allow_none=False):
    value = data.get(key, default)
    if value in (None, '') and allow_none:
        return None
    if isinstance(value, str) and re.fullmatch(r'-?\d+(?:[.,]\d+)?', value.strip()):
        value = float(value.replace(',', '.'))
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not low <= value <= high:
        raise Error('Проверьте число в поле: ' + key + ' (от ' + str(low) + ' до ' + str(high) + ').')
    return value


def day(value, key='дата'):
    if not value:
        return ''
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise Error('Проверьте дату: ' + key)


def local_ts(value, end=False):
    d = date.fromisoformat(value)
    stamp = datetime(d.year, d.month, d.day, tzinfo=TZ)
    return (stamp + timedelta(days=1)).timestamp() if end else stamp.timestamp()


def csv_text(header, rows):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';')
    writer.writerow(header)
    writer.writerows(rows)
    return '﻿' + out.getvalue()


def when(ts):
    return datetime.fromtimestamp(ts, TZ).strftime('%d.%m.%Y %H:%M') if ts else ''


def slugify(value):
    value = ''.join(TRANSLIT.get(c, c) for c in value.lower())
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', value)).strip('-')[:70]


class Handlers:
    # ---------- Рабочий стол ----------
    @read
    def h_dashboard(self, db, admin, data, upload):
        now = datetime.now(TZ); start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp(); week = start - 6 * 86400
        perms = self.me(admin)['perms']; result = dict(perms=perms)
        if 'orders' in perms:
            with self.service.db() as adb:
                one = lambda sql, *args: adb.execute(sql, args).fetchone()[0]
                result.update(
                    newOrders=one("SELECT count(*) FROM shop_orders WHERE status='new' AND kind='cart'"),
                    newClicks=one("SELECT count(*) FROM shop_orders WHERE status='new' AND kind='one-click'"),
                    awaitingPayment=one("SELECT count(*) FROM shop_orders WHERE payment='online' AND payment_status='pending' AND status IN ('new','confirmed')"),
                    newLeads=one("SELECT count(*) FROM leads WHERE status='new'"),
                    today=dict(count=one("SELECT count(*) FROM shop_orders WHERE status<>'cancelled' AND created>=?", start), sum=one("SELECT coalesce(sum(amount),0) FROM shop_orders WHERE status<>'cancelled' AND created>=?", start)),
                    week=dict(count=one("SELECT count(*) FROM shop_orders WHERE status<>'cancelled' AND created>=?", week), sum=one("SELECT coalesce(sum(amount),0) FROM shop_orders WHERE status<>'cancelled' AND created>=?", week)),
                    latest=[dict(number=r['number'], created=r['created'], name=r['name'], amount=r['amount'], status=r['status'], kind=r['kind']) for r in adb.execute('SELECT * FROM shop_orders ORDER BY created DESC LIMIT 6')],
                    mailFailed=one("SELECT count(*) FROM mail WHERE status='failed'"), mailPending=one("SELECT count(*) FROM mail WHERE status IN ('pending','sending')"))
        catalog = self.service.catalog; catalog.refresh()
        products = catalog.all_products(); stat = catalog.path.stat()
        result.update(catalog=dict(snapshot=catalog.meta.get('date', ''), published=stat.st_mtime, cards=sum(1 for p in products if not p.get('hidden')), inStock=sum(1 for p in products if any(p.get('st') or []) and not p.get('hidden')), hidden=sum(1 for p in products if p.get('hidden'))),
                      discounts=len(self.live_rules(db)), articles=db.execute("SELECT count(*) FROM articles WHERE status='published'").fetchone()[0],
                      defaultPassword=bool(admin['is_default']))
        return result

    # ---------- Заказы ----------
    def order_filters(self, data):
        where, args = [], []
        for key in ['status', 'kind', 'payment', 'delivery']:
            value = data.get(key)
            if value:
                where.append(key + '=?'); args.append(value)
        if data.get('from'):
            where.append('created>=?'); args.append(local_ts(day(data['from'], 'с')))
        if data.get('to'):
            where.append('created<?'); args.append(local_ts(day(data['to'], 'по'), end=True))
        q = (data.get('q') or '').strip()[:100]
        if q:
            digits = re.sub(r'\D', '', q)
            cond = ['number LIKE ?', 'lower(name) LIKE ?', 'lower(email) LIKE ?', 'items LIKE ?']; args += ['%' + q.upper() + '%', '%' + q.lower() + '%', '%' + q.lower() + '%', '%' + q + '%']
            if len(digits) >= 4:
                cond.append('phone LIKE ?'); args.append('%' + digits + '%')
            where.append('(' + ' OR '.join(cond) + ')')
        if data.get('payStatus') == 'pending':
            where.append("payment='online' AND payment_status='pending'")
        return (' WHERE ' + ' AND '.join(where)) if where else '', args

    def order_row(self, r):
        items = json.loads(r['items'])
        return dict(number=r['number'], created=r['created'], kind=r['kind'], status=r['status'], name=r['name'], phone=r['phone'], amount=r['amount'], payment=r['payment'],
                    paymentStatus=r['payment_status'], delivery=r['delivery'], place=r['salon'] or r['address'], items=sum(i['qty'] for i in items), manager=r['manager'],
                    firstItem=items[0]['name'] if items else '')

    @read
    def h_orders_list(self, db, admin, data, upload):
        sql, args = self.order_filters(data); page = max(1, int(data.get('page') or 1))
        with self.service.db() as adb:
            total = adb.execute('SELECT count(*) FROM shop_orders' + sql, args).fetchone()[0]
            rows = [self.order_row(r) for r in adb.execute('SELECT * FROM shop_orders' + sql + ' ORDER BY created DESC LIMIT ? OFFSET ?', args + [PAGE_SIZE, (page - 1) * PAGE_SIZE])]
            counts = {r[0]: r[1] for r in adb.execute('SELECT status,count(*) FROM shop_orders GROUP BY status')}
        return dict(orders=rows, total=total, page=page, pageSize=PAGE_SIZE, counts=counts, staff=self.staff_names(db))

    def staff_names(self, db):
        return [dict(login=r['login'], name=r['name'] or r['login']) for r in db.execute('SELECT login,name FROM admins WHERE active=1 ORDER BY login')]

    def load_order(self, adb, number):
        row = adb.execute('SELECT * FROM shop_orders WHERE number=?', (str(number or '')[:20],)).fetchone()
        if not row:
            raise Error('Заказ не найден.', 404)
        return row

    def order_full(self, adb, row):
        view = self.service.order_view(row); items = json.loads(row['items'])
        for item, line in zip(view['items'], items):
            now = self.service.catalog.order_line(line['modelId'], line.get('sourceId', '')) if line.get('modelId') else None
            item.update(modelId=line.get('modelId'), sourceId=line.get('sourceId', ''), basePrice=line.get('basePrice', line['price']), discount=line.get('discount', 0),
                        stockAtOrder=line.get('salons', []), stockNow=(now or {}).get('salons'), size=line.get('size', ''), weight=line.get('weight', ''), category=line.get('category', ''))
        user = adb.execute('SELECT email FROM users WHERE id=?', (row['user_id'],)).fetchone() if row['user_id'] else None
        events = [dict(at=e['at'], login=e['login'], action=e['action'], details=e['details']) for e in adb.execute('SELECT * FROM order_events WHERE order_id=? ORDER BY at DESC', (row['id'],))]
        salons = self.service.catalog.salons
        return dict(view, status=row['status'], kind=row['kind'], name=row['name'], phone=row['phone'], email=row['email'], comment=row['comment'], address=row['address'], salon=row['salon'],
                    paymentKey=row['payment'], paymentStatus=row['payment_status'], paidAt=row['paid_at'], deliveryKey=row['delivery'], manager=row['manager'], note=row['note'],
                    cancelReason=row['cancel_reason'], account=user['email'] if user else '', events=events, salons=salons, consent=row['consent_version'])

    @read
    def h_orders_get(self, db, admin, data, upload):
        with self.service.db() as adb:
            return dict(order=self.order_full(adb, self.load_order(adb, data.get('number'))), statuses=ORDER_STATUSES, staff=self.staff_names(db))

    def order_event(self, adb, row, admin, action, details=''):
        adb.execute('INSERT INTO order_events(order_id,at,login,action,details) VALUES(?,?,?,?,?)', (row['id'], time.time(), admin['login'], action, details[:2000]))
        adb.execute('UPDATE shop_orders SET updated=? WHERE id=?', (time.time(), row['id']))

    def h_orders_status(self, db, admin, data, upload):
        status = data.get('status')
        if status not in ORDER_STATUSES:
            raise Error('Неизвестный статус.')
        reason = text(data, 'reason', 500); message = text(data, 'message', 1000, multiline=True)
        if status == 'cancelled' and not reason:
            raise Error('Укажите причину отмены.')
        with self.service.db() as adb:
            row = self.load_order(adb, data.get('number'))
            adb.execute('UPDATE shop_orders SET status=?,cancel_reason=? WHERE id=?', (status, reason if status == 'cancelled' else row['cancel_reason'], row['id']))
            label = 'Отменён' if status == 'cancelled' else STATUS[status]
            self.order_event(adb, row, admin, 'Статус: ' + label, reason or message)
            row = self.load_order(adb, row['number'])
            if data.get('notify') is True and row['email']:
                view = self.service.order_view(row)
                self.service.enqueue(adb, row['email'], 'order-status', dict(view, statusText=label, message=message or ('Причина: ' + reason if reason else '')), row['user_id'], dedupe='status:' + row['id'] + ':' + status + ':' + str(int(time.time())))
            result = self.order_full(adb, row)
        self.audit(db, admin, 'orders', 'Статус заказа: ' + label, row['number'], reason)
        return dict(order=result)

    def h_orders_paid(self, db, admin, data, upload):
        paid = data.get('paid') is True; method = text(data, 'method', 60)
        with self.service.db() as adb:
            row = self.load_order(adb, data.get('number'))
            if paid:
                adb.execute("UPDATE shop_orders SET payment_status='paid',paid_at=?,status=CASE WHEN status IN ('new','confirmed') THEN 'paid' ELSE status END WHERE id=?", (time.time(), row['id']))
            else:
                adb.execute('UPDATE shop_orders SET payment_status=?,paid_at=NULL WHERE id=?', ('pending' if row['payment'] == 'online' else 'none', row['id']))
            self.order_event(adb, row, admin, 'Оплата отмечена' if paid else 'Отметка об оплате снята', method)
            result = self.order_full(adb, self.load_order(adb, row['number']))
        self.audit(db, admin, 'orders', 'Оплата: ' + ('отмечена' if paid else 'снята'), row['number'], method)
        return dict(order=result)

    def h_orders_note(self, db, admin, data, upload):
        note = text(data, 'note', 2000, multiline=True); manager = text(data, 'manager', 64)
        if manager and not db.execute('SELECT 1 FROM admins WHERE login=?', (manager,)).fetchone():
            raise Error('Сотрудник не найден.')
        with self.service.db() as adb:
            row = self.load_order(adb, data.get('number'))
            adb.execute('UPDATE shop_orders SET note=?,manager=? WHERE id=?', (note, manager, row['id']))
            if manager != row['manager']:
                self.order_event(adb, row, admin, 'Ответственный: ' + (manager or 'не назначен'))
            if note != row['note']:
                self.order_event(adb, row, admin, 'Комментарий менеджера изменён')
            result = self.order_full(adb, self.load_order(adb, row['number']))
        return dict(order=result)

    def h_orders_items(self, db, admin, data, upload):
        action = data.get('action'); reason = text(data, 'reason', 300)
        with self.service.db() as adb:
            row = self.load_order(adb, data.get('number'))
            if row['status'] in ['done', 'cancelled']:
                raise Error('Выданный или отменённый заказ менять нельзя.')
            items = json.loads(row['items'])
            index = data.get('index')
            if action != 'add' and (not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(items)):
                raise Error('Позиция не найдена. Обновите страницу.', 409)
            if action == 'remove':
                if len(items) == 1:
                    raise Error('В заказе должна остаться хотя бы одна позиция. Чтобы убрать всё, отмените заказ.')
                gone = items.pop(index); details = 'Убрано: ' + gone['name']
            elif action == 'qty':
                qty = int(number(data, 'qty', 1, 10)); details = items[index]['name'] + ': ' + str(items[index]['qty']) + ' → ' + str(qty) + ' шт.'; items[index]['qty'] = qty
            elif action == 'price':
                price = number(data, 'price', 1, 10_000_000)
                if not reason:
                    raise Error('Укажите причину изменения цены.')
                details = items[index]['name'] + ': ' + str(items[index]['price']) + ' → ' + str(price) + ' ₽. ' + reason; items[index]['price'] = price; items[index]['manualPrice'] = True
            elif action == 'replace':
                line = self.service.catalog.order_line(items[index]['modelId'], text(data, 'sourceId', 150, True))
                if not line:
                    raise Error('Вариант не найден в каталоге.')
                line['qty'] = items[index]['qty']; details = items[index]['name'] + ': другой экземпляр (' + (line.get('size') or 'без размера') + ', ' + (line.get('weight') or '—') + ' г)'; items[index] = line
            elif action == 'add':
                found = self.service.catalog.find_article(text(data, 'article', 60, True))
                found = sorted(found, key=lambda o: (not any(o['stock']), o['price']))
                if not found:
                    raise Error('Украшение с таким артикулом не найдено.')
                line = self.service.catalog.order_line(found[0]['modelId'], found[0]['id']); line['qty'] = 1; items.append(line); details = 'Добавлено: ' + line['name'] + ' (арт. ' + line['article'] + ')'
            else:
                raise Error('Неизвестное действие.')
            amount = round(sum(i['price'] * i['qty'] for i in items)) + (row['delivery_fee'] or 0)
            adb.execute('UPDATE shop_orders SET items=?,amount=? WHERE id=?', (json.dumps(items, ensure_ascii=False), amount, row['id']))
            self.order_event(adb, row, admin, 'Состав заказа', details + ('. ' + reason if reason and action != 'price' else ''))
            result = self.order_full(adb, self.load_order(adb, row['number']))
        self.audit(db, admin, 'orders', 'Состав заказа', row['number'], details)
        return dict(order=result)

    @read
    def h_orders_export(self, db, admin, data, upload):
        sql, args = self.order_filters(data)
        with self.service.db() as adb:
            rows = adb.execute('SELECT * FROM shop_orders' + sql + ' ORDER BY created DESC LIMIT 5000', args).fetchall()
        table = []
        for r in rows:
            items = json.loads(r['items'])
            table.append([r['number'], when(r['created']), 'В 1 клик' if r['kind'] == 'one-click' else 'Корзина', STATUS.get(r['status'], r['status']), r['name'], r['phone'], r['email'],
                          DELIVERY.get(r['delivery'], r['delivery']), r['salon'] or r['address'], PAYMENT.get(r['payment'], r['payment']), 'оплачен' if r['payment_status'] == 'paid' else '',
                          r['amount'], '; '.join(i['name'] + ' (арт. ' + str(i.get('article', '')) + ', ' + str(i['qty']) + ' шт., ' + str(i['price']) + ' ₽)' for i in items), r['manager'], r['comment']])
        self.audit(db, admin, 'orders', 'Выгрузка заказов', '', str(len(table)) + ' строк')
        return dict(filename='zakazy-' + today() + '.csv', csv=csv_text(['Номер', 'Дата', 'Тип', 'Статус', 'Покупатель', 'Телефон', 'Почта', 'Получение', 'Салон или адрес', 'Оплата', 'Оплачен', 'Сумма', 'Состав', 'Ответственный', 'Комментарий'], table))

    # ---------- Заявки ----------
    @read
    def h_leads_list(self, db, admin, data, upload):
        where, args = [], []
        for key in ['kind', 'status']:
            if data.get(key):
                where.append(key + '=?'); args.append(data[key])
        q = (data.get('q') or '').strip()[:100]
        if q:
            where.append('(number LIKE ? OR lower(name) LIKE ? OR phone LIKE ? OR lower(email) LIKE ? OR lower(message) LIKE ?)'); args += ['%' + q.upper() + '%', '%' + q.lower() + '%', '%' + re.sub(r'\D', '', q) + '%' if re.sub(r'\D', '', q) else '%' + q + '%', '%' + q.lower() + '%', '%' + q.lower() + '%']
        sql = (' WHERE ' + ' AND '.join(where)) if where else ''; page = max(1, int(data.get('page') or 1))
        with self.service.db() as adb:
            total = adb.execute('SELECT count(*) FROM leads' + sql, args).fetchone()[0]
            rows = [dict(r, product=json.loads(r['product']) if r['product'] else None, kindName=LEADS.get(r['kind'], r['kind'])) for r in adb.execute('SELECT * FROM leads' + sql + ' ORDER BY created DESC LIMIT ? OFFSET ?', args + [PAGE_SIZE, (page - 1) * PAGE_SIZE])]
            counts = {r[0]: r[1] for r in adb.execute('SELECT status,count(*) FROM leads GROUP BY status')}
        for r in rows:
            r.pop('consent_version', None)
        return dict(leads=rows, total=total, page=page, pageSize=PAGE_SIZE, counts=counts, kinds=LEADS, statuses=LEAD_STATUSES, staff=self.staff_names(db))

    def h_leads_update(self, db, admin, data, upload):
        status = data.get('status')
        if status not in LEAD_STATUSES:
            raise Error('Неизвестный статус заявки.')
        manager = text(data, 'manager', 64); note = text(data, 'note', 2000, multiline=True)
        with self.service.db() as adb:
            row = adb.execute('SELECT * FROM leads WHERE id=?', (str(data.get('id', ''))[:64],)).fetchone()
            if not row:
                raise Error('Заявка не найдена.', 404)
            adb.execute('UPDATE leads SET status=?,manager=?,note=?,updated=? WHERE id=?', (status, manager, note, time.time(), row['id']))
        self.audit(db, admin, 'leads', 'Заявка: ' + LEAD_STATUSES[status], row['number'])
        return dict(ok=True)

    # ---------- Покупатели ----------
    def customers_rows(self, data):
        with self.service.db() as adb:
            rows = [dict(r) for r in adb.execute('''SELECT u.id,u.email,u.name,u.phone,u.city,u.created,u.blocked,u.email_verified,count(o.id) orders,
                coalesce(sum(CASE WHEN o.status<>'cancelled' THEN o.amount END),0) total,max(o.created) last,group_concat(DISTINCT o.payment) payments
                FROM users u LEFT JOIN shop_orders o ON o.user_id=u.id GROUP BY u.id ORDER BY u.created DESC''')]
        q = (data.get('q') or '').strip().lower()[:100]; digits = re.sub(r'\D', '', q)
        out = []
        for r in rows:
            if q and q not in (r['email'] + ' ' + r['name']).lower() and not (len(digits) >= 4 and digits in re.sub(r'\D', '', r['phone'])):
                continue
            if data.get('from') and r['created'] < local_ts(day(data['from'])):
                continue
            if data.get('to') and r['created'] >= local_ts(day(data['to']), end=True):
                continue
            if data.get('min') and r['total'] < float(data['min']):
                continue
            if data.get('max') and r['total'] > float(data['max']):
                continue
            if data.get('orders') == 'with' and not r['orders']:
                continue
            if data.get('orders') == 'without' and r['orders']:
                continue
            if data.get('payment') and data['payment'] not in (r['payments'] or '').split(','):
                continue
            out.append(r)
        return out

    @read
    def h_customers_list(self, db, admin, data, upload):
        rows = self.customers_rows(data); page = max(1, int(data.get('page') or 1))
        return dict(customers=rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE], total=len(rows), page=page, pageSize=PAGE_SIZE)

    @read
    def h_customers_export(self, db, admin, data, upload):
        rows = self.customers_rows(data)
        self.audit(db, admin, 'customers', 'Выгрузка покупателей', '', str(len(rows)) + ' строк')
        return dict(filename='pokupateli-' + today() + '.csv', csv=csv_text(['Почта', 'Имя', 'Телефон', 'Город', 'Регистрация', 'Заказов', 'Сумма покупок', 'Последний заказ', 'Способы оплаты', 'Заблокирован'],
                    [[r['email'], r['name'], r['phone'], r['city'], when(r['created']), r['orders'], r['total'], when(r['last']), ', '.join(PAYMENT.get(p, p) for p in (r['payments'] or '').split(',') if p), 'да' if r['blocked'] else ''] for r in rows]))

    @read
    def h_customers_get(self, db, admin, data, upload):
        with self.service.db() as adb:
            user = adb.execute('SELECT * FROM users WHERE id=?', (str(data.get('id', ''))[:64],)).fetchone()
            if not user:
                raise Error('Покупатель не найден.', 404)
            orders = [dict(self.service.order_view(r), statusKey=r['status']) for r in adb.execute('SELECT * FROM shop_orders WHERE user_id=? ORDER BY created DESC', (user['id'],))]
            favorites = [i for r in adb.execute('SELECT model_id FROM favorites WHERE user_id=? ORDER BY created DESC LIMIT 12', (user['id'],)) if (i := self.service.catalog.item(r[0]))]
            counts = dict(favorites=adb.execute('SELECT count(*) FROM favorites WHERE user_id=?', (user['id'],)).fetchone()[0],
                          wishlists=adb.execute('SELECT count(*) FROM wishlists WHERE user_id=?', (user['id'],)).fetchone()[0],
                          watches=adb.execute('SELECT count(*) FROM watches WHERE user_id=?', (user['id'],)).fetchone()[0])
        return dict(customer={k: user[k] for k in ['id', 'email', 'name', 'phone', 'city', 'address', 'created', 'blocked', 'email_verified', 'consent_version']}, orders=orders, favorites=favorites, counts=counts)

    def h_customers_block(self, db, admin, data, upload):
        blocked = data.get('blocked') is True
        with self.service.db() as adb:
            user = adb.execute('SELECT id,email FROM users WHERE id=?', (str(data.get('id', ''))[:64],)).fetchone()
            if not user:
                raise Error('Покупатель не найден.', 404)
            adb.execute('UPDATE users SET blocked=? WHERE id=?', (1 if blocked else 0, user['id']))
            if blocked:
                adb.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
        self.audit(db, admin, 'customers', 'Блокировка' if blocked else 'Разблокировка', user['email'])
        return dict(ok=True)

    # ---------- Отчёты ----------
    def report_range(self, data):
        end = day(data.get('to'), 'по') or today()
        start = day(data.get('from'), 'с') or (date.fromisoformat(end) - timedelta(days=29)).isoformat()
        if start > end:
            raise Error('Дата начала позже даты окончания.')
        return start, end

    @read
    def h_reports(self, db, admin, data, upload):
        start, end = self.report_range(data); a, b = local_ts(start), local_ts(end, end=True)
        with self.service.db() as adb:
            rows = adb.execute("SELECT * FROM shop_orders WHERE created>=? AND created<? ORDER BY created", (a, b)).fetchall()
            leads = {r[0]: r[1] for r in adb.execute('SELECT kind,count(*) FROM leads WHERE created>=? AND created<? GROUP BY kind', (a, b))}
            users = adb.execute('SELECT count(*) FROM users WHERE created>=? AND created<?', (a, b)).fetchone()[0]
        live = [r for r in rows if r['status'] != 'cancelled']
        def group(key_of):
            out = {}
            for r in live:
                for key, amount in key_of(r):
                    slot = out.setdefault(key or '—', [0, 0]); slot[0] += 1; slot[1] += amount
            return sorted(([k, v[0], round(v[1])] for k, v in out.items()), key=lambda x: -x[2])
        categories = group(lambda r: [(i.get('category') or '—', i['price'] * i['qty']) for i in json.loads(r['items'])])
        places = group(lambda r: [(('Самовывоз: ' + (('Ленина, 81' if 'бручальн' in r['salon'] else re.sub(r'/\d+$', '', r['salon'])))) if r['delivery'] == 'pickup' else DELIVERY.get(r['delivery'], r['delivery']), r['amount'])])
        payments = group(lambda r: [(PAYMENT.get(r['payment'], r['payment']), r['amount'])])
        kinds = group(lambda r: [('В 1 клик' if r['kind'] == 'one-click' else 'Корзина', r['amount'])])
        models = {}
        for r in live:
            for i in json.loads(r['items']):
                slot = models.setdefault(i.get('modelId') or i['name'], dict(name=i['name'], article=i.get('article', ''), qty=0, sum=0, url=i.get('url', '')))
                slot['qty'] += i['qty']; slot['sum'] += i['price'] * i['qty']
        days = {}
        for r in live:
            key = datetime.fromtimestamp(r['created'], TZ).date().isoformat(); slot = days.setdefault(key, [0, 0]); slot[0] += 1; slot[1] += r['amount']
        total = sum(r['amount'] for r in live)
        return dict(start=start, end=end, orders=len(live), cancelled=len(rows) - len(live), revenue=total, average=round(total / len(live)) if live else 0,
                    paid=sum(r['amount'] for r in live if r['payment_status'] == 'paid'), categories=categories, places=places, payments=payments, kinds=kinds,
                    top=sorted(models.values(), key=lambda m: -m['sum'])[:15], days=sorted([k, v[0], v[1]] for k, v in days.items()),
                    leads={LEADS.get(k, k): v for k, v in leads.items()}, registrations=users)

    @read
    def h_reports_export(self, db, admin, data, upload):
        report = self.h_reports(db, admin, data, upload)
        rows = [['Период', report['start'] + ' — ' + report['end']], ['Заказов', report['orders']], ['Отменено', report['cancelled']], ['Выручка, ₽', report['revenue']], ['Средний чек, ₽', report['average']], ['Оплачено, ₽', report['paid']], []]
        for title, group in [('Разделы', report['categories']), ('Получение', report['places']), ('Оплата', report['payments']), ('Тип заказа', report['kinds'])]:
            rows.append([title, 'Позиций/заказов', 'Сумма, ₽']); rows += group; rows.append([])
        rows.append(['Модель', 'Артикул', 'Штук', 'Сумма, ₽']); rows += [[m['name'], m['article'], m['qty'], round(m['sum'])] for m in report['top']]
        return dict(filename='otchet-' + report['start'] + '-' + report['end'] + '.csv', csv=csv_text(['Отчёт по продажам', ''], rows))

    # ---------- Каталог ----------
    def detail_files(self):
        path = self.service.catalog.path; stamp = path.stat().st_mtime_ns
        with self.lock:
            cached = self.cache.get('detail-files')
            if cached and cached[0] == stamp:
                return cached[1]
        source = path.read_text(); marker = 'window.UM_DETAIL_FILES = '
        files = json.JSONDecoder().raw_decode(source.split(marker, 1)[1].lstrip())[0] if marker in source else {}
        with self.lock:
            self.cache['detail-files'] = (stamp, files)
        return files

    def details(self, product):
        files = self.detail_files(); name = files.get(str(product.get('detailBucket', '')))
        if not name:
            return {}
        target = (self.static / name).resolve()
        if not target.is_relative_to(self.static.resolve()) or not target.is_file():
            return {}
        data = json.loads(target.read_text()); source_id = product['id']
        return data.get(source_id) or next((v for k, v in data.items() if k == product.get('detailSource')), {})

    def product_row(self, p, extra):
        override = extra.get(p['id'])
        return dict(id=p['id'], n=p['n'], c=p.get('c', ''), m=p.get('m', ''), s=p.get('s', ''), art=p.get('art', ''), img='/' + p['img'] if p['img'].startswith('assets/') else '/assets/products/' + p['img'],
                    p=p.get('p'), stock=sum(p.get('st') or []), hidden=bool(p.get('hidden')), labels=json.loads(override['labels']) if override else [], edited=bool(override), manual=p['id'].startswith('manual-'))

    @read
    def h_catalog_list(self, db, admin, data, upload):
        catalog = self.service.catalog; products = catalog.all_products(); extra = {r['model_id']: r for r in db.execute('SELECT * FROM products')}
        grouped = {r['source'] for r in db.execute('SELECT source FROM groupings')} | {r['target'] for r in db.execute('SELECT target FROM groupings')}
        q = (data.get('q') or '').strip().lower(); mode = data.get('filter') or ''
        out = []
        for p in products:
            if data.get('c') and p.get('c') != data['c']:
                continue
            if mode == 'hidden' and not p.get('hidden'):
                continue
            if mode == 'edited' and p['id'] not in extra:
                continue
            if mode == 'labels' and not (p['id'] in extra and json.loads(extra[p['id']]['labels'])):
                continue
            if mode == 'grouped' and p['id'] not in grouped:
                continue
            if mode == 'stock' and not any(p.get('st') or []):
                continue
            if q:
                articles = ' '.join(str(v.get('article', '')) for v in catalog.variants(p['id']))
                if not all(word in (p['n'] + ' ' + p.get('art', '') + ' ' + p['id'] + ' ' + articles).lower() for word in q.split()):
                    continue
            out.append(p)
        page = max(1, int(data.get('page') or 1)); size = 40
        categories = sorted({p.get('c') for p in products if p.get('c')})
        return dict(products=[self.product_row(p, extra) for p in out[(page - 1) * size:page * size]], total=len(out), page=page, pageSize=size, categories=categories)

    @read
    def h_catalog_get(self, db, admin, data, upload):
        catalog = self.service.catalog; p = catalog.product(text(data, 'id', 150, True))
        if not p:
            raise Error('Карточка не найдена.', 404)
        row = db.execute('SELECT * FROM products WHERE model_id=?', (p['id'],)).fetchone()
        source = p
        if p['id'].startswith('manual-'):
            spec = db.execute('SELECT source FROM groupings WHERE target=?', (p['id'],)).fetchone()
            source = catalog.product(spec['source']) if spec else p
        detail = self.details(source or p)
        variants = []
        for v in catalog.variants(p['id']):
            price, base, percent, rule = price_quote(p, v, catalog.rules)
            variants.append(dict(id=v['id'], size=v.get('size', ''), article=v.get('article', ''), weight=v.get('weight', ''), assay=v.get('assay', ''), diameter=v.get('diameter', ''), price=price, base=base, discount=percent, stock=v['stock']))
        groupings = [dict(id=r['id'], kind=r['kind'], source=r['source'], target=r['target'], name=r['name'], login=r['login'], created=r['created'], offers=len(json.loads(r['offers'])))
                     for r in db.execute('SELECT * FROM groupings WHERE source=? OR target=? ORDER BY created DESC', (p['id'], p['id']))]
        links = json.loads(row['links']) if row else {}
        linked = {key: [dict(id=m, n=(catalog.product(m) or {}).get('n', 'Карточка удалена')) for m in links.get(key, [])] for key in ['set', 'similar']}
        return dict(product=dict(self.product_row(p, {p['id']: row} if row else {}), sourceIds=p.get('sourceIds', []), w=p.get('w', '')),
                    variants=variants, specs=detail.get('specs', []), photos=['/' + x for x in detail.get('photos', [])],
                    override=dict(hidden=bool(row['hidden']) if row else False, labels=json.loads(row['labels']) if row else [], description=row['description'] if row else '',
                                  photos=json.loads(row['photos']) if row else [], extraPhotos=json.loads(row['extra_photos']) if row else [], links=linked,
                                  seo_title=row['seo_title'] if row else '', seo_description=row['seo_description'] if row else ''),
                    groupings=groupings, labels=LABELS, salons=catalog.salons)

    def h_catalog_save(self, db, admin, data, upload):
        catalog = self.service.catalog; p = catalog.product(text(data, 'id', 150, True))
        if not p:
            raise Error('Карточка не найдена.', 404)
        labels = data.get('labels') or []
        if not isinstance(labels, list) or any(l not in LABELS for l in labels):
            raise Error('Неизвестная метка.')
        description = clean_html(data.get('description') or '', 20000)
        detail = self.details(p); allowed = {'/' + x for x in detail.get('photos', [])}
        extra = data.get('extraPhotos') or []
        if not isinstance(extra, list) or len(extra) > 20 or any(not isinstance(x, str) or not self.media_file(x.rsplit('/', 1)[-1]) or not x.startswith('/media/content/') for x in extra):
            raise Error('Проверьте дополнительные фото: загрузите их заново.')
        photos = data.get('photos') or []
        if not isinstance(photos, list) or any(x not in allowed and x not in extra for x in photos):
            raise Error('Порядок фото устарел. Обновите страницу.')
        links = {}
        for key in ['set', 'similar']:
            values = (data.get('links') or {}).get(key) or []
            if not isinstance(values, list) or len(values) > 12:
                raise Error('Можно привязать до 12 украшений.')
            links[key] = [catalog.canonical(v) for v in values if isinstance(v, str) and catalog.product(v) and catalog.canonical(v) != p['id']]
        seo_title = text(data, 'seo_title', 160); seo_description = text(data, 'seo_description', 300)
        hidden = 1 if data.get('hidden') is True else 0
        db.execute('INSERT INTO products(model_id,hidden,labels,description,photos,extra_photos,links,seo_title,seo_description,updated) VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(model_id) DO UPDATE SET hidden=excluded.hidden,labels=excluded.labels,description=excluded.description,photos=excluded.photos,extra_photos=excluded.extra_photos,links=excluded.links,seo_title=excluded.seo_title,seo_description=excluded.seo_description,updated=excluded.updated',
                   (p['id'], hidden, json.dumps(labels), description, json.dumps(photos), json.dumps(extra), json.dumps(links), seo_title, seo_description, time.time()))
        self.audit(db, admin, 'catalog', 'Карточка сохранена' + (' (скрыта)' if hidden else ''), p['id'], p['n'])
        self.changed()
        return self.h_catalog_get(db, admin, {'id': p['id']}, None)

    def h_catalog_merge(self, db, admin, data, upload):
        catalog = self.service.catalog; target = catalog.product(text(data, 'target', 150, True)); source = catalog.product(text(data, 'source', 150, True))
        if not target or not source:
            raise Error('Карточка не найдена. Проверьте ID.', 404)
        if target['id'] == source['id']:
            raise Error('Нельзя объединить карточку саму с собой.')
        if source['id'].startswith('manual-'):
            raise Error('Отделённую вручную карточку нельзя присоединить. Отмените разделение.')
        db.execute('INSERT INTO groupings(id,kind,source,target,login,created) VALUES(?,?,?,?,?,?)', (token()[:16], 'merge', source['id'], target['id'], admin['login'], time.time()))
        self.audit(db, admin, 'catalog', 'Объединение карточек', target['id'], source['n'] + ' → ' + target['n'])
        self.changed()
        return self.h_catalog_get(db, admin, {'id': target['id']}, None)

    def h_catalog_split(self, db, admin, data, upload):
        catalog = self.service.catalog; source = catalog.product(text(data, 'source', 150, True))
        if not source:
            raise Error('Карточка не найдена.', 404)
        offers = data.get('offers') or []; own = {v['id'] for v in catalog.variants(source['id'])}
        if not isinstance(offers, list) or not offers or any(o not in own for o in offers):
            raise Error('Выберите экземпляры этой карточки.')
        if set(offers) == own:
            raise Error('Нельзя отделить все экземпляры: в исходной карточке должен остаться хотя бы один.')
        name = text(data, 'name', 200) or source['n']; new_id = 'manual-' + token()[:12].lower().replace('_', '').replace('-', '')
        db.execute('INSERT INTO groupings(id,kind,source,target,offers,name,login,created) VALUES(?,?,?,?,?,?,?,?)', (token()[:16], 'split', source['id'], new_id, json.dumps(offers), name, admin['login'], time.time()))
        self.audit(db, admin, 'catalog', 'Разделение карточки', source['id'], str(len(offers)) + ' экз. → ' + new_id)
        self.changed()
        return self.h_catalog_get(db, admin, {'id': new_id}, None)

    @read
    def h_catalog_groupings(self, db, admin, data, upload):
        catalog = self.service.catalog; out = []
        for r in db.execute('SELECT * FROM groupings ORDER BY created DESC'):
            out.append(dict(id=r['id'], kind=r['kind'], source=r['source'], target=r['target'], sourceName=(catalog.product(r['source']) or {}).get('n', r['source']) if r['kind'] == 'split' else r['source'],
                            targetName=(catalog.product(r['target']) or {}).get('n', r['target']), name=r['name'], login=r['login'], created=r['created'], offers=len(json.loads(r['offers']))))
        return dict(groupings=out)

    def h_catalog_ungroup(self, db, admin, data, upload):
        row = db.execute('SELECT * FROM groupings WHERE id=?', (text(data, 'id', 40, True),)).fetchone()
        if not row:
            raise Error('Правка не найдена.', 404)
        db.execute('DELETE FROM groupings WHERE id=?', (row['id'],))
        if row['kind'] == 'split':
            db.execute('DELETE FROM products WHERE model_id=?', (row['target'],))
        self.audit(db, admin, 'catalog', 'Отмена ' + ('объединения' if row['kind'] == 'merge' else 'разделения'), row['target'])
        self.changed()
        return dict(ok=True)

    @read
    def h_categories_list(self, db, admin, data, upload):
        counts = {}
        for p in self.service.catalog.all_products():
            if p.get('c') and not p.get('hidden'):
                counts[p['c']] = counts.get(p['c'], 0) + 1
        rows = {r['name']: dict(r) for r in db.execute('SELECT * FROM categories')}
        return dict(categories=[dict(name=name, count=count, **{k: (rows.get(name) or {}).get(k, '') for k in ['description', 'image', 'seo_title', 'seo_description']}) for name, count in sorted(counts.items(), key=lambda x: -x[1])])

    def h_categories_save(self, db, admin, data, upload):
        name = text(data, 'name', 80, True)
        if not any(p.get('c') == name for p in self.service.catalog.all_products()):
            raise Error('Раздел не найден в каталоге.')
        image = text(data, 'image', 300)
        if image and not (image.startswith('/media/content/') and self.media_file(image.rsplit('/', 1)[-1])):
            raise Error('Загрузите картинку раздела заново.')
        db.execute('INSERT INTO categories(name,description,image,seo_title,seo_description,updated) VALUES(?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET description=excluded.description,image=excluded.image,seo_title=excluded.seo_title,seo_description=excluded.seo_description,updated=excluded.updated',
                   (name, text(data, 'description', 600, multiline=True), image, text(data, 'seo_title', 160), text(data, 'seo_description', 300), time.time()))
        self.audit(db, admin, 'catalog', 'Раздел каталога', name)
        self.changed()
        return self.h_categories_list(db, admin, {}, None)

    # ---------- Скидки ----------
    def discount_status(self, r, day_value):
        if not r['active']:
            return 'off'
        if r['starts'] and r['starts'] > day_value:
            return 'planned'
        if r['ends'] and r['ends'] < day_value:
            return 'ended'
        return 'live'

    def scope_options(self):
        products = [p for p in self.service.catalog.all_products() if not p.get('hidden')]
        count = lambda key: sorted({p.get(key) for p in products if p.get(key)}, key=lambda v: -sum(1 for p in products if p.get(key) == v))
        assays = sorted({a for p in products for a in [assay_of(p, v) for v in self.service.catalog.variants(p['id'])] if a})
        return dict(c=count('c'), m=count('m'), s=count('s')[:80], w=count('w'), a=assays)

    @read
    def h_discounts_list(self, db, admin, data, upload):
        d = today(); rows = []
        for r in db.execute('SELECT * FROM discounts ORDER BY priority DESC, created'):
            row = dict(r); row['scope'] = json.loads(r['scope']); row['status'] = self.discount_status(r, d); rows.append(row)
        return dict(discounts=rows, options=self.scope_options(), today=d)

    def clean_rule(self, data):
        rule = dict(name=text(data, 'name', 120, True), percent=number(data, 'percent', 0, 95), priority=int(number(data, 'priority', -1000, 1000, 0)),
                    min_price=number(data, 'min_price', 0, 100_000_000, allow_none=True), max_price=number(data, 'max_price', 0, 100_000_000, allow_none=True),
                    starts=day(data.get('starts'), 'начало'), ends=day(data.get('ends'), 'окончание'), note=text(data, 'note', 1000, multiline=True), active=1 if data.get('active') is True else 0)
        if rule['starts'] and rule['ends'] and rule['ends'] < rule['starts']:
            raise Error('Дата окончания раньше даты начала.')
        if rule['min_price'] is not None and rule['max_price'] is not None and rule['min_price'] > rule['max_price']:
            raise Error('Минимальная цена больше максимальной.')
        scope = {}
        raw = data.get('scope') or {}
        if not isinstance(raw, dict):
            raise Error('Некорректный охват скидки.')
        for key in SCOPE_KEYS:
            values = raw.get(key) or []
            if isinstance(values, str):
                values = re.split(r'[\s,;]+', values)
            if not isinstance(values, list) or len(values) > 2000 or any(not isinstance(v, str) or len(v) > 150 for v in values):
                raise Error('Слишком большой список в охвате скидки.')
            values = list(dict.fromkeys(v.strip() for v in values if v.strip()))
            if values:
                scope[key] = values
        if rule['active'] and not scope and rule['min_price'] is None and rule['max_price'] is None:
            raise Error('У включённой скидки должен быть охват: раздел, металл, вставка, артикулы или диапазон цен. Скидку «на всё» задайте диапазоном цен от 0.')
        rule['scope'] = scope
        return rule

    def h_discounts_save(self, db, admin, data, upload):
        rule = self.clean_rule(data); rid = text(data, 'id', 40); now = time.time()
        if rid:
            if not db.execute('SELECT 1 FROM discounts WHERE id=?', (rid,)).fetchone():
                raise Error('Скидка не найдена. Обновите страницу.', 404)
            db.execute('UPDATE discounts SET name=?,active=?,percent=?,priority=?,scope=?,min_price=?,max_price=?,starts=?,ends=?,note=?,updated=? WHERE id=?',
                       (rule['name'], rule['active'], rule['percent'], rule['priority'], json.dumps(rule['scope'], ensure_ascii=False), rule['min_price'], rule['max_price'], rule['starts'], rule['ends'], rule['note'], now, rid))
        else:
            rid = token()[:16]
            db.execute('INSERT INTO discounts(id,name,active,percent,priority,scope,min_price,max_price,starts,ends,note,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (rid, rule['name'], rule['active'], rule['percent'], rule['priority'], json.dumps(rule['scope'], ensure_ascii=False), rule['min_price'], rule['max_price'], rule['starts'], rule['ends'], rule['note'], now, now))
        self.audit(db, admin, 'discounts', 'Скидка сохранена' + (' и включена' if rule['active'] else ''), rid, rule['name'] + ': ' + str(rule['percent']) + '%')
        self.changed()
        return dict(self.h_discounts_list(db, admin, {}, None), saved=rid)

    def h_discounts_delete(self, db, admin, data, upload):
        row = db.execute('SELECT name FROM discounts WHERE id=?', (text(data, 'id', 40, True),)).fetchone()
        if not row:
            raise Error('Скидка не найдена.', 404)
        db.execute('DELETE FROM discounts WHERE id=?', (data['id'],))
        self.audit(db, admin, 'discounts', 'Скидка удалена', data['id'], row['name'])
        self.changed()
        return self.h_discounts_list(db, admin, {}, None)

    def h_discounts_preview(self, db, admin, data, upload):
        rule = self.clean_rule(dict(data, active=False)); probe = dict(id='preview', percent=rule['percent'], priority=rule['priority'], when=rule['scope'], min=rule['min_price'], max=rule['max_price'])
        catalog = self.service.catalog; others = [r for r in self.live_rules(db) if r['id'] != (data.get('id') or '')]
        models = offers = beaten = 0; sample = []
        for p in catalog.all_products():
            if p.get('hidden'):
                continue
            variants = catalog.variants(p['id']) or [None]
            hit = [v for v in variants if rule_matches(probe, p, v)]
            if not hit:
                continue
            models += 1; offers += len([v for v in hit if v])
            winner = price_quote(p, hit[0], others + [probe])[3]
            if winner != 'preview':
                beaten += 1
            if len(sample) < 12:
                base = (hit[0] or {}).get('price', p['p'])
                sample.append(dict(id=p['id'], n=p['n'], art=p.get('art', ''), base=base, price=price_quote(p, hit[0], [probe])[0], stock=sum(p.get('st') or []), beaten=winner != 'preview'))
        return dict(models=models, offers=offers, beaten=beaten, sample=sample)

    def h_discounts_import(self, db, admin, data, upload):
        existing = {r[0] for r in db.execute('SELECT name FROM discounts')}; added = 0; now = time.time()
        for name, percent, priority, scope, note in BITRIX_RULES:
            if name in existing:
                continue
            db.execute('INSERT INTO discounts(id,name,active,percent,priority,scope,note,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',
                       (token()[:16], name, 0, percent, priority, json.dumps(scope, ensure_ascii=False), 'Перенесено из Битрикса 06.12.2026, выключено. ' + note + ' Проверьте охват в предпросмотре и включите.', now, now))
            added += 1
        self.audit(db, admin, 'discounts', 'Перенос правил из Битрикса', '', str(added) + ' правил')
        self.changed()
        return dict(self.h_discounts_list(db, admin, {}, None), added=added)

    # ---------- Главная ----------
    @read
    def h_home(self, db, admin, data, upload):
        from .backoffice import HOME_BLOCKS
        home = self.setting(db, 'home'); saved = {b['key']: b.get('visible', True) for b in home.get('blocks') or []}
        order = [b['key'] for b in home.get('blocks') or [] if b['key'] in dict(HOME_BLOCKS)] + [k for k, _ in HOME_BLOCKS if k not in saved]
        catalog = self.service.catalog
        picks = [dict(id=m, n=(catalog.product(m) or {}).get('n', 'Карточка не найдена'), img=self.product_row(catalog.product(m), {})['img'] if catalog.product(m) else '') for m in home.get('picks') or []]
        live = db.execute("SELECT count(*) FROM banners WHERE active=1").fetchone()[0]
        return dict(blocks=[dict(key=k, title=dict(HOME_BLOCKS)[k], visible=saved.get(k, True)) for k in order], picks=picks, banners=live)

    def h_home_save(self, db, admin, data, upload):
        from .backoffice import HOME_BLOCKS
        keys = dict(HOME_BLOCKS); blocks = data.get('blocks') or []
        if not isinstance(blocks, list) or any(not isinstance(b, dict) or b.get('key') not in keys for b in blocks):
            raise Error('Некорректный список блоков.')
        picks = data.get('picks') or []
        if not isinstance(picks, list) or len(picks) > 8 or any(not isinstance(m, str) or not self.service.catalog.product(m) for m in picks):
            raise Error('Можно выбрать до 8 украшений из каталога.')
        value = dict(blocks=[dict(key=b['key'], visible=b.get('visible') is not False) for b in blocks], picks=[self.service.catalog.canonical(m) for m in picks])
        db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', ('home', json.dumps(value, ensure_ascii=False)))
        self.audit(db, admin, 'home', 'Блоки главной и подборка', '', str(len(value['picks'])) + ' украшений')
        self.changed()
        return self.h_home(db, admin, {}, None)

    # ---------- Статьи, новости, акции ----------
    @read
    def h_articles_list(self, db, admin, data, upload):
        sql = 'SELECT id,slug,type,title,kicker,cover,status,publish_at,show_home,updated FROM articles' + (' WHERE type=?' if data.get('type') else '') + ' ORDER BY updated DESC'
        rows = [dict(r) for r in db.execute(sql, (data['type'],) if data.get('type') else ())]
        return dict(articles=rows, types=ARTICLE_TYPES, today=today(), discounts=[dict(id=r['id'], name=r['name']) for r in db.execute('SELECT id,name FROM discounts ORDER BY name')])

    @read
    def h_articles_get(self, db, admin, data, upload):
        row = db.execute('SELECT * FROM articles WHERE id=?', (text(data, 'id', 40, True),)).fetchone()
        if not row:
            raise Error('Материал не найден.', 404)
        return dict(article=dict(row))

    def h_articles_save(self, db, admin, data, upload):
        kind = data.get('type')
        if kind not in ARTICLE_TYPES:
            raise Error('Выберите тип материала.')
        title = text(data, 'title', 160, True); slug = text(data, 'slug', 80) or slugify(title)
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,79}', slug):
            raise Error('Адрес страницы: латинские буквы, цифры и дефис, например «vzlom-seyfa».')
        cover = text(data, 'cover', 300)
        if cover and not ((cover.startswith('/media/content/') and self.media_file(cover.rsplit('/', 1)[-1])) or re.fullmatch(r'/?assets/[A-Za-z0-9._/-]+\.(?:webp|jpe?g|png)', cover)):
            raise Error('Загрузите обложку заново.')
        status = 'published' if data.get('status') == 'published' else 'draft'
        discount = text(data, 'discount_id', 40)
        if discount and not db.execute('SELECT 1 FROM discounts WHERE id=?', (discount,)).fetchone():
            raise Error('Скидка не найдена.')
        values = dict(type=kind, title=title, slug=slug, kicker=text(data, 'kicker', 80), lead=text(data, 'lead', 400, multiline=True), cover=cover.lstrip('/') if cover.startswith('/assets/') else cover,
                      body=clean_html(data.get('body') or '', 200000), status=status, publish_at=day(data.get('publish_at'), 'публикации'), period=text(data, 'period', 120),
                      discount_id=discount, show_home=1 if data.get('show_home') is not False else 0, seo_title=text(data, 'seo_title', 160), seo_description=text(data, 'seo_description', 300))
        if status == 'published' and not text_of(values['body']):
            raise Error('Нельзя опубликовать пустой материал: добавьте текст.')
        aid = text(data, 'id', 40); now = time.time()
        clash = db.execute('SELECT id FROM articles WHERE slug=?', (slug,)).fetchone()
        if clash and clash['id'] != aid:
            raise Error('Такой адрес страницы уже занят. Измените его.')
        if aid:
            if not db.execute('SELECT 1 FROM articles WHERE id=?', (aid,)).fetchone():
                raise Error('Материал не найден.', 404)
            db.execute('UPDATE articles SET ' + ','.join(k + '=?' for k in values) + ',updated=? WHERE id=?', (*values.values(), now, aid))
        else:
            aid = token()[:16]
            db.execute('INSERT INTO articles(id,' + ','.join(values) + ',created,updated) VALUES(?,' + ','.join('?' * len(values)) + ',?,?)', (aid, *values.values(), now, now))
        self.audit(db, admin, 'articles', ('Опубликован: ' if status == 'published' else 'Черновик: ') + ARTICLE_TYPES[kind].lower(), slug, title)
        self.changed()
        return dict(article=dict(db.execute('SELECT * FROM articles WHERE id=?', (aid,)).fetchone()))

    def h_articles_delete(self, db, admin, data, upload):
        row = db.execute('SELECT slug,title FROM articles WHERE id=?', (text(data, 'id', 40, True),)).fetchone()
        if not row:
            raise Error('Материал не найден.', 404)
        db.execute('DELETE FROM articles WHERE id=?', (data['id'],))
        self.audit(db, admin, 'articles', 'Материал удалён', row['slug'], row['title'])
        self.changed()
        return dict(ok=True)

    # ---------- Информационные страницы ----------
    def static_page(self, key):
        path = self.static / (key + '.html')
        if not path.is_file():
            raise Error('Страница не найдена.', 404)
        text_value = path.read_text(); start = text_value.find('<article class="info-content">'); end = text_value.rfind('</article>', 0, text_value.find('</main>'))
        inner = text_value[start + len('<article class="info-content">'):end] if start >= 0 and end > start else ''
        title = re.search(r'<h1[^>]*>(.*?)</h1>', inner, flags=re.S); lede = re.search(r'<p class="lede">(.*?)</p>', inner, flags=re.S)
        body = re.sub(r'<header class="info-hero">.*?</header>', '', inner, count=1, flags=re.S)
        return dict(title=text_of(title.group(1)) if title else key, lede=text_of(lede.group(1)) if lede else '', body=clean_html(body), seo_title='', seo_description='')

    @read
    def h_pages_list(self, db, admin, data, upload):
        from .backoffice import PAGES
        rows = {r['key']: r['updated'] for r in db.execute('SELECT key,updated FROM pages')}
        return dict(pages=[dict(key=k, title=t, edited=k in rows, updated=rows.get(k)) for k, t in PAGES])

    @read
    def h_pages_get(self, db, admin, data, upload):
        from .backoffice import PAGES
        key = text(data, 'key', 40, True)
        if key not in dict(PAGES):
            raise Error('Страница не найдена.', 404)
        row = db.execute('SELECT * FROM pages WHERE key=?', (key,)).fetchone()
        return dict(page=dict(row) if row else dict(key=key, **self.static_page(key)), edited=bool(row), name=dict(PAGES)[key])

    def h_pages_save(self, db, admin, data, upload):
        from .backoffice import PAGES
        key = text(data, 'key', 40, True)
        if key not in dict(PAGES):
            raise Error('Страница не найдена.', 404)
        body = clean_html(data.get('body') or '', 200000)
        if not text_of(body):
            raise Error('Текст страницы пустой.')
        db.execute('INSERT INTO pages(key,title,lede,body,seo_title,seo_description,updated) VALUES(?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET title=excluded.title,lede=excluded.lede,body=excluded.body,seo_title=excluded.seo_title,seo_description=excluded.seo_description,updated=excluded.updated',
                   (key, text(data, 'title', 160, True), text(data, 'lede', 400, multiline=True), body, text(data, 'seo_title', 160), text(data, 'seo_description', 300), time.time()))
        self.audit(db, admin, 'pages', 'Страница изменена', key)
        self.changed()
        return self.h_pages_get(db, admin, {'key': key}, None)

    def h_pages_reset(self, db, admin, data, upload):
        key = text(data, 'key', 40, True)
        db.execute('DELETE FROM pages WHERE key=?', (key,))
        self.audit(db, admin, 'pages', 'Возврат исходного текста', key)
        self.changed()
        return self.h_pages_get(db, admin, {'key': key}, None)

    # ---------- Салоны ----------
    @read
    def h_salons(self, db, admin, data, upload):
        self.seed_salons(db)
        return dict(salons=[dict(r) for r in db.execute('SELECT * FROM salons ORDER BY position')])

    def h_salons_save(self, db, admin, data, upload):
        sid = text(data, 'id', 80, True)
        if not db.execute('SELECT 1 FROM salons WHERE id=?', (sid,)).fetchone():
            raise Error('Салон не найден.', 404)
        photo = text(data, 'photo', 300)
        if photo and not ((photo.startswith('/media/content/') and self.media_file(photo.rsplit('/', 1)[-1])) or re.fullmatch(r'/assets/editorial/[a-z0-9-]+\.webp', photo)):
            raise Error('Загрузите фото салона заново.')
        db.execute('UPDATE salons SET name=?,address=?,phone=?,hours=?,note=?,photo=?,pickup=?,position=?,updated=? WHERE id=?',
                   (text(data, 'name', 80, True), text(data, 'address', 200), text(data, 'phone', 40), text(data, 'hours', 200), text(data, 'note', 200), photo,
                    0 if data.get('pickup') is False else 1, int(number(data, 'position', 0, 100, 0)), time.time(), sid))
        self.audit(db, admin, 'salons', 'Салон изменён', sid, text(data, 'name', 80, True))
        self.changed()
        return self.h_salons(db, admin, {}, None)

    # ---------- SEO и перенаправления ----------
    @read
    def h_seo(self, db, admin, data, upload):
        return dict(seo=self.setting(db, 'seo'), redirects=db.execute('SELECT count(*) FROM redirects').fetchone()[0], site=self.service.url)

    def h_seo_save(self, db, admin, data, upload):
        value = {key: text(data, key, 300) for key in ['product_title', 'product_description', 'category_title', 'category_description']}
        value['robots'] = text(data, 'robots', 5000, multiline=True)
        if 'Disallow: /admin' not in value['robots']:
            value['robots'] = value['robots'].rstrip('\n') + '\nDisallow: /admin\n'
        db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', ('seo', json.dumps(value, ensure_ascii=False)))
        self.audit(db, admin, 'seo', 'Шаблоны и robots.txt')
        self.changed()
        return self.h_seo(db, admin, {}, None)

    def clean_redirect(self, source, target):
        source = (source or '').strip(); target = (target or '').strip()
        source = re.sub(r'^https?://[^/]+', '', source)
        if not source.startswith('/') or len(source) > 300 or any(c in source for c in ' "<>') or source.startswith(('/api/', '/admin', '/media/')):
            raise Error('Старый адрес: путь вида /catalog/koltsa/ (без домена).')
        target = re.sub(r'^https?://(?:www\.)?uvelirniymir72\.ru/?', '/', target)
        if not target or len(target) > 500 or any(c in target for c in ' "<>') or not (target.startswith('/') and not target.startswith('//') or target.startswith('https://')):
            raise Error('Новый адрес: страница сайта вида /catalog.html?c=Кольца или полный https://…')
        if target == source:
            raise Error('Адрес не может перенаправлять сам на себя.')
        return source, target

    @read
    def h_redirects(self, db, admin, data, upload):
        q = (data.get('q') or '').strip()
        rows = [dict(r) for r in db.execute('SELECT * FROM redirects' + (' WHERE source LIKE ? OR target LIKE ?' if q else '') + ' ORDER BY created DESC LIMIT 500', ('%' + q + '%', '%' + q + '%') if q else ())]
        return dict(redirects=rows, total=db.execute('SELECT count(*) FROM redirects').fetchone()[0])

    def h_redirects_save(self, db, admin, data, upload):
        source, target = self.clean_redirect(data.get('source'), data.get('target'))
        db.execute('INSERT INTO redirects(source,target,created) VALUES(?,?,?) ON CONFLICT(source) DO UPDATE SET target=excluded.target', (source, target, time.time()))
        self.audit(db, admin, 'seo', 'Перенаправление', source, target)
        return self.h_redirects(db, admin, {}, None)

    def h_redirects_delete(self, db, admin, data, upload):
        db.execute('DELETE FROM redirects WHERE source=?', (text(data, 'source', 300, True),))
        self.audit(db, admin, 'seo', 'Перенаправление удалено', data['source'])
        return self.h_redirects(db, admin, {}, None)

    def h_redirects_import(self, db, admin, data, upload):
        body = text(data, 'csv', 500_000, multiline=True); added, problems = 0, []
        for n, line in enumerate(body.splitlines(), 1):
            parts = [x.strip().strip('"') for x in re.split(r'[;,\t]', line, maxsplit=1)]
            if len(parts) < 2 or not parts[0] or parts[0].lower() in ('source', 'старый адрес', 'откуда'):
                continue
            try:
                source, target = self.clean_redirect(*parts)
            except Error as e:
                problems.append('Строка ' + str(n) + ': ' + e.message); continue
            db.execute('INSERT INTO redirects(source,target,created) VALUES(?,?,?) ON CONFLICT(source) DO UPDATE SET target=excluded.target', (source, target, time.time())); added += 1
        self.audit(db, admin, 'seo', 'Импорт перенаправлений', '', str(added) + ' строк')
        return dict(self.h_redirects(db, admin, {}, None), added=added, problems=problems[:20])

    # ---------- Сотрудники ----------
    @read
    def h_staff(self, db, admin, data, upload):
        from .backoffice import ROLES
        last = {r['login']: r['at'] for r in db.execute("SELECT login,max(at) at FROM audit WHERE action='Вход' GROUP BY login")}
        return dict(staff=[dict(login=r['login'], name=r['name'], role=r['role'], active=bool(r['active']), defaultPassword=bool(r['is_default']), created=r['created'], lastLogin=last.get(r['login'])) for r in db.execute('SELECT * FROM admins ORDER BY created')], roles=ROLES, me=admin['login'])

    def h_staff_save(self, db, admin, data, upload):
        from .backoffice import ROLES
        login = text(data, 'login', 40, True).lower()
        if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{2,39}', login):
            raise Error('Логин: латинские буквы, цифры, точка, дефис; от 3 символов.')
        role = data.get('role')
        if role not in ROLES:
            raise Error('Выберите роль.')
        active = data.get('active') is not False; password = data.get('password') or ''
        row = db.execute('SELECT * FROM admins WHERE login=?', (login,)).fetchone()
        if password:
            if not isinstance(password, str) or not 10 <= len(password) <= 128 or password.strip() != password:
                raise Error('Пароль: от 10 до 128 символов, без пробелов в начале и в конце.')
            if password.lower() in {'admin', login, '1234567890', 'qwertyuiop', 'password123'}:
                raise Error('Этот пароль слишком простой.')
        if not row:
            if data.get('create') is not True:
                raise Error('Сотрудник не найден.', 404)
            if not password:
                raise Error('Задайте пароль для нового сотрудника.')
            db.execute('INSERT INTO admins(login,password_hash,is_default,created,role,name,active) VALUES(?,?,0,?,?,?,?)', (login, passwords.encode(password), time.time(), role, text(data, 'name', 80), 1 if active else 0))
            action = 'Новый сотрудник'
        else:
            if data.get('create') is True:
                raise Error('Такой логин уже есть.')
            if login == admin['login'] and (role != 'admin' or not active):
                raise Error('Нельзя снять с себя роль администратора или отключить себя.')
            others = db.execute("SELECT count(*) FROM admins WHERE role='admin' AND active=1 AND login<>?", (login,)).fetchone()[0]
            if row['role'] == 'admin' and (role != 'admin' or not active) and not others:
                raise Error('Должен остаться хотя бы один активный администратор.')
            db.execute('UPDATE admins SET name=?,role=?,active=? WHERE login=?', (text(data, 'name', 80), role, 1 if active else 0, login))
            if password:
                db.execute('UPDATE admins SET password_hash=?,is_default=0 WHERE login=?', (passwords.encode(password), login))
            if password or not active:
                db.execute('DELETE FROM admin_sessions WHERE login=?', (login,))
            action = 'Сотрудник изменён' + (' (новый пароль)' if password else '')
        self.audit(db, admin, 'staff', action, login, ROLES[role] + ('' if active else ', отключён'))
        return self.h_staff(db, admin, {}, None)

    def h_staff_delete(self, db, admin, data, upload):
        login = text(data, 'login', 40, True)
        if login == admin['login']:
            raise Error('Нельзя удалить себя.')
        row = db.execute('SELECT role FROM admins WHERE login=?', (login,)).fetchone()
        if not row:
            raise Error('Сотрудник не найден.', 404)
        if row['role'] == 'admin' and not db.execute("SELECT count(*) FROM admins WHERE role='admin' AND active=1 AND login<>?", (login,)).fetchone()[0]:
            raise Error('Должен остаться хотя бы один администратор.')
        db.execute('DELETE FROM admins WHERE login=?', (login,))
        self.audit(db, admin, 'staff', 'Сотрудник удалён', login)
        return self.h_staff(db, admin, {}, None)

    # ---------- Журнал ----------
    @read
    def h_audit(self, db, admin, data, upload):
        where, args = [], []
        for key in ['login', 'section']:
            if data.get(key):
                where.append(key + '=?'); args.append(data[key])
        sql = (' WHERE ' + ' AND '.join(where)) if where else ''; page = max(1, int(data.get('page') or 1))
        rows = [dict(r) for r in db.execute('SELECT * FROM audit' + sql + ' ORDER BY at DESC LIMIT ? OFFSET ?', args + [100, (page - 1) * 100])]
        return dict(entries=rows, total=db.execute('SELECT count(*) FROM audit' + sql, args).fetchone()[0], page=page, pageSize=100,
                    logins=[r[0] for r in db.execute('SELECT DISTINCT login FROM audit ORDER BY login')])

    # ---------- Настройки ----------
    @read
    def h_settings(self, db, admin, data, upload):
        from .backoffice import DEFAULT_SETTINGS
        values = {key: self.setting(db, key) for key in ['store', 'notify_order', 'notify_lead', 'delivery', 'payment', 'mail', 'legal']}
        return dict(settings=values, yookassa=False, mailMode=self.service.mail_config['mode'])

    def h_settings_save(self, db, admin, data, upload):
        store = data.get('store') or {}; delivery = data.get('delivery') or {}; payment = data.get('payment') or {}; mail = data.get('mail') or {}; legal = data.get('legal') or {}
        emails = {}
        for key in ['notify_order', 'notify_lead']:
            values = data.get(key) or []
            if isinstance(values, str):
                values = re.split(r'[\s,;]+', values)
            values = [v for v in values if v]
            if len(values) > 5:
                raise Error('До 5 адресов для уведомлений.')
            emails[key] = [check_email(v) for v in values]
        value = dict(
            store=dict(name=text(store, 'name', 80, True), phone=text(store, 'phone', 40, True), email=text(store, 'email', 254), city=text(store, 'city', 80)),
            delivery=dict(pickup=delivery.get('pickup') is not False, courier=delivery.get('courier') is not False, courier_price=int(number(delivery, 'courier_price', 0, 100000, 0)),
                          free_from=int(number(delivery, 'free_from', 0, 10_000_000, 0)), courier_note=text(delivery, 'courier_note', 300)),
            payment=dict(online=payment.get('online') is not False, on_receipt=payment.get('on_receipt') is not False),
            mail=dict(order_intro=text(mail, 'order_intro', 500, multiline=True)),
            legal=dict(privacy_version=text(legal, 'privacy_version', 20, True), terms_version=text(legal, 'terms_version', 20, True)), **emails)
        if not value['delivery']['pickup'] and not value['delivery']['courier']:
            raise Error('Оставьте хотя бы один способ получения.')
        if not value['payment']['online'] and not value['payment']['on_receipt']:
            raise Error('Оставьте хотя бы один способ оплаты.')
        if value['store']['email']:
            check_email(value['store']['email'])
        for key, item in value.items():
            db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, json.dumps(item, ensure_ascii=False)))
        self.audit(db, admin, 'settings', 'Настройки сохранены')
        self.changed()
        return self.h_settings(db, admin, {}, None)

    # ---------- Картинки ----------
    def h_media_upload(self, db, admin, data, upload):
        result = self.save_media(upload)
        self.audit(db, admin, 'media', 'Загрузка фото', result['url'])
        return result
