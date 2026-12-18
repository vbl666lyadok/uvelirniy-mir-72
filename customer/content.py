"""Admin sign-in and home-page banners. Data: .local/customer/content.sqlite3 and media/banners."""
from contextlib import contextmanager
from datetime import date,datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo
import hashlib,hmac,io,re,sqlite3,threading,time
from . import passwords
from .service import Error,digest,token

TZ=ZoneInfo('Asia/Yekaterinburg')  # Тюмень, UTC+5: даты показа баннеров считаются по местному времени.
DEFAULT_LOGIN='admin'
DEFAULT_PASSWORD='admin'  # Временный пароль по просьбе владельца 30.11.2026. Сменить до публикации.
SESSION_SECONDS=12*3600
MAX_UPLOAD=20*1024*1024
START,END='<!--um-banners-->','<!--/um-banners-->'
IMAGE=re.compile(r'/(?:media/banners/[0-9a-f]{32}|assets/editorial/[a-z0-9-]+)\.(?:webp|jpg)')
MEDIA=re.compile(r'[0-9a-f]{32}(?:-1280)?\.webp')
FIELDS={'kicker':80,'title':120,'text':260,'button':40,'link':500,'alt':200}
SCHEMA='''
CREATE TABLE IF NOT EXISTS admins(login TEXT PRIMARY KEY,password_hash TEXT NOT NULL,is_default INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS admin_sessions(digest TEXT PRIMARY KEY,login TEXT NOT NULL REFERENCES admins(login) ON DELETE CASCADE,csrf TEXT NOT NULL,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS admin_limits(key TEXT PRIMARY KEY,count INTEGER NOT NULL,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS banners(id TEXT PRIMARY KEY,position INTEGER NOT NULL,active INTEGER NOT NULL DEFAULT 1,kicker TEXT NOT NULL DEFAULT '',title TEXT NOT NULL DEFAULT '',text TEXT NOT NULL DEFAULT '',button TEXT NOT NULL DEFAULT '',link TEXT NOT NULL DEFAULT '',theme TEXT NOT NULL DEFAULT 'light',align TEXT NOT NULL DEFAULT 'left',image TEXT NOT NULL,image_mobile TEXT NOT NULL DEFAULT '',focus INTEGER NOT NULL DEFAULT 50,alt TEXT NOT NULL DEFAULT '',starts TEXT NOT NULL DEFAULT '',ends TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL);
'''
# Стартовый слайд, пока менеджер не загрузил свои баннеры. Фото — из уже утверждённой съёмки.
SEED=dict(kicker='Тюмень · с 2003 года',title='Украшения, в которых — вы',text='Выберите на сайте, примерьте в одном из четырёх салонов.',button='В каталог',link='catalog.html',theme='light',align='left',image='/assets/editorial/salon-consultation.webp',image_mobile='',focus=62,alt='Покупательница выбирает украшения с консультантом в салоне Ювелирного мира',starts='',ends='')

def today():return datetime.now(TZ).date().isoformat()

