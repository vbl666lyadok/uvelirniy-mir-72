"""SQLite-backed accounts. Every private operation is scoped to the session owner."""
from contextlib import contextmanager
import hashlib,hmac,json,os,re,secrets,sqlite3,time
from pathlib import Path
from .catalog import Catalog
from .mail import deliver
from . import passwords

class Error(Exception):
    def __init__(self,message,status=400):self.message=message;self.status=status

def token():return secrets.token_urlsafe(32)
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def email(value):
    if not isinstance(value,str) or len(value)>254 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}",value):raise Error('Введите корректный адрес почты.')
    return value.lower()
def field(data,key,limit,required=False):
    value=data.get(key,'')
    if not isinstance(value,str) or len(value)>limit:raise Error('Проверьте поле: '+key)
    value=value.strip()
    if any(ord(c)<32 and not (key in ['note','address','comment'] and c in '\n\t') for c in value):raise Error('Недопустимые символы в поле: '+key)
    if required and not value:raise Error('Заполните обязательные поля.')
    return value

def phone(value):
    digits=re.sub(r'\D','',value)
    if len(digits)==11 and digits[0] in '78':digits='7'+digits[1:]
    elif len(digits)==10:digits='7'+digits
    if not 11<=len(digits)<=15:raise Error('Укажите телефон с кодом, например +7 900 000-00-00.')
    return '+'+digits

ORDER_CONSENT='order-2026-12-14'
STATUS={'new':'Принят','confirmed':'Подтверждён','paid':'Оплачен','ready':'Готов к выдаче в салоне','courier':'Передан курьеру','done':'Выдан','cancelled':'Отменён'}
LEADS={'callback':'Обратный звонок','question':'Вопрос','fitting':'Примерка в салоне','cheaper':'Нашли дешевле','preorder':'Под заказ','hint':'Намекнуть о подарке'}
DELIVERY={'pickup':'Самовывоз из салона','courier':'Курьер по Тюмени','consult':'Согласует менеджер'}
PAYMENT={'online':'Онлайн: карта, СБП или SberPay','on-receipt':'При получении: наличные или карта','consult':'Согласует менеджер'}

