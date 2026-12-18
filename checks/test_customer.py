"""Meaningful account boundary and price-event tests, with no real email delivery."""
import io,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from customer.service import Service
from customer.server import App
from customer.content import Content
from customer.mail import render

class CustomerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.path=self.root/'data.js';self.snapshot()
        self.s=Service(self.root/'private',self.path,'http://127.0.0.1:8767',{'mode':'file','from':'noreply@example.test'})
        self.app=App(self.s,self.root,Content(self.root/'content',self.root));self.cookie='';self.csrf=''
    def snapshot(self,price=100,other=150,missing=False):
        products=[] if missing else [dict(id='model-a',n='Кольцо <А>',art='A',p=price,st=[1,1],img='a.jpg')]
        offers=[] if missing else [dict(id='sku-a',modelId='model-a',price=price,stock=[1,0],size='16',weight='2'),dict(id='sku-b',modelId='model-a',price=other,stock=[0,1],size='17',weight='3')]
        self.path.write_text('window.UM_PRODUCTS = '+json.dumps(products)+';\nwindow.UM_1C_OFFERS = '+json.dumps(offers)+';\nwindow.UM_MODEL_ALIASES = '+json.dumps({'old-a':'model-a'})+';')
    def call(self,path,data=None,cookie=None,csrf=None,origin='http://127.0.0.1:8767'):
        path,_,query=path.partition('?');body=json.dumps(data).encode() if data is not None else b''
        env=dict(PATH_INFO='/api/account'+path,QUERY_STRING=query,REQUEST_METHOD='POST' if data is not None else 'GET',CONTENT_TYPE='application/json',CONTENT_LENGTH=str(len(body)),HTTP_ORIGIN=origin,HTTP_COOKIE='um_session='+(self.cookie if cookie is None else cookie),HTTP_X_CSRF_TOKEN=self.csrf if csrf is None else csrf,REMOTE_ADDR='127.0.0.1',**{'wsgi.input':io.BytesIO(body)})
        received={}
        def start(status,headers):received.update(status=int(status[:3]),headers=dict(headers))
        result=json.loads(b''.join(self.app(env,start)))
        return received['status'],result,received['headers']
    password='Correct horse кольцо 72'
    def login(self,address='test@example.test'):
        with self.s.db() as db:exists=db.execute('SELECT 1 FROM users WHERE email=?',(address,)).fetchone()
        status,state,headers=self.call('/auth/login' if exists else '/auth/register',dict(email=address,password=self.password,consent=True));self.assertEqual(status,200)
        self.cookie=headers['Set-Cookie'].split(';')[0].split('=',1)[1];self.csrf=state['csrf']
        if not state['user']['emailVerified']:
            _,r,_=self.call('/email/start',{})
            with self.s.db() as db:code=json.loads(db.execute("SELECT payload FROM mail WHERE kind='email' ORDER BY id DESC LIMIT 1").fetchone()[0])['code']
            status,state,_=self.call('/email/verify',dict(challenge=r['challenge'],code=code));self.assertEqual(status,200)
        return state
    def test_login_session_csrf_logout(self):
        self.assertEqual(self.call('/profile',{'name':'x'})[0],401)
        state=self.login();self.assertEqual(state['user']['email'],'test@example.test')
        self.assertEqual(self.call('/profile',{'name':'Аня'},csrf='wrong')[0],403)
        self.assertEqual(self.call('/profile',{'name':'Аня'},origin='https://attacker.test')[0],403)
        self.assertEqual(self.call('/profile',{'name':'Аня'})[1]['user']['name'],'Аня')
        old=self.cookie;self.call('/logout',{});self.assertIsNone(self.call('/me',cookie=old)[1]['user'])
    def test_otp_attempts_persist_expiry_and_replay(self):
        self.login('one@example.test')
        _,r,_=self.call('/auth/start',{'email':'one@example.test'})
        with self.s.db() as db:code=json.loads(db.execute('SELECT payload FROM mail ORDER BY id DESC LIMIT 1').fetchone()[0])['code']
        wrong='00000000' if code!='00000000' else '11111111'
        for _ in range(5):self.assertEqual(self.call('/auth/verify',{'challenge':r['challenge'],'code':wrong,'password':self.password})[0],400)
        self.assertEqual(self.call('/auth/verify',{'challenge':r['challenge'],'code':code,'password':self.password})[0],400)
        self.login('two@example.test')
        self.assertEqual(self.call('/auth/verify',{'challenge':r['challenge'],'code':code,'password':self.password})[0],400)
        with self.s.db() as db:db.execute('UPDATE sessions SET expires=0')
        self.assertIsNone(self.call('/me')[1]['user'])
    def test_restart_keeps_data_and_expires_challenge(self):
        self.login();self.call('/favorites/set',{'modelId':'model-a','saved':True})
        other=Service(self.root/'private',self.path,self.s.url,self.s.mail_config)
        self.assertEqual(other.request('GET','/me',{},self.cookie,'','127.0.0.1')[1]['favorites'],['model-a'])
        _,r,_=self.call('/auth/start',{'email':'test@example.test'})
        with self.s.db() as db:
            code=json.loads(db.execute('SELECT payload FROM mail ORDER BY id DESC LIMIT 1').fetchone()[0])['code']
            db.execute('UPDATE challenges SET expires=0 WHERE id=?',(r['challenge'],))
        self.assertEqual(self.call('/auth/verify',{'challenge':r['challenge'],'code':code,'password':self.password})[0],400)

    def test_rate_limit_and_consent(self):
        self.assertEqual(self.call('/auth/register',{'email':'one@example.test','password':self.password})[0],400)
        for _ in range(3):self.assertEqual(self.call('/auth/start',{'email':'one@example.test'})[0],200)
        self.assertEqual(self.call('/auth/start',{'email':'one@example.test'})[0],429)
        for _ in range(10):self.assertEqual(self.call('/auth/login',{'email':'missing@example.test','password':'incorrect'})[0],401)
        self.assertEqual(self.call('/auth/login',{'email':'missing@example.test','password':'incorrect'})[0],429)

    def test_password_login_change_and_hash_storage(self):
        self.login();old=self.cookie
        status,_,_=self.call('/auth/login',{'email':'test@example.test','password':'wrong'});self.assertEqual(status,401)
        self.assertEqual(self.call('/password/change',{'currentPassword':'wrong','password':'another long password'})[0],400)
        self.assertEqual(self.call('/password/change',{'currentPassword':self.password,'password':'short'})[0],400)
        status,state,headers=self.call('/password/change',{'currentPassword':self.password,'password':'another long password'});self.assertEqual(status,200)
        self.assertIsNone(self.call('/me',cookie=old)[1]['user'])
        self.assertEqual(self.call('/auth/login',{'email':'test@example.test','password':self.password})[0],401)
        self.assertEqual(self.call('/auth/login',{'email':'TEST@example.test','password':'another long password'})[0],200)
        self.assertNotIn('password_hash',json.dumps(state))
        with self.s.db() as db:
            encoded=db.execute('SELECT password_hash FROM users').fetchone()[0]
            self.assertTrue(encoded.startswith('scrypt$'));self.assertNotIn('another long password',encoded)

    def test_reset_revokes_sessions_preserves_favorites_and_prevents_replay(self):
        self.login();old=self.cookie;self.call('/favorites/set',{'modelId':'model-a','saved':True})
        _,r,_=self.call('/auth/start',{'email':'test@example.test'})
        with self.s.db() as db:code=json.loads(db.execute("SELECT payload FROM mail WHERE kind='reset' ORDER BY id DESC LIMIT 1").fetchone()[0])['code']
        status,state,_=self.call('/auth/verify',{'challenge':r['challenge'],'code':code,'password':'reset long password'});self.assertEqual(status,200);self.assertEqual(state['favorites'],['model-a'])
        self.assertIsNone(self.call('/me',cookie=old)[1]['user'])
        self.assertEqual(self.call('/auth/verify',{'challenge':r['challenge'],'code':code,'password':self.password})[0],400)
        self.assertEqual(self.call('/auth/register',{'email':'test@example.test','password':self.password,'consent':True})[0],409)

    def test_unverified_account_cannot_send_mail_to_others(self):
        _,state,headers=self.call('/auth/register',{'email':'unverified@example.test','password':self.password,'consent':True})
        self.cookie=headers['Set-Cookie'].split(';')[0].split('=',1)[1];self.csrf=state['csrf']
        self.assertFalse(state['user']['emailVerified'])
        lid=self.call('/wishlists/create',{'title':'Мой выбор'})[1]['wishlists'][0]['id']
        self.call('/wishlists/add',{'listId':lid,'modelId':'model-a'})
        self.assertEqual(self.call('/wishlists/email',{'listId':lid,'email':'other@example.test'})[0],400)
        self.call('/watches/add',{'modelId':'model-a'});self.snapshot(80);self.s.scan_prices()
        with self.s.db() as db:self.assertEqual(db.execute("SELECT count(*) FROM mail WHERE kind='price'").fetchone()[0],0)

    def test_favorites_alias_merge_and_owner(self):
        self.login();self.call('/favorites/merge',{'ids':['old-a','model-a','missing']});self.assertEqual(self.call('/me')[1]['favorites'],['model-a'])
        cookie,csrf=self.cookie,self.csrf;self.cookie='';self.csrf='';self.login('other@example.test');self.assertEqual(self.call('/me')[1]['favorites'],[])
        self.cookie,self.csrf=cookie,csrf;self.assertEqual(self.call('/me')[1]['favorites'],['model-a'])
        self.call('/favorites/set',{'modelId':'old-a','saved':False});self.assertEqual(self.call('/me')[1]['favorites'],[])
    def create_list(self):
        self.login();state=self.call('/wishlists/create',{'title':'Подарки','note':'Для меня'})[1];lid=state['wishlists'][0]['id']
        self.call('/wishlists/add',{'listId':lid,'modelId':'model-a','sourceId':'sku-a'});return lid
    def test_wishlist_private_share_revoke_and_owner(self):
        lid=self.create_list();self.assertIsNone(self.call('/me')[1]['wishlists'][0]['shareUrl'])
        state=self.call('/wishlists/share',{'listId':lid,'enabled':True})[1];token=state['wishlists'][0]['shareUrl'].split('=')[1]
        status,shared,_=self.call('/share?token='+token,cookie='');self.assertEqual(status,200);self.assertEqual(set(shared),{'title','note','items'});self.assertEqual(shared['items'][0]['sourceId'],'sku-a')
        cookie,csrf=self.cookie,self.csrf;self.cookie='';self.csrf='';self.login('other@example.test');self.assertEqual(self.call('/wishlists/delete',{'listId':lid})[0],404)
        self.cookie,self.csrf=cookie,csrf;self.call('/wishlists/share',{'listId':lid,'enabled':False});self.assertEqual(self.call('/share?token='+token)[0],404)
        self.call('/wishlists/email',{'listId':lid,'email':'friend@example.test'})
        self.assertIsNone(self.call('/me')[1]['wishlists'][0]['shareUrl'])
    def test_price_cycles_exact_variant_and_no_duplicates(self):
        self.login();self.call('/watches/add',{'modelId':'model-a'});self.call('/watches/add',{'modelId':'model-a','sourceId':'sku-b'})
        self.s.scan_prices();self.snapshot(80,150);self.s.scan_prices();self.s.scan_prices();self.snapshot(100,140);self.s.scan_prices()
        with self.s.db() as db:
            rows=db.execute("SELECT payload FROM mail WHERE kind='price'").fetchall()
            self.assertEqual(len(rows),3);events=[json.loads(r[0]) for r in rows];self.assertEqual([(r['old'],r['new']) for r in events],[(100,80),(80,100),(150,140)])
        self.snapshot(missing=True);self.s.scan_prices()
        with self.s.db() as db:self.assertEqual(db.execute("SELECT count(*) FROM mail WHERE kind='price'").fetchone()[0],3)
    def test_unsubscribe_confirmation_and_pending_cancellation(self):
        self.login();self.call('/watches/add',{'modelId':'model-a'});self.snapshot(80);self.s.scan_prices()
        with self.s.db() as db:token=db.execute('SELECT unsubscribe FROM watches').fetchone()[0]
        self.assertEqual(self.call('/unsubscribe?token='+token)[0],404)
        self.assertEqual(len(self.call('/me')[1]['watches']),1)
        self.call('/unsubscribe',{'token':token},cookie='');self.assertEqual(self.call('/me')[1]['watches'],[])
        with self.s.db() as db:self.assertEqual(db.execute("SELECT count(*) FROM mail WHERE kind='price'").fetchone()[0],0)
    def test_mail_retry_and_private_outbox(self):
        lid=self.create_list();self.call('/wishlists/email',{'listId':lid,'email':'friend@example.test'})
        self.s.send_one() # consumed login challenges are discarded before delivery
        with patch('customer.service.deliver',side_effect=OSError('test')):self.s.send_one()
        with self.s.db() as db:
            row=db.execute("SELECT * FROM mail WHERE kind='wishlist'").fetchone();self.assertEqual(row['status'],'pending');self.assertEqual(row['attempts'],1)
            db.execute('UPDATE mail SET available=0')
        for _ in range(4):self.s.send_one()
        self.assertTrue(list((self.root/'private/outbox').glob('*.eml')))
        html=render('wishlist',dict(title='<script>',items=[self.s.catalog.item('model-a')],note='<img onerror=1>'))[2]
        self.assertNotIn('<script>',html);self.assertNotIn('<img onerror',html);self.assertIn('&lt;А&gt;',html)
    def test_legacy_schema_migration_keeps_existing_account(self):
        import sqlite3
        from customer.service import digest
        folder=self.root/'legacy';folder.mkdir()
        db=sqlite3.connect(folder/'accounts.sqlite3')
        db.executescript("CREATE TABLE users(id TEXT PRIMARY KEY,email TEXT NOT NULL UNIQUE,name TEXT NOT NULL DEFAULT '',phone TEXT NOT NULL DEFAULT '',city TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',created REAL NOT NULL,consent_version TEXT NOT NULL); CREATE TABLE sessions(digest TEXT PRIMARY KEY,user_id TEXT NOT NULL,csrf TEXT NOT NULL,expires REAL NOT NULL); CREATE TABLE favorites(user_id TEXT NOT NULL,model_id TEXT NOT NULL,created REAL NOT NULL,PRIMARY KEY(user_id,model_id));")
        db.execute('INSERT INTO users(id,email,created,consent_version) VALUES(?,?,?,?)',('legacy','legacy@example.test',time.time(),'old'))
        db.execute('INSERT INTO sessions VALUES(?,?,?,?)',(digest('old-session'),'legacy','old-csrf',time.time()+600))
        db.execute('INSERT INTO favorites VALUES(?,?,?)',('legacy','old-a',time.time()));db.commit();db.close()
        migrated=Service(folder,self.path,self.s.url,self.s.mail_config)
        state=migrated.request('GET','/me',{},'old-session','','local')[1]
        self.assertFalse(state['user']['hasPassword']);self.assertTrue(state['user']['emailVerified']);self.assertEqual(state['favorites'],['model-a'])
        status,state,_=migrated.request('POST','/password/change',{'password':self.password},'old-session','old-csrf','local')
        self.assertEqual(status,200);self.assertTrue(state['user']['hasPassword']);self.assertEqual(state['favorites'],['model-a'])
        self.assertEqual(migrated.request('POST','/auth/login',{'email':'legacy@example.test','password':self.password},'','','local')[0],200)

    def test_static_cannot_serve_private_or_traverse(self):
        for path in ['/../private/accounts.sqlite3','/.env','/private/accounts.sqlite3','/data.js/../../secret']:
            statuses=[];list(self.app({'PATH_INFO':path,'REQUEST_METHOD':'GET'},lambda s,h:statuses.append(s)));self.assertTrue(statuses[0].startswith('404'))

    def order(self,**changes):
        data=dict(kind='cart',consent=True,name='Покупатель',phone='8 900 000-00-00',email='buyer@example.test',delivery='courier',address='Тюмень, Тестовая, 1',payment='online',items=[dict(modelId='old-a',sourceId='sku-a',qty=1,price=1)])
        data.update(changes);return data
    def test_guest_order_uses_server_price_and_checks_stock(self):
        status,result,_=self.call('/orders/create',self.order());self.assertEqual(status,200)
        order=result['order'];self.assertEqual(order['number'],'ЮМ-1001');self.assertEqual(order['amount'],100);self.assertTrue(order['payable'])
        self.assertEqual(order['items'][0]['sizeLabel'],'Размер 16 · 2 г · 1 шт.')
        self.assertEqual(self.call('/orders/create',self.order())[1]['order']['number'],'ЮМ-1002')
        self.assertEqual(self.call('/orders/create',self.order(items=[dict(modelId='model-a',sourceId='sku-a',qty=2)]))[0],409)
        self.assertEqual(self.call('/orders/create',self.order(items=[dict(modelId='model-a',sourceId='missing',qty=1)]))[0],409)
        self.assertEqual(self.call('/orders/create',self.order(items=[dict(modelId='model-a',qty=1)]))[0],409)
        self.assertEqual(self.call('/orders/create',self.order(consent=False))[0],400)
        self.assertEqual(self.call('/orders/create',self.order(address=''))[0],400)
        self.assertEqual(self.call('/orders/create',self.order(phone='12'))[0],400)
        self.assertEqual(self.call('/orders/create',self.order(kind='one-click',items=[dict(modelId='model-a',sourceId='sku-a'),dict(modelId='model-a',sourceId='sku-b')]))[0],400)
        self.assertEqual(self.call('/orders/create',self.order(),origin='https://attacker.test')[0],403)
        with self.s.db() as db:
            row=db.execute("SELECT * FROM shop_orders WHERE number='ЮМ-1001'").fetchone()
            self.assertEqual((row['phone'],row['user_id'],row['payment_status']),('+79000000000',None,'pending'))
            self.assertEqual(db.execute("SELECT count(*) FROM mail WHERE kind='order'").fetchone()[0],2)
    def test_signed_in_order_history_and_csrf(self):
        self.call('/orders/create',self.order(name='Гость'))
        self.login()
        self.assertEqual(self.call('/orders/create',self.order(),csrf='wrong')[0],403)
        status,result,_=self.call('/orders/create',self.order(kind='one-click',email='',items=[dict(modelId='model-a',sourceId='sku-b',qty=1)]));self.assertEqual(status,200)
        orders=self.call('/me')[1]['orders'];self.assertEqual([o['number'] for o in orders],['ЮМ-1002'])
        self.assertEqual((orders[0]['amount'],orders[0]['payable'],orders[0]['delivery']),(150,False,'Согласует менеджер'))
        self.login('other@example.test');self.assertEqual(self.call('/me')[1]['orders'],[])
    def test_pickup_order_salon_and_manager_mail(self):
        self.path.write_text(self.path.read_text()+'\nwindow.UM_SALONS = '+json.dumps([dict(addr='Ленина, 83/2'),dict(addr='Обручальный салон (магазин № 5)')])+';')
        with patch.dict('os.environ',{'UM_ORDER_EMAIL':'manager@example.test'}):
            s=Service(self.root/'private',self.path,self.s.url,self.s.mail_config)
        self.assertEqual(s.request('POST','/orders/create',self.order(delivery='pickup',salon='Нет такого'),'','','127.0.0.1')[0],400)
        status,result,_=s.request('POST','/orders/create',self.order(delivery='pickup',salon='Обручальный салон (магазин № 5)',payment='on-receipt',comment='Позвоните\nпосле 18'),'','','127.0.0.1')
        self.assertEqual(status,200);self.assertEqual(result['order']['place'],'Ленина, 81 · студия обручальных колец');self.assertFalse(result['order']['payable'])
        with s.db() as db:payload=json.loads(db.execute("SELECT payload FROM mail WHERE kind='order-manager'").fetchone()[0])
        self.assertEqual((payload['phone'],payload['comment']),('+79000000000','Позвоните\nпосле 18'))
        title,text,markup=render('order-manager',payload);self.assertIn('Новый заказ ЮМ-',title);self.assertIn('+79000000000',text);self.assertNotIn('<script',markup)
        title,text,markup=render('order',result['order']);self.assertIn('Заказ принят',title);self.assertNotIn('+79000000000',text)

if __name__=='__main__':unittest.main()
