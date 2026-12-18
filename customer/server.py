"""Same-origin storefront and account API. Run with python -m customer.server."""
import argparse,gzip,hashlib,json,mimetypes,os,threading,time
from http import HTTPStatus
from http.cookies import SimpleCookie,CookieError
from pathlib import Path
from urllib.parse import parse_qs,urlsplit,quote
from wsgiref.util import FileWrapper
from .service import Service,Error,email
from .content import Content,MAX_UPLOAD
from .backoffice import Backoffice,PAGES
from .images import Thumbnails

ROOT=Path(__file__).resolve().parent.parent
def read_cookie(environ,name):
    """Значение своей cookie. Разбор по «;» не ломается из-за чужих cookie со спецсимволами (счётчики, виджеты)."""
    for part in environ.get('HTTP_COOKIE','').split(';'):
        key,_,value=part.strip().partition('=')
        if key==name and value and all(c.isalnum() or c in '-_' for c in value) and len(value)<=128:return value
    return ''
class App:
    def __init__(self,service,static,content,backoffice=None,demo=False):
        self.demo=demo  # временный показ по внешней ссылке: страницы не индексируются, письма не уходят
        self.service=service;self.static=Path(static).resolve();self.content=content;self.secure=service.url.startswith('https://')
        self.backoffice=backoffice or Backoffice(content,service,self.static,self.static.parent)
        self.info_pages={k for k,_ in PAGES}|{'salons'}
        self.thumbs=Thumbnails(self.static,self.static.parent/'.local'/'image-cache')
    def admin_api(self,environ,start_response,path,method,headers):
        headers += [('Content-Type','application/json; charset=utf-8'),('Cache-Control','no-store'),('X-Robots-Tag','noindex, nofollow')]
        session=None
        try:
            if method not in ['GET','POST']:raise Error('Метод не поддерживается.',405)
            cookie=read_cookie(environ,'um_admin')
            sub=path[len('/api/admin'):];upload=None
            data={k:v[0] for k,v in parse_qs(environ.get('QUERY_STRING','')).items()}
            if method=='POST':
                if environ.get('HTTP_ORIGIN','')!=self.service.url:raise Error('Недопустимый источник запроса. Откройте админку по адресу '+self.service.url+'/admin',403)
                try:length=int(environ.get('CONTENT_LENGTH','0'))
                except ValueError:raise Error('Некорректный запрос.')
                kind=environ.get('CONTENT_TYPE','').split(';')[0]
                if sub in ['/upload','/media/upload']:
                    if kind not in ['image/jpeg','image/png','image/webp']:raise Error('Загрузите фото в формате JPG, PNG или WebP.',415)
                    if not 0<length<=MAX_UPLOAD:raise Error('Фото больше 20 МБ. Уменьшите его и загрузите снова.',413)
                    upload=environ['wsgi.input'].read(length)
                else:
                    if kind!='application/json':raise Error('Ожидается JSON.',415)
                    if not 0<length<=65536:raise Error('Запрос слишком большой.',413)
                    try:data=json.loads(environ['wsgi.input'].read(length))
                    except (ValueError,UnicodeError):raise Error('Некорректный JSON.')
                    if not isinstance(data,dict):raise Error('Ожидается объект JSON.')
            status,result,session=self.backoffice.request(method,sub,data,cookie,environ.get('HTTP_X_CSRF_TOKEN',''),environ.get('REMOTE_ADDR','unknown'),upload)
        except Error as e:status,result=e.status,{'error':e.message}
        except Exception:
            import traceback;traceback.print_exc()
            status,result=500,{'error':'Не удалось выполнить действие. Попробуйте позже.'}
        if session is not None:
            headers.append(('Set-Cookie','um_admin='+session+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+('43200' if session else '0')+('; Secure' if self.secure else '')))
        body=json.dumps(result,ensure_ascii=False).encode();headers.append(('Content-Length',str(len(body))))
        start_response(str(status)+' '+HTTPStatus(status).phrase,headers);return [body]
    def respond(self,environ,start_response,headers,method,body,kind,status=200,private=False):
        """Ответ, собранный сервером: ETag, сжатие gzip для текста."""
        etag='"'+hashlib.sha256(body).hexdigest()[:24]+'"'
        headers += [('Content-Type',kind),('Cache-Control','no-cache'),('ETag',etag),('Vary','Accept-Encoding')]
        if private:headers.append(('X-Robots-Tag','noindex, nofollow'))
        if environ.get('HTTP_IF_NONE_MATCH')==etag and status==200:start_response('304 Not Modified',headers);return []
        if len(body)>1400 and any(p.strip().split(';')[0]=='gzip' for p in environ.get('HTTP_ACCEPT_ENCODING','').lower().split(',')):
            body=gzip.compress(body,6);headers.append(('Content-Encoding','gzip'))
        headers.append(('Content-Length',str(len(body))));start_response(str(status)+' '+HTTPStatus(status).phrase,headers)
        return [] if method=='HEAD' else [body]
    def catalog_api(self,environ,start_response,path,method,headers):
        """Каталог для витрины: фильтры и страницы, товары по ID, подсказки поиска. Только чтение."""
        sf=self.backoffice.storefront;lists=parse_qs(environ.get('QUERY_STRING',''));sub=path[len('/api/catalog'):]
        try:
            if method not in ['GET','HEAD']:raise Error('Метод не поддерживается.',405)
            if sub=='/list':result=sf.listing(lists,None,known=(lists.get('known') or [''])[0]=='1')
            elif sub=='/products':
                ids=[x for x in (lists.get('ids') or [''])[0].split(',') if x][:200]
                result=sf.payload(ids)
            elif sub=='/suggest':result=sf.suggest((lists.get('q') or [''])[0][:200])
            else:raise Error('Не найдено.',404)
            status=200
        except Error as e:status,result=e.status,{'error':e.message}
        except Exception:
            import traceback;traceback.print_exc();status,result=500,{'error':'Каталог временно недоступен.'}
        body=json.dumps(result,ensure_ascii=False,separators=(',',':')).encode()
        return self.respond(environ,start_response,headers,method,body,'application/json; charset=utf-8',status)
    def __call__(self,environ,start_response):
        path=environ.get('PATH_INFO','');method=environ.get('REQUEST_METHOD','GET')
        headers=[('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer')]
        if self.demo:headers.append(('X-Robots-Tag','noindex, nofollow'))
        if path.startswith('/api/account/'):
            headers += [('Content-Type','application/json; charset=utf-8'),('Cache-Control','no-store')]
            session=None
            try:
                if method not in ['GET','POST']:raise Error('Метод не поддерживается.',405)
                cookie=read_cookie(environ,'um_session')
                if method=='POST':
                    if environ.get('HTTP_ORIGIN','')!=self.service.url:raise Error('Недопустимый источник запроса.',403)
                    if environ.get('CONTENT_TYPE','').split(';')[0]!='application/json':raise Error('Ожидается JSON.',415)
                    try:length=int(environ.get('CONTENT_LENGTH','0'))
                    except ValueError:raise Error('Некорректный запрос.')
                    if not 0<length<=65536:raise Error('Запрос слишком большой.',413)
                    try:data=json.loads(environ['wsgi.input'].read(length))
                    except (ValueError,UnicodeError):raise Error('Некорректный JSON.')
                    if not isinstance(data,dict):raise Error('Ожидается объект JSON.')
                else:data={k:v[0] for k,v in parse_qs(environ.get('QUERY_STRING','')).items()}
                status,result,session=self.service.request(method,path[len('/api/account'):],data,cookie,environ.get('HTTP_X_CSRF_TOKEN',''),environ.get('REMOTE_ADDR','unknown'))
            except Error as e:status,result=e.status,{'error':e.message}
            except Exception:
                # No emails, codes, cookies or submitted fields in logs/responses.
                import traceback;traceback.print_exc()
                status,result=500,{'error':'Не удалось выполнить действие. Попробуйте позже.'}
            if session is not None:
                headers.append(('Set-Cookie','um_session='+session+'; Path=/; HttpOnly; SameSite=Lax; Max-Age='+('2592000' if session else '0')+('; Secure' if self.secure else '')))
            body=json.dumps(result,ensure_ascii=False).encode();headers.append(('Content-Length',str(len(body))))
            start_response(str(status)+' '+HTTPStatus(status).phrase,headers);return [body]
        if path.startswith('/api/admin/'):return self.admin_api(environ,start_response,path,method,headers)
        if path.startswith('/api/catalog/'):return self.catalog_api(environ,start_response,path,method,headers)
        dynamic=None;sf=self.backoffice.storefront;status=None
        if method in ['GET','HEAD']:
            # Страницы, которые собирает админка: главная, новости, тексты, SEO карточек, служебные файлы.
            lists=parse_qs(environ.get('QUERY_STRING',''));query={k:v[0] for k,v in lists.items()}
            name=path[1:-5] if path.endswith('.html') and '/' not in path[1:] else None
            try:
                # Каталог и карточки: /catalog/<раздел>/<название>-<код>/; старые product.html?id= и catalog.html?c= — постоянный редирект.
                route=sf.resolve(path) if path=='/catalog' or path.startswith('/catalog/') else None
                legacy=sf.legacy(path,lists) if path in ['/product.html','/catalog.html'] else None
                qs=environ.get('QUERY_STRING','')
                if legacy or (route and route[0]=='redirect'):
                    target=legacy or route[1]+('?'+qs if qs else '')
                    headers += [('Location',quote(target,safe=":/?#[]@!$&'()*+,;=%~")),('Content-Length','0')];start_response('301 Moved Permanently',headers);return []
                if route and route[0]=='catalog':dynamic=(self.backoffice.catalog_page(lists,route[1]),'text/html; charset=utf-8')
                elif route and route[0]=='product':dynamic=(self.backoffice.product_page(route[1],query.get('variant','')[:100]),'text/html; charset=utf-8')
                elif path=='/product.html':dynamic=(self.backoffice.missing_product_page(),'text/html; charset=utf-8');status=404
                elif path=='/catalog' or path.startswith('/catalog/'):dynamic=False
                elif path in ['/','/index.html']:dynamic=(sf.inject(self.backoffice.index_page(self.content.page(self.static/'index.html')),sf.home_boot(self.backoffice.settings()['home'].get('picks',[]))),'text/html; charset=utf-8')
                elif path=='/site-config.js':dynamic=(self.backoffice.site_config(),'application/javascript; charset=utf-8')
                elif path=='/news.html':dynamic=(self.backoffice.news_page(),'text/html; charset=utf-8')
                elif name and name.startswith('news-'):
                    body=self.backoffice.article_page(name[5:])
                    dynamic=(body,'text/html; charset=utf-8') if body else None
                    if not body:dynamic=False
                elif name in self.info_pages and (self.static/(name+'.html')).is_file():dynamic=(self.backoffice.info_page(name,(self.static/(name+'.html')).read_bytes()),'text/html; charset=utf-8')
                elif path=='/sitemap.xml':dynamic=(self.backoffice.sitemap(),'application/xml; charset=utf-8')
                elif path=='/robots.txt':dynamic=(b'User-agent: *\nDisallow: /\n' if self.demo else self.backoffice.robots(),'text/plain; charset=utf-8')
                elif name and name!='admin' and (self.static/(name+'.html')).is_file():
                    # Остальные страницы: вместо всего каталога — только данные витрины (салоны, адреса разделов).
                    dynamic=((self.static/(name+'.html')).read_bytes(),'text/html; charset=utf-8')
                if dynamic and dynamic[1].startswith('text/html') and b'<script src="data.js' in dynamic[0] or (dynamic and dynamic[1].startswith('text/html') and b'<script src="/data.js' in dynamic[0]):
                    dynamic=(sf.inject(dynamic[0],sf.boot(dict(kind=name or 'page'))),dynamic[1])
            except Exception:
                import traceback;traceback.print_exc();dynamic=None
        if dynamic:
            body,kind=dynamic;return self.respond(environ,start_response,headers,method,body,kind,status or 200,path in ['/checkout.html','/account.html','/wishlist.html'])
        if method not in ['GET','HEAD']:status=405
        elif dynamic is False:status=404
        else:status=None
        if status:pass
        elif path.startswith('/media/content/'):
            target=self.backoffice.media_file(path[len('/media/content/'):])
            if not target:status=404
            else:
                body=target.read_bytes()
                headers += [('Content-Type','image/webp'),('Cache-Control','public, max-age=31536000, immutable'),('Content-Length',str(len(body)))]
                start_response('200 OK',headers);return [] if method=='HEAD' else [body]
        elif path.startswith('/img/'):
            # Уменьшенное фото товара: /img/400/<имя>.jpg → WebP 400 px (customer/images.py).
            parts=path.split('/');target=None
            try:
                if len(parts)==4 and parts[2].isdigit():target=self.thumbs.path(int(parts[2]),parts[3])
            except Exception:
                import traceback;traceback.print_exc()
                if len(parts)==4:headers += [('Location','/assets/1c/media/'+quote(parts[3])),('Content-Length','0')];start_response('302 Found',headers);return []
            if not target:status=404
            else:
                body=target.read_bytes();etag='"'+target.stem[:24]+'-'+parts[2]+'"'
                headers += [('Content-Type','image/webp'),('Cache-Control','public, max-age=31536000, immutable'),('ETag',etag)]
                if environ.get('HTTP_IF_NONE_MATCH')==etag:start_response('304 Not Modified',headers);return []
                headers.append(('Content-Length',str(len(body))));start_response('200 OK',headers);return [] if method=='HEAD' else [body]
        elif path.startswith(('/media/banners/','/media/slides/')):
            target=self.content.media_file(path.split('/',3)[3])
            if not target:status=404
            else:
                body=target.read_bytes()
                headers += [('Content-Type','image/webp'),('Cache-Control','public, max-age=31536000, immutable'),('Content-Length',str(len(body)))]
                start_response('200 OK',headers);return [] if method=='HEAD' else [body]
        else:
            target=(self.static/path.lstrip('/')).resolve()
            if path in ['/admin','/admin/']:target=self.static/'admin.html'
            allowed={'.html','.js','.css','.png','.jpg','.jpeg','.webp','.svg','.ico','.woff','.woff2','.ttf','.mp4','.webm','.avif'}
            if path.startswith('/assets/catalog-details/') and target.suffix == '.json':allowed.add('.json')
            if path.startswith('/assets/fonts/') and target.suffix=='.txt':allowed.add('.txt')
            if not target.is_relative_to(self.static) or any(p.startswith('.') for p in target.relative_to(self.static).parts) or target.suffix.lower() not in allowed or not target.is_file():status=404
            else:
                media_type = mimetypes.guess_type(str(target))[0] or 'application/octet-stream'
                if path == '/data.js':
                    headers.append(('Vary','Accept-Encoding'))
                    encodings = environ.get('HTTP_ACCEPT_ENCODING','').lower().split(',')
                    gzip_ok = any(part.strip() == 'gzip' for part in encodings)
                    packed = target.with_name('data.js.gz')
                    if gzip_ok and packed.is_file() and packed.stat().st_mtime_ns == target.stat().st_mtime_ns:
                        target = packed
                        headers.append(('Content-Encoding','gzip'))
                immutable = path.startswith(('/assets/catalog-details/', '/assets/1c/media/'))
                # Демо по внешней ссылке медленное: скрипты, стили и шрифты браузер берёт из кэша, а не переспрашивает на каждой странице.
                cache = 'public, max-age=31536000, immutable' if immutable else ('public, max-age=3600' if self.demo and target.suffix in ('.js','.css','.woff2','.woff','.png','.jpg','.jpeg','.webp','.svg') else 'no-cache')
                handle = target.open('rb')
                stat = os.fstat(handle.fileno())
                etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
                headers.extend([('Content-Type',media_type),('Cache-Control',cache),('ETag',etag)])
                if environ.get('HTTP_IF_NONE_MATCH') == etag:
                    handle.close()
                    start_response('304 Not Modified', headers)
                    return []
                headers.append(('Content-Length',str(stat.st_size)))
                if target.name in ['account.html','wishlist.html','admin.html']:headers.append(('X-Robots-Tag','noindex, nofollow'))
                if target.name=='admin.html':headers[headers.index(('Cache-Control',cache))]=('Cache-Control','no-store')
                start_response('200 OK',headers)
                if method == 'HEAD':
                    handle.close()
                    return []
                return FileWrapper(handle)
        if status==404 and method in ['GET','HEAD']:
            target=self.backoffice.redirect(path)
            if target:
                headers += [('Location',quote(target,safe=":/?#[]@!$&'()*+,;=%~")),('Content-Length','0')];start_response('301 Moved Permanently',headers);return []
        body=HTTPStatus(status).phrase.encode();headers += [('Content-Type','text/plain'),('Content-Length',str(len(body)))]
        start_response(str(status)+' '+HTTPStatus(status).phrase,headers);return [] if method=='HEAD' else [body]