class Service:
    def __init__(self,directory,catalog_path,public_url,mail_config,extra=None,settings=None):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        secret=self.directory/'secret'
        if not secret.exists():
            try:
                with secret.open('x') as f:f.write(token())
            except FileExistsError:pass
        secret.chmod(0o600);self.secret=secret.read_text().encode()
        self.database=self.directory/'accounts.sqlite3';self.url=public_url.rstrip('/');self.mail_config=mail_config
        self.catalog=Catalog(catalog_path,self.url,extra)
        self.settings=settings or (lambda:{})  # () -> настройки из админки: адреса для уведомлений и т. п.
        self.order_email=email(os.environ['UM_ORDER_EMAIL']) if os.environ.get('UM_ORDER_EMAIL') else ''
        db=sqlite3.connect(self.database)
        try:
            db.execute('PRAGMA journal_mode=WAL');db.executescript(Path(__file__).with_name('schema.sql').read_text())
            for table,column,definition in [('users','password_hash',"TEXT NOT NULL DEFAULT ''"),('users','email_verified','INTEGER NOT NULL DEFAULT 1'),('challenges','purpose',"TEXT NOT NULL DEFAULT 'legacy'"),('users','blocked','INTEGER NOT NULL DEFAULT 0'),
                                            ('shop_orders','manager',"TEXT NOT NULL DEFAULT ''"),('shop_orders','note',"TEXT NOT NULL DEFAULT ''"),('shop_orders','updated','REAL'),('shop_orders','paid_at','REAL'),('shop_orders','cancel_reason',"TEXT NOT NULL DEFAULT ''"),('shop_orders','delivery_fee','INTEGER NOT NULL DEFAULT 0')]:
                if column not in {row[1] for row in db.execute('PRAGMA table_info('+table+')')}:
                    db.execute('ALTER TABLE '+table+' ADD COLUMN '+column+' '+definition)
            db.execute("DELETE FROM challenges WHERE purpose='legacy'")
            db.execute("DELETE FROM mail WHERE kind='login' AND status IN ('pending','sending')")
            db.commit()
        finally:db.close()
        self.database.chmod(0o600)
        self.dummy_password=passwords.encode(token())
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.database,timeout=15);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON')
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except Exception:db.rollback();raise
        finally:db.close()
    def limit(self,db,key,count,seconds):
        now=time.time();key=digest(key);row=db.execute('SELECT * FROM limits WHERE key=?',(key,)).fetchone()
        if row and row['expires']>now:
            if row['count']>=count:raise Error('Слишком много попыток. Попробуйте позже.',429)
            db.execute('UPDATE limits SET count=count+1 WHERE key=?',(key,))
        else:db.execute('INSERT OR REPLACE INTO limits VALUES(?,?,?)',(key,1,now+seconds))
    def enqueue(self,db,recipient,kind,payload,user=None,watch=None,dedupe=None):
        db.execute('INSERT OR IGNORE INTO mail(user_id,watch_id,dedupe,recipient,kind,payload,available,created) VALUES(?,?,?,?,?,?,?,?)',(user,watch,dedupe,recipient,kind,json.dumps(payload,ensure_ascii=False),time.time(),time.time()))
    def user_session(self,db,cookie):
        return db.execute('SELECT u.*,s.csrf FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.digest=? AND s.expires>? AND u.blocked=0',(digest(cookie),time.time())).fetchone() if cookie else None
    def items(self,db,list_id):
        return [item for row in db.execute('SELECT * FROM wishlist_items WHERE list_id=? ORDER BY created',(list_id,)) if (item:=self.catalog.item(row['model_id'],row['source_id']))]
    def state(self,db,user):
        if not user:return dict(user=None,csrf=None,mailMode=self.mail_config['mode'])
        uid=user['id'];lists=[];watches=[]
        for row in db.execute('SELECT * FROM wishlists WHERE user_id=? ORDER BY created DESC',(uid,)):
            lists.append(dict(id=row['id'],title=row['title'],note=row['note'],items=self.items(db,row['id']),shareUrl=self.url+'/wishlist.html?share='+row['share_token'] if row['share_token'] else None))
        for row in db.execute('SELECT * FROM watches WHERE user_id=? ORDER BY created DESC',(uid,)):
            watches.append(dict(id=row['id'],item=self.catalog.item(row['model_id'],row['source_id']),lastPrice=row['last_price']/100))
        favorites=list(dict.fromkeys(self.catalog.canonical(r[0]) for r in db.execute('SELECT model_id FROM favorites WHERE user_id=? ORDER BY created DESC',(uid,))))
        return dict(user={**{k:user[k] for k in ['email','name','phone','city','address']},'hasPassword':bool(user['password_hash']),'emailVerified':bool(user['email_verified'])},csrf=user['csrf'],favorites=favorites,favoriteItems=[i for m in favorites if (i:=self.catalog.item(m))],wishlists=lists,watches=watches,orders=[self.order_view(r) for r in db.execute('SELECT * FROM shop_orders WHERE user_id=? ORDER BY created DESC LIMIT 50',(uid,))],mailMode=self.mail_config['mode'])
    def owned_list(self,db,uid,data):
        row=db.execute('SELECT * FROM wishlists WHERE id=? AND user_id=?',(field(data,'listId',100,True),uid)).fetchone()
        if not row:raise Error('Список не найден.',404)
        return row
    def selected_item(self,data):
        item=self.catalog.item(field(data,'modelId',150,True),field(data,'sourceId',150))
        if not item:raise Error('Украшение или его вариант отсутствует в каталоге.',404)
        return item
    def request(self,method,path,data,cookie,csrf,ip):
        # Catch validation errors inside the transaction so failed OTP attempts/rate limits persist.
        with self.db() as db:
            try:return self.dispatch(db,method,path,data,cookie,csrf,ip)
            except Error as e:return e.status,{'error':e.message},None
    def dispatch(self,db,method,path,data,cookie,csrf,ip):
        user=self.user_session(db,cookie)
        if method=='GET':
            if path=='/me':return 200,self.state(db,user),None
            if path=='/share':
                row=db.execute('SELECT * FROM wishlists WHERE share_token=?',(field(data,'token',100,True),)).fetchone()
                if not row:raise Error('Список закрыт или ссылка больше не действует.',404)
                return 200,dict(title=row['title'],note=row['note'],items=self.items(db,row['id'])),None
            raise Error('Страница не найдена.',404)
        if path in ['/auth/register','/auth/login']:
            address=email(data.get('email'));self.limit(db,'password-ip:'+ip,40,900);self.limit(db,'password-email:'+address,10,900)
            value=data.get('password')
            row=db.execute('SELECT * FROM users WHERE email=?',(address,)).fetchone()
            if path=='/auth/register':
                if data.get('consent') is not True:raise Error('Подтвердите согласие на обработку данных.')
                self.new_password(value)
                encoded=passwords.encode(value)
                if row:raise Error('Не удалось создать аккаунт. Попробуйте войти или восстановить пароль.',409)
                uid=token()
                db.execute('INSERT INTO users(id,email,password_hash,email_verified,created,consent_version) VALUES(?,?,?,?,?,?)',(uid,address,encoded,0,time.time(),'account-password-2026-11-16'))
            else:
                valid=passwords.verify(value,row['password_hash'] if row and row['password_hash'] else self.dummy_password)
                if not valid or not row or not row['password_hash']:raise Error('Неверная почта или пароль.',401)
                if row['blocked']:raise Error('Аккаунт заблокирован. Свяжитесь с магазином: +7 963 061 11 11.',403)
                uid=row['id']
                db.execute('DELETE FROM limits WHERE key=?',(digest('password-email:'+address),))
            return self.session_response(db,uid,cookie)
        if path=='/auth/start':
            address=email(data.get('email'));self.limit(db,'auth-ip:'+ip,20,3600);self.limit(db,'auth-email:'+address,3,900)
            challenge=token()
            if db.execute('SELECT 1 FROM users WHERE email=?',(address,)).fetchone():self.start_challenge(db,address,'reset',challenge)
            return 200,dict(challenge=challenge,mailMode=self.mail_config['mode']),None
        if path=='/auth/verify':
            self.limit(db,'verify-ip:'+ip,40,900)
            row=self.check_challenge(db,data,'reset')
            self.new_password(data.get('password'))
            target=db.execute('SELECT id FROM users WHERE email=?',(row['email'],)).fetchone()
            if not target:raise Error('Код не подошёл или истёк.')
            uid=target['id']
            db.execute('UPDATE users SET password_hash=?,email_verified=1 WHERE id=?',(passwords.encode(data['password']),uid))
            db.execute('DELETE FROM challenges WHERE email=?',(row['email'],))
            db.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
            return self.session_response(db,uid,cookie)
        if path=='/unsubscribe':
            self.limit(db,'unsubscribe:'+ip,60,3600)
            row=db.execute('SELECT id FROM watches WHERE unsubscribe=?',(field(data,'token',100,True),)).fetchone()
            if row:self.remove_watch(db,row[0])
            return 200,dict(ok=True),None
        if path=='/orders/create':
            # Гость оформляет заказ без входа; вошедший покупатель подтверждает действие CSRF-токеном сессии.
            if user and not hmac.compare_digest(user['csrf'],csrf or ''):raise Error('Обновите страницу и повторите действие.',403)
            return self.create_order(db,data,user,ip)
        if path=='/leads/create':
            if user and not hmac.compare_digest(user['csrf'],csrf or ''):raise Error('Обновите страницу и повторите действие.',403)
            return self.create_lead(db,data,user,ip)
        if not user:raise Error('Войдите в личный кабинет.',401)
        if not hmac.compare_digest(user['csrf'],csrf or ''):raise Error('Обновите страницу и повторите действие.',403)
        uid=user['id'];self.limit(db,'mutations:'+uid,300,3600)
        if path=='/logout':
            db.execute('DELETE FROM sessions WHERE digest=?',(digest(cookie),));return 200,dict(user=None),''
        if path=='/password/change':
            self.limit(db,'password-change:'+uid,10,900)
            if user['password_hash'] and not passwords.verify(data.get('currentPassword'),user['password_hash']):raise Error('Текущий пароль не подошёл.')
            self.new_password(data.get('password'))
            db.execute('UPDATE users SET password_hash=? WHERE id=?',(passwords.encode(data['password']),uid))
            db.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
            db.execute('DELETE FROM challenges WHERE email=?',(user['email'],))
            return self.session_response(db,uid,cookie)
        if path=='/email/start':
            self.limit(db,'email-verify:'+uid,3,900)
            challenge=token();self.start_challenge(db,user['email'],'email',challenge)
            return 200,dict(challenge=challenge,mailMode=self.mail_config['mode']),None
        if path=='/email/verify':
            row=self.check_challenge(db,data,'email',user['email'])
            db.execute('UPDATE users SET email_verified=1 WHERE id=?',(uid,))
            db.execute('DELETE FROM challenges WHERE id=?',(row['id'],))
        elif path=='/profile':
            values=[field(data,key,limit) for key,limit in [('name',80),('phone',30),('city',100),('address',300)]]
            db.execute('UPDATE users SET name=?,phone=?,city=?,address=? WHERE id=?',(*values,uid))
        elif path=='/favorites/merge':
            ids=data.get('ids')
            if not isinstance(ids,list) or len(ids)>500 or any(not isinstance(m,str) or len(m)>150 for m in ids):raise Error('Слишком большой список.')
            existing={r[0] for r in db.execute('SELECT model_id FROM favorites WHERE user_id=?',(uid,))}
            incoming={self.catalog.canonical(m) for m in ids if self.catalog.item(m)}
            if len(existing | incoming)>500:raise Error('В избранном может быть до 500 украшений.')
            for model in ids:
                if item:=self.catalog.item(model):db.execute('INSERT OR IGNORE INTO favorites VALUES(?,?,?)',(uid,item['modelId'],time.time()))
        elif path=='/favorites/set':
            item=self.selected_item(data);model=item['modelId']
            if data.get('saved') is True:
                if db.execute('SELECT count(*) FROM favorites WHERE user_id=?',(uid,)).fetchone()[0]>=500:raise Error('В избранном уже 500 украшений.')
                db.execute('INSERT OR IGNORE INTO favorites VALUES(?,?,?)',(uid,model,time.time()))
            else:
                for row in db.execute('SELECT model_id FROM favorites WHERE user_id=?',(uid,)).fetchall():
                    if self.catalog.canonical(row[0])==model:db.execute('DELETE FROM favorites WHERE user_id=? AND model_id=?',(uid,row[0]))
        elif path=='/wishlists/create':
            if db.execute('SELECT count(*) FROM wishlists WHERE user_id=?',(uid,)).fetchone()[0]>=20:raise Error('Можно создать до 20 списков.')
            db.execute('INSERT INTO wishlists(id,user_id,title,note,created) VALUES(?,?,?,?,?)',(token(),uid,field(data,'title',80,True),field(data,'note',500),time.time()))
        elif path.startswith('/wishlists/'):
            row=self.owned_list(db,uid,data);lid=row['id'];action=path.rsplit('/',1)[1]
            if action=='update':db.execute('UPDATE wishlists SET title=?,note=? WHERE id=?',(field(data,'title',80,True),field(data,'note',500),lid))
            elif action=='delete':db.execute('DELETE FROM wishlists WHERE id=?',(lid,))
            elif action=='share':db.execute('UPDATE wishlists SET share_token=? WHERE id=?',(row['share_token'] or token() if data.get('enabled') is True else None,lid))
            elif action=='add':
                item=self.selected_item(data)
                if db.execute('SELECT count(*) FROM wishlist_items WHERE list_id=?',(lid,)).fetchone()[0]>=100:raise Error('В одном списке может быть до 100 украшений.')
                db.execute('INSERT OR IGNORE INTO wishlist_items VALUES(?,?,?,?)',(lid,item['modelId'],item['sourceId'],time.time()))
            elif action=='remove':db.execute('DELETE FROM wishlist_items WHERE list_id=? AND model_id=? AND source_id=?',(lid,field(data,'modelId',150,True),field(data,'sourceId',150)))
            elif action=='email':
                if not user['email_verified']:raise Error('Сначала подтвердите почту в разделе «Мои данные».')
                recipient=email(data.get('email'));self.limit(db,'share-mail:'+uid,5,3600);self.limit(db,'recipient:'+recipient,10,86400)
                items=self.items(db,lid)
                if not items:raise Error('Сначала добавьте украшения в список.')
                self.enqueue(db,recipient,'wishlist',dict(title=row['title'],note=row['note'],items=items,shareUrl=self.url+'/wishlist.html?share='+row['share_token'] if row['share_token'] else None),uid)
            else:raise Error('Действие не найдено.',404)
        elif path=='/watches/add':
            item=self.selected_item(data)
            if db.execute('SELECT count(*) FROM watches WHERE user_id=?',(uid,)).fetchone()[0]>=100:raise Error('Можно следить за 100 ценами.')
            db.execute('INSERT OR IGNORE INTO watches(id,user_id,model_id,source_id,last_price,unsubscribe,created) VALUES(?,?,?,?,?,?,?)',(token(),uid,item['modelId'],item['sourceId'],round(item['price']*100),token(),time.time()))
        elif path=='/watches/remove':
            row=db.execute('SELECT id FROM watches WHERE id=? AND user_id=?',(field(data,'watchId',100,True),uid)).fetchone()
            if not row:raise Error('Подписка не найдена.',404)
            self.remove_watch(db,row[0])
        else:raise Error('Действие не найдено.',404)
        return 200,self.state(db,self.user_session(db,cookie)),None
    def notify(self,kind):
        """Адреса менеджеров для уведомлений: из настроек админки, иначе из UM_ORDER_EMAIL."""
        values=(self.settings() or {}).get('notify_'+kind) or ([self.order_email] if self.order_email else [])
        out=[]
        for value in values:
            try:out.append(email(value))
            except Error:pass
        return out[:5]
    def create_lead(self,db,data,user,ip):
        self.limit(db,'lead-ip:'+ip,20,3600)
        kind=data.get('kind')
        if kind not in LEADS:raise Error('Неизвестный тип заявки.')
        if data.get('consent') is not True:raise Error('Подтвердите согласие на обработку персональных данных.')
        name=field(data,'name',80,True);address=field(data,'email',254);mail=email(address) if address else ''
        raw=field(data,'phone',30);tel=phone(raw) if raw else ''
        if kind=='hint':
            if not mail:raise Error('Укажите почту, на которую отправить подсказку.')
        elif not tel:raise Error('Укажите телефон с кодом, например +7 900 000-00-00.')
        self.limit(db,'lead-contact:'+(tel or mail),10,3600)
        message=field(data,'comment',1000);page=field(data,'page',300)
        product=''
        if data.get('modelId'):
            line=self.catalog.order_line(field(data,'modelId',150,True),field(data,'sourceId',150)) or self.catalog.item(field(data,'modelId',150,True))
            if line:product=json.dumps({k:line.get(k) for k in ['modelId','sourceId','name','article','size','price','url','image']},ensure_ascii=False)
        row=db.execute("SELECT value FROM counters WHERE name='lead'").fetchone();value=(row[0] if row else 1000)+1
        db.execute("INSERT INTO counters(name,value) VALUES('lead',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(value,))
        number='З-'+str(value);now=time.time();lid=token()
        db.execute('INSERT INTO leads(id,number,kind,name,phone,email,message,product,page,consent_version,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(lid,number,kind,name,tel,mail,message,product,page,ORDER_CONSENT,now,now))
        payload=dict(number=number,kind=LEADS[kind],name=name,phone=tel,email=mail,message=message,product=json.loads(product) if product else None)
        for n,recipient in enumerate(self.notify('lead')):
            self.enqueue(db,recipient,'lead-manager',payload,dedupe='lead:'+lid+':'+str(n))
        return 200,dict(lead=dict(number=number,kind=LEADS[kind])),None
    def order_line(self,row):
        if not isinstance(row,dict):raise Error('Проверьте состав заказа.')
        qty=row.get('qty',1)
        if not isinstance(qty,int) or isinstance(qty,bool) or not 1<=qty<=10:raise Error('Проверьте количество украшений.')
        line=self.catalog.order_line(field(row,'modelId',150,True),field(row,'sourceId',150))
        if not line:raise Error('Украшение или его размер больше не продаётся. Обновите корзину.',409)
        if line['stock']<qty:raise Error('«'+line['name']+'» сейчас нет в нужном количестве. Обновите корзину.',409)
        line['qty']=qty;return line
    def create_order(self,db,data,user,ip):
        self.limit(db,'order-ip:'+ip,20,3600)
        kind=data.get('kind')
        if kind not in ['cart','one-click']:raise Error('Неизвестный тип заказа.')
        if data.get('consent') is not True:raise Error('Подтвердите согласие на обработку персональных данных.')
        name=field(data,'name',80,True);tel=phone(field(data,'phone',30,True));self.limit(db,'order-phone:'+tel,10,3600)
        address=field(data,'email',254);mail=email(address) if address else ''
        rows=data.get('items')
        if not isinstance(rows,list) or not 1<=len(rows)<=30:raise Error('Корзина пуста. Добавьте украшения и повторите.')
        if kind=='one-click' and len(rows)!=1:raise Error('Для покупки в 1 клик выберите одно украшение.')
        lines=[];seen=set()
        for row in rows:
            line=self.order_line(row);key=(line['modelId'],line['sourceId'])
            if key in seen:raise Error('Одно украшение указано дважды. Обновите корзину.')
            seen.add(key);lines.append(line)
        if kind=='one-click':delivery=payment='consult';salon=street=comment=''
        else:
            delivery=data.get('delivery');payment=data.get('payment');config=self.settings() or {}
            allowed=config.get('delivery') or {};pay=config.get('payment') or {}
            if delivery not in ['pickup','courier'] or allowed.get(delivery) is False:raise Error('Выберите способ получения.')
            if payment not in ['online','on-receipt'] or pay.get(payment.replace('-','_')) is False:raise Error('Выберите способ оплаты.')
            salon=field(data,'salon',200) if delivery=='pickup' else ''
            if delivery=='pickup' and salon not in self.catalog.salons:raise Error('Выберите салон для самовывоза.')
            street=field(data,'address',300,True) if delivery=='courier' else ''
            comment=field(data,'comment',1000)
        amount=sum(l['price']*l['qty'] for l in lines)
        rules=(self.settings() or {}).get('delivery') or {}
        fee=int(rules.get('courier_price') or 0) if delivery=='courier' and not (rules.get('free_from') and amount>=rules['free_from']) else 0
        amount+=fee
        row=db.execute("SELECT value FROM counters WHERE name='order'").fetchone();value=(row[0] if row else 1000)+1
        db.execute("INSERT INTO counters(name,value) VALUES('order',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(value,))
        number='ЮМ-'+str(value);oid=token();now=time.time()
        db.execute('INSERT INTO shop_orders(id,number,user_id,kind,status,payment,payment_status,delivery,salon,address,name,phone,email,comment,amount,items,consent_version,created,delivery_fee) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (oid,number,user['id'] if user else None,kind,'new',payment,'pending' if payment=='online' else 'none',delivery,salon,street,name,tel,mail,comment,round(amount),json.dumps(lines,ensure_ascii=False),ORDER_CONSENT,now,fee))
        order=self.order_view(db.execute('SELECT * FROM shop_orders WHERE id=?',(oid,)).fetchone())
        if mail:
            self.limit(db,'order-mail:'+mail,5,3600)
            intro=((self.settings() or {}).get('mail') or {}).get('order_intro','')
            self.enqueue(db,mail,'order',dict(order,intro=intro),user['id'] if user else None,dedupe='order:'+oid)
        for n,recipient in enumerate(self.notify('order')):
            self.enqueue(db,recipient,'order-manager',dict(order,name=name,phone=tel,email=mail,comment=comment),dedupe='order-manager:'+oid+':'+str(n))
        return 200,dict(order=order),None
    def order_view(self,row):
        items=json.loads(row['items'])
        status=('Заявка принята, менеджер перезвонит' if row['kind']=='one-click' else 'Принят, ждёт подтверждения менеджера') if row['status']=='new' else STATUS[row['status']]
        payable=row['payment']=='online' and row['payment_status']=='pending' and row['status'] in ['new','confirmed']
        if payable:status+=' · ожидает оплаты'
        place=('Ленина, 81 · студия обручальных колец' if 'бручальн' in row['salon'] else re.sub(r'/\d+$','',row['salon'])) if row['delivery']=='pickup' else row['address']
        return dict(number=row['number'],created=row['created'],kind=row['kind'],status=status,amount=row['amount'],deliveryFee=row['delivery_fee'] if 'delivery_fee' in row.keys() else 0,delivery=DELIVERY[row['delivery']],place=place,payment=PAYMENT[row['payment']],payable=payable,status_key=row['status'],
                    items=[dict(name=i['name'],url=i['url'],image=i['image'],price=i['price'],qty=i['qty'],article=i.get('article',''),sizeLabel=' · '.join(x for x in [('Проба '+i['assay']) if i.get('assay') else '',('Размер '+i['size'].replace('.',',')) if i.get('size') else '',(i['weight']+' г') if i.get('weight') else '',str(i['qty'])+' шт.'] if x)) for i in items])
    def new_password(self,value):
        if not passwords.validate(value):raise Error('Пароль должен содержать от 12 до 128 символов.')
    def session_response(self,db,uid,old_cookie):
        session=token();db.execute('DELETE FROM sessions WHERE digest=?',(digest(old_cookie),))
        db.execute('INSERT INTO sessions VALUES(?,?,?,?)',(digest(session),uid,token(),time.time()+30*86400))
        return 200,self.state(db,self.user_session(db,session)),session
    def start_challenge(self,db,address,purpose,challenge):
        code=str(secrets.randbelow(10**8)).zfill(8)
        proof=hmac.new(self.secret,(challenge+code).encode(),hashlib.sha256).hexdigest()
        db.execute('DELETE FROM challenges WHERE email=? AND purpose=?',(address,purpose))
        db.execute('INSERT INTO challenges(id,email,digest,expires,purpose) VALUES(?,?,?,?,?)',(challenge,address,proof,time.time()+600,purpose))
        self.enqueue(db,address,purpose,dict(code=code,challenge=challenge,expires=time.time()+600))
    def check_challenge(self,db,data,purpose,address=None):
        challenge=field(data,'challenge',100,True);code=field(data,'code',8,True)
        row=db.execute('SELECT * FROM challenges WHERE id=? AND purpose=?',(challenge,purpose)).fetchone()
        if not row or row['expires']<time.time() or row['attempts']>=5 or (address and row['email']!=address):raise Error('Код не подошёл или истёк. Запросите новый.')
        db.execute('UPDATE challenges SET attempts=attempts+1 WHERE id=?',(challenge,))
        proof=hmac.new(self.secret,(challenge+code).encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(row['digest'],proof):raise Error('Код не подошёл. Проверьте письмо.')
        return row
    def remove_watch(self,db,watch):
        db.execute("DELETE FROM mail WHERE watch_id=? AND status IN ('pending','sending')",(watch,));db.execute('DELETE FROM watches WHERE id=?',(watch,))
    def scan_prices(self):
        with self.db() as db:
            for row in db.execute('SELECT w.*,u.email FROM watches w JOIN users u ON u.id=w.user_id WHERE u.email_verified=1').fetchall():
                item=self.catalog.item(row['model_id'],row['source_id'])
                if not item:continue
                price=round(item['price']*100)
                if price==row['last_price']:continue
                version=row['version']+1
                self.enqueue(db,row['email'],'price',dict(item=item,old=row['last_price']/100,new=price/100,priceBasis='Выбранный экземпляр' if row['source_id'] else 'Минимальная цена модели: зависит от доступных размеров и экземпляров.',unsubscribe=self.url+'/account.html?unsubscribe='+row['unsubscribe']),row['user_id'],row['id'],row['id']+':'+str(version))
                db.execute('UPDATE watches SET last_price=?,version=? WHERE id=?',(price,version,row['id']))
            now=time.time()
            db.execute('DELETE FROM challenges WHERE expires<?',(now,));db.execute('DELETE FROM sessions WHERE expires<?',(now,));db.execute('DELETE FROM limits WHERE expires<?',(now,))
            db.execute("DELETE FROM mail WHERE created<? AND status IN ('sent','preview','failed')",(now-30*86400,))
    def send_one(self):
        # Persist the lease before network I/O. Retries reuse the same Message-ID.
        with self.db() as db:
            row=db.execute("SELECT * FROM mail WHERE (status='pending' OR (status='sending' AND lease<?)) AND available<=? ORDER BY id LIMIT 1",(time.time(),time.time())).fetchone()
            if not row:return False
            job=dict(row);job['payload']=json.loads(job['payload']);job['message_id']=hashlib.sha256(self.secret).hexdigest()[:16]+'-'+str(job['id'])
            if job['kind'] in ['login','reset','email'] and (job['payload'].get('expires',0)<time.time() or not db.execute('SELECT 1 FROM challenges WHERE id=?',(job['payload'].get('challenge'),)).fetchone()):
                db.execute('DELETE FROM mail WHERE id=?',(job['id'],));return True
            db.execute("UPDATE mail SET status='sending',lease=? WHERE id=?",(time.time()+120,job['id']))
        try:status=deliver(self.mail_config,job,self.directory)
        except Exception:
            attempts=job['attempts']+1
            with self.db() as db:db.execute('UPDATE mail SET attempts=?,status=?,available=?,lease=NULL WHERE id=?',(attempts,'failed' if attempts>=8 else 'pending',time.time()+min(3600,30*2**attempts),job['id']))
        else:
            with self.db() as db:db.execute('UPDATE mail SET status=?,payload=?,lease=NULL WHERE id=?',(status,'{}',job['id']))
        return True
