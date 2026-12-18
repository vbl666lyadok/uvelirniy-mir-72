"""Authenticated, bounded CommerceML transport over WSGI.

This service stages and validates files. It does NOT publish inventory to the shop.
Run one Waitress process per data directory (file mutations use an in-process lock).
"""
import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import threading
import time
from contextlib import contextmanager
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qs
from ..catalog_parts import PART, series
from .parser import InvalidExchange, safe_name, parse_xml, MAX_XML

COOKIE = 'UM1CSESSION'
CHUNK_LIMIT = 2 * 1024 * 1024
# Waitress rejects Content-Length >= max_request_body_size; the protocol limit
# is inclusive. Allow that last byte in the transport, then enforce it in App.
SERVER_BODY_LIMIT = CHUNK_LIMIT + 1
FILE_LIMIT = 64 * 1024 * 1024
SESSION_LIMIT = 256 * 1024 * 1024
TOTAL_LIMIT = 1024 * 1024 * 1024
SESSION_TTL = 6 * 60 * 60
RETENTION = 14 * 24 * 60 * 60
PUBLIC = Path(__file__).resolve().parents[2] / 'preview'
ENDPOINTS = {'/1c-exchange', '/1c_exchange.php', '/bitrix/admin/1c_exchange.php'}
LOG = logging.getLogger('um.exchange')