class Content:
    def __init__(self,directory,static):
        self.directory=Path(directory);self.static=Path(static);self.media=self.directory/'media'/'banners'
        self.media.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.database=self.directory/'content.sqlite3';self.lock=threading.Lock();self.cache=None;self.version=0
        db=sqlite3.connect(self.database)
        try:
            db.execute('PRAGMA journal_mode=WAL');db.executescript(SCHEMA)
            if not db.execute('SELECT 1 FROM admins').fetchone():
                db.execute('INSERT INTO admins VALUES(?,?,1,?)',(DEFAULT_LOGIN,passwords.encode(DEFAULT_PASSWORD),time.time()))
            if not db.execute("SELECT 1 FROM meta WHERE key='seeded'").fetchone():
                now=time.time();db.execute('INSERT INTO banners(id,position,active,created,updated,'+','.join(SEED)+') VALUES(?,?,?,?,?,'+','.join('?'*len(SEED))+')',(token()[:16],0,1,now,now,*SEED.values()))
                db.execute("INSERT INTO meta VALUES('seeded','1')")
            db.commit()
        finally:db.close()
        self.database.chmod(0o600)
        self.dummy=passwords.encode(token())

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.database,timeout=15);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except Exception:db.rollback();raise
        finally:db.close()

    def default_password(self):
        with self.db() as db:return bool(db.execute('SELECT 1 FROM admins WHERE is_default=1').fetchone())

    def limit(self,db,key,count,seconds):
        now=time.time();key=digest(key);row=db.execute('SELECT * FROM admin_limits WHERE key=?',(key,)).fetchone()
        if row and row['expires']>now:
            if row['count']>=count:raise Error('Слишком много попыток. Подождите 15 минут.',429)
            db.execute('UPDATE admin_limits SET count=count+1 WHERE key=?',(key,))
        else:db.execute('INSERT OR REPLACE INTO admin_limits VALUES(?,?,?)',(key,1,now+seconds))

    # ---------- Публичная часть ----------
    def live(self):
        day=today()
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM banners WHERE active=1 AND (starts='' OR starts<=?) AND (ends='' OR ends>=?) ORDER BY position,created",(day,day))]

    def page(self,path):
        """index.html со слайдами из базы. Кешируется до изменения баннеров, файла или даты."""
        stat=path.stat();key=(stat.st_mtime_ns,stat.st_size,self.version,today())
        with self.lock:
            if self.cache and self.cache[0]==key:return self.cache[1]
        source=path.read_text()
        if START in source and END in source:
            head,rest=source.split(START,1);rest=rest.split(END,1)[1]
            source=head+START+self.render(self.live())+END+rest
        body=source.encode()
        with self.lock:self.cache=(key,body)
        return body

    def picture(self,banner,first):
        # На витрине фото слайдов отдаются по /media/slides/: адреса со словом «banners» режут блокировщики рекламы.
        public=lambda url:url.replace('/media/banners/','/media/slides/',1) if url.startswith('/media/banners/') else url
        image=public(banner['image']);small=image.replace('.webp','-1280.webp')
        srcset=''
        if image.startswith('/media/') and (self.media/Path(small).name).is_file():
            srcset=' srcset="'+escape(small)+' 1280w, '+escape(image)+' 2560w" sizes="100vw"'
        mobile='<source media="(max-width: 680px)" srcset="'+escape(public(banner['image_mobile']))+'">' if banner['image_mobile'] else ''
        load=' fetchpriority="high"' if first else ' loading="lazy"'
        return '<picture class="hero-slide__media">'+mobile+'<img src="'+escape(image)+'"'+srcset+' alt="'+escape(banner['alt'])+'"'+load+' decoding="async"></picture>'

    def render(self,banners):
        if not banners:return ''
        slides=[]
        for i,b in enumerate(banners):
            link=escape(b['link']);label=b['title'] or b['kicker'] or b['button'] or 'Баннер'
            copy=''.join(['<p class="hero-slide__kicker">'+escape(b['kicker'])+'</p>' if b['kicker'] else '',
                          '<h2 class="hero-slide__title">'+escape(b['title'])+'</h2>' if b['title'] else '',
                          '<p class="hero-slide__text">'+escape(b['text'])+'</p>' if b['text'] else '',
                          '<a class="btn hero-slide__btn" href="'+link+'">'+escape(b['button'])+'</a>' if b['button'] and b['link'] else ''])
            cover='<a class="hero-slide__cover" href="'+link+'" tabindex="-1" aria-hidden="true"></a>' if b['link'] else ''
            hidden='' if i==0 else ' aria-hidden="true" inert'
            slides.append('<div class="hero-slide hero-slide--'+b['theme']+' hero-slide--'+b['align']+(' is-active' if i==0 else '')+'" role="group" aria-roledescription="слайд" aria-label="'+str(i+1)+' из '+str(len(banners))+': '+escape(label)+'" style="--focus:'+str(b['focus'])+'%"'+hidden+'>'
                          +self.picture(b,i==0)+cover+('<div class="shell hero-slide__body"><div class="hero-slide__copy">'+copy+'</div></div>' if copy else '')+'</div>')
        return '<section class="hero-slider" data-hero-slider aria-roledescription="карусель" aria-label="Акции и новинки"><div class="hero-slider__track">'+''.join(slides)+'</div></section>'

    def media_file(self,name):
        if not MEDIA.fullmatch(name):return None
        target=self.media/name
        return target if target.is_file() else None

    # ---------- Админка ----------
    def session(self,db,cookie):
        return db.execute('SELECT a.login,a.is_default,s.csrf FROM admin_sessions s JOIN admins a ON a.login=s.login WHERE s.digest=? AND s.expires>?',(digest(cookie),time.time())).fetchone() if cookie else None

    def request(self,method,path,data,cookie,csrf,ip,upload=None):
        with self.db() as db:
            try:return self.dispatch(db,method,path,data,cookie,csrf,ip,upload)
            except Error as e:return e.status,{'error':e.message},None

    def dispatch(self,db,method,path,data,cookie,csrf,ip,upload):
        admin=self.session(db,cookie)
        if method=='GET' and path=='/me':
            return 200,dict(admin=dict(login=admin['login'],defaultPassword=bool(admin['is_default'])) if admin else None,csrf=admin['csrf'] if admin else None),None
        if method=='POST' and path=='/login':
            login=data.get('login');value=data.get('password')
            if not isinstance(login,str) or not isinstance(value,str) or len(login)>64 or len(value)>128:raise Error('Неверный логин или пароль.',401)
            login=login.strip().lower();self.limit(db,'admin-ip:'+ip,20,900);self.limit(db,'admin-login:'+login,10,900)
            row=db.execute('SELECT * FROM admins WHERE login=?',(login,)).fetchone()
            if not passwords.verify(value,row['password_hash'] if row else self.dummy) or not row:raise Error('Неверный логин или пароль.',401)
            db.execute('DELETE FROM admin_limits WHERE key=?',(digest('admin-login:'+login),))
            db.execute('DELETE FROM admin_sessions WHERE expires<?',(time.time(),))
            if cookie:db.execute('DELETE FROM admin_sessions WHERE digest=?',(digest(cookie),))
            session=token();key=token()
            db.execute('INSERT INTO admin_sessions VALUES(?,?,?,?)',(digest(session),login,key,time.time()+SESSION_SECONDS))
            return 200,dict(admin=dict(login=login,defaultPassword=bool(row['is_default'])),csrf=key),session
        if not admin:raise Error('Войдите в админ-панель.',401)
        if method=='GET' and path=='/banners':return 200,dict(banners=self.listing(db),today=today()),None
        if method!='POST':raise Error('Страница не найдена.',404)
        if not hmac.compare_digest(admin['csrf'],csrf or ''):raise Error('Сессия устарела. Обновите страницу.',403)
        if path=='/logout':
            db.execute('DELETE FROM admin_sessions WHERE digest=?',(digest(cookie),));return 200,dict(admin=None),''
        if path=='/password':
            self.limit(db,'admin-password:'+admin['login'],10,900)
            row=db.execute('SELECT * FROM admins WHERE login=?',(admin['login'],)).fetchone()
            if not passwords.verify(data.get('current'),row['password_hash']):raise Error('Текущий пароль не подошёл.')
            new=data.get('password')
            if not isinstance(new,str) or not 10<=len(new)<=128 or new.strip()!=new:raise Error('Новый пароль: от 10 до 128 символов, без пробелов в начале и в конце.')
            if new.lower() in {DEFAULT_PASSWORD,admin['login'],'1234567890','qwertyuiop','password123'}:raise Error('Этот пароль слишком простой.')
            db.execute('UPDATE admins SET password_hash=?,is_default=0 WHERE login=?',(passwords.encode(new),admin['login']))
            db.execute('DELETE FROM admin_sessions WHERE login=? AND digest<>?',(admin['login'],digest(cookie)))
            return 200,dict(admin=dict(login=admin['login'],defaultPassword=False)),None
        if path=='/upload':return 200,self.save_image(upload,data.get('kind')),None
        if path=='/banners/save':
            banner=self.clean(data.get('banner'));now=time.time()
            if banner.get('id'):
                if not db.execute('SELECT 1 FROM banners WHERE id=?',(banner['id'],)).fetchone():raise Error('Баннер не найден. Обновите страницу.',404)
                keys=[k for k in banner if k!='id']
                db.execute('UPDATE banners SET '+','.join(k+'=?' for k in keys)+',updated=? WHERE id=?',(*[banner[k] for k in keys],now,banner['id']))
            else:
                if db.execute('SELECT count(*) FROM banners').fetchone()[0]>=30:raise Error('Можно хранить до 30 баннеров. Удалите старые.')
                banner['id']=token()[:16];position=db.execute('SELECT coalesce(max(position),-1)+1 FROM banners').fetchone()[0]
                keys=list(banner)
                db.execute('INSERT INTO banners('+','.join(keys)+',position,created,updated) VALUES('+','.join('?'*len(keys))+',?,?,?)',(*banner.values(),position,now,now))
            self.changed(db);return 200,dict(banners=self.listing(db),saved=banner['id']),None
        if path=='/banners/delete':
            db.execute('DELETE FROM banners WHERE id=?',(str(data.get('id','')),));self.changed(db)
            return 200,dict(banners=self.listing(db)),None
        if path=='/banners/order':
            ids=data.get('ids');existing={r[0] for r in db.execute('SELECT id FROM banners')}
            if not isinstance(ids,list) or set(ids)!=existing or len(ids)!=len(existing):raise Error('Список баннеров изменился. Обновите страницу.',409)
            for i,bid in enumerate(ids):db.execute('UPDATE banners SET position=? WHERE id=?',(i,bid))
            self.changed();return 200,dict(banners=self.listing(db)),None
        raise Error('Страница не найдена.',404)

    def changed(self,db=None):
        with self.lock:self.version+=1;self.cache=None
        if db is None:return
        # Фото, которые не нужны ни одному баннеру больше суток (заменили, удалили, не сохранили), удаляются.
        used={Path(v).name.replace('.webp','') for r in db.execute('SELECT image,image_mobile FROM banners') for v in r if v}
        for file in self.media.glob('*.webp'):
            if file.name.replace('-1280','').replace('.webp','') not in used and file.stat().st_mtime<time.time()-86400:
                file.unlink(missing_ok=True)

    def listing(self,db):
        day=today();rows=[]
        for r in db.execute('SELECT * FROM banners ORDER BY position,created'):
            b={k:r[k] for k in r.keys() if k not in ['created','position']};b['active']=bool(b['active'])
            b['status']='off' if not b['active'] else 'planned' if b['starts'] and b['starts']>day else 'ended' if b['ends'] and b['ends']<day else 'live'
            rows.append(b)
        return rows

    def clean(self,data):
        if not isinstance(data,dict):raise Error('Некорректные данные баннера.')
        out={}
        if data.get('id'):
            if not isinstance(data['id'],str) or len(data['id'])>40:raise Error('Некорректный баннер.')
            out['id']=data['id']
        for key,size in FIELDS.items():
            value=data.get(key,'')
            if not isinstance(value,str) or len(value)>size:raise Error('Слишком длинный текст в поле «'+LABELS[key]+'» (до '+str(size)+' символов).')
            value=value.strip()
            if any(ord(c)<32 for c in value):raise Error('Уберите переносы строк из поля «'+LABELS[key]+'».')
            out[key]=value
        link=out['link']
        if link:
            scheme=re.match(r'([A-Za-z][A-Za-z0-9+.-]*):',link)
            if scheme and scheme.group(1).lower() not in ['http','https','tel','mailto']:raise Error('Ссылка должна вести на страницу сайта или начинаться с https://.')
            if link.startswith('//') or any(c in link for c in '<>"\' '):raise Error('Проверьте ссылку: в ней не должно быть пробелов и кавычек.')
        if out['button'] and not link:raise Error('Для кнопки укажите ссылку.')
        for key in ['image','image_mobile']:
            value=data.get(key,'')
            if not isinstance(value,str) or (value and not IMAGE.fullmatch(value)) or (value and value.startswith('/media/') and not (self.media/Path(value).name).is_file()):raise Error('Фото не найдено. Загрузите его ещё раз.')
            out[key]=value
        if not out['image']:raise Error('Загрузите фото для компьютера.')
        if data.get('theme') not in ['light','dark'] or data.get('align') not in ['left','center','right']:raise Error('Выберите цвет и расположение текста.')
        out['theme']=data['theme'];out['align']=data['align']
        focus=data.get('focus',50)
        if not isinstance(focus,int) or isinstance(focus,bool) or not 0<=focus<=100:raise Error('Некорректное положение фото.')
        out['focus']=focus
        for key in ['starts','ends']:
            value=data.get(key,'') or ''
            if value:
                try:date.fromisoformat(value)
                except (TypeError,ValueError):raise Error('Проверьте даты показа.')
            out[key]=value
        if out['starts'] and out['ends'] and out['ends']<out['starts']:raise Error('Дата окончания раньше даты начала.')
        out['active']=1 if data.get('active') is True else 0
        return out

    def save_image(self,raw,kind):
        from PIL import Image,ImageOps
        if kind not in ['desktop','mobile']:raise Error('Неизвестный тип фото.')
        if not raw:raise Error('Файл пустой.')
        Image.MAX_IMAGE_PIXELS=60_000_000
        try:
            with Image.open(io.BytesIO(raw)) as source:
                if source.format not in ['JPEG','PNG','WEBP']:raise Error('Загрузите фото в формате JPG, PNG или WebP.',415)
                source.load();picture=ImageOps.exif_transpose(source).convert('RGB')
        except Error:raise
        except (Image.DecompressionBombError,OSError,ValueError,SyntaxError):raise Error('Не удалось прочитать фото. Загрузите JPG, PNG или WebP.',415)
        width,height=picture.size;minimum=1200 if kind=='desktop' else 600
        if width<minimum:raise Error('Фото слишком маленькое: нужно не меньше '+str(minimum)+' px по ширине, сейчас '+str(width)+' px.')
        def encode(img,limit):
            if img.width>limit:img=img.resize((limit,round(img.height*limit/img.width)),Image.LANCZOS)
            out=io.BytesIO();img.save(out,'WEBP',quality=84,method=5);return out.getvalue(),img.size
        large,size=encode(picture,2560 if kind=='desktop' else 1200)
        name=hashlib.sha256(large).hexdigest()[:32]
        (self.media/(name+'.webp')).write_bytes(large)
        if kind=='desktop':(self.media/(name+'-1280.webp')).write_bytes(encode(picture,1280)[0])
        notes=[]
        if kind=='desktop':
            if width<1920:notes.append('Фото меньше 1920 px по ширине: на больших экранах может быть нерезким.')
            if width/height<1.6:notes.append('Фото почти квадратное или вертикальное: на компьютере будет видна только средняя полоса.')
        return dict(image='/media/banners/'+name+'.webp',width=size[0],height=size[1],notes=notes)

LABELS={'kicker':'Надпись над заголовком','title':'Заголовок','text':'Текст','button':'Текст кнопки','link':'Ссылка','alt':'Описание фото'}