def config():
    mode=os.getenv('UM_MAIL_MODE','file');tls=os.getenv('UM_SMTP_TLS','starttls')
    if mode not in ['file','smtp'] or tls not in ['ssl','starttls']:raise ValueError('Use file/smtp and ssl/starttls')
    value=dict(mode=mode,host=os.getenv('UM_SMTP_HOST',''),port=int(os.getenv('UM_SMTP_PORT','587')),tls=tls,username=os.getenv('UM_SMTP_USER',''),password=os.getenv('UM_SMTP_PASSWORD',''),**{'from':os.getenv('UM_MAIL_FROM','noreply@example.test')})
    email(value['from'])
    if mode=='smtp' and (not value['host'] or value['from'].endswith('.test')):raise ValueError('Configure SMTP host and a real sender address')
    return value

def worker(service,stop):
    last=0
    while not stop.is_set():
        try:
            if time.monotonic()-last>=60:service.scan_prices();last=time.monotonic()
            service.send_one()
        except Exception:
            import traceback;traceback.print_exc()
        stop.wait(1)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8767);parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--url',default=os.getenv('UM_PUBLIC_URL','http://127.0.0.1:8767'));parser.add_argument('--data',default=str(ROOT/'.local/customer'));parser.add_argument('--trusted-proxy',default=os.getenv('UM_TRUSTED_PROXY'));parser.add_argument('--demo',action='store_true',help='temporary public showcase: noindex, file mail');args=parser.parse_args()
    parsed=urlsplit(args.url)
    if parsed.scheme not in ['http','https'] or not parsed.hostname or parsed.path not in ['','/'] or parsed.query or parsed.fragment or parsed.username:raise ValueError('UM_PUBLIC_URL must be the exact origin')
    if args.trusted_proxy=='*':raise ValueError('Specify a single trusted proxy IP, not a wildcard')
    settings=config()
    if parsed.hostname not in ['localhost','127.0.0.1'] and (parsed.scheme!='https' or (settings['mode']!='smtp' and not args.demo)):raise ValueError('Public accounts require HTTPS and configured SMTP (or --demo for a temporary showcase with letters kept on disk)')
    if args.demo:print('DEMO MODE: pages are noindex, letters stay in the outbox folder',flush=True)
    os.umask(0o077)
    service=Service(args.data,ROOT/'preview/data.js',args.url.rstrip('/'),settings)
    content=Content(args.data,ROOT/'preview')
    backoffice=Backoffice(content,service,ROOT/'preview',ROOT)
    if parsed.hostname not in ['localhost','127.0.0.1'] and content.default_password():raise ValueError('Change the temporary admin password in /admin before publishing the site')
    stop=threading.Event();threading.Thread(target=worker,args=(service,stop),daemon=True).start()
    from waitress import serve
    print('Customer storefront: '+service.url+'; mail mode: '+settings['mode'],flush=True)
    proxy={'trusted_proxy':args.trusted_proxy,'trusted_proxy_count':1,'trusted_proxy_headers':{'x-forwarded-for','x-forwarded-proto'}} if args.trusted_proxy else {}
    try:serve(App(service,ROOT/'preview',content,backoffice,args.demo),host=args.host,port=args.port,threads=6,max_request_body_size=MAX_UPLOAD+65536,**proxy)
    finally:stop.set()
if __name__=='__main__':main()