def private_path(path):
    path = Path(path).resolve()
    if path == PUBLIC or PUBLIC in path.parents:
        raise InvalidExchange('Файлы обмена и доступы должны находиться вне preview')
    return path


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + '.tmp')
    with open(temporary, 'w', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.flush(); os.fsync(output.fileno())
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


class Store:
    def __init__(self, directory, production=False):
        self.production = production
        self.root = private_path(directory)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)
        self.lock = threading.RLock()
        self.database = self.root / 'exchange.sqlite3'
        with self.connect() as db:
            db.executescript('''
              CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL,
                created REAL NOT NULL, expires REAL NOT NULL, initialized INTEGER DEFAULT 0);
              CREATE TABLE IF NOT EXISTS publication_jobs (
                session_id TEXT PRIMARY KEY, status TEXT NOT NULL, created REAL NOT NULL, result TEXT);
              CREATE TABLE IF NOT EXISTS files (
                session_id TEXT NOT NULL, name TEXT NOT NULL, size INTEGER NOT NULL,
                digest TEXT, status TEXT NOT NULL DEFAULT 'received', summary TEXT,
                PRIMARY KEY(session_id,name));
            ''')
        os.chmod(self.database, 0o600)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.database, timeout=30)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def cleanup(self, now=None):
        """Keep expired sessions for local inspection for fourteen days."""
        now = time.time() if now is None else now
        with self.lock, self.connect() as db:
            rows = db.execute("SELECT id FROM sessions WHERE created < ? AND id NOT IN (SELECT session_id FROM publication_jobs WHERE status IN ('queued','running'))", (now-RETENTION,)).fetchall()
            if self.production:
                total=db.execute('SELECT COALESCE(SUM(size),0) FROM files').fetchone()[0]
                if total>12*1024**3:
                    # Transport copies of successfully published snapshots are disposable.
                    # Keep the newest two; immutable public photos and model state are elsewhere.
                    finished=db.execute("SELECT s.id,COALESCE(SUM(f.size),0) AS bytes FROM sessions s JOIN publication_jobs j ON j.session_id=s.id LEFT JOIN files f ON f.session_id=s.id WHERE j.status='published' GROUP BY s.id ORDER BY s.created DESC").fetchall()
                    selected={row['id'] for row in rows}
                    for row in reversed(finished[2:]):
                        if total<=8*1024**3:break
                        if row['id'] not in selected: rows.append(row);selected.add(row['id'])
                        total-=row['bytes']
            for row in rows:
                for folder in ('uploads', 'reports'):
                    shutil.rmtree(self.root / folder / row['id'], ignore_errors=True)
                db.execute('DELETE FROM files WHERE session_id=?', (row['id'],))
                db.execute('DELETE FROM sessions WHERE id=?', (row['id'],))
            return len(rows)

    def create_session(self):
        with self.lock:
            self.cleanup()
            with self.connect() as db:
                count = db.execute('SELECT COUNT(*) FROM sessions WHERE expires>?', (time.time(),)).fetchone()[0]
                if count >= 100:
                    raise InvalidExchange('Слишком много активных сеансов обмена')
                identity, token = secrets.token_hex(16), secrets.token_urlsafe(32)
                now = time.time()
                db.execute('INSERT INTO sessions(id,token_hash,created,expires) VALUES(?,?,?,?)',
                           (identity, hashlib.sha256(token.encode()).hexdigest(), now, now+SESSION_TTL))
                (self.root / 'uploads' / identity).mkdir(parents=True, mode=0o700)
            return token

    def session(self, token):
        if not token or len(token) > 128:
            return None
        with self.connect() as db:
            row = db.execute('SELECT * FROM sessions WHERE token_hash=? AND expires>?',
                             (hashlib.sha256(token.encode()).hexdigest(), time.time())).fetchone()
            return dict(row) if row else None

    def initialize(self, session):
        with self.lock, self.connect() as db:
            db.execute('UPDATE sessions SET initialized=1 WHERE id=?', (session['id'],))

    def target(self, identity, name):
        base = (self.root / 'uploads' / identity).resolve()
        target = (base / safe_name(name)).resolve()
        if base not in target.parents:
            raise InvalidExchange('Недопустимый путь файла')
        return target

    def receive(self, session, name, data):
        if not data or len(data) > CHUNK_LIMIT:
            raise InvalidExchange('Пустая часть файла или превышен file_limit')
        name = safe_name(name)
        with self.lock, self.connect() as db:
            identity = session['id']
            if db.execute('SELECT 1 FROM publication_jobs WHERE session_id=?', (identity,)).fetchone():
                raise InvalidExchange('Пакет уже закрыт для публикации; начните новый сеанс')
            row = db.execute('SELECT * FROM files WHERE session_id=? AND name=?', (identity,name)).fetchone()
            if row and row['status'] == 'validated':
                raise InvalidExchange('Файл уже проверен; для новой выгрузки начните новый сеанс checkauth')
            old = row['size'] if row else 0
            count = db.execute('SELECT COUNT(*) FROM files WHERE session_id=?', (identity,)).fetchone()[0]
            if not row and count >= (150000 if self.production else 5000):
                raise InvalidExchange('Слишком много файлов в сеансе')
            total = db.execute('SELECT COALESCE(SUM(size),0) FROM files').fetchone()[0]
            session_total = db.execute('SELECT COALESCE(SUM(size),0) FROM files WHERE session_id=?', (identity,)).fetchone()[0]
            limit = MAX_XML if name.lower().endswith('.xml') else FILE_LIMIT
            if old+len(data)>limit or session_total+len(data)>(48*1024**3 if self.production else SESSION_LIMIT) or total+len(data)>(128*1024**3 if self.production else TOTAL_LIMIT):
                raise InvalidExchange('Превышен лимит файла / сеанса / хранилища')
            target = self.target(identity, name)
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                with open(target, 'a+b') as output:
                    # Recover an interrupted write not committed in SQLite.
                    output.truncate(old); output.seek(old)
                    output.write(data); output.flush(); os.fsync(output.fileno())
                os.chmod(target, 0o600)
                db.execute('INSERT INTO files(session_id,name,size,status) VALUES(?,?,?,?) '
                           'ON CONFLICT(session_id,name) DO UPDATE SET size=excluded.size,status=excluded.status,digest=NULL,summary=NULL',
                           (identity,name,old+len(data),'received'))
            except Exception:
                if target.exists():
                    with open(target, 'r+b') as output:
                        output.truncate(old)
                raise

    def import_file(self, session, name):
        name = safe_name(name)
        if not name.lower().endswith('.xml'):
            raise InvalidExchange('mode=import принимает только XML; фото сохраняются на этапе file')
        with self.lock, self.connect() as db:
            row = db.execute('SELECT * FROM files WHERE session_id=? AND name=?', (session['id'],name)).fetchone()
            if not row:
                raise InvalidExchange('Файл не загружен в этом сеансе')
            target = self.target(session['id'], name)
            if not target.is_file() or target.stat().st_size != row['size']:
                raise InvalidExchange('Файл повреждён или загружен не полностью')
            data = target.read_bytes(); digest = hashlib.sha256(data).hexdigest()
            if row['status'] == 'validated' and row['digest'] == digest:
                return json.loads(row['summary'])
            report = parse_xml(data)
            missing = []
            for catalog in report['catalogs']:
                for product in catalog['records']:
                    for image in product['images']:
                        # References are never fetched from URLs or read outside this session.
                        try:
                            found = self.target(session['id'], image).is_file()
                        except InvalidExchange:
                            found = False
                        if not found:
                            missing.append(image)
            if missing:
                report['warnings'].append('Фотографии ещё не получены или ссылка не локальная: '+str(len(missing)))
                report['missingImages'] = missing
            summary = {'filename': name, 'sha256': digest, **report['counts'],
                       'published': False, 'warnings': report['warnings']}
            report.update({'filename': name, 'sha256': digest})
            report_name = hashlib.sha256(name.encode()).hexdigest()[:20] + '.json'
            atomic_json(self.root / 'reports' / session['id'] / report_name, report)
            db.execute('UPDATE files SET digest=?,status=?,summary=? WHERE session_id=? AND name=?',
                       (digest,'validated',json.dumps(summary,ensure_ascii=False),session['id'],name))
            LOG.info('Validated session=%s products=%d offers=%d',session['id'],report['counts']['products'],report['counts']['offers'])
            return summary

    def enqueue(self, session, required=False):
        """Numbered series stay writable until the sender's completion signal."""
        with self.lock, self.connect() as db:
            old=db.execute('SELECT status FROM publication_jobs WHERE session_id=?',(session['id'],)).fetchone()
            if old: return old['status']
            rows=db.execute("SELECT * FROM files WHERE session_id=? AND lower(name) LIKE '%.xml'",(session['id'],)).fetchall()
            paths = [Path(r['name']) for r in rows]
            # Receiving the first pair is not evidence that a numbered export ended.
            if not required and any(PART.fullmatch(p.name) and PART.fullmatch(p.name)[2] for p in paths):
                return 'waiting'
            try:
                series(paths)
                if not all(r['status'] == 'validated' for r in rows):
                    raise ValueError('Найдены непроверенные XML')
            except ValueError as error:
                if required:
                    raise InvalidExchange('Пакет не завершён: ' + str(error)) from error
                return 'waiting'
            db.execute("INSERT INTO publication_jobs(session_id,status,created) VALUES(?,'queued',?)",(session['id'],time.time()))
            return 'queued'

    def status(self):
        with self.lock, self.connect() as db:
            rows = db.execute('SELECT s.id,s.created,s.expires,f.name,f.size,f.status,f.summary '
                              'FROM sessions s LEFT JOIN files f ON s.id=f.session_id '
                              'ORDER BY s.created DESC,f.name LIMIT 1000').fetchall()
            jobs=db.execute('SELECT * FROM publication_jobs ORDER BY created DESC LIMIT 100').fetchall()
            return {'mode':'automatic' if self.production else 'receive-and-validate','published':False,'files':[dict(r) for r in rows], 'publicationJobs':[dict(r) for r in jobs]}


