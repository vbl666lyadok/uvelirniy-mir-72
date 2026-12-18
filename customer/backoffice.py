"""Back office: staff and roles, audit, settings, media and the public pages driven by the admin.

Data lives next to the banners in .local/customer/content.sqlite3; orders, leads and
customers stay in accounts.sqlite3 (customer/service.py). Section handlers are in
customer/admin_handlers.py.
"""
import hashlib, hmac, io, json, re, sqlite3, threading, time
from contextlib import contextmanager
from html import escape
from pathlib import Path
from urllib.parse import quote
from . import passwords
from .service import Error, digest, token
from .content import today, SESSION_SECONDS, DEFAULT_PASSWORD
from .sanitize import clean_html, text_of
from .admin_handlers import Handlers
from .storefront import Storefront

ROLES = {'admin': 'Администратор', 'manager': 'Менеджер заказов', 'content': 'Контент-менеджер'}
SECTIONS = ['dashboard', 'orders', 'leads', 'customers', 'reports', 'catalog', 'discounts', 'home', 'articles', 'pages', 'salons', 'seo', 'staff', 'audit', 'settings', 'media']
PERMS = {'admin': set(SECTIONS),
         'manager': {'dashboard', 'orders', 'leads', 'customers', 'reports'},
         'content': {'dashboard', 'home', 'articles', 'pages', 'salons', 'catalog', 'discounts', 'seo', 'media'}}
ROUTES = [('/dashboard', 'dashboard'), ('/orders', 'orders'), ('/leads', 'leads'), ('/customers', 'customers'), ('/reports', 'reports'),
          ('/catalog', 'catalog'), ('/categories', 'catalog'), ('/discounts', 'discounts'), ('/home', 'home'), ('/banners', 'home'), ('/upload', 'home'),
          ('/articles', 'articles'), ('/pages', 'pages'), ('/salons', 'salons'), ('/seo', 'seo'), ('/redirects', 'seo'),
          ('/staff', 'staff'), ('/audit', 'audit'), ('/settings', 'settings'), ('/media', 'media')]
SCHEMA = '''
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at REAL NOT NULL,login TEXT NOT NULL,section TEXT NOT NULL,action TEXT NOT NULL,target TEXT NOT NULL DEFAULT '',details TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS audit_at ON audit(at);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS discounts(id TEXT PRIMARY KEY,name TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 0,percent REAL NOT NULL,priority INTEGER NOT NULL DEFAULT 0,scope TEXT NOT NULL DEFAULT '{}',min_price INTEGER,max_price INTEGER,starts TEXT NOT NULL DEFAULT '',ends TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS articles(id TEXT PRIMARY KEY,slug TEXT NOT NULL UNIQUE,type TEXT NOT NULL,title TEXT NOT NULL,kicker TEXT NOT NULL DEFAULT '',lead TEXT NOT NULL DEFAULT '',cover TEXT NOT NULL DEFAULT '',body TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'draft',publish_at TEXT NOT NULL DEFAULT '',period TEXT NOT NULL DEFAULT '',discount_id TEXT NOT NULL DEFAULT '',show_home INTEGER NOT NULL DEFAULT 1,seo_title TEXT NOT NULL DEFAULT '',seo_description TEXT NOT NULL DEFAULT '',position INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS pages(key TEXT PRIMARY KEY,title TEXT NOT NULL DEFAULT '',lede TEXT NOT NULL DEFAULT '',body TEXT NOT NULL DEFAULT '',seo_title TEXT NOT NULL DEFAULT '',seo_description TEXT NOT NULL DEFAULT '',updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS salons(id TEXT PRIMARY KEY,warehouse TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,address TEXT NOT NULL DEFAULT '',phone TEXT NOT NULL DEFAULT '',hours TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',photo TEXT NOT NULL DEFAULT '',pickup INTEGER NOT NULL DEFAULT 1,position INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS products(model_id TEXT PRIMARY KEY,hidden INTEGER NOT NULL DEFAULT 0,labels TEXT NOT NULL DEFAULT '[]',description TEXT NOT NULL DEFAULT '',photos TEXT NOT NULL DEFAULT '[]',extra_photos TEXT NOT NULL DEFAULT '[]',links TEXT NOT NULL DEFAULT '{}',seo_title TEXT NOT NULL DEFAULT '',seo_description TEXT NOT NULL DEFAULT '',updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS groupings(id TEXT PRIMARY KEY,kind TEXT NOT NULL,source TEXT NOT NULL,target TEXT NOT NULL,offers TEXT NOT NULL DEFAULT '[]',name TEXT NOT NULL DEFAULT '',login TEXT NOT NULL,created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS categories(name TEXT PRIMARY KEY,description TEXT NOT NULL DEFAULT '',image TEXT NOT NULL DEFAULT '',seo_title TEXT NOT NULL DEFAULT '',seo_description TEXT NOT NULL DEFAULT '',updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS redirects(source TEXT PRIMARY KEY,target TEXT NOT NULL,hits INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL);
'''
DEFAULT_SETTINGS = {
    'store': {'name': 'Ювелирный мир', 'phone': '+7 963 061 11 11', 'email': 'anna.umir@mail.ru', 'city': 'Тюмень'},
    'notify_order': [], 'notify_lead': [],
    'delivery': {'pickup': True, 'courier': True, 'courier_price': 0, 'free_from': 15000, 'courier_note': 'Время и стоимость доставки согласует менеджер.'},
    'payment': {'online': True, 'on_receipt': True},
    'mail': {'order_intro': 'Спасибо! Менеджер свяжется с вами, подтвердит наличие и время получения.'},
    'legal': {'privacy_version': '2026-11-16', 'terms_version': '2026-12-14'},
    'seo': {'product_title': '{name} — купить в Тюмени | Ювелирный мир', 'product_description': '{name}. {metal}. Цена {price}. Примерка в четырёх салонах Тюмени, самовывоз и доставка.',
            'category_title': '{category} — купить в Тюмени | Ювелирный мир', 'category_description': '{category} в салонах «Ювелирный мир» в Тюмени: {count} украшений с ценами и наличием.',
            'robots': 'User-agent: *\nDisallow: /admin\nDisallow: /api/\nDisallow: /account.html\nDisallow: /checkout.html\nDisallow: /wishlist.html\nSitemap: {site}/sitemap.xml\n'},
    'home': {'blocks': [], 'picks': []},
}
HOME_BLOCKS = [('hero', 'Баннеры'), ('categories', 'Разделы каталога'), ('selection', 'Выбрали для вас'), ('wedding', 'Обручальные кольца'),
               ('occasion', 'Повод — порадовать'), ('news', 'Новости и статьи'), ('salons', 'Салоны'), ('services', 'Забота об украшениях')]
