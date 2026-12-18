"""Back office: roles, discounts in order prices, manual grouping, content, SEO and settings."""
import json, tempfile, unittest
from pathlib import Path
from customer.service import Service
from customer.content import Content
from customer.backoffice import Backoffice
from customer.sanitize import clean_html
from customer.rules import quote, apply_overrides

ROOT = Path(__file__).resolve().parent.parent


class BackofficeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name)
        static = self.root / 'preview'; static.mkdir()
        for name in ['index.html', 'delivery.html', 'product.html', 'catalog.html']:
            (static / name).write_text((ROOT / 'preview' / name).read_text())
        products = [dict(id='ring', n='Кольцо из серебра', c='Кольца', m='Серебро', s='Фианит', art='R1', p=1000, st=[1, 0], img='assets/r.jpg', sourceIds=['r16', 'r17']),
                    dict(id='ring-copy', n='Кольцо из серебра', c='Кольца', m='Серебро', s='Фианит', art='R1', p=1100, st=[0, 1], img='assets/r.jpg', sourceIds=['r18']),
                    dict(id='chain', n='Цепь из золота', c='Цепи', m='Красное золото', s='Без камней', art='C1', p=20000, st=[1, 1], img='assets/c.jpg', sourceIds=['c50'], w='Якорное')]
        offers = [dict(id='r16', modelId='ring', size='16', price=1000, stock=[1, 0], article='R1-16', weight='2', assay='925'),
                  dict(id='r17', modelId='ring', size='17', price=1200, stock=[0, 0], article='R1-17', weight='2', assay='925'),
                  dict(id='r18', modelId='ring-copy', size='18', price=1100, stock=[0, 1], article='R1-18', weight='2', assay='925'),
                  dict(id='c50', modelId='chain', size='50', price=20000, stock=[1, 1], article='C1-50', weight='4', assay='585')]
        salons = [dict(addr='Ленина, 83/2', sourceId='s1', aliases=['Ленина, 83']), dict(addr='Республики, 48/3', sourceId='s2', aliases=['Республики, 48'])]
        (static / 'data.js').write_text(''.join('window.' + k + ' = ' + json.dumps(v, ensure_ascii=False) + ';\n' for k, v in [('UM_PRODUCTS', products), ('UM_1C_OFFERS', offers), ('UM_SALONS', salons), ('UM_MODEL_ALIASES', {}), ('UM_DETAIL_FILES', {}), ('UM_CATALOG_SOURCE', {'date': '2026-11-30'})]))
        self.s = Service(self.root / 'private', static / 'data.js', 'http://127.0.0.1:8767', {'mode': 'file', 'from': 'noreply@example.test'})
        self.c = Content(self.root / 'private', static); self.b = Backoffice(self.c, self.s, static, self.root)
        status, result, self.session = self.b.request('POST', '/login', {'login': 'admin', 'password': 'admin'}, '', '', '1.1.1.1'); self.csrf = result['csrf']

    def get(self, path, query=None, session=None):
        return self.b.request('GET', path, query or {}, session or self.session, '', '1.1.1.1')[:2]

    def post(self, path, data, session=None, csrf=None):
        return self.b.request('POST', path, data, session or self.session, csrf or self.csrf, '1.1.1.1')[:2]

    def order(self, **extra):
        data = dict(kind='cart', consent=True, name='Покупатель', phone='89000000000', delivery='pickup', salon='Ленина, 83/2', payment='on-receipt', items=[dict(modelId='ring', sourceId='r16', qty=1)])
        data.update(extra)
        return self.s.request('POST', '/orders/create', data, '', '', '2.2.2.2')[:2]

    def test_roles_and_csrf(self):
        self.assertEqual(self.post('/staff/save', dict(login='manager1', role='manager', password='manager-pass-1', create=True))[0], 200)
        _, result, session = self.b.request('POST', '/login', {'login': 'manager1', 'password': 'manager-pass-1'}, '', '', '1.1.1.1')
        self.assertEqual(result['admin']['perms'], ['customers', 'dashboard', 'leads', 'orders', 'reports'])
        self.assertEqual(self.get('/discounts/list', session=session)[0], 403)
        self.assertEqual(self.get('/orders/list', session=session)[0], 200)
        self.assertEqual(self.post('/discounts/save', dict(name='x', percent=5), csrf='wrong')[0], 403)
        self.assertEqual(self.get('/orders/list', session='missing')[0], 401)
        status, result = self.post('/staff/save', dict(login='admin', role='manager', active=True))
        self.assertEqual(status, 400)  # нельзя снять с себя роль администратора
        self.assertEqual(self.post('/staff/save', dict(login='manager1', role='manager', active=False))[0], 200)
        self.assertEqual(self.b.request('POST', '/login', {'login': 'manager1', 'password': 'manager-pass-1'}, '', '', '1.1.1.1')[0], 403)

    def test_discount_changes_order_price_and_exclusion_wins(self):
        status, result = self.post('/discounts/save', dict(name='Серебро 20%', percent=20, priority=3, scope={'m': ['Серебро']}, active=True))
        self.assertEqual(status, 200)
        self.assertEqual(self.order()[1]['order']['amount'], 800)
        self.post('/discounts/save', dict(name='Без скидки R1', percent=0, priority=50, scope={'art': 'R1-16'}, active=True))
        self.assertEqual(self.order()[1]['order']['amount'], 1000)
        preview = self.post('/discounts/preview', dict(name='Цепи', percent=40, priority=1, scope={'c': ['Цепи'], 'w': ['Якорное']}))[1]
        self.assertEqual((preview['models'], preview['sample'][0]['price']), (1, 12000))
        config = self.b.site_config().decode()
        self.assertIn('"percent":20', config); self.assertIn('Без скидки R1', config)
        self.assertEqual(self.post('/discounts/save', dict(name='Пустая', percent=10, active=True))[0], 400)

    def test_manual_merge_split_and_hidden(self):
        self.assertEqual(self.post('/catalog/merge', dict(target='ring', source='ring-copy'))[0], 200)
        self.assertEqual(self.s.catalog.canonical('ring-copy'), 'ring')
        self.assertEqual(sorted(v['id'] for v in self.s.catalog.variants('ring')), ['r16', 'r17', 'r18'])
        status, result = self.post('/catalog/split', dict(source='ring', offers=['r18'], name='Кольцо отдельно'))
        self.assertEqual(status, 200); new_id = result['product']['id']
        self.assertEqual(self.s.catalog.order_line(new_id, 'r18')['name'], 'Кольцо отдельно')
        self.assertIsNone(self.s.catalog.order_line('ring', 'r18'))
        self.assertEqual(self.post('/catalog/save', dict(id='chain', hidden=True, labels=['hit'], description='<p>ok<script>x()</script></p>'))[0], 200)
        self.assertIsNone(self.s.catalog.order_line('chain', 'c50'))
        self.assertEqual(self.order(items=[dict(modelId='chain', sourceId='c50', qty=1)])[0], 409)
        groupings = self.get('/catalog/groupings')[1]['groupings']
        for g in groupings:
            self.post('/catalog/ungroup', dict(id=g['id']))
        self.assertEqual(self.s.catalog.canonical('ring-copy'), 'ring-copy')

    def test_orders_admin_flow(self):
        number = self.order(email='buyer@example.test')[1]['order']['number']
        self.assertEqual(self.post('/orders/status', dict(number=number, status='cancelled'))[0], 400)
        status, result = self.post('/orders/status', dict(number=number, status='ready', notify=True, message='Ждём вас'))
        self.assertEqual((status, result['order']['status']), (200, 'ready'))
        status, result = self.post('/orders/items', dict(number=number, action='price', index=0, price=900, reason='скидка салона'))
        self.assertEqual(result['order']['amount'], 900)
        self.assertEqual(self.post('/orders/items', dict(number=number, action='add', article='C1-50'))[1]['order']['amount'], 20900)
        self.assertEqual(self.post('/orders/paid', dict(number=number, paid=True, method='Карта в салоне'))[1]['order']['paymentStatus'], 'paid')
        with self.s.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM mail WHERE kind='order-status'").fetchone()[0], 1)
        self.assertIn(number, self.get('/orders/export')[1]['csv'])
        report = self.get('/reports')[1]
        self.assertEqual((report['orders'], report['revenue']), (1, 20900))

    def test_settings_control_checkout(self):
        settings = self.get('/settings')[1]['settings']
        settings['delivery'].update(courier=True, courier_price=500, free_from=5000); settings['payment']['online'] = False; settings['notify_order'] = ['manager@example.test']
        self.assertEqual(self.post('/settings/save', settings)[0], 200)
        self.assertEqual(self.order(payment='online')[0], 400)
        status, result = self.order(delivery='courier', address='Тюмень, Тестовая 1', salon='')
        self.assertEqual((status, result['order']['amount'], result['order']['deliveryFee']), (200, 1500, 500))
        with self.s.db() as db:
            self.assertEqual(db.execute("SELECT recipient FROM mail WHERE kind='order-manager'").fetchone()[0], 'manager@example.test')

    def test_articles_pages_home_and_seo(self):
        status, result = self.post('/articles/save', dict(type='news', title='График работы в праздники', body='<h2>31 декабря</h2><p onclick="x()">До 16:00</p><script>alert(1)</script>', status='published'))
        self.assertEqual(status, 200); slug = result['article']['slug']
        self.assertEqual(slug, 'grafik-raboty-v-prazdniki')
        page = self.b.article_page(slug).decode()
        self.assertIn('До 16:00', page); self.assertNotIn('<script>alert', page); self.assertNotIn('onclick', page)
        self.assertIn('График работы', self.b.index_page(self.c.page(self.c.static / 'index.html')).decode())
        self.assertEqual(self.post('/articles/save', dict(type='news', title='Черновик', slug=slug))[0], 400)
        self.assertEqual(self.post('/pages/save', dict(key='delivery', title='Доставка', body='<p>Новый текст</p>'))[0], 200)
        self.assertIn('Новый текст', self.b.info_page('delivery', (self.c.static / 'delivery.html').read_bytes()).decode())
        self.post('/redirects/save', dict(source='https://uvelirniymir72.ru/catalog/koltsa/', target='/catalog.html?c=Кольца'))
        self.assertEqual(self.b.redirect('/catalog/koltsa/'), '/catalog.html?c=Кольца')
        self.assertEqual(self.b.redirect('/catalog/koltsa'), '/catalog.html?c=Кольца')
        self.assertEqual(self.post('/redirects/save', dict(source='/admin/x', target='/'))[0], 400)
        self.assertIn('<title>Кольцо из серебра — купить в Тюмени | Ювелирный мир</title>', self.b.seo_head('/product.html', {'id': 'ring'}, (self.c.static / 'product.html').read_bytes()).decode())
        self.assertIn('Disallow: /admin', self.b.robots().decode())
        blocks = [dict(key='news', visible=True), dict(key='hero', visible=False)]
        self.assertEqual(self.post('/home/save', dict(blocks=blocks, picks=['chain']))[0], 200)
        home = self.b.index_page(self.c.page(self.c.static / 'index.html')).decode()
        self.assertLess(home.index('<!--home:news-->'), home.index('<!--home:categories-->')); self.assertNotIn('<!--home:hero-->', home)

    def test_sanitizer_and_rules_helpers(self):
        self.assertEqual(clean_html('<p>a<a href="javascript:alert(1)">x</a><img src="data:x" onerror="y"></p>'), '<p>a<a>x</a></p>')
        self.assertEqual(clean_html('<h1>T</h1><div>b</div>'), '<h2>T</h2><p>b</p>')
        self.assertIn('rel="noopener"', clean_html('<a href="https://example.test">x</a>'))
        products, offers, aliases = apply_overrides([dict(id='a', p=1, st=[1]), dict(id='b', p=2, st=[2])], [dict(id='o1', modelId='a', price=1, stock=[1]), dict(id='o2', modelId='b', price=2, stock=[2])], {}, {'merges': {'b': 'a'}})
        self.assertEqual(([p['id'] for p in products], aliases, products[0]['st']), (['a'], {'b': 'a'}, [3]))
        rules = [dict(id='low', percent=10, priority=1, when={'c': ['Кольца']}), dict(id='high', percent=30, priority=5, when={'a': ['925']})]
        self.assertEqual(quote(dict(id='x', c='Кольца', m='Серебро', p=1000), dict(price=1000, assay='925'), rules)[:3], (700, 1000, 30))


if __name__ == '__main__':
    unittest.main()