class App:
    def __init__(self, directory, username, password, auto_publish=False):
        if not username or ':' in username or len(password) < 24:
            raise InvalidExchange('Нужны отдельный логин и пароль длиной не менее 24 символов')
        self.username, self.password = username.encode(), password.encode()
        self.auto_publish = auto_publish
        self.store = Store(directory, production=auto_publish)

    def basic(self, environ):
        try:
            scheme, value = environ.get('HTTP_AUTHORIZATION','').split(' ',1)
            if scheme.lower() != 'basic':
                return False
            user, password = base64.b64decode(value, validate=True).split(b':',1)
            return hmac.compare_digest(user,self.username) & hmac.compare_digest(password,self.password)
        except (ValueError,binascii.Error):
            return False

    def __call__(self, environ, start_response):
        def respond(body, status='200 OK', extra=(), content_type='text/plain; charset=utf-8'):
            data = body.encode('utf-8')
            start_response(status,[('Content-Type',content_type),('Content-Length',str(len(data))),
                                   ('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),*extra])
            return [data]
        def unauthorized():
            return respond('failure\nТребуется авторизация\n','401 Unauthorized',
                           [('WWW-Authenticate','Basic realm="1C exchange", charset="UTF-8"')])
        try:
            path, method = environ.get('PATH_INFO',''), environ.get('REQUEST_METHOD','')
            if path == '/healthz' and method == 'GET':
                return respond('ok\n')
            if path == '/status' and method == 'GET':
                if not self.basic(environ):
                    return unauthorized()
                return respond(json.dumps(self.store.status(),ensure_ascii=False),content_type='application/json; charset=utf-8')
            if path not in ENDPOINTS:
                return respond('failure\nАдрес не найден\n','404 Not Found')
            query = environ.get('QUERY_STRING','')
            if len(query)>2048:
                raise InvalidExchange('Слишком длинный запрос')
            params = parse_qs(query, keep_blank_values=True, max_num_fields=12)
            if any(len(v)!=1 for v in params.values()):
                raise InvalidExchange('Параметры запроса не должны повторяться')
            params = {k:v[0] for k,v in params.items()}
            if params.get('type') != 'catalog':
                raise InvalidExchange('Поддержан type=catalog. Обмен заказами пока не подключён')
            mode = params.get('mode')
            if method != ('POST' if mode == 'file' else 'GET'):
                return respond('failure\nНеверный HTTP-метод\n','405 Method Not Allowed')
            if mode == 'checkauth':
                if not self.basic(environ):
                    return unauthorized()
                token = self.store.create_session()
                secure = '; Secure' if environ.get('wsgi.url_scheme') == 'https' else ''
                return respond('success\n'+COOKIE+'\n'+token+'\n',extra=[
                    ('Set-Cookie',COOKIE+'='+token+'; Path=/; HttpOnly; SameSite=Lax'+secure)])
            cookie = SimpleCookie()
            try:
                cookie.load(environ.get('HTTP_COOKIE',''))
                token = cookie[COOKIE].value if COOKIE in cookie else ''
            except CookieError:
                token = ''
            session = self.store.session(token)
            if not session:
                return unauthorized()
            if mode == 'init':
                self.store.initialize(session)
                return respond('zip=no\nfile_limit='+str(CHUNK_LIMIT)+'\n')
            if not session['initialized']:
                raise InvalidExchange('Сначала выполните mode=init')
            if mode == 'file':
                if environ.get('HTTP_CONTENT_ENCODING','identity') != 'identity':
                    raise InvalidExchange('Сжатие HTTP-тела не поддерживается')
                try:
                    length = int(environ.get('CONTENT_LENGTH',''))
                except ValueError:
                    return respond('failure\nНужен Content-Length\n','411 Length Required')
                if not 0 < length <= CHUNK_LIMIT:
                    return respond('failure\nПревышен file_limit или пустое тело\n','413 Content Too Large')
                data = environ['wsgi.input'].read(length)
                if len(data)!=length:
                    raise InvalidExchange('Получена неполная часть файла')
                self.store.receive(session,params.get('filename',''),data)
                return respond('success\n')
            if mode == 'import':
                self.store.import_file(session,params.get('filename',''))
                if self.auto_publish:
                    status=self.store.enqueue(session)
                    return respond('success\nФайл проверен. Автопубликация: '+status+'\n')
                return respond('success\nФайл принят и проверен. Режим проверки: витрина не изменена.\n')
            if mode == 'complete':
                if self.auto_publish:
                    status=self.store.enqueue(session,required=True)
                    return respond('success\nАвтопубликация: '+status+'\n')
                return respond('success\nРежим проверки: витрина не изменена.\n')
            raise InvalidExchange('Неподдерживаемый режим обмена')
        except InvalidExchange as exc:
            # No tracebacks, credentials or physical paths in the HTTP response.
            return respond('failure\n'+str(exc)+'\n')
        except (ValueError, CookieError):
            return respond('failure\nНекорректный запрос\n','400 Bad Request')
        except Exception:
            LOG.exception('Exchange request failed')
            return respond('failure\nВнутренняя ошибка приёмника; подробности в журнале сервера\n','500 Internal Server Error')