PAGES = [('about', 'О компании'), ('delivery', 'Доставка и самовывоз'), ('payment', 'Оплата и рассрочка'), ('warranty', 'Гарантия и возврат'), ('faq', 'Вопросы и ответы'),
         ('terms', 'Условия заказа'), ('privacy', 'Политика конфиденциальности'), ('legal', 'Правовая информация'), ('certificates', 'Подарочные сертификаты'),
         ('trade-in', 'Золотой обмен'), ('jewelry-spa', 'СПА для украшений'), ('workshop', 'Ювелирная мастерская'), ('celebration', 'Маленькая дата — большой праздник'),
         ('promotions', 'Акции и предложения'), ('reviews', 'Отзывы покупателей')]
SALON_DEFAULTS = {'Ленина, 81': ('Студия обручальных колец', 'salon-lenina-81'), 'Ленина, 83': ('Салон и мастерская', 'salon-lenina-83'),
                  'Республики, 48': ('Флагманский салон · мастерская', 'salon-respubliki-48'), 'Республики, 181': ('Салон и мастерская', 'salon-respubliki-181')}
MEDIA_NAME = re.compile(r'[0-9a-f]{32}\.webp')


class Backoffice(Handlers):
    def __init__(self, content, service, static, root):
        self.content = content; self.service = service; self.static = Path(static); self.root = Path(root)
        self.media = content.directory / 'media' / 'content'; self.media.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = threading.Lock(); self.version = int(time.time()); self.cache = {}; self.local = threading.local()
        with content.db() as db:
            db.executescript(SCHEMA)
            for column, definition in [('role', "TEXT NOT NULL DEFAULT 'admin'"), ('name', "TEXT NOT NULL DEFAULT ''"), ('active', 'INTEGER NOT NULL DEFAULT 1')]:
                if column not in {r[1] for r in db.execute('PRAGMA table_info(admins)')}:
                    db.execute('ALTER TABLE admins ADD COLUMN ' + column + ' ' + definition)
            self.seed(db)
        service.catalog.extra = self.catalog_extra
        service.settings = lambda: self.settings()
        self.storefront = Storefront(service.catalog, self.static, self)

    # ---------- Общие ----------
    @contextmanager
    def reader(self):
        """Чтение базы контента: внутри запроса админки — его же транзакция, иначе отдельное соединение без блокировки записи."""
        current = getattr(self.local, 'db', None)
        if current is not None:
            yield current
            return
        db = sqlite3.connect(self.content.database, timeout=15); db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    def changed(self):
        with self.lock:
            self.version += 1; self.cache = {}
        self.content.changed()

    def setting(self, db, key):
        row = db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        value = json.loads(row[0]) if row else None
        base = DEFAULT_SETTINGS.get(key)
        if isinstance(base, dict):
            return {**base, **(value or {})}
        return value if value is not None else base

    def settings(self):
        with self.lock:
            if 'settings' in self.cache:
                return self.cache['settings']
        with self.reader() as db:
            value = {key: self.setting(db, key) for key in DEFAULT_SETTINGS}
        with self.lock:
            self.cache['settings'] = value
        return value

    def audit(self, db, admin, section, action, target='', details=''):
        db.execute('INSERT INTO audit(at,login,section,action,target,details) VALUES(?,?,?,?,?,?)', (time.time(), admin['login'], section, action, str(target)[:200], str(details)[:2000]))

    def seed(self, db):
        if not db.execute("SELECT 1 FROM meta WHERE key='backoffice-seeded'").fetchone():
            news = self.root / 'content/news.json'
            if news.exists():
                for n, item in enumerate(json.loads(news.read_text())['items']):
                    body = ''.join(self.block_html(b) for b in item['blocks'])
                    now = time.time() - n
                    db.execute('INSERT OR IGNORE INTO articles(id,slug,type,title,kicker,cover,body,status,show_home,position,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                               (token()[:16], item['slug'], item['type'], item['title'], item.get('kicker', ''), item.get('cover', ''), clean_html(body), 'published', 1, n, now, now))
            db.execute("INSERT INTO meta VALUES('backoffice-seeded','1')")

    @staticmethod
    def block_html(b):
        if b['type'] == 'img':
            return '<figure><img src="' + escape(b['src']) + '" alt=""></figure>'
        tag = {'h': 'h2', 'li': 'li'}.get(b['type'], 'p')
        html = '<' + tag + '>' + escape(b['text']) + '</' + tag + '>'
        return '<ul>' + html + '</ul>' if tag == 'li' else html

    def seed_salons(self, db):
        if db.execute('SELECT 1 FROM salons').fetchone():
            return
        self.service.catalog.refresh()
        for n, row in enumerate(self.service.catalog.salon_rows):
            addr = row.get('addr', ''); street = 'Ленина, 81' if 'бручальн' in addr else ((row.get('aliases') or [''])[0] or re.sub(r'/\d+$', '', addr))
            role, photo = SALON_DEFAULTS.get(street, ('Салон', ''))
            db.execute('INSERT INTO salons(id,warehouse,name,address,phone,hours,note,photo,pickup,position,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (row.get('sourceId') or token()[:16], addr, street, 'Тюмень, ' + street, '+7 963 061 11 11', 'Пн–Сб 10:00–20:00', role, ('/assets/editorial/' + photo + '.webp') if photo else '', 1, n, time.time()))

    # ---------- Каталог: ручные правки и скидки ----------
    def catalog_extra(self):
        with self.lock:
            if 'extra' in self.cache:
                return self.cache['extra']
        with self.reader() as db:
            value = (self.version, self.overrides(db), self.live_rules(db))
        with self.lock:
            self.cache['extra'] = value
        return value

    def overrides(self, db):
        merges, moves, models = {}, {}, []
        for r in db.execute('SELECT * FROM groupings ORDER BY created'):
            if r['kind'] == 'merge':
                merges[r['source']] = r['target']
            else:
                models.append({'id': r['target'], 'from': r['source'], 'n': r['name']})
                for offer in json.loads(r['offers']):
                    moves[offer] = r['target']
        hidden = [r[0] for r in db.execute('SELECT model_id FROM products WHERE hidden=1')]
        return {'merges': merges, 'moves': moves, 'models': models, 'hidden': hidden}

    def live_rules(self, db, day=None):
        day = day or today(); out = []
        for r in db.execute('SELECT * FROM discounts WHERE active=1 ORDER BY priority, created'):
            if (r['starts'] and r['starts'] > day) or (r['ends'] and r['ends'] < day):
                continue
            out.append(self.rule(r))
        return out

    @staticmethod
    def rule(r):
        return {'id': r['id'], 'name': r['name'], 'percent': r['percent'], 'priority': r['priority'], 'when': json.loads(r['scope']), 'min': r['min_price'], 'max': r['max_price']}

    # ---------- Вход и права ----------
    def session(self, db, cookie):
        return db.execute('SELECT a.login,a.name,a.role,a.is_default,s.csrf FROM admin_sessions s JOIN admins a ON a.login=s.login WHERE s.digest=? AND s.expires>? AND a.active=1',
                          (digest(cookie), time.time())).fetchone() if cookie else None

    def me(self, admin):
        if not admin:
            return None
        perms = sorted(PERMS.get(admin['role'], set()))
        return dict(login=admin['login'], name=admin['name'] or admin['login'], role=admin['role'], roleName=ROLES.get(admin['role'], admin['role']), defaultPassword=bool(admin['is_default']), perms=perms)

    def request(self, method, path, data, cookie, csrf, ip, upload=None):
        try:
            with self.content.db() as db:
                self.local.db = db
                try:
                    return self.dispatch(db, method, path, data, cookie, csrf, ip, upload)
                except Error as e:
                    self.changed()  # правка могла не сохраниться: сбрасываем всё, что успели закешировать
                    return e.status, {'error': e.message}, None
        except Exception:
            self.changed()
            raise
        finally:
            self.local.db = None

    def dispatch(self, db, method, path, data, cookie, csrf, ip, upload):
        admin = self.session(db, cookie)
        if method == 'GET' and path == '/me':
            return 200, dict(admin=self.me(admin), csrf=admin['csrf'] if admin else None), None
        if method == 'POST' and path == '/login':
            login = data.get('login') if isinstance(data.get('login'), str) else ''
            row = db.execute('SELECT active FROM admins WHERE login=?', (login.strip().lower(),)).fetchone()
            status, result, session = self.content.dispatch(db, method, path, data, cookie, csrf, ip, upload)
            if status == 200 and row and not row['active']:
                db.execute('DELETE FROM admin_sessions WHERE login=?', (login.strip().lower(),))
                raise Error('Учётная запись отключена. Обратитесь к администратору.', 403)
            if status == 200:
                fresh = self.session(db, session)
                self.audit(db, fresh, 'staff', 'Вход')
                return 200, dict(admin=self.me(fresh), csrf=fresh['csrf']), session
            return status, result, session
        if not admin:
            raise Error('Войдите в админ-панель.', 401)
        if method == 'POST' and not hmac.compare_digest(admin['csrf'], csrf or ''):
            raise Error('Сессия устарела. Обновите страницу.', 403)
        if path in ['/logout', '/password']:
            status, result, session = self.content.dispatch(db, method, path, data, cookie, csrf, ip, upload)
            if path == '/password' and status == 200:
                self.audit(db, admin, 'staff', 'Смена своего пароля')
                result = dict(admin=self.me(self.session(db, cookie)))
            return status, result, session
        section = next((name for prefix, name in ROUTES if path == prefix or path.startswith(prefix + '/') or path.startswith(prefix + '?')), None)
        if not section:
            raise Error('Раздел не найден.', 404)
        if section not in PERMS.get(admin['role'], set()) and not (section == 'media' and PERMS.get(admin['role'], set()) & {'home', 'articles', 'pages', 'salons', 'catalog'}):
            raise Error('Нет доступа к этому разделу. Обратитесь к администратору.', 403)
        if section == 'home' and (path.startswith('/banners') or path == '/upload'):
            status, result, session = self.content.dispatch(db, method, path, data, cookie, csrf, ip, upload)
            if method == 'POST' and status == 200:
                self.audit(db, admin, 'home', {'/banners/save': 'Сохранение баннера', '/banners/delete': 'Удаление баннера', '/banners/order': 'Порядок баннеров', '/upload': 'Загрузка фото баннера'}.get(path, path), (data or {}).get('id', '') if isinstance(data, dict) else '')
                self.changed()
            return status, result, session
        handler = getattr(self, 'h_' + path.strip('/').replace('/', '_').replace('-', '_'), None)
        if not handler:
            raise Error('Действие не найдено.', 404)
        if method == 'GET' and not getattr(handler, 'read', False):
            raise Error('Действие не найдено.', 404)
        if method == 'POST' and getattr(handler, 'read', False):
            raise Error('Действие не найдено.', 404)
        return 200, handler(db, admin, data if method == 'POST' else data, upload), None

    # ---------- Картинки для статей, страниц, салонов и карточек ----------
    def save_media(self, raw):
        from PIL import Image, ImageOps
        if not raw:
            raise Error('Файл пустой.')
        Image.MAX_IMAGE_PIXELS = 60_000_000
        try:
            with Image.open(io.BytesIO(raw)) as source:
                if source.format not in ['JPEG', 'PNG', 'WEBP']:
                    raise Error('Загрузите фото в формате JPG, PNG или WebP.', 415)
                source.load(); picture = ImageOps.exif_transpose(source)
                if picture.mode in ('RGBA', 'LA', 'P'):
                    picture = picture.convert('RGBA'); back = Image.new('RGB', picture.size, 'white'); back.paste(picture, mask=picture.split()[-1]); picture = back
                picture = picture.convert('RGB')
        except Error:
            raise
        except (Image.DecompressionBombError, OSError, ValueError, SyntaxError):
            raise Error('Не удалось прочитать фото. Загрузите JPG, PNG или WebP.', 415)
        if picture.width < 300:
            raise Error('Фото слишком маленькое: нужно не меньше 300 px по ширине.')
        picture.thumbnail((1800, 1800), Image.LANCZOS)
        out = io.BytesIO(); picture.save(out, 'WEBP', quality=84, method=5); body = out.getvalue()
        name = hashlib.sha256(body).hexdigest()[:32] + '.webp'
        (self.media / name).write_bytes(body)
        return dict(url='/media/content/' + name, width=picture.width, height=picture.height)

    def media_file(self, name):
        if not MEDIA_NAME.fullmatch(name):
            return None
        target = self.media / name
        return target if target.is_file() else None

    # ---------- Публичные страницы ----------
    def cached(self, key, build):
        with self.lock:
            if key in self.cache:
                return self.cache[key]
        value = build()
        with self.lock:
            self.cache[key] = value
        return value

    def site_config(self):
        return self.cached('site-config', self.build_site_config)

    def build_site_config(self):
        settings = self.settings(); version, overrides, rules = self.catalog_extra()
        with self.reader() as db:
            labels, info = {}, {}
            for r in db.execute('SELECT * FROM products'):
                tags = json.loads(r['labels'])
                if tags:
                    labels[r['model_id']] = tags
                extra = {k: v for k, v in dict(description=r['description'], photos=json.loads(r['photos']), extraPhotos=json.loads(r['extra_photos']), links=json.loads(r['links'])).items() if v}
                if extra:
                    info[r['model_id']] = extra
            salons = [dict(warehouse=r['warehouse'], name=r['name'], address=r['address'], phone=r['phone'], hours=r['hours'], pickup=bool(r['pickup'])) for r in db.execute('SELECT * FROM salons ORDER BY position')]
            categories = {r['name']: dict(description=r['description'], image=r['image']) for r in db.execute('SELECT * FROM categories') if r['description'] or r['image']}
        public = dict(store=settings['store'], delivery=settings['delivery'], payment=settings['payment'], legal=settings['legal'])
        site = dict(version=version, settings=public, discounts=rules, labels=labels, products=info, salons=salons, categories=categories, picks=settings['home'].get('picks', []), overrides=overrides)
        script = (self.static / 'site-config.js').read_text() if (self.static / 'site-config.js').exists() else ''
        return ('/* Настройки витрины из админ-панели. Формируется сервером. */\nwindow.UM_SITE = ' + json.dumps(site, ensure_ascii=False, separators=(',', ':')) + ';\n' + script).encode()

    def shell(self, title, description, main, robots=''):
        index = (self.static / 'index.html').read_text()
        prefix = index[:index.index('<main id="main">')]; suffix = index[index.index('<footer class="foot">'):]
        prefix = re.sub(r'<title>.*?</title>', '<title>' + escape(title) + '</title>', prefix, flags=re.S)
        prefix = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="' + escape(description) + '">' + ('\n<meta name="robots" content="' + robots + '">' if robots else ''), prefix)
        suffix = re.sub(r'<script src="hero-slider\.js[^"]*"></script>\s*', '', suffix)
        return prefix + main + suffix

    def published(self, db, kind=None):
        day = today(); sql = "SELECT * FROM articles WHERE status='published' AND (publish_at='' OR publish_at<=?)" + (' AND type=?' if kind else '') + ' ORDER BY CASE WHEN publish_at="" THEN 1 ELSE 0 END, publish_at DESC, position, created DESC'
        return [dict(r) for r in db.execute(sql, (day, kind) if kind else (day,))]

    @staticmethod
    def lead(article):
        if article.get('lead'):
            return article['lead']
        text = text_of(article.get('body', ''))
        if len(text) <= 200:
            return text
        cut = text[:200]; end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
        return cut[:end + 1] if end > 80 else cut.rsplit(' ', 1)[0] + '…'

    def card(self, a):
        arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>'
        label = {'blog': 'Статья', 'promo': 'Акция'}.get(a['type'], 'Новость')
        image = '<img src="' + escape(a['cover']) + '" alt="" width="640" height="480" loading="lazy">' if a['cover'] else ''
        return ('<article class="news-card"><a href="/news-' + escape(a['slug']) + '.html">' + image + '<p class="kicker">' + label + (' · ' + escape(a['kicker']) if a['kicker'] else '') + '</p><h3>' + escape(a['title']) + '</h3><p>' + escape(self.lead(a)) + '</p><span class="news-card__more">Читать ' + arrow + '</span></a></article>')

    def crumbs(self, *items):
        parts = ['<a href="/">Главная</a>']
        for href, label in items:
            parts.append('<span aria-hidden="true">/</span>' + ('<a href="' + href + '">' + escape(label) + '</a>' if href else '<span aria-current="page">' + escape(label) + '</span>'))
        return '<nav class="crumbs" aria-label="Хлебные крошки">' + ''.join(parts) + '</nav>'

    def news_page(self):
        def build():
            with self.reader() as db:
                items = self.published(db)
            groups = [('news', 'Новости', [a for a in items if a['type'] == 'news']), ('promo', 'Акции', [a for a in items if a['type'] == 'promo']), ('blog', 'Статьи', [a for a in items if a['type'] == 'blog'])]
            groups = [g for g in groups if g[2]]
            main = ('<main id="main" class="shell news-page">' + self.crumbs((None, 'Новости и статьи')) +
                    '<header class="news-head"><p class="kicker">Ювелирный мир</p><h1 class="d1">Новости и статьи</h1><p class="lede">Акции, услуги салонов и советы по выбору украшений.</p>' +
                    '<nav class="news-jump" aria-label="Разделы">' + ''.join('<a href="#' + key + '">' + title + '</a>' for key, title, _ in groups) + '</nav></header>' +
                    ''.join('<section class="news-section" id="' + key + '"><h2 class="d2">' + title + '</h2><div class="news-grid">' + ''.join(map(self.card, rows)) + '</div></section>' for key, title, rows in groups) + '</main>')
            return self.shell('Новости и статьи — Ювелирный мир', 'Новости, акции и советы сети ювелирных салонов «Ювелирный мир» в Тюмени.', main).encode()
        return self.cached('news', build)

    def article_page(self, slug):
        def build():
            with self.reader() as db:
                items = self.published(db)
            a = next((x for x in items if x['slug'] == slug), None)
            if not a:
                return None
            arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>'
            label = {'blog': 'Статья', 'promo': 'Акция'}.get(a['type'], 'Новость')
            cover = '<img class="news-article__cover" src="' + escape(a['cover']) + '" alt="" width="1600" height="1000">' if a['cover'] else ''
            period = '<p class="news-article__period">' + escape(a['period']) + '</p>' if a['period'] else ''
            others = [x for x in items if x['slug'] != slug][:3]
            main = ('<main id="main" class="shell news-article">' + self.crumbs(('/news.html', 'Новости и статьи'), (None, a['title'])) +
                    '<article><header class="news-article__head"><p class="kicker">' + label + (' · ' + escape(a['kicker']) if a['kicker'] else '') + '</p><h1 class="d1">' + escape(a['title']) + '</h1>' + period + '</header>' + cover +
                    '<div class="news-article__body">' + a['body'] + '</div><footer class="info-actions"><a class="btn btn--ink" href="/catalog/">Выбрать украшение ' + arrow + '</a><a class="btn btn--line" href="/news.html">Все новости и статьи</a></footer></article>' +
                    ('<section class="news-section"><h2 class="d2">Другие материалы</h2><div class="news-grid">' + ''.join(map(self.card, others)) + '</div></section>' if others else '') + '</main>')
            title = a['seo_title'] or a['title'] + ' — Ювелирный мир'
            return self.shell(title, a['seo_description'] or self.lead(a)[:160], main).encode()
        return self.cached('article:' + slug, build)

    def index_page(self, banners_html):
        """Главная: баннеры (Content), блок новостей, порядок и видимость блоков из админки."""
        settings = self.settings(); key = ('index', hashlib.sha256(banners_html).hexdigest())

        def build():
            text = banners_html.decode()
            with self.reader() as db:
                items = [a for a in self.published(db) if a['show_home']][:3]
            arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#i-arrow"/></svg>'
            block = ('<section class="sec shell home-news" id="news" data-home="news"><div class="sec__head"><div><p class="kicker">Новости и статьи</p><h2 class="d2">Что нового в салонах</h2></div><a class="more" href="/news.html">Все материалы ' + arrow + '</a></div><div class="news-grid">' + ''.join(map(self.card, items)) + '</div></section>') if items else ''
            text = re.sub(r'<!--um-news-->.*?<!--/um-news-->', lambda _: '<!--um-news-->' + block + '<!--/um-news-->', text, flags=re.S)
            blocks = settings['home'].get('blocks') or []
            found = list(re.finditer(r'<!--home:(\w+)-->.*?<!--/home:\1-->', text, flags=re.S))
            if blocks and found:
                parts = {m.group(1): m.group(0) for m in found}
                visible = {b.get('key'): b.get('visible', True) for b in blocks}
                order = [b.get('key') for b in blocks if b.get('key') in parts] + [k for k in parts if k not in visible]
                sequence = '\n'.join(parts[k] for k in order if visible.get(k, True))
                text = text[:found[0].start()] + sequence + text[found[-1].end():]
            return text.encode()
        return self.cached(key, build)

    def info_page(self, name, source):
        """Информационная страница: если текст изменён в админке, подменяем содержимое статьи."""
        def build():
            with self.reader() as db:
                row = db.execute('SELECT * FROM pages WHERE key=?', (name,)).fetchone()
                salons = [dict(r) for r in db.execute('SELECT * FROM salons ORDER BY position')] if name == 'salons' else []
            text = source.decode()
            if row:
                start = text.find('<article class="info-content">'); end = text.rfind('</article>', 0, text.find('</main>'))
                if start >= 0 and end > start:
                    kicker = re.search(r'<p class="kicker">(.*?)</p>', text[start:end], flags=re.S)
                    hero = '<header class="info-hero">' + (kicker.group(0) if kicker else '') + '<h1 class="d1">' + escape(row['title']) + '</h1>' + ('<p class="lede">' + escape(row['lede']) + '</p>' if row['lede'] else '') + '</header>'
                    text = text[:start] + '<article class="info-content">' + hero + '<section class="info-section info-rich">' + row['body'] + '</section>' + text[end:]
                if row['seo_title'] or row['title']:
                    text = re.sub(r'<title>.*?</title>', '<title>' + escape(row['seo_title'] or row['title'] + ' — Ювелирный мир') + '</title>', text, count=1, flags=re.S)
                if row['seo_description'] or row['lede']:
                    text = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="' + escape(row['seo_description'] or row['lede']) + '">', text, count=1)
            if salons and not row:
                cards = ''.join('<article class="info-salon">' + ('<img src="' + escape(s['photo']) + '" alt="Салон «Ювелирный мир»: ' + escape(s['name']) + '" width="1200" height="1600" loading="lazy">' if s['photo'] else '') +
                                '<div class="info-salon__body"><p class="info-salon__role">' + escape(s['note']) + '</p><h2>' + escape(s['name']) + '</h2><p>' + escape(s['address']) + '</p><p>' + escape(s['hours']) + '</p><p><a href="tel:' + escape(re.sub(r'[^\d+]', '', s['phone'])) + '">' + escape(s['phone']) + '</a></p></div></article>' for s in salons)
                text = re.sub(r'<div class="info-salons">.*?</div>(?=</section>)', lambda _: '<div class="info-salons">' + cards + '</div>', text, count=1, flags=re.S)
            return text.encode()
        return self.cached(('page', name, hashlib.sha256(source).hexdigest()[:16]), build)

    def seo_head(self, path, query, source):
        """Совместимость: старые адреса product.html?id= и catalog.html?c=."""
        if path == '/product.html' and query.get('id'):
            product = self.service.catalog.product(query['id'])
            if product and not product.get('hidden'):
                return self.seo_product(product, source.decode()).encode()
        elif path == '/catalog.html' and query.get('c') and not query.get('q'):
            return self.seo_category(query['c'], source.decode()).encode()
        return source

    def product_links(self, model):
        with self.reader() as db:
            row = db.execute('SELECT links FROM products WHERE model_id=?', (model,)).fetchone()
        return json.loads(row['links']) if row and row['links'] else {}

    @staticmethod
    def head_tags(text, title=None, description=None, extra=''):
        if title:
            text = re.sub(r'<title>.*?</title>', lambda _: '<title>' + escape(title) + '</title>', text, count=1, flags=re.S)
        if description:
            text = re.sub(r'<meta name="description" content="[^"]*">', lambda _: '<meta name="description" content="' + escape(description) + '">', text, count=1)
        return text.replace('</head>', extra + '</head>', 1) if extra else text

    def seo_product(self, product, text):
        """Заголовок, описание, канонический адрес и разметка Product для поисковиков — в HTML, а не только в браузере."""
        settings = self.settings()['seo']; row_price = self.storefront.data()['by_id'].get(product['id'], {})
        price = row_price.get('price', product.get('p') or 0)
        with self.reader() as db:
            row = db.execute('SELECT seo_title,seo_description FROM products WHERE model_id=?', (product['id'],)).fetchone()
        fields = dict(name=product['n'], metal=product.get('m', ''), price=f"{int(price):,} ₽".replace(',', ' '), article=product.get('art', ''), category=product.get('c', ''))
        title = (row and row['seo_title']) or settings['product_title'].format_map(Default(fields))
        description = (row and row['seo_description']) or settings['product_description'].format_map(Default(fields))
        base = self.service.url; url = base + self.service.catalog.paths.get(product['id'], '')
        image = product['img'] if product['img'].startswith('assets/') else 'assets/products/' + product['img']
        ld = {'@context': 'https://schema.org', '@type': 'Product', 'name': product['n'], 'image': [base + '/' + quote(image)], 'sku': product.get('art', ''), 'category': product.get('c', ''),
              'offers': {'@type': 'Offer', 'url': url, 'priceCurrency': 'RUB', 'price': price, 'availability': 'https://schema.org/' + ('InStock' if row_price.get('stock') else 'OutOfStock')}}
        extra = '<link rel="canonical" href="' + escape(url) + '">\n<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace('</', '<\\/') + '</script>\n'
        return self.head_tags(text, title, description, extra)

    def seo_category(self, name, text, search=False):
        settings = self.settings()['seo']; count = sum(1 for r in self.storefront.data()['rows'] if r['c'] == name) if name else 0
        title = description = None
        if count and not search:
            with self.reader() as db:
                row = db.execute('SELECT seo_title,seo_description FROM categories WHERE name=?', (name,)).fetchone()
            fields = dict(category=name, count=count)
            title = (row and row['seo_title']) or settings['category_title'].format_map(Default(fields))
            description = (row and row['seo_description']) or settings['category_description'].format_map(Default(fields))
        canonical = self.service.url + (self.storefront.category_url(name) if count else '/catalog/')
        return self.head_tags(text, title, description, '<link rel="canonical" href="' + escape(canonical) + '">\n')

    def catalog_page(self, query, category):
        text = self.seo_category(category, (self.static / 'catalog.html').read_text(), search=bool((query.get('q') or [''])[0].strip()))
        return self.storefront.inject(text, self.storefront.catalog_boot(query, category))

    def product_page(self, product, variant=''):
        text = self.seo_product(product, (self.static / 'product.html').read_text())
        return self.storefront.inject(text, self.storefront.product_boot(product, variant))

    def missing_product_page(self):
        text = self.head_tags((self.static / 'product.html').read_text(), 'Украшение не найдено — Ювелирный мир', None, '<meta name="robots" content="noindex">\n')
        return self.storefront.inject(text, self.storefront.boot(dict(kind='product', product='')))

    def robots(self):
        return self.settings()['seo']['robots'].replace('{site}', self.service.url).encode()

    def sitemap(self):
        def build():
            base = self.service.url; catalog = self.service.catalog; urls = [base + '/', base + '/catalog/', base + '/news.html']
            urls += [base + '/' + key + '.html' for key, _ in PAGES] + [base + '/salons.html']
            for name in sorted({p.get('c') for p in catalog.all_products() if p.get('c') and not p.get('hidden')}):
                urls.append(base + self.storefront.category_url(name))
            with self.reader() as db:
                urls += [base + '/news-' + quote(a['slug']) + '.html' for a in self.published(db)]
            urls += [base + catalog.paths[p['id']] for p in catalog.all_products() if not p.get('hidden') and p['id'] in catalog.paths]
            body = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join('<url><loc>' + escape(u) + '</loc></url>\n' for u in dict.fromkeys(urls)) + '</urlset>\n'
            return body.encode()
        self.service.catalog.refresh()
        return self.cached(('sitemap', self.service.catalog.stamp), build)

    def redirect(self, path):
        key = path if path.endswith('/') or '.' in path.rsplit('/', 1)[-1] else path + '/'
        with self.content.db() as db:
            row = db.execute('SELECT target FROM redirects WHERE source IN (?,?)', (path, key)).fetchone()
            if row:
                db.execute('UPDATE redirects SET hits=hits+1 WHERE source IN (?,?)', (path, key))
                return row[0]
        return None


class Default(dict):
    def __missing__(self, key):
        return ''
